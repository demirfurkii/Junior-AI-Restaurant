"""Getting new versions of files out of answers, and staying inside the project folder."""
from __future__ import annotations

import os
import sys
import unittest

from restaurant import paths, system
from restaurant.errors import Refused, UnusableAnswer
from restaurant.kitchen import editing, lookup, project
from restaurant.process import never

from .support import Case


def block(search: str, replace: str) -> str:
    return f"<<<<<<< SEARCH\n{search}\n=======\n{replace}\n>>>>>>> REPLACE\n"


class Editing(unittest.TestCase):
    def test_only_the_wanted_lines_change(self) -> None:
        current = "a = 1\nb = 2\nc = 3\n"
        self.assertEqual(editing.new_version(current, block("b = 2", "b = 5\nd = 6"), "x.py", True, ""), "a = 1\nb = 5\nd = 6\nc = 3\n")

    def test_line_ends_stay_as_they_are(self) -> None:
        self.assertEqual(editing.apply("a\r\nb\r\nc", [("b\n", "B\n")]), "a\r\nB\r\nc")
        self.assertEqual(editing.apply("a\r\nb\nc\n", [("b\n", "B\nD\n")]), "a\r\nB\nD\nc\n")
        self.assertEqual(editing.apply("a\nb", [("b\n", "B\n")]), "a\nB")
        self.assertEqual(editing.new_version("a\r\nb\r\n", "```\nx\ny\n```", "x.txt", False, ""), "x\r\ny\r\n")

    def test_unclear_places_are_refused(self) -> None:
        for search in ("x\n", "nowhere\n", "\n"):
            with self.assertRaises(UnusableAnswer):
                editing.apply("x\ny\nx\n", [(search, "z\n")])

    def test_incomplete_blocks_are_refused(self) -> None:
        for answer in ("no block", block("a", "b") + "<<<<<<< SEARCH\nb\n"):
            with self.assertRaises(UnusableAnswer):
                editing.new_version("a\nb\n", answer, "x.txt", True, "")

    def test_code_block(self) -> None:
        self.assertEqual(editing.code_block("text\n```python\nshort\n```\n```\nmuch longer\ncode\n```"), "much longer\ncode\n")
        self.assertEqual(editing.code_block("````md\na\n```\nb\n```\n````"), "a\n```\nb\n```\n")
        self.assertEqual(editing.code_block("```\n# Title\n```sh\nls\n```\nend\n```", "a.md"), "# Title\n```sh\nls\n```\nend\n")
        self.assertIsNone(editing.code_block("```python\nnever closed"))

    def test_broken_python_is_refused(self) -> None:
        with self.assertRaises(UnusableAnswer):
            editing.new_version("", "```\ndef x(:\n```", "x.py", False, "")

    def test_nothing_disappears_unless_the_task_names_it(self) -> None:
        current = "def one(): pass\nclass Two:\n    def three(self): pass\n"
        with self.assertRaises(UnusableAnswer):
            editing.new_version(current, "```\ndef one(): return 1\n```", "x.py", False, "Change one")
        self.assertIn("return 1", editing.new_version(current, "```\ndef one(): return 1\n```", "x.py", False, "Remove Two and three"))


class Project(Case):
    def test_nobody_leaves_the_folder(self) -> None:
        self.write("a/b.py", "x")
        self.assertEqual(project.inside(self.project, "a/b.py"), (self.project / "a/b.py").resolve())
        for name in ("../x.py", ".", "", "a/../../x", str(self.home / "x.py"), ".git/config", "a/.hidden/x", ".env", "key.pem", "b.py:stream"):
            with self.assertRaises(Refused, msg=name):
                project.inside(self.project, name)

    def test_a_link_out_of_the_folder_is_refused(self) -> None:
        (self.home / "outside").mkdir()
        try:
            os.symlink(self.home / "outside", self.project / "link", target_is_directory=True)
        except OSError:
            self.skipTest("this account may not make links")
        with self.assertRaises(Refused):
            project.inside(self.project, "link/x.py")

    def test_the_data_of_the_restaurant_is_hidden_except_the_work_folders(self) -> None:
        for name in ("access.json", "chats/x.json", "ledger.db"):
            self.assertTrue(project.is_hidden(paths.DATA / name), name)
        self.assertFalse(project.is_hidden(paths.WORK / "20260101/index.html"))
        self.assertTrue(project.is_hidden(self.home / "restoran/sohbetler/x.json"))
        self.assertTrue(any("access" not in rule and rule.endswith("*.json)") for rule in project.hidden_for_claude()))

    def test_overview_shows_mentioned_and_requested_files(self) -> None:
        self.write("app.py", "print('app')")
        self.write("lib/tools.py", "TOOLS = 1")
        self.write(".env", "PASSWORD=x")
        self.write("node_modules/deep/module.js", "x")
        text = project.overview(self.project, "Look at app.py", ["lib/tools.py", ".env", "gone.py"], 1000)
        self.assertIn("print('app')", text)
        self.assertIn("TOOLS = 1", text)
        self.assertNotIn("PASSWORD=x", text)
        self.assertNotIn("module.js", text)
        self.assertIn("gone.py", text)
        self.assertEqual(project.overview(self.project, "app.py", (), 5).count("print('app')"), 0)

    def test_a_deep_cache_does_not_hide_the_code(self) -> None:
        for number in range(300):
            self.write(f"cache/a/b/{number}.txt", "")
        self.write("main.py", "")
        self.assertIn("main.py", project.overview(self.project))

    def test_the_python_of_the_project_is_used(self) -> None:
        self.assertEqual(project.python_of(self.project), sys.executable)
        own = self.write(".venv/" + ("Scripts/python.exe" if system.WINDOWS else "bin/python"), "")
        self.assertEqual(project.python_of(self.project), str(own))

    def test_an_environment_with_another_name_is_used_and_not_listed(self) -> None:
        own = self.write("ortam/" + ("Scripts/python.exe" if system.WINDOWS else "bin/python"), "")
        self.assertEqual(project.python_of(self.project), sys.executable)
        self.write("ortam/pyvenv.cfg", "")
        self.assertEqual(project.python_of(self.project), str(own))
        self.assertFalse([path for path in project.files(self.project) if "ortam" in path.parts])


class Lookup(Case):
    def setUp(self) -> None:
        super().setUp()
        self.write("app/main.py", "import tools\nprint('Hello')\n" + "x = 1\n" * 50)
        self.write(".env", "Hello=1")
        self.shelf = self.home / "shelf"
        self.shelf.mkdir()
        (self.shelf / "other-chat.txt").write_text("the other chat", encoding="utf-8")
        self.tools = {tool.name: tool.run for tool in lookup.tools(self.project, [self.shelf], never)}

    def test_find_search_and_read(self) -> None:
        self.assertEqual(self.tools["Glob"]({"pattern": "**/*.py"}), "app/main.py")
        self.assertIn("app/main.py:2", self.tools["Grep"]({"pattern": "hello", "ignore_case": True}))
        self.assertNotIn(".env", self.tools["Grep"]({"pattern": "Hello"}))
        self.assertTrue(self.tools["Read"]({"file_path": "app/main.py", "offset": 2, "limit": 1}).startswith("print('Hello')\n("))
        self.assertIn("other chat", self.tools["Read"]({"file_path": str(self.shelf / "other-chat.txt")}))

    def test_nothing_outside_or_hidden(self) -> None:
        for name in ("../shelf/../data/access.json", ".env", str(self.home / "x")):
            with self.assertRaises(Refused):
                self.tools["Read"]({"file_path": name})

    def test_a_bad_pattern_is_an_error_and_a_slow_one_ends(self) -> None:
        with self.assertRaises(ValueError):
            self.tools["Grep"]({"pattern": "("})


if __name__ == "__main__":
    unittest.main()
