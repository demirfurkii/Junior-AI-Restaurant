"""Reading and writing the user's JSON files without ever leaving one half-written."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Callable

from . import system


def persist(action: Callable, *args) -> Any:
    """Retry for about two seconds: on Windows a virus scanner can hold a new file for a moment."""
    for pause in (0.05, 0.1, 0.2, 0.5, 1):
        try:
            return action(*args)
        except PermissionError:
            time.sleep(pause)
    return action(*args)


def read_json(path: Path, default: Any = None) -> Any:
    """The file's content, or the default if there is no such file. A damaged file raises ValueError."""
    try:
        return json.loads(persist(path.read_text, "utf-8-sig"))
    except FileNotFoundError:
        return default


def write_json(path: Path, data: Any, private: bool = False) -> None:
    """Write next to the file first, then swap. A private file can only be read by the user the program runs as."""
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_suffix(".new")
    if private:
        draft.touch(mode=0o600)
        system.restrict(draft)
    draft.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    persist(os.replace, draft, path)
