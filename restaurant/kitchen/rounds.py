"""Carrying out an approved plan, task after task, and putting everything back if the user wants that."""
from __future__ import annotations

import difflib
import hashlib
import shutil
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Protocol

from .. import team
from ..errors import Postponed, QuotaExhausted, Refused, Stopped
from ..i18n import tr, tr_core
from ..process import Stop, never
from ..storage import persist
from ..team import Member
from . import project
from .cooking import DONE, FAILED, Dish, Order, cook
from .plan import Plan, Task

if TYPE_CHECKING:
    from ..chats.store import Round

OWN = ".restaurant"  # Folder in the project for tests and backups. It ignores itself, so git doesn't see it.
_LONGEST_DIFFERENCE = 15_000


class Say(Protocol):
    def __call__(self, text: str, tone: str = "") -> None: ...


def fingerprint(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def destination(member: Member) -> str:
    """Said when a member takes over: the user should know who gets the text now."""
    place = team.goes_to(member)
    return " " + (tr("The text and the files needed go to {0}.", place) if place else tr("The text stays on your computer."))


def _order(task: Task, folder: Path, number: int, plan: Plan) -> Order:
    if not task.test.strip():
        return Order(task.text, task.file, folder, None, task.extra, plan.skills)
    (folder / OWN / f"test_{number}.py").write_text(task.test, encoding="utf-8")
    # Started with -c the project folder stays the place that modules are imported from.
    command = [project.python_of(folder), "-c", f"import runpy; runpy.run_path('{OWN}/test_{number}.py')"]
    return Order(task.text, task.file, folder, command, task.extra, plan.skills)


def _serve(order: Order, task: Task, chef: Member, backup: Member | None, say: Say, status: Callable[[str], None], stop: Stop) -> Dish:
    """One task. A member of an online service that can't do it hands over to the chef; with a used-up quota the backup chef comes last."""
    writer = team.known()[task.member]
    # A local writer gets the chef's help inside cook().
    waiting = [writer] if writer.service == "local" or writer.id == chef.id else [writer, chef]
    tried: list[Member] = []
    dish = Dish(FAILED)
    while waiting:
        member = waiting.pop(0)
        tried.append(member)
        out_of_quota = False
        try:
            if member.id not in team.active():
                raise Postponed(tr("{0} is not installed on this computer or is turned off in Settings.", member.name))
            dish = cook(order, member, backup if member is backup else chef, stop, status)
        except Stopped:
            raise
        except Refused as reason:
            return Dish(FAILED, reason=str(reason))  # The task itself is not possible; another member can't change that.
        except Postponed as reason:
            dish, out_of_quota = Dish(FAILED, reason=str(reason)), isinstance(reason, QuotaExhausted)
        if dish.state != FAILED:
            break
        if waiting:
            say(tr("{0} couldn't do it, {1} is taking over. Reason: {2}", member.name, waiting[0].name, dish.reason[-300:]), tone="bad")
        elif out_of_quota and backup and backup not in tried:
            waiting.append(backup)
            say(tr("Quota used up, backup chef {0} is taking over.", backup.name) + destination(backup))
    return dish


def carry_out(plan: Plan, folder: Path | str, say: Say, status: Callable[[str], None] = lambda text: None, stop: Stop = never,
              backup: Member | None = None) -> bool:
    """Do the tasks in turn. If one doesn't work out, the round ends, since the next ones may need it.

    A finished task leaves plan.tasks and its file goes to plan.changed: the plan always shows how far the kitchen has got.
    """
    folder, chef = Path(folder).resolve(), team.known()[plan.chef]
    own = folder / OWN
    own.mkdir(parents=True, exist_ok=True)
    (own / ".gitignore").write_text("*\n", encoding="utf-8")
    plan.folder, plan.backup, plan.changed = str(folder), time.strftime(f"{OWN}/backup/%Y%m%d-%H%M%S"), {}
    count = len(plan.tasks)
    for number, task in enumerate(list(plan.tasks), 1):
        if stop():
            raise Stopped(tr("Stopped."))
        target = project.inside(folder, task.file)
        name = target.relative_to(folder).as_posix()  # Menu.py and menu.py are the same file on Windows; keep one backup.
        old = folder / plan.backup / name
        if target.is_file() and name not in plan.changed:
            old.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(target, old)
        plan.trying = name
        say(f"{number}/{count} · {team.known()[task.member].name} → {task.file}" + (f": {task.outcome}" if task.outcome else ""))
        dish = _serve(_order(task, folder, number, plan), task, chef, backup, say, status, stop)
        if dish.state == FAILED:
            if task.test.strip():
                plan.stuck = dish.reason or "-"
            say(tr("{0} didn't work out, I stopped here.\n{1}", task.file, dish.reason[-600:]), tone="bad")
            return False
        plan.changed[name] = fingerprint(target)
        plan.tasks.pop(0)
        say(tr("{0} is ready. Written by: {1}.", task.file, dish.by) + " "
            + (tr("Test passed.") if dish.state == DONE else tr("There is no test, check it yourself.")), tone="good")
    return True


def difference(plan: Plan) -> str:
    """The lines the round has changed."""
    text, folder = "", Path(plan.folder)
    for name in plan.changed:
        old, new = (path.read_text(encoding="utf-8", errors="replace").splitlines() if path.is_file() else []
                    for path in (folder / plan.backup / name, folder / name))
        text += "\n".join(difflib.unified_diff(old, new, tr_core("old/{0}", name), tr_core("new/{0}", name), lineterm="", n=2)) + "\n"
    return text[:_LONGEST_DIFFERENCE] + (tr_core("\n(long, the rest is cut)") if len(text) > _LONGEST_DIFFERENCE else "")


def count_half_done(plan: Plan) -> None:
    """If the restaurant was closed during an attempt, the file may be left without having passed its test. It can be undone as well."""
    if plan.trying and plan.folder:
        target, old = Path(plan.folder) / plan.trying, Path(plan.folder) / plan.backup / plan.trying
        if target.is_file() and not (old.is_file() and fingerprint(old) == fingerprint(target)):
            plan.changed[plan.trying] = fingerprint(target)


def undo(done: Round) -> list[str]:
    """Put the files of a round back. Returns those that were left alone because somebody has changed them since.

    The new versions are kept in the backup folder, nothing is lost.
    """
    folder, skipped = Path(done.folder), []
    backup = folder / done.backup
    for name, mark in done.changed.items():
        target, old, new = project.inside(folder, name), backup / name, backup / "undone" / name
        if not target.is_file() or fingerprint(target) != mark:
            skipped.append(name)
            continue
        new.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(target, new)
        if old.exists():
            persist(shutil.copyfile, old, target)
        else:
            persist(target.unlink)  # The round had made it; its copy has just been put into the backup.
    return skipped


def openable(done: Round) -> list[str]:
    """The results that can be shown in the app: pages and Python programs. For a changed script or style the page that uses it."""
    folder, names = Path(done.folder), []
    for name in done.changed:
        path = Path(name)
        kind = path.suffix.lower()
        if kind in (".js", ".mjs", ".css"):
            names += [(path.parent / "index.html").as_posix(), "index.html"]
        elif kind in (".html", ".htm") or kind == ".py" and not path.name.startswith("test_") and not (folder / path.parent / "__init__.py").exists():
            names.append(name)  # A part of a package is not a program of its own.
    names = [name for name in dict.fromkeys(names) if (folder / name).is_file()]
    return sorted(names, key=lambda name: name.endswith(".py"))[:4]


def as_round(plan: Plan) -> dict[str, Any]:
    return {"folder": plan.folder, "backup": plan.backup, "changed": plan.changed}
