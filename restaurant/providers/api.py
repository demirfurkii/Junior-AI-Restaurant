"""Models of any service with an API key, and servers in the user's own network such as LM Studio, llama.cpp or vLLM.

Three request formats cover them all: "chat" (OpenAI-compatible chat/completions, spoken by nearly everyone), "responses"
(OpenAI itself) and "messages" (Anthropic). These requests are billed by the service, so no API model is ever chosen by the
program on its own; see team.py.
"""
from __future__ import annotations

import http.client
import json
import re
import threading
import time
from typing import Any, Sequence

from .. import paths, secretstore, storage
from ..chats.photos import data_url, media_type
from ..errors import Hopeless, Postponed, QuotaExhausted, Refused
from ..i18n import tr
from ..privacy import Mask
from ..process import Stop, check
from .base import Answer, Heard, Listener, Question, patience
from .stream import check_address, events, get_json, is_nearby, send
from .tools import Call, Tool, Turn, converse

PREFIX = "api:"
PRESETS = {  # id: name, request format, address, page where the user gets a key
    "openai": ("OpenAI", "responses", "https://api.openai.com/v1", "https://platform.openai.com/api-keys"),
    "anthropic": ("Anthropic", "messages", "https://api.anthropic.com/v1", "https://platform.claude.com/settings/keys"),
    "gemini": ("Google Gemini", "chat", "https://generativelanguage.googleapis.com/v1beta/openai", "https://aistudio.google.com/apikey"),
    "openrouter": ("OpenRouter", "chat", "https://openrouter.ai/api/v1", "https://openrouter.ai/settings/keys"),
    "deepseek": ("DeepSeek", "chat", "https://api.deepseek.com/v1", "https://platform.deepseek.com/api_keys"),
    "mistral": ("Mistral", "chat", "https://api.mistral.ai/v1", "https://console.mistral.ai/api-keys"),
    "xai": ("xAI", "chat", "https://api.x.ai/v1", "https://console.x.ai"),
    "groq": ("Groq", "chat", "https://api.groq.com/openai/v1", "https://console.groq.com/keys"),
    "moonshot": ("Moonshot (Kimi)", "chat", "https://api.moonshot.ai/v1", "https://platform.moonshot.ai/console/api-keys"),
    "qwen": ("Qwen (Alibaba)", "chat", "https://dashscope-intl.aliyuncs.com/compatible-mode/v1", "https://modelstudio.console.alibabacloud.com/"),
    "zai": ("Z.ai (GLM)", "chat", "https://api.z.ai/api/paas/v4", "https://z.ai/manage-apikey/apikey-list"),
    "together": ("Together AI", "chat", "https://api.together.xyz/v1", "https://api.together.ai/settings/api-keys"),
    "huggingface": ("Hugging Face", "chat", "https://router.huggingface.co/v1", "https://huggingface.co/settings/tokens"),
    "nvidia": ("NVIDIA", "chat", "https://integrate.api.nvidia.com/v1", "https://build.nvidia.com/settings/api-keys"),
    "lmstudio": ("LM Studio", "chat", "http://127.0.0.1:1234/v1", ""),
    "llamacpp": ("llama.cpp", "chat", "http://127.0.0.1:8080/v1", ""),
    "vllm": ("vLLM", "chat", "http://127.0.0.1:8000/v1", ""),
}
FORMATS = ("chat", "responses", "messages")
_NOT_FOR_TEXT = re.compile(r"(?i)embed|whisper|\btts|dall-e|image|moderation|audio|realtime|transcri|babbage|davinci|sora|veo|imagen|lyria"
                           r"|rerank|guard|speech|voice|-search-|aqa$")
_SEES = re.compile(r"(?i)gpt-[4-9]|\bo[1-9]\b|claude|gemini|grok-[4-9]|vision|-vl\b|pixtral|llava|gemma-[3-9]|kimi-k[2-9]\.")
_LEVELS = ("low", "medium", "high", "xhigh", "max")
_lock = threading.Lock()


# --- Connections ----------------------------------------------------------------------------------------------------------

def connections() -> dict[str, dict]:
    """id -> {"name", "format", "address", "models": {model id: {"name", "photos", "tools", "efforts", "context", "answer"}}}"""
    return storage.read_json(paths.CONNECTIONS, {})


def secret_name(connection: str) -> str:
    return "api:" + connection


def save(connection: str, name: str, format_: str, address: str, models: dict[str, dict], key: str | None = None) -> None:
    """key: None keeps the saved one."""
    if not re.fullmatch(r"[a-z0-9-]{1,40}", connection) or not name.strip() or format_ not in FORMATS or not models:
        raise Refused(tr("Something is missing: the name, the address or a model."))
    address = check_address(address)
    known = connections().get(connection)
    if known and key is None and known["address"] != address:
        raise Refused(tr("The address has changed. Type the key again, so that it isn't sent to a place you didn't mean."))
    if key is not None and re.search(r"[^\x21-\x7e]", key):
        raise Refused(tr("The key contains a character that can't be part of a key. Copy it again."))
    if key is not None:
        secretstore.put(secret_name(connection), key)
    with _lock:
        entry = {"name": name.strip()[:60], "format": format_, "address": address, "models": models}
        storage.write_json(paths.CONNECTIONS, {**connections(), connection: entry})


def remove(connection: str) -> None:
    secretstore.remove(secret_name(connection))
    with _lock:
        storage.write_json(paths.CONNECTIONS, {name: entry for name, entry in connections().items() if name != connection})


def split(model: str) -> tuple[str, str]:
    """"api:openrouter/z-ai/glm" -> ("openrouter", "z-ai/glm")"""
    connection, _, name = model.removeprefix(PREFIX).partition("/")
    return connection, name


def details(model: str) -> tuple[dict, dict]:
    """The connection and what is known about the model."""
    connection, name = split(model)
    try:
        entry = connections()[connection]
        return entry, entry["models"][name]
    except KeyError:
        raise Hopeless(tr("This API model is no longer connected. Look at Settings > API models.")) from None


def goes_to(model: str) -> str:
    """Name of the service that gets the text, or an empty text if it stays in the user's own network."""
    entry, _ = details(model)
    return "" if _is_own(entry["address"]) else entry["name"]


def _is_own(address: str) -> bool:
    return is_nearby(http.client.urlsplit(address).hostname or "")


def _headers(format_: str, key: str) -> dict[str, str]:
    if format_ == "messages":
        return {"anthropic-version": "2026-10-21"} | ({"x-api-key": key} if key else {})
    return {"Authorization": f"Bearer {key}"} if key else {}


def available(format_: str, address: str, key: str) -> dict[str, dict]:
    """The text models the service offers for this key, as they are saved in a connection."""
    address = check_address(address)
    host = http.client.urlsplit(address).netloc
    try:
        status, content = get_json(address + "/models" + ("?limit=1000" if format_ == "messages" else ""), _headers(format_, key))
    except (OSError, http.client.HTTPException) as error:
        raise Postponed(tr("{0} could not be reached: {1}", host, _without(key, str(error)))) from error
    if status != 200:
        raise _failure(status, content, host, key)
    listed = content.get("data", content.get("models")) if isinstance(content, dict) else content
    if not isinstance(listed, list):
        raise Postponed(tr("{0} did not send a list of models.", host))
    found = {}
    for model in listed:
        name = str(model.get("id") or model.get("name") or "").removeprefix("models/") if isinstance(model, dict) else ""
        inside = model.get("architecture") or {} if name else {}
        makes, takes = inside.get("output_modalities"), inside.get("input_modalities")
        if not name or makes and "text" not in makes or not makes and _NOT_FOR_TEXT.search(name):
            continue
        can = model.get("capabilities") if isinstance(model.get("capabilities"), dict) else {}
        supported, effort = model.get("supported_parameters"), can.get("effort") or {}
        efforts = [level for level in _LEVELS if (effort.get(level) or {}).get("supported")] if isinstance(effort, dict) else []
        sees = "image" in takes if takes else can["image_input"].get("supported") if "image_input" in can else \
            can["vision"] if "vision" in can else bool(_SEES.search(name))
        found[name] = {
            "name": str(model.get("display_name") or model.get("name") or name).removeprefix("models/")[:80], "photos": bool(sees),
            "tools": "tools" in supported if supported else can.get("function_calling", True) is not False,
            "efforts": efforts or [level for level in _LEVELS if level in ((model.get("reasoning") or {}).get("supported_efforts") or ())],
            "context": model.get("context_length") or model.get("max_input_tokens") or model.get("max_context_length") or 0,
            "answer": model.get("max_tokens") if isinstance(model.get("max_tokens"), int) else 0}
    return found


# --- Errors ---------------------------------------------------------------------------------------------------------------

def _without(key: str, text: str) -> str:
    """Some services repeat the key in their error message."""
    return (text.replace(key, "…") if key else text)[:400]


def _explanation(content: Any) -> str:
    if isinstance(content, list) and content:  # Gemini puts its error into a list.
        content = content[0]
    if isinstance(content, dict):
        error = content.get("error") or content.get("message") or content.get("detail") or content
        return str(error.get("message") or error if isinstance(error, dict) else error)
    return str(content or "")


def _failure(status: int, content: Any, name: str, key: str) -> Postponed:
    text = _without(key, _explanation(content))
    if status == 402 or re.search(r"(?i)insufficient.{0,20}(quota|balance|credit|funds)|billing|credit balance", text):
        return QuotaExhausted(tr("{0}: the balance or the quota is used up. {1}", name, text))
    if status in (401, 403) or status == 400 and re.search(r"(?i)api key", text):
        return Hopeless(tr("{0} did not accept the key: {1}", name, text))
    if status == 429:
        return QuotaExhausted(tr("{0} allows no more requests right now: {1}", name, text))
    return Postponed(tr("{0} returned an error ({1}): {2}", name, status, text))


# --- The three request formats --------------------------------------------------------------------------------------------

def _arguments(text: str) -> Any:
    try:
        return json.loads(text or "{}")
    except ValueError:
        return text


class Chat:
    path = "/chat/completions"
    optional = {"stream_options": "stream_options", "reasoning_effort": "reasoning", "tools": "tool"}  # Field -> the word a server refuses it with.

    @staticmethod
    def first(question: Question, text: str) -> list:
        photos = [{"type": "image_url", "image_url": {"url": data_url(photo)}} for photo in question.photos]
        return [{"role": "user", "content": [{"type": "text", "text": text}, *photos] if photos else text}]

    @staticmethod
    def body(question: Question, about: dict, messages: list, tools: Sequence[Tool]) -> dict:
        functions = [{"type": "function", "function": {"name": tool.name, "description": tool.description, "parameters": tool.parameters}}
                     for tool in tools]
        return {"messages": messages, "stream": True, "stream_options": {"include_usage": True}} | (
            {"tools": functions} if functions else {}) | ({"reasoning_effort": question.effort} if question.effort else {})

    @staticmethod
    def read(response, heard: Heard) -> Turn:
        texts, calls, extra, usage, ended = [], {}, [], {}, ""
        for event in events(response):
            if event.get("error"):
                raise Postponed(_explanation(event)[:400])
            usage = event.get("usage") or usage
            for choice in event.get("choices") or ():
                ended, delta = choice.get("finish_reason") or ended, choice.get("delta") or choice.get("message") or {}
                texts.append(delta.get("content") or "")
                heard(texts[-1])
                extra += delta.get("reasoning_details") or ()
                for position, part in enumerate(delta.get("tool_calls") or ()):
                    call = calls.setdefault(part.get("index", position), {"type": "function", "id": "", "function": {"name": "", "arguments": ""}})
                    # Everything the service adds, such as Gemini's thought signature, has to come back with the results.
                    call.update({name: value for name, value in part.items() if name not in ("index", "function") and value})
                    function = part.get("function") or {}
                    call["function"]["name"] += function.get("name") or ""
                    call["function"]["arguments"] += function.get("arguments") or ""
        listed = [calls[number] for number in sorted(calls)]
        for number, call in enumerate(listed):
            call["id"] = call["id"] or f"call_{number}"
        text = "".join(texts)
        message = {"role": "assistant", "content": text or None, "tool_calls": listed} | ({"reasoning_details": extra} if extra else {})
        if not ended and not text and not listed:
            raise ValueError("empty answer")
        return Turn(text, [message], [Call(one["id"], one["function"]["name"], _arguments(one["function"]["arguments"])) for one in listed],
                    usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0, float(usage.get("cost") or 0), ended == "length")

    @staticmethod
    def results(outputs: list[tuple[Call, str]]) -> list:
        return [{"role": "tool", "tool_call_id": call.id, "content": output} for call, output in outputs]


class Responses:
    path = "/responses"
    optional = {"include": "ncrypted", "reasoning": "reasoning"}

    @staticmethod
    def first(question: Question, text: str) -> list:
        photos = [{"type": "input_image", "image_url": data_url(photo)} for photo in question.photos]
        return [{"role": "user", "content": [{"type": "input_text", "text": text}, *photos]}]

    @staticmethod
    def body(question: Question, about: dict, messages: list, tools: Sequence[Tool]) -> dict:
        functions = [{"type": "function", "name": tool.name, "description": tool.description, "parameters": tool.parameters, "strict": False}
                     for tool in tools]
        return {"input": messages, "stream": True, "store": False} | (  # store: OpenAI doesn't keep the conversation.
            {"tools": functions, "include": ["reasoning.encrypted_content"]} if functions else {}) | (
            {"reasoning": {"effort": question.effort}} if question.effort else {})

    @staticmethod
    def read(response, heard: Heard) -> Turn:
        for event in events(response):
            kind = event.get("type", "")
            if kind == "response.output_text.delta":
                heard(event.get("delta") or "")
            if kind in ("error", "response.failed"):
                raise Postponed(_explanation(event.get("response") or event)[:400])
            if kind in ("response.completed", "response.incomplete"):
                whole = event["response"]
                output, usage = whole.get("output") or [], whole.get("usage") or {}
                text = "".join(part.get("text", "") for item in output if item.get("type") == "message" for part in item.get("content") or ())
                calls = [Call(item["call_id"], item["name"], _arguments(item.get("arguments", ""))) for item in output
                         if item.get("type") == "function_call"]
                return Turn(text, output, calls, usage.get("input_tokens") or 0, usage.get("output_tokens") or 0, cut=kind.endswith("incomplete"))
        raise ValueError("incomplete answer")

    @staticmethod
    def results(outputs: list[tuple[Call, str]]) -> list:
        return [{"type": "function_call_output", "call_id": call.id, "output": output} for call, output in outputs]


class Messages:
    path = "/messages"
    optional = {"output_config": "effort"}

    @staticmethod
    def first(question: Question, text: str) -> list:
        photos = [{"type": "image", "source": {"type": "base64", "media_type": media_type(photo.name), "data": data_url(photo).partition(",")[2]}} for photo in question.photos]
        return [{"role": "user", "content": [*photos, {"type": "text", "text": text}]}]

    @staticmethod
    def body(question: Question, about: dict, messages: list, tools: Sequence[Tool]) -> dict:
        functions = [{"name": tool.name, "description": tool.description, "input_schema": tool.parameters} for tool in tools]
        return {"messages": messages, "stream": True, "max_tokens": min(about.get("answer") or 32000, 64000)} | (
            {"tools": functions} if functions else {}) | ({"output_config": {"effort": question.effort}} if question.effort else {})

    @staticmethod
    def read(response, heard: Heard) -> Turn:
        blocks, usage, ended = {}, {}, ""
        for event in events(response):
            kind = event.get("type")
            if kind == "error":
                raise Postponed(_explanation(event)[:400])
            if kind == "message_start":
                usage = event["message"].get("usage") or {}
            elif kind == "content_block_start":
                blocks[event["index"]] = dict(event["content_block"], **({"input": ""} if event["content_block"]["type"] == "tool_use" else {}))
            elif kind == "content_block_delta":
                block, delta = blocks[event["index"]], event["delta"]
                heard(delta.get("text") or "")
                for name, field in (("text", "text"), ("thinking", "thinking"), ("signature", "signature"), ("partial_json", "input")):
                    if name in delta:
                        block[field] = block.get(field, "") + delta[name]
            elif kind == "message_delta":
                ended, usage = event["delta"].get("stop_reason") or ended, usage | (event.get("usage") or {})
        if not ended:
            raise ValueError("incomplete answer")
        content = [blocks[number] for number in sorted(blocks)]
        calls = []
        for block in content:
            if block["type"] == "tool_use":
                wanted = _arguments(block["input"])
                block["input"] = wanted if isinstance(wanted, dict) else {}
                calls.append(Call(block["id"], block["name"], wanted))
        read = sum(usage.get(name) or 0 for name in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        return Turn("".join(block["text"] for block in content if block["type"] == "text"), [{"role": "assistant", "content": content}],
                    calls if ended == "tool_use" else [], read, usage.get("output_tokens") or 0, cut=ended == "max_tokens")

    @staticmethod
    def results(outputs: list[tuple[Call, str]]) -> list:
        return [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": call.id, "content": output} for call, output in outputs]}]


# --- Asking ---------------------------------------------------------------------------------------------------------------

def _request(entry: dict, model: str, key: str, format_, body: dict, seconds: float, stop: Stop, heard: Heard) -> Turn:
    """One request, again after a short wait if the service is busy, and without an optional field if the server doesn't know it."""
    url, headers, dropped = entry["address"] + format_.path, _headers(entry["format"], key), set()
    for pause in (2, 5, 15, 30, 0):
        wanted = {"model": model} | {name: value for name, value in body.items() if name not in dropped}
        try:
            with send(url, headers | {"Accept": "text/event-stream"}, wanted, seconds, stop) as response:
                if response.status == 200:
                    turn = format_.read(response, heard)
                else:
                    turn, answer = None, response.read(100_000)
                    status, wait = response.status, response.headers.get("Retry-After") or ""
        except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException) as error:
            raise Postponed(tr("{0} could not be reached or its answer was cut short: {1}", entry["name"], _without(key, str(error)))) from error
        if turn:
            return turn
        try:
            content = json.loads(answer)
        except ValueError:
            content = answer.decode("utf-8", "replace")
        text = _explanation(content)
        refused = {name for name, word in format_.optional.items() if status in (400, 404, 422) and name in wanted and word in text}
        if refused:
            dropped |= refused
            continue
        failure = _failure(status, content, entry["name"], key)
        pause = int(wait) if wait.isdigit() and int(wait) <= 60 else pause
        if not pause or isinstance(failure, Hopeless) or status != 429 and status < 500 or status == 429 and re.search("(?i)quota|billing|per day", text):
            raise failure
        for _ in range(pause * 2):
            check(stop)
            time.sleep(0.5)
    raise Postponed(tr("{0} could not be reached.", entry["name"]))


def ask(question: Question, tools: Sequence[Tool] = ()) -> Answer:
    entry, about = details(question.model)
    connection, model = split(question.model)
    key, own = secretstore.get(secret_name(connection)), _is_own(entry["address"])
    if not key and not own:
        raise Hopeless(tr("The key of {0} is missing. Add it in Settings > API models.", entry["name"]))
    format_ = {"chat": Chat, "responses": Responses, "messages": Messages}[entry["format"]]
    tools = tools if about.get("tools", True) else ()
    masked = Mask()
    text = question.text if own else masked.hide(question.text)
    if not own and (tools or text != question.text):
        text = masked.note + text
    seconds = question.seconds or patience(question.text, question.effort)

    def turn(messages: list, offered: Sequence[Tool]) -> Turn:
        return _request(entry, model, key, format_, format_.body(question, about, messages, offered), seconds, question.stop, Listener(question.heard, masked.show))

    def results(outputs: list[tuple[Call, str]]) -> list:
        return format_.results(outputs if own else [(call, masked.hide(output)) for call, output in outputs])
    # Enough for a big file, but a small context must not be filled by one tool result.
    longest = min(60_000, (about.get("context") or 128_000) // 2)
    answer = converse(turn, format_.first(question, text), results, tools, question.stop, longest)
    return Answer(masked.show(answer.text), answer.tokens_in, answer.tokens_out, answer.cost, answer.cut)
