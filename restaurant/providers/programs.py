"""The programs of the AI services on this computer: Claude Code, Codex and Antigravity."""
from __future__ import annotations

import hashlib
import threading
from pathlib import Path

from .. import paths, storage, system
from ..errors import Hopeless, Postponed
from ..i18n import tr, tr_core

NAMES = {"claude": "Claude Code", "agy": "Antigravity", "codex": "Codex"}
_lock = threading.Lock()


def fingerprint(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while block := file.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


def path_of(name: str) -> Path:
    """The program, if it is here and really comes from its publisher. It updates itself, so every new version is checked once."""
    path = system.find_program(name)
    if not path:
        raise Postponed(tr("{0} was not found on this computer.", NAMES[name]))
    known_file = paths.DATA / "programs.json"
    try:
        info = path.stat()
        mark = [str(path), info.st_size, info.st_mtime_ns]
        known = storage.read_json(known_file, {})
        if known.get(name, {}).get("mark") == mark:
            return path
        print_ = fingerprint(path)
    except OSError:
        raise Postponed(tr("{0} can't be opened right now, it may be updating. Try again in a moment.", NAMES[name])) from None
    except ValueError:
        known, print_ = {}, fingerprint(path)
    if known.get(name, {}).get("fingerprint") != print_ and not system.is_genuine(name, path):
        raise Hopeless(tr_core("{0}: it could not be verified that this program comes from its publisher, so it was not run.", NAMES[name]))
    with _lock:
        storage.write_json(known_file, {**storage.read_json(known_file, {}), name: {"mark": mark, "fingerprint": print_}})
    return path


def scratch(name: str) -> Path:
    """An empty folder to run in: a program that only answers text must not find a project or its settings there."""
    folder = paths.SCRATCH / name
    folder.mkdir(parents=True, exist_ok=True)
    if any(folder.iterdir()):
        raise Postponed(tr_core("The folder {0} has to be empty.", folder))
    return folder


def environment(path: Path) -> dict[str, str]:
    """The minimal environment; an interpreter that was installed next to the program can be found."""
    values = system.minimal_environment()
    if not system.WINDOWS:
        values["PATH"] = f"{path.parent}:{values['PATH']}"
    return values
