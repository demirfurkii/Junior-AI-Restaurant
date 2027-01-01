"""Messages, plans and rounds of work from the point of view of the user."""
from __future__ import annotations

import base64
import json
import threading
import time
import unittest

from restaurant import paths, settings, team
from restaurant.chats.store import Chat, Chats, Request, new_id
from restaurant.errors import Postponed, QuotaExhausted, Refused
from restaurant.i18n import tr
from restaurant.kitchen import rounds, service
from restaurant.kitchen.plan import Plan
from restaurant.kitchen.service import Kitchen
from restaurant.plugins import servers

from .support import JPEG, Scripted, wait_for
from .test_planning import TASK, as_json

PHOTO = base64.b64encode(JPEG).decode()


def python(code: str) -> str:
    return f"```python\n{code}\n```"


class KitchenCase(Scripted):
    def setUp(self) -> None:
        super().setUp()
        settings.save(chef="opus")
        self.kitchen = Kitchen(Chats())
        self.kitchen.quota.empty = lambda meter: False
        self.kitchen.allow_folder(str(self.project))
        self.patch(rounds, "AT_ONCE", {**rounds.AT_ONCE, "claude": 1})  # The scripted answers of one member come in turn; see Together.
        self.results: list[str] = []
        self.kitchen.finished = lambda chat, result: self.results.append(result)
        self.addCleanup(self.end)

    def end(self) -> None:
        """No work goes on after a test."""
        for name, chat in self.kitchen.chats:
            chat.queue.clear()
            self.kitchen.stop(name)
        wait_for(lambda: not self.kitchen.status)

    def send(self, text: str, name: str | None = None, **more) -> str:
        if name is None:
            more.setdefault("folder", str(self.project))
        name = self.kitchen.send(name, text, **more)
        self.settle(name)
        return name

    def settle(self, name: str) -> None:
        wait_for(lambda: name not in self.kitchen.status)

    def chat(self, name: str):
        return self.kitchen.chats.get(name)

    def said(self, name: str) -> list[tuple[str, str]]:
        return [(message.by, message.text) for message in self.chat(name).messages]

    def plan(self, *tasks: dict, **more) -> str:
        self.answers["opus"] = as_json(*tasks)
        return self.send("Do it", mode="work", **more)

    def approve(self, name: str, **more) -> None:
        self.kitchen.approve(name, self.chat(name).plan.id, **more)
        self.settle(name)


class Talking(KitchenCase):
    def test_a_question_goes_to_the_chef_and_is_saved(self) -> None:
        self.answers["opus"] = "Hi!"
        name = self.send("Hello there")
        self.assertEqual(self.said(name), [("user", "Hello there"), ("Claude Opus", "Hi!")])
        again = Chats().get(name)
        self.assertEqual((again.title, [message.text for message in again.messages]), ("Hello there", ["Hello there", "Hi!"]))
        self.assertEqual(self.results, [service.ANSWER])

    def test_an_answer_is_on_the_screen_while_it_is_written(self) -> None:
        seen = []

        def answer(asked) -> str:
            for part in ("``", '```json\n{"read"', "Hel", "Hello"):
                asked.given["heard"](part)
                seen.append(dict(self.kitchen.writing.get(name, {})))
            return "Hello!"
        self.answers["opus"] = answer
        name = new_id()
        self.kitchen.chats.add(name, Chat("x", str(self.project)))
        self.send("Hi", name)
        self.assertEqual(seen, [{}, {}, {"Claude Opus": "Hel"}, {"Claude Opus": "Hello"}])
        self.assertEqual((self.said(name)[-1], self.kitchen.writing), (("Claude Opus", "Hello!"), {}))

    def test_several_members_answer_at_the_same_time(self) -> None:
        self.answers |= {"sonnet": "S", "gpt": "G"}
        name = self.send("Compare. @sonnet the left one @gpt the right one")
        self.assertEqual(set(self.said(name)[1:]), {("Claude Sonnet", "S"), ("GPT-6.3 Astra", "G")})
        self.assertIn("the left one", next(asked.text for asked in self.asked if asked.member == "sonnet"))

    def test_everyone_does_not_wake_the_models_that_cost_money(self) -> None:
        self.send("@everyone hello")
        self.assertEqual(set(self.whom()), {name for name, member in team.active().items() if member.core})

    def test_one_who_cannot_answer_does_not_stop_the_others(self) -> None:
        self.answers |= {"sonnet": Postponed("asleep"), "gpt": "G"}
        name = self.send("@sonnet @gpt hello")
        self.assertIn(("GPT-6.3 Astra", "G"), self.said(name))
        self.assertTrue(any("asleep" in text for by, text in self.said(name) if by == "kitchen"))

    def test_messages_wait_in_line(self) -> None:
        gate = threading.Event()
        self.answers["opus"] = lambda asked: gate.wait(10) and "answer" or "late"
        name = self.kitchen.send(None, "first")
        for number in range(3):
            self.kitchen.send(name, f"waiting {number}")
        self.kitchen.unqueue(name, self.chat(name).queue[1].id)
        self.assertEqual([request.text for request in Chats().get(name).queue], ["waiting 0", "waiting 2"])
        gate.set()
        wait_for(lambda: len(self.chat(name).messages) == 6 and name not in self.kitchen.status)
        self.assertEqual([text for by, text in self.said(name) if by == "user"], ["first", "waiting 0", "waiting 2"])

    def test_the_line_has_an_end(self) -> None:
        gate = threading.Event()
        self.answers["opus"] = lambda asked: gate.wait(10) and "a" or ""
        name = self.kitchen.send(None, "first")
        for _ in range(service.LONGEST_QUEUE):
            self.kitchen.send(name, "more")
        with self.assertRaises(Refused):
            self.kitchen.send(name, "too many")
        self.kitchen.stop(name)
        gate.set()
        self.settle(name)
        self.assertEqual(len(self.chat(name).queue), service.LONGEST_QUEUE)  # After Stop nothing starts by itself.

    def test_stop_while_thinking_and_while_waiting_for_a_turn(self) -> None:
        def think(asked):
            wait_for(asked.given["stop"])
            from restaurant.errors import Stopped
            raise Stopped("x")
        self.answers["opus"] = self.answers["gpt"] = think
        first = self.kitchen.send(None, "@gpt one")
        wait_for(lambda: self.asked)
        second = self.kitchen.send(None, "@gpt two")  # GPT answers one question at a time.
        for name in (second, first):
            self.kitchen.stop(name)
            self.settle(name)
            self.assertEqual(self.said(name)[-1][0], "kitchen")
        self.assertEqual(len(self.asked), 1)
        self.assertEqual(self.results, [])

    def test_photos(self) -> None:
        self.answers |= {"gemma": "A cat", "opus": "A dog"}
        name = self.send("@gemma", photos=[PHOTO])
        self.assertEqual(self.whom(), ["gemma"])
        file = self.chat(name).messages[0].photos[0]
        self.assertTrue(file.endswith(".local.jpg"))  # It was only shown to a local model.
        self.assertEqual((self.kitchen.chats.photo_folder(name) / file).read_bytes(), JPEG)
        self.send("What is it?", name, photos=[PHOTO])
        self.assertFalse(self.chat(name).messages[2].photos[0].endswith(".local.jpg"))
        for bad in (["no photo"], [base64.b64encode(b"GIF89a").decode()], [PHOTO] * 7, "x", [None]):
            with self.assertRaises(Refused):
                self.kitchen.send(name, "x", photos=bad)

    def test_a_local_model_describes_the_photo_for_those_who_cannot_see_it(self) -> None:
        reader = team.photo_reader()
        self.assertEqual(reader.service, "local")
        self.answers |= {reader.id: "It says OPEN", "antigravity": ["Then come in", "Yes"]}
        name = self.send("@antigravity What does it say?", photos=[PHOTO])
        self.assertEqual(self.whom(), [reader.id, "antigravity"])
        self.assertEqual([len(asked.given["photos"]) for asked in self.asked], [1, 0])
        self.assertIn("It says OPEN", self.asked[1].text)
        self.assertEqual([by for by, _ in self.said(name)], ["user", reader.name, "Antigravity"])
        self.send("@antigravity Sure?", name)
        self.assertEqual(self.whom(), [reader.id, "antigravity", "antigravity"])  # A photo is described only once.
        self.assertIn("It says OPEN", self.asked[2].text)

    def test_a_photo_sent_before_is_described_later(self) -> None:
        reader = team.photo_reader()
        self.answers |= {"opus": "A sign", reader.id: "It says OPEN", "antigravity": "Yes"}
        name = self.send("Look", photos=[PHOTO])
        self.send("@antigravity Is it open?", name)
        self.assertEqual(self.whom(), ["opus", reader.id, "antigravity"])

    def test_what_a_private_photo_shows_stays_here(self) -> None:
        self.answers |= {"gemma": "SECRET PLAN", "qwen4": "SECRET PLAN", "qwen8": "Fine", "opus": "Hello", "antigravity": "Hello"}
        name = self.send("@qwen8 Look", photos=[PHOTO])
        self.assertIn("SECRET PLAN", self.asked[-1].text)
        for member in ("opus", "antigravity"):
            self.send(f"@{member} Hello", name)
            self.assertEqual(self.asked[-1].member, member)
            self.assertNotIn("SECRET PLAN", self.asked[-1].text)

    def test_a_plan_from_a_photo(self) -> None:
        reader = team.photo_reader()
        self.answers |= {reader.id: "Build a clock", "antigravity": as_json({**TASK, "member": "antigravity"})}
        name = self.send("Build this", mode="work", photos=[PHOTO], chef="antigravity")
        self.assertIn("Build a clock", self.asked[1].text)
        self.assertIsNotNone(self.chat(name).plan)

    def test_nobody_reads_the_photo(self) -> None:
        self.answers[team.photo_reader().id] = Postponed("no")
        name = self.send("@antigravity Look", photos=[PHOTO])
        self.assertIn(tr("can't see photos. These members can: {0}.", "")[:12], self.said(name)[-1][1])

    def test_what_cannot_be_sent(self) -> None:
        for arguments in ({"text": "  "}, {"text": "@opus"}, {"text": "x" * 100_001}, {"text": "x", "mode": "dance"}, {"text": "x", "chef": "nobody"},
                          {"text": "x", "folder": str(self.home)}, {"text": "x", "other": "missing"}):
            with self.assertRaises(Refused, msg=arguments):
                self.kitchen.send(None, **arguments)
        self.assertEqual(list(self.kitchen.chats), [])

    def test_a_member_that_is_off_is_named(self) -> None:
        settings.save(hidden_members=["gpt"])
        with self.assertRaisesRegex(Refused, "GPT-6.3 Astra"):
            self.kitchen.send(None, "@gpt hello")

    def test_without_any_ai_the_user_is_told_what_to_do(self) -> None:
        self.patch(team, "active", lambda: {})
        with self.assertRaises(Refused):
            self.kitchen.send(None, "hello")

    def test_another_chat_is_read_and_does_not_change(self) -> None:
        self.answers["opus"] = "One"
        old = self.send("The secret word is plum")
        before = self.chat(old).dump()
        name = self.send("What was the word?", other=old)
        self.assertIn("plum", self.asked[-1].text)
        self.assertEqual(self.chat(name).messages[0].read, {"title": "The secret word is plum", "by": "Claude Opus", "outside": True})
        self.assertEqual(self.chat(old).dump(), before)
        self.send("@qwen4 and you?", name, other=old)
        self.assertFalse(self.chat(name).messages[2].read["outside"])
        with self.assertRaises(Refused):
            self.kitchen.send(old, "x", other=old)

    def test_a_question_of_the_chef_is_announced_as_one(self) -> None:
        self.answers["opus"] = "Which one?"
        self.send("Hello")
        self.assertEqual(self.results, [service.QUESTION])


class Quotas(KitchenCase):
    def setUp(self) -> None:
        super().setUp()
        settings.save(backup_chef="antigravity")
        self.answers["opus"] = QuotaExhausted("used up")

    def test_the_backup_chef_answers(self) -> None:
        self.answers["antigravity"] = "Backup here"
        name = self.send("Hello")
        self.assertEqual(self.said(name)[-1], ("Antigravity", "Backup here"))
        self.assertIn("Google", self.said(name)[1][1])

    def test_only_the_chef_is_replaced(self) -> None:
        name = self.send("@opus hello")
        self.assertEqual(self.whom(), ["opus"])
        self.assertIn("used up", self.said(name)[-1][1])

    def test_no_backup_with_the_same_quota(self) -> None:
        for backup in ("sonnet", "", "nobody"):
            settings.save(backup_chef=backup)
            self.asked.clear()
            self.send("Hello")
            self.assertEqual(self.whom(), ["opus"])

    def test_a_photo_needs_a_backup_that_sees(self) -> None:
        self.send("Look", photos=[PHOTO])
        self.assertEqual(self.whom(), ["opus"])
        settings.save(backup_chef="gpt")
        self.send("Look", photos=[PHOTO])
        self.assertEqual(self.whom()[1:], ["opus", "gpt"])

    def test_the_backup_plans_and_keeps_the_job(self) -> None:
        self.answers["antigravity"] = [as_json({**TASK, "member": "antigravity", "test": ""}), python("a = 1"), "Report"]
        name = self.send("Do it", mode="work")
        self.assertEqual((self.chat(name).plan.chef, self.chat(name).plan.asked), ("antigravity", "opus"))
        self.approve(name, chef="opus")  # The page still shows Opus; the backup goes on all the same.
        self.assertEqual(self.said(name)[-1], ("Antigravity", "Report"))
        self.assertEqual((self.project / "a.py").read_text(), "a = 1\n")

    def test_a_member_without_quota_in_the_middle_of_the_work(self) -> None:
        name = self.plan({**TASK, "member": "sonnet", "test": ""})
        self.answers |= {"sonnet": QuotaExhausted("used up"), "opus": [QuotaExhausted("used up")] * 2, "antigravity": [python("a = 1"), "Report"]}
        self.approve(name)
        self.assertEqual(self.whom("task"), ["sonnet", "opus", "antigravity"])
        self.assertTrue((self.project / "a.py").exists())


class Working(KitchenCase):
    def test_nothing_is_written_before_the_approval(self) -> None:
        name = self.plan({**TASK, "test": "import a"})
        self.assertEqual(list(self.project.iterdir()), [])
        self.assertIn("`a.py`", self.said(name)[-1][1])
        self.assertEqual(self.results, [service.PLAN_READY])
        with self.assertRaises(Refused):
            self.kitchen.approve(name, "another plan")

    def test_an_approved_plan_is_carried_out_checked_and_can_be_undone(self) -> None:
        self.write("b.py", "b = 0\n")
        name = self.plan({**TASK, "test": "import a; assert a.a == 1"}, {**TASK, "file": "b.py", "test": "import b; assert b.b == 2", "member": "gpt"})
        self.answers["opus"] = [python("a = 1"), "All good"]
        self.answers["gpt"] = "<<<<<<< SEARCH\nb = 0\n=======\nb = 2\n>>>>>>> REPLACE"
        self.approve(name)
        self.assertEqual(((self.project / "a.py").read_text(), (self.project / "b.py").read_text()), ("a = 1\n", "b = 2\n"))
        self.assertEqual(self.said(name)[-1], ("Claude Opus", "All good"))
        self.assertIn("+b = 2", self.asked[-1].text)
        self.assertIsNone(self.chat(name).plan)
        done = next(iter(self.chat(name).rounds))
        self.assertEqual(self.kitchen.openable(self.chat(name)), {done: ["a.py", "b.py"]})
        self.kitchen.undo(name, done)
        self.assertEqual(((self.project / "a.py").exists(), (self.project / "b.py").read_text()), (False, "b = 0\n"))
        with self.assertRaises(Refused):
            self.kitchen.undo(name, done)
        self.assertEqual(self.results[-1], service.FINISHED)

    def test_undo_leaves_later_changes_alone(self) -> None:
        name = self.plan({**TASK, "test": ""}, {**TASK, "file": "b.py", "test": ""})
        self.answers["opus"] = [python("a = 1"), python("b = 1"), "ok"]
        self.approve(name)
        self.write("a.py", "mine")
        self.kitchen.undo(name, next(iter(self.chat(name).rounds)))
        self.assertEqual(((self.project / "a.py").read_text(), (self.project / "b.py").exists()), ("mine", False))
        self.assertIn("a.py", self.said(name)[-1][1])

    def test_a_task_that_fails_ends_the_round_and_the_rest_waits(self) -> None:
        name = self.plan({**TASK, "test": ""}, {**TASK, "file": "b.py", "test": "assert False"}, {**TASK, "file": "c.py"})
        self.answers["opus"] = [python("a = 1"), python("b = 1"), python("b = 2"), 'The test is wrong.\n```json\n{"task": "Write a", "test": "assert True"}\n```']
        old = self.chat(name).plan.id
        self.approve(name)
        chat = self.chat(name)
        self.assertEqual(([task.file for task in chat.plan.tasks], chat.plan.unfinished), (["b.py", "c.py"], True))
        self.assertEqual(chat.plan.tasks[0].test, "assert True")
        self.assertNotEqual(chat.plan.id, old)
        self.assertFalse((self.project / "b.py").exists())
        self.assertEqual(self.results[-1], service.HALFWAY)
        self.answers["opus"] = [python("b = 1"), python("c = 1"), "Finished"]
        self.approve(name)
        self.assertEqual(self.results[-1], service.FINISHED)

    def test_tasks_that_need_each_other_wait_and_the_others_run_at_the_same_time(self) -> None:
        both = threading.Barrier(2, timeout=10)  # Broken if the two tasks came one after the other.

        def write(code):
            return lambda asked: both.wait() is not None and python(code)
        name = self.plan({**TASK, "task": "Do it", "test": ""}, {**TASK, "task": "Do it", "file": "b.py", "member": "gpt", "test": ""}, {**TASK, "task": "Do it", "file": "c.py", "member": "gpt", "test": "", "extra": ["a.py"]})
        self.answers |= {"opus": [write("a = 1"), "Checked"], "gpt": [write("b = 1"), lambda asked: (self.project / "a.py").is_file() and python("c = 1")]}
        self.approve(name)
        self.assertEqual([(self.project / one).read_text() for one in ("a.py", "b.py", "c.py")], ["a = 1\n", "b = 1\n", "c = 1\n"])
        self.assertEqual(self.results[-1], service.FINISHED)
        self.assertEqual(self.chat(self.plan(TASK)).running, None)

    def test_after_a_failure_nothing_new_starts_and_the_failed_task_comes_first(self) -> None:
        name = self.plan({**TASK, "task": "Do it", "test": "assert False"}, {**TASK, "task": "Do it", "file": "b.py", "member": "gpt", "test": ""},
                         {**TASK, "task": "Do it", "file": "c.py", "member": "gpt", "test": "", "extra": ["a.py"]})
        gate = threading.Event()
        self.answers |= {"gpt": lambda asked: gate.wait(10) and python("b = 1"),
                         "opus": [python("a = 1"), lambda asked: gate.set() or python("a = 2"), "The test is wrong."]}  # B ends while A is still being tried.
        self.approve(name)
        chat = self.chat(name)
        self.assertEqual([task.file for task in chat.plan.tasks], ["a.py", "c.py"])
        self.assertEqual(((self.project / "b.py").read_text(), (self.project / "a.py").exists(), (self.project / "c.py").exists()), ("b = 1\n", False, False))
        self.assertEqual(self.whom("task").count("gpt"), 1)
        self.assertEqual(self.results[-1], service.HALFWAY)

    def test_a_task_whose_test_or_text_names_another_file_waits_for_it(self) -> None:
        a, b = rounds.Task("opus", "menu.py", "", "Write the menu", ""), rounds.Task("gpt", "app.py", "", "Show it", "from menu import dishes")
        self.assertFalse(rounds._free(b, [a]))
        self.assertFalse(rounds._free(rounds.Task("gpt", "page.html", "", "Load Menu.py in it", ""), [a]))
        self.assertTrue(rounds._free(rounds.Task("gpt", "style.css", "", "Colours of the menus page", ""), [a]))  # Another word.
        self.assertTrue(rounds._free(rounds.Task("gpt", "app.py", "", "Show it", "import os"), [a]))

    def test_a_file_half_done_by_any_of_them_can_be_undone_after_a_restart(self) -> None:
        plan = Plan("opus", [], folder=str(self.project), backup=".restaurant/backup/1", trying="a.py\nb.py")
        self.write("a.py", "new")
        self.write("b.py", "new")
        rounds.count_half_done(plan)
        self.assertEqual(sorted(plan.changed), ["a.py", "b.py"])

    def test_an_online_member_hands_over_to_the_chef(self) -> None:
        name = self.plan({**TASK, "member": "antigravity", "test": ""})
        self.answers |= {"antigravity": Postponed("not now"), "opus": [python("a = 1"), "ok"]}
        self.approve(name)
        self.assertTrue((self.project / "a.py").exists())
        self.assertTrue(any("not now" in text for _, text in self.said(name)))

    def test_an_unexpected_error_leaves_a_round_that_can_be_undone(self) -> None:
        name = self.plan({**TASK, "test": ""}, {**TASK, "file": "b.py", "test": ""})
        self.answers["opus"] = [python("a = 1"), RuntimeError("bug"), "report"]
        with self.assertLogs("restaurant.kitchen.service", "ERROR"):
            self.approve(name)
        self.assertEqual(len(self.chat(name).rounds), 1)
        self.assertEqual([task.file for task in self.chat(name).plan.tasks], ["b.py"])

    def test_one_round_at_a_time(self) -> None:
        gate = threading.Event()
        one, two = self.plan({**TASK, "test": ""}), self.plan({**TASK, "file": "b.py", "test": ""})
        self.answers["opus"] = lambda asked: gate.wait(10) and python("a = 1") or ""
        self.kitchen.approve(one, self.chat(one).plan.id)
        with self.assertRaises(Refused):
            self.kitchen.approve(two, self.chat(two).plan.id)
        gate.set()
        self.settle(one)
        self.approve(two)

    def test_tasks_can_be_given_to_others(self) -> None:
        name = self.plan(TASK, {**TASK, "file": "b.py"})
        plan = self.chat(name).plan
        self.kitchen.assign(name, plan.id, 1, "gpt")
        self.assertEqual([task.member for task in plan.tasks], ["opus", "gpt"])
        with self.assertRaises(Refused):  # The page still shows the old members.
            self.kitchen.approve(name, plan.id, members=["opus", "opus"])
        self.kitchen.assign(name, plan.id, "check", "sonnet")
        self.kitchen.assign(name, plan.id, None, "qwen4")
        self.assertEqual(([task.member for task in plan.tasks], plan.checker), (["qwen4", "qwen4"], "sonnet"))
        for task, member in ((9, "gpt"), (0, "nobody"), (True, "gpt"), ("0", "gpt")):
            with self.assertRaises(Refused):
                self.kitchen.assign(name, plan.id, task, member)
        self.answers |= {"qwen4": python("a = 1"), "sonnet": "Checked"}
        for task in plan.tasks:
            task.test = ""
        self.approve(name)
        self.assertEqual(self.said(name)[-1], ("Claude Sonnet", "Checked"))

    def test_a_chef_picked_later_takes_over(self) -> None:
        name = self.plan({**TASK, "member": "sonnet", "test": ""}, {**TASK, "file": "b.py", "member": "haiku", "test": ""})
        self.kitchen.assign(name, self.chat(name).plan.id, 1, "haiku")
        self.answers |= {"gpt": [python("a = 1"), "Report"], "haiku": python("b = 1")}
        self.approve(name, chef="gpt")
        self.assertEqual(self.whom("task"), ["gpt", "haiku"])  # The second task was given to Haiku by the user.
        self.assertEqual(self.said(name)[-1], ("GPT-6.3 Astra", "Report"))

    def test_a_plan_can_be_corrected_and_dropped(self) -> None:
        name = self.plan(TASK)
        self.answers["opus"] = Postponed("busy")
        self.send("Make it blue", name, mode="work")
        self.assertEqual(self.chat(name).plan.tasks[0].file, "a.py")  # The old plan is still there.
        self.answers["opus"] = '{"summary": "Which blue?", "tasks": []}'
        self.send("Make it blue", name, mode="work")
        self.assertIsNotNone(self.chat(name).plan)
        self.assertEqual(self.results[-1], service.QUESTION)
        self.kitchen.drop_plan(name)
        self.assertIsNone(self.chat(name).plan)

    def test_closed_in_the_middle(self) -> None:
        name = self.plan(TASK, {**TASK, "file": "b.py"})
        chat = self.chat(name)
        chat.running, chat.plan = chat.plan, None
        chat.running.folder, chat.running.backup, chat.running.trying = str(self.project), ".restaurant/backup/1", "a.py"
        self.write("a.py", "half done")
        chat.queue.append(Request("later", "later", "chat", "opus", [["opus", "later"]]))
        self.kitchen.chats.save(name)
        again = Kitchen(Chats())
        self.assertEqual(again.interrupted, [name])
        chat = again.chats.get(name)
        self.assertEqual((len(chat.plan.tasks), chat.running, len(chat.queue)), (2, None, 1))
        again.undo(name, chat.messages[-1].undo)
        self.assertFalse((self.project / "a.py").exists())

    def test_results_run_and_open(self) -> None:
        name = self.plan({**TASK, "test": ""}, {**TASK, "file": "page/style.css", "test": ""}, {**TASK, "file": "pack/__init__.py", "test": ""},
                         {**TASK, "file": "pack/part.py", "test": ""})
        self.write("page/index.html", "<p>")
        self.answers["opus"] = [python("print('Hello', input())"), python("p {}"), python(""), python("x = 1"), "ok"]
        self.approve(name)
        self.assertEqual(list(self.kitchen.openable(self.chat(name)).values()), [["page/index.html", "a.py"]])
        self.assertEqual(self.kitchen.run_result(name, "a.py", "you\n"), {"ok": True, "output": "Hello you", "late": False, "wants_input": False})
        self.assertTrue(self.kitchen.run_result(name, "a.py", "")["wants_input"])
        for file in ("page/index.html", "pack/part.py", "../x.py"):
            with self.assertRaises(Refused):
                self.kitchen.run_result(name, file, "")


class Stages(KitchenCase):
    ROLES = {"research": "gpt", "plan": "sonnet", "prompts": "haiku", "check": "antigravity"}

    def test_every_stage_has_its_own_member(self) -> None:
        self.answers |= {"gpt": "Fact 7", "sonnet": as_json({**TASK, "test": ""}), "haiku": json.dumps({"tasks": [{"task": "Long text", "test": "import a"}]}),
                         "antigravity": "Checked"}
        name = self.send("Do it", mode="work", roles=self.ROLES)
        plan = self.chat(name).plan
        self.assertEqual((plan.chef, plan.checker, plan.tasks[0].text, plan.research), ("opus", "antigravity", "Long text", ["GPT-6.3 Astra", "Fact 7"]))
        self.assertIn("Fact 7", self.asked[1].text)
        self.answers["opus"] = python("a = 1")
        self.approve(name)
        self.assertEqual(self.said(name)[-1], ("Antigravity", "Checked"))

    def test_rounds_in_different_folders_run_at_the_same_time(self) -> None:
        (self.project / "other").mkdir()
        self.assertTrue(self.kitchen._claim("one", self.project))
        self.assertFalse(self.kitchen._claim("two", self.project / "." ))  # The same folder, written another way.
        self.assertTrue(self.kitchen._claim("two", self.project / "other"))
        self.assertTrue(self.kitchen._changing(self.project))
        self.kitchen._release("one")
        self.assertFalse(self.kitchen._changing(self.project))
        self.kitchen._release("two")

    def test_a_chat_remembers_its_chef_and_roles(self) -> None:
        self.answers |= {"gpt": "Fact", "sonnet": "Hi", "opus": as_json(TASK)}
        name = self.send("Do it", mode="work", roles={"research": "gpt"})
        self.assertEqual(Chats().get(name).choices, {"chef": "opus", "roles": {"research": "gpt"}})
        self.send("Just a question", name, chef="sonnet")  # A chat message changes the chef and keeps the roles of the work.
        self.assertEqual(Chats().get(name).choices, {"chef": "sonnet", "roles": {"research": "gpt"}})

    def test_the_same_research_is_not_done_twice(self) -> None:
        self.answers |= {"gpt": "Fact", "opus": as_json(TASK)}
        name = self.send("Do it", mode="work", roles={"research": "gpt"})
        self.send("Change it", name, mode="work", roles={"research": "gpt"})
        self.assertEqual(self.whom(), ["gpt", "opus", "opus"])

    def test_the_plan_stays_if_nobody_writes_the_texts(self) -> None:
        self.answers |= {"opus": as_json(TASK), "haiku": Postponed("no")}
        name = self.send("Do it", mode="work", roles={"prompts": "haiku"})
        self.assertEqual(self.chat(name).plan.tasks[0].text, "Write a")
        self.assertEqual(self.results, [service.PROBLEM])

    def test_a_stage_without_quota_goes_to_the_backup(self) -> None:
        settings.save(backup_chef="antigravity")
        self.answers |= {"gpt": QuotaExhausted("no"), "antigravity": "Fact", "opus": as_json(TASK)}
        name = self.send("Do it", mode="work", roles={"research": "gpt"})
        self.assertEqual(self.chat(name).plan.research, ["Antigravity", "Fact"])

    def test_whoever_sees_the_photo_describes_it(self) -> None:
        self.answers |= {"opus": "A red car", "antigravity": as_json({**TASK, "member": "antigravity"})}
        self.send("Build this", mode="work", photos=[PHOTO], chef="antigravity", roles={"research": "opus"})
        self.assertEqual([len(asked.given["photos"]) for asked in self.asked], [1, 0])
        self.assertIn("A red car", self.asked[1].text)
        settings.save(hidden_members=[name for name, member in team.known().items() if member.photos])  # Nobody is left who can see it.
        name = self.send("Build this", mode="work", photos=[PHOTO], chef="antigravity")
        self.assertEqual(self.results[-1], service.PROBLEM)
        self.assertIsNone(self.chat(name).plan)

    def test_stages_that_are_not_possible(self) -> None:
        settings.save(hidden_members=["haiku"])
        for roles in ({"dance": "gpt"}, {"plan": "haiku"}, {"plan": "nobody"}, {"research": "qwen4"}, ["plan"]):
            with self.assertRaises(Refused, msg=roles):
                self.kitchen.send(None, "x", mode="work", roles=roles)
        self.patch(servers, "active", lambda: {"exa": {}})
        self.kitchen.send(None, "x", mode="chat", roles={"plan": "haiku"})  # Stages only matter in Work mode.


class Folders(KitchenCase):
    def test_only_folders_known_on_the_computer(self) -> None:
        self.write("x.txt", "x")
        name = self.send("Hello")
        self.assertEqual(self.kitchen.folders(), [{"path": str(self.project), "name": "project"}])
        with self.assertRaises(Refused):
            self.kitchen.set_folder(name, str(self.home))
        own = self.send("No project", folder=None)
        work = paths.WORK / own
        work.mkdir(parents=True)
        (work / "a.txt").write_text("x")
        self.assertIn({"path": str(work), "name": "No project"}, self.kitchen.folders())
        self.kitchen.set_folder(name, str(work))
        self.assertEqual(self.chat(name).folder, str(work))

    def test_a_folder_that_a_chat_already_uses_stays_usable_from_the_phone(self) -> None:
        own = self.home / "Own project"
        own.mkdir()  # Still empty, and written with other slashes than the system's.
        name = self.send("Hello", folder=None)
        self.chat(name).folder = own.as_posix()
        self.kitchen.chats.save(name)
        self.kitchen = Kitchen(Chats())  # After a restart, with nothing chosen in it yet.
        self.assertIn({"path": str(own), "name": "Own project"}, self.kitchen.folders())
        self.kitchen.set_folder(name, own.as_posix())
        self.kitchen.set_folder(name, str(own))
        self.assertNotIn(str(paths.WORK / name), [one["path"] for one in self.kitchen.folders()])  # Its own empty folder isn't offered.

    def test_the_folder_stays_while_a_plan_waits(self) -> None:
        self.write("x.txt", "x")
        name = self.plan(TASK)
        with self.assertRaises(Refused):
            self.kitchen.set_folder(name, str(self.project))


class Store(KitchenCase):
    def test_search(self) -> None:
        self.answers["opus"] = "The capital is ISTANBUL, of course"
        name = self.send("What is the capital?")
        self.assertEqual(self.kitchen.chats.search("ıstanbul"), [{"chat": name, "message": 1, "part": "The capital is ISTANBUL, of course"}])
        self.assertEqual(self.kitchen.chats.search("capital")[0]["message"], 1)
        self.assertEqual(self.kitchen.chats.search("is"), [])

    def test_a_damaged_file_does_not_stop_the_others(self) -> None:
        name = self.send("Hello")
        (paths.CHATS / "broken.json").write_text("{", encoding="utf-8")
        with self.assertLogs("restaurant.chats.store", "WARNING"):
            self.assertEqual([one for one, _ in Chats()], [name])
        self.assertTrue((paths.CHATS / "broken.json").exists())

    def test_changes_are_announced(self) -> None:
        chats = self.kitchen.chats
        name = self.send("Hello")
        version = chats.version
        self.assertEqual(chats.changed_since(version), ([], []))
        threading.Timer(0.2, chats.touch, [name]).start()
        begun = time.monotonic()
        chats.wait(version, 5)
        self.assertLess(time.monotonic() - begun, 3)
        self.assertEqual([one for one, _ in chats.changed_since(version)[0]], [name])
        chats.remove(name)
        self.assertEqual(chats.changed_since(version), ([], [name]))
        self.assertEqual(list(paths.CHATS.glob("*")), [])


if __name__ == "__main__":
    unittest.main()
