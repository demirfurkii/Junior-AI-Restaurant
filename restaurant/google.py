"""The user's Google Drive without any other program: signing in, and a folder here that is kept like the one over there.

The restaurant asks only for the right "drive.file": it sees nothing but the files it has put into Drive itself. The sign-in happens on
Google's own page in the user's browser, which sends a code back to this computer. The key that Google gives for it is kept with the other
keys (secretstore) and goes nowhere but to Google. backup.py works with the folder as with that of a synchronizing program.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import html
import http.client
import http.server
import json
import logging
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, quote, urlencode, urlsplit

from . import paths, secretstore, settings, storage
from .chats import photos
from .errors import KitchenError, Refused, SignedOut
from .i18n import tr, tr_core

# The registration of this program with Google. For programs on a computer Google counts neither value as a secret: everybody who
# has the program has them. Empty: this copy isn't registered, and only the folder of a synchronizing program is offered.
CLIENT = json.loads((paths.PACKAGE / "google.json").read_text(encoding="utf-8"))
SIGN_IN, TOKENS = "https://accounts.google.com/o/oauth2/v2/auth", "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com"
_RIGHT = "https://www.googleapis.com/auth/drive.file"
_KEY = "google-drive"
_FOLDER = "application/vnd.google-apps.folder"
_WAIT = 600  # Seconds the user has for signing in.
_LIST_EVERY = 300  # Seconds between two looks for chats of other computers.
_log = logging.getLogger(__name__)


def offered() -> bool:
    return bool(CLIENT["id"])


def connected() -> bool:
    return bool(settings.load()["google_account"])


def folder() -> Path:
    return paths.DATA / "drive"


def disconnect() -> None:
    """Only here. Withdrawing the right at Google would also end it for the user's other computers."""
    secretstore.remove(_KEY)
    settings.save(google_account="")


# --- Signing in -------------------------------------------------------------------------------------------------------------------

def _tokens(**fields: str) -> dict[str, Any]:
    fields |= {"client_id": CLIENT["id"], **({"client_secret": CLIENT["secret"]} if CLIENT["secret"] else {})}
    return json.loads(_send("POST", TOKENS, urlencode(fields).encode(), {"Content-Type": "application/x-www-form-urlencoded"})[0])


class _SignIn(http.server.HTTPServer):
    """Waits on this computer for the one answer of Google."""

    current: _SignIn | None = None  # Whoever presses the button again starts anew.

    def __init__(self, done: Callable[[], None]) -> None:
        super().__init__(("127.0.0.1", 0), _Answer)
        self.done, self.timeout, self.finished = done, 1, False
        self.state, self.proof = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
        self.address = f"http://127.0.0.1:{self.server_port}"

    def page(self) -> str:
        proof = base64.urlsafe_b64encode(hashlib.sha256(self.proof.encode()).digest()).rstrip(b"=").decode()
        return SIGN_IN + "?" + urlencode({"client_id": CLIENT["id"], "redirect_uri": self.address, "response_type": "code", "scope": _RIGHT, "state": self.state,
                                          "code_challenge": proof, "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent"})

    def wait(self) -> None:
        end = time.monotonic() + _WAIT
        with self:
            while not self.finished and _SignIn.current is self and time.monotonic() < end:
                self.handle_request()

    def take(self, code: str) -> None:
        given = _tokens(grant_type="authorization_code", code=code, code_verifier=self.proof, redirect_uri=self.address)
        if _RIGHT not in given.get("scope", "").split() or not given.get("refresh_token"):
            raise SignedOut(tr("Google Drive was not connected. Try again in the restaurant's settings."))
        about = json.loads(_send("GET", f"{API}/drive/v3/about?fields=user(emailAddress)", None, {"Authorization": f"Bearer {given['access_token']}"})[0])
        secretstore.put(_KEY, given["refresh_token"])
        settings.save(google_account=about["user"].get("emailAddress") or "Google", chat_location="drive")
        self.done()


class _Answer(http.server.BaseHTTPRequestHandler):
    server: _SignIn
    timeout = 10

    def do_GET(self) -> None:
        given = {name: values[0] for name, values in parse_qs(urlsplit(self.path).query).items()}
        if not hmac.compare_digest(given.get("state", "").encode(), self.server.state.encode()):
            self.send_error(404)  # The browser asking for an icon, or somebody else.
            return
        self.server.finished = True
        text = tr("Google Drive is connected. You can close this page.")
        try:
            if "code" not in given:
                raise SignedOut(tr("Google Drive was not connected. Try again in the restaurant's settings."))
            self.server.take(given["code"])
        except Exception as error:  # Whatever it is, the user is looking at this page.
            text = str(error) if isinstance(error, KitchenError) else tr("Google Drive was not connected. Try again in the restaurant's settings.")
            _log.warning("Signing in to Google: %s", type(error).__name__)
        page = f'<!doctype html><meta charset="utf-8"><title>Junior AI Restaurant</title><p dir="auto">{html.escape(text)}</p>'.encode()
        self.send_response(200)
        for name, value in (("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(page))), ("Cache-Control", "no-store"),
                            ("Content-Security-Policy", "default-src 'none'"), ("Referrer-Policy", "no-referrer")):
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(page)

    def log_message(self, *what: Any) -> None:
        """The address contains the code."""


def connect(done: Callable[[], None]) -> None:
    """Open Google's page in the user's own browser. done is called as soon as the user has agreed there."""
    if not offered():
        raise Refused(tr_core("This copy is not registered with Google."))
    _SignIn.current = waiting = _SignIn(done)
    threading.Thread(target=waiting.wait, daemon=True, name="google sign-in").start()
    webbrowser.open(waiting.page())


# --- Talking to Drive -------------------------------------------------------------------------------------------------------------

def _send(method: str, address: str, data: bytes | None, headers: dict[str, str]) -> tuple[bytes, Any]:
    try:
        with urllib.request.urlopen(urllib.request.Request(address, data, headers, method=method), timeout=60) as answer:
            return answer.read(), answer.headers
    except urllib.error.HTTPError as error:
        with error:
            said = error.read(20_000).decode("utf-8", "replace")
        if "invalid_grant" in said:
            raise SignedOut(tr("Google has ended the connection to Drive. Connect it again.")) from None
        if "storageQuotaExceeded" in said:
            raise KitchenError(tr("Your Google Drive is full.")) from None
        raise _Problem(error.code) from None
    except (OSError, http.client.HTTPException) as error:
        raise KitchenError(tr("Google Drive could not be reached: {0}", getattr(error, "reason", "") or type(error).__name__)) from None


class _Problem(KitchenError):
    def __init__(self, code: int) -> None:
        super().__init__(tr("Google Drive could not be reached: {0}", code))
        self.code = code


def _seconds(moment: str) -> float:
    return datetime.strptime(moment, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()


def _moment(seconds: float) -> str:
    return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class Drive:
    """Keeps folder() and the files of the restaurant in Drive alike. Every file over there carries its place in the folder as a property."""

    def __init__(self) -> None:
        self._key = self._pass = ""
        self._pass_until = self._listed = 0.0
        self._far: dict[str, dict[str, Any]] = {}  # Place -> file or folder in Drive.
        self._done: dict[str, float] = {}  # Place -> time of the file here when both were alike.

    def _ask(self, method: str, address: str, data: bytes | None = None, headers: dict[str, str] | None = None) -> tuple[bytes, Any]:
        for again in (False, True):
            if time.monotonic() > self._pass_until:
                given = _tokens(grant_type="refresh_token", refresh_token=self._key)
                self._pass, self._pass_until = given["access_token"], time.monotonic() + given.get("expires_in", 3600) - 120
            try:
                return _send(method, address, data, {"Authorization": f"Bearer {self._pass}", **(headers or {})})
            except _Problem as problem:
                self._listed = 0  # What we know about Drive may be out of date.
                if problem.code != 401 or again:
                    raise
                self._pass_until = 0
        raise AssertionError

    def _tell(self, method: str, address: str, about: dict[str, Any], **headers: str) -> tuple[bytes, Any]:
        return self._ask(method, API + address, json.dumps(about).encode(), {"Content-Type": "application/json; charset=UTF-8", **headers})

    # --- From Drive -------------------------------------------------------------------------------------------------------

    def receive(self, live: str, wanted: Callable[[str], bool]) -> None:
        """Fetch the chats of other computers. live: the place of the chats. wanted: is this chat missing here?"""
        key = secretstore.get(_KEY)
        if not key:
            raise SignedOut(tr("Google has ended the connection to Drive. Connect it again."))
        if key != self._key:  # Perhaps another account.
            self.__init__()
            self._key = key
        if self._listed and time.monotonic() - self._listed < _LIST_EVERY:
            return
        far, more = {}, ""
        while True:
            query = {"q": "trashed=false", "pageSize": 1000, "orderBy": "modifiedTime", "fields": "nextPageToken,files(id,mimeType,modifiedTime,md5Checksum,appProperties)",
                     **({"pageToken": more} if more else {})}
            found = json.loads(self._ask("GET", f"{API}/drive/v3/files?{urlencode(query)}")[0])
            far |= {file["appProperties"]["path"]: file for file in found["files"] if "path" in file.get("appProperties", {})}  # The newest one comes last.
            if not (more := found.get("nextPageToken", "")):
                break
        self._far = far
        chats: dict[str, list[str]] = {}
        for place in far:
            if match := re.fullmatch(re.escape(live) + r"/([\w-]{8,60})(?:\.json|/[\w-]+(?:\.[\w-]+)+)", place):
                chats.setdefault(match[1], []).append(place)
        for name, places in chats.items():
            if f"{live}/{name}.json" in places and wanted(name):
                for place in sorted(places, key=lambda one: one.endswith(".json")):  # The chat last: with it the photos are fetched too.
                    if (place.endswith(".json") or photos.is_photo(Path(place))) and not (folder() / place).exists():
                        self._fetch(place)
        self._listed = time.monotonic()

    def _fetch(self, place: str) -> None:
        file, target = self._far[place], folder() / place
        data = self._ask("GET", f"{API}/drive/v3/files/{quote(file['id'])}?alt=media")[0]
        self._compare(data, file)
        target.parent.mkdir(parents=True, exist_ok=True)
        draft, changed = target.with_suffix(".new"), _seconds(file["modifiedTime"])
        draft.write_bytes(data)
        os.utime(draft, (changed, changed))
        storage.persist(os.replace, draft, target)
        self._done[place] = target.stat().st_mtime

    @staticmethod
    def _compare(data: bytes, file: dict[str, Any]) -> None:
        if hashlib.md5(data, usedforsecurity=False).hexdigest() != file.get("md5Checksum"):
            raise OSError(tr_core("The backup was different when it was read back"))

    # --- To Drive ---------------------------------------------------------------------------------------------------------

    def send(self, daily: str) -> None:
        """Upload what is new or has changed here. The daily files are only kept in Drive: they would soon fill this computer."""
        for path in sorted(folder().rglob("*")):
            place = path.relative_to(folder()).as_posix()
            if not path.is_file() or path.suffix in (".new", ".tmp"):
                continue
            if secretstore.get(_KEY) != self._key or settings.load()["chat_location"] != "drive":
                return  # The user has changed their mind meanwhile.
            changed, far = path.stat().st_mtime, self._far.get(place)
            if self._done.get(place) == changed:
                continue
            if place in self._done or not far or changed - _seconds(far["modifiedTime"]) > 0.01:  # The same rule as in backup.py.
                self._upload(place, storage.persist(path.read_bytes), changed)
            self._done[place] = changed
            if place.startswith(daily + "/"):
                path.unlink()
        self._forget()

    def _upload(self, place: str, data: bytes, changed: float) -> None:
        about, far = {"modifiedTime": _moment(changed)}, self._far.get(place)
        if not far:
            about |= {"name": place.rpartition("/")[2], "parents": [self._place(place.rpartition("/")[0])], "appProperties": {"path": place}}
        _, headers = self._tell("PATCH" if far else "POST", "/upload/drive/v3/files" + (f"/{quote(far['id'])}" if far else "")
                                + "?uploadType=resumable&fields=id,mimeType,modifiedTime,md5Checksum", about, **{"X-Upload-Content-Length": str(len(data))})
        file = json.loads(self._ask("PUT", headers["Location"], data, {"Content-Type": "application/octet-stream"})[0])
        self._compare(data, file)
        self._far[place] = file

    def _place(self, place: str) -> str:
        """The id of a folder, which is made if there is none."""
        if place not in self._far:
            above, _, name = place.rpartition("/")
            about = {"name": name, "mimeType": _FOLDER, "appProperties": {"path": place}, **({"parents": [self._place(above)]} if above else {})}
            self._far[place] = json.loads(self._tell("POST", "/drive/v3/files?fields=id", about)[0])
        return self._far[place]["id"]

    # --- Deleted chats ----------------------------------------------------------------------------------------------------

    @staticmethod
    def forget(place: str) -> None:
        """A chat was deleted for good: remember to put its files in Drive into the bin there."""
        _put_waiting([*_waiting(), place])

    def _forget(self) -> None:
        for gone in _waiting():
            for place in [one for one in self._far if one == f"{gone}.json" or one == gone or one.startswith(gone + "/")]:
                self._tell("PATCH", f"/drive/v3/files/{quote(self._far[place]['id'])}?fields=id", {"trashed": True})
                del self._far[place]
                self._done.pop(place, None)
            _put_waiting([one for one in _waiting() if one != gone])


def _waiting() -> list[str]:
    return storage.read_json(paths.DATA / "drive-bin.json", [])


def _put_waiting(places: list[str]) -> None:
    storage.write_json(paths.DATA / "drive-bin.json", places)
