"""Skills and MCP servers the user adds."""
from __future__ import annotations

import io
import json
import sys
import threading
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from restaurant import paths, secretstore, storage, team
from restaurant.errors import Postponed, Refused
from restaurant.plugins import install, mcp, servers, skills

from .support import Case

SKILL = "---\nname: Pizza Maker\ndescription: >\n  Use it for\n  everything about pizza.\n---\n\n# Steps\nHeat the oven.\n"
# A small MCP server for these tests. "old" speaks only the handshake version, "new" only the current one.
PROGRAM = '''
import json, sys
kind = sys.argv[1]
print("a line that isn't JSON", flush=True)
for line in sys.stdin:
    asked = json.loads(line)
    if "id" not in asked:
        continue
    method, given = asked["method"], asked.get("params", {})
    answer = {"jsonrpc": "2.0", "id": asked["id"]}
    modern = "io.modelcontextprotocol/protocolVersion" in given.get("_meta", {})
    if kind == "dies":
        sys.exit()
    if kind == "new" and not modern or kind == "old" and method == "server/discover":
        answer["error"] = {"code": -32601, "message": "Method not found"}
    elif method == "initialize":
        answer["result"] = {"protocolVersion": "2025-06-18", "capabilities": {}, "serverInfo": {"name": "t", "version": "1"}}
    elif method == "server/discover":
        answer["result"] = {"supportedVersions": ["2026-07-28"], "capabilities": {"tools": {}}}
    elif method == "tools/list":
        first = "cursor" not in given
        answer["result"] = {"tools": [{"name": "add" if first else "env", "description": "d", "inputSchema": {"type": "object"}}]} | ({"nextCursor": "2"} if first else {})
    elif given["name"] == "env":
        import os
        answer["result"] = {"content": [{"type": "text", "text": os.environ.get("TOKEN", "none") + os.environ.get("OPENAI_API_KEY", "")}]}
    elif given["arguments"].get("fail"):
        answer["result"] = {"isError": True, "content": [{"type": "text", "text": "no"}]}
    else:
        answer["result"] = {"content": [{"type": "text", "text": str(sum(given["arguments"]["numbers"]))}, {"type": "image", "data": ""}]}
    print(json.dumps(answer), flush=True)
'''


class Reading(Case):
    def test_what_the_user_may_type(self):
        for text, name, entry in (
                ("https://mcp.example.com/mcp", "example", {"url": "https://mcp.example.com/mcp", "values": {}}),
                ("npx -y @scope/thing@1.2 --flag", "thing", {"command": "npx", "args": ["-y", "@scope/thing@1.2", "--flag"], "values": {}}),
                ("C:\\tools\\it.exe -x", "it", {"command": "C:\\tools\\it.exe", "args": ["-x"], "values": {}}),
                ('{"mcpServers": {"My Tool": {"command": "uvx", "args": ["t"], "env": {"KEY": "1"}}}}', "my-tool", {"command": "uvx", "args": ["t"], "values": {"KEY": "1"}}),
                ('{"mcp": {"t": {"command": ["npx", "t"], "environment": {}}}}', "t", {"command": "npx", "args": ["t"], "values": {}}),
                ('{"url": "https://x.example/mcp", "headers": {"Authorization": "a"}}', "plugin", {"url": "https://x.example/mcp", "values": {"Authorization": "a"}})):
            self.assertEqual(servers.read(text), {name: entry}, text)
        for text in ("", "{", '{"a": {"b": 1}}', "http://192.168.1.5.evil.example/mcp", '"'):
            with self.assertRaises(Refused, msg=text):
                servers.read(text)

    def test_the_top_of_a_skill(self):
        self.assertEqual(skills.parse(SKILL), ({"name": "Pizza Maker", "description": "Use it for everything about pizza."}, "# Steps\nHeat the oven."))
        self.assertEqual(skills.parse("---\nname: 'it''s'\n---\nx"), ({"name": "it's"}, "x"))
        self.assertEqual(skills.parse("only text"), ({}, "only text"))


class Installing(Case):
    def setUp(self) -> None:
        super().setUp()
        self.source = self.home / "plugin"
        for name, text in {"skills/pizza/SKILL.md": SKILL, "skills/pizza/oven.md": "450 °C", "skills/pizza/run.py": "raise SystemExit", "skills/empty/SKILL.md": "---\n---\n",
                           ".mcp.json": json.dumps({"near": {"command": "npx", "args": ["near"], "env": {"API_KEY": "<your key>", "MODE": "a"}},
                                                    "inside": {"command": "node", "args": ["${CLAUDE_PLUGIN_ROOT}/x.js"]}})}.items():
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def test_catalog_requires_a_choice(self):
        self.assertEqual(len(install.CATALOG), 16)
        with self.assertRaises(Refused):
            install.catalog_offer("../unknown")
        tree = {"sha": "a"*40, "tree": [{"mode":"100644","path":"skills/hallmark/SKILL.md"},
                                        {"mode":"100644","path":"skills/../SKILL.md"}]}
        with mock.patch.object(install, "get_json", return_value=(200,tree)), mock.patch.object(install,"_download",return_value=SKILL.encode()) as download:
            offer = install.catalog_offer("Hallmark")
            self.assertEqual([s["folder"] for s in offer["skills"]], ["hallmark"])
            download.assert_not_called()
            install.add(offer["token"], ["hallmark"], [])
            self.assertIn("a"*40, download.call_args.args[0])
            self.assertEqual(skills.called("/tasarım"), ["hallmark"])
            self.assertEqual(skills.added()["hallmark"].way, "off")

    def test_from_a_folder(self):
        offer = install.look(str(self.source))
        self.assertEqual([(skill["name"], skill["folder"], skill["files"]) for skill in offer["skills"]], [("pizza-maker", "skills/pizza", 3)])
        (server,) = offer["servers"]  # The other one needs a file of the plugin.
        self.assertEqual((server["name"], [(need["name"], need["filled"]) for need in server["needs"]]), ("near", [("API_KEY", False), ("MODE", True)]))
        self.assertNotIn("entry", server)
        self.assertEqual((skills.added(), servers.saved()), ({}, {}))  # Looking adds nothing.
        done = install.add(offer["token"], ["skills/pizza"], ["near"], {"near": {"API_KEY": " secret-key-12345 "}})
        self.assertEqual(done, {"skills": ["pizza-maker"], "servers": ["near"]})
        self.assertEqual(skills.added()["pizza-maker"].text(), "# Steps\nHeat the oven.")
        self.assertEqual(servers.active(), {"near": {"command": "npx", "args": ["near"], "env": {"API_KEY": "secret-key-12345", "MODE": "a"}}})
        self.assertNotIn("secret-key-12345", (paths.PLUGINS / "servers.json").read_text(encoding="utf-8"))
        with self.assertRaises(Refused):
            install.add(offer["token"], [], [])  # Used up.
        servers.switch("near", False)
        self.assertEqual(servers.active(), {})
        servers.remove("near")
        self.assertEqual((servers.saved(), secretstore.get("mcp:near:API_KEY")), ({}, ""))

    def test_a_short_word_of_the_users_own_calls_the_skill_too(self):
        install.add(install.look(str(self.source))["token"], ["skills/pizza"], [])
        skills.store("oven", {"title": "Oven", "description": "", "way": "off", "source": "x"})
        skills.set_short("pizza-maker", "/Hamur-Açma")
        self.assertEqual(skills.added()["pizza-maker"].short, "hamur-acma")
        self.assertEqual(skills.called("Do it /hamur-açma and /HAMUR-ACMA, then /pizza-maker and /oven, not a/hamur-acma"), ["pizza-maker", "oven"])
        for taken in ("oven", "Pizza-Maker", "hamur-acma", "antialgorithm", "two words", "ş" * 31):  # Another skill's name or word.
            with self.assertRaises(Refused, msg=taken):
                skills.set_short("oven" if taken in ("Pizza-Maker", "hamur-acma") else "pizza-maker", taken)
        skills.set_short("pizza-maker", "")
        self.assertEqual(skills.called("/hamur-acma"), [])
        skills.set_short("oven", "hamur-acma")  # Free again.

    def test_from_a_zip_file_only_safe_names_are_unpacked(self):
        with zipfile.ZipFile(data := io.BytesIO(), "w") as archive:
            archive.writestr("top/SKILL.md", SKILL)
            for name in ("../outside.txt", "/absolute.txt", "top/../../up.txt", "C:/drive.txt", "top/.git/config"):
                archive.writestr(name, "x")
            link = zipfile.ZipInfo("top/link")
            link.external_attr = 0o120777 << 16
            archive.writestr(link, "/etc/passwd")
        file = self.home / "it.zip"
        file.write_bytes(data.getvalue())
        offer = install.look(str(file))
        self.assertEqual([(skill["name"], skill["files"]) for skill in offer["skills"]], [("pizza-maker", 1)])
        self.assertEqual([path.name for path in self.home.rglob("*.txt")], [])
        file.write_bytes(b"not a zip")
        with self.assertRaises(Refused):
            install.look(str(file))

    def test_from_github(self):
        with zipfile.ZipFile(data := io.BytesIO(), "w") as archive:
            archive.writestr("repo-main/skills/a/SKILL.md", SKILL)
            archive.writestr("repo-main/other/SKILL.md", SKILL.replace("Pizza Maker", "Other"))
        fetched = []
        self.patch(install, "_download", lambda url: fetched.append(url) or data.getvalue())
        self.assertEqual(len(install.look("owner/repo")["skills"]), 2)
        offer = install.look("https://github.com/owner/repo/tree/main/skills/a")
        self.assertEqual([skill["name"] for skill in offer["skills"]], ["pizza-maker"])
        self.assertEqual(fetched, ["https://codeload.github.com/owner/repo/zip/HEAD", "https://codeload.github.com/owner/repo/zip/main"])
        with self.assertRaises(Refused):
            install.look("https://github.com/owner/repo/tree/main/../..")
        install.add(offer["token"], ["."], [])
        again = install.look("owner/repo")
        self.assertEqual(install.add(again["token"], ["skills/a"], [])["skills"], ["pizza-maker-2"])  # Same name, another place.

    def test_a_skill_in_a_prompt(self):
        install.add(install.look(str(self.source))["token"], ["skills/pizza"], [])
        text, folders = skills.for_prompt(opens_files=False)
        self.assertIn("Use it for everything about pizza.", text)
        self.assertNotIn("Heat the oven", text)
        self.assertEqual(folders, [])
        self.assertEqual(skills.called("please /pizza-maker, not a/b or http://x/pizza-maker"), ["pizza-maker"])
        self.assertIn("Heat the oven", skills.for_prompt(["pizza-maker"])[0])
        self.assertEqual(skills.read_for("skills/pizza-maker/oven.md"), "450 °C")
        for wrong in ("skills/pizza-maker/../../../settings.json", "skills/other/SKILL.md", "skills/pizza-maker/none"):
            self.assertIsNone(skills.read_for(wrong))
        skills.set_way("pizza-maker", "off")
        self.assertEqual(skills.for_prompt()[0], "")
        install.remove_skill("pizza-maker")
        self.assertEqual((skills.added(), (skills.folder() / "pizza-maker").exists()), ({}, False))

    def test_the_public_registry(self):
        listed = [{"server": {"name": "io.example/web", "description": "d", "remotes": [{"type": "streamable-http", "url": "https://web.example/mcp",
                                                                                       "headers": [{"name": "Authorization", "isRequired": True, "description": "Key"}]}]}},
                  {"server": {"name": "io.example/pack", "packages": [{"registryType": "npm", "identifier": "@a/pack", "version": "1.0", "transport": {"type": "stdio"}}]}},
                  {"server": {"name": "io.example/box", "packages": [{"registryType": "oci", "identifier": "ghcr.io/a/box:2", "transport": {"type": "stdio"},
                                                                     "environmentVariables": [{"name": "TOKEN", "isRequired": True}]}]}},
                  {"server": {"name": "io.example/strange", "packages": [{"registryType": "mcpb", "identifier": "x", "transport": {"type": "stdio"}}]}}, {"server": {}}]
        self.patch(install, "get_json", lambda url: (200, {"servers": listed}))
        found = {server["name"]: server for server in install.search("web")["servers"]}
        self.assertEqual({name: server["where"] for name, server in found.items()}, {
            "web": "https://web.example/mcp", "pack": "npx -y @a/pack@1.0", "box": "docker run -i --rm -e TOKEN ghcr.io/a/box:2"})
        self.assertEqual(found["web"]["needs"], [{"name": "Authorization", "about": "Key", "filled": False}])
        self.patch(install, "get_json", mock.Mock(side_effect=OSError("offline")))
        with self.assertRaises(Postponed):
            install.search("web")

    def test_suggestions_that_are_there_already_are_left_out(self):
        first = install.suggested()
        self.assertEqual(len(first["servers"]), len(servers.SUGGESTED))
        install.add(first["token"], [], ["context7"])
        self.assertNotIn("context7", [server["name"] for server in install.suggested()["servers"]])


class Talking(Case):
    def program(self, kind: str) -> dict:
        path = self.home / "server.py"
        path.write_text(PROGRAM, encoding="utf-8")
        return {"command": sys.executable, "args": [str(path), kind], "env": {"TOKEN": "mine"}}

    def test_programs_of_both_kinds(self):
        with mock.patch.dict("os.environ", {"OPENAI_API_KEY": "must not get there"}):
            for kind in ("old", "new"):
                client = mcp.Client("t", self.program(kind))
                try:
                    self.assertEqual([tool["name"] for tool in client.list()], ["add", "env"], kind)
                    self.assertTrue(client.call("add", {"numbers": [2, 3]}).startswith("5\n["))
                    self.assertIn("no", client.call("add", {"fail": True}))
                    self.assertEqual(client.call("env", {}), "mine")
                finally:
                    client.close()

    def test_one_broken_server_does_not_disturb_the_others(self):
        with mcp.Toolbox({"good": self.program("old"), "dead": self.program("dies"), "none": {"command": "no-such-program-here"}}) as box:
            self.assertEqual([tool.name for tool in box.tools], ["good__add", "good__env"])
            self.assertEqual(len(box.problems), 2)
            self.assertTrue(box.tools[0].run({"numbers": [1]}).startswith("1"))

    def test_an_address_on_the_web(self):
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                seen.append((asked["method"], self.headers.get("Mcp-Session-Id"), self.headers.get("Authorization"), self.headers.get("MCP-Protocol-Version")))
                if asked["method"] == "server/discover":
                    return self.answer(400, {"jsonrpc": "2.0", "id": asked["id"], "error": {"code": -32600, "message": "no session"}})
                if "id" not in asked:
                    return self.answer(202, None)
                result = {"initialize": {"protocolVersion": "2025-06-18"}, "tools/list": {"tools": [{"name": "t"}]}, "tools/call": {"content": [{"type": "text", "text": "ok"}]}}
                self.answer(200, {"jsonrpc": "2.0", "id": asked["id"], "result": result[asked["method"]]}, asked["method"] == "tools/call")

            def answer(self, status, content, stream=False):
                body = b"" if content is None else json.dumps(content).encode()
                if stream:
                    body = b'event: message\ndata: {"jsonrpc":"2.0","method":"notifications/progress"}\n\ndata: ' + body + b"\n\n"
                self.send_response(status)
                self.send_header("Content-Type", "text/event-stream" if stream else "application/json")
                self.send_header("Mcp-Session-Id", "s1")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        client = mcp.Client("web", {"url": f"http://127.0.0.1:{server.server_port}/mcp", "headers": {"Authorization": "Bearer k"}})
        self.assertEqual(([tool["name"] for tool in client.list()], client.call("t", {})), (["t"], "ok"))
        self.assertEqual([one[0] for one in seen], ["server/discover", "initialize", "notifications/initialized", "tools/list", "tools/call"])
        self.assertEqual({one[2] for one in seen}, {"Bearer k"})
        self.assertEqual(seen[-1][1:], ("s1", "Bearer k", "2025-06-18"))


class Team(Case):
    """What belongs to the team besides the kitchen."""

    def test_without_any_program_nobody_is_ready(self):
        self.patch(team, "_here", lambda program: False)
        team._found.clear()
        self.assertEqual((team.installed(), team.default_chef()), ({}, ""))

    def test_any_member_can_be_the_chef(self):
        for program, chef in (("codex", "gpt"), ("agy", "antigravity"), ("claude", "sonnet")):
            with mock.patch.object(team, "_here", lambda one, here=program: one == here), mock.patch.dict(team._found, clear=True):
                self.assertEqual(team.default_chef(), chef)

    def test_a_service_that_drops_a_model_hides_it(self):
        new = team.Member("gpt_x", "GPT X", "openai", "gpt-x", ("low",), photos=True)
        self.assertTrue(team._store("openai", {"gpt_x": new}))
        self.assertIn("gpt_x", team.active())
        self.assertFalse(team._store("openai", {"gpt_x": new}))
        team._store("openai", {})
        self.assertNotIn("gpt_x", team.active())
        self.assertIn("gpt_x", team.known())  # Old plans still find its name.
        self.assertFalse(storage.read_json(paths.MODELS)["gpt_x"]["offered"])


if __name__ == "__main__":
    unittest.main()
