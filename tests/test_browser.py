"""Working in the browser: only on allowed sites, only with the user's permission, and without passwords."""
from __future__ import annotations

import http.server
import json
import threading
import unittest

from restaurant import settings, system
from restaurant.errors import Refused
from restaurant.i18n import tr_core
from restaurant.kitchen import browser

from .support import Case, real_browser, wait_for
from .test_kitchen import KitchenCase

PAGE = """<!doctype html><meta charset="utf-8"><title>Shop</title><h1>Hello</h1><p>api_key: sk-abcdefghijk123456789012345</p>
<a href="/two?token=abc" target="_blank">Second page</a> <a href="http://localhost:1/x">Away</a>
<a href="/two?do=delete">Old one</a> <a href="/two" data-method="post">Vote</a> <a href="#here">Part</a>
<form action="/two"><input type="search" name="q" aria-label="Find"></form><label>Name <input name="n"></label><label>Password <input type="password" value="HIDDEN-PASSWORD-1"></label>
<input type="file" onchange="document.title = this.files[0].name">
<button onclick="if (confirm('Really?')) document.title = 'DELETED'">Delete</button> <button onclick="this.textContent = 'Changed'">Moody</button>"""


def never() -> bool:
    return False


def step(kind: str, **more) -> browser.Step:
    return browser.wanted(json.dumps({"browser": kind, **more}))


class Rules(Case):
    def test_sites(self) -> None:
        self.assertEqual(browser.clean_sites([" GitHub.com ", "https://example.org/a?b", "", "github.com", "münchen.de"]), ["github.com", "example.org", "xn--mnchen-3ya.de"])
        for wrong in ("com", "com.tr", "*.github.com", "a b.com", "10.0.0.1", "file:///c:/"):
            with self.assertRaises(Refused, msg=wrong):
                browser.clean_sites([wrong])

    def test_what_is_allowed(self) -> None:
        settings.save(browser_sites=["github.com", "localhost"])
        for address in ("https://github.com/a", "https://gist.github.com", "http://localhost:80/"):
            self.assertTrue(browser.allowed(address), address)
        for address in ("http://github.com", "https://github.com.evil.com", "https://evilgithub.com", "https://github.com@evil.com", "https://x@github.com", "file:///c:/x",
                        "javascript:alert(1)", "about:blank", "https://[", ""):
            self.assertFalse(browser.allowed(address), address)

    def test_only_a_step_is_a_step(self) -> None:
        self.assertEqual(step("click", item=3, why="a  b"), browser.Step("click", "", "", "a b", 3))
        for answer in ("Hello", '{"browser": "eval"}', '{"browser": "click", "item": "1; x"}', '{"browser": ["look"]}', '{"computer": "run"}'):
            self.assertIsNone(browser.wanted(answer), answer)

    def test_nothing_starts_without_sites_or_a_browser(self) -> None:
        with self.assertRaises(Refused):
            browser.connect()
        settings.save(browser_sites=["github.com"])
        with self.assertRaises(Refused):
            browser.connect()
        self.assertFalse(browser.connected())


class Fake:
    """Stands in for the window."""

    def __init__(self) -> None:
        self.owner, self.closed, self.done, self.sites = None, threading.Event(), [], []

    def prepare(self, one, folder):
        return browser.replace(one, what="Publish · github.com", picture="PICTURE", box=(0, 0, 1, 1), free=one.kind == "open")

    def do(self, one, stop):
        self.done.append(one.kind)
        return "THE PAGE"

    def close(self) -> None:
        self.closed.set()


class Permission(KitchenCase):
    def setUp(self) -> None:
        super().setUp()
        self.window = Fake()
        self.patch(browser, "_now", self.window)
        settings.save(browser_sites=["github.com"], computer="all")

    def begin(self, *answers: str) -> str:
        self.answers["opus"] = [*answers]
        return self.kitchen.send(None, "Publish it", folder=str(self.project))

    def asked_for(self, name: str) -> dict:
        return wait_for(lambda: self.kitchen.asking.get(name))[0].show()

    def test_every_step_is_asked_even_if_everything_is_allowed(self) -> None:
        name = self.begin('{"browser": "look"}', '{"browser": "click", "item": 1}', '{"browser": "click", "item": 2}', "Done.")
        asked = self.asked_for(name)
        self.assertEqual((asked["what"], asked["picture"], asked["single"], self.window.done), ("Publish · github.com", "PICTURE", True, ["look"]))
        with self.assertRaises(Refused):
            self.kitchen.permit(name, asked["id"], "rest")
        self.kitchen.permit(name, asked["id"], "allow")
        second = wait_for(lambda: [one for one in self.kitchen.asking.get(name, ()) if one.id != asked["id"]])[0]
        self.assertEqual(self.window.done, ["look", "click"])
        self.kitchen.permit(name, second.id, "deny")
        self.settle(name)
        self.assertEqual(self.window.done, ["look", "click"])
        self.assertIn("THE PAGE", self.asked[-1].text)
        self.assertTrue(self.window.closed.is_set())  # The answer is finished, so is the connection.
        saved = json.dumps(self.chat(name).dump())
        self.assertNotIn("PICTURE", saved + self.asked[-1].text)
        self.assertNotIn("THE PAGE", saved)

    def test_the_member_remembers_what_it_typed_and_nobody_else_sees_it(self) -> None:
        name = self.begin('{"browser": "type", "item": 1, "text": "Winter \\"menu\\""}', "Done.")
        self.kitchen.permit(name, self.asked_for(name)["id"], "allow")
        self.settle(name)
        self.assertIn('= "Winter \\"menu\\""', self.asked[-1].text)
        self.assertNotIn("Winter", json.dumps(self.chat(name).dump()))

    def test_opening_a_page_is_not_asked(self) -> None:
        name = self.begin('{"browser": "open", "url": "https://github.com", "free": false}', "Read.")
        self.settle(name)
        self.assertEqual((self.window.done, self.said(name)[-1][1]), (["open"], "Read."))
        self.assertEqual(step("click", item=1, free=True).free, False)  # Not for the member to decide.

    def alone(self) -> None:
        """Nothing is connected and no site is allowed: the way it is when the user has set up nothing."""
        self.patch(browser, "_now", None)
        self.patch(browser, "_Browser", lambda: self.window)
        self.patch(system, "browser", lambda: self.home / "browser.exe")
        settings.save(browser_sites=[])

    def test_the_member_asks_for_a_site_itself(self) -> None:
        self.alone()
        name = self.begin('{"browser": "open", "url": "www.github.com/a"}', '{"browser": "open", "url": "https://gist.github.com"}', "Read.")
        asked = self.asked_for(name)
        self.assertEqual((asked["kind"], asked["what"], asked["single"], self.window.done), ("connect", "github.com", True, []))
        self.assertIn("Anthropic", asked["why"])
        self.kitchen.permit(name, asked["id"], "allow")
        self.settle(name)
        self.assertEqual((self.window.done, self.said(name)[-1][1]), (["open", "open"], "Read."))  # The second one belongs to the same site.
        self.assertTrue(self.window.closed.is_set())
        self.assertEqual(settings.load()["browser_sites"], [])  # Only for this answer.
        self.assertEqual(browser.sites(), [])

    def test_a_refused_site_stays_closed(self) -> None:
        self.alone()
        name = self.begin('{"browser": "open", "url": "https://github.com"}', "Then not.")
        self.kitchen.permit(name, self.asked_for(name)["id"], "deny")
        self.settle(name)
        self.assertEqual((self.window.done, browser.connected()), ([], False))

    def test_another_site_is_asked_for_and_disconnecting_ends_it(self) -> None:
        name = self.begin('{"browser": "look"}', '{"browser": "open", "url": "https://example.org"}', '{"browser": "open", "url": "https://github.com"}', "End.")
        self.assertEqual(self.asked_for(name)["what"], "example.org")
        browser.disconnect()
        self.kitchen.permit(name, self.asked_for(name)["id"], "deny")
        self.settle(name)
        self.assertEqual((self.window.done, self.said(name)[-1][1]), (["look"], "End."))  # Not asked again after the user has ended it.

    def test_work_that_is_no_plan_is_done_at_once(self) -> None:
        self.alone()
        self.answers["opus"] = ['{"act": true}', '{"browser": "open", "url": "https://github.com"}', "Read it."]
        name = self.kitchen.send(None, "What is new on github.com?", mode="work", folder=str(self.project))
        self.kitchen.permit(name, self.asked_for(name)["id"], "allow")
        self.settle(name)
        self.assertEqual((self.window.done, self.said(name)[-1][1], self.chat(name).plan), (["open"], "Read it.", None))

    def test_disconnecting_refuses_the_open_question(self) -> None:
        name = self.begin('{"browser": "click", "item": 1}', "Then not.")
        self.asked_for(name)
        browser.disconnect()
        self.settle(name)
        self.assertEqual((self.window.done, self.said(name)[-1][1]), ([], "Then not."))

    def test_members_only_hear_of_it_while_it_is_connected(self) -> None:
        self.settle(self.begin("Hi"))
        self.assertIn('"browser"', self.asked[-1].text)
        self.assertFalse(self.window.closed.is_set())  # Nobody has used it.
        browser.disconnect()
        self.settle(self.begin("Hi"))
        self.assertNotIn('"browser"', self.asked[-1].text)


@unittest.skipUnless(real_browser, "needs a browser")
class RealWindow(Case):
    def setUp(self) -> None:
        super().setUp()

        class Site(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                self.send_response(302 if self.path == "/leave" else 200)
                if self.path == "/leave":
                    self.send_header("Location", "http://localhost:1/")
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(PAGE.encode() if self.path == "/" else b"<title>Two</title>Second")

            def log_message(self, *_) -> None:
                pass
        site = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=site.serve_forever, daemon=True).start()
        self.addCleanup(site.server_close)
        self.addCleanup(site.shutdown)
        self.address = f"http://127.0.0.1:{site.server_port}/"
        self.patch(system, "browser", lambda: real_browser)
        self.patch(system, "browser_profile", lambda: self.home / "profile")
        self.patch(browser, "_START", (*browser._START, "--headless=new"))
        settings.save(browser_sites=["127.0.0.1"])
        self.owner: list = []
        browser.connect()
        self.addCleanup(browser.disconnect)

    def take(self, kind: str, **more) -> tuple[bool, str]:
        one = step(kind, **more)
        return browser.do(one if kind == "look" else browser.prepare(one, self.project, self.owner), never, self.owner)

    def test_a_page(self) -> None:
        well, page = self.take("open", url=self.address)
        self.assertTrue(well, page)
        item = lambda text: next(int(line[1:line.index("]")]) for line in page.splitlines() if line.startswith("[") and text in line)  # noqa: E731
        for secret in ("HIDDEN-PASSWORD", "sk-abc", "token"):
            self.assertNotIn(secret, page)
        with self.assertRaises(Refused):
            self.take("type", item=item("Password"), text="x")
        typed = self.take("type", item=item('"Name"'), text="Ayşe")[1]
        self.assertIn("filled", typed)
        self.assertIn(tr_core("The field now contains exactly your text. Don't type it again."), typed)
        file = self.project / "list.txt"
        file.write_text("x")
        self.assertIn("list.txt", self.take("upload", item=item("] file"), path=str(file))[1])
        self.assertIn("Really?", self.take("click", item=item("Delete"))[1])
        shown = browser.prepare(step("click", item=item("Moody")), self.project, self.owner)
        self.assertTrue(shown.picture and shown.what.startswith("Moody"))
        self.assertTrue(browser.do(shown, never, self.owner)[0])
        self.assertFalse(browser.do(shown, never, self.owner)[0])  # It isn't the button any more that the user has seen.
        self.assertFalse(browser.do(step("look"), never, [])[0])  # Another answer.
        with self.assertRaises(Refused):
            self.take("click", item=item("Away"))
        self.assertFalse(self.take("open", url=self.address + "leave")[0])
        self.take("open", url=self.address)
        self.assertIn("Second", self.take("click", item=item("Second page"))[1])
        page = self.take("open", url=self.address)[1]
        free = lambda kind, on, **more: browser.prepare(step(kind, item=item(on), **more), self.project, self.owner)  # noqa: E731
        link = free("click", "Second page")
        self.assertEqual((link.kind, link.free, link.picture), ("open", True, ""))
        for text in ("Old one", "Vote", "Part", "Delete", "Moody"):
            shown = free("click", text)
            self.assertTrue(shown.kind == "click" and not shown.free and shown.picture, text)
        self.assertFalse(free("type", '"Name"', text="x").free)
        self.assertFalse(browser.prepare(step("open", url=self.address + "account/%64elete"), self.project, self.owner).free)
        search = free("type", '"Find"', text="cake", enter=True)
        self.assertTrue(search.free)
        self.assertIn("Second", browser.do(search, never, self.owner)[1])
        browser.finish([])
        self.assertTrue(browser.connected())
        browser.finish(self.owner)
        self.assertFalse(browser.connected())
