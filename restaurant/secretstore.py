"""Keys the user typed for API models and plugins.

On Windows they are encrypted for this user account; on Linux only the user the program runs as can read the file. A key goes
nowhere but to the service it belongs to: the page only learns whether there is one and its last four characters.
"""
from __future__ import annotations

import base64
import threading

from . import paths, storage, system

_lock = threading.Lock()


def _entries() -> dict[str, str]:
    return storage.read_json(paths.SECRETS, {})


def put(name: str, value: str) -> None:
    with _lock:
        coded = base64.b64encode(system.protect(value.encode())).decode()
        storage.write_json(paths.SECRETS, {**_entries(), name: coded}, private=True)


def get(name: str) -> str:
    """The key, or an empty text if there is none or it was encrypted by another Windows account."""
    try:
        return system.unprotect(base64.b64decode(_entries()[name])).decode()
    except (KeyError, OSError, ValueError):
        return ""


def remove(name: str) -> None:
    with _lock:
        entries = _entries()
        if entries.pop(name, None):
            storage.write_json(paths.SECRETS, entries, private=True)


def hint(name: str) -> str:
    value = get(name)
    return f"…{value[-4:]}" if len(value) >= 12 else "…" if value else ""
