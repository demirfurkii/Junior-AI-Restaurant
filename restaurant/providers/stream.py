"""HTTP requests whose answer arrives piece by piece and which end the moment the user presses Stop."""
from __future__ import annotations

import contextlib
import http.client
import io
import ipaddress
import json
import socket
import ssl
import time
import urllib.parse
import urllib.request
from typing import Any, Callable, Iterator

from .. import system
from ..errors import Postponed, Refused, Stopped
from ..i18n import tr
from ..process import Stop, never

_CONNECT = 15  # Seconds, also for sending one piece.
_STEP = 0.4  # Seconds between two looks at Stop.
_PIECE = 65_536


def is_nearby(host: str) -> bool:
    """This computer or the user's own network: the only places that may be reached without encryption."""
    if host == "localhost" or host.endswith((".localhost", ".local", ".lan", ".home.arpa")):
        return True
    with contextlib.suppress(ValueError):
        address = ipaddress.ip_address(host)
        return address.is_loopback or address.is_private or address in ipaddress.ip_network("100.64.0.0/10")  # The last one: Tailscale.
    return False


def check_address(url: str) -> str:
    """A key is only sent over an encrypted connection, or to a server in the user's own network."""
    try:
        parts = urllib.parse.urlsplit(url.strip())
        host, _ = parts.hostname or "", parts.port
    except ValueError:
        parts, host = None, ""
    if not host or parts.scheme not in ("http", "https") or parts.username or parts.password or parts.fragment:
        raise Refused(tr("This is not a valid address: {0}", url[:200]))
    if parts.scheme == "http" and not is_nearby(host):
        raise Refused(tr("The address must start with https:// unless it is in your own network."))
    return url.strip().rstrip("/")


def _connect(parts: urllib.parse.SplitResult) -> http.client.HTTPConnection:
    host, secure = parts.hostname, parts.scheme == "https"
    port = parts.port or (443 if secure else 80)
    proxy = None if is_nearby(host) or urllib.request.proxy_bypass(host) else urllib.request.getproxies().get(parts.scheme)
    kind = http.client.HTTPSConnection if secure else http.client.HTTPConnection
    options = {"timeout": _CONNECT} | ({"context": ssl.create_default_context()} if secure else {})
    if not proxy:
        return kind(host, port, **options)
    middle = urllib.parse.urlsplit(proxy if "://" in proxy else "http://" + proxy)
    connection = kind(middle.hostname, middle.port or 8080, **options)
    connection.set_tunnel(host, port)
    return connection


def _open(parts: urllib.parse.SplitResult) -> http.client.HTTPConnection:
    connection = _connect(parts)
    try:
        connection.connect()
    except ssl.SSLCertVerificationError:  # Windows fetches some root certificates only on request.
        system.root_certificate(f"https://{parts.netloc}")
        connection = _connect(parts)
        connection.connect()
    return connection


class _Patient(io.RawIOBase):
    """Waits for data in short steps, so that Stop and the time limit get through while the server says nothing."""

    def __init__(self, sock: socket.socket, original: io.BufferedReader, look: Callable[[], None]):
        self._sock, self._original, self._look = sock, original, look

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: Any) -> int:
        while True:
            self._look()
            try:
                return self._sock.recv_into(buffer)
            except TimeoutError:
                continue

    def close(self) -> None:
        self._original.close()
        super().close()


@contextlib.contextmanager
def send(url: str, headers: dict[str, str] | None = None, body: Any = None, seconds: float = 60, stop: Stop = never,
         method: str = "") -> Iterator[http.client.HTTPResponse]:
    """One request, its response is read inside the ``with`` block. Redirects are not followed: a key must not travel on."""
    parts, deadline = urllib.parse.urlsplit(url), time.monotonic() + seconds
    data = json.dumps(body).encode() if body is not None else b""
    headers = {"Accept": "application/json", "User-Agent": "Junior-AI-Restaurant", **(
        {"Content-Type": "application/json", "Content-Length": str(len(data))} if data else {}), **(headers or {})}

    def look() -> None:
        if stop():
            raise Stopped(tr("Stopped."))
        if time.monotonic() > deadline:
            raise Postponed(tr("There was no complete answer within {0} minutes.", max(1, round(seconds / 60))))

    def pieces() -> Iterator[bytes]:
        for start in range(0, len(data), _PIECE):
            look()
            yield data[start:start + _PIECE]

    class Response(http.client.HTTPResponse):
        def __init__(self, sock: socket.socket, *arguments: Any, **options: Any):
            super().__init__(sock, *arguments, **options)
            self.fp = io.BufferedReader(_Patient(sock, self.fp, look))
    look()
    connection = _open(parts)
    try:
        connection.response_class = Response
        connection.request(method or ("POST" if data else "GET"), urllib.parse.urlunsplit(("", "", parts.path or "/", parts.query, "")),
                           pieces() if data else None, headers)
        connection.sock.settimeout(_STEP)
        yield connection.getresponse()
    finally:
        connection.close()


def get_json(url: str, headers: dict[str, str] | None = None, seconds: float = 20, limit: int = 20_000_000) -> tuple[int, Any]:
    """(HTTP status, content); the content is None if it isn't JSON."""
    with send(url, headers, seconds=seconds) as response:
        data = response.read(limit)
        status = response.status
    with contextlib.suppress(ValueError):
        return status, json.loads(data)
    return status, None


def events(response: http.client.HTTPResponse) -> Iterator[Any]:
    """The JSON objects of a server-sent event stream."""
    for line in response:
        text = line.decode("utf-8", "replace").strip()
        if text.startswith("data:") and (text := text[5:].strip()) and text != "[DONE]":
            yield json.loads(text)
