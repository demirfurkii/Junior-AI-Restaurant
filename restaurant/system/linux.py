"""Linux: systemd, a browser if there is a desktop, and file permissions instead of signatures."""
from __future__ import annotations

import fcntl
import hashlib
import os
import shlex
import shutil
import ssl
import stat
import subprocess
import sys
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from typing import Callable

from .. import paths

__all__ = ["QUIET", "kill_tree", "minimal_environment", "test_environment", "find_program", "is_genuine", "join_command", "lock",
           "protect", "unprotect", "restrict", "download", "root_certificate", "autostart", "register", "has_screen", "show_window",
           "window_open", "browser", "browser_profile", "start_piped", "tell", "choose_folder", "drive_folders", "shell_command", "open_command",
           "open_terminal", "show_file", "desktop_icon", "start_ollama"]

QUIET = {"start_new_session": True}
SERVICE = "junior-ai-restaurant.service"
# A service gets a very short PATH from systemd; the installers of the AI programs use these folders.
FOLDERS = ("~/.local/bin", "~/bin", "/usr/local/bin", "/usr/bin", "/bin", "/snap/bin", "~/.npm-global/bin", "~/.volta/bin", "~/.bun/bin",
           "~/.claude/local")


def _program_folders() -> list[str]:
    nvm = sorted(Path.home().glob(".nvm/versions/node/*/bin"), reverse=True)
    return [*os.environ.get("PATH", "").split(os.pathsep), *(str(Path(folder).expanduser()) for folder in FOLDERS), *map(str, nvm)]


def kill_tree(process: subprocess.Popen) -> None:
    try:
        os.killpg(process.pid, 9)
    except ProcessLookupError:
        pass
    process.wait()


def minimal_environment() -> dict[str, str]:
    names = ("HOME", "USER", "LOGNAME", "SHELL", "LANG", "LC_ALL", "TMPDIR", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME",
             "XDG_STATE_HOME", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS", "SSL_CERT_FILE", "SSL_CERT_DIR", "HTTPS_PROXY",
             "HTTP_PROXY", "NO_PROXY", "https_proxy", "http_proxy", "no_proxy")
    path = os.pathsep.join(dict.fromkeys(folder for folder in _program_folders() if folder))
    return {name: os.environ[name] for name in names if name in os.environ} | {"PATH": path}


def test_environment(environment: dict[str, str], folder: str) -> dict[str, str]:
    environment.setdefault("PYTHONUSERBASE", str(Path.home() / ".local"))
    return environment | {"XDG_CONFIG_HOME": folder, "XDG_DATA_HOME": folder, "XDG_CACHE_HOME": folder, "XDG_STATE_HOME": folder}


def find_program(name: str) -> Path | None:
    path = shutil.which(name, path=os.pathsep.join(filter(None, _program_folders())))
    return Path(path) if path else None


def is_genuine(name: str, path: Path) -> bool:
    """Linux programs carry no signature. The program and its folder must belong to root or to this user and be closed to others."""
    path = path.resolve()
    return all(info.st_uid in (0, os.getuid()) and not info.st_mode & stat.S_IWOTH for info in (path.stat(), path.parent.stat()))


join_command = shlex.join


def lock(file) -> bool:
    try:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def protect(data: bytes) -> bytes:
    """A server has no key store that opens without a person; the file itself is closed to everyone else, see restrict()."""
    return data


unprotect = protect


def restrict(path: Path) -> None:
    path.chmod(0o600)


def download(url: str, seconds: int, limit: int = 20_000_000) -> bytes:
    try:
        with urllib.request.urlopen(url, timeout=seconds, context=ssl.create_default_context()) as answer:
            data = answer.read(limit + 1)
    except urllib.error.HTTPError as error:
        error.close()
        raise ConnectionError(error.code, f"HTTP {error.code}") from None
    except OSError as error:
        raise ConnectionError(7, "") from error
    if len(data) > limit:
        raise ConnectionError(63, "too large")
    return data


def root_certificate(origin: str) -> None:
    """Linux keeps all root certificates in one bundle; there is nothing to load."""


def _systemctl(*arguments: str) -> subprocess.CompletedProcess:
    return subprocess.run(["systemctl", "--user", *arguments, SERVICE], capture_output=True, text=True, timeout=20)


def autostart(on: bool | None = None) -> bool | None:
    """Only for the service of this user. A system service belongs to the administrator and can't be changed from here."""
    if not shutil.which("systemctl") or not (Path.home() / ".config/systemd/user" / SERVICE).exists():
        return None
    try:
        if on is not None:
            _systemctl("enable" if on else "disable")
        return _systemctl("is-enabled").returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return None


def register(number: int) -> None:
    """There is no such list, and setup/linux.sh has made the command."""


def has_screen() -> bool:
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")) and not os.environ.get("SSH_CONNECTION")


def show_window(url: str, title: str, color: str = "", only_front: bool = False) -> None:
    webbrowser.open(url)


def window_open() -> bool | None:
    """The page is a tab in the user's own browser; whether it is still open can only be told from its requests."""
    return None


def browser() -> Path | None:
    names = ("google-chrome", "microsoft-edge", "brave-browser", "chromium", "chromium-browser")
    return next(filter(None, map(find_program, names)), None)


def browser_profile() -> Path:
    """Outside the data folder, so that its cookies are in no copy of it. The name keeps copies of the restaurant apart."""
    return Path.home() / ".local/share/junior-ai-restaurant-browser" / hashlib.sha256(str(paths.DATA).encode()).hexdigest()[:8] / "browser-profile"


def start_piped(line: list[str]) -> tuple[int, int, Callable[[], object]]:
    """A browser that is controlled through a pipe: (what it says, what it is told, waits for its end). It expects its ends as 3 and 4."""
    (its_in, tell), (hear, its_out) = os.pipe(), os.pipe()
    ends = [fcntl.fcntl(end, fcntl.F_DUPFD_CLOEXEC, 10) for end in (its_in, its_out)]
    try:
        begun = os.posix_spawn(line[0], line, os.environ, file_actions=[(os.POSIX_SPAWN_DUP2, end, place) for end, place in zip(ends, (3, 4))])
    except OSError:
        os.close(tell), os.close(hear)
        raise
    finally:
        for end in (its_in, its_out, *ends):
            os.close(end)
    return hear, tell, lambda: os.waitpid(begun, 0)


def tell(title: str, text: str) -> None:
    print(f"{title}: {text}", file=sys.stderr)
    if has_screen() and (program := shutil.which("notify-send")):
        subprocess.run([program, title, text], timeout=20)


def choose_folder(start: str, title: str) -> str | None:
    """The page has its own folder list, which also works over SSH."""
    return None


def drive_folders() -> list[Path]:
    """There is no official Drive program for Linux; these are the usual places of rclone, Insync and similar programs."""
    return [Path.home() / name for name in ("Google Drive", "GoogleDrive", "google-drive", "gdrive", "Insync")]


_OPEN = r"""w=$1
if [ -z "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then echo "This computer has no screen, so nothing can be opened on it."; exit 1; fi
case $w in www.*|*.com|*.org|*.net|*.com/*|*.org/*|*.net/*) [ -e "$w" ] || case $w in *://*) ;; *) w=https://$w;; esac;; esac
case $w in http://*|https://*|mailto:*) xdg-open "$w" >/dev/null 2>&1 & echo "Opened: $w"; exit 0;; esac
if [ -e "$w" ]; then xdg-open "$w" >/dev/null 2>&1 & echo "Opened: $w"; exit 0; fi
IFS=:
for d in "$HOME/.local/share" ${XDG_DATA_DIRS:-/usr/local/share:/usr/share}; do
  for f in "$d"/applications/*.desktop; do
    if [ -f "$f" ] && grep -i '^Name=' "$f" | head -n 1 | grep -qiF -- "$w"; then
      n=${f##*/}; gtk-launch "${n%.desktop}" >/dev/null 2>&1 && { echo "Opened: $w"; exit 0; }
    fi
  done
done
if command -v "$w" >/dev/null 2>&1; then "$w" >/dev/null 2>&1 & echo "Opened: $w"; exit 0; fi
echo "There is no program with this name."; exit 1"""


def shell_command(text: str) -> tuple[list[str], dict[str, str]]:
    return ["/bin/sh", "-c", text], {}


def open_command(what: str) -> tuple[list[str], dict[str, str]]:
    return ["/bin/sh", "-c", _OPEN, "sh", what], {}


def show_file(path: Path) -> None:
    subprocess.Popen(["xdg-open", str(path.parent)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def open_terminal(line: list[str]) -> bool:
    return False


def desktop_icon(name: str, arguments: str) -> None:
    folder = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "applications"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "junior-ai-restaurant-server.desktop").write_text(
        f'[Desktop Entry]\nType=Application\nName={name}\nExec="{sys.executable}" "{paths.ROOT / "start.pyw"}" {arguments}\n'
        f'Icon={paths.WEB / "icon.png"}\nTerminal=false\n', encoding="utf-8")


def start_ollama() -> bool:
    program = find_program("ollama")
    if not program:
        return False
    subprocess.Popen([str(program), "serve"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **QUIET)
    return True
