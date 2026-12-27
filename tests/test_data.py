"""What is kept: the copies of the chats, keys, numbers and the log. And the tasks that compare the local models."""
from __future__ import annotations

import subprocess
import sys
import unittest

from restaurant import benchmark, ledger, logs, paths, secretstore, settings, storage, system
from restaurant.chats import copies
from restaurant.errors import Refused
from restaurant.kitchen.cooking import DONE
from restaurant.providers.base import Answer

from .support import LOCAL, Case


class Copies(Case):
    def setUp(self) -> None:
        super().setUp()
        paths.CHATS.mkdir(parents=True)
        self.files = []
        for name in "abc":
            self.files.append(paths.CHATS / f"{name}.json")
            self.files[-1].write_text(name, encoding="utf-8")
        self.opened: list[str] = []
        read = copies._read
        self.patch(copies, "_read", lambda file: (self.opened.append(file.stem), read(file))[1])

    def look(self) -> tuple[dict[str, str], str]:
        self.opened.clear()
        return {file.stem: text for file, text in copies.texts(self.files)}, "".join(sorted(self.opened))

    def test_only_changed_files_are_opened(self) -> None:
        self.assertEqual(self.look(), ({"a": "a", "b": "b", "c": "c"}, "abc"))
        self.assertEqual(self.look(), ({"a": "a", "b": "b", "c": "c"}, ""))
        self.files[1].write_text("new text", encoding="utf-8")
        self.assertEqual(self.look(), ({"a": "a", "b": "new text", "c": "c"}, "b"))
        copies.forget("a")
        self.files[2].unlink()
        self.assertEqual(self.look(), ({"a": "a", "b": "new text"}, "ac"))

    def test_a_damaged_copy_does_no_harm(self) -> None:
        (paths.DATA / "chats.cache").write_bytes(b"not a database" * 100)
        self.assertEqual(self.look(), ({"a": "a", "b": "b", "c": "c"}, "abc"))
        self.assertEqual(self.look(), ({"a": "a", "b": "b", "c": "c"}, ""))
        self.files[0].write_text("long " * 20_000, encoding="utf-8")
        self.look()
        with open(paths.DATA / "chats.cache", "r+b") as file:  # Only further back.
            file.seek(4096)
            file.write(b"\xff" * 40_000)
        self.assertEqual({name: len(text) for name, text in self.look()[0].items()}, {"a": 100_000, "b": 1, "c": 1})

    def test_without_a_place_for_it(self) -> None:
        (paths.DATA / "chats.cache").mkdir()
        self.assertEqual(self.look(), ({"a": "a", "b": "b", "c": "c"}, "abc"))


class Secrets(Case):
    def test_keys(self) -> None:
        secretstore.put("api:one", "sk-1234567890abcd")
        secretstore.put("plugin:two", "short")
        self.assertEqual((secretstore.get("api:one"), secretstore.hint("api:one"), secretstore.hint("plugin:two")), ("sk-1234567890abcd", "…abcd", "…"))
        kept = paths.SECRETS.read_text(encoding="utf-8")
        self.assertNotIn("sk-1234567890abcd", kept)
        if not system.WINDOWS:
            self.assertEqual(paths.SECRETS.stat().st_mode & 0o777, 0o600)
        secretstore.remove("api:one")
        secretstore.remove("never there")
        self.assertEqual((secretstore.get("api:one"), secretstore.hint("api:one"), secretstore.get("plugin:two")), ("", "", "short"))

    def test_a_key_of_another_account(self) -> None:
        storage.write_json(paths.SECRETS, {"one": "bm90IGVuY3J5cHRlZA==" if system.WINDOWS else "%%%", "two": 5 if system.WINDOWS else "/w=="})
        self.assertEqual(secretstore.get("one"), "")


class Numbers(Case):
    def test_the_ledger(self) -> None:
        self.assertEqual(ledger.summary(), {})
        ledger.record("opus", "chat", Answer("secret text", tokens_in=10, tokens_out=5), 1.5)
        ledger.record("opus", "chat", Answer("secret text", tokens_in=1, tokens_out=2, cost=0.5), 1.5)
        self.assertEqual(ledger.summary()["opus"], {"requests": 2, "tokens_in": 11, "tokens_out": 7, "cost": 0.5})
        self.assertNotIn(b"secret", paths.LEDGER.read_bytes())
        self.assertEqual(ledger.summary(0), {})
        paths.LEDGER.write_bytes(b"broken" * 200)
        ledger.record("opus", "chat", Answer("x"), 1)  # Statistics never stop the work.
        self.assertEqual(ledger.summary(), {})

    def test_the_log(self) -> None:
        self.assertEqual(logs.last(5), "")
        logs.file().parent.mkdir(parents=True, exist_ok=True)
        logs.file().write_text("".join(f"line {number}\n" for number in range(100)), encoding="utf-8")
        self.assertEqual(logs.last(2).splitlines(), ["line 98", "line 99"])


class Race(Case):
    def test_every_task_can_be_solved(self) -> None:
        for task in benchmark.TASKS:
            with self.subTest(task.name):
                self.write("solution.py", task.solution)
                self.write("test_solution.py", task.test)
                done = subprocess.run([sys.executable, "-B", "test_solution.py"], cwd=self.project, capture_output=True, text=True, timeout=30, **system.QUIET)
                self.assertEqual(done.returncode, 0, done.stderr)

    def test_the_best_one_gets_the_small_tasks(self) -> None:
        class Done:
            def __init__(self, well: bool) -> None:
                self.state = DONE if well else "failed"
        self.patch(benchmark, "cook", lambda order, member: Done(member.id == "gemma" or "slug" in order.text))
        self.patch(benchmark.team, "refresh_local", lambda: None)
        said: list[str] = []
        self.assertEqual(benchmark.race(said.append), LOCAL["gemma"].name)
        self.assertEqual(settings.load()["worker"], "gemma")
        self.assertTrue(any("10/10" in line for line in said))
        self.patch(benchmark, "cook", lambda order, member: Done(False))
        with self.assertRaises(Refused):
            benchmark.race(said.append)
        self.assertEqual(settings.load()["worker"], "gemma")


if __name__ == "__main__":
    unittest.main()
