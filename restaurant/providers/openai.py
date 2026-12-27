"""GPT through OpenAI's Codex program, with the user's own ChatGPT plan. It only sees the text it is given; no tools but web search."""
from __future__ import annotations

import contextlib
import functools
import itertools
import json
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable, Iterator

from .. import process
from ..errors import Hopeless, Postponed, QuotaExhausted, SignedOut, Stopped
from ..i18n import tr, tr_core
from ..privacy import mask
from . import programs
from .base import NO_TOOLS, ONLY_WEB, Answer, Question, event, patience

DEFAULT = "gpt-6.3-astra"
LONGEST = 600_000  # Characters; the model reads about 270 thousand tokens at once.
PLANS = ("plus", "pro", "team")  # The plans that include the use. Those billed per use are left out.
# What Codex would give the model besides the text: commands, files, pictures, other agents, and the apps connected to the ChatGPT account,
# which can read and send the user's mail.
_OFF = {"apps", "browser_use", "browser_use_external", "computer_use", "goals", "hooks", "host_skills_read", "image_generation", "in_app_browser",
        "multi_agent", "plugins", "shell_tool", "skill_mcp_dependency_install", "sleep_tool", "tool_suggest", "unified_exec", "view_image"}
# What Codex would add to every question: the time zone, the folder with the user's name in its path, their skills.
_ADDED = ("include_environment_context", "include_permissions_instructions", "skills.include_instructions")
_LOOSE = "This version of Codex can't be kept from using tools. Look for an update of the restaurant."
LOCK = threading.Lock()


@functools.lru_cache(maxsize=1)
def _switches(path: Path, changed: float) -> tuple[str, ...]:
    """The options that turn it off. Codex refuses names its version doesn't know, so it is asked for its list first."""
    for quiet in ([part for name in _ADDED for part in ("-c", f"{name}=false")], []):
        listed = process.run([path, *quiet, "features", "list"], folder=programs.scratch("codex"), environment=programs.environment(path)).output
        known = {line.split()[0] for line in listed.splitlines() if line.strip()}
        if "shell_tool" in known:
            return (*quiet, *(part for name in sorted(_OFF & known) for part in ("--disable", name)))
    raise Hopeless(tr_core(_LOOSE))


def _is_loose(line: str) -> bool:
    """Whether Codex reports the use of a tool that should be off: a new version may have brought one that isn't in the list above."""
    item = event(line).get("item", {})
    return item.get("type") == "command_execution" or item.get("type") == "mcp_tool_call" and item.get("server") != "codex"


@contextlib.contextmanager
def app_server(path: Path, seconds: float = 40) -> Iterator[Callable[[str, dict], dict]]:
    """Codex's own interface for other programs, for what needs no model: account, quota and old chats. It gives a function to call a method."""
    server = process.start([str(path), "app-server", "--stdio"], env=programs.environment(path), cwd=programs.scratch("codex"),
                           stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    timer = threading.Timer(seconds, server.kill)  # The first start after an update is slow.
    timer.start()
    numbers = itertools.count(1)

    def send(message: dict) -> None:
        server.stdin.write((json.dumps({"jsonrpc": "2.0", **message}) + "\n").encode())
        server.stdin.flush()

    def call(method: str, parameters: dict) -> dict:
        number = next(numbers)
        send({"id": number, "method": method, "params": parameters})
        for line in server.stdout:
            answer = json.loads(line)
            if answer.get("id") == number and "method" not in answer:
                return answer["result"]
        raise Postponed(tr("{0} did not answer.", programs.NAMES["codex"]))
    try:
        call("initialize", {"clientInfo": {"name": "junior", "version": "1.0"}})
        send({"method": "initialized", "params": {}})
        yield call
    finally:
        timer.cancel()
        server.kill()
        server.wait()
        with contextlib.suppress(OSError):
            server.stdin.close()
        server.stdout.close()


def _account(path: Path) -> tuple[dict, dict]:
    """Account and remaining quota. Sends no question and uses no quota."""
    with app_server(path) as call:
        account = call("account/read", {"refreshToken": False})["account"]
        if account is None:
            raise SignedOut(tr("{0} is signed out. Sign in again under Settings > AI services.", "ChatGPT"))
        return account, call("account/rateLimits/read", {})


def limits() -> dict:
    return _account(programs.path_of("codex"))[1]["rateLimits"]


def models() -> dict[str, tuple[str, list[str]]]:
    """The models this account may use: id -> (name, effort levels)."""
    listed = json.loads((Path.home() / ".codex/models_cache.json").read_bytes())["models"]
    return {model["slug"]: (re.sub(r"(?<=\d)-(?=[A-Z])", " ", model["display_name"]),
                            [level["effort"] for level in model["supported_reasoning_levels"]])
            for model in listed if model.get("visibility") == "list"}


def _verified(model: str) -> Path:
    """The program, if account, plan, quota and credits are as they should be."""
    path = programs.path_of("codex")
    try:
        account, usage = _account(path)
        if model not in models():
            raise Postponed(tr_core("{0} is not in the model list of this ChatGPT account.", model))
        if account["type"] != "chatgpt" or account["planType"] not in PLANS:
            raise Hopeless(tr("This account doesn't seem to have a ChatGPT Plus, Pro or Team subscription."))
        quota = usage["rateLimits"]
        windows = [quota[name] for name in ("primary", "secondary") if quota.get(name)]  # Not every plan has both.
        if full := [window for window in windows if window["usedPercent"] >= 95]:
            renewed = max(window.get("resetsAt") or 0 for window in full)
            raise QuotaExhausted(tr("Your ChatGPT quota is used up. It renews around {0}.", time.strftime("%d.%m %H:%M", time.localtime(renewed)))
                                 if renewed else tr("Your ChatGPT quota is used up."))
        credits = quota["credits"]
        if (quota["planType"] != account["planType"] or usage.get("ordinaryUsageAllowed") is not True or quota["limitId"] != "codex"
                or credits.get("hasCredits") is not False or credits.get("unlimited") is not False
                or credits.get("balance") not in (None, "0", "0.00", 0) or not windows):
            raise Hopeless(tr_core("The check of GPT's included quota or credits did not pass."))
    except (KeyError, TypeError, ValueError, AttributeError, OSError):
        raise Postponed(tr("Codex's account and quota could not be read. It may be signed out, or a new version may have changed "
                           "the format.")) from None
    return path


def check(model: str) -> str:
    with LOCK:
        try:
            _verified(model)
        except QuotaExhausted as quota:
            return str(quota)
    return ""


def ask(question: Question) -> Answer:
    if not 1 <= len(question.text.strip()) <= LONGEST:
        raise Postponed(tr("The task text is too long."))
    text, restore = mask(question.text)
    text = tr_core(ONLY_WEB if question.web else NO_TOOLS) + tr_core("Today is {0}.\n", time.strftime("%Y-%m-%d")) + text
    loose = threading.Event()
    while not LOCK.acquire(timeout=0.5):
        process.check(question.stop)
    try:
        path = _verified(question.model)
        line = [str(path), "exec", "--ignore-user-config", "--ephemeral", "--no-subagents", "--skip-git-repo-check", "--sandbox", "read-only",
                *_switches(path, path.stat().st_mtime), "-c", 'approval_policy="never"',
                "-c", f'web_search="{"live" if question.web else "disabled"}"', "-c", 'model_provider="openai"',
                "-c", 'forced_login_method="chatgpt"', "-c", "project_doc_max_bytes=0"]
        if question.effort:
            line += ["-c", f'model_reasoning_effort="{question.effort}"']
        for photo in question.photos:
            line += ["--image", str(photo)]
        done = process.run([*line, "--model", question.model, "--json", "-"], text, programs.scratch("codex"),
                           question.seconds or patience(text, question.effort), lambda: loose.is_set() or question.stop(),
                           programs.environment(path), heard=lambda said: _is_loose(said) and loose.set())
    except Stopped:
        if not loose.is_set():
            raise
    finally:
        LOCK.release()
    if loose.is_set():
        raise Hopeless(tr_core(_LOOSE))
    if done.code or not done.output.strip():
        raise Postponed(tr("The sign-in, the quota or the program could not be verified. It was not tried again."))
    messages, tokens = [], {}
    for reported in map(event, done.output.splitlines()):
        if reported.get("type") in ("error", "turn.failed"):
            raise Postponed(tr_core("The Codex request failed."))
        item = reported.get("item", {})
        if reported.get("type") == "item.completed" and item.get("type") == "agent_message":
            messages.append(item["text"])
        tokens = reported.get("usage") or tokens
    if not messages:
        raise Postponed(tr_core("No answer came from GPT."))
    return Answer(restore(messages[-1]), tokens.get("input_tokens", 0), tokens.get("output_tokens", 0))
