"""The setup for Windows and for Linux. They run for real, but every place they write to is inside the folder of the test.

Python is never installed: the publisher's own python.exe stands in for its installer, because it carries the same signature.
"""
from __future__ import annotations

import hashlib
import http.server
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from restaurant import i18n, system, updates

from .support import wait_for

ROOT = Path(__file__).resolve().parents[1]
SYSTEM32 = Path(os.environ.get("SystemRoot", "")) / "System32"
PARTS = ("restaurant", "setup", "restoran", "start.pyw", "Install.cmd", "LICENSE", "README.md", "README.tr.md")


def package(folder: Path) -> Path:
    """What people find in the zip file."""
    for name in PARTS:
        if (ROOT / name).is_dir():
            shutil.copytree(ROOT / name, folder / name, ignore=shutil.ignore_patterns("__pycache__"))
        elif (ROOT / name).exists():
            shutil.copyfile(ROOT / name, folder / name)
        else:
            (folder / name).write_text("", encoding="utf-8")
    return folder


def free_ports() -> int:
    """The first of two free ports next to each other: one for this computer, one for the internet."""
    while True:
        with socket.socket() as first, socket.socket() as second:
            first.bind(("127.0.0.1", 0))
            try:
                second.bind(("127.0.0.1", first.getsockname()[1] + 1))
            except OSError:
                continue
            return first.getsockname()[1]


class Publisher(http.server.BaseHTTPRequestHandler):
    """Serves self.server.files: name -> bytes or a function."""

    def do_GET(self) -> None:
        content = self.server.files.get(self.path.lstrip("/"))
        content = content() if callable(content) else content
        self.send_response(200 if content else 404)
        self.send_header("Content-Length", str(len(content or b"")))
        self.end_headers()
        self.wfile.write(content or b"")

    def log_message(self, *_: object) -> None:
        pass


class Setup(unittest.TestCase):
    def setUp(self) -> None:
        self.home = Path(tempfile.mkdtemp(prefix="junior-test-")).resolve() / "Çığ Öz"  # Letters that old programs trip over.
        self.home.mkdir()
        self.addCleanup(shutil.rmtree, self.home.parent, True)
        self.source = self.home / "Downloads/Junior-AI-Restaurant"
        self.source.mkdir(parents=True)
        package(self.source)

    def publish(self, **files: object) -> str:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Publisher)
        server.files = {name.replace("__", "."): content for name, content in files.items()}
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}"


class Scripts(unittest.TestCase):
    def test_the_window_has_every_part_the_script_uses(self):
        script, window = ((ROOT / "setup" / name).read_text(encoding="utf-8") for name in ("windows.ps1", "window.xaml"))
        self.assertTrue(script.isascii())  # Windows PowerShell reads a file without a mark in the old encoding of the country.
        there = set(re.findall(r'x:Name="(\w+)"', window))
        self.assertLessEqual(set(re.findall(r"\$ui\.(\w+)", script)), there)
        self.assertLessEqual(set(re.findall(r"'(\w+)'", re.search(r"foreach \(\$n in ([^)]+)\)", script)[1])), there)

    def test_both_check_the_same_signature_as_the_app(self):
        key = re.search(r"KEY = int\((.*?), 16\)", (ROOT / "setup/linux.sh").read_text(encoding="utf-8"), re.S)[1]
        self.assertEqual(int("".join(re.findall('"([0-9a-f]+)"', key)), 16), updates._KEY)


@unittest.skipUnless(system.WINDOWS, "Windows")
class Windows(Setup):
    def setUp(self) -> None:
        super().setUp()
        wrong = self.home / "PowerShell 7/Microsoft.PowerShell.Security"  # As if setup was started from PowerShell 7: its modules don't work here.
        wrong.mkdir(parents=True)
        (wrong / "Microsoft.PowerShell.Security.psd1").write_text("@{ ModuleVersion = '7.0.0.0'; PowerShellVersion = '7.0'; "
                                                                  "CmdletsToExport = 'Get-AuthenticodeSignature' }", encoding="ascii")
        path = mock.patch.dict(os.environ, {"PSModulePath": f"{wrong.parent};{os.environ.get('PSModulePath', '')}"})
        path.start()
        self.addCleanup(path.stop)
        self.app, self.port = self.home / "Restaurant", free_ports()
        for name in ("Desktop", "Menu"):
            (self.home / name).mkdir()
        self.key = "Junior-AI-Restaurant-Test-" + self.home.parent.name
        self.addCleanup(self.powershell, f"Remove-Item 'HKCU:\\Software\\{self.key}' -Recurse -ErrorAction SilentlyContinue")
        self.addCleanup(self.close)

    def powershell(self, code: str) -> str:
        done = subprocess.run([str(SYSTEM32 / "WindowsPowerShell/v1.0/powershell.exe"), "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass", "-Command",
                               "[Console]::OutputEncoding = [Text.Encoding]::UTF8; " + code], capture_output=True, encoding="utf-8", timeout=100, **system.QUIET)
        return done.stdout + done.stderr

    def close(self) -> None:
        try:
            os.kill(json.loads((self.app / "data/running.json").read_text(encoding="utf-8"))["pid"], 9)
        except (OSError, ValueError):
            pass

    def setup(self, *steps: str, source: Path | None = None, **places: str) -> list[str]:
        """Each step is one run of the work without its window: {} is replaced by the arguments. Returns what every run said at its end."""
        all_places = {"App": self.app, "Desktop": self.home / "Desktop", "Menu": self.home / "Menu", "Listed": f"HKCU:\\Software\\{self.key}\\Listed",
                      "Autostart": f"HKCU:\\Software\\{self.key}\\Run", "Browser": self.home / "Browser", "Start": f"serve --no-update --port {self.port}", **places}
        given = "; ".join(f"{name} = {value if str(value).startswith('@') else repr(str(value)).replace(chr(92) * 2, chr(92))}" for name, value in all_places.items())
        run = f"$s = [hashtable]::Synchronized(@{{ Keep = $true }}); & '{(source or self.source)}\\setup\\windows.ps1' -Shared $s -Language en -Places @{{ {given} }}"
        code = "; ".join(step.replace("RUN", run) + '; Write-Output "END $($s.End) $($s.Reason)"' for step in steps)
        self.output = self.powershell(code)
        return re.findall(r"^END (.*?) *$", self.output, re.M)

    def test_install_repair_and_remove(self):
        self.assertEqual(self.setup("RUN"), ["DONE"], getattr(self, "output", ""))
        link = self.powershell(f"$f = (New-Object -ComObject Shell.Application).NameSpace('{self.home}\\Desktop').ParseName('Junior AI Restaurant.lnk').GetLink; "
                               f"$f.Path; $f.Arguments; $f.WorkingDirectory; $i = ''; [void]$f.GetIconLocation([ref]$i); $i; "
                               f"$k = Get-ItemProperty 'HKCU:\\Software\\{self.key}\\Listed'; $k.DisplayName; $k.DisplayVersion; $k.InstallLocation; $k.UninstallString").splitlines()
        self.assertTrue(link[0].lower().endswith("pythonw.exe"), link)
        self.assertEqual(link[1:7], [f'"{self.app}\\start.pyw" open', str(self.app), f"{self.app}\\restaurant\\web\\icon.ico", "Junior AI Restaurant",
                                     str(json.loads((ROOT / "restaurant/version.json").read_text(encoding="utf-8"))["number"]), str(self.app)])
        self.assertIn(f'"{self.app}\\setup\\windows.ps1" -Uninstall', link[7])
        self.assertTrue((self.home / "Menu/Junior AI Restaurant.lnk").exists())
        self.assertEqual(json.loads((self.app / "data/settings.json").read_text(encoding="utf-8"))["language"], "en")
        self.assertEqual((self.app / "setup.log").read_text(encoding="utf-8-sig").splitlines()[-1], "DONE")
        wait_for((self.app / "junior-restaurant.cmd").exists)
        done = subprocess.run(["cmd", "/d", "/c", r".\junior-restaurant", "status"], cwd=self.app, capture_output=True, encoding="utf-8", timeout=30, **system.QUIET)
        self.assertEqual((done.returncode, str(self.port) in done.stdout), (0, True), done)

        self.close()
        for name, text in {"restaurant/old.py": "", "data/chats/mine.json": "{", "data/packages/3.14/big.py": "", "notes.txt": "mine"}.items():
            (self.app / name).parent.mkdir(parents=True, exist_ok=True)
            (self.app / name).write_text(text, encoding="utf-8")
        self.assertEqual(self.setup("RUN"), ["DONE"], self.output)  # Over the one that is there.
        self.assertFalse((self.app / "restaurant/old.py").exists())
        self.close()
        self.assertEqual(self.setup("RUN -Uninstall", source=self.app), ["DONE"], self.output)
        self.assertEqual(sorted(path.name for path in self.app.iterdir()), ["data", "notes.txt"])
        self.assertEqual([(self.app / "data" / name).exists() for name in ("chats/mine.json", "packages")], [True, False])
        self.assertEqual((list((self.home / "Desktop").iterdir()), list((self.home / "Menu").iterdir())), ([], []))
        self.assertIn("False", self.powershell(f"Test-Path 'HKCU:\\Software\\{self.key}\\Listed'"))

    def test_another_web_server_is_not_taken_for_the_restaurant(self):
        try:
            other = http.server.HTTPServer(("127.0.0.1", 80), Publisher)  # Where an address without a port leads.
        except OSError:
            other = None  # There is one already, as on the computers of GitHub.
        if other:
            other.files = {"": b"Welcome"}
            threading.Thread(target=other.serve_forever, daemon=True).start()
            self.addCleanup(other.server_close)
            self.addCleanup(other.shutdown)
        self.assertEqual(self.setup("RUN"), ["DONE"], getattr(self, "output", ""))
        self.assertEqual(json.loads((self.app / "data/running.json").read_text(encoding="utf-8"))["port"], self.port)

    def test_python_is_missing(self):
        real = Path(sys.base_prefix)

        def installer() -> bytes:
            subprocess.run(["cmd", "/c", "mklink", "/J", str(self.home / "py/3"), str(real)], capture_output=True, check=True)
            return (real / "python.exe").read_bytes()
        self.addCleanup(lambda: (self.home / "py/3").exists() and os.rmdir(self.home / "py/3"))
        (self.home / "py").mkdir()
        address = self.publish(good=installer, other=(SYSTEM32 / "curl.exe").read_bytes(), broken=(real / "python.exe").read_bytes()[:-5000])
        places = {"Pythons": f"@('{self.home}\\py\\*')"}
        path = mock.patch.dict(os.environ, {"PATH": f"{real};{os.environ['PATH']}"})  # Away from its folder python.exe needs its library.
        path.start()
        self.addCleanup(path.stop)
        ends = [self.setup("RUN", Installer=f"{address}/{name}", **places)[0] for name in ("none", "other", "broken", "good")]
        self.assertEqual([end.split()[0] for end in ends], ["STOPPED"] * 3 + ["DONE"], ends)
        self.assertIn("internet", ends[0])
        self.assertIn("damaged", ends[1])
        self.assertIn("damaged", ends[2])


@unittest.skipUnless(shutil.which("sh"), "no shell")
class Linux(Setup):
    """Root, systemd and the users of the computer are played by small scripts that write down what they were asked."""

    PRETEND = {
        "id": '[ "${1:-}" = -u ] && { echo "$PRETEND_ID"; exit; }; [ "${1:-}" = -un ] && { echo sam; exit; }; [ -e "$PRETEND/users/$1" ]',
        "useradd": 'for name; do :; done; mkdir -p "$PRETEND/users"; : > "$PRETEND/users/$name"', "userdel": 'rm "$PRETEND/users/$1"',
        "runuser": 'shift 3; exec "$@"', "chown": "", "loginctl": "", "sudo": 'PRETEND_ID=0 exec "$@"',
        "systemctl": 'case "$*" in *is-enabled*) exit 1 ;; esac', "nohup": "", "python3": f'exec "{Path(sys.executable).as_posix()}" "$@"',
    }

    def setUp(self) -> None:
        super().setUp()
        self.pretend = self.home / "pretend"
        self.pretend.mkdir()
        for name, code in self.PRETEND.items():
            (self.pretend / name).write_text(f'#!/bin/sh\nprintf "%s %s\\n" {name} "$*" >> "$PRETEND/calls"\n{code}\n', encoding="utf-8", newline="\n")
            (self.pretend / name).chmod(0o755)
        (self.home / "root/run/systemd/system").mkdir(parents=True)

    def run_setup(self, *arguments: str, root: bool = True, script: Path | None = None, answer: str = "", **environment: str) -> tuple[int, str]:
        names = {"PRETEND": self.pretend.as_posix(), "PRETEND_ID": "0" if root else "1000", "HOME": (self.home / "home").as_posix(), "LANG": "de_DE.UTF-8",
                 "PATH": self.posix(self.pretend) + ":" + self.posix(Path(shutil.which("sh")).parent) + ":/usr/bin:/bin", "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
                 "TEMP": str(self.home), "TMP": str(self.home), "USERPROFILE": str(self.home / "home"), "DESTDIR": (self.home / "root").as_posix(), **environment}
        done = subprocess.run([shutil.which("dash") or shutil.which("sh"), (script or self.source / "setup/linux.sh").as_posix(), *arguments], env=names, input=answer,
                              capture_output=True, encoding="utf-8", errors="replace", timeout=60, start_new_session=not system.WINDOWS)
        return done.returncode, done.stdout + done.stderr

    @staticmethod
    def posix(path: Path) -> str:
        text = path.as_posix()
        return f"/{text[0].lower()}{text[2:]}" if text[1:2] == ":" else text

    def calls(self) -> str:
        file = self.pretend / "calls"
        text = file.read_text(encoding="utf-8")
        file.unlink()
        return text

    def language(self, data: Path, wanted: str) -> None:
        saved = json.loads((data / "settings.json").read_text(encoding="utf-8"))["language"]
        self.assertEqual(saved, i18n.from_system() if system.WINDOWS else wanted)  # Windows has its own answer and doesn't ask the terminal.

    def fake_command(self, base: Path) -> None:
        """The program itself is tested elsewhere; here it only has to be there."""
        (base / "start.pyw").write_text("import sys\nprint('started with', *sys.argv[1:])\n", encoding="utf-8")

    def test_a_system_service(self):
        self.fake_command(self.source)
        code, said = self.run_setup("--port", "9000")
        self.assertEqual(code, 0, said)
        root = self.home / "root"
        app, home = root / "opt/junior-ai-restaurant", root / "var/lib/junior-ai-restaurant"
        self.assertTrue((app / "restaurant/version.json").exists())
        self.language(home / "data", "de")
        unit = (root / "etc/systemd/system/junior-ai-restaurant.service").read_text(encoding="utf-8")
        for line in ("User=junior-restaurant", "restaurant serve --port 9000\n", f'"JUNIOR_DATA={home.as_posix()}/data"\n', f'"HOME={home.as_posix()}" SHELL=/', "NoNewPrivileges=yes", "WantedBy=multi-user.target"):
            self.assertIn(line, unit)
        self.assertRegex(self.calls(), r"(?s)useradd --system.* junior-restaurant\n.*chown -R junior-restaurant:junior-restaurant .*\n.*enable --quiet.*\nsystemctl restart")
        self.assertIn("started with link", said)

        (app / "restaurant/old.py").write_text("", encoding="utf-8")
        (app / "data").mkdir()
        (app / "data/mine.txt").write_text("mine", encoding="utf-8")
        (home / "data/settings.json").write_text('{"language": "fr"}', encoding="utf-8")
        code, said = self.run_setup()  # Again, over the one that is there.
        self.assertEqual((code, (app / "restaurant/old.py").exists(), (app / "data/mine.txt").read_text(encoding="utf-8")), (0, False, "mine"), said)
        self.assertEqual((home / "data/settings.json").read_text(encoding="utf-8"), '{"language": "fr"}')
        self.assertNotIn("useradd", self.calls())

        setup = root / "usr/local/lib/junior-ai-restaurant/setup.sh"
        code, said = self.run_setup("--uninstall", script=setup)
        self.assertEqual((code, app.exists(), setup.exists(), (home / "data/settings.json").exists()), (0, False, False, True), said)
        self.assertIn("still in", said)
        shutil.copyfile(self.source / "setup/linux.sh", setup.parent.parent / "again.sh")
        code, said = self.run_setup("--uninstall", "--purge", script=setup.parent.parent / "again.sh")
        self.assertEqual((code, home.exists()), (0, False), said)
        self.assertIn("userdel junior-restaurant", self.calls())

    def test_only_for_one_user(self):
        self.fake_command(self.source)
        code, said = self.run_setup(root=False, SSH_CONNECTION="1 2 3 4")
        self.assertEqual(code, 0, said)
        base, home = self.home / "home/.local/share/junior-ai-restaurant", self.home / "home"
        unit = (home / ".config/systemd/user/junior-ai-restaurant.service").read_text(encoding="utf-8")
        self.assertNotIn("User=", unit)
        self.assertIn("WantedBy=default.target", unit)
        self.assertRegex(self.calls(), r"(?s)systemctl --user enable --quiet.*systemctl --user restart.*loginctl enable-linger")
        self.assertFalse((home / ".local/share/applications").exists())
        self.assertIn("started with link", said)

        code, said = self.run_setup("--language", "ja", root=False, DISPLAY=":0")  # The same user at a desktop.
        self.assertEqual(code, 0, said)
        self.language(base / "data", "ja")
        entry = (home / ".local/share/applications/junior-ai-restaurant.desktop").read_text(encoding="utf-8")
        self.assertIn('/.local/bin/junior-restaurant" open\n', entry)
        calls = self.calls()
        self.assertNotIn("restart", calls)
        self.assertIn("nohup", calls)

    def test_the_download_has_to_be_signed(self):
        from .test_updates import D, N
        self.fake_command(self.source)
        with zipfile.ZipFile(archive := io.BytesIO(), "w") as content:
            for path in self.source.rglob("*"):
                if path.is_file():
                    content.write(path, "Junior-AI-Restaurant/" + path.relative_to(self.source).as_posix())
            content.writestr("Junior-AI-Restaurant/start.pyw.txt", "extra")
        about = json.dumps({"no": 8, "ozet": hashlib.sha256(archive.getvalue()).hexdigest()}).encode()
        signed = about + b"\n%x\n" % pow(self.block(about, N), D, N)
        script = (ROOT / "setup/linux.sh").read_text(encoding="utf-8")
        script = re.sub(r"KEY = int\(.*?, 16\)", f"KEY = {N}", script, flags=re.S)
        for name, manifest, zipped, wanted in (("bad", signed.replace(b'"no": 8', b'"no": 9'), archive.getvalue(), "not signed"), ("half", signed, archive.getvalue()[:-9], "incomplete"),
                                               ("none", None, None, "did not work"), ("good", signed, archive.getvalue(), "")):
            address = self.publish(surum__txt=manifest, **{"Junior-AI-Restaurant__zip": zipped})
            install = self.home / "install.sh"
            install.write_text(re.sub(r"^ADDRESS=.*$", f"ADDRESS={address}", script, flags=re.M), encoding="utf-8", newline="\n")
            code, said = self.run_setup(root=False, script=install, PRETEND_ID="1000")
            there = (self.home / "home/.local/share/junior-ai-restaurant/app/restaurant/version.json").exists()
            if wanted:
                self.assertEqual((code != 0, wanted in said, there), (True, True, False), (name, said))
            else:
                self.assertEqual((code, there), (0, True), said)

    @staticmethod
    def block(data: bytes, n: int) -> int:
        end = bytes.fromhex("003031300d060960864801650304020105000420") + hashlib.sha256(data).digest()
        return int.from_bytes(b"\1" + end.rjust((n.bit_length() + 7) // 8 - 2, b"\xff"), "big")

    def test_a_broken_download_does_nothing(self):
        text = (ROOT / "setup/linux.sh").read_text(encoding="utf-8")
        half = self.home / "install.sh"
        half.write_text(text[:text.rindex("\nmain ")], encoding="utf-8", newline="\n")
        self.assertEqual(self.run_setup(script=half), (0, ""))
        self.assertFalse((self.home / "root/opt").exists())


if __name__ == "__main__":
    unittest.main()
