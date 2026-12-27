"""One door of the restaurant: takes requests, checks where they come from and who sends them, and hands them to the commands."""
from __future__ import annotations

import contextlib
import gzip
import json
import logging
import re
import socket
import threading
import time
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING, Any
from urllib.parse import unquote

from .. import paths, settings, system
from ..chats import photos
from ..errors import KitchenError
from ..i18n import tr, tr_core
from ..kitchen import project
from . import commands, pages, results
from .access import COMPUTER, device_name

if TYPE_CHECKING:
    from .app import Restaurant

OLD_COOKIE = "salon"  # Of versions 1-6; phones that have it stay signed in.
_YEAR = 31_536_000
_AT_ONCE = 128  # Connections; more would only slow the computer down.
_SMALL = 65_536
_LOOKS_EVERY = 0.5  # Seconds until a door notices that it should close.
_log = logging.getLogger(__name__)
_LOCAL_HOST = re.compile(r"(?:127\.0\.0\.1|localhost|\[::1\])(?::\d{1,5})?")


class Door(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = not system.WINDOWS  # On Windows this would let a second restaurant take the same port unnoticed.

    def __init__(self, address: tuple[str, int], restaurant: Restaurant, local: bool = False, origin: str = "") -> None:
        """local: only programs on this computer reach it, also through an SSH tunnel."""
        super().__init__(address, _Handler)
        self.restaurant, self.local = restaurant, local
        self.origin = origin or f"http://{address[0]}:{self.server_port}"
        self._places = threading.BoundedSemaphore(_AT_ONCE)

    def start(self) -> None:
        threading.Thread(target=self.serve_forever, args=(_LOOKS_EVERY,), daemon=True, name=f"door {self.server_port}").start()

    def stop(self) -> None:
        self.shutdown()
        self.server_close()

    def process_request(self, request: Any, client_address: Any) -> None:
        if self._places.acquire(blocking=False):
            super().process_request(request, client_address)
        else:
            self.shutdown_request(request)

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._places.release()

    def handle_error(self, request: Any, client_address: Any) -> None:
        """Broken connections are normal with phones and not worth a word."""


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "Restaurant", ""
    timeout = 60
    server: Door

    def log_message(self, *_: Any) -> None:
        pass

    # --- Answers ----------------------------------------------------------------------------------------------------------

    def _send(self, status: int, content: Any, kind: str = pages.TYPES["json"], cache: str = "no-store", **headers: str) -> None:
        """headers: written with _ instead of -."""
        body = content if isinstance(content, bytes) else json.dumps(content, ensure_ascii=False).encode()
        more = {name.replace("_", "-"): value for name, value in headers.items()}
        if len(body) > 2000 and status != 206 and kind.startswith(("text/", "application/j", "application/manifest", "image/svg")) \
                and "gzip" in self.headers.get("Accept-Encoding", ""):
            body = gzip.compress(body, 5)
            more |= {"Content-Encoding": "gzip", "Vary": "Accept-Encoding"}
        everything = {"Content-Type": kind, "Content-Length": str(len(body)), "Cache-Control": cache, "X-Content-Type-Options": "nosniff",
                      "Referrer-Policy": "no-referrer", "Cross-Origin-Resource-Policy": "same-origin", "Cross-Origin-Opener-Policy": "same-origin", **more}
        if self.close_connection:
            everything["Connection"] = "close"
        with contextlib.suppress(ConnectionError, TimeoutError):  # The phone may have gone away in the meantime.
            self.send_response(status)
            for name, value in everything.items():
                self.send_header(name, value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

    def _refuse(self, status: int, error: str, unread: int = 0) -> None:
        """unread: how much of the request hasn't been looked at. A small rest is simply read; after a big one the connection ends."""
        if 0 < unread <= _SMALL:
            self.rfile.read(unread)
        elif unread:
            self.close_connection = True
        self._send(status, {"error": error})
        if unread > _SMALL:
            self._linger()

    def _linger(self) -> None:
        """Before the connection is cut the answer has to arrive. The system throws it away if something is still unread, so that is taken in for a moment."""
        with contextlib.suppress(OSError):
            self.connection.shutdown(socket.SHUT_WR)
            self.connection.settimeout(0.5)
            end = time.monotonic() + 2
            while time.monotonic() < end and self.rfile.read1(_SMALL):
                pass

    # --- Who and from where -------------------------------------------------------------------------------------------------

    def _origin(self) -> str | None:
        """The address the browser shows, or None if somebody uses a wrong one: no other site may turn its own name into this address."""
        host = self.headers.get("Host", "")
        if self.server.local:  # The port may be another one at the end of an SSH tunnel.
            return f"http://{host}" if _LOCAL_HOST.fullmatch(host) else None
        return self.server.origin if host == self.server.origin.partition("//")[2] else None

    def _who(self) -> str | None:
        access = self.server.restaurant.access
        try:
            cookies = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            return None
        return next(filter(None, (access.who(cookies[name].value, self.server.local) for name in (access.cookie, OLD_COOKIE) if name in cookies)), None)

    # --- Reading ------------------------------------------------------------------------------------------------------------

    def do_GET(self) -> None:
        origin, path = self._origin(), self.path.partition("?")[0]
        if not origin:
            return self._refuse(404, tr("Not found"))
        if found := re.fullmatch(r"/static/[0-9a-f]{8}/([\w./-]+)", path):
            if file := pages.asset(found[1]):
                return self._send(200, *file, cache=f"public, max-age={_YEAR}, immutable")
        elif path == "/":
            return self._send(200, pages.index(), pages.TYPES["html"], Content_Security_Policy=pages.policy(origin), X_Frame_Options="DENY")
        elif path in ("/sw.js", "/icon.png", "/simge.png"):  # The last one is what icons on phones have asked for since version 1.
            return self._send(200, *pages.asset({"/simge.png": "icon.png"}.get(path, path[1:])), cache="no-cache" if path == "/sw.js" else "public, max-age=86400")
        elif path == "/manifest.json":
            return self._manifest()
        elif found := re.fullmatch(r"/open/([\w-]{43})/([^?#]+)", path):
            return self._result(origin, found[1], unquote(found[2]))
        elif found := re.fullmatch(rf"/photo/([0-9a-f-]{{8,60}})/({photos.NAME})", path):
            if not self._who():
                return self._refuse(401, tr("Sign-in required"))
            with contextlib.suppress(OSError):
                if found[1] in self.server.restaurant.chats:
                    return self._send(200, (paths.CHATS / found[1] / found[2]).read_bytes(), photos.media_type(found[2]), "private, max-age=3600")
        self._refuse(404, tr("Not found"))

    do_HEAD = do_GET

    def _manifest(self) -> None:
        """The name of the restaurant is only for those who are signed in."""
        who, access = self._who(), self.server.restaurant.access
        name = who and settings.load()["name"] or "Junior AI Restaurant"
        # Only for Apple: on Android the icon shares the sign-in of the browser, and Chrome would send this address to Google.
        apple = who and who != COMPUTER and "Mac OS X" in self.headers.get("User-Agent", "")
        self._send(200, pages.manifest(name, f"/#k={access.icon_code()}" if apple else "/"), pages.TYPES["webmanifest"])

    def _result(self, origin: str, key: str, name: str) -> None:
        """A page the team has made. It runs in a closed frame: it can't reach the sign-in, the commands or other files.

        The frame gets no cookie, so the permission is in the address; it opens only the folder of the page.
        """
        folder = self.server.restaurant.result_folder(key)
        try:
            path = project.inside(folder, name) if folder else None
            kind, body = results.TYPES[path.suffix.lower()[1:]], path.read_bytes()
        except (OSError, KitchenError, KeyError, AttributeError):
            return self._refuse(404, tr("Not found"))
        headers = {"Access_Control_Allow_Origin": "*", "Cross_Origin_Resource_Policy": "cross-origin", "Accept_Ranges": "bytes",
                   "Content_Security_Policy": results.policy(origin, key)}
        if kind.startswith("text/html"):
            body = results.with_memory(body)
        part = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))  # The iPhone asks for sound and video piece by piece.
        if part and int(part[1]) < len(body):
            first, last = int(part[1]), min(int(part[2] or len(body)), len(body) - 1)
            return self._send(206, body[first:last + 1], kind, Content_Range=f"bytes {first}-{last}/{len(body)}", **headers)
        self._send(200, body, kind, **headers)

    # --- Commands -----------------------------------------------------------------------------------------------------------

    def do_POST(self) -> None:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        origin, name = self._origin(), self.path.removeprefix("/api/")
        if name == "durum":  # A page of version 1-6 that is still open. This answer makes it load the new one.
            return self._refuse(200, "", length) if length > _SMALL else self._send(200, self._for_an_old_page(max(length, 0)))
        command = commands.COMMANDS.get(name)
        kind = "application/octet-stream" if command and command.raw else "application/json"
        if not origin or self.headers.get("Origin") != origin or self.headers.get("Content-Type") != kind or not 0 <= length:
            return self._refuse(403, tr("Not allowed"), max(length, 0))
        who = self._who()
        if name == "enter" and length <= 2000:
            return self._enter(origin, length)
        if not who:
            return self._refuse(401, tr("Sign-in required"), length)
        if not command:
            return self._refuse(404, tr_core("Unknown command."), length)
        if command.computer and who != COMPUTER:
            return self._refuse(403, tr("This can only be done on the computer."), length)
        if length > command.limit:
            return self._refuse(413, tr("This is too large."), length)
        visitor = commands.Visitor(who, who == COMPUTER, origin, self.headers)
        unread = _SMALL + 1 if command.raw else 0  # A command that takes a file may give up in the middle of it.
        try:
            given = commands.Upload(self.rfile, length, unquote(self.headers.get("X-Name", ""))) if command.raw else json.loads(self.rfile.read(length) or b"{}")
            if not command.raw and not isinstance(given, dict):
                raise ValueError
            answer = command.run(self.server.restaurant, given, visitor)
        except KitchenError as error:
            return self._refuse(400, str(error), unread)
        except (ValueError, TypeError, KeyError, AttributeError) as error:
            _log.info("The command %s was given something it can't use: %s", name, type(error).__name__, exc_info=True)
            return self._refuse(400, tr_core("Invalid request."), unread)
        except ConnectionError:
            return
        except Exception as error:  # Such as a full disk. The page must not mistake it for "can't be reached".
            _log.exception("The command %s failed", name)
            return self._refuse(500, tr("Problem in the restaurant: {0}", error), unread)
        if isinstance(answer, commands.File):
            return self._send(200, answer.content, answer.kind, Content_Disposition="attachment")
        self._send(200, answer if answer is not None else {})

    def _for_an_old_page(self, length: int) -> dict[str, Any]:
        """A page of version 1-6 loads the new one as soon as "sayfa" is different. If the user is just typing it waits, and needs the rest to go on."""
        self.rfile.read(length)
        return {"sayfa": pages.fingerprint(), "liste": [], "yedek": {"yer": "disk"}, "kota": {}}

    def _enter(self, origin: str, length: int) -> None:
        access, local = self.server.restaurant.access, self.server.local
        device = device_name(self.headers.get("User-Agent", ""))
        try:
            given = json.loads(self.rfile.read(length))
            key = access.enter_with_code(str(given["code"]), local, device) if "code" in given else access.enter_with_password(str(given["password"]), device)
        except KitchenError as error:
            return self._send(400, {"error": str(error)})
        except (ValueError, TypeError, KeyError):
            return self._send(400, {"error": tr_core("Invalid request.")})
        self._send(200, {}, Set_Cookie=f"{access.cookie}={key}; HttpOnly; SameSite=Strict; Path=/; Max-Age={_YEAR}" + ("; Secure" if origin.startswith("https") else ""))
