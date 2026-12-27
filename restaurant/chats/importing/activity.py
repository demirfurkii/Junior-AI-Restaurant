"""Gemini's chats as Google Takeout gives them: a list of single questions with their answers, as JSON or as a web page.

Google doesn't say which questions belong together, so those that follow each other within an hour become one chat.
"""
from __future__ import annotations

import html
import re
from collections import Counter
from datetime import datetime
from os.path import commonprefix
from typing import Any, Iterable, Iterator

from ..store import USER
from .found import Found, seconds
from .webtext import markdown

_PAUSE = 3600  # Seconds without a question after which a new chat begins.
_CELL = re.compile(r'mdl-typography--body-1">(.*?)</div><div class="content-cell mdl-cell mdl-cell--6-col mdl-typography--body-1 mdl-typography--text-right">', re.S)
_BLOCK = re.compile(r"<(?:p|div|h[1-6]|ul|ol|pre|table|blockquote|hr)\b")
# The page writes the date in the user's language. The first letters of the months in the languages of this program:
_MONTHS = ("jan ene gen oca sty янв січ يناير जन", "feb fév fev şub lut фев лют فبر फ़र फर", "mar mär mrt мар бер مار मार्च", "apr avr abr nis kwi апр кві أبر अप्र",
           "may mai mei mag maj мая май тра ماي मई", "jun juin giu haz cze июн чер يوني जून", "jul juil lug tem lip июл лип يولي जुल", "aug aoû ago agu ağu sie авг сер أغس अग",
           "sep set eyl wrz сен вер سبت सित", "oct okt ott out eki paź окт жов أكت अक्", "nov kas lis ноя лис نوف नव", "dec déc dez dic des ara gru дек гру ديس दिस")
_AFTERNOON = re.compile(r"(?i)\bp\.?\s?m\b|오후|下午|\bCH\b|\bÖS\b|अपराह्न|\bم\b")

Pair = tuple[float, str, str]  # Time, question, answer.


def date(text: str) -> float:
    """The moment a line names, in the time zone of this computer. 0 if it isn't a date."""
    clock = re.search(r"(\d{1,2}):(\d\d)(?::(\d\d))?", text)
    if not clock:
        return 0
    rest = text[:clock.start()] + " " + text[clock.end():]
    numbers = [int(number) for number in re.findall(r"\d+", rest)]
    year = next((number for number in numbers if 2000 <= number < 2100), None)
    if year is None:
        return 0
    first = numbers[0] == year
    numbers.remove(year)
    words = re.split(r"[\s\d.,،/]+", rest.lower())
    month = next((number for number, names in enumerate(_MONTHS, 1) if any(word.startswith(name) for word in words for name in names.split())), None)
    if month is None and len(numbers) >= 2:
        month, day = (numbers[0], numbers[1]) if first else (numbers[1], numbers[0])
    elif month and numbers:
        day = numbers[0]
    else:
        return 0
    hour = int(clock[1]) % 12 + 12 if _AFTERNOON.search(rest) and int(clock[1]) <= 12 else int(clock[1])
    if hour == 12 and re.search(r"(?i)\ba\.?\s?m\b|오전|上午|\bSA\b|\bÖÖ\b", rest):
        hour = 0
    try:
        return datetime(year, month, day, hour, int(clock[2]), int(clock[3] or 0)).timestamp()
    except ValueError:
        return 0


def from_json(entries: Iterable[Any]) -> Iterator[Pair]:
    for entry in entries:
        if isinstance(entry, dict) and re.search("(?i)gemini|bard", f"{entry.get('header')} {entry.get('products')}"):
            yield (seconds(entry.get("time")), str(entry.get("title") or ""), markdown("".join(str(item.get("html") or "") for item in entry.get("safeHtmlItem") or ())))


def from_page(page: str) -> Iterator[Pair]:
    for cell in page.split('<div class="outer-cell')[1:]:
        found = _CELL.search(cell)
        if not found or not re.search("(?i)gemini|bard", cell[:found.start()]):
            continue
        begin = answer.start() if (answer := _BLOCK.search(found[1])) else len(found[1])
        lines = [" ".join(html.unescape(re.sub(r"<[^>]+>", "", line)).split()) for line in re.split(r"<br\s*/?>", found[1][:begin])]
        dated = next((number for number in range(len(lines) - 1, -1, -1) if date(lines[number])), None)
        if dated is not None:
            yield date(lines[dated]), "\n".join(lines[:dated]).strip(), markdown(found[1][begin:])


def _marks(titles: list[str]) -> tuple[str, str]:
    """What Google writes before and after every question, such as "Prompted". It is different in every language."""
    firsts, lasts = (Counter(title.split()[place] for title in titles if len(title.split()) > 1) for place in (0, -1))

    def shared(counted: Counter, place: int) -> list[str]:
        word, count = counted.most_common(1)[0] if counted else ("", 0)
        return [title for title in titles if len(title.split()) > 1 and title.split()[place] == word] if count > max(2, len(titles) * 0.6) else []
    before = commonprefix(shared(firsts, 0))
    after = commonprefix([title[::-1] for title in shared(lasts, -1)])[::-1]
    before = before[:max(before.rfind(" "), before.rfind("\xa0")) + 1]
    after = after[after.find(" "):] if " " in after else ""
    return before or next((title[:9] for title in titles if title.startswith("Prompted ")), ""), after


def chats(pairs: Iterable[Pair]) -> Iterator[Found]:
    """Only questions that were answered: Google also lists other things, such as ratings."""
    answered = sorted((pair for pair in pairs if pair[2]), key=lambda pair: pair[0])
    before, after = _marks([question for _, question, _ in answered])
    found = None
    for when, question, answer in answered:
        if found is None or when - found.time > _PAUSE:
            if found:
                yield found
            found = Found("Gemini", str(int(when)), begun=when)
        if question.startswith(before):
            question = question[len(before):]
        found.say(USER, question.removesuffix(after) if after else question, when)
        found.say("Gemini", answer, when)
        found.time = when
    if found:
        yield found
