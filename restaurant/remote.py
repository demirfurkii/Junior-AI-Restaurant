"""The restaurant on a server of the user: set up from this computer with one login, and opened in a window here.

The program that runs here is sent over SSH as it is, so nothing has to be downloaded on the server. Only ssh itself asks for the password and
sees it. For later, a key is made that can do two things on the server: get a one-time address, and reach the page.
"""
from __future__ import annotations

import re
import socket
import subprocess
import tarfile
import tempfile
import time
from pathlib import Path

from . import i18n, paths, process, settings, system
from .errors import Refused
from .i18n import tr, tr_core

_PARTS = ("restaurant", "setup", "restoran", "start.pyw", "LICENSE", "README.md", "README.tr.md")
_PORT, HERE = 8765, 18765
_ADDRESS = re.compile(r"([A-Za-z_][\w.-]{0,31})@([A-Za-z0-9][A-Za-z0-9.-]{0,252})(?::(\d{1,5}))?")
# Runs on the server. The package comes on the input; {key} and {language} contain no character with a meaning for the shell.
_SETUP = """set -e
d=$(mktemp -d); trap 'rm -rf "$d"' EXIT
tar -xzf - -C "$d"
sh "$d/setup/linux.sh" --language {language} --service </dev/null
if [ "$(id -u)" = 0 ]; then c=/usr/local/bin/junior-restaurant; else c=$HOME/.local/bin/junior-restaurant; fi
mkdir -p "$HOME/.ssh"; chmod 700 "$HOME/.ssh"; f=$HOME/.ssh/authorized_keys; touch "$f"; chmod 600 "$f"
grep -qF '{key}' "$f" || printf '\\n%s\\n' "restrict,port-forwarding,permitopen=\\"127.0.0.1:{port}\\",command=\\"$c link\\" {key}" >> "$f"
"""


def read_address(text: str) -> tuple[str, int]:
    """("user@server", port) of "user@server" or "user@server:2222"."""
    found = _ADDRESS.fullmatch(text.strip())
    if not found or not 0 < int(found[3] or 22) < 65536:
        raise Refused(tr("Write the address as user@server, for example root@example.com."))
    return f"{found[1]}@{found[2]}", int(found[3] or 22)


def _ssh(name: str = "ssh") -> list[str]:
    path = system.find_program(name)
    if not path:
        raise Refused(tr("The program ssh was not found. On Windows it is an optional feature called OpenSSH Client."))
    return [str(path)]


def _key() -> Path:
    return paths.DATA / "server-key"


def _public_key() -> str:
    key = _key()
    if not key.exists():
        key.parent.mkdir(parents=True, exist_ok=True)
        done = process.run([*_ssh("ssh-keygen"), "-q", "-t", "ed25519", "-N", "", "-C", "junior-ai-restaurant", "-f", key], seconds=30)
        if done.code:
            raise Refused(done.errors.strip())
        system.restrict(key)
    return " ".join(key.with_name(key.name + ".pub").read_text(encoding="ascii").split()[:2])


def _pack(file: Path) -> None:
    def clean(one: tarfile.TarInfo) -> tarfile.TarInfo | None:
        if "__pycache__" in one.name:
            return None
        one.uid = one.gid = 0
        one.uname = one.gname = ""
        return one
    with tarfile.open(file, "w:gz") as package:
        for name in _PARTS:
            if name == "restoran":  # In the usual copy the chats of old versions are in there too.
                for shim in ("salon.py", "sunucu.py"):
                    package.add(paths.ROOT / name / shim, f"{name}/{shim}", filter=clean)
            elif (paths.ROOT / name).exists():
                package.add(paths.ROOT / name, name, filter=clean)


def install(address: str) -> None:
    """In a terminal, because ssh may ask for the password there."""
    target, port = read_address(address)
    script = _SETUP.format(key=_public_key(), language=i18n.code(), port=_PORT)
    print(tr_core("The restaurant is being set up on {0}. If you are asked for a password, it is the one of the server; only ssh sees it.", target) + "\n", flush=True)
    with tempfile.TemporaryDirectory() as folder:
        package = Path(folder) / "package.tgz"
        _pack(package)
        with package.open("rb") as source:
            code = subprocess.run([*_ssh(), "-p", str(port), "-o", "ConnectTimeout=20", target, script], stdin=source).returncode
    if code:
        raise Refused(tr_core("The setup on the server did not finish (code {0}). What went wrong is written above.", code))
    settings.save(server=address.strip())


def _with_key(address: str) -> list[str]:
    target, port = read_address(address)
    return [*_ssh(), "-i", str(_key()), "-p", str(port), "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes", "-o", "ConnectTimeout=20",
            "-o", "ServerAliveInterval=20", "-o", "ServerAliveCountMax=3", "-o", "ExitOnForwardFailure=yes", target]


def _answers(port: int) -> bool:
    with socket.socket() as one:
        one.settimeout(1)
        return one.connect_ex(("127.0.0.1", port)) == 0


def _tunnel(line: list[str]) -> subprocess.Popen:
    tunnel = process.start([*line[:-1], "-N", "-L", f"127.0.0.1:{HERE}:127.0.0.1:{_PORT}", line[-1]], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.monotonic() + 30
    while not _answers(HERE):
        if tunnel.poll() is not None or time.monotonic() > end:
            system.kill_tree(tunnel)
            raise Refused(tr("The server can't be reached. Is it running, and does it let this computer in over SSH?"))
        time.sleep(0.3)
    return tunnel


def open_window() -> int:
    """The restaurant of the server in a window on this computer. The connection lasts as long as the window."""
    address = settings.load()["server"]
    if not address:
        raise Refused(tr("No server has been set up yet."))
    line, title = _with_key(address), f"Junior AI Restaurant · {address}"
    paths.use(paths.DATA / "server")  # A window of its own, beside the one of this computer's restaurant.
    if _answers(HERE):
        system.show_window(f"http://127.0.0.1:{HERE}/", title, settings.DEFAULTS["frame"])
        return 0
    asked = process.run(line, seconds=60)
    code = re.search(r"#k=([\w.~-]+)", asked.output)
    if not code:
        raise Refused(tr("The server can't be reached. Is it running, and does it let this computer in over SSH?") + "\n" + asked.errors.strip()[-300:])
    tunnel = _tunnel(line)
    try:
        system.show_window(f"http://127.0.0.1:{HERE}/#k={code[1]}", title, settings.DEFAULTS["frame"])
        end = time.time() + 30
        while time.time() < end:
            time.sleep(1)
            if system.window_open() is not False:
                end = time.time() + 5
            if tunnel.poll() is not None:  # The computer slept, or the network was gone.
                try:
                    tunnel = _tunnel(line)
                except Refused:
                    time.sleep(5)
        return 0
    finally:
        if tunnel.poll() is None:
            system.kill_tree(tunnel)
