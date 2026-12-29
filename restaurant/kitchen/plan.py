"""The plan of a job: single-file tasks, who does them, and how far the kitchen has got."""
from __future__ import annotations

import json
import secrets
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any, Iterable

from .. import i18n
from ..errors import KitchenError, Postponed, Refused
from ..i18n import tr, tr_core
from . import project

# The Turkish instructions ask for the names on the left: a small model that sees English names answers in English.
_FIELDS = {"ozet": "summary", "isler": "tasks", "kime": "member", "dosya": "file", "kisa": "outcome", "gorev": "task", "ek": "extra",
           "oku": "read", "yapan": "by"}


def new_id() -> str:
    return secrets.token_hex(8)


def _known(kind: type, data: dict[str, Any]) -> dict[str, Any]:
    """Without fields another version may have written."""
    names = {one.name for one in fields(kind)}
    return {name: value for name, value in data.items() if name in names}


@dataclass
class Task:
    member: str
    file: str
    outcome: str  # What will have changed, in the user's words.
    text: str  # What the member is told.
    test: str = ""
    extra: list[str] = field(default_factory=list)
    exists: bool = False  # The file will change; otherwise it is a new one.
    chosen: bool = False  # The user gave the task to this member.


@dataclass
class Plan:
    chef: str
    tasks: list[Task]
    id: str = field(default_factory=new_id)
    checker: str = ""  # Who does the final check; empty: the chef.
    research: list[str] | None = None  # [name of the researcher, note]
    skills: list[str] = field(default_factory=list)
    asked: str = ""  # The chef the user had picked. It isn't the chef if the backup had to take over.
    unfinished: bool = False  # The rest of a round that stopped halfway.
    # Filled in while the plan is carried out:
    folder: str = ""
    backup: str = ""  # Inside the folder.
    changed: dict[str, str] = field(default_factory=dict)  # file -> fingerprint of what the team wrote
    trying: str = ""  # The files being worked on, one per line; they may be half done if the program was closed.
    stuck: str = ""  # Why the first task that is left failed.

    @classmethod
    def load(cls, data: dict[str, Any] | None) -> Plan | None:
        if not data:
            return None
        return cls(**{**_known(cls, data), "tasks": [Task(**_known(Task, task)) for task in data["tasks"]]})

    def dump(self) -> dict[str, Any]:
        return asdict(self)

    def rest(self) -> Plan | None:
        """What is left after a round, as a new plan to approve."""
        if not self.tasks:
            return None
        return Plan(self.chef, self.tasks, checker=self.checker, research=self.research, skills=self.skills, asked=self.asked, unfinished=True, stuck=self.stuck)


def to_model(data: Any) -> str:
    """JSON for a prompt, with field names in the language of the instructions."""
    names = {english: turkish for turkish, english in _FIELDS.items()}

    def turn(value: Any) -> Any:
        if isinstance(value, dict):
            return {names.get(name, name): turn(inner) for name, inner in value.items()}
        return [turn(inner) for inner in value] if isinstance(value, list) else value
    return json.dumps(turn(data) if i18n.code() == "tr" else data, ensure_ascii=False)


def for_model(plan: Plan) -> dict[str, Any]:
    return {"tasks": [{"member": task.member, "file": task.file, "outcome": task.outcome, "task": task.text, "test": task.test, "extra": task.extra}
                      for task in plan.tasks]}


def from_model(answer: str) -> dict[str, Any]:
    """The JSON in a model's answer, whichever language its field names are in. ValueError if there is none."""
    content = json.loads(answer[answer.index("{"):answer.rindex("}") + 1], object_hook=lambda one: {_FIELDS.get(name, name): value for name, value in one.items()})
    if not isinstance(content, dict):
        raise ValueError("not an object")
    return content


def wanted_files(answer: str) -> list[str]:
    """The files a member asks for that can't open them itself."""
    try:
        content = from_model(answer)
        return [] if content.get("tasks") else [str(name) for name in content.get("read") or []][:8]
    except (ValueError, TypeError):
        return []


def read(answer: str, folder: Path | str, members: Iterable[str]) -> tuple[str, list[Task] | None]:
    """(summary, tasks) of a plan. Tasks are None if it is no job for a plan: then the chef does it itself, see service._plan(). Every file has to be inside the project folder."""
    members = set(members)
    try:
        content = from_model(answer)
        if content.get("act") is True and not content.get("tasks"):
            return "", None
        tasks = []
        for given in content.get("tasks") or []:
            if given["member"] not in members:
                raise ValueError(tr_core("{0} can't take tasks", given["member"]))
            outcome = " ".join(str(given.get("outcome") or given["task"]).split())
            task = Task(given["member"], str(given["file"]), outcome[:200] + "…" * (len(outcome) > 200), str(given["task"]), str(given.get("test") or ""),
                        [str(name) for name in given.get("extra") or []])
            for name in (task.file, *task.extra):
                if not name.strip() or Path(name).is_absolute() or ".." in Path(name).parts:
                    raise Refused(tr_core("{0} is outside the folder", name or tr_core("empty path")))
                project.inside(folder, name)
            task.exists = (Path(folder) / task.file).is_file()
            tasks.append(task)
        return str(content.get("summary") or ""), tasks
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, KitchenError) as error:
        raise Postponed(tr("The chef's plan could not be read ({0}). Try again.", error)) from error
