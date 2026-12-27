"""Every chat file once more, all together in one database. The files are what counts, and this can be deleted at any time.

It is there for the start: a virus scanner looks into every file that is opened for the first time since the computer was switched on.
With thousands of imported chats that takes the better part of a minute; from one file it is less than a second.
"""
from __future__ import annotations

import contextlib
import logging
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Iterable, Iterator

from .. import paths, storage

_TABLE = "CREATE TABLE IF NOT EXISTS copies (name TEXT PRIMARY KEY, mark TEXT, text TEXT)"
_log = logging.getLogger(__name__)


def _mark(file: Path) -> str:
    """Changes with the file."""
    info = file.stat()
    return f"{info.st_size}-{info.st_mtime_ns}"


def _throw_away(path: Path, error: Exception) -> None:
    _log.warning("The copy of the chats is damaged and will be made anew: %s", error)
    with contextlib.suppress(OSError):
        path.unlink(missing_ok=True)


def _open(path: Path) -> sqlite3.Connection:
    """If there can't be a file, the copies live as long as the connection, and the next start takes longer."""
    for place in (path, path, ":memory:"):
        database = None
        try:
            database = sqlite3.connect(place, timeout=5)
            database.execute(_TABLE)
            return database
        except sqlite3.DatabaseError as error:
            if database:
                database.close()
            _throw_away(path, error)
    raise MemoryError


@contextlib.contextmanager
def _database() -> Iterator[sqlite3.Connection]:
    path = paths.DATA / "chats.cache"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with contextlib.closing(_open(path)) as database, database:
            yield database
    except sqlite3.DatabaseError as error:  # Damage further back in the file. What is missing is read from the files.
        _throw_away(path, error)


def _read(file: Path) -> tuple[Path, str, str] | None:
    try:
        return file, _mark(file), storage.persist(file.read_text, "utf-8-sig")
    except (OSError, ValueError):
        _log.warning("The chat file %s can't be read and was skipped.", file.name)
        return None


def texts(files: Iterable[Path]) -> Iterator[tuple[Path, str]]:
    """The content of the files. Only those that have changed since the last time are opened."""
    missing = {file.stem: file for file in files}
    with _database() as database:
        for name, mark, text in database.execute("SELECT name, mark, text FROM copies"):
            with contextlib.suppress(OSError):
                if name in missing and _mark(missing[name]) == mark:
                    yield missing.pop(name), text
    if missing:
        with ThreadPoolExecutor(16) as pool:
            read = [one for one in pool.map(_read, missing.values()) if one]
        yield from ((file, text) for file, _, text in read)
        _write(read)


def refresh(files: Iterable[Path]) -> None:
    """After many files have changed at once, and at the end."""
    with ThreadPoolExecutor(16) as pool:
        _write(one for one in pool.map(_read, files) if one)


def _write(read: Iterable[tuple[Path, str, str]]) -> None:
    with _database() as database:
        database.executemany("INSERT OR REPLACE INTO copies VALUES (?, ?, ?)", ((file.stem, mark, text) for file, mark, text in read))


def forget(name: str) -> None:
    with _database() as database:
        database.execute("DELETE FROM copies WHERE name = ?", (name,))
