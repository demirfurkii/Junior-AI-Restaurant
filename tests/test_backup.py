"""Copies of the chats in a synchronized folder."""
from __future__ import annotations

import json
import os
import time
import unittest
import zipfile
from datetime import datetime
from unittest import mock

from restaurant import backup, paths, settings, storage
from restaurant.backup import DAILY, LIVE, Backup
from restaurant.chats.store import KITCHEN, USER, Chat, Chats, Message
from restaurant.kitchen import project

from .support import JPEG, Case

SECRET = "sign-in-key-Q1w2E3r4"
PHOTO = "0123456789abcdef.jpg"


class BackupCase(Case):
    def setUp(self) -> None:
        super().setUp()
        self.drive = self.home / "drive"
        self.drive.mkdir()
        settings.save(chat_location="drive", drive_folder=str(self.drive))
        storage.write_json(paths.ACCESS, {"computer": SECRET, "home": True})
        messages = [Message(USER, "Hello, how is the oven?", photos=[PHOTO]), Message("Claude Opus", "root password: Abc123!x\nsecond line\nbot 123456789:" + "Aa1-" * 8 + "xyz"),
                    Message(USER, f"the code has {SECRET} in it"), Message("Claude Opus", "Type the password of the server"), Message(USER, "Oven77!"),
                    Message(USER, "Thanks")]
        self.chats = Chats()
        self.chats.add("20261224-120000-abcd", Chat("Oven", "C:/x", messages, 5))
        self.name = "20261224-120000-abcd"
        (paths.CHATS / self.name).mkdir()
        (paths.CHATS / self.name / PHOTO).write_bytes(JPEG)
        self.backup = Backup(self.chats)

    def daily(self):
        return sorted((self.drive / DAILY).glob("*"))

    def look(self, now: float | None = None):
        self.backup.look(now)
        return self.daily()


class Daily(BackupCase):
    def test_passwords_are_hidden(self):
        before = (paths.CHATS / f"{self.name}.json").read_bytes()
        files = self.look()
        self.assertEqual((len(files), self.backup.problem, (paths.CHATS / f"{self.name}.json").read_bytes()), (1, "", before))
        with zipfile.ZipFile(files[0]) as archive:
            (name,) = archive.namelist()
            data = json.loads(archive.read(name))
        text = json.dumps(data)
        for secret in ("Abc123!x", "Q1w2E3r4", "Oven77!"):
            self.assertNotIn(secret, text)
        self.assertEqual((data["title"], len(data["messages"]), data["messages"][1]["text"].split("\n")[1], data["messages"][5]["text"], data["messages"][0]["photos"]),
                         ("Oven", 6, "second line", "Thanks", 1))

    def test_once_a_day(self):
        morning = datetime(2026, 12, 25, 9).timestamp()
        self.assertEqual(len(self.look(morning)), 1)  # It was closed at 4 a.m.; the backup is made as soon as it opens.
        time.sleep(1.1)  # The file names differ by the second.
        self.assertEqual(len(self.look(morning + 3600)), 1)
        self.assertEqual(len(self.look(morning + 18 * 3600)), 1)  # 3 a.m. the next day.
        self.assertEqual(len(self.look(morning + 19 * 3600 + 60)), 2)  # 4:01 a.m.; the old one is still there.

    def test_a_problem_is_shown_and_tried_again(self):
        now = time.time()
        settings.save(drive_folder=str(self.home / "gone"))
        self.look(now)
        self.assertIn("Google Drive", self.backup.state()["problem"])
        settings.save(drive_folder=str(self.drive))
        with mock.patch.object(backup, "write_zip", side_effect=OSError("disk full")):
            self.look(now)
        self.assertEqual(self.backup.state()["problem"], "disk full")
        self.assertEqual(self.look(now + 5), [])
        self.assertEqual((len(self.look(now + backup.AGAIN + 1)), self.backup.problem), (1, ""))


class Live(BackupCase):
    def test_nothing_leaves_the_computer_unless_it_is_wanted(self):
        settings.save(chat_location="computer")
        self.assertEqual((self.look(), list(self.drive.iterdir()), self.backup.state()), ([], [], {"on": False, "last": 0, "problem": ""}))

    def test_changes_go_out_and_another_computer_gets_them(self):
        self.look()
        far, near = self.drive / LIVE, paths.CHATS / f"{self.name}.json"
        copy = far / near.name
        self.assertEqual((self.backup.problem, copy.read_bytes(), (far / self.name / PHOTO).read_bytes()), ("", near.read_bytes(), JPEG))
        self.assertTrue(project.is_hidden(copy))  # No member may read this copy either.
        self.chats.say(self.name, USER, "New")
        os.utime(near, (time.time() + 500,) * 2)  # The clock of this computer is fast.
        self.look()
        self.assertEqual(copy.read_bytes(), near.read_bytes())
        # Another computer: the chat and the photo arrive; the file in Drive stays as it is. A damaged file doesn't stop the others.
        before = copy.read_bytes()
        (far / "20261224-130000-beef.json").write_text("{", encoding="utf-8")
        paths.use(self.home / "second")
        settings.save(chat_location="drive", drive_folder=str(self.drive))
        chats = Chats()
        second = Backup(chats)
        second.look()
        arrived = chats.get(self.name)
        self.assertEqual((arrived.title, arrived.messages[-1].text, (paths.CHATS / self.name / PHOTO).read_bytes()), ("Oven", "New", JPEG))
        self.assertIn("1", second.problem)
        Backup(chats).look()  # The restaurant was opened again.
        self.assertEqual(copy.read_bytes(), before)
        chats.say(self.name, KITCHEN, "from the second one")
        second.look()
        self.assertIn("from the second one", copy.read_text(encoding="utf-8"))

    def test_a_deleted_chat_does_not_come_back(self):
        self.look()
        self.chats.remove(self.name)
        self.backup.forget(self.name)
        self.assertEqual(list((self.drive / LIVE).iterdir()), [])
        paths.CHATS.mkdir(exist_ok=True)
        storage.write_json(self.drive / LIVE / f"{self.name}.json", Chat("Oven", "x", [Message(USER, "a")]).dump())  # Another computer still had it.
        self.look()
        self.assertNotIn(self.name, self.chats)


if __name__ == "__main__":
    unittest.main()
