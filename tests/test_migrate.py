"""The data of versions 1 to 6."""
from __future__ import annotations

import hashlib
import json
import unittest

from restaurant import i18n, migrate, paths, settings, storage, system, team
from restaurant.chats.store import KITCHEN, USER, Chats
from restaurant.server.access import COMPUTER, Access

from .support import JPEG, Case

NAME = "20261224-120000-abcd"


class Migration(Case):
    def setUp(self) -> None:
        super().setUp()
        self.root = self.home / "program"
        self.old = self.root / "restoran"
        self.patch(paths, "ROOT", self.root)
        work = self.old / "isler" / NAME
        work.mkdir(parents=True)
        (work / "game.html").write_text("<p>", encoding="utf-8")
        (self.old / "sohbetler" / NAME).mkdir(parents=True)
        (self.old / "sohbetler" / NAME / "0123456789abcdef.yerel.jpg").write_bytes(JPEG)
        task = {"kime": "sonnet", "dosya": "game.html", "kisa": "A game", "gorev": "Write a game", "test": None, "ek": ["a.py"], "var": True, "secildi": True}
        self.put("ayar.json", {"dil": "tr", "ad": "Mutfak", "sef": "opus", "yedek_sef": "gpt", "gizli_uyeler": ["haiku"], "efor": {"opus": "high"}, "eklentiler": {"caveman": False},
                               "sohbet_yeri": "drive", "unknown": 1})
        self.put("modeller.json", {"sol": {"isim": "Sol", "tur": "danisman", "model": "gpt-sol", "seviye": ["low"], "var": True}})
        self.put(f"sohbetler/{NAME}.json", {
            "baslik": "Oyun", "klasor": str(work), "zaman": 5, "arsiv": True,
            "gecmis": [["Sen", "Yap", {"foto": ["0123456789abcdef.yerel.jpg"], "oku": {"ad": "Başka", "kime": "Claude Opus", "disari": True}}],
                       ["Claude Opus", "Plan"], ["Mutfak", "Bitti", {"geri": "t1", "ton": "iyi"}]],
            "plan": {"no": "p1", "sef": "opus", "isler": [task]}, "geri": {"t1": {"klasor": str(work), "yedek": "yedek-1", "degisen": {"game.html": "x"}}},
            "sira": [{"id": "s1", "metin": "sonra", "istek": "sonra", "kip": "is", "sef": "opus", "hedef": [["opus", "sonra"]], "roller": {"arastirma": "gpt"}}]})
        self.put("sohbetler/20261224-130000-beef.json", {"gecmis": "broken"})
        self.keys = {"pc": "the key of the computer 123456", "telefon": "the key of the phones 1234567"}

    def put(self, name: str, data: dict) -> None:
        storage.write_json(self.old / name, data)

    def take_over(self, **access) -> Access:
        self.put("salon.json", {**self.keys, "acik": True, "dis": "home.example.ts.net", **access})
        self.before = {path: path.read_bytes() for path in self.root.rglob("*") if path.is_file()}
        self.assertTrue(migrate.is_needed())
        self.counts = migrate.run()
        self.assertTrue(migrate.is_needed())  # Until the new version has shown its page.
        migrate.confirm()
        self.assertFalse(migrate.is_needed())
        self.assertEqual({path: path.read_bytes() for path in self.before}, self.before)  # The old files stay as they are.
        return Access()

    def test_settings(self):
        self.take_over()
        new = settings.load()
        self.assertEqual({name: new[name] for name in ("language", "name", "chef", "backup_chef", "hidden_members", "effort", "addons", "chat_location", "setup_done")}, {
            "language": "tr", "name": "Mutfak", "chef": "opus", "backup_chef": "gpt", "hidden_members": ["haiku"], "effort": {"opus": "high"}, "addons": {"caveman": False},
            "chat_location": "drive", "setup_done": True})
        self.assertEqual(i18n.code(), "tr")
        team.load()
        self.assertEqual((team.known()["sol"].name, team.known()["sol"].service, team.known()["sol"].photos), ("Sol", "openai", True))

    def test_chats(self):
        self.take_over()
        self.assertEqual(self.counts, {"chats": 1, "skipped": 1})
        chat = Chats().get(NAME)
        self.assertEqual([(message.by, message.text) for message in chat.messages], [(USER, "Yap"), ("Claude Opus", "Plan"), (KITCHEN, "Bitti")])
        self.assertEqual((chat.title, chat.time, chat.archived, chat.folder), ("Oyun", 5, True, str(paths.WORK / NAME)))
        first = chat.messages[0]
        self.assertEqual((paths.CHATS / NAME / first.photos[0]).read_bytes(), JPEG)
        self.assertTrue(first.photos[0].endswith(".local.jpg"))
        self.assertEqual(first.read, {"title": "Başka", "by": "Claude Opus", "outside": True})
        self.assertEqual((chat.messages[2].undo, chat.messages[2].tone, chat.rounds["t1"].folder), ("t1", "good", chat.folder))
        self.assertEqual((paths.WORK / NAME / "game.html").read_text(encoding="utf-8"), "<p>")
        (task,) = chat.plan.tasks
        self.assertEqual((chat.plan.chef, task.member, task.file, task.outcome, task.text, task.extra, task.chosen), ("opus", "sonnet", "game.html", "A game", "Write a game", ["a.py"], True))
        (waiting,) = chat.queue
        self.assertEqual((waiting.mode, waiting.targets, waiting.roles, waiting.to_chef), ("work", [["opus", "sonra"]], {"research": "gpt"}, True))

    def test_whoever_was_signed_in_stays_signed_in(self):
        salt = "00" * 16
        password = {"tuz": salt, "ozet": hashlib.scrypt(b"a long old password", salt=bytes.fromhex(salt), n=2**15, r=8, p=1, maxmem=2**26).hex()}
        access = self.take_over(sifre=password, bildirim=12345, aboneler=[{"adres": "https://web.push.apple.com/x", "telefon": "k", "kimlik": "a", "kok": "https://home.example.ts.net"}])
        self.assertEqual((access.who(self.keys["pc"], True), access.who(self.keys["telefon"], False)), (COMPUTER, "earlier"))
        self.assertEqual((access.home, access.internet, access.push_key(), len(access.subscriptions())), (True, "home.example.ts.net", 12345, 1))
        self.assertNotIn(self.keys["telefon"], paths.ACCESS.read_text(encoding="utf-8"))
        access.open_door()
        self.assertTrue(access.who(access.enter_with_password("a long old password", "New phone"), False))

    def test_the_old_version_came_back_in_between(self):
        """The new version was taken back at its first start. At the second one the chats are newer and the files too."""
        self.put("salon.json", self.keys)
        migrate.run()
        chat = storage.read_json(self.old / f"sohbetler/{NAME}.json")
        self.put(f"sohbetler/{NAME}.json", {**chat, "gecmis": [*chat["gecmis"], ["Sen", "Bir şey daha"]]})
        (self.old / "isler" / NAME / "game.html").write_text("<p>newer", encoding="utf-8")
        self.assertTrue(migrate.is_needed())
        migrate.run()
        self.assertEqual(Chats().get(NAME).messages[-1].text, "Bir şey daha")
        self.assertEqual((paths.WORK / NAME / "game.html").read_text(encoding="utf-8"), "<p>newer")

    def test_the_autostart_opens_the_new_version(self):
        for on, wanted in ((True, [True]), (False, []), (None, [])):
            changed = []
            self.patch(system, "autostart", lambda new=None, on=on, changed=changed: changed.append(new) if new is not None else on)
            self.put("salon.json", self.keys)
            migrate.run()
            self.assertEqual(changed, wanted)

    def test_a_password_left_behind_by_an_old_test_is_dropped(self):
        salt = "11" * 16
        known = {"tuz": salt, "ozet": hashlib.scrypt(migrate._TEST_PASSWORDS[0].encode(), salt=bytes.fromhex(salt), n=2**15, r=8, p=1, maxmem=2**26).hex()}
        self.assertFalse(self.take_over(sifre=known).has_password)

    def test_without_old_data(self):
        for file in list(self.old.rglob("*.json")):
            file.unlink()
        (self.old / "sohbetler" / NAME / "0123456789abcdef.yerel.jpg").unlink()
        for folder in ("sohbetler/" + NAME, "sohbetler"):
            (self.old / folder).rmdir()
        self.assertFalse(migrate.is_needed())

    def test_the_result_can_be_read_back(self):
        self.take_over()
        data = json.loads((paths.CHATS / f"{NAME}.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json.dumps(Chats().get(NAME).dump())), data)


if __name__ == "__main__":
    unittest.main()
