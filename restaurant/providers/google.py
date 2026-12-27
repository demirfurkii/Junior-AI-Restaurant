"""Gemini through Google's Antigravity program, with the user's own Google AI plan. Text only; no tools but web search."""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path

from .. import process
from ..errors import Hopeless, Postponed, QuotaExhausted
from ..i18n import tr, tr_core
from ..privacy import mask
from . import programs
from .base import NO_TOOLS, ONLY_WEB, Answer, Question, patience

DEFAULT = "agy"  # Antigravity's own default model; "agy/gemini-helium" is the model with that name.
LONGEST = 800_000  # Characters. A game of 525 thousand in one file was 270 thousand tokens; the limit of the model is 512 thousand.
PIECE = 90_000  # Antigravity silently drops everything after about 190 thousand characters of one message.
LEVELS = ["low", "medium", "high", "xhigh", "max"]
LOCK = threading.Lock()
# Settings of Antigravity that only change how it looks, its input box or the chosen model. If there is any other, such as one
# that changes the provider, the project, the rights or the tools, it is not run.
_HARMLESS = {
    "$schema", "colorScheme", "lightColorScheme", "darkColorScheme", "theme", "altScreenMode", "agentMode", "agentViewOnStart",
    "notifications", "showTips", "showFeedbackSurvey", "showThinking", "editor", "editorMode", "vimInsertFirst", "verbosity",
    "runningLightSpeed", "copyOnSelect", "usageIndicators", "hideActiveItems", "pickerGrouping", "queuedMessages",
    "clearScrollbackOnResize", "historySize", "useTerminalCursor", "disableSlashCommands", "model", "voice", "trustedWorkspaces",
    "useG1Credits"}
_CLOSED = {"useG1Credits": False, "toolPermission": "strict"}
# What is denied is denied in every mode: only web search and page reading are open.
_WEB = {"useG1Credits": False, "toolPermission": "request-review", "permissions": {
    "allow": ["read_url(*)"],
    "deny": ["command(*)", "write_file(*)", "read_file(*)", "mcp(*)", "execute_url(*)", "download_url(*)"]}}


def _setup() -> tuple[str, dict[str, str]]:
    path = programs.path_of("agy")
    environment = programs.environment(path) | {"AGY_CLI_DISABLE_AUTO_UPDATE": "true"}  # Not in the middle of a job.
    folder = Path.home() / ".gemini/antigravity-cli"
    try:
        chosen = json.loads((folder / "settings.json").read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        chosen = {}
    if chosen.get("useG1Credits", False) is not False:
        raise Hopeless(tr_core('Antigravity: "Use AI Credits" is on or unclear, so it was not run.'))
    if other := set(chosen) - _HARMLESS:
        raise Hopeless(tr_core("An option in the Antigravity settings needs a look: {0}", ", ".join(sorted(other))))
    if any((folder / name).exists() for name in ("mcp_config.json", "hooks.json", "plugins", "agents")):
        raise Hopeless(tr_core("The Google plugin or tool settings need a look."))
    return str(path), environment


def _run(line: list[str], environment: dict[str, str], text: str = "", seconds: float = 20, stop=process.never) -> str:
    done = process.run(line, text, programs.scratch("agy"), seconds, stop, environment)
    if done.code or not done.output.strip():
        raise Postponed(tr("The sign-in, the quota or the program could not be verified. It was not tried again."))
    return done.output.strip()


def family(model: str) -> str:
    """Google counts Gemini and Claude separately; when one is used up the other goes on."""
    return "claude" if "claude" in model else "gemini"


def usage() -> dict:
    path, environment = _setup()
    return json.loads(_run([path, "usage", "--json"], environment))


def models() -> dict[str, tuple[str, list[str]]]:
    """The models of this account: id -> (name, effort levels). Sends no question."""
    path, environment = _setup()
    found: dict[str, tuple[str, list[str]]] = {}
    # A line is "gemini-helium-high<TAB>Gemini Helium (High)". The Orchestrator has no level and starts helpers of its own.
    for model, level, name in re.findall(rf"^([\w.-]+)-({'|'.join(LEVELS)})\t(.+?) \(\w+\)\s*$", _run([path, "models"], environment), re.M):
        found.setdefault("agy/" + model, (name + " (Google)" * ("claude" in model), []))[1].append(level)
    return found


def _verify(path: str, environment: dict[str, str], model: str) -> None:
    try:
        status = json.loads(_run([path, "usage", "--json"], environment))
    except ValueError:
        raise Postponed(tr_core("Antigravity's quota could not be read. A new version may have changed the format.")) from None
    plan = next((status[name] for name in ("plan", "planName", "subscriptionTier", "tier", "tierName") if status.get(name)), None)
    if plan is not None and (not isinstance(plan, str) or not re.fullmatch(r"(google ai |google |g1[-_ ])?(pro|ultra)", plan, re.I)):
        raise Hopeless(tr_core("agy usage did not confirm a personal Pro/Ultra plan. Nothing was sent."))
    if any(status.get(name) for name in ("projectId", "cloudProject", "apiKey", "useG1Credits", "payAsYouGo", "overageEnabled")):
        raise Hopeless(tr_core("Google billing redirection was detected."))
    called = status.get("command") or {}
    groups = (called.get("data") or {}).get("groups", [])
    if status.get("status") != "SUCCESS" or called.get("name") != "usage" or not groups:
        raise Postponed(tr("Antigravity's sign-in or quota could not be verified."))
    groups = [group for group in groups if family(model) in str(group.get("name", "")).lower()]
    if not groups:
        raise Postponed(tr_core("Antigravity doesn't show the quota of this model."))
    for group in groups:
        buckets = group.get("buckets") or []
        names = [bucket.get("name", "").lower() for bucket in buckets]
        if not all(any(name.startswith(start) for name in names) for start in ("weekly", "five")):
            raise Hopeless(tr("Antigravity's quota could not be read. A Google AI Pro or Ultra subscription is needed."))
        for bucket in buckets:
            left = bucket.get("remaining_fraction")
            if type(left) in (float, int) and left == 0:
                raise QuotaExhausted(tr("The Claude quota of your Google account is used up.") if family(model) == "claude"
                                     else tr("Your Antigravity quota is used up."))
            if type(left) not in (float, int) or not 0 < left <= 1:
                raise Postponed(tr_core("Antigravity's quota is used up or unclear."))


def check(model: str) -> str:
    with LOCK:
        try:
            _verify(*_setup(), model)
        except QuotaExhausted as quota:
            return str(quota)
    return ""


def _pieces(text: str) -> list[str]:
    """A long text is divided at line ends and sent in the same conversation."""
    parts = []
    while len(text) > PIECE:
        place = text.rfind("\n", 0, PIECE) + 1 or PIECE
        parts.append(text[:place])
        text = text[place:]
    parts.append(text)
    count = len(parts)
    if count == 1:
        return parts
    return [tr_core("I am sending one text in {0} parts, this is part {1}. ", count, number)
            + (tr_core('Write only "ok" and wait for the next one.') if number < count else
               tr_core("The text is complete: join the parts and do what the whole text asks."))
            + tr_core("\n--- part {0} ---\n", number) + part for number, part in enumerate(parts, 1)]


def ask(question: Question) -> Answer:
    if not 1 <= len(question.text.strip()) <= LONGEST:
        raise Postponed(tr("The task text is too long."))
    text, restore = mask(question.text)
    text = tr_core(ONLY_WEB if question.web else NO_TOOLS) + text
    while not LOCK.acquire(timeout=0.5):
        process.check(question.stop)
    try:
        path, environment = _setup()
        _verify(path, environment, question.model)
        seconds = question.seconds or patience(text, question.effort)
        line = [path]
        if name := question.model.partition("/")[2]:
            line += ["--model", name]
        if question.effort:
            line += ["--effort", question.effort]
        # Input as a stream keeps the question off the command line and means that nobody sits at a terminal.
        line += ["--input-format", "stream-json", "--output-format", "stream-json", "--mode", "plan",
                 "--settings", json.dumps(_WEB if question.web else _CLOSED), "--disable-slash-commands", "--print-timeout", f"{seconds}s"]
        parts = _pieces(text)
        messages = "".join(json.dumps({"event": "user", "message": {"content": part}}) + "\n" for part in parts)
        output = _run(line, environment, messages, seconds + 15, question.stop)
    finally:
        LOCK.release()
    try:
        results = [event["result"] for event in map(json.loads, output.splitlines()) if "result" in event]
        complete = len(results) == len(parts) and all(result.get("status") == "SUCCESS" for result in results)
        answer = results[-1]["response"] if complete else None
    except (ValueError, AttributeError, KeyError, TypeError):
        raise Postponed(tr_core("Antigravity's answer could not be read. A new version may have changed the format.")) from None
    if not complete:
        raise Postponed(tr_core("Antigravity did not receive the whole text."))
    if not isinstance(answer, str):
        raise Postponed(tr_core("Antigravity's answer could not be verified."))
    return Answer(restore(answer))
