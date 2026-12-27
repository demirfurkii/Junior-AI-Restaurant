"""Taking over chats: every known format in a small invented example, then choosing, repeating and going on."""
import contextlib
import io
import json
import os
import sqlite3
import time
import unittest
import zipfile
from dataclasses import replace
from pathlib import Path
from unittest import mock

from restaurant import paths
from restaurant.chats import exporting
from restaurant.chats.importing import activity, exports, histories
from restaurant.chats.importing.desk import Imports
from restaurant.chats.importing.found import Found, seconds
from restaurant.chats.importing.webtext import markdown
from restaurant.chats.store import KITCHEN, USER, Chat, Chats, Message
from restaurant.errors import Refused
from tests.support import JPEG, Case

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 40


def packed(**files) -> bytes:
    """A zip file. Names are given with __ instead of / and _dot_ instead of a dot."""
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name.replace("__", "/").replace("_dot_", "."), content if isinstance(content, (bytes, str)) else json.dumps(content))
    return data.getvalue()


def gpt(role: str, *parts, when: float = 1_760_000_000, kind: str = "text", **more) -> dict:
    return {"author": {"role": role}, "create_time": when, "content": {"content_type": kind, "parts": list(parts)}, "metadata": {}, "recipient": "all", **more}


def tree(*messages, **about) -> dict:
    """ChatGPT's form of a chat without branches."""
    nodes = {str(n): {"id": str(n), "message": message, "parent": str(n - 1) if n else None, "children": [str(n + 1)] if n + 1 < len(messages) else []}
             for n, message in enumerate(messages)}
    return {"title": "Trip to Izmir", "create_time": 1_760_000_000.5, "update_time": 1_760_000_900, "conversation_id": "conv-1", "current_node": str(len(messages) - 1), "mapping": nodes, **about}


class Reading(Case):
    def read(self, data: bytes, name: str = "export.zip") -> list[Found]:
        """What the import finds in a file; the export stays open for the pictures."""
        path = self.home / "sent"
        path.write_bytes(data)
        self.export = exports.Export(path, name)
        self.addCleanup(self.export.close)
        return list(self.export.chats())

    def said(self, found: Found) -> list[tuple[str, str]]:
        return [(message.by, message.text) for message in found.messages]


class Services(Reading):
    def test_chatgpt(self):
        chat = tree(gpt("system", "", metadata={"is_visually_hidden_from_conversation": True}),
                    gpt("user", {"content_type": "image_asset_pointer", "asset_pointer": "sediment://file_000abc"}, "Where is this?", kind="multimodal_text",
                        metadata={"attachments": [{"id": "file_000abc", "name": "photo.png", "mime_type": "image/png"}, {"id": "file_x", "name": "plan.pdf", "mime_type": "application/pdf"}]}),
                    gpt("assistant", "secret thoughts", kind="thoughts"), gpt("assistant", "search(...)", recipient="web.run"),
                    gpt("assistant", "That is Kordon\ue200cite\ue202turn0search1\ue201.\n:::writing{variant=\"document\"}\nCome early.\n:::", when=1_760_000_100,
                        metadata={"content_references": [{"matched_text": "Kordon", "alt": "[Kordon](https://example.com)"}]}),
                    gpt("tool", {"content_type": "image_asset_pointer", "asset_pointer": "file-service://file-Made1"}, kind="multimodal_text"))
        chat["mapping"]["old"] = {"id": "old", "message": gpt("user", "An earlier version of the question"), "parent": "0", "children": []}
        found, = self.read(packed(conversations_dot_json=[chat], file_000abc_dot_dat=PNG, **{"dalle-generations__file-Made1-77_dot_webp": b"RIFF0000WEBP"}))
        self.assertEqual([("user", "Where is this?\n\n[plan.pdf]"), ("ChatGPT", "That is [Kordon](https://example.com).\nCome early.")], self.said(found))
        self.assertEqual({0: ["file_000abc"], 1: ["file-Made1"]}, found.pictures)
        self.assertEqual((PNG, b"RIFF0000WEBP", None), tuple(map(self.export.picture, ("file_000abc", "file-Made1", "file_missing"))))
        self.assertEqual(("ChatGPT", "conv-1", "Trip to Izmir", 1_760_000_000.5, 1_760_000_900), (found.app, found.id, found.title, found.begun, found.time))

    def test_chatgpt_in_several_parts(self):
        parts = {f"personal__conversations__conversations-00{n}_dot_json": [tree(gpt("user", f"Question {n}"), conversation_id=str(n), title=None)] for n in range(3)}
        self.assertEqual(["Question 0", "Question 1", "Question 2"], [found.title for found in self.read(packed(user_dot_json={"id": 1}, **parts))])

    def test_claude_packs_twice(self):
        chat = {"uuid": "u-1", "name": "", "created_at": "2026-02-03T10:00:00.123Z", "updated_at": "2026-02-03T10:05:00Z", "chat_messages": [
            {"sender": "human", "text": "", "content": [{"type": "text", "text": "Check this list"}], "created_at": "2026-02-03T10:00:00Z",
             "attachments": [{"file_name": "list.txt", "extracted_content": "one ``` two"}], "files": [{"file_name": "photo.jpg"}]},
            {"sender": "assistant", "text": "old form", "content": [{"type": "thinking", "text": "hm"}, {"type": "text", "text": "Fine."}, {"type": "tool_use"}]}]}
        found, = self.read(packed(manifest_dot_json={"files": 1}, conversations_dot_zip=packed(conversations_dot_json=[chat])))
        self.assertEqual([("user", "Check this list\n\n[list.txt]\n````\none ``` two\n````\n\n[photo.jpg]"), ("Claude", "Fine.")], self.said(found))
        self.assertTrue(found.title.startswith("Check this list"))
        self.assertAlmostEqual(seconds("2026-02-03T10:00:00.123Z"), found.begun)

    def test_grok(self):
        def row(sender, text, when, **more):
            return {"response": {"sender": sender, "message": text, "create_time": {"$date": {"$numberLong": str(when)}}, **more}}
        chat = {"conversation": {"id": "g1", "title": "News", "create_time": "2026-01-01T00:00:00Z", "modify_time": "2026-01-02T00:00:00Z"}, "responses": [
            row("ASSISTANT", 'See<grok:render card_id="c1" type="x">…</grok:render>. <xaiArtifact id="a">print(1)</xaiArtifact>', 1_767_225_700_000,
                card_attachments_json=['{"id": "c1", "url": "https://www.example.com/a/b"}', "broken"]),
            row("human", "What is new?", 1_767_225_700_000)]}
        found, = self.read(packed(**{"ttl__30d__prod-grok-backend_dot_json": {"conversations": [chat], "media_posts": []}}))
        self.assertEqual([("user", "What is new?"), ("Grok", "See [example.com](https://www.example.com/a/b). [artifact]\n```\nprint(1)\n```")], self.said(found))

    def test_perplexity(self):
        official = {"conversations": [{"context_uuid": "p1", "context_title": "Why is the sky blue? " * 20, "created_at": "2026-03-01T08:00:00Z", "entries": [
            {"query": "Why is the sky blue?", "answer": "Scattering[1][2].", "created_at": "2026-03-01T08:00:00Z"}, {"query": "And red?", "answer": "The same."}]}]}
        extension = {"metadata": {"thread_id": "t1", "thread_title": "Sky"}, "conversations": [{"query": "Why?", "answer": "Because[1].", "sources": [{"url": "https://sky.example/x"}]}]}
        found, = self.read(json.dumps(official).encode(), "conversations-20260301.json")
        self.assertEqual([("user", "Why is the sky blue?"), ("Perplexity", "Scattering."), ("user", "And red?"), ("Perplexity", "The same.")], self.said(found))
        self.assertLess(len(found.title), 130)
        found, = self.read(json.dumps(extension).encode(), "perplexity_sky.json")
        self.assertEqual(("Sky", "Because [sky.example](https://sky.example/x)."), (found.title, found.messages[1].text))

    def test_mistral(self):
        chat = [{"chatId": "m1", "role": "assistant", "content": "", "contentChunks": [{"type": "text", "text": "Bon"}, {"type": "tool_call"}, {"type": "text", "text": "jour"}], "createdAt": "2026-01-01T10:00:05Z"},
                {"chatId": "m1", "role": "user", "content": "Salut", "createdAt": "2026-01-01T10:00:00Z", "files": [{"type": "image", "name": "a.png"}]}]
        found, = self.read(packed(**{"chat-m1_dot_json": chat, "chat-m1-files__a_dot_png": PNG}))
        self.assertEqual([("user", "Salut"), ("Mistral", "Bonjour")], self.said(found))
        self.assertEqual(PNG, self.export.picture(found.pictures[0][0]))

    def test_deepseek(self):
        nodes = {"root": {"parent": None, "children": ["1"], "message": None},
                 "1": {"parent": "root", "children": ["2"], "message": {"inserted_at": "2026-01-01T10:00:00+08:00", "fragments": [{"type": "REQUEST", "content": "Hi"}]}},
                 "2": {"parent": "1", "children": [], "message": {"fragments": [{"type": "THINK", "content": "hm"}, {"type": "RESPONSE", "content": "Hello"}]}}}
        found, = self.read(packed(conversations_dot_json=[{"id": "d1", "title": "Greeting", "inserted_at": "2026-01-01T10:00:00+08:00", "mapping": nodes}]))
        self.assertEqual(("DeepSeek", [("user", "Hi"), ("DeepSeek", "Hello")]), (found.app, self.said(found)))
        self.assertEqual(seconds("2026-01-01T02:00:00Z"), found.begun)

    def test_gemini_as_data(self):
        def entry(question, clock, answer="<p>Eine <b>gute</b> Frage.</p>", header="Gemini-Apps"):
            return {"header": header, "title": question, "time": f"2026-05-01T{clock}:00.000Z", "safeHtmlItem": [{"html": answer}] if answer else []}
        entries = [entry("Eingegebener Prompt: Und morgen?", "10:20"), entry("Eingegebener Prompt: Wetter heute?", "10:00"), entry("Gemini-Apps verwendet", "09:59", ""),
                   entry("Eingegebener Prompt: Ein Rezept", "15:00"), entry("Gesucht: Schuhe", "15:01", header="Suche")]
        found = self.read(packed(**{"Takeout__Meine Aktivitaeten__Gemini-Apps__MeineAktivitaeten_dot_json": entries}))
        self.assertEqual([["Wetter heute?", "Und morgen?"], ["Ein Rezept"]], [[message.text for message in chat.messages if message.by == USER] for chat in found])
        self.assertEqual(("Gemini", "Eine **gute** Frage."), (found[0].messages[1].by, found[0].messages[1].text))

    def test_gemini_as_page(self):
        def cell(question, when, answer):
            return ('<div class="outer-cell mdl-cell"><div class="mdl-grid"><div class="header-cell"><p>Gemini Uygulamaları<br></p></div><div class="content-cell mdl-cell mdl-cell--6-col '
                    f'mdl-typography--body-1">{question}<br>{when}<br>{answer}</div><div class="content-cell mdl-cell mdl-cell--6-col mdl-typography--body-1 mdl-typography--text-right"></div></div></div>')
        page = "<html><body>" + cell("Prompted&nbsp;Kahve nasıl demlenir?<br>Kısa yaz &amp; açık", "4 Mar 2026 22:12:03 TSİ", "<p>Taze çekin.</p><ul><li>92 derece</li><li>3 dakika</li></ul>") + "</body></html>"
        found, = self.read(page.encode(), "MyActivity.html")
        self.assertEqual([("user", "Kahve nasıl demlenir?\nKısa yaz & açık"), ("Gemini", "Taze çekin.\n\n- 92 derece\n- 3 dakika")], self.said(found))
        self.assertEqual("2026-03-04 22:12", time.strftime("%Y-%m-%d %H:%M", time.localtime(found.time)))

    def test_dates_in_many_languages(self):
        for text in ("Mar 4, 2026, 10:12:03 PM UTC", "04.03.2026, 22:12:03 MEZ", "2026/03/04 22:12:03 JST", "2026年3月4日 22:12:03", "2026. 3. 4. 오후 10:12:03", "4 thg 3, 2026, 22:12:03",
                     "4 мар. 2026 г., 22:12:03 MSK", "4 मार्च 2026, 10:12:03 pm IST", "٤ مارس ٢٠٢٦، ١٠:١٢:٠٣ م"):
            with self.subTest(text):
                self.assertEqual("2026-03-04 22:12:03", time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(activity.date(text))))
        self.assertEqual((0, 0), (activity.date("We meet at 12:30"), activity.date("Mar 44, 2026, 10:12")))

    def test_ai_studio_has_no_ending(self):
        chat = {"runSettings": {"model": "models/gemini-3-pro"}, "chunkedPrompt": {"chunks": [{"role": "user", "text": "Hi"}, {"role": "model", "text": "hm", "isThought": True}, {"role": "model", "text": "Hello"}]}}
        found, = self.read(json.dumps(chat).encode(), "My first prompt")
        self.assertEqual(("My first prompt", [("user", "Hi"), ("Gemini", "Hello")]), (found.title, self.said(found)))

    def test_copilot_table(self):
        table = '\ufeffConversation,Time,Author,Message\n"Soup",2026-01-01T10:01:00Z,AI,"Boil, then ""stir"""\n"Soup",2026-01-01T10:00:00Z,Human,How?\nTea,2026-01-02T10:00:00Z,Human,Tea?\n'
        found = {chat.title: self.said(chat) for chat in self.read(table.encode(), "copilot-activity-history.csv")}
        self.assertEqual({"Soup": [("user", "How?"), ("Copilot", 'Boil, then "stir"')], "Tea": [("user", "Tea?")]}, found)

    def test_open_webui(self):
        messages = {"a": {"id": "a", "parentId": None, "role": "user", "content": "Hi", "timestamp": 1_760_000_000},
                    "b": {"id": "b", "parentId": "a", "role": "assistant", "content": '<details type="reasoning" done="true">hm</details>Hello', "modelName": "Qwen"},
                    "c": {"id": "c", "parentId": "a", "role": "assistant", "content": "Another try"}}
        found, = self.read(json.dumps([{"id": "w1", "title": "Hey", "chat": {"history": {"messages": messages, "currentId": "b"}}, "created_at": 1_760_000_000}]).encode(), "chat-export.json")
        self.assertEqual([("user", "Hi"), ("Qwen", "Hello")], self.said(found))

    def test_programs_nobody_knows(self):
        nested = {"data": {"chats": [{"id": "x1", "chatTitle": "First", "messages": [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": [{"type": "text", "text": "Hello"}], "model": "llama"}]},
                                     {"id": "x2", "chatTitle": "Second", "messages": [{"isCreatedByUser": True, "text": "One"}, {"isCreatedByUser": False, "text": "Two"}]}]}}
        found = self.read(json.dumps(nested).encode(), "something.json")
        self.assertEqual([("x1", "First", [("user", "Hi"), ("llama", "Hello")]), ("x2", "Second", [("user", "One"), ("AI", "Two")])], [(chat.id, chat.title, self.said(chat)) for chat in found])
        self.assertEqual([], self.read(json.dumps({"settings": [{"name": "user", "value": "x"}, {"name": "color", "value": "y"}]}).encode(), "settings.json"))

    def test_text_with_speakers(self):
        for text in ("# Soup\n\n**You:** How long?\n\n**ChatGPT:** Ten minutes.\n\n```yaml\nuser: root\n```\nDone.", "You said:\nHow long?\nChatGPT said:\nTen minutes.\n\n```yaml\nuser: root\n```\nDone.",
                     "## User\n\nHow long?\n\n## ChatGPT · 2026-01-01 10:00\n\nTen minutes.\n\n```yaml\nuser: root\n```\nDone."):
            with self.subTest(text[:12]):
                found, = self.read(text.encode(), "soup.md")
                self.assertEqual([("user", "How long?"), ("ChatGPT", "Ten minutes.\n\n```yaml\nuser: root\n```\nDone.")], self.said(found))
                self.assertEqual(("ChatGPT", "Soup" if text.startswith("# ") else "soup"), (found.app, found.title))

    def test_text_without_speakers(self):
        found, = self.read(b"Buy milk.\nCall the plumber.", "pasted.txt")
        self.assertEqual([("user", "Buy milk.\nCall the plumber.")], self.said(found))
        self.assertEqual([], self.read(packed(readme_dot_txt="Nothing here."), "notes.zip"))

    def test_our_own_export(self):
        chat = Chat("Menu", "x", [Message(USER, "Photo?", 1_760_000_000, photos=["0123456789abcdef.jpg"]), Message("Opus 5.6", "**Yes**", 1_760_000_100), Message(KITCHEN, "Done.")], 1_760_000_200)
        (self.home / "20251009-chat").mkdir()
        (self.home / "20251009-chat" / "0123456789abcdef.jpg").write_bytes(JPEG)
        found, = self.read(exporting.render("20251009-chat", chat, "json", photos=self.home), "Menu.json")
        self.assertEqual(("20251009-chat", "Menu", [("user", "Photo?"), ("Opus 5.6", "**Yes**"), ("kitchen", "Done.")]), (found.id, found.title, self.said(found)))
        self.assertEqual(JPEG, self.export.picture(found.pictures[0][0]))
        found, = self.read(exporting.archive([("20251009-chat", chat)], "md"), "chats.zip")
        self.assertEqual([("user", "Photo?"), ("Opus 5.6", "**Yes**"), ("kitchen", "Done.")], [(by, text.split("\n")[-1]) for by, text in self.said(found)])

    def test_a_list_bigger_than_one_read(self):
        chats = [tree(gpt("user", f"Question {n} " + "ö" * (n * 40)), conversation_id=str(n)) for n in range(30)]
        with mock.patch.object(exports, "_BLOCK", 97):
            self.assertEqual([str(n) for n in range(30)], [found.id for found in self.read(json.dumps(chats, indent=1).encode(), "conversations.json")])

    def test_what_is_broken_does_not_cost_the_rest(self):
        good, half = tree(gpt("user", "Hi \ud83d there\0")), json.dumps([tree(gpt("user", "Complete")), tree(gpt("user", "Cut off"))])[:-60]
        found, = self.read(packed(conversations_dot_json=[good, {"mapping": {"a": 5}}]))
        self.assertEqual("Hi \ufffd there", found.messages[0].text)
        self.assertTrue(self.export.damaged)
        self.assertEqual(["Complete"], [chat.messages[0].text for chat in self.read(half.encode(), "conversations.json")])
        self.assertTrue(self.export.damaged)
        whole = packed(conversations_dot_json=[good])
        for broken in (whole[:-30], whole[:-30] + b"PK\x05\x06" + b"\xff" * 18):
            with self.assertRaises(Refused):
                self.read(broken, "x.zip")
        with zipfile.ZipFile(both := io.BytesIO(), "w") as archive:
            archive.writestr("one.zip", whole[:-30])
            archive.writestr("two.zip", whole)
        self.assertEqual(1, len(self.read(both.getvalue())))
        self.assertTrue(self.export.damaged)

    def test_web_text(self):
        page = "<h2>Plan</h2><p>First <a href='https://a.example'>here</a>,<br>then <code>x &lt; 1</code>.</p><pre><code>if x:\n    y  = 2\n</code></pre><ol><li>One</li><li>Two<ul><li>Inner</li></ul></li></ol><script>no()</script>"
        self.assertEqual("## Plan\n\nFirst [here](https://a.example),\nthen `x < 1`.\n\n```\nif x:\n    y  = 2\n\n```\n\n1. One\n2. Two\n  - Inner", markdown(page))


class Programs(Case):
    """The histories on a computer, in an invented home folder."""

    def setUp(self):
        super().setUp()
        self.root = self.home / "user"
        self.config = self.root / "config"
        for patch in (mock.patch.object(Path, "home", return_value=self.root), mock.patch.object(histories.system, "find_program", return_value=None),
                      mock.patch.dict(os.environ, {"APPDATA": str(self.config), "LOCALAPPDATA": str(self.root / "local"), "XDG_CONFIG_HOME": str(self.config), "XDG_DATA_HOME": str(self.root / ".local/share")})):
            patch.start()
            self.addCleanup(patch.stop)

    def put(self, name: str, *lines) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(json.dumps(line, separators=(",", ":")) for line in lines), encoding="utf-8")  # Compact, as programs do it.
        return path

    def database(self, name: str, script: str, **rows) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.closing(sqlite3.connect(path)) as database:
            database.executescript(script)
            for table, entries in rows.items():
                for entry in entries:
                    database.execute(f"INSERT INTO {table} VALUES ({','.join('?' * len(entry))})", [json.dumps(value) if isinstance(value, (dict, list)) else value for value in entry])
            database.commit()

    def only(self, program: str, app: str = "") -> list[tuple[str, str]]:
        """The one chat of a program, read completely."""
        found, = histories.chats(program)
        if found.later:
            whole = replace(found, messages=[], later=None)
            with contextlib.ExitStack() as held:
                found.later(whole, held)
            found = whole
        self.found = found
        self.assertEqual(app or program, found.app)
        return [(message.by, message.text) for message in found.messages]

    def test_nothing_here(self):
        self.assertEqual([], histories.names())
        self.assertEqual([], list(histories.chats("Cursor")))

    def test_claude_code(self):
        def entry(kind, content, **more):
            return {"parentUuid": None, "type": kind, "message": {"role": kind, "content": content}, "timestamp": "2026-02-01T10:00:00.000Z", "cwd": str(self.home / "project"), **more}
        self.put(".claude/projects/C--x/s1.jsonl", entry("user", "caveat", isMeta=True),
                 entry("user", "<command-message>review</command-message>\n<command-name>/review</command-name>\n<command-args>main.py</command-args>"),
                 entry("assistant", [{"type": "thinking", "thinking": "hm"}, {"type": "text", "text": "Looking."}, {"type": "tool_use", "name": "Read"}]),
                 entry("user", [{"type": "tool_result", "content": "file"}]), entry("assistant", [{"type": "text", "text": "All good."}]),
                 entry("user", "side", isSidechain=True), entry("user", "[Request interrupted by user]"), entry("user", "Thanks<system-reminder>x</system-reminder>"),
                 {"type": "ai-title", "aiTitle": "Review of main"})
        self.put(".claude/projects/C--x/own.jsonl", {**entry("user", "A request of the kitchen"), "cwd": str(paths.WORK / "20260101-000000-abcd")})
        self.assertEqual([("user", "/review main.py"), ("Claude Code", "Looking.\n\nAll good."), ("user", "Thanks")], self.only("Claude Code"))
        self.assertEqual(("Review of main", str(self.home / "project")), (self.found.title, self.found.folder))

    def test_gemini_cli(self):
        self.put(".gemini/tmp/p/chats/session-1.jsonl", {"sessionId": "g1", "startTime": "2026-01-01T10:00:00Z"}, {"id": "1", "type": "user", "content": [{"text": "Hi"}], "timestamp": "2026-01-01T10:00:00Z"},
                 {"id": "2", "type": "gemini", "content": "Hel"}, {"id": "2", "type": "gemini", "content": "Hello"}, {"id": "3", "type": "user", "content": "Oops"}, {"$rewindTo": "3"}, {"$set": {"summary": "Greeting"}})
        self.assertEqual([("user", "Hi"), ("Gemini CLI", "Hello")], self.only("Gemini CLI"))
        self.assertEqual("Greeting", self.found.title)

    def test_vs_code(self):
        request = {"message": {"text": "Fix it"}, "timestamp": 1_760_000_000_000, "response": [{"value": "Changed "}]}
        self.put("config/Code/User/workspaceStorage/w/chatSessions/a.jsonl", {"kind": 0, "v": {"sessionId": "c1", "creationDate": 1_760_000_000_000, "requests": []}}, {"kind": 2, "k": ["requests"], "v": [request]},
                 {"kind": 2, "k": ["requests", 0, "response"], "v": [{"kind": "inlineReference", "inlineReference": {"path": "/src/app.py"}}, {"kind": "toolInvocationSerialized"}, {"value": " for you."}]},
                 {"kind": 1, "k": ["customTitle"], "v": "Repair"})
        self.assertEqual([("user", "Fix it"), ("GitHub Copilot", "Changed `app.py` for you.")], self.only("GitHub Copilot"))
        self.assertEqual(("Repair", 1_760_000_000), (self.found.title, self.found.begun))

    def test_cline_and_its_relatives(self):
        messages = [{"ts": 1_760_000_000_000, "type": "say", "say": "text", "text": "Write a test"}, {"ts": 1, "type": "say", "say": "api_req_started", "text": "{}"},
                    {"ts": 1_760_000_001_000, "type": "say", "say": "text", "text": "Working"}, {"ts": 2, "type": "say", "say": "text", "text": "Work", "partial": True},
                    {"ts": 1_760_000_002_000, "type": "ask", "ask": "followup", "text": '{"question": "Which one?"}'}, {"ts": 1_760_000_003_000, "type": "say", "say": "user_feedback", "text": "The first"}]
        for name, folder in (("Cline", "saoudrizwan.claude-dev"), ("Roo Code", "rooveterinaryinc.roo-cline"), ("Kilo Code", "kilocode.kilo-code")):
            self.put(f"config/Cursor/User/globalStorage/{folder}/tasks/17/ui_messages.json", messages)
            self.assertEqual([("user", "Write a test"), (name, "Working\n\nWhich one?"), ("user", "The first")], self.only(name))

    def test_continue_lm_studio_and_jan(self):
        self.put(".continue/sessions/s.json", {"sessionId": "s", "title": "T", "history": [{"message": {"role": "user", "content": [{"type": "text", "text": "Hi"}]}}, {"message": {"role": "assistant", "content": "Hello"}}]})
        self.put(".continue/sessions/sessions.json", [{"sessionId": "s"}])
        self.assertEqual([("user", "Hi"), ("Continue", "Hello")], self.only("Continue"))
        answer = {"role": "assistant", "senderInfo": {"senderName": "qwen3"}, "steps": [{"type": "contentBlock", "style": {"type": "thinking"}, "content": [{"type": "text", "text": "hm"}]},
                                                                                         {"type": "contentBlock", "content": [{"type": "text", "text": "Hello"}]}]}
        self.put(".lmstudio/conversations/f/17.conversation.json", {"name": "L", "createdAt": 1_760_000_000_000, "messages": [
            {"versions": [{"role": "user", "content": [{"type": "text", "text": "Old"}]}, {"role": "user", "content": [{"type": "text", "text": "Hi"}]}], "currentlySelected": 1}, {"versions": [answer], "currentlySelected": 0}]})
        self.assertEqual([("user", "Hi"), ("qwen3", "Hello")], self.only("LM Studio"))
        self.put("config/Jan/data/threads/t/thread.json", {"id": "t", "title": "J", "created": 1_760_000_000})
        self.put("config/Jan/data/threads/t/messages.jsonl", {"role": "user", "content": [{"type": "text", "text": {"value": "Hi"}}]}, {"role": "assistant", "content": [{"type": "text", "text": {"value": "Hello"}}]})
        self.assertEqual([("user", "Hi"), ("Jan", "Hello")], self.only("Jan"))

    def test_databases(self):
        self.database(".local/share/opencode/opencode.db", "CREATE TABLE session(id, title, directory, time_created, time_updated, parent_id); CREATE TABLE message(id, session_id, time_created, data); CREATE TABLE part(id, message_id, session_id, data)",
                      session=[("s", "O", "/p", 1_760_000_000_000, 1_760_000_001_000, None), ("child", "x", "/p", 1, 1, "s")], message=[("m1", "s", 1, {"role": "user"}), ("m2", "s", 2, {"role": "assistant"})],
                      part=[("p1", "m1", "s", {"type": "text", "text": "Hi"}), ("p2", "m2", "s", {"type": "tool"}), ("p3", "m2", "s", {"type": "text", "text": "Hello"})])
        self.assertEqual([("user", "Hi"), ("OpenCode", "Hello")], self.only("OpenCode"))
        self.database("config/Cursor/User/globalStorage/state.vscdb", "CREATE TABLE cursorDiskKV(key TEXT UNIQUE, value BLOB)", cursorDiskKV=[
            ("composerData:c", {"name": "C", "createdAt": 1_760_000_000_000, "fullConversationHeadersOnly": [{"bubbleId": "b1"}, {"bubbleId": "b2"}]}), ("composerData:none", {"name": "Empty"}),
            ("bubbleId:c:b2", {"type": 2, "text": "Hello"}), ("bubbleId:c:b1", {"type": 1, "text": "Hi"}), ("bubbleId:cc:b1", {"type": 1, "text": "Somewhere else"})])
        self.assertEqual([("user", "Hi"), ("Cursor", "Hello")], self.only("Cursor"))
        self.database(".local/share/goose/sessions/sessions.db", "CREATE TABLE sessions(id, name, session_type, working_dir, created_at, updated_at); CREATE TABLE messages(id, session_id, role, content_json, created_timestamp)",
                      sessions=[("g", "G", "user", "/p", "2026-01-01 10:00:00", "2026-01-01 10:01:00"), ("h", "H", "hidden", "/p", "", "")],
                      messages=[(1, "g", "user", [{"type": "text", "text": "Hi"}], 1_760_000_000), (2, "g", "assistant", [{"type": "toolRequest"}, {"type": "text", "text": "Hello"}], 1_760_000_001)])
        self.assertEqual([("user", "Hi"), ("Goose", "Hello")], self.only("Goose"))
        self.database("local/Ollama/db.sqlite" if os.name == "nt" else ".ollama/db.sqlite", "CREATE TABLE chats(id, title, created_at); CREATE TABLE messages(id, chat_id, role, content, model_name, created_at)",
                      chats=[("o", "", "2026-01-01 10:00:00")], messages=[(1, "o", "user", "Hi", None, "2026-01-01 10:00:00"), (2, "o", "assistant", "Hello", "gemma", "2026-01-01 10:00:05")])
        self.assertEqual([("user", "Hi"), ("gemma", "Hello")], self.only("Ollama"))

    def test_antigravity(self):
        self.put(".gemini/antigravity/brain/a/.system_generated/logs/transcript_full.jsonl",
                 {"type": "USER_INPUT", "content": "<USER_REQUEST>\nHi\n</USER_REQUEST>\n<ADDITIONAL_METADATA>time</ADDITIONAL_METADATA>", "created_at": "2026-01-01T10:00:00Z"},
                 {"type": "SYSTEM_MESSAGE", "content": "x"}, {"type": "PLANNER_RESPONSE", "content": "Hello", "created_at": "2026-01-01T10:00:09Z"})
        folder = (self.home / "my project").as_uri()
        self.database(".gemini/antigravity/conversation_summaries.db", "CREATE TABLE conversation_summaries(conversation_id, title, last_modified_time, workspace_uris, parent_conversation_id)",
                      conversation_summaries=[("a", "A", "2026-01-01 10:00:09", [folder], ""), ("gone", "B", "", [], ""), ("b", "C", "", [(paths.WORK / "x").as_uri()], "")])
        self.assertEqual([("user", "Hi"), ("Antigravity", "Hello")], self.only("Antigravity"))
        self.assertEqual(self.home / "my project", Path(self.found.folder))

    def test_codex_is_asked_itself(self):
        threads = [{"id": "t1", "name": "", "preview": "Hi", "createdAt": 1_760_000_000, "updatedAt": 1_760_000_100, "cwd": "/p"}, {"id": "t2", "ephemeral": True}]
        items = [{"type": "userMessage", "content": [{"type": "text", "text": "Hi"}]}, {"type": "agentMessage", "text": "Let me see", "phase": "commentary"},
                 {"type": "commandExecution"}, {"type": "agentMessage", "text": "Hello", "phase": "final_answer"}]
        asked = []

        def call(method, parameters):
            asked.append(method)
            if method == "thread/read":
                return {"thread": {"turns": [{"startedAt": 1_760_000_000, "items": items}, {"items": [items[0], items[1]]}]}}
            return {"data": [] if parameters["archived"] or "cursor" in parameters else threads, "nextCursor": None if parameters["archived"] or "cursor" in parameters else "more"}
        self.put(".codex/sessions/2026/01/01/rollout.jsonl.zst", {})
        with mock.patch.object(histories.system, "find_program", return_value=Path("codex")), mock.patch.object(histories.programs, "path_of", return_value=Path("codex")), \
                mock.patch.object(histories.openai, "app_server", side_effect=lambda *_: contextlib.nullcontext(call)):
            self.assertEqual([("user", "Hi"), ("Codex", "Hello"), ("user", "Hi"), ("Codex", "Let me see")], self.only("Codex"))
        self.assertEqual(["thread/list"] * 3 + ["thread/read"], asked)


class Choosing(Case):
    def setUp(self):
        super().setUp()
        self.chats = Chats()
        self.imports = Imports(self.chats)
        self.addCleanup(self.imports.close)

    def send(self, data: bytes, name: str = "export.zip") -> dict:
        return self.imports.open(io.BytesIO(data), len(data), name)

    def chat(self, *texts, when: float = 1_760_000_000) -> dict:
        return tree(*(gpt("assistant" if n % 2 else "user", text, when=when + n) for n, text in enumerate(texts)), update_time=when + len(texts))

    def test_only_what_was_chosen_comes_in(self):
        data = packed(conversations_dot_json=[self.chat("Older"), {**self.chat("Newer", when=1_770_000_000), "conversation_id": "conv-2"}])
        shown = self.send(data)
        self.assertEqual([("Trip to Izmir", 1_770_000_001, ""), ("Trip to Izmir", 1_760_000_001, "")], [(chat["title"], chat["time"], chat["here"]) for chat in shown["chats"]])
        self.assertEqual(0, len(list(self.chats)))
        self.assertEqual({"added": 1, "continued": 0, "kept": 0}, self.imports.take(shown["token"], [1]))
        (name, chat), = self.chats
        self.assertEqual((["Older"], 1_760_000_001, str(paths.WORK / name)), ([message.text for message in chat.messages], chat.time, chat.folder))
        self.assertEqual("20251009-085320-", name[:16])
        self.assertEqual({"app": "ChatGPT", "id": "conv-1", "time": 1_760_000_001}, Chats().get(name).source)
        self.imports.drop(shown["token"])
        self.assertEqual([], list((paths.DATA / "imports").iterdir()))
        with self.assertRaises(Refused):
            self.imports.take(shown["token"], [0])

    def test_a_second_time_only_adds_what_is_new(self):
        def again(*texts):
            shown = self.send(packed(conversations_dot_json=[self.chat(*texts)]))
            return shown["chats"][0]["here"], self.imports.take(shown["token"], [0])
        again("One", "Two")
        self.assertEqual(("same", {"added": 0, "continued": 0, "kept": 1}), again("One", "Two"))
        self.assertEqual(("newer", {"added": 0, "continued": 1, "kept": 0}), again("One", "Two and more", "Three", "Four"))
        (name, chat), = self.chats
        self.assertEqual(["One", "Two and more", "Three", "Four"], [message.text for message in chat.messages])
        self.chats.say(name, USER, "Carried on here")
        self.assertEqual({"added": 0, "continued": 0, "kept": 1}, again("One", "Two and more", "Three", "Four", "Five", "Six", "Seven")[1])
        self.assertEqual("Carried on here", self.chats.get(name).messages[-1].text)

    def test_pictures_come_along(self):
        message = gpt("user", {"asset_pointer": "sediment://file_01"}, {"asset_pointer": "sediment://file_02"}, {"asset_pointer": "sediment://file_03"}, kind="multimodal_text")
        shown = self.send(packed(conversations_dot_json=[tree(message)], file_01_dot_dat=PNG, file_02_dot_dat=b"<svg onload=x>"))
        self.imports.take(shown["token"], [0])
        (name, chat), = self.chats
        photo, = chat.messages[0].photos
        self.assertRegex(photo, r"^[0-9a-f]{16}\.png$")
        self.assertEqual(PNG, (paths.CHATS / name / photo).read_bytes())

    def test_a_chat_that_only_had_lost_pictures(self):
        shown = self.send(packed(conversations_dot_json=[tree(gpt("user", {"asset_pointer": "sediment://file_09"}, kind="multimodal_text"))]))
        self.imports.take(shown["token"], [0])
        self.assertIn("1", next(iter(self.chats))[1].messages[0].text)

    def test_the_folder_is_the_users_decision(self):
        project = self.project
        found = [Found("Claude Code", str(n), "T", 1_760_000_000, 1_760_000_000, str(folder), [Message(USER, "Hi")]) for n, folder in enumerate((project, self.home / "gone", self.home.anchor))]
        with mock.patch.object(histories, "chats", return_value=iter(found)):
            token = self.imports.look("Claude Code")["token"]
        self.imports.take(token, [0, 1, 2], keep_folders=True)
        self.assertEqual([str(project), *[str(paths.WORK / one.name()) for one in found[1:]]], [next(chat.folder for _, chat in self.chats if chat.source["id"] == str(n)) for n in range(3)])

    def test_our_own_chat_is_recognized(self):
        self.chats.add("20260101-100000-abcd", Chat("Menu", "x", [Message(USER, "Hi", 5)], 5))
        shown = self.send(exporting.render("20260101-100000-abcd", self.chats.get("20260101-100000-abcd"), "json"), "Menu.json")
        self.assertEqual("same", shown["chats"][0]["here"])

    def test_nothing_useful(self):
        for data, name in ((b"\x00\x01\x02", "x.bin"), (packed(a_dot_json={"a": 1}), "a.zip"), (b"[]", "empty.json")):
            with self.subTest(name), self.assertRaises(Refused):
                self.send(data, name)
        with self.assertRaises(ConnectionError):
            self.imports.open(io.BytesIO(b"half"), 100, "x.json")
        self.assertEqual([], list((paths.DATA / "imports").iterdir()))


if __name__ == "__main__":
    unittest.main()
