"""Writing one file: ask a member, check the answer, run the test, and put the old file back if it didn't work."""
from __future__ import annotations

import contextlib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator, Sequence

from .. import codemap, process, settings, storage
from ..consult import consult
from ..errors import Refused, UnusableAnswer
from ..i18n import tr, tr_core
from ..plugins import skills
from ..process import Stop, never
from ..team import Member
from . import editing, project
from .prompts import COOK_ADVICE, COOK_PARTS, COOK_WHOLE, TEST_DIAGNOSIS

DONE, UNCHECKED, FAILED = "done", "unchecked", "failed"
_BOM = "\ufeff"


@dataclass(frozen=True)
class Order:
    """A task for a single file."""
    text: str
    file: str
    folder: Path
    test: Sequence[str] | str | None = None
    extra: Sequence[str] = ()  # Files the writer has to see.
    skills: Sequence[str] = ()  # Skills the user asked for by name.


@dataclass(frozen=True)
class Dish:
    state: str
    by: str = ""  # Name of the member that wrote it.
    reason: str = ""  # Why it failed.


@dataclass
class _Try:
    """What the next attempt learns from the last one."""
    error: str = ""
    answer: str = ""
    advice: str = ""


def _prompt(order: Order, current: str, extra: list[tuple[str, str]], last: _Try) -> str:
    parts = [tr_core("Task: {0}", order.text), tr_core("File to write: {0}", order.file)]
    parts += [tr_core("Helper file {0}:\n````\n{1}\n````", name, content) for name, content in extra]
    if current:
        parts.append(tr_core("The file as it is now:\n````\n{0}\n````", current))
    if last.answer:
        parts.append(tr_core("Previous attempt (undone):\n````\n{0}\n````", last.answer))
    if last.error:
        parts.append(tr_core("Error from the previous attempt:\n{0}", last.error))
    if last.advice:
        parts.append(tr_core("The chef's instructions, follow them:\n{0}", last.advice))
    return "\n\n".join(parts)


def _rule(order: Order, in_parts: bool) -> str:
    rule = tr_core(COOK_PARTS if in_parts else COOK_WHOLE)
    if style := skills.working_style():
        rule = tr_core("\n\nHow you work:\n{0}\n\nThe test is written separately, don't add tests to the file.{1}", style, rule)
    return skills.originality(order.file) + rule + TEST_DIAGNOSIS


def _steps(writer: Member, helper: Member | None, too_big: bool, say: Callable[[str], None]) -> list[tuple[str, Member]]:
    """Who does what, in turn. A stuck local model first gets advice from the chef, then the chef writes the file itself."""
    chosen = settings.load()
    if writer.service != "local":
        return [("write", writer)] * 2
    helper = helper if helper and helper.service != "local" else None  # A local chef can't do better than the member that is stuck.
    if too_big:
        if not helper or not chosen["chef_may_write"]:
            raise Refused(tr("The files are too big for the local model. Split the task so that it uses a smaller file."))
        say(tr("The file is too big for the local model, the chef is taking over"))
        return [("write", helper)] * 2
    steps = [("write", writer)] * chosen["worker_attempts"]
    if helper:
        steps += [("advise", helper), ("write", writer)] + ([("write", helper)] if chosen["chef_may_write"] else [])
    return steps


@contextlib.contextmanager
def _undone_unless_kept(target: Path) -> Iterator[Callable[[], None]]:
    """The old file comes back in every case, also after an error, unless the new one was accepted."""
    before, kept = target.read_bytes() if target.exists() else None, []

    def restore() -> None:
        if before is None:
            storage.persist(lambda: target.unlink(missing_ok=True))
        elif not target.exists() or target.read_bytes() != before:
            storage.persist(target.write_bytes, before)
    try:
        yield restore
        kept.append(True)
    finally:
        if not kept:
            restore()


def run_test(order: Order) -> tuple[bool, str]:
    if not order.test:
        return True, ""
    seconds = settings.load()["test_seconds"]
    passed, output, late = process.run_written(order.test, order.folder, seconds)
    return passed, output + ("\n" + tr("The test did not finish in {0} seconds.", seconds) if late else "")


def cook(order: Order, writer: Member, helper: Member | None = None, stop: Stop = never, say: Callable[[str], None] = lambda text: None) -> Dish:
    """helper: the head chef, who steps in when a local writer is stuck. say: shows what is going on right now."""
    target = project.inside(order.folder, order.file)
    current = project.read_text(target, order.file) if target.exists() else ""
    mark = _BOM if current.startswith(_BOM) else ""
    current = current.removeprefix(_BOM)
    extra = [(name, project.read_text(project.inside(order.folder, name), name)) for name in order.extra]
    too_big = len(order.text) + len(current) + sum(len(content) for _, content in extra) > settings.LIMIT_LOCAL
    steps, last = _steps(writer, helper, too_big, say), _Try()

    def shown(member: Member, name: str, content: str) -> str:
        """Claude opens a big file itself; the others only see what is in the question."""
        if member.service != "claude" or len(content) <= settings.LIMIT_MESSAGE:
            return content
        return tr_core("({0} characters. Open the file {1} yourself.)", len(content), name)

    for kind, member in steps:
        process.check(stop)
        local = member.service == "local"
        question = _prompt(order, shown(member, order.file, current), [(name, shown(member, name, content)) for name, content in extra], last)
        folder = None if local else order.folder  # A small model gets lost when it can also look around.
        if kind == "advise":
            say(tr("Asking the chef for advice"))
            last.advice = consult(member, question + tr_core(COOK_ADVICE), "advice", folder, stop=stop).text
            continue
        say(tr("{0} is writing {1}", member.name, order.file))
        in_parts = not local and bool(current.strip())
        answer = consult(member, question + (tr_core(COOK_WHOLE) if local else _rule(order, in_parts)), "task", folder,
                         skill_names=() if local else order.skills, web=not local, stop=stop)
        with _undone_unless_kept(target) as restore:
            try:
                if answer.cut:
                    raise UnusableAnswer(tr_core("The answer was cut short."))
                new = editing.new_version(current, answer.text, order.file, in_parts, order.text)
            except UnusableAnswer as reason:
                passed, last.error = False, str(reason)
                last.answer = answer.text if in_parts else last.answer
            else:
                last.answer = answer.text if in_parts else new
                target.parent.mkdir(parents=True, exist_ok=True)
                storage.persist(target.write_bytes, (mark + new).encode("utf-8"))
                if order.test:
                    say(tr("Testing {0}", order.file))
                passed, last.error = run_test(order)
            if passed:
                codemap.outdated(order.folder)
                return Dish(DONE if order.test else UNCHECKED, member.name)
            restore()
            say(tr("That didn't work, trying again"))
    return Dish(FAILED, reason=last.error)
