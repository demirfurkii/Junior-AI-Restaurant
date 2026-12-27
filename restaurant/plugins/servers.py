"""The MCP servers the user added: programs and web addresses that give the team new tools."""
from __future__ import annotations

import json
import re
import shlex
import threading
from pathlib import PureWindowsPath
from typing import Any

from .. import paths, secretstore, storage
from ..errors import Refused
from ..i18n import later, tr
from ..providers.stream import check_address

# Free servers that need no account and no key. Their tools were tried when this list was made.
SUGGESTED = {
    "context7": ("Context7", later("Current documentation and examples of thousands of programming libraries"), "https://mcp.context7.com/mcp"),
    "deepwiki": ("DeepWiki", later("Explains any public GitHub project: how it is built and how it works"), "https://mcp.deepwiki.com/mcp"),
    "grep": ("grep.app", later("Finds real code examples in a million public GitHub projects"), "https://mcp.grep.app"),
    "microsoft-learn": ("Microsoft Learn", later("Microsoft's documentation: Windows, Azure, .NET, C# and more"), "https://learn.microsoft.com/api/mcp"),
    "huggingface": ("Hugging Face", later("Searches AI models, datasets and papers"), "https://huggingface.co/mcp"),
    "exa": ("Exa", later("Web search and page reading, also for local and API models"), "https://mcp.exa.ai/mcp"),
}
_lock = threading.Lock()


def _file() -> Path:
    return paths.PLUGINS / "servers.json"


def _secret(name: str, field: str) -> str:
    return f"mcp:{name}:{field}"


def saved() -> dict[str, dict[str, Any]]:
    """name -> {"title", "on", "source"} with "url" and "headers" or "command", "args" and "env". Values of headers and env are secrets."""
    return storage.read_json(_file(), {})


def active() -> dict[str, dict[str, Any]]:
    """Those that are on, with their secrets, in the form Claude Code and our own client understand."""
    found = {}
    for name, entry in saved().items():
        if not entry.get("on"):
            continue
        values = {field: secretstore.get(_secret(name, field)) for field in entry.get("secrets", ())}
        if entry.get("url"):
            found[name] = {"type": "http", "url": entry["url"]} | ({"headers": values} if values else {})
        else:
            found[name] = {"command": entry["command"], "args": entry.get("args", [])} | ({"env": values} if values else {})
    return found


def read(text: str) -> dict[str, dict[str, Any]]:
    """What the user typed: an address, a command, or the JSON that plugins print on their page. name -> settings."""
    text = text.strip()
    if text.startswith("{"):
        try:
            content = json.loads(text)
        except ValueError:
            raise Refused(tr("This is not valid JSON.")) from None
        listed = content.get("mcpServers") or content.get("servers") or content.get("mcp") or content
        if not isinstance(listed, dict) or not listed or not all(isinstance(entry, dict) for entry in listed.values()):
            listed = {"plugin": content}
    elif re.match(r"https?://", text, re.I):
        host = re.sub(r"^(mcp|www|api)\.", "", re.sub(r"^https?://([^/:]+).*", r"\1", text))
        listed = {host.split(".")[0]: {"url": text}}
    else:
        try:
            parts = shlex.split(text, posix="\\" not in text)
        except ValueError:
            parts = []
        if not parts:
            raise Refused(tr("Write an address, a command or the JSON from the plugin's page."))
        program = [part for part in parts[1:] if not part.startswith("-")]
        name = re.sub(r"(@[\w.^~-]+)?$", "", program[0].rpartition("/")[2] if program else PureWindowsPath(parts[0]).stem)
        listed = {name: {"command": parts[0], "args": parts[1:]}}
    return {clean_name(name): _clean(entry) for name, entry in listed.items()}


def clean_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "plugin"


def _clean(entry: dict[str, Any]) -> dict[str, Any]:
    if address := entry.get("url") or entry.get("serverUrl") or entry.get("httpUrl"):
        return {"url": check_address(str(address)), "values": {str(name): str(value) for name, value in (entry.get("headers") or {}).items()}}
    if not entry.get("command"):
        raise Refused(tr("Write an address, a command or the JSON from the plugin's page."))
    command, arguments = entry["command"], entry.get("args") or []
    if isinstance(command, list):  # Some programs write the command as a list.
        command, arguments = command[0], [*command[1:], *arguments]
    values = entry.get("env") or entry.get("environment") or {}
    return {"command": str(command), "args": [str(part) for part in arguments], "values": {str(name): str(value) for name, value in values.items()}}


def add(name: str, title: str, entry: dict[str, Any], source: str = "") -> None:
    """entry: as read() gives it."""
    values = entry.pop("values", {})
    for field, value in values.items():
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", field) or re.search(r"[\r\n\0]", value):
            raise Refused(tr("Something is wrong with the value {0}.", field[:100]))
        secretstore.put(_secret(name, field), value)
    with _lock:
        storage.write_json(_file(), saved() | {name: {"title": title[:60] or name, "source": source, "on": True, **entry, "secrets": sorted(values)}})


def switch(name: str, on: bool) -> None:
    with _lock:
        everything = saved()
        everything[name]["on"] = on
        storage.write_json(_file(), everything)


def remove(name: str) -> None:
    with _lock:
        everything = saved()
        for field in everything.pop(name).get("secrets", ()):
            secretstore.remove(_secret(name, field))
        storage.write_json(_file(), everything)
