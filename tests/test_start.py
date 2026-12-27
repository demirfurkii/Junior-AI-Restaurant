"""Opening, closing and handing over: the command line and the program it starts, as processes of their own."""
from __future__ import annotations

import contextlib
import io
import logging
import json
import os
import socket
import subprocess
import sys
import time
import unittest
import warnings
from pathlib import Path
from unittest import mock

from restaurant import cli, i18n, launcher, paths, settings, storage, system, updates
from restaurant.errors import Refused

from .support import Case, real_register, wait_for
from .test_setup import free_ports

ROOT = Path(__file__).resolve().parents[1]
_real_sleep = time.sleep


class Commands(Case):
    """cli.main() in this process; whatever would open a restaurant is replaced."""

    def run_command(self, *arguments: str) -> tuple[int, str, str]:
        with contextlib.redirect_stdout(io.StringIO()) as said, contextlib.redirect_stderr(io.StringIO()) as problem:
            try:
                code = cli.main(list(arguments))
            except SystemExit as end:
                code = int(end.code or 0)
        return code, said.getvalue(), problem.getvalue()

    def setUp(self) -> None:
        super().setUp()
        settings.save(language="en")
        self.addCleanup(self.close_log)
        self.asked: list[tuple[str, dict]] = []
        self.answers: dict[str, dict] = {}

        def ask(command: str, seconds: float = 60, **given) -> dict:
            self.asked.append((command, given))
            if command not in self.answers:
                raise launcher.NotRunning("The restaurant isn't running.")
            return self.answers[command]
        self.patch(launcher, "ask", ask)

    @staticmethod
    def close_log() -> None:
        log = logging.getLogger("restaurant")
        for handler in log.handlers[:]:
            log.removeHandler(handler)
            handler.close()

    def test_help_and_version(self) -> None:
        self.assertIn(str(updates.current()["number"]), self.run_command("--version")[1])
        code, said, _ = self.run_command()
        self.assertEqual(code, 0)
        self.assertIn("status", said)
        self.assertNotIn("test-start", said)
        self.assertEqual(self.run_command("bake")[0], 2)

    def test_a_closed_restaurant(self) -> None:
        code, said, _ = self.run_command("status")
        self.assertEqual(code, 3)
        self.assertIn("closed", said)
        self.assertEqual(self.run_command("link")[::2], (1, "The restaurant isn't running.\n"))

    def test_the_way_in_over_ssh(self) -> None:
        self.answers["link"] = {"port": 8765, "code": "once"}
        self.patch(system, "has_screen", lambda: True)
        with mock.patch.dict(os.environ, {"JUNIOR_SSH_USER": "sam"}):
            os.environ.pop("SSH_CONNECTION", None)
            self.assertIn("http://127.0.0.1:8765/#k=once", self.run_command("link")[1])
            os.environ["SSH_CONNECTION"] = "203.0.113.5 50000 198.51.100.7 22"
            said = self.run_command("link")[1]
            self.assertIn("ssh -N -L 18765:127.0.0.1:8765 sam@198.51.100.7", said)
            self.assertIn("http://127.0.0.1:18765/#k=once", said)
            del os.environ["SSH_CONNECTION"]  # The console of a rented server.
            self.patch(system, "has_screen", lambda: False)
            self.assertIn("sam@ADDRESS-OF-THIS-SERVER", self.run_command("link")[1])

    def test_status_and_networks(self) -> None:
        self.answers = {"link": {"port": 9000, "code": "x"}, "phone": {"address": "http://192.0.2.4:9000", "internet": "", "devices": [1, 2], "problem": "", "own_name": "",
                                                                        "internet_port": 9001}}
        code, said, _ = self.run_command("status")
        self.assertEqual(code, 0)
        for text in ("open", "http://127.0.0.1:9000", "http://192.0.2.4:9000", "off", "2"):
            self.assertIn(text, said)
        self.assertEqual(self.run_command("network", "home", "off")[0], 0)
        self.answers["phone"].update(internet="https://ai.example.com", own_name="ai.example.com")
        self.assertIn("http://127.0.0.1:9001", self.run_command("network", "internet", "ai.example.com")[1])
        self.assertEqual([given for command, given in self.asked if command == "phone"][1:], [{"home": False}, {"own_name": "ai.example.com"}])

    def test_the_password_is_asked_twice(self) -> None:
        with mock.patch("getpass.getpass", side_effect=["a long password", "another password"]):
            code, _, problem = self.run_command("password")
        self.assertEqual((code, "different" in problem), (1, True))
        with mock.patch("getpass.getpass", return_value="a long password"):  # Also while the restaurant is closed.
            self.assertEqual(self.run_command("password")[0], 0)
        self.assertNotIn("a long password", paths.ACCESS.read_text(encoding="utf-8"))

    def test_an_unexpected_error_goes_to_the_log(self) -> None:
        self.patch(cli.ledger, "summary", mock.Mock(side_effect=ZeroDivisionError("oh")))
        code, _, problem = self.run_command("usage")
        self.assertEqual((code, "ZeroDivisionError" in problem, "Details are in" in problem), (1, True, True))
        self.assertIn("Traceback", self.run_command("logs")[1])


class Programs(Case):
    """The real thing, with a data folder and ports of its own."""

    def setUp(self) -> None:
        super().setUp()
        self.port = free_ports()
        self.environment = {name: value for name, value in os.environ.items() if not name.startswith(("JUNIOR_", "SSH_"))} | {
            "JUNIOR_DATA": str(paths.DATA), "JUNIOR_NO_UPDATE": "1", "PYTHONDONTWRITEBYTECODE": "1"}
        paths.DATA.mkdir(parents=True, exist_ok=True)

    def start(self, *arguments: str) -> subprocess.Popen:
        program = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "restaurant", *arguments], cwd=ROOT, env=self.environment, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", **system.QUIET)

        def end() -> None:
            if program.poll() is None:
                system.kill_tree(program)
            program.stdout.close()
        self.addCleanup(end)
        return program

    def running(self) -> dict:
        return wait_for(lambda: storage.read_json(paths.DATA / "running.json", {}), 30)

    def test_serve_and_the_other_commands(self) -> None:
        server = self.start("serve", "--port", str(self.port), "--language", "de")
        self.assertEqual(self.running(), {"port": self.port, "pid": server.pid})
        self.assertEqual((settings.load()["port"], settings.load()["language"]), (self.port, "de"))
        wait_for(lambda: launcher._request(self.port, "GET", "/")[0] == 200)
        i18n.choose("en")
        self.assertRegex(launcher.ask("link")["code"], r"^[\w-]{20,}$")
        second = self.start("serve")
        self.assertEqual(second.wait(30), 1)  # One restaurant for one data folder.
        self.assertEqual(len(second.stdout.read().strip().splitlines()), 1)
        if system.WINDOWS:
            return
        server.terminate()  # What systemd does.
        self.assertEqual(server.wait(30), 0)
        self.assertFalse((paths.DATA / "running.json").exists())
        with self.assertRaises(launcher.NotRunning):
            launcher.ask("link")

    def test_a_port_that_is_taken(self) -> None:
        with socket.socket() as other:
            if system.WINDOWS:
                other.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            other.bind(("127.0.0.1", self.port))
            other.listen()
            program = self.start("serve", "--port", str(self.port))
            self.assertEqual(program.wait(30), 1)
            self.assertIn(str(self.port), program.stdout.read())

    def test_the_test_start_of_an_update(self) -> None:
        self.assertEqual(self.start("test-start").wait(60), 0)
        self.assertEqual(list(paths.DATA.iterdir()), [])  # It has nothing to do with the data of the user.


@unittest.skipUnless(system.WINDOWS, "Windows")
class CommandFile(Case):

    @unittest.skipUnless(system.WINDOWS, "Windows")
    def test_an_old_desktop_icon_gets_its_picture(self) -> None:
        root = self.home / "Çağrı ğ"
        desktop = self.home / "Masaüstü ğ"
        for folder in (root / "restoran", desktop):
            folder.mkdir(parents=True)
        self.patch(paths, "ROOT", root)
        self.patch(system.windows, "_desktop", lambda: desktop)
        icon = desktop / "Junior AI Restaurant.lnk"
        icon.write_bytes(b"")
        make = ("$l=(New-Object -ComObject Shell.Application).NameSpace($env:AT).ParseName('Junior AI Restaurant.lnk').GetLink;"
                "$l.Path=$env:PROGRAM;$l.Arguments='salon.py';$l.WorkingDirectory=$env:FOLDER;$l.Save()")
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", make], check=True, capture_output=True,
                       env=os.environ | {"AT": str(desktop), "PROGRAM": sys.executable, "FOLDER": str(root / "restoran")})
        real_register(13)
        new = icon.read_bytes()
        for text in (f'"{root / "start.pyw"}" open', str(paths.WEB / "icon.ico")):
            self.assertIn(text.encode("utf-16-le"), new)
        self.assertNotIn("salon.py".encode("utf-16-le"), new)
        real_register(13)
        self.assertEqual(icon.read_bytes(), new)
    def test_it_starts_the_program_from_any_folder(self) -> None:
        root = self.home / "Gökçe's & 100% restaurant"
        root.mkdir()
        (root / "start.pyw").write_text("import sys\nprint(sys.argv[1:], sys.flags.utf8_mode)\nsys.exit(3)\n", encoding="utf-8")
        self.patch(paths, "ROOT", root)
        with mock.patch.dict(os.environ, {"USERPROFILE": str(Path(sys.executable).parent.parent)}):
            real_register(7)
            done = subprocess.run(f'cmd /d /s /c ""{root}\\junior-restaurant.cmd" status "a b""', capture_output=True, encoding="utf-8", errors="replace",
                                  timeout=30, cwd=self.home, **system.QUIET)
        self.assertEqual((done.returncode, done.stdout.strip()), (3, "['status', 'a b'] 1"), done.stderr)

    def test_a_folder_where_somebody_develops_is_left_alone(self) -> None:
        self.patch(paths, "ROOT", self.home)
        (self.home / ".git").mkdir()
        real_register(7)
        self.assertFalse((self.home / "junior-restaurant.cmd").exists())


class OldEntrances(Case):
    """The icons and the updater of versions 1 to 6 start files that no longer hold the program."""

    def started(self, name: str, *arguments: str) -> list[str]:
        root = self.home / "program"
        (root / "restoran").mkdir(parents=True, exist_ok=True)
        for file in ("salon.py", "sunucu.py"):
            (root / "restoran" / file).write_bytes((ROOT / "restoran" / file).read_bytes())
        (root / "restoran/restaurant.py").write_text("raise SystemExit('old file')", encoding="utf-8")
        (root / "restaurant.py").write_text("", encoding="utf-8")
        (root / "start.pyw").write_text("import restaurant, sys\nprint(*sys.argv[1:])\nsys.exit(7)\n", encoding="utf-8")
        done = subprocess.run([sys.executable, "-B", str(root / "restoran" / name), *arguments], capture_output=True, text=True, timeout=30, **system.QUIET)
        self.assertEqual(done.returncode, 7, done.stderr)  # The updater looks at it.
        return done.stdout.split()

    def test_they_open_the_new_program(self) -> None:
        self.assertEqual(self.started("salon.py"), ["open"])
        self.assertEqual(self.started("salon.py", "acilis"), ["open", "--at-login"])
        self.assertEqual(self.started("sunucu.py"), ["open", "--updated"])
        self.assertEqual(self.started("sunucu.py", "acilis"), ["open", "--at-login", "--updated"])


class HandingOver(Case):
    """After an update the old program watches the new one. Here small scripts play the new one."""

    def setUp(self) -> None:
        super().setUp()
        self.root = self.home / "program"
        self.root.mkdir()
        self.patch(paths, "ROOT", self.root)
        self.patch(launcher, "_PROVE_SECONDS", 20)
        self.undone: list[bool] = []
        self.patch(updates, "undo", lambda: (self.undone.append(True), updates.confirm()))
        storage.write_json(paths.UPDATES / "trial.json", {"number": 8})

    def new_version(self, code: str) -> int:
        (self.root / "start.pyw").write_text(f"import json, pathlib, sys, time\ntrial = pathlib.Path({str(paths.UPDATES / 'trial.json')!r})\n"
                                             f"with open({str(self.home / 'starts')!r}, 'a') as file: file.write(' '.join(sys.argv[1:]) + '\\n')\n{code}\n", encoding="utf-8")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ResourceWarning)  # The new program is meant to outlive the old one.
            return launcher._hand_over()

    def starts(self) -> list[str]:
        return (self.home / "starts").read_text(encoding="utf-8").splitlines()

    def test_it_shows_its_page(self) -> None:
        self.assertEqual(self.new_version("time.sleep(0.3); trial.unlink(); time.sleep(1)"), 0)
        self.assertEqual((self.undone, self.starts()), ([], ["open --updated"]))

    def test_it_ends_before_that(self) -> None:
        self.assertEqual(self.new_version("sys.exit(5)"), 1)
        self.assertEqual(self.undone, [True])
        wait_for(lambda: len(self.starts()) == 2)  # The version before starts again.

    def test_it_hangs(self) -> None:
        self.patch(launcher, "_PROVE_SECONDS", 1.5)
        begin = time.monotonic()
        self.assertEqual(self.new_version("time.sleep(8) if trial.exists() else None"), 1)
        self.assertLess(time.monotonic() - begin, 7)
        self.assertEqual(self.undone, [True])


class Opening(Case):
    def test_a_second_click_brings_the_window_to_the_front(self) -> None:
        shown: list[str] = []
        self.patch(launcher, "show_window", lambda: shown.append("front"))
        with launcher._lock():
            self.assertEqual((launcher.open_window(), launcher.open_window(at_login=True)), (0, 0))
            with self.assertRaises(Refused):
                launcher.serve()
        self.assertEqual(shown, ["front"])

    def test_it_ends_with_its_window(self) -> None:
        window, opened = [True], []
        self.patch(launcher, "PORT", free_ports())
        self.patch(updates, "prepare", lambda patient=False: 0)
        self.patch(system, "show_window", lambda url, title, color, only_front=False: opened.append((url, title)))
        self.patch(system, "window_open", lambda: window[0])
        self.patch(launcher.time, "sleep", lambda seconds: (_real_sleep(0.01), window.__setitem__(0, False)))
        settings.save(name="Chez Sam")
        now = [time.time()]
        self.patch(launcher.time, "time", lambda: now.__setitem__(0, now[0] + 3) or now[0])
        self.assertEqual(launcher.open_window(), 0)
        self.assertEqual((len(opened), opened[0][1]), (1, "Chez Sam"))
        self.assertRegex(opened[0][0], rf"^http://127\.0\.0\.1:{launcher.PORT}/#k=.+")
        self.assertFalse((paths.DATA / "running.json").exists())
        self.assertIsNotNone(lock := launcher._lock())
        lock.close()

    @unittest.skipUnless(system.WINDOWS, "Windows")
    def test_the_title_bar_has_the_colour_of_the_panel(self) -> None:
        from restaurant.system import windows
        self.assertEqual(windows._frame("#1f43a8"), [f"--load-extension={paths.DATA / 'window'}"])
        colors = json.loads((paths.DATA / "window/manifest.json").read_text())["theme"]["colors"]
        self.assertEqual((colors["frame"], colors["toolbar_text"]), ([31, 67, 168], [255] * 3))
        self.assertEqual((windows._frame(""), windows._frame("red")), ([], []))
        self.assertEqual(windows._unseen("http://127.0.0.1:5/#k=x"), "\u200c\u200b\u200c")


if __name__ == "__main__":
    unittest.main()
