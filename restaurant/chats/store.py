"""The chats. Each one is a JSON file of its own; its photos lie in a folder with the same name."""
from __future__ import annotations

import json
import logging
import re
import secrets
import shutil
import threading
import time
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, Iterator

from .. import paths, storage
from ..errors import Refused
from ..i18n import tr
from ..kitchen.plan import Plan
from ..team import without_mentions
from . import copies

USER, KITCHEN = "user", "kitchen"
_NAME = re.compile(r"[0-9a-f-]{8,60}")
_log = logging.getLogger(__name__)


def _fill(kind: type, data: dict[str, Any]) -> Any:
    """Without fields that another version may have written."""
    names = {one.name for one in fields(kind)}
    return kind(**{name: value for name, value in data.items() if name in names})


def _filled(entry: Any, always: tuple[str, ...]) -> dict[str, Any]:
    """Only what isn't empty, so that long chats stay small on the disk and on the way to the phone."""
    return {name: value for name, value in vars(entry).items() if value or name in always}


@dataclass
class Message:
    by: str  # USER, KITCHEN or the name of a member.
    text: str
    time: float = 0
    photos: list[str] = field(default_factory=list)
    read: dict[str, Any] | None = None  # Another chat that was read for it: {"title", "by", "outside"}
    undo: str = ""  # The round this message reports; its files can be put back.
    tone: str = ""  # "good" or "bad"
    seen: list[str] = field(default_factory=list)  # The photos this message describes for the members that can't see them.

    def dump(self) -> dict[str, Any]:
        return _filled(self, ("by", "text"))


@dataclass
class Round:
    """The files one round of work has changed, so that they can be put back."""
    folder: str
    backup: str  # Inside the folder: the old versions.
    changed: dict[str, str]


@dataclass
class Request:
    """A message on its way to the team. It may have to wait in line."""
    text: str
    question: str  # The same as it is given to the members.
    mode: str  # "chat" or "work"
    chef: str
    targets: list[list[str]]  # [member, question]
    to_chef: bool = True  # Nobody was named with @.
    photos: list[str] = field(default_factory=list)
    read: dict[str, Any] | None = None
    other: str | None = None  # The chat to read.
    roles: dict[str, str] = field(default_factory=dict)  # Stage -> the member that does it instead of the chef.
    skills: list[str] = field(default_factory=list)
    id: str = field(default_factory=lambda: secrets.token_hex(4))


@dataclass
class Chat:
    title: str
    folder: str
    messages: list[Message] = field(default_factory=list)
    time: float = 0
    plan: Plan | None = None  # Waits for approval.
    running: Plan | None = None  # Is being carried out.
    rounds: dict[str, Round] = field(default_factory=dict)
    queue: list[Request] = field(default_factory=list)
    archived: bool = False
    source: dict[str, Any] | None = None  # Where it was imported from: {"app", "id", "time"}
    choices: dict[str, Any] = field(default_factory=dict)  # The head chef and the roles last used here: {"chef", "roles"}. Opening the chat brings them back.

    def dump(self) -> dict[str, Any]:
        return {"title": self.title, "folder": self.folder, "time": self.time, "messages": [message.dump() for message in self.messages],
                **({"plan": self.plan.dump()} if self.plan else {}), **({"running": self.running.dump()} if self.running else {}),
                **({"rounds": {name: vars(entry) for name, entry in self.rounds.items()}} if self.rounds else {}),
                **({"queue": [vars(request) for request in self.queue]} if self.queue else {}),
                **({"archived": True} if self.archived else {}), **({"source": self.source} if self.source else {}),
                **({"choices": self.choices} if self.choices else {})}

    @classmethod
    def load(cls, data: dict[str, Any]) -> Chat:
        messages = [_fill(Message, message) for message in data["messages"]]
        return cls(str(data.get("title") or title_of(messages[0].text if messages else "")), str(data["folder"]), messages, float(data.get("time") or 0),
                   Plan.load(data.get("plan")), Plan.load(data.get("running")),
                   {name: _fill(Round, entry) for name, entry in (data.get("rounds") or {}).items()},
                   [_fill(Request, request) for request in data.get("queue") or ()], data.get("archived") is True, data.get("source"),
                   data["choices"] if isinstance(data.get("choices"), dict) else {})


def title_of(text: str) -> str:
    line = " ".join(without_mentions(text).split()) or text.strip()
    return line[:48] + ("…" if len(line) > 48 else "")


def new_id() -> str:
    return time.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(2)


def _plain(text: str) -> str:
    """For searching: capital letters and the Turkish ı/i make no difference. The length stays the same."""
    return text.replace("İ", "i").replace("I", "i").lower().replace("ı", "i")


class Chats:
    """All chats. Whoever changes one holds ``lock`` and calls ``save`` or ``say``."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.version = 1  # Grows with every change the screen has to know about.
        self._news = threading.Condition(self.lock)
        self._stamps: dict[str, int] = {}
        self._removed: dict[str, int] = {}
        self._all: dict[str, Chat] = {}
        self._saved: set[str] = set()  # Since the last refresh of the copies.
        for path, text in sorted(copies.texts(paths.CHATS.glob("*.json"))):
            try:
                self._all[path.stem] = Chat.load(json.loads(text))
                self._stamps[path.stem] = 1
            except (ValueError, KeyError, TypeError, AttributeError):
                _log.warning("The chat file %s can't be read and was skipped.", path.name)

    def __contains__(self, name: object) -> bool:
        return name in self._all

    def __iter__(self) -> Iterator[tuple[str, Chat]]:
        with self.lock:
            return iter(list(self._all.items()))

    def get(self, name: str | None) -> Chat:
        if name not in self._all:
            raise Refused(tr("Chat not found."))
        return self._all[name]

    def photo_folder(self, name: str) -> Path:
        return paths.CHATS / name

    def touch(self, name: str) -> None:
        """Something about this chat is different on the screen, such as that somebody is working in it."""
        with self.lock:
            self.version += 1
            self._stamps[name] = self.version
            self._news.notify_all()

    def wait(self, version: int, seconds: float) -> None:
        """Until something changes, at most this long."""
        with self.lock:
            self._news.wait_for(lambda: self.version != version, seconds)

    def save(self, name: str) -> None:
        with self.lock:
            storage.write_json(paths.CHATS / f"{name}.json", self._all[name].dump())
            self._saved.add(name)
            self.touch(name)

    def refresh_copies(self) -> None:
        """For a fast next start."""
        with self.lock:
            files, self._saved = [paths.CHATS / f"{name}.json" for name in self._saved if name in self._all], set()
        copies.refresh(files)

    def add(self, name: str, chat: Chat) -> None:
        if not _NAME.fullmatch(name):
            raise ValueError(name)
        with self.lock:
            self._all[name] = chat
            self._removed.pop(name, None)
            self.save(name)

    def remove(self, name: str) -> None:
        """Delete a chat for good, with its photos. The project folder and copies in a backup stay."""
        with self.lock:
            self.get(name)
            storage.persist((paths.CHATS / f"{name}.json").unlink, True)
            if self.photo_folder(name).is_dir():
                shutil.rmtree(self.photo_folder(name), ignore_errors=True)
            copies.forget(name)
            del self._all[name]
            self._stamps.pop(name, None)
            self.version += 1
            self._removed[name] = self.version
            self._news.notify_all()

    def say(self, name: str, by: str, text: str, **extra: Any) -> None:
        """extra: the other fields of Message."""
        with self.lock:
            chat = self._all[name]
            chat.time = time.time()
            chat.messages.append(Message(by, text, chat.time, **extra))
            self.save(name)

    def changed_since(self, version: int) -> tuple[list[tuple[str, Chat]], list[str]]:
        """(chats that are different, chats that are gone)"""
        with self.lock:
            return ([(name, self._all[name]) for name, stamp in self._stamps.items() if stamp > version],
                    [name for name, stamp in self._removed.items() if stamp > version])

    def search(self, words: str) -> list[dict[str, Any]]:
        """The newest message of every chat that has these words, with the text around them."""
        words, found = _plain(" ".join(words.split())), []
        if len(words) < 3:
            return found
        for name, chat in self:
            if words in _plain(chat.title):
                found.append({"chat": name, "message": None, "part": ""})
            for number in range(len(chat.messages) - 1, -1, -1):
                text = chat.messages[number].text
                if (place := _plain(text).find(words)) >= 0:
                    part = ("…" if place > 25 else "") + " ".join(text[max(0, place - 25):place + 70].split())
                    if found and found[-1]["chat"] == name:
                        found.pop()
                    found.append({"chat": name, "message": number, "part": part})
                    break
        return found
