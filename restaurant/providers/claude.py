"""Claude through Claude Code, with the user's own Claude plan. It can look into the project folder itself, but not write."""
from __future__ import annotations

import json
from dataclasses import replace
import re
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Callable, Sequence

from .. import process, settings, storage
from ..errors import Billed, Hopeless, Postponed, QuotaExhausted, SignedOut
from ..i18n import tr, tr_core
from . import programs
from .base import WEB_RULE, Answer, Listener, Question, event

EFFORTS = ["low", "medium", "high", "xhigh", "max"]
READERS = ["Read", "Glob", "Grep"]
WEB = ["WebSearch", "WebFetch"]
_ready: tuple[float, list[str]] | None = None


def command() -> list[str]:
    """The base command, after checking that the sign-in belongs to a plan and not to an account billed per use."""
    global _ready
    if _ready and time.monotonic() - _ready[0] < 600:  # The user may have changed the account in the meantime.
        return list(_ready[1])
    path = str(programs.path_of("claude"))
    try:
        status = json.loads(process.run([path, "auth", "status"], seconds=30).output)
        manual = process.run([path, "--help"], seconds=30).output
    except (ValueError, OSError) as error:
        raise Postponed(tr_core("The Claude sign-in could not be checked: {0}", error)) from error
    if not status.get("loggedIn"):
        raise SignedOut(tr("{0} is signed out. Sign in again under Settings > AI services.", "Claude"))
    method = status.get("authMethod")
    plan = status.get("apiProvider") == "firstParty" and method in ("claude.ai", "oauth_token")
    if not plan and not settings.load()["paid_claude"]:
        raise Billed(tr("Claude is connected with '{0}', not with a subscription; stopped so that you are not charged.", method))
    if "--restricted" not in manual:  # Without it, an API key in the user's own settings could be used.
        raise Hopeless(tr("{0} is out of date. Update it under Settings > AI services.", "Claude Code"))
    _ready = time.monotonic(), [path, "-p", "--restricted", "--strict-mcp-config", "--no-session-persistence"]
    return list(_ready[1])


def forget_sign_in() -> None:
    global _ready
    _ready = None


def check(model: str) -> str:
    command()
    return ""


def _listen(question: Question) -> Callable[[str], None]:
    """Finds the text of the answer in the lines Claude Code writes while it works. What it says before it looks something up makes way for what follows."""
    listener = Listener(question.heard)

    def line(text: str) -> None:
        nonlocal listener
        inside = event(text).get("event") or {}
        if inside.get("type") == "message_start":
            listener = Listener(question.heard)
        elif inside.get("type") == "content_block_delta":
            listener((inside.get("delta") or {}).get("text") or "")
    return line


def ask(question: Question, hidden_files: Sequence[str] = (), servers: dict[str, dict] | None = None) -> Answer:
    """Copy only explicitly attached photos outside protected chat storage for one request."""
    if not question.photos:
        return _ask(question, hidden_files, servers)
    with tempfile.TemporaryDirectory(prefix="junior-photos-") as directory:
        shelf = Path(directory)
        text = question.text
        photos = []
        for index, original in enumerate(question.photos):
            original = Path(original)
            if original.is_symlink() or original.name.endswith((".local.jpg", ".yerel.jpg")):
                raise Postponed("This photo is restricted to local models.")
            data = original.read_bytes()
            if len(data)>20_000_000 or not (data.startswith(b"\xff\xd8\xff") or data.startswith(b"\x89PNG\r\n\x1a\n")):
                raise Postponed("Invalid photo.")
            target = shelf / (str(index)+(".jpg" if data.startswith(b"\xff") else ".png"))
            target.write_bytes(data)
            text = text.replace(str(original),str(target)).replace(original.as_posix(),target.as_posix())
            photos.append(target)
        text += "\nRead the attached image files before answering: "+", ".join(map(str,photos))
        staged = replace(question,text=text,photos=tuple(photos),shelves=(*question.shelves,shelf))
        return _ask(staged,hidden_files,servers)


def _ask(question: Question, hidden_files: Sequence[str] = (), servers: dict[str, dict] | None = None) -> Answer:
    """hidden_files: patterns nobody reads. servers: MCP servers, name -> settings; all their tools are allowed."""
    reads = bool(question.folder or question.shelves)
    allowed = list(WEB) if question.web else []  # Nobody could approve anything on a screen, so they run without asking.
    text = tr_core(WEB_RULE) + question.text if question.web else question.text
    line = command() + ["--model", question.model, "--output-format"]
    line += ["stream-json", "--verbose", "--include-partial-messages"] if question.heard else ["json"]
    if question.effort:
        line += ["--effort", question.effort]
    line += ["--tools", ",".join((READERS if reads else []) + allowed)]
    if reads and hidden_files:
        line += ["--disallowedTools", *hidden_files]
    for shelf in question.shelves:
        line += ["--add-dir", str(shelf)]
    allowed += [f"mcp__{name}" for name in servers or {}]
    seconds = question.seconds or (900 if question.folder else 300) * (2 if question.effort in ("xhigh", "max") else 1)
    with tempfile.TemporaryDirectory() as private:
        if servers:  # In a file: a key among the settings would be visible in the computer's list of running programs.
            file = Path(private) / "servers.json"
            storage.write_json(file, {"mcpServers": servers}, private=True)
            line += ["--mcp-config", str(file)]
        if allowed:
            line += ["--allowedTools", *allowed]
        done = process.run(line, text, question.folder or private, seconds, question.stop,
                           too_late=tr("The chef did not answer in {0} minutes.", seconds // 60), heard=_listen(question) if question.heard else None)
    answer = next((one for one in map(event, reversed(done.output.splitlines())) if one.get("type") == "result"), None)
    if not answer:
        raise Postponed(tr("The chef couldn't answer: {0}", (done.errors or done.output)[-300:]))
    result = answer.get("result")
    if answer.get("is_error") and re.search(r"(?i)usage limit|hit your .{0,30}limit|limit reached|limit.{0,20}resets", str(result)):
        raise QuotaExhausted(tr("Out of quota: {0}\nTo go on without waiting, pick another member from the chef list below the message box "
                                "or set a backup chef in Settings.", str(result)[:300]))
    if answer.get("is_error") or done.code or not isinstance(result, str):
        forget_sign_in()
        raise Postponed(tr("The chef couldn't answer (the limit may be used up): {0}\nTo go on without waiting, pick another member from "
                           "the chef list below the message box and write again.", str(result or answer.get("subtype"))[:300]))
    usage = answer.get("usage", {})
    read = sum(usage.get(name) or 0 for name in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    return Answer(result, read, usage.get("output_tokens", 0))


def usage_report() -> str:
    """The text of Claude Code's own /usage page. Sends no question."""
    with tempfile.TemporaryDirectory() as empty:
        done = subprocess.run([*command(), "--output-format", "json", "/usage"], cwd=empty, env=process.clean_environment(), stdin=subprocess.DEVNULL,
                              capture_output=True, encoding="utf-8", errors="replace", timeout=60, **programs.system.QUIET)
    return json.loads(done.stdout)["result"]
