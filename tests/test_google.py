"""Google Drive without another program. A small Drive on this computer answers instead of Google."""
from __future__ import annotations

import hashlib
import http.server
import json
import threading
import time
import urllib.error
import urllib.request
from typing import Any
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from restaurant import google, paths, secretstore, settings
from restaurant.backup import DAILY, LIVE, Backup
from restaurant.chats.store import USER, Chat, Chats, Message

from .support import JPEG, Case, wait_for

NAME, PHOTO = "20261224-120000-abcd", "0123456789abcdef.jpg"
RIGHT = "https://www.googleapis.com/auth/drive.file"


class FakeGoogle(http.server.ThreadingHTTPServer):
    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.address = f"http://127.0.0.1:{self.server_port}"
        self.files: dict[str, dict[str, Any]] = {}
        self.sessions: dict[str, tuple[str, dict]] = {}
        self.asked: list[tuple[str, str]] = []
        self.scope, self.refuse, self.access, self.asked_token = RIGHT, "", "pass-1", {}

    def named(self) -> dict[str, dict[str, Any]]:
        return {file["appProperties"]["path"]: file for file in self.files.values() if not file.get("trashed")}


class _Handler(http.server.BaseHTTPRequestHandler):
    server: FakeGoogle

    def _go(self) -> None:
        g, url = self.server, urlsplit(self.path)
        body, query = self.rfile.read(int(self.headers.get("Content-Length") or 0)), {name: one[0] for name, one in parse_qs(url.query).items()}
        g.asked.append((self.command, url.path))
        if url.path == "/token":
            g.asked_token = {name: one[0] for name, one in parse_qs(body.decode()).items()}
            if g.refuse == "invalid_grant":
                return self._say({"error": "invalid_grant"}, 400)
            return self._say({"access_token": g.access, "expires_in": 3600, "scope": g.scope,
                              **({"refresh_token": "1//refresh-token-of-the-test"} if "code" in g.asked_token else {})})
        if self.headers.get("Authorization") != f"Bearer {g.access}":
            return self._say({"error": {"code": 401}}, 401)
        if url.path == "/drive/v3/about":
            return self._say({"user": {"emailAddress": "someone@example.com"}})
        if self.command == "GET" and url.path == "/drive/v3/files":
            files = sorted((file for file in g.files.values() if not file.get("trashed")), key=lambda file: file["modifiedTime"])
            begin = int(query.get("pageToken", 0))  # Two on a page, so that the pages are tried too.
            return self._say({"files": [{key: value for key, value in file.items() if key != "data"} for file in files[begin:begin + 2]],
                              **({"nextPageToken": str(begin + 2)} if len(files) > begin + 2 else {})})
        name = url.path.rpartition("/")[2]
        if self.command == "GET":
            return self._say(g.files[name]["data"])
        if self.command == "PUT":
            if g.refuse:
                return self._say({"error": {"errors": [{"reason": g.refuse}]}}, 403)
            name, about = g.sessions[query["session"]]
            g.files[name] = {**g.files.get(name, {"id": name}), **about, "data": body, "md5Checksum": hashlib.md5(body).hexdigest()}
            return self._say({key: value for key, value in g.files[name].items() if key != "data"})
        about, new = json.loads(body), f"id{len(g.files) + len(g.sessions)}"
        if url.path.startswith("/upload/"):
            g.sessions[new] = name if self.command == "PATCH" else new, about
            return self._say(b"", headers={"Location": f"{g.address}/put?session={new}"})
        name = name if self.command == "PATCH" else new
        g.files[name] = {"modifiedTime": "2026-01-01T00:00:00.000Z", **g.files.get(name, {"id": name}), **about}
        self._say({"id": name})

    do_GET = do_POST = do_PATCH = do_PUT = _go

    def _say(self, what: Any, code: int = 200, headers: dict[str, str] | None = None) -> None:
        data = what if isinstance(what, bytes) else json.dumps(what).encode()
        self.send_response(code)
        for name, value in {"Content-Length": str(len(data)), **(headers or {})}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *what: Any) -> None:
        pass


class GoogleCase(Case):
    def setUp(self) -> None:
        super().setUp()
        self.google = FakeGoogle()
        threading.Thread(target=self.google.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(self.google.server_close)
        self.addCleanup(self.google.shutdown)
        self.patch(google, "API", self.google.address)
        self.patch(google, "TOKENS", self.google.address + "/token")
        self.patch(google, "CLIENT", {"id": "the-program", "secret": "not-a-secret"})
        self.opened: list[str] = []
        self.patch(google.webbrowser, "open", self.opened.append)

    def sign_in(self) -> None:
        secretstore.put("google-drive", "1//refresh-token-of-the-test")
        settings.save(google_account="someone@example.com", chat_location="drive")

    def restaurant(self) -> tuple[Chats, Backup]:
        chats = Chats()
        return chats, Backup(chats)


class SigningIn(GoogleCase):
    def answer(self, **changes: str) -> str:
        """What the browser does after the user has agreed on Google's page."""
        asked = {name: one[0] for name, one in parse_qs(urlsplit(self.opened[-1]).query).items()}
        self.asked = asked
        query = {"state": asked["state"], "code": "4/code", **changes}
        with urllib.request.urlopen(asked["redirect_uri"] + "/?" + "&".join(f"{name}={value}" for name, value in query.items() if value), timeout=10) as page:
            return page.read().decode()

    def test_the_whole_way(self):
        done = threading.Event()
        google.connect(done.set)
        with self.assertRaises(urllib.error.HTTPError) as wrong:  # Another page on this computer guesses the address.
            self.answer(state="guessed")
        wrong.exception.close()
        self.assertFalse(google.connected())
        page = self.answer()
        self.assertTrue(done.wait(5))
        self.assertEqual((settings.load()["google_account"], settings.load()["chat_location"], secretstore.get("google-drive")),
                         ("someone@example.com", "drive", "1//refresh-token-of-the-test"))
        self.assertEqual((self.asked["scope"], self.asked["code_challenge_method"]), (RIGHT, "S256"))
        self.assertEqual((self.google.asked_token["client_id"], self.google.asked_token["redirect_uri"]), ("the-program", self.asked["redirect_uri"]))
        self.assertGreaterEqual(len(self.google.asked_token["code_verifier"]), 43)
        self.assertNotIn("refresh-token", page + paths.SETTINGS.read_text(encoding="utf-8"))
        google.disconnect()
        self.assertEqual((google.connected(), secretstore.get("google-drive")), (False, ""))

    def test_without_the_right_nothing_is_kept(self):
        for scope, changes in ((RIGHT, {"code": "", "error": "access_denied"}), ("openid", {})):
            with self.subTest(scope=scope):
                self.google.scope = scope
                google.connect(self.fail)
                self.answer(**changes)
                self.assertEqual((google.connected(), secretstore.get("google-drive")), (False, ""))

    def test_a_copy_that_is_not_registered_offers_nothing(self):
        with mock.patch.object(google, "CLIENT", {"id": "", "secret": ""}):
            self.assertFalse(google.offered())
            with self.assertRaises(google.Refused):
                google.connect(self.fail)
        self.assertEqual(self.opened, [])


class Copies(GoogleCase):
    def setUp(self) -> None:
        super().setUp()
        self.sign_in()
        self.chats, self.backup = self.restaurant()
        self.chats.add(NAME, Chat("Oven", "C:/x", [Message(USER, "Hello", photos=[PHOTO])], 5))
        (paths.CHATS / NAME).mkdir()
        (paths.CHATS / NAME / PHOTO).write_bytes(JPEG)

    def look(self) -> str:
        self.backup.look()
        return self.backup.problem

    def test_changes_go_out_and_another_computer_gets_them(self):
        self.assertEqual(self.look(), "")
        far, near = self.google.named(), paths.CHATS / f"{NAME}.json"
        self.assertEqual((far[f"{LIVE}/{NAME}.json"]["data"], far[f"{LIVE}/{NAME}/{PHOTO}"]["data"]), (near.read_bytes(), JPEG))
        self.assertEqual(far[f"{LIVE}/{NAME}.json"]["parents"], [far[LIVE]["id"]])
        self.assertEqual(sum(place.startswith(DAILY + "/") for place in far), 1)
        self.assertEqual([path for path in (google.folder() / DAILY).iterdir()], [])  # The daily file is only over there.
        self.google.asked.clear()
        self.assertEqual((self.look(), self.google.asked), ("", []))  # Nothing new, nothing to ask.
        self.chats.say(NAME, USER, "New")
        self.assertEqual(self.look(), "")
        self.assertEqual((self.google.named()[f"{LIVE}/{NAME}.json"]["data"], len(self.google.named())), (near.read_bytes(), len(far)))
        # The restaurant was opened again: nothing is uploaded twice.
        _, self.backup = self.restaurant()
        self.google.asked.clear()
        self.assertEqual((self.look(), {method for method, _ in self.google.asked}), ("", {"GET", "POST"}))
        self.assertFalse([path for _, path in self.google.asked if path.startswith("/upload")])
        # Another computer.
        paths.use(self.home / "second")
        self.sign_in()
        self.google.files["bad"] = {"id": "bad", "modifiedTime": "2026-01-01T00:00:00.000Z", "appProperties": {"path": "../../outside.json"}, "data": b"x"}
        chats, second = self.restaurant()
        second.look()
        self.assertEqual((second.problem, chats.get(NAME).messages[-1].text, (paths.CHATS / NAME / PHOTO).read_bytes()), ("", "New", JPEG))
        self.assertEqual(list(self.home.rglob("outside.json")), [])

    def test_a_deleted_chat_goes_into_the_bin(self):
        self.look()
        self.chats.remove(NAME)
        self.backup.forget(NAME)
        self.look()
        self.assertEqual([place for place in self.google.named() if NAME in place], [])
        self.assertTrue(all(file.get("trashed") for file in self.google.files.values() if NAME in file["appProperties"]["path"]))
        self.assertTrue([place for place in self.google.named() if place.startswith(DAILY + "/")])  # The daily files stay.
        _, self.backup = self.restaurant()
        self.look()
        self.assertNotIn(NAME, Chats())

    def test_problems_are_shown_and_solved(self):
        self.google.refuse = "storageQuotaExceeded"
        full = self.look()
        self.assertEqual((full, self.backup.state()["last"]), (google.tr("Your Google Drive is full."), 0))
        self.google.refuse = ""
        self.assertEqual(self.look(), "")
        self.google.access = "pass-2"  # The old one has run out earlier than announced.
        self.chats.say(NAME, USER, "New")
        self.assertEqual(self.look(), "")
        self.google.refuse, self.google.access = "invalid_grant", "pass-3"
        self.chats.say(NAME, USER, "Newer")
        self.assertEqual(self.look(), google.tr("Google has ended the connection to Drive. Connect it again."))
        self.assertTrue(self.chats.get(NAME).messages)

    def test_nothing_is_sent_after_the_user_has_changed_their_mind(self):
        for change in (lambda: settings.save(chat_location="computer"), google.disconnect):
            self.sign_in()
            change()
            self.google.asked.clear()
            self.look()
            self.assertEqual(self.google.asked, [])

    def test_the_time_is_the_same_on_both_sides(self):
        now = time.time()
        self.assertLess(abs(google._seconds(google._moment(now)) - now), 0.0011)

    def test_a_look_in_the_background(self):
        self.backup.soon()
        wait_for(lambda: f"{LIVE}/{NAME}.json" in self.google.named())
        with self.backup._lock:  # It has come to its end.
            self.assertEqual(self.backup.problem, "")
