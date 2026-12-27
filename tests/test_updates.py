"""New versions. Nothing here goes online or touches this copy of the program."""
from __future__ import annotations

import hashlib
import io
import json
import time
import unittest
import zipfile
from unittest import mock

from restaurant import paths, storage, updates
from restaurant.errors import Refused

from .support import Case

# A key only for these tests; it has nothing to do with the release key.
N = int("f20398c98328844d24def0ceff399cf6316bb14686fb46478976e63aeb1fe203f07b2fe83e8d1e8afb3b0e2aec03d10df732"
        "f49d348f1c82ad722dc5641999bc0c8c778325aa0f58baf961680af89636b5f2fb7a40c0e0ffdd6c689654bedcb64130cd7f"
        "812cbdc4ee7a6c33ab346f5f35293062d68e826e6baf2b4ad15cd863", 16)
D = int("75dfaa9afb76d079826bd37dfe716131c8005be7adf6d4d422eff652dc123b530fddf0077defdde0735ce019a7ba7428092e"
        "9855b933baff2adb61cfb26185ae4f30c7f0daf791075931badbb1958ddaf4526515e633057891f91894647e6f4917b19c2a"
        "5ac878212d0ba84c4f57fad4e84ce835bb4b05f463f3b64b1549e69", 16)
OPENSSL = ("0a8ef22ef296f614136187cbeaa2bb73bde8607a8da8006c2e7704809f78e94aeba5bb6da15fa83832cab4d0f5a6e7a11a6c"
           "f8e8c7b3587ad0262e7caec86ae440b5d2ff615114a1b758f28acffc8801da618ddd768e27a88294ce8bde1fc3df2861be40"
           "2bb9c3b423f8d1f674b51610e7fe9536da9ede7bc2b62d606799f250")

PUBLISHED = ('{"no": 6, "tarih": "2026-12-27", "not": "Fixed: when a task\'s own test was wrong, Continue ran into the same error '
             'again and again. Now the chef corrects the test in the plan; open the task to check it, then press Continue.", '
             '"not_tr": "Düzeltme: bir işin kendi testi yanlışsa Devam et hep aynı hataya takılıyordu. Artık şef testi planda '
             'düzeltiyor; işi açıp bak, sonra Devam et\'e bas.", "ozet": '
             '"8f38c735c66a9241968508e06ae7d0020a7c016744a88599641bd45b7f8830e8"}'
             "\n"
             "51ce4f13187f0740c0f6c536dd022a15eaf46e1fcdca7ddc626794deaeda4c44d5c6c615d5d5ca4e33e79b665f8702708268be8b0ad3f81858af6f4fe16d6f126e"
             "2492cdb763935c7085d9ea3e84c57baaf5253b31cca18a1495be0f528965cd9bec72ff6c421fb6d1f77025b38d2dfa8b24b7e881c59cde5ee9a022ffdb2e4b577a"
             "7c96a4a2d461e172a362183440c69d02527e3eb7c2cf897bf50edb2d304c6acaf4c67a8af860de99306fafca4732b504b8d58d7d32ce2e215904c8f9ad167beaca"
             "1a6b2752d488c2264bdf9ee950fe0aab145b5068003c3a4adab51a16f6e0d1778b0ce85f2fe6236c07527f04abd7d567282b6d4434a957ac8931e873663f4ed98c"
             "8ef8d4cba3908cd1bbc032a884a3374c1a5a9a3976e8143f6ba5b9c23ef4225c7150d5ba028f7c0a25e285f5b0e7323cffeeda654d15f7fb179e40791580acd571"
             "e8b4fe948b13e63af37a31975591538483e20fc8d83a646cea6e87537c9fe5a7f03794274c776d46c31b934162cd0946215af809ed19428172e34d").encode()


class Updates(Case):
    def setUp(self) -> None:
        super().setUp()
        self.root = self.home / "Çığ program"
        self.put({"restaurant/version.json": '{"number": 7, "date": "d", "note": "n"}', "restaurant/app.py": "old", "data/settings.json": "mine"})
        self.patch(paths, "ROOT", self.root)
        self.patch(paths, "VERSION", self.root / "restaurant/version.json")
        self.patch(updates, "_KEY", N)
        self.patch(updates, "_try_start", lambda: None)
        self.fetched: list[str] = []
        self.patch(updates.system, "download", self.download)
        updates._version.cache_clear()
        self.addCleanup(updates._version.cache_clear)
        self.publish(8)

    def put(self, files: dict[str, str]) -> None:
        for name, text in files.items():
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text(text, encoding="utf-8")

    def read(self, name: str) -> str:
        return (self.root / name).read_text(encoding="utf-8")

    def publish(self, number: int, code: str = "new", **more: str) -> None:
        files = {"restaurant/extra.py": "extra", "restaurant/app.py": code, "restaurant/version.json": json.dumps({"number": number}), **more}
        with zipfile.ZipFile(package := io.BytesIO(), "w") as archive:
            for name, text in files.items():
                archive.writestr("Junior-AI-Restaurant/" + name, text)
        about = json.dumps({"no": number, "ozet": hashlib.sha256(package.getvalue()).hexdigest(), "note": "n"}).encode()
        self.online: dict | Exception = {updates.MANIFEST: about + b"\n%x\n" % pow(updates.block(about), D, N), updates.PACKAGE: package.getvalue()}

    def download(self, url: str, seconds: int, limit: int = 0) -> bytes:
        name = url.removeprefix(updates.ADDRESS)
        self.fetched.append(name)
        if isinstance(self.online, Exception):
            raise self.online
        return self.online[name]

    def prepare(self, **more) -> int:
        self.fetched.clear()
        result = updates.prepare(**more)
        self.assertEqual(self.read("data/settings.json"), "mine")
        return result

    def problem(self) -> str:
        return updates.state()["problem"]

    def test_a_new_version_is_installed_once(self):
        self.assertEqual((self.prepare(), self.read("restaurant/app.py"), self.read("restaurant/extra.py"), updates.on_trial()), (8, "new", "extra", 8))
        updates.confirm()
        self.assertEqual((updates.current()["number"], self.problem(), updates.on_trial()), (8, "", 0))
        self.assertEqual((self.prepare(), self.fetched), (0, [updates.MANIFEST]))
        self.publish(7, "older")
        self.assertEqual((self.prepare(), self.read("restaurant/app.py")), (0, "new"))

    def test_files_the_new_version_no_longer_has(self):
        self.put({"restaurant/web/old.js": "gone", "restaurant/__pycache__/app.pyc": "cache", "restoran/salon.json": "mine", "notes.txt": "mine"})
        self.assertEqual((self.prepare(), (self.root / "restaurant/web/old.js").exists()), (8, False))
        self.assertEqual((self.read("restoran/salon.json"), self.read("notes.txt")), ("mine", "mine"))
        updates.undo()
        self.assertEqual((self.read("restaurant/web/old.js"), (self.root / "restaurant/extra.py").exists()), ("gone", False))

    def test_a_version_that_does_not_start_is_taken_back(self):
        self.prepare()
        self.assertEqual((self.prepare(), self.fetched), (7, []))  # It never showed its page; the next start brings the old one back.
        self.assertEqual((self.read("restaurant/app.py"), (self.root / "restaurant/extra.py").exists(), updates.current()["number"]), ("old", False, 7))
        self.assertIn("8", self.problem())
        self.assertEqual((self.prepare(), self.fetched), (0, [updates.MANIFEST]))  # Not again at every start...
        self.assertIn("8", self.problem())
        with mock.patch.object(updates.time, "time", return_value=time.time() + 90_000):  # ...but once more the next day.
            self.assertEqual(self.prepare(), 8)
        updates.undo()
        self.publish(9, "repaired")
        self.assertEqual((self.prepare(), self.read("restaurant/app.py"), self.problem()), (9, "repaired", ""))

    def test_a_version_that_fails_its_test_start_is_never_used(self):
        with mock.patch.object(updates, "_try_start", side_effect=RuntimeError("broken")):
            self.assertEqual((self.prepare(), self.read("restaurant/app.py"), updates.on_trial()), (0, "old", 0))
        self.assertTrue(self.problem())

    def test_a_file_that_cannot_be_written(self):
        real = updates._write

        def half(files):
            real(dict(list(files.items())[:2]))
            raise PermissionError("in use")
        with mock.patch.object(updates, "_write", side_effect=[mock.DEFAULT], wraps=None) as written:
            written.side_effect = lambda files: half(files) if written.call_count == 1 else real(files)
            self.assertEqual((self.prepare(), self.read("restaurant/app.py"), self.read("restaurant/version.json")), (0, "old", '{"number": 7, "date": "d", "note": "n"}'))
        self.assertIn("in use", self.problem())

    def test_only_signed_versions(self):
        real = dict(self.online)
        about, signature = real[updates.MANIFEST].strip().rsplit(b"\n", 1)
        for text in (about.replace(b'"no": 8', b'"no": 9') + b"\n" + signature, about + b"\n1", about + b"\n", about, b"", b"<html>sign in</html>"):
            self.online = {**real, updates.MANIFEST: text}
            self.assertEqual((self.prepare(), self.fetched, bool(self.problem())), (0, [updates.MANIFEST], True))
            with self.assertRaises(Refused):
                updates.available()
        self.online = {**real, updates.PACKAGE: real[updates.PACKAGE][:-1]}
        self.assertEqual((self.prepare(), self.read("restaurant/app.py"), bool(self.problem())), (0, "old", True))

    def test_the_signature_is_the_one_of_openssl(self):
        about = '{"no": 7, "not": "Çığ"}'.encode()
        self.assertEqual(updates.verify(about + b"\n" + OPENSSL.encode())["no"], 7)
        self.assertEqual(f"{pow(updates.block(about), D, N):0{len(OPENSSL)}x}", OPENSSL)

    def test_the_users_files_are_never_part_of_a_version(self):
        for name in ("data/settings.json", "../outside.txt", "/x", ".git/config", "a b"):
            self.publish(8, **{name: "x"})
            self.assertEqual((self.prepare(), self.read("restaurant/app.py")), (0, "old"), name)

    def test_without_internet(self):
        self.online = ConnectionError(6, "")
        with mock.patch.object(updates.time, "sleep") as slept:
            self.assertEqual((self.prepare(), slept.call_count), (0, 0))
            self.assertEqual((self.prepare(patient=True), len(self.fetched)), (0, 3))  # The computer has just started; the network may still come.
            self.online = ConnectionError(22, "curl 22")
            self.assertEqual((self.prepare(patient=True), len(self.fetched)), (0, 1))
        self.assertIn("curl 22", self.problem())

    def test_copies_that_do_not_update_themselves(self):
        with mock.patch.dict("os.environ", {"JUNIOR_NO_UPDATE": "1"}):
            self.assertEqual((self.prepare(), self.fetched), (0, []))
        (self.root / ".git").mkdir()
        self.assertEqual((self.prepare(), self.fetched, updates.state()["automatic"]), (0, [], False))
        with self.assertRaises(Refused):
            updates.available()


class RealKey(unittest.TestCase):
    def test_a_published_version_is_accepted(self):
        """The note that went online with version 6. If the key here were wrong, no copy would ever get an update again."""
        self.assertEqual(updates.verify(PUBLISHED)["no"], 6)
        with self.assertRaises(ValueError):
            updates.verify(PUBLISHED.replace(b'"no": 6', b'"no": 7'))


class Files(Case):
    def test_json_is_never_half_written(self):
        path = self.home / "a.json"
        storage.write_json(path, {"a": "ğ"})
        with mock.patch.object(storage.os, "replace", side_effect=OSError("full")), self.assertRaises(OSError):
            storage.write_json(path, {"a": "b"})
        self.assertEqual(storage.read_json(path), {"a": "ğ"})
        self.assertEqual(storage.read_json(self.home / "none.json", 5), 5)
        path.write_text("{", encoding="utf-8")
        with self.assertRaises(ValueError):
            storage.read_json(path, 5)


if __name__ == "__main__":
    unittest.main()
