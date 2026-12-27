"""Opening the file a service or program has exported: a zip archive or a single file, recognized by what is in it."""
from __future__ import annotations

import base64
import codecs
import contextlib
import itertools
import json
import logging
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Any, BinaryIO, Iterator

from ...errors import Refused
from ...i18n import tr
from . import activity, formats, plain
from .found import Found

_BLOCK = 1 << 20
_LONGEST = 800_000_000  # Bytes of a file that has to be read as a whole.
_PICTURE = 30_000_000
_GAP = re.compile(r"[\s,]*")
_FILE_ID = re.compile(r"file[-_][0-9A-Za-z]+")
_log = logging.getLogger(__name__)


def _entries(file: BinaryIO) -> Iterator[Any]:
    """The entries of a JSON list, one after the other: an export can be bigger than the memory. Anything else is one entry."""
    text_of, decoder = codecs.getincrementaldecoder("utf-8-sig")("replace").decode, json.JSONDecoder(strict=False)
    text, place, step = text_of(file.read(_BLOCK)).lstrip(), 1, _BLOCK
    if not text.startswith("["):
        yield decoder.decode(text + text_of(file.read(_LONGEST)))
        return
    while True:
        place = _GAP.match(text, place).end()
        if text.startswith("]", place):
            return
        try:
            entry, end = decoder.raw_decode(text, place)
        except ValueError:
            more = text_of(file.read(step))
            if not more:
                raise
            text, place, step = text[place:] + more, 0, step * 2
            continue
        yield entry
        place, step = end, _BLOCK


def _lines(file: BinaryIO) -> Iterator[Any]:
    for line in file:
        if line.strip():
            yield json.loads(line)


class Export:
    """An opened file with the chats and pictures in it."""

    def __init__(self, path: Path, name: str) -> None:
        self.damaged = False  # Something in it couldn't be read.
        self._held = contextlib.ExitStack()
        self._files: list[tuple[str, zipfile.ZipFile | None, Any]] = []  # Name, archive and entry.
        self._path, self._pictures = path, {}
        try:
            with open(path, "rb") as file:
                packed = file.read(4) in (b"PK\3\4", b"PK\5\6")  # Its beginning is still there when a download was cut off.
            if packed:
                self._open(self._held.enter_context(zipfile.ZipFile(path)))
            else:
                self._files.append((name, None, None))
        except (zipfile.BadZipFile, OSError, NotImplementedError) as error:
            self.close()
            raise Refused(tr("This file is damaged. Download it again.")) from error

    def close(self) -> None:
        self._held.close()

    def _open(self, archive: zipfile.ZipFile, inside: bool = False) -> None:
        for entry in archive.infolist():
            name = re.sub(r"/{2,}", "/", entry.filename)
            if entry.is_dir() or "__MACOSX/" in name:
                continue
            if name.lower().endswith(".zip") and not inside:  # Claude packs each part once more.
                copy = self._held.enter_context(tempfile.TemporaryFile(dir=self._path.parent))
                with archive.open(entry) as source:
                    shutil.copyfileobj(source, copy)
                try:
                    self._open(self._held.enter_context(zipfile.ZipFile(copy)), True)
                except zipfile.BadZipFile:
                    self.damaged = True
                continue
            self._files.append((name, archive, entry))
            folder, _, last = name.rpartition("/")
            for key in filter(None, (name, last, _FILE_ID.match(last) and _FILE_ID.match(last)[0], last == "content" and folder.rpartition("/")[2])):
                self._pictures.setdefault(key, (archive, entry))

    @contextlib.contextmanager
    def _reading(self, archive: zipfile.ZipFile | None, entry: Any) -> Iterator[BinaryIO]:
        with archive.open(entry) if archive else self._path.open("rb") as file:
            yield file

    def _text(self, archive: zipfile.ZipFile | None, entry: Any) -> str:
        with self._reading(archive, entry) as file:
            data = file.read(_LONGEST)
        return data.decode("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "replace")

    def picture(self, name: str) -> bytes | None:
        """One of the files a message names. None if the export doesn't have it."""
        if name.startswith("data:image/"):
            return base64.b64decode(name.partition(",")[2])
        known = self._pictures.get(name) or self._pictures.get((_FILE_ID.match(name) or [""])[0]) or self._pictures.get(name.rpartition("/")[2])
        if not known or known[1].file_size > _PICTURE:
            return None
        try:
            return known[0].read(known[1])
        except (zipfile.BadZipFile, OSError, NotImplementedError, RuntimeError):  # RuntimeError: it is encrypted.
            return None

    def chats(self) -> Iterator[Found]:
        """First what is known. Only if there is nothing of that kind: everything that looks like a chat."""
        for ways in ({".json": self._known, ".jsonl": self._known, ".html": self._page, ".csv": self._table}, {".json": self._unknown, ".jsonl": self._unknown},
                     {".md": self._words, ".txt": self._words, ".markdown": self._words}):
            some = False
            for name, archive, entry in self._files:
                ending = Path(name).suffix.lower()
                read = ways.get(ending if ending or archive else ".json")  # AI Studio's files in Google Drive have no ending.
                if not read:
                    continue
                try:
                    for found in read(name, archive, entry):
                        if found.messages:
                            some = True
                            yield found.complete()
                except (ValueError, KeyError, TypeError, AttributeError, IndexError, OSError, RuntimeError, RecursionError, zipfile.BadZipFile, NotImplementedError) as error:
                    self.damaged = True
                    _log.info("The import could not read all of a %s file: %s", ending, type(error).__name__, exc_info=True)
            if some:
                return

    def _records(self, name: str, file: BinaryIO) -> Iterator[Any]:
        return _lines(file) if name.lower().endswith(".jsonl") else _entries(file)

    def _known(self, name: str, archive: zipfile.ZipFile | None, entry: Any) -> Iterator[Found]:
        with self._reading(archive, entry) as file:
            records = self._records(name, file)
            first = next(records, None)
            records = itertools.chain([first], records)
            if whole := formats.list_reader(first):
                yield whole(list(records))
            elif isinstance(first, dict) and "header" in first and "time" in first:
                yield from activity.chats(activity.from_json(records))
            else:
                for record in records:
                    yield from self._one(record, Path(name).stem)

    def _one(self, record: Any, name: str) -> Iterator[Found]:
        """One object: a chat, or a box with lists of chats."""
        if read := formats.reader_of(record, name):
            try:
                yield read()
            except (KeyError, TypeError, AttributeError, IndexError, ValueError):  # One broken chat must not cost the others.
                self.damaged = True
                _log.info("One chat of an import could not be read.", exc_info=True)
        elif isinstance(record, dict):
            for value in record.values():
                for one in value if isinstance(value, list) else ():
                    if formats.reader_of(one, name):
                        yield from self._one(one, name)

    def _unknown(self, name: str, archive: zipfile.ZipFile | None, entry: Any) -> Iterator[Found]:
        with self._reading(archive, entry) as file:
            yield from formats.anything(list(self._records(name, file)))

    def _page(self, name: str, archive: zipfile.ZipFile | None, entry: Any) -> Iterator[Found]:
        if archive is None or re.search("(?i)gemini|bard|activity", name):
            yield from activity.chats(activity.from_page(self._text(archive, entry)))

    def _table(self, name: str, archive: zipfile.ZipFile | None, entry: Any) -> Iterator[Found]:
        yield from plain.table(self._text(archive, entry))

    def _words(self, name: str, archive: zipfile.ZipFile | None, entry: Any) -> Iterator[Found]:
        text = self._text(archive, entry)
        found = plain.conversation(text)
        if found:
            found.title = found.title or ("" if name.startswith("pasted.") else Path(name).stem)
            yield found
        elif archive is None and text.strip():  # The user has picked exactly this text.
            yield plain.note(text, "" if name.startswith("pasted.") else Path(name).stem)
