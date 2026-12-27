"""Where found chats wait until the user has chosen which ones to take over."""
from __future__ import annotations

import contextlib
import hashlib
import secrets
import shutil
import threading
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, BinaryIO, Iterable, Iterator

from ... import paths
from ...errors import Refused
from ...i18n import tr
from .. import photos
from ..store import Chat, Chats, Message
from . import histories
from .exports import Export
from .found import Found
from .formats import OURS

_KEPT = 3600  # Seconds the found chats wait for a choice.
_SPARE = 1_000_000_000  # Bytes that have to stay free on the disk.


@dataclass
class _Batch:
    chats: list[Found]
    export: Export | None = None
    file: Path | None = None
    time: float = 0

    def close(self) -> None:
        if self.export:
            self.export.close()
        if self.file:
            with contextlib.suppress(OSError):
                self.file.unlink(missing_ok=True)


class Imports:
    def __init__(self, chats: Chats) -> None:
        self._chats, self._lock = chats, threading.Lock()
        self._batches: dict[str, _Batch] = {}
        shutil.rmtree(self._folder, ignore_errors=True)  # What a crash has left behind.

    @property
    def _folder(self) -> Path:
        return paths.DATA / "imports"

    # --- Finding ----------------------------------------------------------------------------------------------------------

    def look(self, program: str) -> dict[str, Any]:
        """The chats a program on this computer has kept."""
        return self._show(_Batch(list(histories.chats(program))), tr("{0} has no chats on this computer.", program))

    def open(self, source: BinaryIO, length: int, name: str) -> dict[str, Any]:
        """The chats in a file that is being sent."""
        self._folder.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(self._folder).free < length * 2 + _SPARE:
            raise Refused(tr("There isn't enough free space on this computer for this file."))
        batch = _Batch([], file=self._folder / secrets.token_hex(8))
        try:
            with batch.file.open("wb") as file:
                while length:
                    block = source.read(min(length, 1 << 20))
                    if not block:
                        raise ConnectionError
                    file.write(block)
                    length -= len(block)
            batch.export = Export(batch.file, Path(name.replace("\\", "/")).name)
            batch.chats = list(batch.export.chats())
        except BaseException:
            batch.close()
            raise
        return self._show(batch, tr("No chats were found in this file."))

    def _show(self, batch: _Batch, nothing: str) -> dict[str, Any]:
        if not batch.chats:
            batch.close()
            raise Refused(nothing)
        batch.chats.sort(key=lambda found: -found.time)
        token, batch.time, known = secrets.token_hex(8), time.time(), self._known()
        with self._lock:
            self._batches[token] = batch
        timer = threading.Timer(_KEPT + 1, self._drop_old)
        timer.daemon = True
        timer.start()
        shown = []
        for found in batch.chats:
            here = known.get((found.app, found.id))
            state = "" if here is None else "same" if self._as_old(here, found) else "newer"
            shown.append({"title": found.title, "time": int(found.time), "app": found.app, "count": len(found.messages), "folder": found.folder, "here": state})
        return {"token": token, "chats": shown, "damaged": bool(batch.export and batch.export.damaged)}

    def _known(self) -> dict[tuple[str, str], str]:
        """The chats that were taken over before, and our own ones, which can come back in an export."""
        return {(chat.source["app"], chat.source["id"]) if chat.source and "id" in chat.source else (OURS, name): name for name, chat in self._chats}

    def _as_old(self, name: str, found: Found) -> bool:
        chat = self._chats.get(name)
        return found.time <= ((chat.source or {}).get("time") or chat.time)

    # --- Taking over --------------------------------------------------------------------------------------------------------

    def _batch(self, token: str) -> _Batch:
        with self._lock:
            if token not in self._batches:
                raise Refused(tr("This list has expired. Open the file or the program again."))
            return self._batches[token]

    def take(self, token: str, chosen: Iterable[int], keep_folders: bool = False) -> dict[str, int]:
        """keep_folders: chats of programs that work in a folder go on in the same one."""
        batch = self._batch(token)
        batch.time, counted, known = time.time(), {"added": 0, "continued": 0, "kept": 0}, self._known()
        with contextlib.ExitStack() as held:
            for number in sorted(set(chosen)):
                found = batch.chats[number]
                if found.later:
                    whole = replace(found, messages=[], later=None)
                    found.later(whole, held)
                    found = whole
                here = known.get((found.app, found.id))
                if here is None and found.messages:
                    self._add(found, batch.export, keep_folders)
                    counted["added"] += 1
                elif here is not None:
                    counted["continued" if self._continue(here, found, batch.export) else "kept"] += 1
        self._chats.refresh_copies()
        return counted

    def _add(self, found: Found, export: Export | None, keep_folder: bool) -> None:
        name = found.name()
        folder = found.folder if keep_folder and Path(found.folder).is_dir() and Path(found.folder).parent != Path(found.folder) else str(paths.WORK / name)
        self._chats.add(name, Chat(found.title, folder, list(self._messages(name, found, export)), found.time, source=self._source(found)))

    def _continue(self, name: str, found: Found, export: Export | None) -> bool:
        """Add what was said over there since the last time, unless the chat was carried on here."""
        with self._chats.lock:
            chat = self._chats.get(name)
            old = chat.messages
            if len(found.messages) < len(old) or self._as_old(name, found) or not chat.source:
                return False
            if any((there.by, there.text) != (here.by, here.text) for there, here in zip(found.messages, old[:-1])):
                return False
            if old and (found.messages[len(old) - 1].by != old[-1].by or not found.messages[len(old) - 1].text.startswith(old[-1].text)):
                return False  # The last answer may have been longer in the end.
            chat.messages = [*old[:-1], *list(self._messages(name, found, export))[max(len(old) - 1, 0):]]
            chat.time, chat.source = found.time, self._source(found)
            self._chats.save(name)
        return True

    @staticmethod
    def _source(found: Found) -> dict[str, Any]:
        return {"app": found.app, "id": found.id, "time": found.time}

    def _messages(self, name: str, found: Found, export: Export | None) -> Iterator[Message]:
        for number, message in enumerate(found.messages):
            files, missing = [], 0
            for picture in found.pictures.get(number, ()):
                data = export.picture(picture) if export else None
                kind = photos.ending(data or b"")
                if not kind:
                    missing += 1
                    continue
                files.append(f"{hashlib.sha256(data).hexdigest()[:16]}.{kind}")
                target = self._chats.photo_folder(name) / files[-1]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            text = message.text or ("" if files else tr("[photos: {0}]", missing))
            yield replace(message, text=text, photos=list(dict.fromkeys(files)))

    def drop(self, token: str) -> None:
        with self._lock:
            batch = self._batches.pop(token, None)
        if batch:
            batch.close()

    def _drop_old(self) -> None:
        with self._lock:
            old = [token for token, batch in self._batches.items() if time.time() - batch.time > _KEPT]
        for token in old:
            self.drop(token)

    def close(self) -> None:
        """Nothing of a file that was sent stays on the disk when the restaurant closes."""
        for token in list(self._batches):
            self.drop(token)
