"""A small client for MCP servers, the common standard for tools of AI programs (modelcontextprotocol.io).

It speaks both kinds of the protocol: 2026-07-28, where every request stands on its own, and the older one that begins with a
handshake. A server is either a program on this computer or an address on the web.
"""
from __future__ import annotations

import contextlib
import json
import queue
import re
import shutil
import subprocess
import threading
import time
from typing import Any

from .. import system
from ..errors import Postponed
from ..i18n import tr, tr_core
from ..process import Stop, check, clean_environment, never, start
from ..providers.stream import events, send
from ..providers.tools import Tool

MODERN, LEGACY = "2026-07-28", "2025-06-18"
_CLIENT = {"name": "Junior AI Restaurant", "version": "7"}
_MODERN_ERRORS = (-32020, -32021, -32022)  # Only servers of the new kind answer with these.


class ServerError(Postponed):
    """The server answered with an error."""

    def __init__(self, name: str, error: dict[str, Any]):
        super().__init__(tr("{0} returned an error: {1}", name, str(error.get("message"))[:300]))
        self.code, self.data = error.get("code"), error.get("data")


class _Program:
    """A server that runs on this computer and talks over its input and output."""

    def __init__(self, name: str, entry: dict[str, Any]):
        command = shutil.which(entry["command"], path=system.minimal_environment()["PATH"]) or shutil.which(entry["command"])
        if not command:
            raise Postponed(tr("{0}: the program {1} is not installed on this computer.", name, entry["command"]))
        self.name = name
        self._answers: queue.Queue = queue.Queue()
        self._process = start([command, *entry.get("args", ())], env=clean_environment() | entry.get("env", {}),
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        with contextlib.suppress(OSError, ValueError):
            for line in self._process.stdout:
                with contextlib.suppress(ValueError):  # Some programs also print other lines.
                    message = json.loads(line)
                    if isinstance(message, dict) and "method" not in message:
                        self._answers.put(message)
        self._answers.put(None)

    def exchange(self, message: dict[str, Any], seconds: float, stop: Stop) -> dict[str, Any]:
        try:
            self._process.stdin.write(json.dumps(message).encode() + b"\n")
            self._process.stdin.flush()
        except OSError:
            raise Postponed(tr("{0} closed unexpectedly.", self.name)) from None
        deadline = time.monotonic() + seconds
        while "id" in message:
            check(stop)
            if time.monotonic() > deadline:
                raise Postponed(tr("{0} did not answer in time.", self.name))
            with contextlib.suppress(queue.Empty):
                answer = self._answers.get(timeout=0.3)
                if answer is None:
                    raise Postponed(tr("{0} closed unexpectedly.", self.name))
                if answer.get("id") == message["id"]:
                    return answer
        return {}

    def close(self) -> None:
        system.kill_tree(self._process)
        for pipe in (self._process.stdin, self._process.stdout):
            with contextlib.suppress(OSError):  # Something that was never read may still be in it.
                pipe.close()


class _Address:
    """A server on the web."""

    def __init__(self, name: str, entry: dict[str, Any]):
        self.name, self._url, self._headers, self._session = name, entry["url"], dict(entry.get("headers", {})), ""
        self.version = MODERN

    def exchange(self, message: dict[str, Any], seconds: float, stop: Stop) -> dict[str, Any]:
        headers = {"Accept": "application/json, text/event-stream", "MCP-Protocol-Version": self.version, **self._headers}
        if self.version == MODERN:
            headers["Mcp-Method"] = message["method"]
            if message["method"] == "tools/call":
                headers["Mcp-Name"] = message["params"]["name"]
        elif self._session:
            headers["Mcp-Session-Id"] = self._session
        try:
            with send(self._url, headers, message, seconds, stop) as response:
                self._session = response.headers.get("Mcp-Session-Id") or self._session
                if (response.headers.get("Content-Type") or "").startswith("text/event-stream"):
                    return next((event for event in events(response) if event.get("id") == message.get("id") and "method" not in event), {})
                content = response.read(10_000_000)
                if response.status in (401, 403):
                    raise Postponed(tr("{0} wants a sign-in or a key.", self.name))
                answer = json.loads(content) if content.strip() else {}
                if response.status >= 400 and "error" not in answer:
                    raise Postponed(tr("{0} returned an error: {1}", self.name, response.status))
                return answer
        except (OSError, ValueError) as error:
            raise Postponed(tr("{0} could not be reached: {1}", self.name, str(error)[:200])) from error

    def close(self) -> None:
        """Every request is a connection of its own."""


class Client:
    """One connected server."""

    def __init__(self, name: str, entry: dict[str, Any], stop: Stop = never):
        self.name, self._stop, self._number, self._lock = name, stop, 0, threading.Lock()
        self._line = _Address(name, entry) if entry.get("url") else _Program(name, entry)
        self._version = MODERN
        try:
            self._greet()
        except BaseException:
            self.close()
            raise

    def _greet(self) -> None:
        """Ask in the new way; whoever doesn't know it gets the old handshake."""
        try:
            self._request("server/discover", {}, 8 if isinstance(self._line, _Program) else 20)
            return
        except ServerError as error:
            if error.code in _MODERN_ERRORS:
                versions = [version for version in (error.data or {}).get("supported", ()) if version > MODERN]
                if not versions:
                    raise
                self._use(versions[0])
                return
        except Postponed:
            check(self._stop)
        self._use(LEGACY)
        answer = self._request("initialize", {"protocolVersion": LEGACY, "capabilities": {}, "clientInfo": _CLIENT}, 60)
        self._use(answer.get("protocolVersion") or LEGACY)
        self._line.exchange({"jsonrpc": "2.0", "method": "notifications/initialized"}, 20, self._stop)

    def _use(self, version: str) -> None:
        self._version = version
        if isinstance(self._line, _Address):
            self._line.version = version

    def _request(self, method: str, parameters: dict[str, Any], seconds: float) -> dict[str, Any]:
        with self._lock:
            self._number += 1
            if self._version >= MODERN:
                parameters = parameters | {"_meta": {"io.modelcontextprotocol/protocolVersion": self._version,
                                                     "io.modelcontextprotocol/clientInfo": _CLIENT,
                                                     "io.modelcontextprotocol/clientCapabilities": {}}}
            answer = self._line.exchange({"jsonrpc": "2.0", "id": self._number, "method": method, "params": parameters}, seconds, self._stop)
        if "error" in answer:
            raise ServerError(self.name, answer["error"])
        return answer.get("result") or {}

    def list(self) -> list[dict[str, Any]]:
        found, cursor = [], None
        for _ in range(20):  # Pages.
            answer = self._request("tools/list", {"cursor": cursor} if cursor else {}, 60)
            found += answer.get("tools") or []
            cursor = answer.get("nextCursor")
            if not cursor:
                break
        return found

    def call(self, tool: str, arguments: dict[str, Any]) -> str:
        answer = self._request("tools/call", {"name": tool, "arguments": arguments}, 300)
        if answer.get("resultType", "complete") != "complete":
            raise Postponed(tr_core("{0} asks a question back; that isn't possible here.", self.name))
        texts = []
        for part in answer.get("content") or ():
            if part.get("type") == "text":
                texts.append(part.get("text", ""))
            elif part.get("type") == "resource" and "text" in (part.get("resource") or {}):
                texts.append(part["resource"]["text"])
            else:
                texts.append(tr_core("[{0}, can't be shown here]", part.get("type")))
        if not texts and answer.get("structuredContent") is not None:
            texts.append(json.dumps(answer["structuredContent"], ensure_ascii=False))
        text = "\n".join(texts)
        return tr_core("The tool failed: {0}", text) if answer.get("isError") else text or tr_core("No results.")

    def close(self) -> None:
        self._line.close()


class Toolbox:
    """The tools of all servers that are turned on, for one question. Servers start when the question starts and end with it."""

    def __init__(self, servers: dict[str, dict[str, Any]], stop: Stop = never):
        self._clients: list[Client] = []
        self.tools: list[Tool] = []
        self.problems: list[str] = []
        for name, entry in servers.items():
            try:
                client = Client(name, entry, stop)
                self._clients.append(client)
                for tool in client.list():
                    self.tools.append(Tool(re.sub(r"[^\w-]", "_", f"{name}__{tool['name']}")[:64], str(tool.get("description") or "")[:2000],
                                           tool.get("inputSchema") or {"type": "object", "properties": {}},
                                           lambda given, client=client, called=tool["name"]: client.call(called, given)))
            except Postponed as error:  # One broken server must not keep the member from answering.
                check(stop)
                self.problems.append(str(error))

    def __enter__(self) -> Toolbox:
        return self

    def __exit__(self, *_: object) -> None:
        for client in self._clients:
            with contextlib.suppress(OSError):
                client.close()
