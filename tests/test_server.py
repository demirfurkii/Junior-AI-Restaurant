"""The restaurant as a browser sees it."""
from __future__ import annotations

import base64
import http.client
import io
import json
import socket
import threading
import time
import unittest
import zipfile
from typing import Any
from unittest import mock

from restaurant import i18n, launcher, paths, settings, system, team
from restaurant.chats.store import USER, Chat, Message
from restaurant.kitchen import service
from restaurant.server import app, commands, http as server_http, pages, push
from restaurant.server.http import Door

from .support import JPEG, Scripted, read_qr, wait_for


class Browser:
    """Keeps its cookies like a browser and sends the headers a browser sends."""

    def __init__(self, port: int, host: str = "", agent: str = "Mozilla/5.0 (Windows NT 10.0) Chrome/1 Edg/1", origin: str = "") -> None:
        self.port, self.host, self.agent, self.cookie = port, host or f"127.0.0.1:{port}", agent, ""
        self.origin = origin or f"http://{self.host}"

    def request(self, method: str, path: str, body: bytes | None = None, **headers: str) -> tuple[int, http.client.HTTPMessage, bytes]:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        try:
            everything = {"Host": self.host, "User-Agent": self.agent, **({"Cookie": self.cookie} if self.cookie else {}),
                          **{name.replace("_", "-"): value for name, value in headers.items()}}
            connection.request(method, path, body, everything)
            answer = connection.getresponse()
            content = answer.read()
            if cookie := answer.getheader("Set-Cookie"):
                self.cookie = cookie.partition(";")[0]
            return answer.status, answer.headers, content
        finally:
            connection.close()

    def post(self, command: str, origin: str = "", **given: Any) -> tuple[int, Any]:
        status, headers, content = self.request("POST", f"/api/{command}", json.dumps(given).encode(), Origin=origin or self.origin, Content_Type="application/json")
        return status, json.loads(content) if headers["Content-Type"].startswith("application/json") else content

    def ask(self, command: str, **given: Any) -> Any:
        status, answer = self.post(command, **given)
        if status != 200:
            raise AssertionError(f"{command}: {status} {answer}")
        return answer


class ServerCase(Scripted):
    def setUp(self) -> None:
        super().setUp()
        settings.save(chef="opus", language=self.language)
        self.patch(service.Quota, "refresh", lambda *_: None)
        self.patch(server_http, "_LOOKS_EVERY", 0.02)
        self.restaurant = app.Restaurant(0)
        self.restaurant.kitchen.quota.empty = lambda meter: False
        self.restaurant.local.start()
        self.addCleanup(self.restaurant.close, 2)
        self.chats = self.restaurant.chats
        self.pc = Browser(self.restaurant.port)
        self.pc.ask("enter", code=self.restaurant.access.link_code())

    def outside(self) -> Browser:
        """A phone that comes in over the internet door."""
        self.restaurant.access.set_internet("home.example.ts.net")
        self.restaurant.internet = Door(("127.0.0.1", 0), self.restaurant, origin="https://home.example.ts.net")
        self.restaurant.internet.start()
        return Browser(self.restaurant.internet.server_port, "home.example.ts.net", "Mozilla/5.0 (iPhone; CPU iPhone OS 19 like Mac OS X) Safari/604", "https://home.example.ts.net")

    def phone(self) -> Browser:
        phone = self.outside()
        status, _ = phone.post("enter", origin="https://home.example.ts.net", code=self.restaurant.access.qr_code())
        self.assertEqual(status, 200)
        return phone

    def new_chat(self, *texts: str, title: str = "Chat", number: int = 1) -> str:
        name = f"20261224-1200{number:02}-abcd"
        self.chats.add(name, Chat(title, str(self.project), [Message(USER, text, 1000 + n) for n, text in enumerate(texts)], 1000 + number))
        return name


class Doors(ServerCase):
    def test_the_page_is_open_but_everything_else_wants_a_sign_in(self):
        stranger = Browser(self.restaurant.port)
        status, headers, page = stranger.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("default-src 'none'", headers["Content-Security-Policy"])
        self.assertEqual((headers["X-Frame-Options"], headers["X-Content-Type-Options"], headers["Cache-Control"]), ("DENY", "nosniff", "no-store"))
        name = self.new_chat("a secret recipe")
        self.assertNotIn(b"recipe", page)
        for command in commands.COMMANDS:
            kind = "application/octet-stream" if commands.COMMANDS[command].raw else "application/json"
            status, _, content = stranger.request("POST", f"/api/{command}", b"{}", Origin=f"http://{stranger.host}", Content_Type=kind)
            self.assertEqual(status, 401, command)
            self.assertNotIn(b"recipe", content)
        self.assertEqual(stranger.request("GET", f"/photo/{name}/0123456789abcdef.jpg")[0], 401)

    def test_other_sites_cannot_use_the_sign_in(self):
        for origin in ("http://evil.example", "null", f"http://localhost:{self.pc.port}"):
            self.assertEqual(self.pc.post("state", origin=origin)[0], 403)
        status, _, _ = self.pc.request("POST", "/api/state", b"{}", Origin=f"http://{self.pc.host}", Content_Type="text/plain")
        self.assertEqual(status, 403)
        evil = Browser(self.pc.port, "evil.example")  # A name that points to 127.0.0.1.
        self.assertEqual((evil.request("GET", "/")[0], evil.post("state")[0]), (404, 403))

    def test_the_other_end_of_an_ssh_tunnel(self):
        there = Browser(self.pc.port, "localhost:18765")
        there.ask("enter", code=self.restaurant.access.link_code())
        self.assertTrue(there.ask("state")["computer"])

    def test_the_computers_rights_end_at_its_own_door(self):
        phone = self.outside()
        origin = "https://home.example.ts.net"
        self.assertEqual(phone.post("enter", origin=origin, code=self.restaurant.access.link_code())[0], 400)
        phone.cookie = self.pc.cookie
        self.assertEqual(phone.post("state", origin=origin)[0], 401)

    def test_a_phone(self):
        phone, origin = self.phone(), "https://home.example.ts.net"
        status, state = phone.post("state", origin=origin)
        self.assertEqual((status, state["computer"], "phone" in state), (200, False, False))
        for command, entry in commands.COMMANDS.items():
            if entry.computer:
                kind = "application/octet-stream" if entry.raw else "application/json"
                self.assertEqual(phone.request("POST", f"/api/{command}", b"{}", Origin=origin, Content_Type=kind)[0], 403, command)
        (device,) = self.pc.ask("phone")["devices"]
        self.assertEqual(device["name"], "iPhone · Safari")
        self.pc.ask("phone", sign_out=device["id"])
        self.assertEqual(phone.post("state", origin=origin)[0], 401)

    def test_the_cookie_of_a_phone(self):
        phone = self.outside()
        body = json.dumps({"code": self.restaurant.access.qr_code()}).encode()
        _, headers, _ = phone.request("POST", "/api/enter", body, Origin="https://home.example.ts.net", Content_Type="application/json")
        cookie = headers["Set-Cookie"]
        for part in ("HttpOnly", "SameSite=Strict", "Secure", "Path=/"):
            self.assertIn(part, cookie)

    def test_the_icon_on_a_phone(self):
        phone = self.phone()
        manifest = json.loads(phone.request("GET", "/manifest.json")[2])
        code = manifest["start_url"].partition("#k=")[2]
        icon = Browser(phone.port, phone.host, phone.agent)
        self.assertEqual(icon.post("enter", origin="https://home.example.ts.net", code=code)[0], 200)
        settings.save(name="Mario's")
        self.assertEqual(json.loads(self.pc.request("GET", "/manifest.json")[2])["start_url"], "/")
        self.assertNotIn(b"Mario", Browser(phone.port, phone.host).request("GET", "/manifest.json")[2])

    def test_big_and_broken_requests(self):
        self.assertEqual(self.pc.request("POST", "/api/state", b"x" * 300_000, Origin=f"http://{self.pc.host}", Content_Type="application/json")[0], 413)
        for body in (b"{", b"[]", b"\xff", b'{"chat": 5}', b'{"version": -1, "run": "' + self.restaurant.run.encode() + b'"}'):
            status, _, content = self.pc.request("POST", "/api/state", body, Origin=f"http://{self.pc.host}", Content_Type="application/json")
            self.assertEqual((status, list(json.loads(content))), (400, ["error"]), body)
        self.assertEqual(self.pc.post("nonsense")[0], 404)
        self.assertEqual(self.pc.ask("state")["run"], self.restaurant.run)

    def test_a_file_with_chats(self):
        chat = {"uuid": "u", "name": "Soup", "chat_messages": [{"sender": "human", "text": "How long?"}, {"sender": "assistant", "text": "Ten minutes."}]}
        for visitor in (self.pc, self.phone()):
            status, _, content = visitor.request("POST", "/api/import_file", json.dumps([chat] * 2000).encode(), Origin=visitor.origin, Content_Type="application/octet-stream", X_Name="%C5%9F.json")
            found = json.loads(content)
            self.assertEqual((status, len(found["chats"]), found["chats"][0]["title"]), (200, 2000, "Soup"))
        self.assertEqual(visitor.ask("import_take", token=found["token"], chosen=[0], folders=True), {"added": 1, "continued": 0, "kept": 0})
        self.assertEqual([(one["title"], one["app"]) for one in self.pc.ask("state")["chats"]], [("Soup", "Claude")])
        self.assertEqual(visitor.post("import_take", token=found["token"], chosen=["0"])[0], 400)
        self.assertEqual(visitor.ask("import_drop", token=found["token"]), {})
        self.assertEqual(visitor.post("import_look", program="Codex")[0], 403)
        status, _, content = self.pc.request("POST", "/api/import_file", b"0" * 3_000_000, Origin=f"http://{self.pc.host}", Content_Type="application/octet-stream", X_Name="x.zip")
        self.assertEqual((status, list(json.loads(content))), (400, ["error"]))

    def test_a_page_of_an_earlier_version_loads_the_new_one(self):
        status, answer = self.pc.post("durum", surum=5)
        self.assertEqual((status, answer["sayfa"]), (200, pages.fingerprint()))

    def test_files_of_the_page(self):
        page = self.pc.request("GET", "/", Accept_Encoding="gzip")
        self.assertEqual(page[0], 200)
        base = f"/static/{pages._files.current().print}/"
        for name in pages._files.current().content:
            if name.endswith((".js", ".css")):
                status, headers, _ = self.pc.request("GET", base + name)
                self.assertEqual(status, 200, name)
                self.assertIn("immutable", headers["Cache-Control"])
        for name in ("../settings.py", "%2e%2e/settings.py", "none.js", "js/../../cli.py"):
            self.assertEqual(self.pc.request("GET", base + name)[0], 404, name)
        self.assertEqual(self.pc.request("GET", "/sw.js")[0], 200)
        self.assertEqual(self.pc.request("GET", "/icon.png")[1]["Content-Type"], "image/png")


class Screen(ServerCase):
    def test_only_what_is_new_is_sent(self):
        name = self.new_chat("a", "b")
        first = self.pc.ask("state", chat=name)
        self.assertEqual(([one["id"] for one in first["chats"]], len(first["open"]["messages"])), ([name], 2))
        again = self.pc.ask("state", chat=name, run=first["run"], version=first["version"], have=2)
        self.assertEqual((again["chats"], again["open"]["messages"], again["open"]["from"]), ([], [], 2))
        self.chats.say(name, "Claude Opus", "c")
        third = self.pc.ask("state", chat=name, run=first["run"], version=again["version"], have=2)
        self.assertEqual(([one["id"] for one in third["chats"]], [message["text"] for message in third["open"]["messages"]]), ([name], ["c"]))
        other = self.pc.ask("state", chat=name, run="another run", version=third["version"], have=3)  # The restaurant was opened again.
        self.assertEqual((len(other["chats"]), len(other["open"]["messages"])), (1, 3))
        self.chats.remove(name)
        gone = self.pc.ask("state", chat=name, run=first["run"], version=third["version"], have=3)
        self.assertEqual((gone["removed"], gone["open"]), ([name], {"id": name, "missing": True}))

    def test_a_long_chat_arrives_in_parts(self):
        name = self.new_chat(*(f"message {n}" for n in range(200)))
        opened = self.pc.ask("state", chat=name)["open"]
        self.assertEqual((opened["from"], opened["messages"][0]["text"], len(opened["messages"])), (200 - commands.SHOWN, f"message {200 - commands.SHOWN}", commands.SHOWN))
        before = self.pc.ask("earlier", chat=name, before=opened["from"])
        self.assertEqual((before["from"], len(before["messages"]), before["messages"][-1]["text"]),
                         (200 - 2 * commands.SHOWN, commands.SHOWN, f"message {opened['from'] - 1}"))
        wanted = self.pc.ask("earlier", chat=name, before=before["from"], want=7)  # What a search has found.
        self.assertEqual((wanted["from"], len(wanted["messages"])), (4, before["from"] - 4))
        self.assertEqual(self.pc.ask("earlier", chat=name, before=4, want=0)["from"], 0)

    def test_an_answer_that_is_being_written(self):
        def answer(asked):
            asked.given["heard"]("Half of")
            wait_for(lambda: self.go_on)
            return "Half of the answer"
        self.answers["opus"], self.go_on = answer, False
        name = self.pc.ask("send", text="Hi", mode="chat")["chat"]
        wait_for(lambda: self.pc.ask("state", chat=name)["open"]["writing"] == [{"by": "Claude Opus", "text": "Half of"}])
        self.go_on = True
        wait_for(lambda: name not in self.restaurant.kitchen.status)
        shown = self.pc.ask("state", chat=name)["open"]
        self.assertEqual((shown["writing"], shown["messages"][-1]["text"]), ([], "Half of the answer"))

    def test_the_answer_waits_for_news(self):
        name = self.new_chat("a")
        first = self.pc.ask("state")
        threading.Timer(0.3, self.chats.say, (name, "Claude Opus", "news")).start()
        begin = time.monotonic()
        answer = self.pc.ask("state", run=first["run"], version=first["version"], wait=True)
        self.assertTrue(0.2 < time.monotonic() - begin < 3)
        self.assertEqual([one["id"] for one in answer["chats"]], [name])

    def test_a_message_and_its_answer(self):
        self.answers["opus"] = "Hello!"
        name = self.pc.ask("send", text="Hi", mode="chat")["chat"]
        wait_for(lambda: name not in self.restaurant.kitchen.status)
        shown = self.pc.ask("state", chat=name)["open"]
        self.assertEqual([(message["by"], message["text"]) for message in shown["messages"]], [("user", "Hi"), ("Claude Opus", "Hello!")])
        self.assertEqual(self.pc.ask("search", words="hello")["found"][0]["chat"], name)
        self.assertEqual(self.pc.post("send", text="")[0], 400)

    def test_photos(self):
        name = self.pc.ask("send", text="Look", photos=[base64.b64encode(JPEG).decode()])["chat"]
        wait_for(lambda: name not in self.restaurant.kitchen.status)
        photo = self.chats.get(name).messages[0].photos[0]
        self.assertEqual(self.pc.request("GET", f"/photo/{name}/{photo}")[2], JPEG)
        for wrong in ("../access.json", "0123456789abcdef.jpg"):
            self.assertEqual(self.pc.request("GET", f"/photo/{name}/{wrong}")[0], 404)

    def test_the_team(self):
        shown = self.pc.ask("team_list")
        members = {member["id"]: member for member in shown["members"]}
        self.assertEqual((shown["chef"], members["opus"]["goes_to"], members["qwen4"]["goes_to"]), ("opus", "Anthropic", ""))
        with mock.patch.object(team, "check", return_value=""):
            self.pc.ask("member", id="haiku", on=False)
            self.assertNotIn("haiku", team.active())
            self.pc.ask("member", id="haiku", on=True)
        self.assertIn("haiku", team.active())
        self.pc.ask("effort", id="opus", level="high")
        self.assertEqual(settings.load()["effort"], {"opus": "high"})
        self.pc.ask("effort", id="opus", level="")
        self.assertEqual((settings.load()["effort"], self.pc.post("effort", id="opus", level="silly")[0]), ({}, 400))
        self.pc.ask("choose", chef="sonnet", addon="caveman", on=False)
        self.assertEqual((settings.load()["chef"], settings.load()["addons"], self.pc.post("choose", chef="nobody")[0]), ("sonnet", {"caveman": False}, 400))
        self.assertNotEqual(self.restaurant.team_print(), shown["print"])


class ChatCommands(ServerCase):
    def test_rename_archive_delete(self):
        name = self.new_chat("a")
        self.pc.ask("chat", chat=name, title="  New   name ")
        self.pc.ask("chat", chat=name, archived=True)
        self.assertEqual((self.chats.get(name).title, self.chats.get(name).archived), ("New name", True))
        self.assertEqual(self.pc.post("chat", chat=name, title=" ")[0], 400)
        self.assertEqual(self.pc.post("delete_chats", chats=[name])[0], 400)  # Without the confirmation nothing is deleted.
        self.assertIn(name, self.chats)
        self.assertEqual(self.pc.ask("delete_chats", chats=[name, "20261224-999999-none"], sure=True), {"deleted": 1})
        self.assertFalse((paths.CHATS / f"{name}.json").exists())

    def test_a_chat_with_work_in_it_is_not_deleted(self):
        name = self.new_chat("a")
        self.restaurant.kitchen.status[name] = "working"
        self.assertEqual(self.pc.post("delete_chats", chats=[name], sure=True)[0], 400)
        self.restaurant.kitchen.status.clear()
        self.assertIn(name, self.chats)

    def test_export(self):
        one, two = self.new_chat("first", title="One"), self.new_chat("second", "password: Abc123!x", title="Two", number=2)
        status, headers, content = self.pc.request("POST", "/api/export", json.dumps({"chats": [one], "format": "md"}).encode(),
                                                   Origin=f"http://{self.pc.host}", Content_Type="application/json")
        self.assertEqual((status, headers["Content-Type"], headers["Content-Disposition"]), (200, "text/markdown; charset=utf-8", "attachment"))
        self.assertIn(b"first", content)
        with zipfile.ZipFile(io.BytesIO(self.pc.ask("export", format="json"))) as archive:
            self.assertEqual(len(archive.namelist()), 2)
        self.assertNotIn(b"Abc123", self.pc.ask("export", chats=[two], format="txt"))
        self.assertIn(b"Abc123", self.pc.ask("export", chats=[two], format="txt", hide=False))
        self.assertEqual((self.pc.post("export", chats=[one], format="exe")[0], self.pc.post("export", chats=[], format="md")[0]), (400, 400))

    def test_folders(self):
        listed = self.pc.ask("list_folder", folder=str(self.home))
        self.assertIn("project", listed["folders"])
        self.assertEqual(self.pc.post("send", text="x", folder=str(self.project))[0], 400)  # Not chosen on the computer yet.
        self.pc.ask("allow_folder", folder=str(self.project))
        self.assertIn(str(self.project), [one["path"] for one in self.pc.ask("folders")["folders"]])
        for wrong in ("relative", str(self.home / "none"), str(self.home.anchor)):
            self.assertEqual(self.pc.post("allow_folder", folder=wrong)[0], 400, wrong)

    def test_files_in_the_messages(self):
        name = self.new_chat("a")
        self.restaurant.chats.get(name).folder = str(self.project)
        (self.project / "out").mkdir()
        for file, content in {"out/video.mp4": b"film", "start.cmd": b"echo hi", "data.bin": b"\0\1", ".env": b"KEY=1"}.items():
            (self.project / file).write_bytes(content)
        (self.home / "outside.txt").write_text("x", encoding="utf-8")
        there = ["out\\video.mp4", str(self.project / "start.cmd"), "data.bin"]
        wrong = [".env", "../outside.txt", "none.txt", "out", "\\\\server\\share\\a.txt", "//server/share/a.txt"]
        self.assertEqual(self.pc.ask("files_there", chat=name, files=there + wrong)["files"], there)
        film = self.pc.ask("open_file", chat=name, file=there[0])
        self.assertEqual((film["kind"], Browser(self.pc.port).request("GET", film["address"])[2]), ("video", b"film"))
        self.assertEqual(self.pc.ask("open_file", chat=name, file="start.cmd"), {"kind": "text", "text": "echo hi"})
        self.assertEqual(self.pc.ask("open_file", chat=name, file="data.bin"), {"kind": "other"})
        self.assertEqual(self.pc.ask("files_there", chat=name, files=["video.mp4"])["files"], ["video.mp4"])  # In a folder below.
        self.assertEqual(self.pc.ask("open_file", chat=name, file="video.mp4")["kind"], "video")
        for file in wrong:
            self.assertEqual(self.pc.post("open_file", chat=name, file=file)[0], 400, file)
        with mock.patch("restaurant.system.show_file") as shown:
            self.pc.ask("show_file", chat=name, file=there[0])
        shown.assert_called_once_with((self.project / "out/video.mp4").resolve())

    def test_the_longest_message(self):
        self.assertEqual(settings.LIMIT_MESSAGE, 100_000)
        self.assertEqual(self.pc.post("send", text="x" * 100_001)[0], 400)

    def test_pages_of_the_team(self):
        name = self.new_chat("a")
        (self.project / "game.html").write_text("<head></head><script src=a.js></script>", encoding="utf-8")
        (self.project / "a.js").write_text("1", encoding="utf-8")
        (self.project / "private.txt").write_text("x", encoding="utf-8")
        with mock.patch.object(self.restaurant.kitchen, "folder_of_result", return_value=self.project):
            address = self.pc.ask("open_result", chat=name, file="game.html")["address"]
        frame = Browser(self.pc.port)  # A closed frame has no cookie.
        status, headers, _ = frame.request("GET", address)
        self.assertEqual(status, 200)
        self.assertIn("sandbox", headers["Content-Security-Policy"])
        folder = address.rpartition("/")[0]
        self.assertEqual([frame.request("GET", f"{folder}/{file}")[0] for file in ("a.js", "../data/access.json", "%2e%2e/x.js", "private.txt", "none.js")], [200, 404, 404, 200, 404])
        self.assertEqual(frame.request("GET", f"/open/{'x' * 43}/game.html")[0], 404)
        part = frame.request("GET", f"{folder}/game.html", Range="bytes=0-5")
        self.assertEqual((part[0], part[1]["Content-Range"].startswith("bytes 0-5/")), (206, True))


class Notifications(ServerCase):
    SUBSCRIPTION = {"endpoint": "https://web.push.apple.com/Q", "keys": {
        "p256dh": "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4", "auth": "BTBZMqHH6r4Tts7J_aSIgg"}}

    def setUp(self) -> None:
        super().setUp()
        self.sent: list[tuple] = []
        self.answer: Any = True

        def send(key, subscription, title, body, link):
            self.sent.append((title, body, link))
            if isinstance(self.answer, Exception):
                raise self.answer
            return self.answer
        self.patch(push, "send", send)
        self.patch(app, "_TRIES", (0, 0))
        self.device = self.phone()

    def subscribe(self) -> int:
        return self.device.post("notifications", origin="https://home.example.ts.net", subscription=self.SUBSCRIPTION)[0]

    def test_only_the_title_and_the_result_are_sent(self):
        self.assertEqual((self.subscribe(), self.subscribe(), len(self.sent)), (200, 200, 1))  # The same phone twice.
        name = self.new_chat("a very private question", title="Oven")
        self.restaurant._notify(name, "Answer ready")
        wait_for(lambda: len(self.sent) == 2)
        title, body, link = self.sent[1]
        self.assertEqual((title, link), ("Oven", f"https://home.example.ts.net/?s={name}"))
        self.assertNotIn("private", title + body)
        secret = self.new_chat("x", title="password: Abc123!x", number=2)
        self.restaurant._notify(secret, "Answer ready")
        wait_for(lambda: len(self.sent) == 3)
        self.assertNotIn("Abc123", self.sent[2][0])

    def test_nobody_is_told_what_they_are_looking_at(self):
        self.subscribe()
        name = self.new_chat("a")
        self.pc.ask("state", chat=name, looking=True)
        self.restaurant._notify(name, "Answer ready")
        time.sleep(0.1)
        self.assertEqual(len(self.sent), 1)

    def test_a_phone_that_cannot_be_reached(self):
        self.answer = OSError("offline")
        self.assertEqual((self.subscribe(), self.restaurant.access.subscriptions()), (400, []))
        self.answer = True
        self.subscribe()
        name = self.new_chat("a")
        self.answer = OSError("offline")
        self.restaurant._notify(name, "Answer ready")
        wait_for(lambda: len(self.sent) == 4)  # One that failed, one that worked, two tries.
        self.assertEqual(len(self.restaurant.access.subscriptions()), 1)
        self.answer = False
        self.restaurant._notify(name, "Answer ready")
        wait_for(lambda: not self.restaurant.access.subscriptions())


class Security(ServerCase):
    def test_a_password_for_phones(self):
        phone = self.outside()
        self.assertEqual(self.pc.post("phone", password="short")[0], 400)
        state = self.pc.ask("phone", password="a long test password")
        self.assertTrue(state["password"] and state["door"])
        origin = "https://home.example.ts.net"
        self.assertEqual(phone.post("enter", origin=origin, password="wrong")[0], 400)
        self.assertEqual(phone.post("enter", origin=origin, password="a long test password")[0], 200)
        self.assertEqual(phone.post("state", origin=origin)[0], 200)

    def test_the_qr_code_lets_one_phone_in(self):
        phone = self.outside()
        shown = self.pc.ask("qr_code")
        self.assertGreater(shown["qr"], 500)  # Seconds
        address, _, code = read_qr(shown["squares"]).partition("/#k=")
        self.assertEqual(address, "https://home.example.ts.net")
        self.assertEqual(phone.post("enter", origin=address, code=code)[0], 200)
        state = self.pc.ask("phone")
        self.assertEqual((state["arrived"], len(state["devices"])), (shown["arrived"] + 1, 1))
        self.assertNotEqual(phone.post("enter", origin=address, code=code)[0], 200)  # Once only.

    def test_the_door_never_opens_on_a_public_address(self):
        with mock.patch.object(app.tunnel, "home_address", return_value="8.8.8.8"):
            status, answer = self.pc.post("phone", home=True)
        self.assertEqual((status, self.restaurant.home), (400, None))
        self.assertTrue(answer["error"])

    def test_own_domain(self):
        self.assertEqual(self.pc.post("phone", own_name="no spaces allowed.example")[0], 400)
        self.restaurant._internet_port = 0
        state = self.pc.ask("phone", own_name="https://Restaurant.Example.com/")
        self.assertEqual((state["internet"], state["own_name"]), ("https://restaurant.example.com", True))
        with mock.patch.object(app.tunnel, "close_funnel") as closed:  # Tailscale has nothing to do with it.
            self.assertEqual(self.pc.ask("phone", internet=False)["internet"], "")
        self.assertFalse(closed.called)

    def test_the_internet_door_finds_a_free_port(self):
        with socket.socket() as other:
            other.bind(("127.0.0.1", 0))
            other.listen()
            taken = self.restaurant._internet_port = other.getsockname()[1]
            self.assertIn(str(taken), self.pc.post("phone", own_name="restaurant.example.com")[1]["error"])  # The user's web server knows this port only.
            self.assertEqual(self.restaurant.access.internet, "")
            with mock.patch.object(app.tunnel, "open_funnel", return_value="home.example.ts.net") as opened:
                self.assertEqual(self.pc.ask("phone", internet=True)["internet"], "https://home.example.ts.net")
            port = self.restaurant.internet.server_port
            opened.assert_called_once_with(port)
            self.assertNotEqual(port, taken)
        # The next time the usual port is free again, and Tailscale has to learn that.
        self.restaurant.internet.stop()
        self.restaurant.internet = None
        with mock.patch.object(app.tunnel, "open_funnel", side_effect=app.Refused("asleep")):
            self.restaurant._watch_network()
        self.assertIn("asleep", self.pc.ask("phone")["problem"])
        with mock.patch.object(app.tunnel, "open_funnel", return_value="home.example.ts.net") as opened:
            self.restaurant._watch_network()
            self.restaurant._watch_network()
        opened.assert_called_once_with(taken)
        self.assertEqual((self.pc.ask("phone")["problem"], self.restaurant.internet.server_port), ("", taken))

    def test_too_many_connections(self):
        with mock.patch.object(server_http, "_AT_ONCE", 1):
            door = Door(("127.0.0.1", 0), self.restaurant, local=True)
        door.start()
        self.addCleanup(door.stop)
        waiting = http.client.HTTPConnection("127.0.0.1", door.server_port, timeout=5)
        waiting.request("GET", "/")
        waiting.getresponse().read()  # Kept alive: it holds the only place.
        with self.assertRaises((OSError, http.client.HTTPException)):
            Browser(door.server_port).request("GET", "/")
        waiting.close()
        wait_for(lambda: self._answers(door.server_port))

    @staticmethod
    def _answers(port: int) -> bool:
        try:
            return Browser(port).request("GET", "/")[0] == 200
        except (OSError, http.client.HTTPException):
            return False


class Starting(Scripted):
    def test_one_restaurant_per_data_folder(self):
        first = launcher._lock()
        self.addCleanup(first.close)
        self.assertIsNone(launcher._lock())
        self.assertEqual(launcher.open_window(at_login=True), 0)  # At the start of the computer it stays silent.
        with self.assertRaises(launcher.Refused):
            launcher.serve()
        first.close()
        second = launcher._lock()
        self.addCleanup(second.close)
        self.assertIsNotNone(second)

    def test_the_language_chosen_in_the_setup(self):
        with mock.patch.object(app.Restaurant, "open", lambda self: self.local.start()):
            for language, saved in (("de", "de"), ("", "de"), ("ar", "ar")):
                with launcher._restaurant(_free_port(), language):
                    self.assertEqual((i18n.code(), settings.load()["language"]), (saved, saved))

    def test_the_command_line_finds_the_running_one(self):
        with self.assertRaises(launcher.NotRunning):
            launcher.ask("state")
        with mock.patch.object(app.Restaurant, "open", lambda self: self.local.start()), launcher._restaurant(_free_port()) as restaurant:
            self.assertEqual(launcher.ask("state")["run"], restaurant.run)
            with self.assertRaises(launcher.Refused):
                launcher.ask("chat", chat="none", title="x")
            self.assertEqual(settings.load()["port"], restaurant.port)
        with self.assertRaises(launcher.NotRunning):
            launcher.ask("state")

    @unittest.skipUnless(system.WINDOWS, "window")
    def test_a_window_that_cannot_be_watched(self):
        """An ordinary browser doesn't tell whether its tab is still open; then the questions of the page count."""
        restaurant = mock.Mock(pages=time.time())
        with mock.patch.object(system, "window_open", return_value=None):
            self.assertTrue(launcher._in_use(restaurant))
            restaurant.pages -= launcher._UNSEEN_SECONDS + 1
            self.assertFalse(launcher._in_use(restaurant))


def _free_port() -> int:
    import socket
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


if __name__ == "__main__":
    unittest.main()
