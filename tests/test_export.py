"""Chats as files."""
from __future__ import annotations

import io
import json
import unittest
import zipfile
from html.parser import HTMLParser

from restaurant.chats import exporting
from restaurant.chats.markdown import to_html
from restaurant.chats.store import KITCHEN, USER, Chat, Message
from restaurant.errors import Refused

from .support import JPEG, Case


class Markdown(unittest.TestCase):
    def check(self, text: str, page: str) -> None:
        self.assertEqual(to_html(text), page)

    def test_blocks(self):
        self.check("# Title\ntext\nmore\n\n---\n> quoted\n> **twice**", "<h2>Title</h2><p>text<br>more</p><hr><blockquote><p>quoted<br><strong>twice</strong></p></blockquote>")
        self.check("a | b\n--- | ---\n1 | `x|y`", "<table><thead><tr><th>a</th><th>b</th></tr></thead><tbody><tr><td>1</td><td>`x</td><td>y`</td></tr></tbody></table>")
        self.check("```python\nif a < b:\n    pass\n```\nafter", "<pre><code>if a &lt; b:\n    pass</code></pre><p>after</p>")
        self.check("```\nnever closed", "<pre><code>never closed</code></pre>")

    def test_lists(self):
        self.check("- a\n- b\n  - c\n\n- d", "<ul><li>a</li><li>b<ul><li>c</li></ul></li><li>d</li></ul>")
        self.check("- a\n1. b\n2. c", "<ul><li>a</li></ul><ol><li>b</li><li>c</li></ol>")
        self.check("3. a\n\n   ```\n   x\n   ```", '<ol start="3"><li>a<pre><code>x</code></pre></li></ol>')

    def test_inside_a_line(self):
        self.check("**a** *b* ~~c~~ `d*e*`", "<p><strong>a</strong> <em>b</em> <del>c</del> <code>d*e*</code></p>")
        self.check("snake_case_name 2*3*4 a__b__c", "<p>snake_case_name 2*3*4 a__b__c</p>")
        self.check("[x](https://a.example/?a=1&b=2) and https://b.example/c.", '<p><a href="https://a.example/?a=1&amp;b=2">x</a> and <a href="https://b.example/c">https://b.example/c</a>.</p>')

    def test_nothing_in_a_chat_becomes_part_of_the_page(self):
        for text in ("<script>alert(1)</script>", "[x](javascript:alert(1))", "`<img src=x onerror=alert(1)>`", '[x](https://a.example/"onclick="alert(1))',
                     "# <b onclick=1>", "| <i> |\n|---|\n| <u> |", "\0" + "0\0"):
            tags = []

            class Reader(HTMLParser):
                def handle_starttag(self, tag, attributes):
                    tags.append((tag, [name for name, _ in attributes]))
            Reader().feed(to_html(text))
            self.assertLessEqual({tag for tag, _ in tags}, {"p", "a", "code", "h2", "table", "thead", "tbody", "tr", "th", "td"}, text)
            self.assertLessEqual({name for _, names in tags for name in names}, {"href"}, text)


class Export(Case):
    def setUp(self) -> None:
        super().setUp()
        self.chat = Chat('Pizza: "best" oven?', "C:/x", [
            Message(USER, "Hello, **how** hot?", 1_766_800_000, photos=["a.jpg"]), Message("Claude Opus", "450 °C\nroot password: Abc123!x", 1_766_800_060),
            Message(KITCHEN, "Stopped.")], 1_766_800_060)

    def test_as_text(self):
        text = exporting.render("1", self.chat, "md").decode()
        self.assertTrue(text.startswith('# Pizza: "best" oven?\n\n2025-12-2'), text)
        self.assertIn("## Claude Opus · ", text)
        self.assertIn("Hello, **how** hot?", text)
        self.assertNotIn("Abc123!x", text)  # Lines that look like a password are left out unless the user says otherwise.
        self.assertIn("Abc123!x", exporting.render("1", self.chat, "txt", hide=False).decode())

    def test_as_a_page(self):
        (self.home / "1").mkdir()
        (self.home / "1" / "a.jpg").write_bytes(JPEG)
        page = exporting.render("1", self.chat, "html", photos=self.home).decode()
        self.assertIn("<strong>how</strong>", page)
        self.assertIn('src="data:image/jpeg;base64,', page)
        self.assertNotIn("<img", exporting.render("1", self.chat, "html").decode())
        self.assertIn("default-src 'none'", page)

    def test_as_data(self):
        data = json.loads(exporting.render("1", self.chat, "json"))
        self.assertEqual((data["format"], data["title"], [message["by"] for message in data["messages"]]), (exporting.SIGN, self.chat.title, [USER, "Claude Opus", KITCHEN]))
        self.assertNotIn("C:/x", json.dumps(data))  # Folder names are nobody else's business.
        with self.assertRaises(Refused):
            exporting.render("1", self.chat, "exe")

    def test_many_in_one_file(self):
        others = [Chat(title, "x", [Message(USER, "a")], 0) for title in ("CON", "a/b\\c", "", "same", "Same", "ğüş 你好")]
        with zipfile.ZipFile(io.BytesIO(exporting.archive([("1", self.chat), *((str(n), one) for n, one in enumerate(others, 2))], "md"))) as archive:
            names = archive.namelist()
            self.assertIsNone(archive.testzip())
        self.assertEqual(len({name.lower() for name in names}), 7)
        self.assertTrue(any(name.endswith("Pizza best oven.md") for name in names), names)
        for name in names:
            self.assertNotRegex(name, r'[<>:"/\\|?*]')


if __name__ == "__main__":
    unittest.main()
