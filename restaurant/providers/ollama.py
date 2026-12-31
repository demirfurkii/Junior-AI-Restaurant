"""Local models through Ollama on this computer. Nothing leaves the computer."""
from __future__ import annotations

import base64
import http.client
import json
import re
import time
from typing import Any, Callable, Sequence

from .. import settings, system
from ..errors import ContextExhausted, Postponed, Stopped
from ..i18n import tr, tr_core
from ..process import Stop, never
from .base import Answer, Listener, Question
from .stream import send
from .tools import Call, Tool, Turn, converse

def context_error(text: str) -> bool:
    return bool(re.search(r"prompt is (?:too long|longer)|context (?:length|window).*(?:exceed|limit|available)|exceed.*context|input length.*exceed", text, re.I))


ADDRESS = "http://127.0.0.1:11434"
_known: dict[str, dict] = {}


def call(path: str, body: Any = None, seconds: float = 10, stop: Stop = never, piece: Callable[[dict], None] | None = None) -> dict:
    """The last JSON object of the answer; every one that arrives on the way is given to ``piece``."""
    try:
        with send(ADDRESS + path, body=body, seconds=seconds, stop=stop) as response:
            if response.status != 200:
                detail = response.read(300).decode("utf-8", "replace")
                fail = ContextExhausted if response.status in (400,413) and context_error(detail) else Postponed
                raise fail(tr_core("Ollama returned an error ({0}): {1}", response.status, detail))
            last = {}
            for line in response:
                last = json.loads(line)
                if piece:
                    piece(last)
            return last
    except (OSError, ValueError, http.client.HTTPException) as error:
        raise Postponed(tr("Ollama could not be reached, took too long or cut its answer short: {0}", error)) from error


def installed() -> list[dict]:
    """[{"name", "size"}] of the models on this computer, without those that run on somebody else's server."""
    listed = call("/api/tags")["models"]
    return [{"name": model["name"], "size": model.get("size", 0)} for model in listed
            if "cloud" not in model["name"].lower() and not model.get("remote_model") and not model.get("remote_host")]


def details(model: str) -> dict:
    """{"abilities": what the model can do, "context": tokens it can read}; it doesn't change while Ollama runs."""
    if model not in _known:
        about = call("/api/show", {"model": model})
        context = next((value for name, value in about.get("model_info", {}).items() if name.endswith(".context_length")), 0)
        _known[model] = {"abilities": set(about.get("capabilities") or ()), "context": context or 0}
    return _known[model]


def start(seconds: float = 40, stop: Stop = never) -> bool:
    """Start Ollama if it is installed but closed. True when it answers."""
    for attempt in range(2):
        try:
            call("/api/version", seconds=5)
            return True
        except Stopped:
            raise
        except Postponed:
            if attempt or not system.start_ollama():
                return False
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline and not stop():
            time.sleep(1)
            try:
                call("/api/version", seconds=3)
                return True
            except Postponed:
                continue
    return False


def ask(question: Question, tools: Sequence[Tool] = ()) -> Answer:
    model, chosen = question.model, settings.load()
    if "cloud" in model.lower():
        raise Postponed(tr_core("{0} is a cloud model; only local models are used here.", model))
    about = details(model)
    seconds = question.seconds or chosen["local_seconds"]
    body = {"model": model, "keep_alive": "2m",
            "options": {"temperature": 0.2, "num_ctx": min(chosen["local_context"], about["context"] or 1 << 30), "num_predict": 6000}}
    if model.startswith("qwen") or "thinking" in about["abilities"] and not model.startswith("gpt-oss"):
        body["think"] = False  # The thinking mode of small models can end in an endless loop.
    if question.shape:
        body["format"] = question.shape
    message: dict[str, Any] = {"role": "user", "content": question.text}
    if question.photos:
        message["images"] = [base64.b64encode(photo.read_bytes()).decode() for photo in question.photos]
    if "tools" not in about["abilities"]:
        tools = ()

    def turn(messages: list, offered: Sequence[Tool]) -> Turn:
        texts, calls, heard = [], [], Listener(question.heard)

        def piece(part: dict) -> None:
            if "error" in part:
                fail = ContextExhausted if context_error(str(part["error"])) else Postponed
                raise fail(tr("{0} couldn't answer: {1}", model, part["error"]))
            said = part.get("message", {})
            texts.append(said.get("content", ""))
            heard(texts[-1])
            calls.extend(Call("", one["function"]["name"], one["function"].get("arguments", {})) for one in said.get("tool_calls") or ())
        functions = {"tools": [{"type": "function", "function": {"name": tool.name, "description": tool.description,
                                                                 "parameters": tool.parameters}} for tool in offered]} if offered else {}
        last = call("/api/chat", body | functions | {"messages": messages}, seconds, question.stop, piece)
        text = "".join(texts)
        reply = {"role": "assistant", "content": text, "tool_calls": [
            {"function": {"name": one.name, "arguments": one.arguments}} for one in calls]}
        return Turn(text, [reply], calls, last.get("prompt_eval_count", 0), last.get("eval_count", 0), cut=last.get("done_reason") == "length")

    def results(outputs: list[tuple[Call, str]]) -> list:
        return [{"role": "tool", "tool_name": one.name, "content": output} for one, output in outputs]
    return converse(turn, [message], results, tools, question.stop, longest=6000)
