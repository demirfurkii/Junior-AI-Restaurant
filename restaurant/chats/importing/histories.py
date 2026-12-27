"""The chats that programs on this computer have kept. Everything is only read; nothing is changed or sent anywhere.

A program is a class with a name, ``here()`` and ``chats()``. Large histories only give the titles at first: ``Found.later`` reads the rest.
"""
from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import sqlite3
from functools import partial
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator
from urllib.parse import unquote, urlparse

from ... import paths, system
from ...errors import KitchenError
from ...providers import openai, programs
from ..store import USER
from . import formats
from .found import Found, seconds

_log = logging.getLogger(__name__)
_BROKEN = (ValueError, KeyError, TypeError, AttributeError, IndexError, OSError, sqlite3.Error, RecursionError)


def _home(*parts: str) -> Path:
    return Path.home().joinpath(*parts)


def _settings(*parts: str) -> Path:
    """Where programs with a window keep their files."""
    base = os.environ.get("APPDATA") if system.WINDOWS else os.environ.get("XDG_CONFIG_HOME")
    return Path(base or _home("AppData/Roaming" if system.WINDOWS else ".config")).joinpath(*parts)


def _json(path: Path) -> Any:
    return json.loads(path.read_text("utf-8-sig", "replace"))


def _json_lines(path: Path) -> Iterator[Any]:
    with path.open(encoding="utf-8", errors="replace") as file:
        for line in file:
            with contextlib.suppress(ValueError):  # The last line of a running session can be unfinished.
                yield json.loads(line)


@contextlib.contextmanager
def _database(path: Path) -> Iterator[sqlite3.Connection]:
    with contextlib.closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=5)) as database:
        database.row_factory = sqlite3.Row
        yield database


def _each(files: Iterable[Path], read: Callable[[Path], Found | None]) -> Iterator[Found]:
    """One file that can't be read must not hide the others."""
    for path in files:
        try:
            if found := read(path):
                yield found
        except _BROKEN as error:
            _log.info("The history file %s could not be read: %s", path.name, type(error).__name__)


def _ours(folder: str) -> bool:
    """What the restaurant itself has asked is no chat of the user."""
    path = Path(folder)
    return bool(folder) and any(path == base or base in path.parents for base in (paths.DATA, paths.ROOT / "restoran"))


# --- Programs that write a file for each chat --------------------------------------------------------------------------------

_TAGS = re.compile(r"<(system-reminder|local-command-caveat|local-command-stdout|local-command-stderr|command-message|task-notification|tools-used-before-summary)>.*?</\1>", re.S)


def _typed(text: str) -> str:
    """What the user really wrote: Claude Code adds notes to it and writes commands as tags."""
    text = _TAGS.sub("", text)
    text = re.sub(r"<command-name>\s*(.*?)\s*</command-name>", r"\1 ", text, flags=re.S)
    text = re.sub(r"\s*<command-args>\s*(.*?)\s*</command-args>", r" \1", text, flags=re.S).strip()
    return "" if text.startswith("[Request interrupted") else text


def _claude_code_text(entry: dict) -> str:
    if entry.get("type") not in ("user", "assistant") or any(entry.get(mark) for mark in ("isMeta", "isSidechain", "isCompactSummary", "isVisibleInTranscriptOnly")):
        return ""
    text = formats.text_of((entry.get("message") or {}).get("content"))
    return _typed(text) if entry["type"] == "user" else text


def _read_claude_code(path: Path, found: Found, held: contextlib.ExitStack) -> None:
    for entry in _json_lines(path):
        found.say(USER if entry.get("type") == "user" else "Claude Code", _claude_code_text(entry), seconds(entry.get("timestamp")))


def _claude_code(path: Path) -> Found | None:
    """These files can have hundreds of megabytes, so only the title and the beginning are read."""
    found, titles, first = Found("Claude Code", path.stem, time=path.stat().st_mtime), {}, ""
    with path.open("rb") as file:
        for line in file:
            if line.startswith((b'{"type":"custom-title"', b'{"type":"ai-title"', b'{"type":"summary"')):
                entry = json.loads(line)
                titles[entry["type"]] = entry.get("customTitle") or entry.get("aiTitle") or entry.get("summary")
            elif not first and b'"type":"user"' in line:
                entry = json.loads(line)
                if first := _claude_code_text(entry):
                    found.folder, found.begun = str(entry.get("cwd") or ""), seconds(entry.get("timestamp"))
    found.title = titles.get("custom-title") or titles.get("ai-title") or titles.get("summary") or first
    found.later = partial(_read_claude_code, path)
    return found if first and not _ours(found.folder) else None


def _gemini_cli(path: Path) -> Found:
    return formats.gemini_cli(_json_lines(path) if path.suffix == ".jsonl" else [_json(path)])


def _continue(path: Path) -> Found:
    found = formats.continue_dev(_json(path))
    found.time = path.stat().st_mtime
    return found


def _vs_code(path: Path) -> Found:
    if path.suffix == ".json":
        return formats.copilot(_json(path))
    state: Any = {}
    for change in _json_lines(path):  # The first line is the whole session, the others say what has changed since.
        kind, place, value = change.get("kind"), change.get("k") or [], change.get("v")
        if kind == 0:
            state = value
            continue
        *way, last = place
        target = state
        for step in way:
            target = target[step]
        if kind == 1:
            target[last] = value
        elif kind == 2:
            entries = target[last] if isinstance(target, list) else target.setdefault(last, [])
            if change.get("i") is not None:
                del entries[change["i"]:]
            entries.extend(value or ())
        elif kind == 3:
            del target[last]
    return formats.copilot(state)


def _lm_studio(path: Path) -> Found:
    return formats.lm_studio(_json(path), path.name.partition(".")[0])


def _cline(app: str, path: Path) -> Found:
    found = formats.cline(_json(path), app, path.parent.name)
    about = path.parent / "history_item.json"
    if about.is_file():
        found.title = str(_json(about).get("task") or "")
    return found


def _jan(path: Path) -> Found:
    thread = _json(path)
    found = Found("Jan", str(thread.get("id") or path.parent.name), str(thread.get("title") or (thread.get("metadata") or {}).get("title") or ""),
                  seconds(thread.get("created")), seconds(thread.get("updated")))
    for message in _json_lines(path.with_name("messages.jsonl")):
        if message.get("role") in ("user", "assistant"):
            found.say(USER if message["role"] == "user" else "Jan", formats.text_of(message.get("content")), seconds(message.get("created_at")))
    return found


# --- Programs with a database ------------------------------------------------------------------------------------------------

def _antigravity(base: Path) -> Iterator[Found]:
    with _database(base / "conversation_summaries.db") as database:
        rows = [dict(row) for row in database.execute("SELECT * FROM conversation_summaries")]
    for row in rows:
        log = base / "brain" / row["conversation_id"] / ".system_generated/logs/transcript_full.jsonl"
        places = json.loads(row.get("workspace_uris") or "[]")
        folder = unquote(urlparse(places[0]).path) if places else ""
        folder = str(Path(folder.lstrip("/") if system.WINDOWS else folder)) if folder else ""
        if not log.is_file() or row.get("parent_conversation_id") or _ours(folder):
            continue
        found = Found("Antigravity", row["conversation_id"], row.get("title") or "", 0, seconds(row.get("last_modified_time")), folder)
        try:
            for step in _json_lines(log):
                said, when = str(step.get("content") or ""), seconds(step.get("created_at"))
                if step.get("type") == "USER_INPUT":
                    request = re.search(r"<USER_REQUEST>(.*?)</USER_REQUEST>", said, re.S)
                    found.say(USER, request[1] if request else said, when)
                elif step.get("type") == "PLANNER_RESPONSE":
                    found.say("Antigravity", said, when)
        except _BROKEN as error:
            _log.info("A chat of Antigravity could not be read: %s", type(error).__name__)
        yield found


def _open_code(base: Path) -> Iterator[Found]:
    path = base / "opencode.db"

    def read(found: Found, held: contextlib.ExitStack) -> None:
        with _database(path) as database:
            parts: dict[str, list[str]] = {}
            for part in database.execute("SELECT message_id, data FROM part WHERE session_id = ? ORDER BY id", (found.id,)):
                data = json.loads(part["data"])
                if data.get("type") == "text" and not data.get("synthetic"):
                    parts.setdefault(part["message_id"], []).append(str(data.get("text") or ""))
            for message in database.execute("SELECT id, data, time_created FROM message WHERE session_id = ? ORDER BY time_created, id", (found.id,)):
                found.say(USER if json.loads(message["data"]).get("role") == "user" else "OpenCode", "\n\n".join(parts.get(message["id"], ())), seconds(message["time_created"]))
    with _database(path) as database:
        rows = database.execute("SELECT id, title, directory, time_created, time_updated FROM session WHERE parent_id IS NULL").fetchall()
    for row in rows:
        yield Found("OpenCode", row["id"], row["title"], seconds(row["time_created"]), seconds(row["time_updated"]), row["directory"], later=read)


def _ollama(path: Path) -> Iterator[Found]:
    with _database(path) as database:
        for chat in database.execute("SELECT id, title, created_at FROM chats").fetchall():
            found = Found("Ollama", str(chat["id"]), chat["title"] or "", seconds(chat["created_at"]))
            for message in database.execute("SELECT role, content, model_name, created_at FROM messages WHERE chat_id = ? ORDER BY id", (chat["id"],)):
                if message["role"] in ("user", "assistant"):
                    found.say(USER if message["role"] == "user" else message["model_name"] or "Ollama", message["content"], seconds(message["created_at"]))
            yield found


def _cursor(path: Path) -> Iterator[Found]:
    def entries(database: sqlite3.Connection, begin: str) -> Iterator[tuple[str, dict]]:
        for key, value in database.execute("SELECT key, value FROM cursorDiskKV WHERE key >= ? AND key < ?", (begin + ":", begin + ";")):
            with contextlib.suppress(ValueError, TypeError):
                if isinstance(data := json.loads(value), dict):
                    yield key, data

    def say(found: Found, bubbles: Iterable[dict]) -> None:
        for bubble in bubbles:
            found.say(USER if bubble.get("type") == 1 else "Cursor", bubble.get("text"), seconds(bubble.get("createdAt")))

    def read(order: list[str], found: Found, held: contextlib.ExitStack) -> None:
        with _database(path) as database:
            said = {key.rpartition(":")[2]: bubble for key, bubble in entries(database, f"bubbleId:{found.id}")}
        say(found, (said[one] for one in order if one in said))
    with _database(path) as database:
        for key, chat in entries(database, "composerData"):
            found = Found("Cursor", key.partition(":")[2], chat.get("name") or "", seconds(chat.get("createdAt")), seconds(chat.get("lastUpdatedAt")))
            say(found, chat.get("conversation") or ())  # Older versions kept the messages here.
            order = [one.get("bubbleId") for one in chat.get("fullConversationHeadersOnly") or ()]
            if order and not found.messages:
                found.later = partial(read, order)
            yield found


def _goose(path: Path) -> Iterator[Found]:
    with _database(path) as database:
        for chat in database.execute("SELECT * FROM sessions").fetchall():
            chat = dict(chat)
            if chat.get("session_type") not in (None, "", "user"):
                continue
            found = Found("Goose", str(chat["id"]), chat.get("name") or chat.get("description") or "", seconds(chat.get("created_at")), seconds(chat.get("updated_at")),
                          chat.get("working_dir") or "")
            for message in database.execute("SELECT role, content_json, created_timestamp FROM messages WHERE session_id = ? ORDER BY id", (chat["id"],)):
                found.say(USER if message["role"] == "user" else "Goose", formats.text_of(json.loads(message["content_json"] or "[]")), seconds(message["created_timestamp"]))
            yield found


def _codex() -> Iterator[Found]:
    """Asked from the program itself, because its files are compressed in a way older versions of Python can't read."""
    path = programs.path_of("codex")
    shared: list[Callable[[str, dict], Any]] = []

    def read(found: Found, held: contextlib.ExitStack) -> None:
        if not shared:  # One program for all chats that were chosen.
            shared.append(held.enter_context(openai.app_server(path, 600)))
            held.callback(shared.clear)
        for turn in shared[0]("thread/read", {"threadId": found.id, "includeTurns": True})["thread"]["turns"]:
            when, items = seconds(turn.get("startedAt")), turn["items"]
            answers = [item for item in items if item["type"] == "agentMessage"]
            finals = [item for item in answers if item.get("phase") != "commentary"] or answers
            for item in items:
                if item["type"] == "userMessage":
                    found.say(USER, formats.text_of(item["content"]), when)
                elif item in finals:
                    found.say("Codex", item["text"], seconds(turn.get("completedAt")) or when)
    with openai.app_server(path) as call:
        for archived in (False, True):
            page: dict[str, Any] = {"limit": 100, "archived": archived}
            while True:
                answer = call("thread/list", page)
                for one in answer["data"]:
                    if not one.get("ephemeral") and not one.get("parentThreadId") and not _ours(str(one.get("cwd") or "")):
                        yield Found("Codex", one["id"], one.get("name") or one.get("preview") or "", seconds(one.get("createdAt")), seconds(one.get("updatedAt")),
                                    str(one.get("cwd") or ""), later=read)
                if not answer.get("nextCursor"):
                    break
                page["cursor"] = answer["nextCursor"]


# --- All of them -----------------------------------------------------------------------------------------------------------------

_EDITORS = ("Code", "Code - Insiders", "VSCodium", "Cursor", "Windsurf")
_EXTENSIONS = {"Cline": "saoudrizwan.claude-dev", "Roo Code": "rooveterinaryinc.roo-cline", "Kilo Code": "kilocode.kilo-code"}


def _files(base: Path, *patterns: str) -> list[Path]:
    return [path for pattern in patterns for path in base.glob(pattern)]


def _data(*parts: str) -> Path:
    return Path(os.environ.get("XDG_DATA_HOME") or _home(".local/share")).joinpath(*parts)


def _sources() -> dict[str, Callable[[], Iterator[Found]]]:
    """The programs that have left something here, by the names their users know."""
    found: dict[str, Callable[[], Iterator[Found]]] = {}

    def files(app: str, read: Callable[[Path], Found | None], listed: list[Path]) -> None:
        if listed:
            found[app] = partial(_each, listed, read)

    def database(app: str, read: Callable[[Path], Iterator[Found]], *places: Path) -> None:
        if places := tuple(place for place in places if place.exists()):
            found[app] = lambda: (one for place in places for one in read(place))
    files("Claude Code", _claude_code, _files(_home(".claude/projects"), "*/*.jsonl"))
    if system.find_program("codex") and _home(".codex/sessions").is_dir():
        found["Codex"] = _codex
    database("Antigravity", _antigravity, *(place.parent for name in ("antigravity", "antigravity-cli")
                                            if (place := _home(".gemini", name, "conversation_summaries.db")).is_file()))
    files("Gemini CLI", _gemini_cli, _files(_home(".gemini/tmp"), "*/chats/session-*.json", "*/chats/session-*.jsonl"))
    database("Cursor", _cursor, _settings("Cursor/User/globalStorage/state.vscdb"))
    files("GitHub Copilot", _vs_code, [path for editor in _EDITORS for path in _files(
        _settings(editor, "User"), "workspaceStorage/*/chatSessions/*.json", "workspaceStorage/*/chatSessions/*.jsonl",
        "globalStorage/emptyWindowChatSessions/*.json", "globalStorage/emptyWindowChatSessions/*.jsonl")])
    for app, extension in _EXTENSIONS.items():
        files(app, partial(_cline, app), [path for editor in _EDITORS for path in _files(_settings(editor, "User/globalStorage", extension), "tasks/*/ui_messages.json")])
    files("Continue", _continue, [path for path in _files(_home(".continue/sessions"), "*.json") if path.name != "sessions.json"])
    database("OpenCode", _open_code, *(place.parent for place in [_data("opencode/opencode.db")] if place.is_file()))
    database("Goose", _goose, _data("goose/sessions/sessions.db"), _settings("Block/goose/data/sessions/sessions.db"))
    files("LM Studio", _lm_studio, _files(_home(".lmstudio/conversations"), "**/*.conversation.json"))
    files("Jan", _jan, _files(_settings("Jan/data/threads"), "*/thread.json") or _files(_data("Jan/data/threads"), "*/thread.json"))
    database("Ollama", _ollama, Path(os.environ.get("LOCALAPPDATA") or _home(".ollama"), "Ollama/db.sqlite") if system.WINDOWS else _home(".ollama/db.sqlite"))
    return found


def names() -> list[str]:
    return list(_sources())


def chats(program: str) -> Iterator[Found]:
    """Raises KitchenError if the program itself has to be asked and doesn't answer."""
    source = _sources().get(program)
    try:
        for found in source() if source else ():
            if found.messages or found.later:
                yield found.complete()
    except KitchenError:
        raise
    except _BROKEN as error:
        _log.warning("The history of %s could not be read: %s", program, type(error).__name__, exc_info=True)
