"""What the members are told and how their plans are read."""
from __future__ import annotations

import json
import unittest

from restaurant import i18n, settings, team
from restaurant.chats.store import Message
from restaurant.errors import Postponed
from restaurant.kitchen import conversation, planning
from restaurant.kitchen import plan as plans
from restaurant.kitchen.conversation import Talk
from restaurant.kitchen.plan import Plan, Task

from .support import Scripted

TASK = {"member": "opus", "file": "a.py", "outcome": "It works", "task": "Write a", "test": "assert 1", "extra": []}


def as_json(*tasks: dict, summary: str = "Done soon") -> str:
    return "```json\n" + json.dumps({"summary": summary, "tasks": list(tasks)}) + "\n```"


class Reading(Scripted):
    def test_a_plan_inside_a_code_block(self) -> None:
        self.write("a.py", "")
        summary, (task, other) = plans.read(as_json(TASK, {**TASK, "file": "new/b.py", "outcome": "x" * 300}), self.project, ["opus"])
        self.assertEqual((summary, task.member, task.text, task.exists, other.exists), ("Done soon", "opus", "Write a", True, False))
        self.assertEqual(len(other.outcome), 201)

    def test_turkish_field_names_are_understood(self) -> None:
        text = '{"ozet": "Oldu", "isler": [{"kime": "opus", "dosya": "a.py", "kisa": "Kısa", "gorev": "Yaz", "test": "", "ek": ["b.py"]}]}'
        summary, (task,) = plans.read(text, self.project, ["opus"])
        self.assertEqual((summary, task.outcome, task.extra), ("Oldu", "Kısa", ["b.py"]))

    def test_field_names_in_the_language_of_the_instructions(self) -> None:
        for language, name in (("en", '"file"'), ("tr", '"dosya"'), ("de", '"file"')):
            i18n.choose(language)
            self.assertIn(name, plans.to_model([{"file": "a"}]))

    def test_bad_plans_are_refused(self) -> None:
        for text in ("no plan", "{}}", as_json({**TASK, "member": "nobody"}), as_json({**TASK, "file": "../x.py"}), as_json({**TASK, "file": "C:/x.py"}),
                     as_json({**TASK, "extra": ["/etc/passwd"]}), as_json({"member": "opus"}), as_json({**TASK, "file": ""}), '{"tasks": [1]}'):
            with self.assertRaises(Postponed, msg=text):
                plans.read(text, self.project, ["opus"])

    def test_a_question_has_no_tasks(self) -> None:
        self.assertEqual(plans.read('{"summary": "Which color?", "tasks": []}', self.project, ["opus"]), ("Which color?", []))

    def test_a_plan_survives_saving(self) -> None:
        plan = Plan("opus", [Task("gpt", "a", "b", "c")], research=["GPT", "note"], changed={"a": "1"})
        self.assertEqual(Plan.load(json.loads(json.dumps(plan.dump() | {"of a later version": 1}))), plan)


class Asking(Scripted):
    def talk(self, request: str = "Hello", **more) -> Talk:
        return Talk(request, more.pop("messages", []), self.project, **more)

    def test_history_starts_at_the_newest_message(self) -> None:
        messages = [Message("user", "oldest"), Message("Claude Opus", "middle"), Message("kitchen", "newest")]
        text = conversation.history(messages, len(conversation.history(messages, 10_000)) - 1)
        self.assertNotIn("oldest", text)
        self.assertLess(text.index("middle"), text.index("newest"))
        self.assertLess(len(conversation.history([Message("user", "x" * 9000)], 10_000)), 6100)

    def test_every_member_can_look_into_the_project(self) -> None:
        self.write("app.py", "print('app')")
        self.write("other.py", "OTHER = 1")
        conversation.reply(team.known()["opus"], self.talk("What does it do?"))
        self.assertEqual(self.asked[-1].given["folder"], self.project)
        self.answers["gpt"] = ['{"read": ["other.py"]}', "It sets OTHER."]
        self.assertEqual(conversation.reply(team.known()["gpt"], self.talk("What does app.py do?")), "It sets OTHER.")
        self.assertIn("print('app')", self.asked[-2].text)
        self.assertNotIn("OTHER = 1", self.asked[-2].text)
        self.assertIn("OTHER = 1", self.asked[-1].text)

    def test_a_member_that_only_asks_for_files_is_stopped(self) -> None:
        self.write("a.py", "")
        self.answers["antigravity"] = '{"read": ["a.py", "b.py"]}'
        with self.assertRaises(Postponed):
            planning.make(team.known()["antigravity"], team.known()["antigravity"], self.talk("Do it"))
        self.assertLessEqual(len(self.asked), 3)

    def test_a_small_model_gets_no_list_of_files(self) -> None:
        self.write("app.py", "print('app')")
        conversation.reply(team.known()["qwen4"], self.talk())
        self.assertNotIn("app.py", self.asked[-1].text)
        conversation.reply(team.known()["qwen4"], self.talk("Explain app.py"))
        self.assertIn("print('app')", self.asked[-1].text)

    def test_photos_go_to_those_who_can_see_them(self) -> None:
        photos = self.home / "photos"
        photos.mkdir()
        (photos / "a.jpg").write_bytes(b"x")
        (photos / "b.local.jpg").write_bytes(b"x")
        conversation.reply(team.known()["opus"], self.talk(photos=[photos / "a.jpg"], photo_folder=photos))
        self.assertIn(str(photos / "a.jpg"), self.asked[-1].text)
        with self.assertRaises(Postponed):
            conversation.reply(team.known()["antigravity"], self.talk(photos=[photos / "a.jpg"], photo_folder=photos))
        # A question about the photo of a moment ago.
        messages = [Message("user", "Look", photos=["a.jpg", "b.local.jpg"]), Message("Claude Opus", "A cat")]
        conversation.reply(team.known()["gemma"], self.talk(messages=messages, photo_folder=photos))
        self.assertEqual([path.name for path in self.asked[-1].given["photos"]], ["a.jpg", "b.local.jpg"])
        conversation.reply(team.known()["gpt"], self.talk(messages=messages, photo_folder=photos))
        self.assertEqual([path.name for path in self.asked[-1].given["photos"]], ["a.jpg"])

    def test_another_chat_is_read_as_information(self) -> None:
        messages = [Message("user", "first secret plan"), Message("Claude Opus", "x" * 9000), Message("user", "y" * 5000)] + [
            Message("user", "z" * 5900) for _ in range(4)]
        for member, whole in (("opus", True), ("gpt", True), ("qwen4", True)):
            conversation.reply(team.known()[member], self.talk(other=("Old chat", messages)))
            self.assertIn("Old chat", self.asked[-1].text)
            self.assertNotIn("first secret plan", self.asked[-1].text)
            self.assertEqual("first secret plan" in self.asked[-1].given["other_chat"], whole)

    def test_the_plan_can_be_made_by_anybody(self) -> None:
        for name in ("opus", "gpt", "antigravity", "qwen4"):
            self.answers[name] = as_json({**TASK, "member": name})
            member = team.known()[name]
            summary, tasks = planning.make(member, member, self.talk("Make a game"))
            self.assertEqual((summary, tasks[0].member), ("Done soon", name))

    def test_who_gets_tasks(self) -> None:
        def offered(chef: str, request: str = "Do it", empty=()) -> set[str]:
            self.answers[chef] = as_json({**TASK, "member": chef})
            planning.make(team.known()[chef], team.known()[chef], self.talk(request), empty=empty)
            return {name for name in team.known() if f"\n- {name}: " in self.asked[-1].text}
        self.assertEqual(offered("opus"), {"opus", "sonnet", "haiku", "gpt", "antigravity", "qwen4", "qwen8", "gemma"})
        self.assertFalse(offered("gpt") & {"opus", "sonnet", "haiku"})  # Most likely Claude's quota is used up.
        self.assertIn("opus", offered("gpt", "@opus writes the tests, you do the rest"))
        self.assertNotIn("antigravity", offered("opus", empty=["google"]))
        settings.save(hidden_members=["gemma"])
        self.assertNotIn("gemma", offered("opus"))
        settings.save(worker="qwen8")  # The winner of the benchmark stands for all local models.
        self.assertEqual(offered("opus"), {"opus", "sonnet", "haiku", "gpt", "antigravity", "qwen8"})
        settings.save(worker="gemma")
        self.assertIn("qwen4", offered("opus"))  # It is turned off, so the others take over.

    def test_the_pending_plan_and_the_research_are_part_of_the_question(self) -> None:
        self.answers["opus"] = as_json(TASK)
        opus = team.known()["opus"]
        planning.make(opus, opus, self.talk("Change it"), Plan("opus", [Task("gpt", "old.py", "o", "The old task")]), found=["GPT", "Fact 1"])
        text = self.asked[-1].text
        for part in ("The old task", "Fact 1", "Change it"):
            self.assertIn(part, text)
        self.assertTrue(self.asked[-1].given["web"])
        planning.make(opus, opus, self.talk("New"), found=["GPT", "Fact 1"])
        self.assertFalse(self.asked[-1].given["web"])

    def test_texts_are_written_by_somebody_else(self) -> None:
        tasks = [Task("opus", "a.py", "A works", "short", chosen=True), Task("gpt", "b.py", "B works", "short")]
        self.answers["gpt"] = json.dumps({"tasks": [{"task": "long a", "test": "assert a"}, {"task": "long b", "test": "", "extra": ["a.py"]}]})
        new = planning.write_texts(team.known()["gpt"], "Claude Opus", tasks, self.talk("Do it"))
        self.assertEqual([(task.member, task.file, task.outcome, task.text, task.test, task.extra, task.chosen) for task in new],
                         [("opus", "a.py", "A works", "long a", "assert a", [], True), ("gpt", "b.py", "B works", "long b", "", ["a.py"], False)])
        self.answers["gpt"] = json.dumps({"tasks": [{"task": "only one"}]})
        with self.assertRaises(Postponed):
            planning.write_texts(team.known()["gpt"], "Claude Opus", tasks, self.talk("Do it"))

    def test_the_report_can_correct_a_stuck_task(self) -> None:
        plan = Plan("opus", [Task("opus", "a.py", "", "Write", "assert 1 == 2")], folder=str(self.project), backup="b", stuck="AssertionError")
        opus = team.known()["opus"]
        self.answers["opus"] = 'The test was wrong.\n```json\n{"task": "Write", "test": "assert 1 == 1"}\n```'
        self.assertEqual(planning.report(opus, plan, "record", self.talk()), ("The test was wrong.", {"test": "assert 1 == 1"}))
        self.answers["opus"] = 'Hm.\n```json\n{"test": "assert ("}\n```'
        self.assertEqual(planning.report(opus, plan, "record", self.talk())[1], {})
        self.answers["qwen4"] = 'Text ```json\n{"test": "x"}\n```'
        self.assertEqual(planning.report(team.known()["qwen4"], plan, "record", self.talk())[1], {})
        self.assertNotIn("AssertionError", self.asked[-1].text)


if __name__ == "__main__":
    unittest.main()
