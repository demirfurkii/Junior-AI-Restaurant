"""One file: attempts, help from the chef, tests, and the old file coming back when nothing works."""
from __future__ import annotations

import os
import sys
import threading
import time
import unittest
from unittest import mock

from restaurant import process, settings
from restaurant.errors import QuotaExhausted, Refused, Stopped
from restaurant.kitchen.cooking import DONE, FAILED, UNCHECKED, Order, cook
from restaurant.providers.base import Answer
from restaurant.team import known

from .support import Scripted

GOOD, BAD = "```python\ndef two():\n    return 2\n```", "```python\ndef two():\n    return 3\n```"


class Cooking(Scripted):
    def order(self, **changes) -> Order:
        test = [sys.executable, "-c", "from calc import two; assert two() == 2"]
        return Order(**{"text": "Write two", "file": "calc.py", "folder": self.project, "test": test} | changes)

    def cook(self, writer="qwen4", helper="opus", **changes):
        return cook(self.order(**changes), known()[writer], known()[helper] if helper else None)

    def test_a_local_model_does_it_at_once(self) -> None:
        self.answers["qwen4"] = GOOD
        dish = self.cook()
        self.assertEqual((dish.state, dish.by), (DONE, "Qwen 3.5 4B"))
        self.assertEqual(self.whom(), ["qwen4"])

    def test_the_error_goes_into_the_second_attempt(self) -> None:
        self.answers["qwen4"] = [BAD, GOOD]
        self.assertEqual(self.cook().state, DONE)
        self.assertIn("AssertionError", self.asked[1].text)
        self.assertIn("return 3", self.asked[1].text)

    def test_the_chef_advises_and_then_writes(self) -> None:
        self.answers["qwen4"] = BAD
        self.answers["opus"] = ["Return 2 instead.", GOOD]
        dish = self.cook()
        self.assertEqual((dish.state, dish.by), (DONE, "Claude Opus"))
        self.assertEqual(self.whom(), ["qwen4", "qwen4", "opus", "qwen4", "opus"])
        self.assertIn("Return 2 instead.", self.asked[3].text)

    def test_the_chef_does_not_write_if_the_user_does_not_want_it(self) -> None:
        settings.save(chef_may_write=False)
        self.answers["qwen4"], self.answers["opus"] = BAD, "Advice"
        self.assertEqual(self.cook().state, FAILED)
        self.assertEqual(self.whom().count("opus"), 1)

    def test_no_chef_and_a_local_chef(self) -> None:
        self.answers["qwen4"] = BAD
        self.assertEqual(self.cook(helper=None).state, FAILED)
        self.assertEqual(self.cook(helper="qwen8").state, FAILED)
        self.assertEqual(set(self.whom()), {"qwen4"})

    def test_the_old_file_comes_back(self) -> None:
        path = self.write("calc.py", "def two(): return 0\n")
        self.answers["sonnet"] = "<<<<<<< SEARCH\ndef two(): return 0\n=======\ndef two(): return 5\n>>>>>>> REPLACE"
        dish = self.cook("sonnet")
        self.assertEqual(dish.state, FAILED)
        self.assertIn("AssertionError", dish.reason)
        self.assertEqual(path.read_bytes(), b"def two(): return 0\n")
        path.unlink()
        self.answers["qwen4"] = BAD
        self.cook(helper=None)
        self.assertFalse(path.exists())

    def test_the_old_file_comes_back_when_the_quota_ends(self) -> None:
        path = self.write("calc.py", "old = 1\n")
        self.answers["sonnet"] = ["<<<<<<< SEARCH\nold = 1\n=======\nold = 2\n>>>>>>> REPLACE", QuotaExhausted("over")]
        with self.assertRaises(QuotaExhausted):
            self.cook("sonnet")
        self.assertEqual(path.read_text(), "old = 1\n")

    def test_a_cut_answer_is_not_used(self) -> None:
        self.answers["qwen4"] = [Answer(GOOD, cut=True), "nothing useful"]
        self.assertEqual(self.cook(helper=None).state, FAILED)

    def test_without_a_test_the_user_has_to_check(self) -> None:
        self.answers["qwen4"] = GOOD
        self.assertEqual(self.cook(test=None).state, UNCHECKED)

    def test_big_files(self) -> None:
        big = "".join(f"line_{number} = {number}\n" for number in range(2000))
        self.write("calc.py", big)
        self.answers["sonnet"] = self.answers["gpt"] = self.answers["opus"] = \
            "<<<<<<< SEARCH\nline_5 = 5\n=======\nline_5 = 5\n\ndef two(): return 2\n>>>>>>> REPLACE"
        self.assertEqual(self.cook("sonnet").state, DONE)
        self.assertNotIn("line_1999", self.asked[-1].text)  # Claude opens it itself.
        self.write("calc.py", big)
        self.assertEqual(self.cook("gpt").state, DONE)
        self.assertIn("line_1999", self.asked[-1].text)
        self.write("calc.py", big)
        self.assertEqual(self.cook("qwen4").by, "Claude Opus")
        with self.assertRaises(Refused):
            self.cook("qwen4", helper=None)

    def test_the_byte_order_mark_stays(self) -> None:
        path = self.write("calc.py", "\ufeffx = 1\n")
        self.answers["sonnet"] = "<<<<<<< SEARCH\nx = 1\n=======\nx = 1\ndef two(): return 2\n>>>>>>> REPLACE"
        self.assertEqual(self.cook("sonnet").state, DONE)
        self.assertTrue(path.read_bytes().startswith(b"\xef\xbb\xbfx = 1\n"))

    def test_small_models_get_no_folder_and_no_skills(self) -> None:
        self.answers["qwen4"] = self.answers["sonnet"] = GOOD
        self.cook("qwen4", skills=["mine"])
        self.assertEqual((self.asked[0].given["folder"], self.asked[0].given["skills"], self.asked[0].given["web"]), (None, [], False))
        self.cook("sonnet", skills=["mine"])
        self.assertEqual((self.asked[-1].given["folder"], self.asked[-1].given["skills"]), (self.project, ["mine"]))

    def test_extra_files_are_shown(self) -> None:
        self.write("rules.txt", "always two")
        self.answers["qwen4"] = GOOD
        self.cook(extra=["rules.txt"])
        self.assertIn("always two", self.asked[0].text)
        with self.assertRaises(Refused):
            self.cook(extra=["../secret.txt"])


class Programs(Scripted):
    def test_an_endless_test_is_ended_with_everything_it_started(self) -> None:
        code = "import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); print('on', flush=True); time.sleep(60)"
        begun = time.monotonic()
        well, output, late = process.run_written([sys.executable, "-c", code], self.project, 1)
        self.assertEqual((well, late), (False, True))
        self.assertIn("on", output)
        self.assertLess(time.monotonic() - begun, 15)

    def test_a_test_does_not_see_the_data_of_the_apps(self) -> None:
        code = "import os; print([os.environ.get(n) for n in ('APPDATA','LOCALAPPDATA','HOME','XDG_CONFIG_HOME')], len(os.listdir(os.path.expanduser('~'))))"
        well, output, _ = process.run_written([sys.executable, "-c", code], self.project, 20)
        self.assertTrue(well, output)
        real = [value for name in ("APPDATA", "LOCALAPPDATA") if (value := os.environ.get(name))]
        for value in real:
            self.assertNotIn(repr(value), output)

    def test_stop_ends_a_running_program(self) -> None:
        begun = time.monotonic()
        with self.assertRaises(Stopped):
            process.run([sys.executable, "-c", "import time; time.sleep(60)"], stop=lambda: time.monotonic() - begun > 1)
        self.assertLess(time.monotonic() - begun, 10)

    def test_no_program_outlives_the_restaurant(self) -> None:
        ended: list[process.Finished] = []
        waiting = threading.Thread(target=lambda: ended.append(process.run([sys.executable, "-c", "import time; print('on', flush=True); time.sleep(60)"],
                                                                           heard=lambda line: running.set())))
        running = threading.Event()
        waiting.start()
        self.assertTrue(running.wait(20))
        process.end_all()
        waiting.join(10)
        self.assertNotEqual(ended[0].code, 0)

    def test_lines_are_heard_while_the_program_runs(self) -> None:
        heard: list[tuple[str, float]] = []

        def hear(line: str) -> None:
            heard.append((line.strip(), time.monotonic()))
            if line.startswith("ü1"):
                raise ValueError("What listens must not break the work.")
        code = "import sys, time\nfor n in range(3): sys.stdout.buffer.write(f'ü{n}\\n'.encode()); sys.stdout.flush(); time.sleep(0.3)\nprint('end', end='')"
        with self.assertLogs("restaurant.process", "ERROR"):
            done = process.run([sys.executable, "-c", code], heard=hear)
        self.assertEqual([line for line, _ in heard], ["ü0", "ü1", "ü2", "end"])
        self.assertGreater(heard[-1][1] - heard[0][1], 0.5)
        self.assertEqual(done.output.split(), ["ü0", "ü1", "ü2", "end"])

    def test_a_program_that_does_not_read_blocks_nothing(self) -> None:
        done = process.run([sys.executable, "-c", "print('ok')"], "x" * 5_000_000)
        self.assertEqual((done.code, done.output.strip()), (0, "ok"))

    def test_settings_of_a_calling_session_are_left_out(self) -> None:
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "x", "ANTHROPIC_BASE_URL": "x", "CLAUDE_EFFORT": "max", "CLAUDE_CONFIG_DIR": "keep", "JUNIOR_DATA": "x"}):
            names = process.clean_environment()
        self.assertIn("CLAUDE_CONFIG_DIR", names)
        for name in ("OPENAI_API_KEY", "ANTHROPIC_BASE_URL", "CLAUDE_EFFORT", "JUNIOR_DATA"):
            self.assertNotIn(name, names)


if __name__ == "__main__":
    unittest.main()
