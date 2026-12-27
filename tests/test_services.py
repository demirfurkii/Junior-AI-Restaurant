"""Installing the publishers' programs and signing in to them, with small programs that only pretend."""
from __future__ import annotations

import os
import sys
import time
import unittest
from dataclasses import replace
from pathlib import Path
from typing import Any

from restaurant import codemap, paths, process, services, system, team
from restaurant.errors import Billed, Hopeless, Postponed, Refused, SignedOut
from restaurant.providers import ollama

from .support import Case, wait_for

SIGN_IN = r"""
import sys
print("\x1b[1mWelcome\x1b[0m")
print("Open https://example.com/help or this page:")
print("https://example.com/authorize?client=1&state=" + "x" * 40 + "\x1b[K")
print("Code: AB2C-9XYZ")
print("Paste the code here > ", end="", flush=True)
given = sys.stdin.readline().strip()
print("Thank you" if given == "right" else "Wrong code")
sys.exit(given != "right")
"""


class Services(Case):
    def setUp(self) -> None:
        super().setUp()
        self.here = True
        self.patch(system, "find_program", lambda name, *_: Path(sys.executable) if self.here else None)
        self.patch(team, "refresh", lambda *_: False)
        self.patch(team, "refresh_local", lambda *_: False)
        self.patch(services.claude, "forget_sign_in", lambda: None)
        self.answers: dict[str, Any] = {}
        self.patch(team, "check", self.check)
        for kept in (services._jobs, services._known):
            kept.clear()
            self.addCleanup(kept.clear)

    def check(self, member: team.Member) -> str:
        answer = self.answers.get(member.id, "")
        if isinstance(answer, Exception):
            raise answer
        return answer

    def program(self, name: str, code: str, **changes: Any) -> None:
        """The service's sign-in is this Python code."""
        self.patch(services, "SERVICES", services.SERVICES | {name: replace(services.SERVICES[name], sign_in=("-c", code), without_screen=(), **changes)})

    def shown(self, name: str, fresh: bool = False) -> dict[str, Any]:
        return next(one for one in services.overview(fresh) if one["id"] == name)

    def ended(self, name: str) -> dict[str, Any] | None:
        """The job when it is over; None if it went well."""
        wait_for(lambda: name not in services._jobs or services._jobs[name].over)
        return self.shown(name)["job"]

    def test_how_a_service_is(self) -> None:
        self.patch(ollama, "call", lambda *_, **__: {"models": [{"name": "gemma3:4b", "size": 3_340_000_000}]})
        self.answers = {"sonnet": SignedOut("x"), "gpt": Billed("a key"), "antigravity": Hopeless("out of date")}
        found = {one["id"]: one for one in services.overview()}
        self.assertEqual({name: one["state"] for name, one in found.items()}, {"claude": "signed_out", "openai": "billed", "google": "unusable", "local": "ready"})
        self.assertEqual((found["openai"]["text"], found["local"]["models"]), ("a key", [{"name": "gemma3:4b", "gb": 3.3}]))
        self.assertEqual({offer["name"] for offer in found["local"]["offers"]}, set(services.LOCAL_MODELS))
        self.answers = {"sonnet": Postponed("no answer"), "gpt": "Your quota is used up"}
        self.assertEqual(self.shown("claude")["state"], "signed_out")  # Still what was found a moment ago.
        self.assertEqual((self.shown("openai", True)["state"], self.shown("openai")["text"]), ("ready", "Your quota is used up"))
        self.here = False
        self.assertEqual({one["state"] for one in services.overview(True)}, {"missing"})

    def test_a_local_model_server_that_is_closed(self) -> None:
        def closed(*_: Any, **__: Any) -> dict:
            raise Postponed("refused")
        self.patch(ollama, "call", closed)
        self.assertEqual(self.shown("local")["state"], "closed")

    def test_signing_in_with_a_code(self) -> None:
        self.program("claude", SIGN_IN, asks_code=True)
        self.answers["sonnet"] = SignedOut("x")
        services.start("claude", "sign_in")
        job = wait_for(lambda: (one := self.shown("claude")["job"]) and one["asks"] and one)
        self.assertEqual((job["kind"], job["link"], job["code"]), ("sign_in", "https://example.com/authorize?client=1&state=" + "x" * 40, ""))
        with self.assertRaises(Refused):
            services.answer("claude", "two words")
        self.answers.clear()
        services.answer("claude", " right ")
        self.assertIsNone(self.ended("claude"))
        self.assertEqual(self.shown("claude")["state"], "ready")
        with self.assertRaises(Refused):
            services.answer("claude", "late")

    def test_a_code_that_is_typed_on_the_other_page(self) -> None:
        self.program("openai", SIGN_IN)
        services.start("openai", "sign_in")
        job = wait_for(lambda: (one := self.shown("openai")["job"]) and one["code"] and one)
        self.assertEqual((job["code"], job["asks"]), ("AB2C-9XYZ", False))
        services.cancel("openai")
        self.assertIsNone(self.ended("openai"))

    def test_a_sign_in_that_did_not_work(self) -> None:
        self.program("google", "print('Something is wrong')")
        self.answers["antigravity"] = SignedOut("")
        services.start("google", "sign_in")
        job = self.ended("google")
        self.assertEqual((job["over"], job["problem"]), (True, "Something is wrong"))
        services.cancel("google")  # The user has read it.
        self.assertIsNone(self.shown("google")["job"])

    def test_cancel_ends_the_program(self) -> None:
        mark = self.home / "still-there"
        self.program("claude", f"import time, pathlib\nprint('go', flush=True)\ntime.sleep(4)\npathlib.Path({str(mark)!r}).touch()")
        services.start("claude", "sign_in")
        wait_for(lambda: services._jobs["claude"].lines)
        begun = time.monotonic()
        services.cancel("claude")
        self.assertIsNone(self.ended("claude"))
        self.assertLess(time.monotonic() - begun, 3)
        self.assertFalse(mark.exists())

    def test_installing(self) -> None:
        self.here = False
        commands: list[list[str]] = []

        def run(name: str, job: services.Job, command: list[str], seconds: float) -> int:
            commands.append(command)
            job.lines = ["downloading", "no space left"]
            return 1
        self.patch(services, "_run", run)
        self.patch(system, "download", lambda *_: b"#!/bin/bash\n")
        self.patch(services, "_by_hand", lambda name: "")
        services.start("claude", "install")
        self.assertIn("no space left", self.ended("claude")["problem"])
        self.assertIn("claude.ai/install" if system.WINDOWS else "install.sh", " ".join(commands[0]))
        self.here = True
        services.start("claude", "install")  # Again after a failure.
        self.assertIsNone(self.ended("claude"))

    def test_the_progress_of_a_download(self) -> None:
        old, new = self.home / "claude-old", self.home / "claude-new"
        old.write_bytes(b"x" * 900_000)
        os.utime(old, (1, 1))  # Of an earlier try.
        new.write_bytes(b"x" * 500_000)
        service = replace(services.SERVICES["claude"], megabytes=2, downloads=(f"{self.home.as_posix()}/claude-*",))
        self.assertEqual(services._downloaded(service, time.time() - 1), 0.25)
        self.assertEqual(services._downloaded(replace(service, megabytes=0.1), time.time() - 1), 0.98)  # Only the end of the program is the end.

    def test_a_local_model(self) -> None:
        asked: list[Any] = []

        def call(path: str, body: Any = None, seconds: float = 0, stop: Any = None, piece: Any = None) -> dict:
            asked.append(body)
            if path == "/api/pull":
                piece({"status": "pulling", "digest": "a", "total": 300, "completed": 300})
                piece({"status": "pulling", "digest": "b", "total": 100, "completed": 0})
                self.assertEqual(services._jobs["local"].done, 0.75)
                if body["model"] == "nothing":
                    piece({"error": "no such model"})
            return {"models": []}
        self.patch(ollama, "call", call)
        self.patch(ollama, "start", lambda *_, **__: True)
        services.start("local", "model gemma3:4b")
        self.assertIsNone(self.ended("local"))
        self.assertIn({"model": "gemma3:4b"}, asked)
        services.start("local", "model nothing")
        self.assertEqual(self.ended("local")["problem"], "no such model")

    def test_the_package_of_the_code_map(self) -> None:
        self.patch(codemap.importlib.util, "find_spec", lambda name: None)  # Neither graphify nor pip is there.
        self.patch(system, "download", lambda *_: b"the pip program")
        commands: list[list[str]] = []

        def run(command: list[str], folder: Any, seconds: float, stop: Any) -> process.Finished:
            commands.append(command)
            self.assertEqual(Path(command[1]).read_bytes(), b"the pip program")
            if len(commands) == 1:
                return process.Finished(1, "", "No matching distribution")
            package = Path(command[command.index("--target") + 1]) / "graphify"
            self.assertTrue(services.installing())
            package.mkdir(parents=True)
            (package / "__init__.py").touch()
            (package / "__main__.py").write_text("import os, sys\nprint('found', sys.argv[2:4] if sys.argv[1] == 'def' else '')", encoding="utf-8")
            return process.Finished(0, "", "")
        self.patch(process, "run", run)

        def ended() -> dict[str, Any] | None:
            wait_for(lambda: services.CODE_MAP not in services._jobs or services._jobs[services.CODE_MAP].over)
            return services.job(services.CODE_MAP)
        services.install_code_map()
        self.assertIn("No matching distribution", ended()["problem"])
        self.assertEqual((codemap.installed(), list(paths.PACKAGES.iterdir()), services.installing()), (False, [], False))
        services.install_code_map()
        self.assertIsNone(ended())
        self.assertTrue(codemap.installed())
        self.assertEqual([path.name for path in paths.PACKAGES.iterdir()], [f"{sys.version_info[0]}.{sys.version_info[1]}"])
        self.assertEqual(codemap.search(self.project, {"command": "def", "name": "main"}), "found ['main', '--graph']")
        codemap.remove()
        self.assertEqual((codemap.installed(), codemap.removable(), paths.MAPS.exists()), (False, False, False))

    def test_only_what_is_known_can_be_started(self) -> None:
        for name, action in (("nothing", "install"), ("claude", "remove"), ("claude", "model x"), ("local", "model a b"), ("local", "model ")):
            with self.assertRaises(Refused):
                services.start(name, action)
        self.assertEqual(services._jobs, {})

    @unittest.skipIf(system.WINDOWS, "Windows needs no administrator for it")
    def test_what_only_the_administrator_can_do(self) -> None:
        self.patch(os, "getuid", lambda: 1000)
        self.assertEqual(self.shown("local")["by_hand"], "curl -fsSL https://ollama.com/install.sh | sh")
        with self.assertRaises(Refused):
            services.start("local", "install")


if __name__ == "__main__":
    unittest.main()
