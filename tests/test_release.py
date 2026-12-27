"""What is published, and a restaurant that updates itself with it: real processes and a real download, but from this computer."""
from __future__ import annotations

import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
import unittest.mock
import zipfile
from pathlib import Path
from typing import Any, Callable

from restaurant import paths, storage, system, updates

from .support import wait_for
from .test_setup import Setup, free_ports
from .test_updates import D, N

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import release  # noqa: E402

KEY = {"d": f"{D:x}", "n": f"{N:x}"}


class Release(Setup):
    def setUp(self) -> None:
        super().setUp()
        for target, name, new in ((release, "ROOT", self.source), (release, "DIST", self.home / "dist"), (updates, "_KEY", N), (paths, "VERSION", self.source / "restaurant/version.json")):
            patcher = unittest.mock.patch.object(target, name, new)
            patcher.start()
            self.addCleanup(patcher.stop)
        updates._version.cache_clear()
        self.addCleanup(updates._version.cache_clear)

    def build(self) -> list[Path]:
        with unittest.mock.patch("builtins.print"):
            return release.build(KEY)

    def test_only_the_program_is_in_it(self) -> None:
        for name in ("data/settings.json", "restoran/salon.json", "restoran/sohbetler/a.json", "restaurant/__pycache__/a.pyc", ".junior/yayin.key", "tests/a.py", ".git/config"):
            (self.source / name).parent.mkdir(parents=True, exist_ok=True)
            (self.source / name).write_text("private", encoding="utf-8")
        package, manifest, setup = self.build()
        with zipfile.ZipFile(package) as content:
            names = [name.partition("/")[2] for name in content.namelist()]
            old = json.loads(content.read("Junior-AI-Restaurant/restoran/surum.json"))
        self.assertEqual({name.partition("/")[0] for name in names}, {"restaurant", "setup", "restoran", "start.pyw", "Install.cmd", "LICENSE", "README.md", "README.tr.md"})
        self.assertEqual([name for name in names if name.startswith("restoran/")], ["restoran/salon.py", "restoran/sunucu.py", "restoran/surum.json"])
        self.assertEqual([name for name in names if "__pycache__" in name or not updates._safe(name)], [])
        self.assertLess(package.stat().st_size, 5_000_000)
        about, new = updates.verify(manifest.read_bytes()), updates.current()
        self.assertEqual((about["no"], about["not"], about["not_tr"], about["tarih"]), (new["number"], new["note"], new["note_tr"], new["date"]))
        self.assertEqual({name: about[name] for name in old}, old)
        self.assertEqual(setup.name, "install.sh")

    def test_the_version_goes_up_by_one(self) -> None:
        before = updates.current()["number"]
        release.raise_version("New", "Yeni")
        self.assertEqual({name: updates.current()[name] for name in ("number", "note", "note_tr")}, {"number": before + 1, "note": "New", "note_tr": "Yeni"})


class Updating(Release):
    """The program of the package, changed only so that it knows this publisher."""

    def setUp(self) -> None:
        super().setUp()
        self.files: dict[str, bytes] = {}
        address = self.publish(surum__txt=lambda: self.files.get("surum.txt"), **{"Junior-AI-Restaurant__zip": lambda: self.files.get("Junior-AI-Restaurant.zip")})
        self.change("restaurant/updates.py", r"_KEY = int\(.*?, 16\)", f"_KEY = {N}")
        self.change("restaurant/updates.py", r'^ADDRESS = .*$', f'ADDRESS = "{address}/"')
        self.app, self.data, self.port = self.home / "Junior-AI-Restaurant", self.home / "data", free_ports()
        shutil.copytree(self.source, self.app)
        self.started: list[subprocess.Popen] = []

    def change(self, name: str, old: str, new: str) -> None:
        file = self.source / name
        text, count = re.subn(old, lambda _: new, file.read_text(encoding="utf-8"), flags=re.M | re.S if "int" in old else re.M)
        self.assertEqual(count, 1, old)
        file.write_text(text, encoding="utf-8", newline="\n")

    def new_version(self) -> int:
        release.raise_version("New", "Yeni")
        package, manifest, _ = self.build()
        self.files.update({"surum.txt": manifest.read_bytes(), "Junior-AI-Restaurant.zip": package.read_bytes()})
        return updates.current()["number"]

    def serve(self) -> subprocess.Popen:
        environment = {name: value for name, value in os.environ.items() if not name.startswith(("JUNIOR_", "SSH_"))} | {"JUNIOR_DATA": str(self.data), "HOME": str(self.home)}
        program = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "restaurant", "serve", "--port", str(self.port)], cwd=self.app, env=environment,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **system.QUIET)
        self.addCleanup(lambda: program.poll() is None and system.kill_tree(program))
        return program

    def log(self) -> str:
        return "".join(file.read_text(encoding="utf-8") for file in (self.data / "logs").glob("*.log"))

    def until(self, condition: Callable[[], Any]) -> None:
        try:
            def now() -> object:
            try:
                return condition()
            except OSError:  # Looked at a file in the moment in which the update replaces it.
                return None
        wait_for(now, 25)
        except AssertionError as error:
            raise AssertionError(self.log()) from error

    def installed(self) -> int:
        return json.loads((self.app / "restaurant/version.json").read_text(encoding="utf-8"))["number"]

    def page(self) -> bool:
        try:
            connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            connection.request("GET", "/")
            return connection.getresponse().status == 200
        except OSError:
            return False

    def test_a_new_version_installs_itself(self) -> None:
        (self.app / "restaurant/gone.py").write_text("", encoding="utf-8")
        number = self.new_version()
        self.serve()
        self.until(lambda: self.installed() == number and self.page() and not (self.data / "updates/trial.json").exists())
        self.assertFalse((self.app / "restaurant/gone.py").exists())
        self.assertEqual(storage.read_json(self.data / "updates/state.json")["problem"], "")

    def test_one_that_does_not_start_is_taken_back(self) -> None:
        self.change("restaurant/launcher.py", r"^    if migrate\.is_needed\(\):$", "    raise SystemExit(9)\n    if migrate.is_needed():")  # Passes the test start.
        before = self.installed()
        number = self.new_version()
        self.assertEqual(self.serve().wait(25), 9, self.log())
        self.assertEqual(self.installed(), number)
        self.serve()  # systemd starts it again at once.
        self.until(lambda: self.installed() == before and self.page())
        state = storage.read_json(self.data / "updates/state.json")
        self.assertEqual((state["failed"], str(number) in state["problem"]), (number, True))


if __name__ == "__main__":
    unittest.main()
