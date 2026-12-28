"""Skills: instructions a member follows, in the open SKILL.md format (agentskills.io) that many AI programs share.

Three come with the program and can be switched off. The user can add others from GitHub, a folder or a zip file. Only the text is
used: programs and hooks inside a skill are never run.
"""
from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .. import codemap, paths, settings, storage
from ..errors import Refused
from ..i18n import later, tr, tr_core

# name: (what it is, good for, when to turn it off, cost). The code map is a tool, the others are skills.
BUILT_IN = later({
    "graphify": ("Code map", "Maps your project's code; the team finds the function it needs without reading files one by one",
                 "Only useful for code files", "Free, the map stays on your computer"),
    "ponytail": ("Lean, clean code", "Asks for the smallest change that does the job. Applied to plans and to the code the team writes",
                 "Won't add extras you didn't ask for; say so if you want them", "A little extra text per task"),
    "caveman": ("Short answers", "Shortens the chat replies, keeps the technical facts", "Turn it off if you want long explanations",
                "A little extra text per reply"),
    "antialgorithm": ("Original ideas", "Steers names, slogans, game ideas and design away from the first obvious choice",
                      "No use for bug fixes; turn it off if you want a familiar, plain design", "2-4 thousand extra tokens per request"),
})
WAYS = ("fits", "always", "off")  # When the request fits the description, in every request, never. "/name" in a message always works.
LONGEST = 60_000  # Characters of one skill in a prompt.
_VISUAL = (".html", ".css", ".svg")
_lock = threading.Lock()


@dataclass(frozen=True)
class Skill:
    name: str  # The folder, and what the user writes after "/".
    title: str
    description: str
    way: str
    source: str  # Where it was taken from.
    folder: Path
    short: str = ""  # Another word for "/", chosen by the user: what the skill does, in their own language.

    def text(self) -> str:
        try:
            return parse((self.folder / "SKILL.md").read_text(encoding="utf-8-sig"))[1][:LONGEST]
        except (OSError, UnicodeDecodeError):
            return ""


def parse(text: str) -> tuple[dict[str, str], str]:
    """The fields at the top of a SKILL.md and its text. Only the simple part of YAML that skills use."""
    found = re.match(r"\s*---[ \t]*\r?\n(.*?)^---[ \t]*(?:\r?\n|\Z)", text, re.S | re.M)
    if not found:
        return {}, text.strip()
    fields: dict[str, str] = {}
    name = ""
    for line in found[1].splitlines():
        start = re.match(r"([\w-]+):[ \t]*(.*)", line)
        if start:
            name, value = start[1].lower(), start[2].strip()
            fields[name] = "" if re.fullmatch(r"[>|][+-]?\d?", value) else value
        elif name and line.strip() and line[0] in " \t":
            fields[name] = f"{fields[name]} {line.strip()}".strip()
    for name, value in fields.items():
        if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
            fields[name] = value[1:-1].replace('\\"', '"').replace("''", "'")
    return fields, text[found.end():].strip()


# --- The ones that come with the program ----------------------------------------------------------------------------------

def is_on(name: str) -> bool:
    return settings.load()["addons"].get(name, True) and (name != "graphify" or codemap.installed())


def _built_in_text(name: str, file: str = "SKILL.md") -> str:
    try:
        return parse((paths.SKILLS / name / file).read_text(encoding="utf-8"))[1]
    except OSError:
        return ""


def style(name: str) -> str:
    """A built-in skill as an addition to a prompt; empty if it is off."""
    text = _built_in_text(name) if is_on(name) else ""
    return tr_core("\n\nFollow this style, don't mention the style:\n<{0}>\n{1}\n</{2}>", name, text, name) if text else ""


def working_style() -> str:
    """How code is written, for the member that writes a file."""
    return _built_in_text("ponytail") if is_on("ponytail") else ""


def originality(file: str = "") -> str:
    """The guideline against the first obvious idea, for a file with a look together with its visual part."""
    text = _built_in_text("antialgorithm") if is_on("antialgorithm") else ""
    if not text:
        return ""
    if file.lower().endswith(_VISUAL):
        text += "\n\n" + _built_in_text("antialgorithm", "visuals.md")
    return tr_core("\n\nIf a creative choice such as a name, a text, a design or a game idea is left to you, follow this guideline and don't mention "
                   "it. Don't apply it to bug fixes or to things the user has chosen. Its scripts don't work here, skip those steps. The requested "
                   "answer format doesn't change:\n<antialgorithm>\n{0}\n</antialgorithm>", text)


# --- The ones the user added ----------------------------------------------------------------------------------------------

def _list_file() -> Path:
    return paths.PLUGINS / "skills.json"


def folder() -> Path:
    return paths.PLUGINS / "skills"


def added() -> dict[str, Skill]:
    saved: dict[str, dict[str, Any]] = storage.read_json(_list_file(), {})
    return {name: Skill(name, entry["title"], entry["description"], entry["way"], entry["source"], folder() / name, entry.get("short", ""))
            for name, entry in saved.items()}


_PLAIN = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def plain(word: str) -> str:
    """/güvenlik and /guvenlik are the same word: what is typed on a phone keyboard may have the letters or not."""
    return word.lower().replace("i\u0307", "i").translate(_PLAIN)


def set_short(name: str, short: str) -> None:
    """"" takes it away. Another skill's name or word can't be used again."""
    short = plain(short.strip().lstrip("/"))
    if short and not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,29}", short):
        raise Refused(tr("Use 1 to 30 letters, digits or hyphens."))
    with _lock:
        saved = storage.read_json(_list_file(), {})
        taken = {plain(word) for other, entry in saved.items() if other != name for word in (other, entry.get("short", ""))} | set(BUILT_IN)
        if short and short in taken:
            raise Refused(tr("Another skill already uses /{0}.", short))
        saved[name]["short"] = short
        storage.write_json(_list_file(), saved)


def store(name: str, entry: dict[str, Any] | None) -> None:
    """Add or change an entry; None takes it off the list. Its folder is left to the caller."""
    with _lock:
        saved = {one: old for one, old in storage.read_json(_list_file(), {}).items() if one != name}
        storage.write_json(_list_file(), saved | ({name: entry} if entry else {}))


def set_way(name: str, way: str) -> None:
    if way not in WAYS:
        raise ValueError(way)
    with _lock:
        saved = storage.read_json(_list_file(), {})
        saved[name]["way"] = way
        storage.write_json(_list_file(), saved)


def called(text: str) -> list[str]:
    """The skills the user names in a message with "/name"."""
    names = {plain(word): name for name, skill in added().items() for word in (name, skill.short) if word}
    return list(dict.fromkeys(names[word] for word in map(plain, re.findall(r"(?<![\w/.:])/([\w-]+)", text)) if word in names))


def for_prompt(wanted: list[str] = (), opens_files: bool = False) -> tuple[str, list[Path]]:
    """What a prompt says about the added skills, and the folders the member has to be able to open for it."""
    skills = added()
    full = [skill for skill in skills.values() if skill.name in wanted or skill.way == "always"]
    text = "".join(tr_core("\n\nThe user has added this skill, follow it where it fits the request:\n<skill name=\"{0}\">\n{1}\n</skill>", skill.name, skill.text())
                   for skill in full)
    others = [skill for skill in skills.values() if skill.way == "fits" and skill not in full]
    if others:
        lines = "\n".join(f"- {skill.name}: {skill.description[:300]} ({skill.folder / 'SKILL.md' if opens_files else f'skills/{skill.name}/SKILL.md'})"
                          for skill in others)
        text += tr_core("\n\nSkills the user has added. If one clearly fits the request, read its file first and follow it:\n{0}", lines)
    return text, [skill.folder for skill in full + others] if opens_files else []


def read_for(name: str) -> str | None:
    """The content of "skills/<name>/<file>" for a member that can't open files itself."""
    found = re.fullmatch(r"skills/([\w-]+)/(.+)", name.replace("\\", "/"))
    if not found or found[1] not in added():
        return None
    home = (folder() / found[1]).resolve()
    path = (home / found[2]).resolve()
    if not path.is_relative_to(home):
        return None
    try:
        return path.read_text(encoding="utf-8")[:LONGEST]
    except (OSError, UnicodeDecodeError):
        return None
