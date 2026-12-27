"""Copies of the chats in a folder that is carried to the cloud: by google.py, or by another program such as the one of Google Drive.

If the user has chosen this, every change is copied there, chats from the user's other computers are fetched, and once a day a zip file is
added in which lines that look like passwords are hidden. No copy is ever deleted, except that of a chat the user deletes for good.
"""
from __future__ import annotations

import contextlib
import logging
import os
import re
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Iterator

from . import google, paths, settings, storage, system
from .chats import exporting, photos
from .chats.store import Chat, Chats
from .errors import KitchenError
from .i18n import tr, tr_core

HOUR = 4  # Every day at 4 a.m. If the restaurant is closed at that time, as soon as it opens.
AGAIN = 600  # Seconds until the next try when it didn't work.
LIVE = "Junior AI Restaurant/chats"  # No member may read it, see kitchen/project.py.
DAILY = "Junior AI Restaurant Backup"
_log = logging.getLogger(__name__)


def folder() -> Path | None:
    """The synchronized folder: the one the user picked, or that of Google Drive. With a Google account it is one of our own."""
    if google.connected():
        return google.folder()
    chosen = settings.load()["drive_folder"]
    if chosen:
        return Path(chosen) if Path(chosen).is_dir() else None
    return next((path for path in system.drive_folders() if path.is_dir()), None)


def _own_keys() -> set[str]:
    """The restaurant's own sign-in values. If one of them stands in a chat its line is hidden."""
    def walk(value: Any) -> Iterator[str]:
        if isinstance(value, dict):
            value = list(value.values())
        if isinstance(value, list):
            for one in value:
                yield from walk(one)
        elif isinstance(value, str) and len(value) >= 16 and not value.startswith("http"):
            yield value
    try:
        return set(walk(storage.read_json(paths.ACCESS, {})))
    except (OSError, ValueError):
        return set()


def write_zip(chats: Chats, drive: Path) -> Path:
    """The daily backup. It is read back before it counts."""
    everything = list(chats)
    if not everything:
        raise OSError(tr("There is no chat to back up"))
    data = exporting.archive(everything, "json", hide=True, known=_own_keys())
    place = drive / DAILY
    place.mkdir(exist_ok=True)
    target = place / time.strftime("restaurant-chats-%Y-%m-%d-%H%M%S.zip")
    draft = target.with_suffix(".tmp")
    draft.write_bytes(data)
    if draft.read_bytes() != data:
        raise OSError(tr_core("The backup was different when it was read back"))
    storage.persist(os.rename, draft, target)
    return target


def _last_time(now: float) -> float:
    """The latest moment by which a backup should exist."""
    t = time.localtime(now)
    today = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, HOUR, 0, 0, 0, 0, -1))
    return today if today <= now else time.mktime((t.tm_year, t.tm_mon, t.tm_mday - 1, HOUR, 0, 0, 0, 0, -1))


class Backup:
    def __init__(self, chats: Chats) -> None:
        self._chats = chats
        self._sent: dict[Path, float] = {}  # Copy -> time of the original when it was copied.
        self._synced, self._tried = 0.0, 0.0
        self._google, self._lock = google.Drive(), threading.Lock()
        self.problem = ""

    def state(self) -> dict[str, Any]:
        chosen = settings.load()
        on = chosen["chat_location"] == "drive"
        return {"on": on, "last": max(self._synced, chosen["last_backup"]) if on else 0, "problem": self.problem if on else ""}

    def soon(self) -> None:
        """Look now, but don't let the user wait for the uploads."""
        threading.Thread(target=self.look, daemon=True, name="backup now").start()

    def look(self, now: float | None = None) -> None:
        """Do what is due. A problem stays on the screen until it is solved."""
        with self._lock:
            self._look(now)

    def _look(self, now: float | None) -> None:
        now = now or time.time()
        if settings.load()["chat_location"] != "drive":
            self.problem = ""
            return
        try:
            drive = folder()
            if not drive:
                raise OSError(tr("Connect your Google account, so that the chats can be copied.") if google.offered() and not settings.load()["drive_folder"]
                              else tr("The Google Drive folder was not found"))
            online = google.connected()
            if online:
                deleted = self._deleted()
                self._google.receive(LIVE, lambda name: name not in self._chats and name not in deleted)
            unreadable = self._synchronize(drive / LIVE)
            if online:
                self._google.send(DAILY)
            self._synced = now
            self.problem = tr("Chats that could not be read from Drive: {0}", unreadable) if unreadable else ""
            if settings.load()["last_backup"] < _last_time(now) and now - self._tried >= AGAIN and any(True for _ in self._chats):
                self._tried = now
                write_zip(self._chats, drive)
                settings.save(last_backup=int(now))
                if online:
                    self._google.send(DAILY)
        except Exception as error:  # Whatever the reason is, the user has to see it and the next round has to come.
            self.problem = str(error) or type(error).__name__
            _log.warning("Backup: %s", type(error).__name__)

    def _synchronize(self, far: Path) -> int:
        """Copy what has changed, fetch chats that are missing here. Returns how many could not be read."""
        far.mkdir(parents=True, exist_ok=True)
        for path in [*paths.CHATS.glob("*.json"), *filter(photos.is_photo, paths.CHATS.glob("*/*"))]:
            copy, changed = far / path.relative_to(paths.CHATS), path.stat().st_mtime
            if self._sent.get(copy) == changed:
                continue
            # Once a chat has been copied its time doesn't matter any more: the clock of the other computer may be fast. 0.01: Drive may round it.
            if copy in self._sent or not copy.exists() or changed - copy.stat().st_mtime > 0.01:
                copy.parent.mkdir(exist_ok=True)
                draft = copy.with_suffix(".new")
                draft.write_bytes(storage.persist(path.read_bytes))
                os.utime(draft, (changed, changed))
                storage.persist(os.replace, draft, copy)
            self._sent[copy] = changed
        unreadable, deleted = 0, self._deleted()
        for path in far.glob("*.json"):
            if path.stem not in self._chats and path.stem not in deleted and re.fullmatch(r"[\w-]{8,60}", path.stem):
                unreadable += not self._fetch(path)
        return unreadable

    def _fetch(self, path: Path) -> bool:
        """A chat of another computer. A waiting plan, the line and the rounds to undo belong to files over there; they stay behind."""
        try:
            data, changed = storage.read_json(path), path.stat().st_mtime
            chat = Chat.load({name: value for name, value in data.items() if name not in ("plan", "running", "rounds", "queue")})
            chat.time = chat.time or changed
            if not Path(chat.folder).is_dir():
                chat.folder = str(paths.WORK / path.stem)
            for photo in filter(photos.is_photo, path.with_suffix("").glob("*")):
                (paths.CHATS / path.stem).mkdir(parents=True, exist_ok=True)
                shutil.copy2(photo, paths.CHATS / path.stem / photo.name)
            self._chats.add(path.stem, chat)
            os.utime(paths.CHATS / path.name, (changed, changed))  # So that it isn't written back unchanged.
            self._sent[path] = changed
            return True
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, KitchenError):
            return False

    # --- Chats that are deleted for good ----------------------------------------------------------------------------------

    @staticmethod
    def _deleted() -> list[str]:
        return storage.read_json(paths.DATA / "deleted.json", [])

    def forget(self, name: str) -> None:
        """Take the copy away and don't fetch the chat again if another computer still has it. The daily zip files stay as they are."""
        storage.write_json(paths.DATA / "deleted.json", [*self._deleted(), name])
        if settings.load()["chat_location"] == "drive" and (drive := folder()):
            for path in [drive / LIVE / f"{name}.json", *filter(photos.is_photo, (drive / LIVE / name).glob("*"))]:
                self._sent.pop(path, None)
                with contextlib.suppress(OSError):
                    path.unlink(missing_ok=True)
            with contextlib.suppress(OSError):
                (drive / LIVE / name).rmdir()
            if google.connected():
                self._google.forget(f"{LIVE}/{name}")
