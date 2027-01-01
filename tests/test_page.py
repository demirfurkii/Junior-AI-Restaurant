"""The scripts and styles of the page, as far as they can be checked without a browser."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from restaurant import i18n, paths
from restaurant.server import pages

from .support import Case

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import texts  # noqa: E402

SCRIPTS = {path.relative_to(paths.WEB).as_posix(): path.read_text(encoding="utf-8") for path in sorted(paths.WEB.rglob("*.js"))}
STYLE = (paths.WEB / "app.css").read_text(encoding="utf-8")
NODE = shutil.which("node")
# What Safari 15.4, the oldest browser we support, doesn't know. The first two would keep the whole script from loading.
TOO_NEW = ("(?<=", "(?<!", "color-mix(", "@container", "@layer", "AbortSignal.timeout", "AbortSignal.any", ".toSorted(", ".toReversed(", ".toSpliced(",
           "Object.groupBy", "Promise.withResolvers", "showPopover", "Array.fromAsync")


def variables(block: str) -> dict[str, str]:
    return dict(re.findall(r"(--[\w-]+): ([^;]+);", block))


class Files(Case):
    def test_every_import_exists(self) -> None:
        exported = {name: set(re.findall(r"^export (?:async )?(?:function|const|let|class) (\w+)", code, re.M)) for name, code in SCRIPTS.items()}
        for name, code in SCRIPTS.items():
            for wanted, source in re.findall(r'^import \{([^}]+)\} from "\./([\w.]+)";', code, re.M):
                names = {one.split(" as ")[0].strip() for one in wanted.split(",")}
                self.assertEqual(names - exported.get(f"js/{source}", set()), set(), f"{name} imports from {source}")

    def test_nothing_is_too_new_for_an_older_phone(self) -> None:
        for name, code in {**SCRIPTS, "app.css": STYLE}.items():
            for wrong in TOO_NEW:
                self.assertNotIn(wrong, code, name)

    def test_no_script_or_style_inside_the_page(self) -> None:
        page = (paths.WEB / "index.html").read_text(encoding="utf-8")
        self.assertNotRegex(page, r"(?i)<style|\sstyle=|\son\w+=|<script(?![^>]*(src=|application/json))")
        for name, code in SCRIPTS.items():
            self.assertNotRegex(code, r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(|new Function", name)

    def test_every_text_reaches_the_page(self) -> None:
        """Only what stands in a script like this is sent, see pages.index()."""
        found, unclear = texts.in_scripts()
        self.assertEqual([place for place in unclear if not re.search(r"tr\((?:\w+|\w+\[\w+\])[,)]", place)], [])
        self.patch(i18n, "_words", {text: f"<{number}>" for number, text in enumerate(found)})
        page = pages.index().decode()
        sent = json.loads(re.search(r'id="words">(.+?)</script>', page, re.S)[1])
        self.assertEqual(set(found) - set(sent), set())
        self.assertNotIn("{{", page)
        self.assertNotIn("<0>", page)  # A translation can't end the element it stands in.

    @unittest.skipUnless(NODE, "Node.js is not installed")
    def test_the_scripts_are_valid(self) -> None:
        def check(name: str) -> str:
            return subprocess.run([NODE, "--check", str(paths.WEB / name)], capture_output=True, text=True, encoding="utf-8").stderr
        with ThreadPoolExecutor(6) as pool:
            for name, problem in zip(SCRIPTS, pool.map(check, SCRIPTS)):
                self.assertEqual(problem, "", name)


@unittest.skipUnless(NODE, "Node.js is not installed")
class Running(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        done = subprocess.run([NODE, str(Path(__file__).with_name("page.mjs")), str(paths.WEB / "js")], capture_output=True, text=True, encoding="utf-8", timeout=60)
        if done.returncode:
            raise AssertionError(done.stderr)
        cls.found = json.loads(done.stdout)

    def test_markdown(self) -> None:
        self.maxDiff = None
        self.assertEqual(self.found["markdown"], {
            "inline": "<p>Hello <strong>bold <em>and</em> italic</strong> <code>a &lt; b</code> and <a https://example.com/a_(b)>Docs<small> example.com</small></a> or "
                      "<a https://x.org/y>https://x.org/y</a>. End</p>",
            "lists": "<h3>Title</h3><p>text</p><ul><li>one</li><li>two<ul><li>deep</li></ul></li><li>three</li></ul><ol><li>first</li><li>second"
                     "<figure.code><figcaption><span>py</span><button></figcaption><pre><code><span.code-name>print</span>(<span.code-string>'x'</span>)  "
                     "<span.code-comment># hi</span></code></pre></figure></li><li>third</li></ol>",
            "table": "<div.table><table><thead><tr><th>a</th><th.end>b</th></tr></thead><tbody><tr><td>1</td><td.end><code>x | y</code></td></tr>"
                     "<tr><td>&lt;b>no&lt;/b></td><td.end>2</td></tr></tbody></table></div><p>after</p>",
            "quote": "<blockquote><p>quote <strong>x</strong></p><ul><li>item</li></ul></blockquote><hr></hr><p>snake_case_name and 2*3*4</p><ul><li>star</li><li>list</li></ul>",
            "unfinished": "<p>text:</p><figure.code><figcaption><span>js</span><button></figcaption><pre><code><span.code-word>const</span> a = "
                          "<span.code-string>'x'</span>; <span.code-comment>// c</span></code></pre></figure>",
            "tasks": "<ul><li.task><input>todo</li><li.task><input>done</li></ul><p>Total is 3. not a list<br></br>2024. year stays text</p>",
            "files": "<p><code>out/a.mp4</code> and <code>the code</code>, <code>c.wav</code></p>",
            "unsafe": "<p>&lt;script>alert(1)&lt;/script> [bad](javascript:alert(1)) &lt;img src=x onerror=alert(1)></p>"})

    def test_a_long_text_does_not_block_the_page(self) -> None:
        self.assertLess(self.found["milliseconds"], 3000)

    def test_every_theme_is_readable(self) -> None:
        self.assertEqual(self.found["unreadable"], [])

    def test_the_colors_before_the_script_runs(self) -> None:
        light, dark = STYLE.split("@media (prefers-color-scheme: dark)")[:2]
        self.assertEqual(variables(light), self.found["light"])
        self.assertEqual(variables(dark.partition("\n}")[0]), self.found["dark"])


if __name__ == "__main__":
    unittest.main()
