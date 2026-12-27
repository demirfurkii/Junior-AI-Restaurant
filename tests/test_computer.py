"""Working on the computer in a chat, and what the user has allowed."""
from __future__ import annotations

import json
import sys
import tarfile
import unittest
from pathlib import Path

from restaurant import paths, remote, settings, system
from restaurant.errors import Refused, Stopped
from restaurant.kitchen import computer, service

from .support import Case, wait_for
from .test_kitchen import KitchenCase


def step(kind: str, what: str, **more) -> str:
    return json.dumps({"computer": kind, {"run": "command", "open": "what"}.get(kind, "path"): what, **more})


def never() -> bool:
    return False


class Steps(Case):
    def test_only_a_step_is_a_step(self) -> None:
        self.assertEqual(computer.wanted("```json\n" + step("run", "dir", why="to  look") + "\n```"), computer.Step("run", "dir", "", "to look"))
        for answer in ("Hello", '{"read": ["a.py"]}', step("format", "c:"), step("run", " "), '{"computer": "run"}', '{"computer": ["run"]}', "{broken"):
            self.assertIsNone(computer.wanted(answer), answer)

    def test_commands_really_run(self) -> None:
        well, output = computer.do(computer.Step("run", "echo 'çay \"1\"'"), self.project, never)
        self.assertEqual((well, output), (True, 'çay "1"'))
        self.assertFalse(computer.do(computer.Step("run", "exit 3"), self.project, never)[0])
        where = computer.do(computer.Step("run", "(Get-Location).Path" if system.WINDOWS else "pwd -P"), self.project, never)[1]
        self.assertEqual(Path(where).resolve(), self.project.resolve())

    @unittest.skipUnless(system.WINDOWS, "PowerShell")
    def test_powershell_shows_tables_and_errors(self) -> None:
        self.write("a.txt", "x")
        for text, well, part in (("Get-Item a.txt | Select-Object Name, Length", True, "a.txt"), ("Get-Item missing.txt", False, "missing.txt"), ("'a'; 1/0", False, "a"),
                                 ("'b'; throw 'no'", False, "b"), ("cmd /c 'echo c & exit 4'", False, "c"), ("'d' # a remark", True, "d"), ("if (", False, "ParseException")):
            done = computer.do(computer.Step("run", text), self.project, never)
            self.assertEqual(done[0], well, (text, done))
            self.assertIn(part, done[1])

    def test_stop_ends_a_command(self) -> None:
        with self.assertRaises(Stopped):
            computer.do(computer.Step("run", "sleep 30"), self.project, lambda: True)

    def test_an_unknown_program(self) -> None:
        self.assertFalse(computer.do(computer.Step("open", "no-such-program-here"), self.project, never)[0])

    def test_a_file_that_is_replaced_is_kept(self) -> None:
        self.write("a.txt", "old")
        well, output = computer.do(computer.Step("write", "a.txt", "new"), self.project, never)
        self.assertTrue(well, output)
        self.assertEqual((self.project / "a.txt").read_text(), "new")
        self.assertEqual([one.read_text() for one in (paths.DATA / "replaced").iterdir()], ["old"])
        self.assertEqual(computer.do(computer.Step("read", str(self.project / "a.txt")), self.project, never), (True, "new"))
        self.assertEqual(computer.do(computer.Step("read", "."), self.project, never), (True, "a.txt"))

    def test_the_restaurants_own_keys_stay_closed(self) -> None:
        settings.save(computer="all")
        for one in (("read", str(paths.ACCESS)), ("write", str(paths.SETTINGS)), ("run", f"cat '{paths.SECRETS}'"), ("read", str(paths.DATA)), ("read", ".env")):
            well, output = computer.do(computer.Step(*one), self.project, never)
            self.assertFalse(well, one)
            with self.assertRaises(Refused):
                computer.check(computer.Step(*one), self.project)


class Permission(KitchenCase):
    def setUp(self) -> None:
        super().setUp()
        self.done: list[str] = []
        self.patch(computer, "do", lambda one, folder, stop: (self.done.append(one.what), (True, f"result of {one.what}"))[1])

    def begin(self, *answers: str) -> str:
        self.answers["opus"] = [*answers]
        return self.kitchen.send(None, "Open it", folder=str(self.project))

    def asked_for(self, name: str) -> dict:
        return wait_for(lambda: self.kitchen.asking.get(name))[0].show()

    def test_nothing_happens_before_the_user_allows_it(self) -> None:
        name = self.begin(step("open", "Notes", why="You asked"), "It is open.")
        asked = self.asked_for(name)
        self.assertEqual((asked["by"], asked["kind"], asked["what"], asked["why"]), ("Claude Opus", "open", "Notes", "You asked"))
        self.assertEqual(self.done, [])
        self.kitchen.permit(name, asked["id"], "allow")
        self.settle(name)
        self.assertEqual(self.done, ["Notes"])
        self.assertEqual(self.said(name)[-1], ("Claude Opus", "It is open."))
        self.assertIn("result of Notes", self.asked[-1].text)
        self.assertEqual(self.results, [service.PERMISSION, service.ANSWER])
        self.assertEqual(self.kitchen.asking, {})
        with self.assertRaises(Refused):
            self.kitchen.permit(name, asked["id"], "allow")

    def test_refused(self) -> None:
        name = self.begin(step("run", "rm x"), "Then not.")
        self.kitchen.permit(name, self.asked_for(name)["id"], "deny")
        self.settle(name)
        self.assertEqual((self.done, self.said(name)[-1][1]), ([], "Then not."))

    def test_the_rest_of_the_answer(self) -> None:
        name = self.begin(step("run", "a"), step("run", "b"), "Done.")
        self.kitchen.permit(name, self.asked_for(name)["id"], "rest")
        self.settle(name)
        self.assertEqual(self.done, ["a", "b"])
        self.answers["opus"] = [step("run", "c"), "ok"]
        self.kitchen.send(name, "Again")
        self.kitchen.permit(name, self.asked_for(name)["id"], "deny")  # It is asked again for the next message.
        self.settle(name)
        self.assertEqual(self.done, ["a", "b"])

    def test_everything_is_allowed(self) -> None:
        settings.save(computer="all")
        name = self.begin(step("run", "a"), "Done.")
        self.settle(name)
        self.assertEqual((self.done, self.results), (["a"], [service.ANSWER]))

    def test_turned_off(self) -> None:
        settings.save(computer="off")
        name = self.begin(step("run", "a"))
        self.settle(name)
        self.assertEqual(self.done, [])
        self.assertNotIn('"computer"', self.asked[-1].text)

    def test_stop_while_it_waits(self) -> None:
        name = self.begin(step("run", "a"))
        self.asked_for(name)
        self.kitchen.stop(name)
        self.settle(name)
        self.assertEqual((self.done, self.kitchen.asking), ([], {}))

    def test_the_service_is_free_while_it_waits(self) -> None:
        settings.save(chef="gpt")
        self.answers["gpt"] = [step("run", "a"), "Hello", "Done."]
        first = self.kitchen.send(None, "Do it", folder=str(self.project))
        asked = self.asked_for(first)
        self.assertEqual(self.said(self.send("Hi"))[-1][1], "Hello")
        self.kitchen.permit(first, asked["id"], "allow")
        self.settle(first)
        self.assertEqual(self.said(first)[-1][1], "Done.")

    def test_a_local_model_decides_first(self) -> None:
        self.decided = ['{"computer": "open", "what": "Notes"}'] * 2  # The second time it is the same step, so the answer follows.
        self.answers["qwen4"] = "It is open."
        name = self.kitchen.send(None, "@qwen4 open Notes", folder=str(self.project))
        self.kitchen.permit(name, self.asked_for(name)["id"], "allow")
        self.settle(name)
        self.assertEqual((self.done, self.said(name)[-1][1]), (["Notes"], "It is open."))

    def test_it_ends_at_some_point(self) -> None:
        settings.save(computer="all")
        self.answers["opus"] = lambda asked: step("run", "again")
        name = self.kitchen.send(None, "Go", folder=str(self.project))
        self.settle(name)
        self.assertEqual(len(self.done), computer.MOST)


class Server(Case):
    def test_addresses(self) -> None:
        self.assertEqual(remote.read_address(" root@example.com "), ("root@example.com", 22))
        self.assertEqual(remote.read_address("me@10.0.0.1:2222"), ("me@10.0.0.1", 2222))
        for wrong in ("example.com", "-oProxyCommand=x@y", "a@-b", "a@b;ls", "a@b:0", "a@b:99999", "a b@c", ""):
            with self.assertRaises(Refused, msg=wrong):
                remote.read_address(wrong)

    def test_the_package_and_the_command(self) -> None:
        """ssh is a script here that keeps what it was given."""
        fake, seen = self.write("ssh.py", "import json, pathlib, sys\nhere = pathlib.Path(__file__).parent\n(here / 'line.json').write_text(json.dumps(sys.argv[1:]))\n"
                                          "(here / 'package.tgz').write_bytes(sys.stdin.buffer.read())\n"), self.project
        self.patch(remote, "_ssh", lambda name="ssh": [sys.executable, str(fake)])
        self.patch(remote, "_public_key", lambda: "ssh-ed25519 AAAA")
        self.patch(sys, "stdout", open(self.home / "said.txt", "w", encoding="utf-8"))
        self.addCleanup(sys.stdout.close)
        remote.install("me@example.com:2222")
        line = json.loads((seen / "line.json").read_text())
        self.assertEqual(line[:2] + line[-2:-1], ["-p", "2222", "me@example.com"])
        self.assertIn('restrict,port-forwarding,permitopen=\\"127.0.0.1:8765\\"', line[-1])
        self.assertEqual(settings.load()["server"], "me@example.com:2222")
        with tarfile.open(seen / "package.tgz") as package:
            names = package.getnames()
        self.assertIn("setup/linux.sh", names)
        self.assertIn("restaurant/version.json", names)
        self.assertEqual([name for name in names if "data" in name.split("/")[0] or "__pycache__" in name or name.endswith("salon.json")], [])


if __name__ == "__main__":
    unittest.main()
