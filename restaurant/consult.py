"""Asking a member. This is the only door to the AI services: rights, tools, effort and statistics are settled here."""
from __future__ import annotations

import contextlib
import tempfile
import time
from dataclasses import replace
from pathlib import Path
from typing import Any, Iterator, Sequence

from . import codemap, ledger, settings
from .errors import Postponed, QuotaExhausted, Stopped
from .i18n import tr, tr_core
from .kitchen import lookup, project
from .plugins import mcp, servers, skills
from .process import Stop, never
from .providers import api, claude, google, ollama, openai
from .providers.base import Answer, Heard, Question
from .providers.tools import Tool
from .team import Member


@contextlib.contextmanager
def _shelf(text: str) -> Iterator[Path | None]:
    """A copy of another chat for the time of one question. The member never opens the saved chat itself."""
    if not text:
        yield None
        return
    with tempfile.TemporaryDirectory() as folder:
        shelf = Path(folder)
        (shelf / "other-chat.txt").write_text(text, encoding="utf-8")
        yield shelf


def _ask(member: Member, question: Question, tools: Sequence[Tool], hidden: Sequence[str], started: dict[str, Any]) -> Answer:
    if member.service == "claude":
        return claude.ask(question, hidden, started)
    if member.service == "openai":
        return openai.ask(question)
    if member.service == "google":
        return google.ask(question)
    return (api if member.service == "api" else ollama).ask(question, tools)


def consult(member: Member, text: str, purpose: str, folder: Path | str | None = None, photos: Sequence[Path] = (), photo_folder: Path | None = None,
            other_chat: str = "", web: bool = True, skill_names: Sequence[str] = (), stop: Stop = never, heard: Heard | None = None,
            shape: dict[str, Any] | None = None) -> Answer:
    """folder: the project, for members that open files themselves. other_chat: full text of a chat that didn't fit into the question.
    heard: gets the text so far while the answer is being written, if the service sends it.
    shape: the JSON schema of the answer, for a local model. It then only decides something and gets no tools."""
    chosen = settings.load()
    folder = Path(folder) if folder and not shape and member.opens_files and Path(folder).is_dir() else None
    helped = purpose not in ("report", "advice") and not shape  # A report is about what happened; it needs no skills and no tools from outside.
    note, shelves = skills.for_prompt(list(skill_names), member.opens_files) if helped else ("", [])
    text += note
    outside = servers.active() if helped and member.opens_files else {}
    with_map = folder is not None and skills.is_on("graphify")
    if with_map:
        text = tr_core("When you look for something in the code, first use the {0} tool, then open only the lines you need with Read.\n\n",
                       f"mcp__codemap__{codemap.NAME}" if member.service == "claude" else codemap.NAME) + text
    begun, answer, result = time.monotonic(), Answer(""), "failed"
    try:
        with _shelf(other_chat if member.opens_files else "") as shelf:
            if shelf:
                shelves = [*shelves, shelf]
                text += tr_core("\n\nThe full text of the other chat is in the file {0}. If the part above isn't enough, look there with Grep and Read.",
                                shelf / "other-chat.txt")
            if photo_folder and member.service == "claude":
                shelves = [*shelves, photo_folder]
            question = Question(text, member.model, folder, tuple(photos), tuple(shelves), web, chosen["effort"].get(member.model, ""), stop=stop, heard=heard, shape=shape)
            if member.service == "claude":
                started = outside | ({"codemap": codemap.server(folder)} if with_map else {})
                answer = _ask(member, question, (), project.hidden_for_claude(), started)
            elif member.opens_files:
                with mcp.Toolbox(outside, stop) as box:
                    others = [replace(tool, description=tool.description[:300]) for tool in box.tools] if member.service == "local" else box.tools
                    tools = lookup.tools(folder, shelves, stop) + others  # The long descriptions would fill the small context of a local model.
                    if with_map:
                        tools.insert(0, Tool(codemap.NAME, codemap.description(), codemap.PARAMETERS, lambda given: codemap.search(folder, given)))
                    answer = _ask(member, question, tools, (), {})
            else:
                answer = _ask(member, question, (), (), {})
        result = "ok"
        return answer
    except (Stopped, QuotaExhausted) as reason:
        result = "stopped" if isinstance(reason, Stopped) else "quota"
        raise
    finally:
        ledger.record(member.model, purpose, answer, time.monotonic() - begun, result)


def whole(answer: Answer, member: Member) -> str:
    """The text of an answer that must be complete, such as a plan."""
    if answer.cut:
        raise Postponed(tr("The answer of {0} was cut short. Make the request shorter.", member.name))
    return answer.text
