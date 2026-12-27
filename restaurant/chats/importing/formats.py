"""How each service and program writes down a chat. Every function takes one chat as it stands in the file.

None of the services documents its format. These are the forms seen in real exports; fields that are missing are simply left out.
"""
from __future__ import annotations

import json
import re
from typing import Any, Callable, Iterable, Iterator

from ..store import USER
from .found import Found, seconds

Entry = dict[str, Any]
OURS = "Junior AI Restaurant"
_QUOTED_FILE = 20_000  # Characters of an attached text that are kept in the message.


def text_of(content: Any) -> str:
    """The readable part of a content field: a text, or a list of parts of which some are texts."""
    if isinstance(content, str):
        return content
    if isinstance(content, dict):
        return text_of(content.get("text") or content.get("value") or content.get("parts") or content.get("content") or "")
    if isinstance(content, list):
        shown = [part for part in content if not isinstance(part, dict) or part.get("type", "text") in ("text", "input_text", "output_text")]
        return "\n\n".join(text for text in map(text_of, shown) if text.strip())
    return ""


def _attached(name: str, text: str = "") -> str:
    text = text.strip()
    if len(text) > _QUOTED_FILE:
        text = text[:_QUOTED_FILE] + "\n…"
    fence = "`" * max(3, 1 + max(map(len, re.findall("`+", text)), default=0))
    return f"[{name}]" + (f"\n{fence}\n{text}\n{fence}" if text else "")


# --- Exports of the services -----------------------------------------------------------------------------------------------

def _chatgpt_text(message: Entry) -> str:
    """The text with its sources as links. OpenAI marks them with characters that nobody can see."""
    parts = (message.get("content") or {}).get("parts") or []
    text = "\n\n".join(part if isinstance(part, str) else str(part.get("text") or "") if isinstance(part, dict) else "" for part in parts)
    for reference in (message.get("metadata") or {}).get("content_references") or ():
        if isinstance(reference, dict) and (marked := reference.get("matched_text")) and len(marked) > 1:
            text = text.replace(marked, str(reference.get("alt") or ""))
    text = re.sub("\ue200.*?\ue201|【[^】\n]{1,60}†[^】\n]{0,200}】|[\ue200-\ue2ff]", "", text, flags=re.S)
    return re.sub(r"(?m)^:::(?:writing\{.*\})?[ \t]*$\n?", "", text)


def chatgpt(chat: Entry) -> Found:
    """The messages form a tree, because questions can be changed. The branch that ends at current_node is the one on the screen."""
    found = Found("ChatGPT", str(chat.get("conversation_id") or chat.get("id") or chat.get("create_time")), chat.get("title") or "",
                  seconds(chat.get("create_time")), seconds(chat.get("update_time")))
    nodes, branch, place = chat["mapping"], [], chat.get("current_node")
    if place not in nodes:  # Without it: the newest message.
        place = max(nodes, key=lambda name: seconds((nodes[name].get("message") or {}).get("create_time")), default=None)
    while place in nodes and len(branch) < len(nodes):
        branch.append(nodes[place])
        place = nodes[place].get("parent")
    for node in reversed(branch):
        message = node.get("message") or {}
        role, content = (message.get("author") or {}).get("role"), message.get("content") or {}
        if (message.get("metadata") or {}).get("is_visually_hidden_from_conversation") or message.get("recipient") not in (None, "all"):
            continue
        pictures = [part["asset_pointer"].rpartition("/")[2] for part in content.get("parts") or () if isinstance(part, dict) and part.get("asset_pointer")]
        if role in ("user", "assistant") and content.get("content_type") in ("text", "multimodal_text"):
            files = [_attached(str(file.get("name"))) for file in (message.get("metadata") or {}).get("attachments") or ()
                     if isinstance(file, dict) and file.get("name") and not str(file.get("mime_type")).startswith("image/")]
            found.say(USER if role == "user" else "ChatGPT", "\n\n".join([_chatgpt_text(message), *files]), seconds(message.get("create_time")), pictures)
        elif role == "tool" and pictures:  # A picture ChatGPT has made.
            found.say("ChatGPT", "", seconds(message.get("create_time")), pictures)
    return found


def claude(chat: Entry) -> Found:
    found = Found("Claude", str(chat.get("uuid")), chat.get("name") or "", seconds(chat.get("created_at")), seconds(chat.get("updated_at")))
    for message in chat["chat_messages"]:
        text = "\n\n".join(part["text"] for part in message.get("content") or () if isinstance(part, dict) and part.get("type") == "text" and part.get("text"))
        files = [_attached(str(file.get("file_name") or "file"), str(file.get("extracted_content") or "")) for file in message.get("attachments") or ()]
        files += [_attached(str(file.get("file_name"))) for file in message.get("files") or () if file.get("file_name")]
        found.say(USER if message.get("sender") == "human" else "Claude", "\n\n".join([text or message.get("text") or "", *files]), seconds(message.get("created_at")))
    return found


def deepseek(chat: Entry) -> Found:
    """A tree like ChatGPT's, without a mark for the branch on the screen; the last child is the newest one."""
    found = Found("DeepSeek", str(chat.get("id")), chat.get("title") or "", seconds(chat.get("inserted_at")), seconds(chat.get("updated_at")))
    nodes = chat["mapping"]
    place, seen = "root" if "root" in nodes else next((name for name, node in nodes.items() if node.get("parent") not in nodes), None), 0
    while place in nodes and seen < len(nodes):
        message, seen = nodes[place].get("message") or {}, seen + 1
        parts = message.get("fragments") or [{"type": str(message.get("role") or "RESPONSE").replace("USER", "REQUEST"), "content": message.get("content")}]
        asked = any(part.get("type") in ("REQUEST", "user") for part in parts)
        found.say(USER if asked else "DeepSeek", "\n\n".join(str(part["content"]) for part in parts if part.get("content") and part.get("type") not in ("THINK", "SEARCH")),
                  seconds(message.get("inserted_at")))
        place = (nodes[place].get("children") or [None])[-1]
    return found


def grok(chat: Entry) -> Found:
    about, rows = chat["conversation"], [row.get("response") or row for row in chat["responses"]]
    found = Found("Grok", str(about.get("id")), about.get("title") or "", seconds(about.get("create_time")), seconds(about.get("modify_time")))
    for row in sorted(rows, key=lambda row: (seconds(row.get("create_time")), str(row.get("sender")).lower() != "human")):
        links = {}
        for card in row.get("card_attachments_json") or ():
            try:
                card = json.loads(card)
                links[card["id"]] = card.get("url") or (card.get("image") or {}).get("link")
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
        text = re.sub(r'<grok:render\b[^>]*?card_id="([^"]*)".*?</grok:render>', lambda card: _link(links.get(card[1])), str(row.get("message") or ""), flags=re.S)
        text = re.sub(r"<xaiArtifact\b[^>]*>(.*?)</xaiArtifact>", lambda artifact: _attached("artifact", artifact[1]), text, flags=re.S)
        found.say(USER if str(row.get("sender")).lower() == "human" else "Grok", text, seconds(row.get("create_time")), map(str, row.get("file_attachments") or ()))
    return found


def _link(address: Any) -> str:
    """With the name of the site as its text."""
    site = re.match(r"https?://(?:www\.)?([^/]+)", str(address or ""))
    return f" [{site[1]}]({address})" if site else ""


def perplexity(chat: Entry) -> Found:
    """The official export, or a file of one of the browser extensions that save a thread."""
    about = chat.get("metadata") or {}
    found = Found("Perplexity", str(chat.get("context_uuid") or about.get("thread_id") or ""), chat.get("context_title") or about.get("thread_title") or "",
                  seconds(chat.get("created_at")), seconds(chat.get("updated_at")))
    for entry in chat.get("entries") or chat.get("conversations") or ():
        when = seconds(entry.get("created_at") or entry.get("timestamp") or entry.get("updated_datetime"))
        answer = entry.get("answer") or "\n\n".join(str(block["markdown_block"].get("answer") or "") for block in entry.get("blocks") or () if block.get("markdown_block"))
        links = [source.get("url") if isinstance(source, dict) else source for source in entry.get("sources") or ()]
        found.say(USER, entry.get("query") or entry.get("query_str"), when)
        found.say("Perplexity", re.sub(r"\s?\[(\d{1,2})\](?!\()", lambda mark: _link(links[int(mark[1]) - 1]) if 0 < int(mark[1]) <= len(links) else "", str(answer)), when)
    return found


def mistral(messages: list[Entry]) -> Found:
    """The whole file is one chat; its attachments lie in a folder beside it."""
    found = Found("Mistral", str(messages[0].get("chatId")))
    for message in sorted(messages, key=lambda message: seconds(message.get("createdAt"))):
        text = message.get("content") or "".join(part.get("text") or "" for part in message.get("contentChunks") or () if part.get("type") == "text")
        canvas = [_attached(str(one.get("title") or "canvas"), str(one.get("content") or "")) for one in message.get("canvas") or () if isinstance(one, dict)]
        files = [file for file in message.get("files") or () if isinstance(file, dict) and file.get("name")]
        found.say(USER if message.get("role") == "user" else "Mistral",
                  "\n\n".join([text, *canvas, *(_attached(str(file["name"])) for file in files if file.get("type") != "image")]), seconds(message.get("createdAt")),
                  [f"chat-{found.id}-files/{file['name']}" for file in files if file.get("type") == "image"])
    return found


def ai_studio(chat: Entry, name: str) -> Found:
    """Google AI Studio saves each chat as a file in Google Drive. Its name is the title."""
    found = Found("Google AI Studio", title=name)
    for chunk in (chat.get("chunkedPrompt") or {}).get("chunks") or ():
        if not chunk.get("isThought"):
            found.say(USER if chunk.get("role") == "user" else "Gemini", chunk.get("text"), seconds(chunk.get("createTime")))
    return found


def open_webui(chat: Entry) -> Found:
    inside = chat["chat"]
    found = Found("Open WebUI", str(chat.get("id") or inside.get("id")), chat.get("title") or inside.get("title") or "", seconds(chat.get("created_at") or inside.get("timestamp")),
                  seconds(chat.get("updated_at")))
    history = inside.get("history") or {}
    nodes, messages, place = history.get("messages") or {}, [], history.get("currentId")
    while place in nodes and len(messages) < len(nodes):
        messages.append(nodes[place])
        place = nodes[place].get("parentId")
    for message in messages[::-1] or inside.get("messages") or ():
        if message.get("role") in ("user", "assistant"):
            found.say(USER if message["role"] == "user" else str(message.get("modelName") or message.get("model") or "Open WebUI"),
                      re.sub(r"<details\b[^>]*type=\"(?:reasoning|tool_calls|code_interpreter)\".*?</details>", "", text_of(message.get("content")), flags=re.S),
                      seconds(message.get("timestamp")))
    return found


def ours(chat: Entry) -> Found:
    """The JSON this program exports, and its own chat files from a backup."""
    source = chat.get("source") or {}
    found = Found(str(source.get("app") or OURS), str(source.get("id") or chat.get("id") or ""), chat.get("title") or "", 0, seconds(chat.get("time")))
    for message in chat["messages"]:
        photos = message.get("photos")
        found.say(str(message["by"]), message.get("text"), seconds(message.get("time")), photos if isinstance(photos, list) else ())
    return found


# --- Histories of programs --------------------------------------------------------------------------------------------------

def copilot(session: Entry) -> Found:
    """The chat of VS Code. Its answer comes in many small pieces, of which only some are text."""
    found = Found("GitHub Copilot", str(session.get("sessionId")), session.get("customTitle") or "", seconds(session.get("creationDate")), seconds(session.get("lastMessageDate")))
    for request in session.get("requests") or ():
        when = seconds(request.get("timestamp"))
        found.say(USER, text_of(request.get("message")), when)
        pieces = []
        for part in request.get("response") or ():
            if isinstance(part, dict) and part.get("kind") in (None, "markdownContent", "markdownVuln"):
                pieces.append(text_of(part.get("value", part.get("content"))))
            elif isinstance(part, dict) and part.get("kind") == "inlineReference":  # The name of a file or a symbol in the middle of a sentence.
                about = part.get("inlineReference") or {}
                path = about.get("path") or about.get("fsPath") or ((about.get("location") or {}).get("uri") or {}).get("path") or ""
                pieces.append(f"`{part.get('name') or about.get('name') or path.rpartition('/')[2]}`")
        found.say("GitHub Copilot", "".join(pieces), when)
    return found


def lm_studio(chat: Entry, name: str) -> Found:
    found = Found("LM Studio", name, chat.get("name") or "", seconds(chat.get("createdAt")), seconds(chat.get("assistantLastMessagedAt") or chat.get("userLastMessagedAt")))
    for message in chat["messages"]:
        versions = message.get("versions") or [message]
        shown = versions[min(message.get("currentlySelected") or 0, len(versions) - 1)]
        blocks = [step for step in shown.get("steps") or () if step.get("type", "contentBlock") == "contentBlock" and (step.get("style") or {}).get("type") != "thinking"]
        text = "\n\n".join(filter(None, (text_of(block.get("content")) for block in blocks))) or text_of(shown.get("content"))
        if shown.get("role") in ("user", "assistant"):
            found.say(USER if shown["role"] == "user" else str((shown.get("senderInfo") or {}).get("senderName") or "LM Studio"), text)
    return found


def continue_dev(session: Entry) -> Found:
    found = Found("Continue", str(session.get("sessionId")), session.get("title") or "", folder=str(session.get("workspaceDirectory") or ""))
    for entry in session["history"]:
        message = entry.get("message") or entry
        if message.get("role") in ("user", "assistant"):
            found.say(USER if message["role"] == "user" else "Continue", text_of(message.get("content")))
    return found


def cline(messages: list[Entry], app: str = "Cline", name: str = "") -> Found:
    """The list Cline and its relatives show on the screen. The first entry is the task the user gave."""
    found = Found(app, name)
    for number, message in enumerate(messages):
        if message.get("partial"):
            continue
        kind, text = message.get("say") or message.get("ask"), message.get("text")
        if kind in ("followup", "plan_mode_respond") and str(text).startswith("{"):
            try:
                text = json.loads(text)
                text = text.get("question") or text.get("response")
            except ValueError:
                continue
        elif kind not in ("task", "text", "user_feedback", "completion_result", "followup"):
            continue
        found.say(USER if number == 0 or kind in ("task", "user_feedback") else app, text, seconds(message.get("ts")))
    return found


def gemini_cli(records: Iterable[Entry]) -> Found:
    """A session file, or the lines of a newer one: messages, corrections of them and steps back."""
    found = Found("Gemini CLI")
    messages: dict[str, Entry] = {}
    for record in records:
        found.id = str(record.get("sessionId") or found.id)
        change = record.get("$set") or record
        found.title = change.get("summary") or found.title
        found.begun = seconds(record.get("startTime")) or found.begun
        found.time = seconds(change.get("lastUpdated")) or found.time
        if back := record.get("$rewindTo"):
            names = list(messages)
            for name in names[names.index(back):] if back in messages else ():
                del messages[name]
        for message in record.get("messages") or ([record] if record.get("type") and record.get("id") else []):
            messages[str(message.get("id") or len(messages))] = message
    for message in messages.values():
        if message.get("type") in ("user", "gemini"):
            found.say(USER if message["type"] == "user" else "Gemini CLI", text_of(message.get("displayContent") or message.get("content")), seconds(message.get("timestamp")))
    return found


# --- Files of unknown programs -----------------------------------------------------------------------------------------------

_SPEAKER = ("role", "sender", "author", "from", "speaker", "type", "name")
_TEXT = ("content", "text", "message", "value", "parts", "contentParts", "body", "markdown")
_TITLE = ("title", "name", "chatTitle", "topic", "subject", "summary")
_NAME = ("id", "uuid", "conversationId", "conversation_id", "chatId", "sessionId", "threadId", "_id", "key")
_TIME = ("create_time", "created_at", "createdAt", "timestamp", "time", "date", "createTime", "ts")
_USER_WORDS = {"user", "human", "you", "me", "prompt", "question", "request"}
_AI_WORDS = {"assistant", "ai", "bot", "model", "gpt", "chatgpt", "claude", "gemini", "grok", "deepseek", "copilot", "perplexity", "mistral", "answer", "response", "llm"}


def _first(entry: Entry, names: Iterable[str]) -> Any:
    return next((entry[name] for name in names if entry.get(name)), None)


def _speaker(entry: Any) -> str:
    """"user", "ai" or nothing."""
    if not isinstance(entry, dict):
        return ""
    for name in ("isCreatedByUser", "is_user", "isUser", "fromUser"):
        if isinstance(entry.get(name), bool):
            return "user" if entry[name] else "ai"
    for name in _SPEAKER:
        value = entry.get(name)
        if isinstance(value, dict):
            value = value.get("role") or value.get("name") or value.get("type")
        if isinstance(value, str) and (word := value.strip().lower()) in _USER_WORDS | _AI_WORDS:
            return "user" if word in _USER_WORDS else "ai"
    return ""


def anything(data: Any, around: tuple[Entry, ...] = (), depth: int = 0) -> Iterator[Found]:
    """Every list in which entries have a speaker and a text. around: the objects it lies in, the nearest one first."""
    if isinstance(data, list) and depth < 9:
        spoken = [entry for entry in data if _speaker(entry) and text_of(_first(entry, _TEXT)).strip()]
        if len({_speaker(entry) for entry in spoken}) == 2:
            names, titles = [_first(one, _NAME) for one in around], [_first(one, _TITLE) for one in around]
            found = Found("AI", next((str(name) for name in names if isinstance(name, (str, int))), ""), next((title for title in titles if isinstance(title, str)), ""),
                          next(filter(None, (seconds(_first(one, _TIME)) for one in around)), 0))
            for entry in spoken:
                model = entry.get("model") or entry.get("modelName")
                found.say(USER if _speaker(entry) == "user" else model if isinstance(model, str) and model else "AI", text_of(_first(entry, _TEXT)), seconds(_first(entry, _TIME)))
            yield found
        else:
            for entry in data:
                yield from anything(entry, (), depth + 1)
    elif isinstance(data, dict) and depth < 9:
        for value in data.values():
            yield from anything(value, (data, *around), depth + 1)


# --- Which one is it? ---------------------------------------------------------------------------------------------------------

def list_reader(first: Any) -> Callable[[list[Entry]], Found] | None:
    """For files that hold one chat as a list of messages, recognized by the first one."""
    if isinstance(first, dict) and "chatId" in first and "role" in first:
        return mistral
    if isinstance(first, dict) and "ts" in first and ("say" in first or "ask" in first):
        return cline
    return None


def reader_of(chat: Any, name: str) -> Callable[[], Found] | None:
    """For an object that is one chat, recognized by its fields. name: of the file."""
    if not isinstance(chat, dict):
        return None
    messages = chat.get("messages")
    spoken = isinstance(messages, list) and messages and isinstance(messages[0], dict)
    if isinstance(chat.get("mapping"), dict):
        return lambda: deepseek(chat) if "inserted_at" in chat else chatgpt(chat)
    if isinstance(chat.get("chat_messages"), list):
        return lambda: claude(chat)
    if isinstance(chat.get("conversation"), dict) and isinstance(chat.get("responses"), list):
        return lambda: grok(chat)
    threads = chat.get("entries") or chat.get("conversations")
    if isinstance(threads, list) and threads and isinstance(threads[0], dict) and ("query" in threads[0] or "query_str" in threads[0]):
        return lambda: perplexity(chat)
    if isinstance(chat.get("chunkedPrompt"), dict):
        return lambda: ai_studio(chat, name)
    if isinstance(chat.get("chat"), dict) and ("history" in chat["chat"] or "messages" in chat["chat"]):
        return lambda: open_webui(chat)
    if isinstance(chat.get("requests"), list) and ("sessionId" in chat or "responderUsername" in chat):
        return lambda: copilot(chat)
    if isinstance(chat.get("history"), list) and "sessionId" in chat:
        return lambda: continue_dev(chat)
    if spoken and "by" in messages[0]:
        return lambda: ours(chat)
    if spoken and "versions" in messages[0]:
        return lambda: lm_studio(chat, name)
    if spoken and "sessionId" in chat and messages[0].get("type") in ("user", "gemini", "info", "error"):
        return lambda: gemini_cli([chat])
    return None
