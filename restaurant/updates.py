"""New versions of the program: looked up on GitHub when the restaurant starts, accepted only with the publisher's signature.

Before the files change the old ones are packed away. The new version has to show its page; if it doesn't, the old one comes back. Chats,
settings and sign-ins are never part of a version. Uses little of the rest of the program, so that it can repair a broken one.
"""
from __future__ import annotations

import contextlib
import functools
import hashlib
import io
import json
import logging
import os
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from typing import Any, Iterable

from . import paths, storage, system
from .errors import Refused
from .i18n import tr, tr_core

ADDRESS = "https://github.com/demirfurkii/Junior-AI-Restaurant/releases/latest/download/"
PACKAGE, MANIFEST = "Junior-AI-Restaurant.zip", "surum.txt"  # The names that versions 1-6 look for.
_AGAIN = 86_400  # Seconds until a version that didn't start is tried once more.
# The public half of the release key. Whoever has the other half can publish; a version that isn't signed with it is not installed.
_KEY = int(
    "d424ada0c914e0f77394fb8371e5cea90c1d72e45212e9d594a554faed2b8d37c9b72d1c460f40e9de225186beaf9fd83519ed297212cf"
    "f9ff670d6626a1f22c15e211d1ed980d0c3887b5d9f40c20692f2c25035208010b7e52791743beb040ec743c5f7acb9c71225c33776463"
    "ae9341c8fb61154258f9f510ce8eb25cbc10856d911751e17ea8ecdc3954748c48b167555c57d08fb0b94f262deedf699e4c67ce5d7f19"
    "18f35d31a75a3644067b22bcabd08833317fdbf34594db8d8e230f533b73b2aa4fa32605c61202e04987bd1ab9b6dce910a23ec3d4fcbf"
    "36821c292de3aaa4e0ab12670d83ac3c50aa9504ddf492a29cc531d30e42ee33beba9aaf616d3f2c9603d71c8ab3d052a68188e67cd8ab"
    "4aff17fd09003086f415835fa8437a18727117baa83b6b809d7fa96db7f6eeed5f3bfce19c4efe3a1a8b65fd943434ccb1c6127ede044d"
    "b3467b48fd7e637bb8c21c8303674b51adb0167239e15e2f75f31e20eb807326d38b131dcd2c61f3ae9730df0e236c25e7d718fe2dbd", 16)
_log = logging.getLogger(__name__)


# --- What is here -------------------------------------------------------------------------------------------------------------

@functools.lru_cache(maxsize=1)
def _version(file: Path) -> dict[str, Any]:
    return json.loads(file.read_text(encoding="utf-8"))


def current() -> dict[str, Any]:
    """{"number", "date", "note", "note_tr"} of this copy."""
    return dict(_version(paths.VERSION))


def _read(name: str) -> dict[str, Any]:
    with contextlib.suppress(OSError, ValueError):
        return storage.read_json(paths.UPDATES / name, {})
    return {}


def state() -> dict[str, Any]:
    """How the last look for a new version went: {"checked", "problem"}"""
    saved = _read("state.json")
    return {"checked": saved.get("checked", 0), "problem": saved.get("problem", ""), "automatic": not reason_against()}


def reason_against() -> str:
    """Why this copy doesn't update itself, or an empty text."""
    if (paths.ROOT / ".git").exists():
        return tr_core("This copy is a git repository; update it with git.")
    if os.environ.get("JUNIOR_NO_UPDATE"):
        return tr_core("Updates are turned off with JUNIOR_NO_UPDATE.")
    if not os.access(paths.ROOT, os.W_OK):
        return tr_core("The program folder can't be written to.")
    return ""


# --- The signature --------------------------------------------------------------------------------------------------------------

def block(data: bytes) -> int:
    """The number that has to come out when the signature is opened (RSA, PKCS#1 v1.5, SHA-256)."""
    end = bytes.fromhex("003031300d060960864801650304020105000420") + hashlib.sha256(data).digest()
    return int.from_bytes(b"\1" + end.rjust((_KEY.bit_length() + 7) // 8 - 2, b"\xff"), "big")


def verify(text: bytes) -> dict[str, Any]:
    """The first line describes the version, the second is its signature. Raises ValueError if they don't belong together."""
    data, _, signature = text.strip().rpartition(b"\n")
    if pow(int(signature, 16), 65537, _KEY) != block(data):
        raise ValueError("signature")
    return json.loads(data)


# --- Installing -----------------------------------------------------------------------------------------------------------------

def look(patient: bool = False) -> dict[str, Any] | None:
    """The published version if it is newer than this one. patient: the computer has just started and may not be online yet."""
    for pause in (5, 10, 0) if patient else (0,):
        try:
            new = verify(system.download(ADDRESS + MANIFEST, 5))
            return new if new["no"] > current()["number"] else None
        except ConnectionError as error:
            if not pause or error.errno not in (6, 7):  # Name not found, no connection.
                raise
        time.sleep(pause)
    return None


def _write(files: dict[str, bytes]) -> None:
    """All of them next to the old ones first, then swap: after a power cut a file is either old or new, never half."""
    for name, content in files.items():
        draft = paths.ROOT / (name + ".new")
        draft.parent.mkdir(parents=True, exist_ok=True)
        with open(draft, "wb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
    for name in files:
        target = paths.ROOT / name
        if target.exists() and not system.WINDOWS:
            (paths.ROOT / (name + ".new")).chmod(target.stat().st_mode & 0o777)
        storage.persist(os.replace, paths.ROOT / (name + ".new"), target)


def _own_files() -> set[str]:
    """What is in the folders that hold nothing but the program."""
    return {path.relative_to(paths.ROOT).as_posix() for folder in ("restaurant", "setup") for path in (paths.ROOT / folder).rglob("*")
            if path.is_file() and "__pycache__" not in path.parts}


def _remove(names: Iterable[str]) -> None:
    for name in names:
        if _safe(name):
            with contextlib.suppress(OSError):
                (paths.ROOT / name).unlink()


def _safe(name: str) -> bool:
    return bool(re.fullmatch(r"[\w.@+-]+(?:/[\w.@+-]+)*", name)) and ".." not in name.split("/") and not name.startswith(("data/", ".git/"))


def install(new: dict[str, Any]) -> None:
    package = system.download(ADDRESS + PACKAGE, 120)
    if hashlib.sha256(package).hexdigest() != new["ozet"]:
        raise ConnectionError(0, tr_core("the download was incomplete"))  # A new version may be going online right now.
    with zipfile.ZipFile(io.BytesIO(package)) as content:
        files = {name.partition("/")[2]: content.read(name) for name in content.namelist() if not name.endswith("/")}
    if not all(map(_safe, files)):
        raise ValueError("names")
    paths.UPDATES.mkdir(parents=True, exist_ok=True)
    old = _own_files() | {name for name in files if (paths.ROOT / name).exists()}
    with zipfile.ZipFile(paths.UPDATES / "previous.zip", "w", zipfile.ZIP_DEFLATED) as kept:
        for name in sorted(old):
            kept.write(paths.ROOT / name, name)
    storage.write_json(paths.UPDATES / "trial.json", {"number": new["no"], "added": sorted(files.keys() - old)})
    _write(files)
    _remove(old - files.keys())  # Files the new version no longer has.
    _version.cache_clear()
    _try_start()


def _try_start() -> None:
    """The new files have to be able to show a page at all, with empty data. Whether they get along with the user's data shows at the real start."""
    environment = {name: value for name, value in os.environ.items() if not name.startswith("JUNIOR_")} | {"PYTHONDONTWRITEBYTECODE": "1"}
    done = subprocess.run([sys.executable, "-X", "utf8", "-m", "restaurant", "test-start"], cwd=paths.ROOT, env=environment, stdin=subprocess.DEVNULL,
                          capture_output=True, encoding="utf-8", errors="replace", timeout=90, **system.QUIET)
    if done.returncode:
        _log.error("Test start: %s", (done.stderr or done.stdout)[-2000:])
        raise RuntimeError(tr_core("it did not pass its test start"))


def on_trial() -> int:
    """The number of a new version that hasn't shown yet that it works, or 0."""
    return _read("trial.json").get("number", 0)


def available() -> dict[str, Any] | None:
    """For the page: {"number", "date", "note", "note_tr"} of a newer version, or None."""
    if against := reason_against():
        raise Refused(against)
    try:
        new = look()
    except Exception as error:
        raise Refused(tr("The new version was not installed: {0}.", _reason(error))) from error
    _note(checked=int(time.time()), problem="")
    return {"number": new["no"], **{name: str(new.get(name, "")) for name in ("date", "note", "note_tr")}} if new else None


def confirm() -> None:
    """The new version works."""
    (paths.UPDATES / "trial.json").unlink(missing_ok=True)


def undo() -> None:
    """Back to the version before. If that fails the mark stays and the next start tries again."""
    number = on_trial()
    with zipfile.ZipFile(paths.UPDATES / "previous.zip") as kept:
        _write({name: kept.read(name) for name in kept.namelist()})
    _remove(_read("trial.json").get("added", []))
    _version.cache_clear()
    confirm()
    _note(problem=tr("Version {0} did not start on this computer.", number), failed=number, again=int(time.time()) + _AGAIN)
    _log.warning("Version %s did not start; the version before it is back", number)


def _note(**changes: Any) -> None:
    storage.write_json(paths.UPDATES / "state.json", {**_read("state.json"), **changes})


def _reason(error: Exception) -> str:
    if isinstance(error, ConnectionError):
        return tr("the internet could not be reached") if error.errno in (6, 7, 28) else error.strerror or str(error)
    return tr_core("its signature doesn't match") if isinstance(error, ValueError) else str(error) or type(error).__name__


def prepare(patient: bool = False) -> int:
    """At every start: undo a version that didn't come up, install a new one if there is one. Never raises.

    Returns the number of the version that is there now if it is another one than before; then the program has to start anew.
    """
    if reason_against():
        return 0
    installed = 0
    try:
        if on_trial():
            undo()
            return current()["number"]
        _note(checked=int(time.time()), problem="")
        new, saved = look(patient), _read("state.json")
        if new and new["no"] == saved.get("failed") and time.time() < saved.get("again", 0):
            _note(problem=tr("Version {0} did not start on this computer.", new["no"]))
        elif new:
            install(new)
            installed = new["no"]
            _log.info("Version %s is installed", installed)
    except Exception as error:
        reason = _reason(error)
        _log.warning("No update: %s", reason)
        with contextlib.suppress(Exception):
            if on_trial():
                undo()
            _note(problem=tr("The new version was not installed: {0}.", reason))
    return installed
