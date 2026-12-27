"""A chat as an import finds it, in the same form for every source."""
from __future__ import annotations

import contextlib
import hashlib
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Iterable

from ..store import USER, Message, title_of

_LONGEST_TITLE = 120
_LONGEST_TEXT = 40_000  # After that a new message begins, because nobody could read it otherwise.


@dataclass
class Found:
    app: str  # As the user knows it, such as "ChatGPT".
    id: str = ""  # Its name over there. Without one the first message has to do.
    title: str = ""
    begun: float = 0
    time: float = 0  # Of the last message.
    folder: str = ""  # Where the work was done, for programs that work in a folder.
    messages: list[Message] = field(default_factory=list)
    pictures: dict[int, list[str]] = field(default_factory=dict)  # Number of the message -> files in the archive.
    later: Callable[[Found, contextlib.ExitStack], None] | None = None  # Fills in the messages of a big history once the user has chosen it.

    def say(self, by: str, text: Any, when: float = 0, pictures: Iterable[str] = ()) -> None:
        """Add a message. What an AI says in several steps, with its tools in between, becomes one message."""
        text, pictures = clean(text).strip() if isinstance(text, str) else "", list(pictures)
        if not text and not pictures:
            return
        last = self.messages[-1] if self.messages else None
        if last and by != USER and last.by == by and len(last.text) < _LONGEST_TEXT:
            last.text = "\n\n".join(part for part in (last.text, text) if part)
        else:
            self.messages.append(Message(by, text, when))
        if pictures:
            self.pictures.setdefault(len(self.messages) - 1, []).extend(pictures)

    def complete(self) -> Found:
        """Fill in what the source didn't say."""
        times = [message.time for message in self.messages if message.time]
        self.begun = self.begun or min(times, default=0)
        self.time = max([self.time, self.begun, *times])
        first = next((message.text for message in self.messages if message.by == USER), "")
        title = " ".join(clean(str(self.title or "")).split())
        self.title = title[:_LONGEST_TITLE] + "…" if len(title) > _LONGEST_TITLE else title or title_of(first)
        self.id = self.id or hashlib.sha256(first.encode()).hexdigest()[:16]
        return self

    def name(self) -> str:
        """The name of the chat's file here."""
        return time.strftime("%Y%m%d-%H%M%S-", time.gmtime(self.begun)) + hashlib.sha256(f"{self.app}\n{self.id}".encode()).hexdigest()[:12]


def clean(text: str) -> str:
    """Some exports contain halves of characters, which no file can hold."""
    return text.encode("utf-16", "surrogatepass").decode("utf-16", "replace").replace("\0", "")


def seconds(value: Any) -> float:
    """A moment in any of the forms programs write: seconds, milliseconds, microseconds, ISO text or MongoDB's. 0 if unknown."""
    if isinstance(value, dict):
        return seconds(value.get("$date", value.get("$numberLong")))
    if isinstance(value, str) and re.fullmatch(r"\d{9,19}(\.\d+)?", value):
        value = float(value)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        while value > 1e11:
            value /= 1000
        return float(max(value, 0))
    found = re.match(r"(\d{4})-(\d\d)-(\d\d)[T ](\d\d):(\d\d)(?::(\d\d)(?:[.,](\d+))?)?\s*(Z|[+-]\d\d:?\d\d)?", str(value or ""))
    if not found:
        return 0
    zone = timezone.utc
    if found[8] and found[8] != "Z":
        minutes = int(found[8][1:3]) * 60 + int(found[8][-2:])
        zone = timezone(timedelta(minutes=-minutes if found[8][0] == "-" else minutes))
    try:
        moment = datetime(*(int(found[part] or 0) for part in range(1, 7)), tzinfo=zone).timestamp()
    except ValueError:
        return 0
    return moment + float(f"0.{found[7] or 0}")
