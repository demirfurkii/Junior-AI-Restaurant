"""Shared by the tests: a data folder of their own, a full team and members that answer from a script instead of an AI service.

No test talks to a real service, uses quota or touches the user's data. JUNIOR_TEST_LANGUAGE=tr runs them in another language.
"""
from __future__ import annotations

import os
import shutil
import tempfile
import time
import unittest
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from unittest import mock

from restaurant import i18n, paths, system, team
from restaurant.kitchen import conversation, cooking
from restaurant.providers import ollama
from restaurant.providers.base import Answer
from restaurant.team import Member

# For the whole run, not only within a test: whatever still goes on after a test must not reach this computer or a real service either.
real_browser = system.browser()
system.find_program = lambda name: None
system.browser = lambda: None
system.autostart = lambda on=None: None
real_register, system.register = system.register, lambda number: None
system.start_ollama = lambda: False
system.show_window = system.tell = lambda *what, **how: None
ollama.ADDRESS = "http://127.0.0.1:9"

JPEG = b"\xff\xd8\xff\xe0" + b"photo" * 10
LOCAL = {name: Member(name, title, "local", model, core=True, photos=name != "qwen8")
         for name, title, model in (("qwen4", "Qwen 3.5 4B", "qwen3.5:4b"), ("qwen8", "Qwen 3 8B", "qwen3:8b"), ("gemma", "Gemma 3 4B", "gemma3:4b"))}


def wait_for(condition: Callable[[], Any], seconds: float = 10) -> Any:
    """Until something that happens in the background is true."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if result := condition():
            return result
        time.sleep(0.01)
    raise AssertionError("it did not happen in time")


def remove(folder: Path) -> None:
    """A program that is just ending may hold its folder a moment longer."""
    for _ in range(40):
        shutil.rmtree(folder, True)
        if not folder.exists():
            return
        time.sleep(0.1)


class Case(unittest.TestCase):
    """A new, empty data folder for every test, and a team in which everybody is installed."""

    language = os.environ.get("JUNIOR_TEST_LANGUAGE", "en")

    def setUp(self) -> None:
        self.home = Path(tempfile.mkdtemp(prefix="junior-test-")).resolve()
        self.addCleanup(remove, self.home)
        before = paths.DATA
        self.addCleanup(paths.use, before)
        paths.use(self.home / "data")
        i18n.choose(self.language)
        self.addCleanup(i18n.choose, "en")
        self.patch(team, "_here", lambda program: True)
        team.load()
        team._found.update(LOCAL)
        team._renew()
        self.project = self.home / "project"
        self.project.mkdir()

    def patch(self, target: Any, name: str, new: Any) -> Any:
        patcher = mock.patch.object(target, name, new)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def write(self, name: str, text: str) -> Path:
        path = self.project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        return path


@dataclass
class Asked:
    """A question a member got."""
    member: str
    purpose: str
    text: str
    given: dict[str, Any]


class Scripted(Case):
    """self.answers["opus"] = "text", a list of texts, an exception or a function(Asked). Every question lands in self.asked."""

    def setUp(self) -> None:
        super().setUp()
        self.asked: list[Asked] = []
        self.decided: list[str] = []
        self.answers: dict[str, Any] = defaultdict(lambda: "ok")

        def consult(member: Member, text: str, purpose: str, folder=None, photos=(), photo_folder=None, other_chat="", web=True, skill_names=(),
                    stop=lambda: False, heard=None, shape=None) -> Answer:
            if shape:  # A local model decides whether the message needs the computer.
                return Answer(self.decided.pop(0) if self.decided else '{"computer": "none", "what": ""}')
            asked = Asked(member.id, purpose, text, {"folder": folder, "photos": list(photos), "photo_folder": photo_folder, "other_chat": other_chat,
                                                     "web": web, "skills": list(skill_names), "stop": stop, "heard": heard})
            self.asked.append(asked)
            answer = self.answers[member.id]
            if isinstance(answer, list):
                answer = answer.pop(0)
            if isinstance(answer, type) and issubclass(answer, Exception):
                answer = answer("because")
            if isinstance(answer, Exception):
                raise answer
            if callable(answer):
                answer = answer(asked)
            return answer if isinstance(answer, Answer) else Answer(answer)
        for module in (conversation, cooking):
            self.patch(module, "consult", consult)
        self.patch(ollama, "start", lambda *_, **__: True)

    def whom(self, purpose: str = "") -> list[str]:
        return [asked.member for asked in self.asked if purpose in ("", asked.purpose)]


def read_qr(rows: list[str]) -> str:
    """A reader that shares nothing with qr.py but the standard: mask 0, bytes, blocks without errors."""
    side = len(rows)
    version = (side - 17) // 4
    taken = [[False] * side for _ in range(side)]
    for y in range(side):
        for x in range(side):
            eye = (y < 9 and x < 9) or (y < 9 and x >= side - 8) or (y >= side - 8 and x < 9)
            small = version > 1 and abs(y - (side - 7)) <= 2 and abs(x - (side - 7)) <= 2
            taken[y][x] = eye or small or y == 6 or x == 6
    bits, up, right = "", True, side - 1
    while right > 0:
        if right == 6:
            right -= 1
        for y in range(side - 1, -1, -1) if up else range(side):
            for x in (right, right - 1):
                if not taken[y][x]:
                    bits += str(int(rows[y][x]) ^ ((x + y) % 2 == 0))
        up, right = not up, right - 2
    size, blocks = {1: (19, 1), 2: (34, 1), 3: (55, 1), 4: (80, 1), 5: (108, 1), 6: (68, 2)}[version]
    data = [int(bits[i:i + 8], 2) for i in range(0, size * blocks * 8, 8)]
    data = [byte for block in range(blocks) for byte in data[block::blocks]]
    stream = "".join(f"{byte:08b}" for byte in data)
    count = int(stream[4:12], 2)
    assert stream[:4] == "0100"
    return bytes(int(stream[12 + 8 * i:20 + 8 * i], 2) for i in range(count)).decode()
