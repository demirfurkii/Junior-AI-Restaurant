"""Installing the programs of the AI services and signing in to them from the page, also on a server without a screen.

Nothing here is required: the restaurant works with any one of these services, or with API models only. The programs come from their
publishers' own installers, and every user signs in on the publisher's own page; the restaurant never sees a password.
"""
from __future__ import annotations

import contextlib
import logging
import os
import re
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterator

from . import codemap, process, system, team
from .errors import Billed, Hopeless, KitchenError, Postponed, Refused, SignedOut
from .i18n import later, tr
from .providers import claude, ollama

_FRESH = 60  # Seconds a check stays valid.
_LONGEST_INSTALL, _LONGEST_SIGN_IN = 3600, 900
_CONTROL = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\^_])|\r(?!\n)|[\x00-\x08\x0b\x0c\x0e-\x1f]")
_LINK = re.compile(r"https://[^\s\"'<>\x1b]+")
_CODE = re.compile(r"\b[A-Z0-9]{4,5}-[A-Z0-9]{4,5}\b")
_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Service:
    name: str
    program: str
    member: str  # Whose check tells whether the account works.
    plan: str  # What the user needs for it.
    megabytes: int  # About so much is downloaded.
    windows: str  # The publisher's installer.
    linux: str
    sign_in: tuple[str, ...] = ()
    without_screen: tuple[str, ...] = ()  # The same on a server, if it differs.
    asks_code: bool = False  # After signing in the page shows a code that has to be pasted here.
    downloads: tuple[str, ...] = ()  # Where its installer keeps the unfinished file; its size shows the progress.
    needs_root: bool = False  # On Linux.


_TEMP = tempfile.gettempdir().replace("\\", "/")
SERVICES = {
    "claude": Service("Claude", "claude", "sonnet", later("Claude Pro, Max, Team or Enterprise"), 330, "https://claude.ai/install.ps1", "https://claude.ai/install.sh",
                      ("auth", "login", "--claudeai"), asks_code=True, downloads=("~/.claude/downloads/claude-*",)),
    "openai": Service("ChatGPT", "codex", "gpt", later("ChatGPT Plus, Pro or Team"), 210, "https://chatgpt.com/codex/install.ps1", "https://chatgpt.com/codex/install.sh",
                      ("login",), ("login", "--device-auth"), downloads=(f"{_TEMP}/codex-install-*/*", f"{_TEMP}/tmp.*/codex-*")),
    "google": Service("Google", "agy", "antigravity", later("Google AI Pro or Ultra"), 340, "https://antigravity.google/cli/install.ps1", "https://antigravity.google/cli/install.sh",
                      ("login",), asks_code=True, downloads=("~/.cache/antigravity/staging/*", "~/AppData/Local/antigravity/staging/*")),
    "local": Service("Ollama", "ollama", "", "", 2100, "https://ollama.com/install.ps1", "https://ollama.com/install.sh", downloads=(f"{_TEMP}/OllamaSetup.exe",), needs_root=True),
}
# Small models that did well in our own test: name -> (download in GB, graphics memory they need in GB).
LOCAL_MODELS = {"qwen3.5:4b": (3.3, 4), "gemma3:4b": (3.4, 6), "qwen3:8b": (5.2, 8)}
CODE_MAP = "codemap"  # The name of its job.


@dataclass
class Job:
    """An installation or a sign-in that is going on."""
    kind: str
    begun: float = field(default_factory=time.time)
    lines: list[str] = field(default_factory=list)
    link: str = ""  # The page where the user signs in.
    code: str = ""  # What has to be typed there.
    asks: bool = False  # The program waits for a code from the user.
    done: float = 0.0  # 0 to 1, if it can be told.
    problem: str = ""
    over: bool = False
    cancelled: bool = False
    write: Callable[[str], None] | None = None

    def show(self) -> dict[str, Any]:
        return {"kind": self.kind, "seconds": int(time.time() - self.begun), "link": self.link, "code": self.code, "asks": self.asks, "done": round(self.done, 3),
                "problem": self.problem, "over": self.over, "last": self.lines[-1][:200] if self.lines else ""}


_jobs: dict[str, Job] = {}
_known: dict[str, tuple[float, dict[str, Any]]] = {}
_lock = threading.RLock()


# --- How things are -------------------------------------------------------------------------------------------------------------

def forget(name: str) -> None:
    """Look again next time."""
    _known.pop(name, None)
    if name == "claude":
        claude.forget_sign_in()


def _look(name: str) -> dict[str, Any]:
    if system.find_program(SERVICES[name].program) is None:
        return {"state": "missing", "text": ""}
    if name == "local":
        try:
            ollama.call("/api/version", seconds=3)
        except Postponed:
            return {"state": "closed", "text": tr("It starts by itself when a local model is needed."), "models": []}
        return {"state": "ready", "text": "", "models": [{"name": model["name"], "gb": round(model.get("size", 0) / 1e9, 1)} for model in ollama.installed()]}
    try:
        problem = team.check(team.known()[SERVICES[name].member])
        return {"state": "ready", "text": problem}  # Only its quota is used up for now.
    except SignedOut:
        return {"state": "signed_out", "text": ""}
    except Billed as error:
        return {"state": "billed", "text": str(error)}
    except Hopeless as error:
        return {"state": "unusable", "text": str(error)}
    except Postponed as error:  # Most often it isn't signed in either, but the program doesn't say so.
        return {"state": "signed_out", "text": str(error)}


def _state(name: str, fresh: bool) -> dict[str, Any]:
    looked, state = _known.get(name, (0.0, {}))
    if fresh or time.monotonic() - looked > _FRESH or not looked:
        if fresh:
            forget(name)
        state = _look(name)
        _known[name] = time.monotonic(), state
    return state


def _by_hand(name: str) -> str:
    """The command for the administrator if we can't install it ourselves."""
    service = SERVICES[name]
    return f"curl -fsSL {service.linux} | {'sh' if name in ('local', 'openai') else 'bash'}" if not system.WINDOWS and service.needs_root and os.getuid() else ""


def overview(fresh: bool = False) -> list[dict[str, Any]]:
    with ThreadPoolExecutor(len(SERVICES)) as pool:
        states = dict(zip(SERVICES, pool.map(lambda name: dict(_state(name, fresh)), SERVICES)))
    states["local"]["offers"] = [{"name": model, "title": team.LOCAL_NAMES[model][1], "gb": size, "memory": memory} for model, (size, memory) in LOCAL_MODELS.items()]
    return [{"id": name, "name": service.name, "plan": tr(service.plan) if service.plan else "", "megabytes": service.megabytes, "by_hand": _by_hand(name),
             "source": (service.windows if system.WINDOWS else service.linux).split("/")[2], **states[name],
             "job": job(name)} for name, service in SERVICES.items()]


# --- Running a publisher's program ------------------------------------------------------------------------------------------------

@contextlib.contextmanager
def _conversation(command: list[str], environment: dict[str, str], hear: Callable[[bytes], None]) -> Iterator[tuple[subprocess.Popen, Callable[[str], None]]]:
    """(process, write); hear gets what the program says. On Linux it has a terminal of its own, because some programs only ask their questions in one."""
    if system.WINDOWS:
        running = process.start(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=environment, cwd=Path.home())

        def read() -> bytes:
            return running.stdout.read1(4096)

        def write(text: str) -> None:
            running.stdin.write(text.encode() + b"\n")
            running.stdin.flush()

        def close() -> None:
            running.stdout.close()
            with contextlib.suppress(OSError):
                running.stdin.close()
    else:
        import fcntl
        import pty
        import struct
        import termios
        master, inner = pty.openpty()
        fcntl.ioctl(inner, termios.TIOCSWINSZ, struct.pack("HHHH", 50, 1000, 0, 0))  # Wide, so that a long address stays in one line.
        running = process.start(command, stdin=inner, stdout=inner, stderr=inner, env=environment | {"TERM": "dumb"}, cwd=Path.home())
        os.close(inner)

        def read() -> bytes:
            try:
                return os.read(master, 4096)
            except OSError:  # Linux reports the end of a terminal as an error.
                return b""

        def write(text: str) -> None:
            os.write(master, text.encode() + b"\r")

        def close() -> None:
            os.close(master)

    def listen() -> None:
        while piece := read():
            hear(piece)
    listener = threading.Thread(target=listen, daemon=True)
    listener.start()
    try:
        yield running, write
    finally:
        if running.poll() is None:
            system.kill_tree(running)
        listener.join(3)
        if not listener.is_alive():  # Otherwise something the program left behind still holds the other end.
            close()


def _reader(job: Job, asks_code: bool) -> Callable[[bytes], None]:
    """Picks out of a program's words what the user needs: its last lines and, for a sign-in, the address and the code."""
    rest = ""

    def hear(piece: bytes) -> None:
        nonlocal rest
        *lines, rest = _CONTROL.sub("", rest + piece.decode("utf-8", "replace")).split("\n")
        for line in filter(None, (one.strip() for one in [*lines, rest])):
            if not job.lines or line != job.lines[-1]:
                job.lines = [*job.lines[-60:], line]
            if job.kind == "sign_in":
                # The longest address is the one to sign in at; those of help pages are short.
                if (link := _LINK.search(line)) and len(link[0]) > len(job.link):
                    job.link, job.asks = link[0], asks_code
                if not asks_code and (code := _CODE.search(line)):
                    job.code = code[0]
    return hear


def _run(name: str, job: Job, command: list[str], seconds: float) -> int:
    environment = process.clean_environment() | {"CODEX_NON_INTERACTIVE": "1", "NO_COLOR": "1"}
    if not system.WINDOWS:
        environment |= {"PATH": system.minimal_environment()["PATH"]}
    with _conversation(command, environment, _reader(job, SERVICES[name].asks_code)) as (running, write):
        job.write = write
        end = time.monotonic() + seconds
        while running.poll() is None:
            if job.cancelled:
                raise Refused(tr("Cancelled."))
            if time.monotonic() > end:
                raise Refused(tr("Nobody signed in for 15 minutes.") if job.kind == "sign_in" else tr("It took too long and was stopped."))
            if job.kind == "install":
                job.done = max(job.done, _downloaded(SERVICES[name], job.begun))
            time.sleep(0.4)
        job.write = None
        return running.returncode


def _downloaded(service: Service, since: float) -> float:
    biggest = 0
    for pattern in service.downloads:
        path = Path(pattern).expanduser()
        base = Path(path.anchor)
        with contextlib.suppress(OSError, ValueError, NotImplementedError):
            for file in base.glob(path.relative_to(base).as_posix()):
                info = os.stat(file)  # Not the size in the folder's list, which Windows updates late.
                if info.st_mtime >= since - 5 and file.is_file():
                    biggest = max(biggest, info.st_size)
    return min(0.98, biggest / 1e6 / service.megabytes)


# --- Jobs -------------------------------------------------------------------------------------------------------------------------

def start(name: str, action: str) -> None:
    """install, sign_in or, for Ollama, "model <name>"."""
    if name not in SERVICES:
        raise Refused(tr("Unknown service."))
    model = action.removeprefix("model ") if action.startswith("model ") else ""
    if action not in ("install", "sign_in") and not (model and name == "local" and re.fullmatch(r"[\w./:-]{1,100}", model)):
        raise Refused(tr("Unknown service."))
    if action == "install" and (command := _by_hand(name)):
        raise Refused(tr("This needs the administrator of the computer. Run it in a terminal: {0}", command))
    work = {"install": _install, "sign_in": _sign_in}.get(action) or (lambda one, job: _pull(job, model))
    _begin(name, "model" if model else action, lambda job: work(name, job))


def install_code_map() -> None:
    """The one built-in plugin that needs something from outside."""
    _begin(CODE_MAP, "install", lambda job: codemap.install(lambda: job.cancelled))


def job(name: str) -> dict[str, Any] | None:
    return _jobs[name].show() if name in _jobs else None


def installing() -> bool:
    """Something is being fetched. A sign-in doesn't count, it only waits for the user."""
    return any(not job.over and job.kind != "sign_in" for job in list(_jobs.values()))


def _begin(name: str, kind: str, work: Callable[[Job], None]) -> None:
    with _lock:
        if name in _jobs and not _jobs[name].over:
            return
        job = _jobs[name] = Job(kind)

    def run() -> None:
        try:
            work(job)
        except KitchenError as error:
            job.problem = "" if job.cancelled else str(error)
        except Exception as error:
            _log.exception("%s: %s failed", name, job.kind)
            job.problem = str(error) or type(error).__name__
        finally:
            job.asks, job.write = False, None
            team.forget_checks()
            forget(name)
            if job.cancelled or not job.problem:
                _jobs.pop(name, None)
            job.over = True
    threading.Thread(target=run, daemon=True, name=f"{name} {job.kind}").start()


def answer(name: str, text: str) -> None:
    """The code the user has pasted."""
    job, code = _jobs.get(name), text.strip()
    if not job or not job.write or not code or re.search(r"\s", code):
        raise Refused(tr("The program is no longer waiting for a code. Start the sign-in again."))
    job.asks = False
    job.write(code)


def cancel(name: str) -> None:
    job = _jobs.get(name)
    if job and not job.over:
        job.cancelled = True
    else:
        _jobs.pop(name, None)


def _install(name: str, job: Job) -> None:
    service = SERVICES[name]
    if system.WINDOWS:
        script = ("$ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol='Tls12'; "
                  f"$s = Invoke-RestMethod {service.windows}; Invoke-Expression $s")
        code = _run(name, job, ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script], _LONGEST_INSTALL)
    else:
        with tempfile.TemporaryDirectory() as folder:  # Fetched completely before it starts: half a script must not run.
            file = Path(folder) / "install.sh"
            file.write_bytes(system.download(service.linux, 60, 2_000_000))
            first = file.read_text(encoding="utf-8", errors="replace").partition("\n")[0]
            code = _run(name, job, ["bash" if "bash" in first else "sh", str(file)], _LONGEST_INSTALL)
    team.forget_checks()
    if system.find_program(SERVICES[name].program) is None:
        raise Refused(tr("{0} could not be installed. Check your internet connection and try again.", service.name)
                      + (f"\n{' '.join(job.lines[-3:])}"[:600] if code and job.lines else ""))
    if name == "local":
        ollama.start()


def _sign_in(name: str, job: Job) -> None:
    service, program = SERVICES[name], system.find_program(SERVICES[name].program)
    if not program or not service.sign_in:
        raise Refused(tr("Install it first."))
    arguments = service.sign_in if system.has_screen() or not service.without_screen else service.without_screen
    _run(name, job, [str(program), *arguments], _LONGEST_SIGN_IN)
    forget(name)
    state = _state(name, fresh=True)
    if state["state"] != "ready":
        raise Refused(state["text"] or " ".join(job.lines[-2:]))
    if name in ("openai", "google"):
        with contextlib.suppress(Exception):  # The new models can also come later.
            team.refresh(name)


def _pull(job: Job, model: str) -> None:
    if not ollama.start(stop=lambda: job.cancelled):
        raise Refused(tr("Ollama could not be started."))
    sizes: dict[str, tuple[int, int]] = {}

    def piece(part: dict[str, Any]) -> None:
        if part.get("error"):
            raise Postponed(str(part["error"])[:300])
        job.lines = [str(part.get("status") or "")]
        if part.get("total"):
            sizes[part.get("digest", "")] = part.get("completed", 0), part["total"]
            job.done = sum(done for done, _ in sizes.values()) / max(1, sum(total for _, total in sizes.values()))
    ollama.call("/api/pull", {"model": model}, _LONGEST_INSTALL * 4, lambda: job.cancelled, piece)
    team.refresh_local()
