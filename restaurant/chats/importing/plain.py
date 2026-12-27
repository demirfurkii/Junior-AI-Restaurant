"""Chats that were saved or copied as text: Markdown, plain text and the table Microsoft Copilot exports."""
from __future__ import annotations

import csv
import io
import re
from typing import Iterator

from ...i18n import tr
from ..store import KITCHEN, USER
from .found import Found, seconds

_AI = re.compile(r"(?i)(chatgpt|gpt|claude|gemini|bard|grok|(?:microsoft |github )?copilot|deepseek|mistral|le chat|perplexity|llama|qwen|kimi|assistant|ai|bot|model)"
                 r"((?:[ -]?(?:v?\d[\w.]*|o\d|pro|flash|opus|sonnet|haiku|fable|mini|nano|turbo|max|ultra|lite|large|small|medium|thinking|plus|code|ai|chat|assistant))*)")
_USER = {"user", "human", "you", "me", "prompt", "question"}
_DATE = re.compile(r"\d{4}-\d\d-\d\d[ T]\d\d:\d\d(?::\d\d)?")
_ONLY_NAME = re.compile(r"\s*(#{1,6}\s+|-{3,}\s+|\*\*|__|>\s*)?(.{1,60}?)(\*\*|__)?\s*([:：])?\s*(\*\*|__)?\s*((?:·|\||\(|\[|—|–|-{3,}).{0,60})?")
_OUR_HEAD = re.compile(r"(?:##|---) (.{1,60}) · \d{4}-\d\d-\d\d \d\d:\d\d(?: ---)?")  # As written by exporting.py.
_NAME_AND_TEXT = re.compile(r"(\*\*|__)?([^:：*_\n]{1,30}?)(\*\*|__)?\s?[:：](\*\*|__)?\s+(\S.*)")


def _speaker(name: str) -> str:
    """USER, the name of an AI or nothing."""
    name = re.sub(r"(?i)\s+(said|says|wrote)$", "", name.strip(" :：*_"))
    if name.lower() in _USER | {tr("You").lower()}:
        return USER
    return name if _AI.fullmatch(name) else KITCHEN if name in ("Kitchen", tr("Kitchen")) else ""


def conversation(text: str) -> Found | None:
    """A text in which lines name who is speaking. None if there are no two sides."""
    found, by, when, said, fenced = Found("AI"), "", 0.0, [], False
    lines = text.replace("\r\n", "\n").split("\n")
    title = next((line[2:].strip() for line in lines[:5] if line.startswith("# ") and not _speaker(line[2:])), "")
    for line in [*lines, None]:
        name = rest = ""
        if line is not None and re.match(r"\s*(```|~~~)", line):
            fenced = not fenced
        elif line and not fenced:
            alone, inside, ours = _ONLY_NAME.fullmatch(line), _NAME_AND_TEXT.fullmatch(line), _OUR_HEAD.fullmatch(line)
            if ours:
                name = _speaker(ours[1]) or ours[1]
            elif alone and (alone[1] or alone[4]):  # A bare "You" in the text is no name.
                name = _speaker(alone[2])
            if not name and inside and (inside[1] or inside[2][:1].isupper()):
                name, rest = _speaker(inside[2]), inside[5]
        if line is None or name:
            if by:
                found.say(by, "\n".join(said), when)
            by, said, moment = name, [rest] if rest else [], _DATE.search(line or "")
            when = seconds(moment[0]) if moment else 0
        elif by:
            said.append(line)
    speakers = {message.by for message in found.messages}
    if USER not in speakers or len(speakers) < 2:
        return None
    named = next((message.by for message in found.messages if message.by not in (USER, KITCHEN)), "")
    known = _AI.fullmatch(named)
    found.app = named if known and known[1].lower() not in ("assistant", "ai", "bot", "model") and not known[2] else "AI"
    found.title = title
    return found


def note(text: str, title: str = "") -> Found:
    """A text without speakers, so that the team can go on from it."""
    found = Found("AI", title=title)
    found.say(USER, text)
    return found


def _column(names: list[str], *wanted: str) -> int | None:
    return next((number for word in wanted for number, name in enumerate(names) if name.replace(" ", "").lower() == word), None)


def table(text: str) -> Iterator[Found]:
    """Microsoft's columns have had different names over time."""
    csv.field_size_limit(10_000_000)
    rows = csv.reader(io.StringIO(text.lstrip("\ufeff")))
    names = next(rows, [])
    chat, when, author = _column(names, "conversation", "chatname", "conversationid"), _column(names, "time", "timestamp", "createdat", "date"), _column(names, "author", "role", "sender")
    message, prompt, answer = _column(names, "message", "messagecontent", "content", "text"), _column(names, "prompt"), _column(names, "response", "answer")
    if (author is None or message is None) and prompt is None:
        return
    found: dict[str, list[tuple[float, str, str]]] = {}
    for row in rows:
        if len(row) < len(names):
            continue
        moment = seconds(row[when]) if when is not None else 0
        said = found.setdefault(row[chat] if chat is not None else "", [])
        if author is not None and message is not None:
            said.append((moment, USER if row[author].strip().lower() in ("human", "user") else "Copilot", row[message]))
        else:
            said += [(moment, USER, row[prompt]), *([(moment, "Copilot", row[answer])] if answer is not None else [])]
    for name, said in found.items():
        if len(said) > 1 and said[0][0] > said[-1][0]:  # The newest one first.
            said.reverse()
        one = Found("Microsoft Copilot", title=name)
        for moment, by, text_ in sorted(said, key=lambda entry: entry[0]):
            one.say(by, text_, moment)
        yield one
