"""What the page can ask the restaurant to do. Each command is a function; COMMANDS holds them by name.

Whatever changes the security, keys, plugins or folders is only for the computer itself: a lost phone must not be able to do it.
"""
from __future__ import annotations

import contextlib
import json
import re
import subprocess
import sys
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from email.message import Message as Headers
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO, Callable
from urllib.parse import quote

from .. import codemap, google, i18n, ledger, paths, remote, secretstore, services, settings, system, team, updates
from ..backup import folder as synchronized_folder
from ..chats import exporting
from ..chats.importing import histories
from ..chats.store import Chat
from ..errors import Postponed, Refused
from ..i18n import tr, tr_core
from ..kitchen import browser as browsing, computer, project
from ..kitchen.planning import searches_web
from ..kitchen.prompts import STAGES
from ..plugins import install, mcp, servers, skills
from ..providers import api
from . import pages, push, qr, results, tunnel

if TYPE_CHECKING:
    from .app import Restaurant

WAIT = 6  # Seconds a question for news waits if there are none.
_LONGEST_TEXT = 1_000_000  # Bytes of a file that is shown as text.
SHOWN = 40  # Messages a chat opens with. The earlier ones are fetched when the user goes there.


@dataclass(frozen=True)
class Visitor:
    who: str
    computer: bool
    origin: str
    headers: Headers


@dataclass(frozen=True)
class File:
    """An answer that is a file instead of data."""
    content: bytes
    kind: str


@dataclass(frozen=True)
class Upload:
    """A file on its way in; it can be bigger than the memory."""
    source: BinaryIO
    length: int
    name: str


Work = Callable[["Restaurant", Any, Visitor], Any]


@dataclass(frozen=True)
class Command:
    run: Work
    computer: bool = False  # Only from the computer itself.
    limit: int = 200_000  # Bytes of the request.
    raw: bool = False  # Gets an Upload instead of data.


COMMANDS: dict[str, Command] = {}


def command(**options: Any) -> Callable[[Work], Work]:
    def register(function: Work) -> Work:
        COMMANDS[function.__name__] = Command(function, **options)
        return function
    return register


def _text(given: dict[str, Any], name: str, longest: int = 500) -> str:
    value = given.get(name, "")
    if not isinstance(value, str) or len(value) > longest:
        raise ValueError(name)
    return value


def _number(given: dict[str, Any], name: str) -> int:
    value = given.get(name, 0)
    if type(value) is not int or value < 0:
        raise ValueError(name)
    return value


# --- What is on the screen --------------------------------------------------------------------------------------------------

def _summary(r: Restaurant, name: str, chat: Chat) -> dict[str, Any]:
    """One line of the chat list. Only what isn't usual, because there can be thousands."""
    marks = {"busy": name in r.kitchen.status, "plan": bool(chat.plan), "waiting": len(chat.queue), "archived": chat.archived, "app": (chat.source or {}).get("app", "")}
    return {"id": name, "title": chat.title, "time": int(chat.time)} | {mark: value for mark, value in marks.items() if value}


def _open_chat(r: Restaurant, name: str, have: int, print_: int) -> dict[str, Any]:
    """The chat on the screen: the messages the page doesn't have yet and everything that can change. A chat that was just opened begins near its end."""
    chat = r.chats.get(name)
    begin = have if 0 < have <= len(chat.messages) else max(0, len(chat.messages) - SHOWN)
    plan = chat.plan.dump() if chat.plan else None
    plan_print = zlib.crc32(json.dumps(plan).encode()) if plan else 0
    folder = Path(chat.folder)
    return {"id": name, "title": chat.title, "archived": chat.archived, "source": chat.source, "choices": chat.choices, "from": begin,
            "folder": {"path": chat.folder, "name": "" if folder.parent == paths.WORK else folder.name or chat.folder},
            "messages": [message.dump() for message in chat.messages[begin:]],
            "status": r.kitchen.status.get(name), "seconds": r.kitchen.seconds(name), "stopping": r.kitchen.stopping(name),
            "writing": [{"by": by, "text": text} for by, text in r.kitchen.writing.get(name, {}).items()],
            "asking": [one.show() for one in r.kitchen.asking.get(name, ())],
            "plan": {"print": plan_print, **({} if plan_print == print_ else plan)} if plan else None,
            "queue": [{"id": one.id, "text": one.text, "mode": one.mode, "photos": len(one.photos)} for one in chat.queue],
            "rounds": r.kitchen.openable(chat)}


@command()
def state(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    """The page asks this again and again. If it knows everything already the answer waits a little for news."""
    same_run = given.get("run") == r.run
    version = _number(given, "version") if same_run else 0
    name = _text(given, "chat", 60) or None
    looking = given.get("looking") is True
    r.look(visitor.who, name if looking else None)
    if given.get("wait") is True and same_run:
        r.chats.wait(version, WAIT)
        r.look(visitor.who, name if looking else None)
    team_now = team.active()
    meters = {member.meter for member in team_now.values()}
    with r.chats.lock:
        new = r.chats.version
        changed, removed = r.chats.changed_since(version)
        if name and name not in r.chats:
            opened: dict | None = {"id": name, "missing": True}
        else:
            opened = _open_chat(r, name, _number(given, "have") if same_run else 0, _number(given, "plan")) if name else None
        chats = [_summary(r, one, chat) for one, chat in changed]
        planning = bool(name and name in r.chats and r.chats.get(name).plan)
    if looking:
        r.quota.refresh(meters, planning)
    return {"run": r.run, "version": new, "page": pages.fingerprint(), "team": r.team_print(), "chats": chats, "removed": removed if same_run else [],
            "open": opened, "quota": r.quota.show(meters), "backup": r.backup.state(), "computer": visitor.computer,
            "browser": {"on": browsing.connected(), "sites": settings.load()["browser_sites"], "now": browsing.sites()},
            **({"phone": r.phone_state()} if visitor.computer else {})}


@command()
def team_list(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    """The members and the settings."""
    chosen, installed = settings.load(), team.installed()
    members = []
    for name, member in team.known().items():
        if not member.offered or name not in installed and not member.core:
            continue
        good, weak, cost = team.about(member)
        members.append({"id": name, "name": member.name, "service": member.service, "group": member.group, "meter": member.meter, "good": good, "weak": weak,
                        "cost": cost, "core": member.core, "installed": name in installed, "on": name in installed and name not in chosen["hidden_members"],
                        "efforts": member.efforts, "effort": chosen["effort"].get(member.model, ""), "photos": member.photos, "goes_to": team.goes_to(member),
                        "auto": name in chosen["auto_members"], "searches": searches_web(member)})
    version, reader = updates.current(), team.photo_reader()
    return {"print": r.team_print(), "name": chosen["name"], "language": i18n.code(), "languages": [[code, own] for code, (_, own) in i18n.LANGUAGES.items()],
            "members": members, "photo_reader": reader.id if reader else "", "chef": team.default_chef(), "backup_chef": chosen["backup_chef"], "stages": {name: tr(title) for name, title in STAGES.items()},
            "addons": _addons(), "skills": [{"name": skill.name, "title": skill.title, "way": skill.way, "short": skill.short} for skill in skills.added().values()],
            "version": version | {"note": i18n.code() == "tr" and version.get("note_tr") or version.get("note", "")},
            "setup_done": chosen["setup_done"], "computer": computer.mode(), "message_limit": settings.LIMIT_MESSAGE, "windows": system.WINDOWS, "has_tailscale": tunnel.installed(),
            **({"autostart": system.autostart(), "chat_location": chosen["chat_location"], "drive_folder": str(synchronized_folder() or ""),
                "google": {"offered": google.offered(), "account": chosen["google_account"]},
                "paid_claude": chosen["paid_claude"], "data": str(paths.DATA), "screen": system.has_screen(), "server": chosen["server"], "frame": chosen["frame"]} if visitor.computer else {})}


def _addons() -> list[dict[str, Any]]:
    chosen = settings.load()["addons"]
    package = {"installed": codemap.installed(), "removable": codemap.removable(), "megabytes": codemap.MEGABYTES, "job": services.job(services.CODE_MAP)}
    return [{"name": name, "title": tr(title), "good": tr(good), "weak": tr(weak), "cost": tr(cost), "on": chosen.get(name, True),
             **(package if name == "graphify" else {"installed": True})} for name, (title, good, weak, cost) in skills.BUILT_IN.items()]


# --- Team and settings --------------------------------------------------------------------------------------------------------

@command()
def member(r: Restaurant, given: dict, visitor: Visitor) -> None:
    """Turn one member or all models of a group on or off."""
    name, on = _text(given, "id"), given.get("on") is True
    known = team.known()
    if name not in known:
        raise Refused(tr_core("Unknown member."))
    if on:  # Without a subscription it should say so now and not in the middle of the work.
        try:
            team.check(known[name])
        except Postponed as error:
            raise Refused(tr("{0} could not be turned on: {1}", known[name].name, error)) from error
    names = {one for one, member in known.items() if member.group == known[name].group} if given.get("group") is True else {name}
    with r.chats.lock:
        hidden = [one for one in settings.load()["hidden_members"] if one not in names] + ([] if on else sorted(names))
        settings.save(hidden_members=hidden)


@command()
def effort(r: Restaurant, given: dict, visitor: Visitor) -> None:
    """How long a model thinks. Empty: as the model does it by itself."""
    known, level = team.known().get(_text(given, "id")), _text(given, "level")
    if not known or level not in ("", *known.efforts):
        raise Refused(tr_core("This member has no such effort level."))
    with r.chats.lock:
        others = {model: value for model, value in settings.load()["effort"].items() if model != known.model}
        settings.save(effort=others | ({known.model: level} if level else {}))


@command()
def choose(r: Restaurant, given: dict, visitor: Visitor) -> None:
    """The settings that can be changed from every device."""
    changes: dict[str, Any] = {}
    for name in ("chef", "backup_chef"):
        if name in given:
            changes[name] = _text(given, name)
            if changes[name] and changes[name] not in team.active():
                raise Refused(tr("This member is off or not installed."))
    if "addon" in given:
        addon = _text(given, "addon")
        if addon not in skills.BUILT_IN:
            raise Refused(tr_core("Unknown plugin."))
        changes["addons"] = settings.load()["addons"] | {addon: given.get("on") is True}
    if "language" in given:  # The page, the messages, the notifications and the answers of the team all use the same language.
        if given["language"] not in i18n.LANGUAGES:
            raise Refused(tr_core("Invalid choice."))
        changes["language"] = given["language"]
        i18n.choose(given["language"])
    if "computer" in given:
        wanted = given["computer"]
        if wanted not in computer.MODES:
            raise Refused(tr_core("Invalid choice."))
        if not visitor.computer and computer.MODES.index(wanted) > computer.MODES.index(computer.mode()):
            raise Refused(tr("Only the computer itself can give the team more freedom. From here you can only take it back."))
        changes["computer"] = wanted
    if "setup_done" in given:
        changes["setup_done"] = given["setup_done"] is True
    with r.chats.lock:
        settings.save(**changes)


@command(computer=True)
def configure(r: Restaurant, given: dict, visitor: Visitor) -> None:
    """The settings that only the computer may change."""
    if "name" in given:
        name = " ".join(_text(given, "name").split())[:40]
        if not name:
            raise Refused(tr("Write a name."))
        settings.save(name=name)
    if "autostart" in given and system.autostart(given["autostart"] is True) is None:
        raise Refused(tr("This can't be changed from here on this computer."))
    if "paid_claude" in given:
        settings.save(paid_claude=given["paid_claude"] is True)
        services.forget("claude")
    if "auto" in given:  # An API model may work without being named. Each request costs the user money.
        name, known = _text(given, "auto"), team.known()
        if name not in known or known[name].service != "api":
            raise Refused(tr_core("Unknown member."))
        others = [one for one in settings.load()["auto_members"] if one != name]
        settings.save(auto_members=others + ([name] if given.get("on") is True else []))
    if "chat_location" in given:
        if given["chat_location"] not in ("computer", "drive"):
            raise Refused(tr_core("Invalid choice."))
        settings.save(chat_location=given["chat_location"])
        r.backup.soon() if google.connected() else r.backup.look()
    if "drive_folder" in given:
        folder = _text(given, "drive_folder")
        if folder and not Path(folder).is_dir():
            raise Refused(tr("This folder doesn't exist: {0}", folder))
        settings.save(drive_folder=folder)
        r.backup.look()
    if "google" in given:
        if given["google"] is True:
            google.connect(r.backup.soon)
        else:
            google.disconnect()
            r.backup.look()


# --- Chats --------------------------------------------------------------------------------------------------------------------

@command(limit=25_000_000)
def send(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    return {"chat": r.kitchen.send(given.get("chat"), str(given.get("text", "")), given.get("mode", "chat"), _text(given, "chef"), given.get("photos") or (),
                                   given.get("folder"), given.get("other"), given.get("roles"))}


@command()
def earlier(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    """The messages before one of them, at least from the one the user wants to see."""
    messages, before = r.chats.get(_text(given, "chat", 60)).messages, _number(given, "before")
    begin = max(0, min(before - SHOWN, _number(given, "want") - 3 if "want" in given else before))
    return {"from": begin, "messages": [message.dump() for message in messages[begin:before]]}


@command()
def search(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    return {"found": r.chats.search(_text(given, "words")[:200])[:200]}


@command()
def chat(r: Restaurant, given: dict, visitor: Visitor) -> None:
    """Rename or archive a chat."""
    name = _text(given, "chat")
    with r.chats.lock:
        found = r.chats.get(name)
        if "title" in given:
            title = " ".join(_text(given, "title").split())[:80]
            if not title:
                raise Refused(tr("Write a name for the chat."))
            found.title = title
        if "archived" in given:
            found.archived = given["archived"] is True
        r.chats.save(name)


@command()
def delete_chats(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    """For good. The page has asked the user before; sure has to say so again."""
    names = given.get("chats")
    if given.get("sure") is not True or not isinstance(names, list):
        raise ValueError
    deleted = 0
    for name in names:
        with r.chats.lock:
            if name not in r.chats:
                continue
            if name in r.kitchen.status:
                raise Refused(tr("Work is in progress in this chat."))
            r.chats.remove(name)
        r.backup.forget(name)
        deleted += 1
    return {"deleted": deleted}


@command()
def export(r: Restaurant, given: dict, visitor: Visitor) -> File:
    """One chat as a file, several as a zip. Without names: all."""
    names, format_, hide = given.get("chats"), _text(given, "format"), given.get("hide") is not False
    everything = dict(r.chats)
    chosen = [(name, everything[name]) for name in (names if isinstance(names, list) else everything) if name in everything]
    if not chosen:
        raise Refused(tr("Chat not found."))
    photos = paths.CHATS if given.get("photos") is True else None
    if len(chosen) == 1 and isinstance(names, list):
        name, only = chosen[0]
        return File(exporting.render(name, only, format_, hide, photos), exporting.FORMATS[format_])
    if format_ not in exporting.FORMATS:
        raise Refused(tr("Unknown file format."))
    return File(exporting.archive(chosen, format_, hide, photos), "application/zip")


@command()
def stop(r: Restaurant, given: dict, visitor: Visitor) -> None:
    r.kitchen.stop(_text(given, "chat"))


@command()
def next_message(r: Restaurant, given: dict, visitor: Visitor) -> None:
    """After a stop or an error the line only goes on when the user says so."""
    r.kitchen.next(_text(given, "chat"))


@command()
def unqueue(r: Restaurant, given: dict, visitor: Visitor) -> None:
    r.kitchen.unqueue(_text(given, "chat"), _text(given, "id"))


@command()
def permit(r: Restaurant, given: dict, visitor: Visitor) -> None:
    """The answer to a step on the computer: allow, rest (everything until the answer is finished) or deny."""
    r.kitchen.permit(_text(given, "chat"), _text(given, "id"), _text(given, "answer"))


# --- Plans and rounds ---------------------------------------------------------------------------------------------------------

@command()
def assign(r: Restaurant, given: dict, visitor: Visitor) -> None:
    r.kitchen.assign(_text(given, "chat"), _text(given, "plan"), given.get("task"), _text(given, "member"))


@command()
def approve(r: Restaurant, given: dict, visitor: Visitor) -> None:
    r.kitchen.approve(_text(given, "chat"), _text(given, "plan"), _text(given, "chef"), given.get("members"))


@command()
def drop_plan(r: Restaurant, given: dict, visitor: Visitor) -> None:
    r.kitchen.drop_plan(_text(given, "chat"))


@command()
def undo(r: Restaurant, given: dict, visitor: Visitor) -> None:
    r.kitchen.undo(_text(given, "chat"), _text(given, "round"))


@command()
def open_result(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    name = _text(given, "file")
    path = project.inside(r.kitchen.folder_of_result(_text(given, "chat"), name), name)
    if path.suffix.lower() not in (".html", ".htm"):
        raise Refused(tr_core("Only pages can be opened."))
    return {"address": f"/open/{r.show_result(path.parent)}/{quote(path.name)}"}


@command()
def files_there(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    """Which of the names in the messages are files that can be opened."""
    names, there = given["files"], []
    if not isinstance(names, list) or len(names) > 300:
        raise ValueError("files")
    for name in names:
        with contextlib.suppress(Refused, OSError, ValueError):
            r.kitchen.file_of(_text(given, "chat"), _text({"file": name}, "file"))
            there.append(name)
    return {"files": there}


@command()
def open_file(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    """Shown inside the app and never started: a program or a script comes as its text."""
    path = r.kitchen.file_of(_text(given, "chat"), _text(given, "file"))
    kind = results.TYPES.get(path.suffix.lower()[1:], "").partition("/")[0]
    if path.suffix.lower() in (".html", ".htm"):
        kind = "page"
    if kind in ("page", "image", "video", "audio"):
        return {"kind": kind, "address": f"/open/{r.show_result(path.parent)}/{quote(path.name)}"}
    if path.stat().st_size <= _LONGEST_TEXT:
        with contextlib.suppress(UnicodeDecodeError):
            text = path.read_bytes().decode("utf-8-sig")
            if "\0" not in text:
                return {"kind": "text", "text": text}
    return {"kind": "other"}


@command(computer=True)
def show_file(r: Restaurant, given: dict, visitor: Visitor) -> None:
    system.show_file(r.kitchen.file_of(_text(given, "chat"), _text(given, "file")))


@command()
def run_result(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    return r.kitchen.run_result(_text(given, "chat"), _text(given, "file"), _text(given, "input", 5000))


# --- Chats from elsewhere ------------------------------------------------------------------------------------------------------

@command(computer=True)
def import_programs(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    """The programs on this computer that have kept chats."""
    return {"programs": histories.names()}


@command(computer=True)
def import_look(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    return r.imports.look(_text(given, "program"))


@command(raw=True, limit=8_000_000_000)
def import_file(r: Restaurant, given: Upload, visitor: Visitor) -> dict:
    """An export of another service. The answer lists what is in it; nothing is taken over yet."""
    return r.imports.open(given.source, given.length, given.name)


@command()
def import_take(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    """Which folder the team works in is only for the computer to decide."""
    chosen = given["chosen"]
    if not all(type(number) is int and number >= 0 for number in chosen):
        raise ValueError("chosen")
    return r.imports.take(_text(given, "token"), chosen, given.get("folders") is True and visitor.computer)


@command()
def import_drop(r: Restaurant, given: dict, visitor: Visitor) -> None:
    r.imports.drop(_text(given, "token"))


# --- Folders ------------------------------------------------------------------------------------------------------------------

@command()
def folders(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    return {"folders": r.kitchen.folders()}


@command(computer=True)
def pick_folder(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    """The folder dialog of the system. Without one the page shows its own list, see list_folder."""
    chosen = system.choose_folder(str(Path.home()), tr("Work folder")) if system.has_screen() else None
    return {"folder": chosen if chosen is None else str(Path(chosen)) if chosen else ""}


@command(computer=True)
def list_folder(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    """The folders inside a folder, for choosing one in the page, as over SSH."""
    folder = Path(_text(given, "folder", 1000) or Path.home()).expanduser().resolve()
    try:
        inside = sorted((path.name for path in folder.iterdir() if path.is_dir() and not path.name.startswith((".", "$"))), key=str.lower)
    except OSError as error:
        raise Refused(tr("This folder can't be opened: {0}", error.strerror or folder)) from error
    return {"folder": str(folder), "parent": str(folder.parent) if folder.parent != folder else "", "folders": inside[:1000]}


@command(computer=True)
def allow_folder(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    """The team may work in it from now on, also when the user is on the phone."""
    folder = Path(_text(given, "folder", 1000))
    if not folder.is_absolute() or not folder.is_dir():
        raise Refused(tr("This folder doesn't exist: {0}", folder))
    if folder == folder.parent or folder.resolve() in (Path.home().resolve(), paths.ROOT):
        raise Refused(tr("Choose a folder for the project itself, not the whole disk or your home folder."))
    r.kitchen.allow_folder(str(folder))
    return {"folder": str(folder)}


@command()
def set_folder(r: Restaurant, given: dict, visitor: Visitor) -> None:
    r.kitchen.set_folder(_text(given, "chat"), _text(given, "folder", 1000))


# --- Phones and other devices ---------------------------------------------------------------------------------------------------

@command()
def notifications(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    if "off" in given:
        r.access.unsubscribe(_text(given, "off", 2000))
    elif "subscription" in given:
        r.subscribe(given["subscription"], visitor.origin, visitor.who)
    return {"key": push.encode(push.public_key(r.access.push_key()))}


@command(computer=True)
def server_install(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    """Set the restaurant up on a server. It happens in a terminal, where ssh asks for the password itself; the page never sees it."""
    address = _text(given, "address").strip()
    remote.read_address(address)
    line = [sys.executable, "-X", "utf8", str(paths.ROOT / "start.pyw"), "server", "install", address]
    return {"opened": system.open_terminal([*line, "--wait"]) if system.has_screen() else False, "command": system.join_command(line)}


@command()
def browser(r: Restaurant, given: dict, visitor: Visitor) -> None:
    """Connects or disconnects the browser. A phone may do it too: which sites it opens is decided on the computer."""
    browsing.connect() if given.get("on") is True else browsing.disconnect()


@command(computer=True)
def browser_sites(r: Restaurant, given: dict, visitor: Visitor) -> None:
    settings.save(browser_sites=browsing.clean_sites(given.get("sites")))


@command(computer=True)
def browser_sign_in(r: Restaurant, given: dict, visitor: Visitor) -> None:
    browsing.sign_in()


@command(computer=True)
def frame(r: Restaurant, given: dict, visitor: Visitor) -> None:
    color = _text(given, "color")
    if not re.fullmatch("#[0-9a-fA-F]{6}", color):
        raise Refused(tr_core("Invalid choice."))
    settings.save(frame=color)


@command(computer=True)
def server_open(r: Restaurant, given: dict, visitor: Visitor) -> None:
    """The window of the restaurant on the server, beside this one."""
    if not settings.load()["server"]:
        raise Refused(tr("No server has been set up yet."))
    subprocess.Popen([sys.executable, str(paths.ROOT / "start.pyw"), "server", "open"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, **system.QUIET)


@command(computer=True)
def phone(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    """Everything about who may come in from where."""
    if "home" in given:
        r.open_home(given["home"] is True)
        if r.home_problem:
            raise Refused(r.home_problem)
    if "internet" in given:
        r.set_internet(given["internet"] is True)
    if "own_name" in given:
        name = _text(given, "own_name").strip().lower().removeprefix("https://").strip("/")
        if name and ("." not in name or len(name) > 100 or not all(part and len(part) < 64 and part.replace("-", "a").isalnum() for part in name.split("."))):
            raise Refused(tr("Write the name only, such as restaurant.example.com."))
        r.set_internet(False, name)
    if "password" in given:
        r.access.set_password(_text(given, "password", 1000))
    if given.get("new_device") is True:
        r.access.open_door()
    if "sign_out" in given:
        r.access.sign_out(_text(given, "sign_out") or None)
    return r.phone_state()


@command(computer=True)
def qr_code(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    if given.get("close") is True:  # The code on the screen ends with its window.
        r.access.close_qr()
        return {}
    address = (r.internet or r.home).origin if r.internet or r.home else ""
    if not address:
        raise Refused(r.home_problem or tr("First turn on phone access."))
    squares = qr.matrix(f"{address}/#k={r.access.qr_code()}")  # What stands after # is sent to no server and to no preview.
    return {**r.phone_state(), "squares": squares}


@command(computer=True)
def link(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    """For another browser on this computer, or at the other end of an SSH tunnel."""
    return {"code": r.access.link_code(), "port": r.port}


@command()
def sign_out(r: Restaurant, given: dict, visitor: Visitor) -> None:
    """This device leaves. The computer itself can't be locked out."""
    if not visitor.computer:
        r.access.sign_out(visitor.who)


# --- AI services ----------------------------------------------------------------------------------------------------------------

@command()
def service_list(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    """Who is installed and signed in. The check starts the programs, so it can take a few seconds."""
    return {"services": services.overview(fresh=given.get("fresh") is True)}


@command(computer=True)
def service(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    """Install a program, sign in, answer its question or give up."""
    name, action = _text(given, "service"), _text(given, "action")
    if action == "answer":
        services.answer(name, _text(given, "text", 4000))
    elif action == "cancel":
        services.cancel(name)
    else:
        services.start(name, action)
    return {"services": services.overview()}


@command(computer=True)
def connections(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    """The API services. A key is never sent back, only its last characters."""
    saved = [{"id": name, **{field: entry[field] for field in ("name", "format", "address", "models")}, "key": secretstore.hint(api.secret_name(name))}
             for name, entry in api.connections().items()]
    known = [{"id": name, "name": title, "format": format_, "address": address, "key_page": page} for name, (title, format_, address, page) in api.PRESETS.items()]
    return {"connections": saved, "known": known}


@command(computer=True)
def connection_models(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    """What the service offers. Asking for the list costs nothing at any of the known services."""
    name, address, format_ = _text(given, "id"), _text(given, "address"), _text(given, "format")
    key = _text(given, "key", 1000).strip()
    if not key and name:
        saved = api.connections().get(name)
        if saved and saved["address"] == address.rstrip("/"):  # A saved key only ever goes to its own address.
            key = secretstore.get(api.secret_name(name))
    return {"models": api.available(format_, address, key)}


@command(computer=True, limit=2_000_000)
def connection_save(r: Restaurant, given: dict, visitor: Visitor) -> None:
    models = given["models"]
    if not isinstance(models, dict) or not all(isinstance(about, dict) for about in models.values()):
        raise ValueError
    key = _text(given, "key", 1000).strip()
    api.save(_text(given, "id"), _text(given, "name"), _text(given, "format"), _text(given, "address"), models, key or None)
    team.load()


@command(computer=True)
def connection_remove(r: Restaurant, given: dict, visitor: Visitor) -> None:
    api.remove(_text(given, "id"))
    team.load()


@command(computer=True)
def update(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    """Look for a new version, or install it and start anew."""
    if given.get("install") is not True:
        return {"new": updates.available(), **updates.state()}
    if r.busy():
        raise Refused(tr("The kitchen is busy. Update when it's done."))
    if against := updates.reason_against():
        raise Refused(against)
    installed = updates.prepare()
    if installed:
        r.renew.set()
    return {"installed": installed, **updates.state()}


@command()
def usage(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    """How much each model has been used in the last days, from the restaurant's own records."""
    known = {member.model: member for member in team.known().values()}
    rows = [{"name": known[model].name if model in known else model, "service": known[model].service if model in known else "", **row}
            for model, row in ledger.summary(30).items()]
    return {"days": 30, "models": sorted(rows, key=lambda row: -row["requests"])}


# --- Plugins --------------------------------------------------------------------------------------------------------------------

@command(computer=True)
def plugins(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    listed = [{"name": name, "title": entry["title"], "on": entry["on"], "source": entry.get("source", ""), "program": entry.get("command", ""),
               "where": entry.get("url") or " ".join([entry["command"], *entry.get("args", [])]), "values": entry.get("secrets", [])}
              for name, entry in servers.saved().items()]
    return {"skills": [{"name": skill.name, "title": skill.title, "description": skill.description, "way": skill.way, "source": skill.source, "short": skill.short}
                       for skill in skills.added().values()], "servers": listed, "addons": _addons()}


@command(computer=True)
def plugin_find(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    """What is behind an address, a path or a command, what the public registry has, or our own suggestions. Adds nothing yet."""
    if "catalog" in given:
        return install.catalog_offer(_text(given,"catalog"))
    if "address" in given:
        return install.look(_text(given, "address", 100_000))
    return install.search(_text(given, "words")) if _text(given, "words").strip() else install.suggested() | {"catalog": install.CATALOG}


@command(computer=True)
def plugin_add(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    """Only what the user has seen and ticked. A new server is tried at once, so that the user knows whether it works."""
    done = install.add(_text(given, "token"), list(given.get("skills") or ()), list(given.get("servers") or ()), given.get("values") or {})
    with ThreadPoolExecutor(8) as pool:
        tried = dict(zip(done["servers"], pool.map(_try_server, done["servers"])))
    return {**done, "tried": tried}


def _try_server(name: str) -> dict[str, Any]:
    entry = servers.active().get(name) or {}
    begin = time.monotonic()
    try:
        client = mcp.Client(name, entry)
        try:
            tools = client.list()
        finally:
            client.close()
        return {"ok": True, "tools": [{"name": tool["name"], "about": str(tool.get("description") or "")[:200]} for tool in tools],
                "seconds": round(time.monotonic() - begin, 1)}
    except (Postponed, OSError, KeyError, ValueError) as error:
        return {"ok": False, "error": str(error)[:500]}


@command(computer=True)
def code_map(r: Restaurant, given: dict, visitor: Visitor) -> dict:
    """Install the package behind the built-in code map, give up, remove it, or just tell how it is."""
    work = {"install": services.install_code_map, "cancel": lambda: services.cancel(services.CODE_MAP), "remove": codemap.remove}.get(given.get("action"))
    if work:
        work()
    return next(one for one in _addons() if one["name"] == "graphify")


@command(computer=True)
def plugin(r: Restaurant, given: dict, visitor: Visitor) -> dict | None:
    """Change, try or remove one plugin."""
    kind, name = _text(given, "kind"), _text(given, "name")
    if name not in (skills.added() if kind == "skill" else servers.saved()):
        raise Refused(tr("This plugin is no longer there."))
    if given.get("remove") is True:
        install.remove_skill(name) if kind == "skill" else servers.remove(name)
    elif kind == "skill" and "short" in given:
        skills.set_short(name, _text(given, "short", 40))
    elif kind == "skill":
        skills.set_way(name, _text(given, "way"))
    elif given.get("try") is True:
        return _try_server(name)
    else:
        servers.switch(name, given.get("on") is True)
    return None
