"""The connections to the AI services, with programs and servers that only pretend."""
from __future__ import annotations

import contextlib
import json
import threading
import time
import unittest
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

from restaurant import i18n, paths, privacy, process, quota, secretstore, settings, system
from restaurant.errors import Hopeless, Postponed, QuotaExhausted, Refused, Stopped
from restaurant.providers import api, base, claude, google, ollama, openai, programs, stream
from restaurant.providers.base import Answer, Question
from restaurant.providers.tools import Tool

from .support import JPEG, Case

SECRET_LINE, KEY = "password = 'kitten1234'", "sk-test-0123456789abcdef"
ECHO = Tool("echo", "Repeats", {"type": "object", "properties": {"text": {"type": "string"}}}, lambda given: "tool says " + given["text"])


class ProgramCase(Case):
    """Records what would be started. self.output: what the program prints, or a function(command, text)."""

    def setUp(self) -> None:
        super().setUp()
        self.runs: list[SimpleNamespace] = []
        self.output: Any = ""
        self.code = 0

        def run(command, text="", folder=None, seconds=60, stop=process.never, environment=None, too_late="", heard=None):
            process.check(stop)
            command = [str(part) for part in command]
            self.runs.append(SimpleNamespace(command=command, text=text, folder=folder, seconds=seconds, environment=environment))
            output = self.output(command, text) if callable(self.output) else self.output
            for line in output.splitlines() if heard else ():
                heard(line)
            return process.Finished(self.code, output, "")
        self.patch(process, "run", run)
        self.patch(programs, "path_of", lambda name: Path("/programs") / name)

    def after(self, option: str) -> str:
        command = self.runs[-1].command
        return command[command.index(option) + 1]


class Claude(ProgramCase):
    def setUp(self) -> None:
        super().setUp()
        claude.forget_sign_in()
        self.addCleanup(claude.forget_sign_in)
        self.account = {"loggedIn": True, "apiProvider": "firstParty", "authMethod": "claude.ai"}
        self.answer: dict = {"result": "Hi", "usage": {"input_tokens": 3, "output_tokens": 4}}

        def output(command, text):
            return json.dumps(self.account) if "status" in command else "--restricted" if "--help" in command else json.dumps({"type": "result", **self.answer})
        self.output = output

    def test_only_a_subscription_is_used(self) -> None:
        self.assertEqual(claude.ask(Question("x", "opus")), Answer("Hi", 3, 4))
        for account in ({"loggedIn": False}, {**self.account, "authMethod": "api_key"}, {**self.account, "apiProvider": "bedrock"}):
            claude.forget_sign_in()
            self.account = account
            with self.assertRaises(Postponed):
                claude.ask(Question("x", "opus"))
        settings.save(paid_claude=True)
        claude.ask(Question("x", "opus"))

    def test_it_can_read_and_search_but_not_write_or_run(self) -> None:
        shelf = self.home / "shelf"
        cases = (
            (Question("x", "opus", self.project), {"Read", "Glob", "Grep", "WebSearch", "WebFetch"}, {"WebSearch", "WebFetch"}),
            (Question("x", "opus"), {"WebSearch", "WebFetch"}, {"WebSearch", "WebFetch"}),
            (Question("x", "opus", self.project, web=False), {"Read", "Glob", "Grep"}, set()),
            (Question("x", "opus", None, shelves=[shelf], web=False), {"Read", "Glob", "Grep"}, set()))
        for question, tools, allowed in cases:
            claude.ask(question, ["Read(//**/.env*)"])
            command = self.runs[-1].command
            self.assertEqual(set(self.after("--tools").split(",")), tools)
            self.assertEqual(set(command[command.index("--allowedTools") + 1:]) if allowed else set(), allowed)
            self.assertIn("--restricted", command)
            self.assertNotIn("x", command)  # The question is not on the command line, where every program could read it.
            self.assertEqual(i18n.tr_core(base.WEB_RULE)[:40] in self.runs[-1].text, question.web)
            self.assertEqual("Read(//**/.env*)" in command, "Read" in tools)
        self.assertIn(str(shelf), self.runs[-1].command)

    def test_servers_are_not_on_the_command_line(self) -> None:
        def output(command, text):
            if "--mcp-config" in command:
                self.config = json.loads(Path(command[command.index("--mcp-config") + 1]).read_text(encoding="utf-8"))
            return usual(command, text)
        usual, self.output = self.output, output
        claude.ask(Question("x", "opus"), (), {"docs": {"type": "http", "url": "https://x", "headers": {"Key": KEY}}})
        self.assertEqual(self.config["mcpServers"]["docs"]["headers"], {"Key": KEY})
        self.assertNotIn(KEY, " ".join(self.runs[-1].command))
        self.assertIn("mcp__docs", self.runs[-1].command)

    def test_the_answer_can_be_followed_while_it_is_written(self) -> None:
        def said(*events: dict) -> list[dict]:
            return [{"type": "stream_event", "event": event} for event in events]

        def text(piece: str) -> dict:
            return {"type": "content_block_delta", "delta": {"type": "text_delta", "text": piece}}
        lines = [{"type": "system"}, *said({"type": "message_start"}, text("Let me "), text("look.")), {"type": "user"},
                 *said({"type": "message_start"}, {"type": "content_block_delta", "delta": {"type": "thinking_delta", "thinking": "hm"}}, text("Hi"), text(" there")),
                 {"type": "result", **self.answer}]
        self.output = lambda command, text: json.dumps(self.account) if "status" in command else "--restricted" if "--help" in command else \
            "a warning\n" + "\n".join(map(json.dumps, lines))
        heard: list[str] = []
        self.patch(base.time, "monotonic", iter(range(1000)).__next__)
        self.assertEqual(claude.ask(Question("x", "opus", heard=heard.append)), Answer("Hi", 3, 4))
        self.assertEqual(heard, ["Let me ", "Let me look.", "Hi", "Hi there"])
        self.assertEqual(self.after("--output-format"), "stream-json")

    def test_effort_quota_and_errors(self) -> None:
        claude.ask(Question("x", "opus", effort="max"))
        self.assertEqual(self.after("--effort"), "max")
        self.answer = {"is_error": True, "result": "You've hit your session limit · resets 3pm"}
        with self.assertRaises(QuotaExhausted):
            claude.ask(Question("x", "opus"))
        for answer in ({"is_error": True, "result": "Something"}, {"subtype": "error_max_turns"}):
            self.answer = answer
            with self.assertRaises(Postponed) as caught:
                claude.ask(Question("x", "opus"))
            self.assertNotIsInstance(caught.exception, QuotaExhausted)
        self.output = lambda command, text: json.dumps(self.account) if "status" in command else "--restricted" if "--help" in command else "crash"
        with self.assertRaises(Postponed):
            claude.ask(Question("x", "opus"))


def codex_account(plan="team", first=1, second=1, **changes) -> tuple[dict, dict]:
    credits = {"hasCredits": False, "unlimited": False, "balance": "0"} | changes.pop("credits", {})
    limits = {"limitId": "codex", "planType": plan, "primary": {"usedPercent": first}, "secondary": second and {"usedPercent": second}, "credits": credits}
    return {"type": "chatgpt", "planType": plan}, {"ordinaryUsageAllowed": True, "rateLimits": limits} | changes


class Codex(ProgramCase):
    def setUp(self) -> None:
        super().setUp()
        self.patch(openai, "models", lambda: {openai.DEFAULT: ("GPT", [])})
        self.account = codex_account()
        self.patch(openai, "_account", lambda path: self.account)
        self.program = self.write("codex.exe", "")
        self.patch(programs, "path_of", lambda name: self.program)
        self.addCleanup(openai._switches.cache_clear)
        self.features, self.knows_all, self.reported = ["apps", "fast_mode", "shell_tool"], True, []

        def output(command, text):
            if "features" in command:
                return "\n".join(f"{name}   stable   true" for name in self.features) if self.knows_all or "-c" not in command else ""
            return "\n".join(json.dumps({"type": "item.completed", "item": item}) for item in (*self.reported, {"type": "agent_message", "text": text.rpartition("\n")[2]}))
        self.output = output

    def test_only_what_the_plan_includes(self) -> None:
        for account in (codex_account(), codex_account("plus", second=None), codex_account("pro")):
            self.account = account
            self.assertEqual(openai.ask(Question("x", openai.DEFAULT)).text, "x")
        for account, kind in ((codex_account("free", 100), Hopeless), (codex_account("enterprise"), Hopeless), (codex_account(credits={"hasCredits": True}), Hopeless),
                              (codex_account(credits={"balance": "5"}), Hopeless), (codex_account(ordinaryUsageAllowed=False), Hopeless),
                              (codex_account(second=96), QuotaExhausted), (codex_account(rateLimits=None), Postponed)):
            self.account = account
            with self.assertRaises(kind):
                openai.ask(Question("x", openai.DEFAULT))
        with self.assertRaises(Postponed):
            openai.ask(Question("x", "gpt-9"))

    def test_it_only_gets_text_and_web_search(self) -> None:
        for web in (True, False):
            openai.ask(Question("x", openai.DEFAULT, web=web, effort="low"))
            command = self.runs[-1].command
            self.assertIn(f'web_search="{"live" if web else "disabled"}"', command)
            self.assertIn('model_reasoning_effort="low"', command)
            self.assertEqual(self.after("--sandbox"), "read-only")
            self.assertIn("--skip-git-repo-check", command)
            self.assertEqual([command[at + 1] for at, part in enumerate(command) if part == "--disable"], ["apps", "shell_tool"])  # Only what this version knows.
            self.assertIn("include_environment_context=false", command)
        self.assertEqual(sum("features" in run.command for run in self.runs), 1)

    def test_an_older_or_newer_program(self) -> None:
        self.knows_all = False
        openai.ask(Question("x", openai.DEFAULT))
        self.assertIn("apps", self.runs[-1].command)
        self.assertNotIn("include_environment_context=false", self.runs[-1].command)
        openai._switches.cache_clear()
        self.features = ["shell"]
        with self.assertRaises(Hopeless):
            openai.ask(Question("x", openai.DEFAULT))
        self.assertIn("features", self.runs[-1].command)  # Nothing was asked.

    def test_a_tool_nobody_switched_off_ends_the_question(self) -> None:
        self.reported = [{"type": "mcp_tool_call", "server": "codex", "tool": "list_mcp_resources"}]
        self.assertEqual(openai.ask(Question("x", openai.DEFAULT)).text, "x")
        for item in ({"type": "mcp_tool_call", "server": "mail", "tool": "send"}, {"type": "command_execution", "command": "dir"}):
            self.reported = [item]
            with self.assertRaises(Hopeless):
                openai.ask(Question("x", openai.DEFAULT))

    def test_photos_are_attached(self) -> None:
        photo = self.write("a.jpg", "")
        openai.ask(Question("x", openai.DEFAULT, photos=[photo]))
        self.assertEqual(self.after("--image"), str(photo))
        self.assertEqual(self.runs[-1].command[-1], "-")

    def test_passwords_do_not_leave_the_computer(self) -> None:
        self.assertEqual(openai.ask(Question(SECRET_LINE, openai.DEFAULT)).text, SECRET_LINE)
        self.assertNotIn("kitten1234", self.runs[-1].text)

    def test_stop_while_waiting_for_the_turn(self) -> None:
        with openai.LOCK, self.assertRaises(Stopped):
            openai.ask(Question("x", openai.DEFAULT, stop=lambda: True))
        self.assertEqual(self.runs, [])


def google_status(*groups: tuple[str, Any]) -> dict:
    return {"status": "SUCCESS", "command": {"name": "usage", "data": {"groups": [
        {"name": name, "buckets": [{"name": title, "remaining_fraction": left} for title in ("Weekly quota", "Five hour quota")]}
        for name, left in groups or (("Gemini Models", 1), ("Claude Models", 1))]}}}


class Antigravity(ProgramCase):
    def setUp(self) -> None:
        super().setUp()
        self.patch(Path, "home", classmethod(lambda cls: self.home))
        self.status = google_status()
        self.missing = 0

        def output(command, text):
            if "usage" in command:
                return json.dumps(self.status)
            self.parts = [json.loads(line)["message"]["content"] for line in text.splitlines()]
            return "\n".join(json.dumps({"result": {"status": "SUCCESS", "response": part.rpartition("\n")[2]}}) for part in self.parts[self.missing:])
        self.output = output

    def test_only_what_the_plan_includes(self) -> None:
        self.assertEqual(google.ask(Question("x", "agy")).text, "x")
        for status, kind in ((google_status(("Gemini", 0)), QuotaExhausted), (google_status(("Gemini", None)), Postponed), (google_status(("Gemini", True)), Postponed),
                             (google_status() | {"plan": "Enterprise"}, Hopeless), (google_status() | {"useG1Credits": True}, Hopeless),
                             (google_status() | {"projectId": "x"}, Hopeless), ({"plan": "Pro"}, Postponed)):
            self.status = status
            with self.assertRaises(kind, msg=status):
                google.ask(Question("x", "agy"))
            self.assertIn("usage", self.runs[-1].command)  # The question was not sent.

    def test_gemini_and_claude_are_counted_separately(self) -> None:
        self.status = google_status(("Gemini Models", 0), ("Claude Models", .5))
        self.assertEqual(google.check("agy/claude-opus-5-5"), "")
        self.assertTrue(google.check("agy/gemini-helium"))

    def test_it_only_gets_text_and_web_search(self) -> None:
        google.ask(Question("x", "agy/gemini-helium", effort="high"))
        chosen = json.loads(self.after("--settings"))
        self.assertEqual((self.after("--model"), self.after("--effort"), chosen["permissions"]["allow"]), ("gemini-helium", "high", ["read_url(*)"]))
        self.assertLessEqual({"command(*)", "write_file(*)", "read_file(*)", "mcp(*)"}, set(chosen["permissions"]["deny"]))
        self.assertIs(chosen["useG1Credits"], False)
        google.ask(Question("x", "agy", web=False))
        self.assertEqual(json.loads(self.after("--settings"))["toolPermission"], "strict")

    def test_a_long_text_is_sent_in_parts(self) -> None:
        text = "".join(f"line {number}\n" for number in range(25_000)) + "end"
        self.assertEqual(google.ask(Question(text, "agy")).text, "end")
        self.assertGreater(len(self.parts), 2)
        self.assertLess(max(map(len, self.parts)), 100_000)
        self.assertTrue("".join(part.split(" ---\n", 1)[1] for part in self.parts).endswith(text))
        self.missing = 1
        with self.assertRaises(Postponed):
            google.ask(Question(text, "agy"))

    def test_settings_that_change_more_than_the_looks(self) -> None:
        file = self.home / ".gemini/antigravity-cli/settings.json"
        file.parent.mkdir(parents=True)
        for chosen, fine in (({"colorScheme": "dark", "model": "x", "useG1Credits": False}, True), ({"modelProvider": "x"}, False), ({"permissions": {}}, False),
                             ({"useG1Credits": True}, False)):
            file.write_text(json.dumps(chosen), encoding="utf-8")
            with contextlib.nullcontext() if fine else self.assertRaises(Hopeless):
                google.ask(Question("x", "agy"))
        file.write_text("{}", encoding="utf-8")
        (file.parent / "mcp_config.json").write_text("{}", encoding="utf-8")
        with self.assertRaises(Hopeless):
            google.ask(Question("x", "agy"))

    def test_models(self) -> None:
        self.output = "gemini-helium-high\tGemini Helium (High)\ngemini-helium-low\tGemini Helium (Low)\nclaude-opus-5-5-high\tClaude Opus 5.5 (High)\norchestrator\tOrchestrator"
        self.assertEqual(google.models(), {"agy/gemini-helium": ("Gemini Helium", ["high", "low"]), "agy/claude-opus-5-5": ("Claude Opus 5.5 (Google)", ["high"])})


class Verified(Case):
    """A program is only run if it comes from its publisher; every new version is looked at once."""

    def test_new_versions_are_checked_once(self) -> None:
        program = self.write("agy.exe", "one")
        genuine = mock.Mock(return_value=True)
        self.patch(system, "find_program", lambda name: program)
        self.patch(system, "is_genuine", genuine)
        for _ in range(3):
            self.assertEqual(programs.path_of("agy"), program)
        self.assertEqual(genuine.call_count, 1)
        program.write_text("two, updated")
        programs.path_of("agy")
        self.assertEqual(genuine.call_count, 2)
        genuine.return_value = False
        program.write_text("three, from somebody else")
        with self.assertRaises(Hopeless):
            programs.path_of("agy")
        self.patch(system, "find_program", lambda name: None)
        with self.assertRaises(Postponed):
            programs.path_of("agy")

    def test_the_working_folder_has_to_stay_empty(self) -> None:
        folder = programs.scratch("agy")
        (folder / "settings.json").write_text("{}")
        with self.assertRaises(Postponed):
            programs.scratch("agy")


class Server:
    """A local web server. handler(request) -> (status, headers, body); body may be a list of events that are sent as a stream."""

    def __init__(self, case: unittest.TestCase, handler) -> None:
        self.requests: list[SimpleNamespace] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def answer(self):
                length = int(self.headers.get("Content-Length") or 0)
                data = json.loads(self.rfile.read(length)) if length else None
                request = SimpleNamespace(path=self.path, headers=self.headers, body=data, method=self.command)
                outer.requests.append(request)
                status, headers, body = handler(request)
                if isinstance(body, list):
                    body = "".join(f"data: {json.dumps(event)}\n\n" for event in body) + "data: [DONE]\n\n"
                data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                with contextlib.suppress(OSError):
                    self.wfile.write(data)
            do_GET = do_POST = answer
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self.address = f"http://127.0.0.1:{self._server.server_port}"
        threading.Thread(target=self._server.serve_forever, args=(0.05,), daemon=True).start()
        case.addCleanup(self._server.server_close)
        case.addCleanup(self._server.shutdown)


class Ollama(Case):
    def setUp(self) -> None:
        super().setUp()
        self.answers: list = [[{"message": {"content": "He"}}, {"message": {"content": "llo"}, "done": True, "done_reason": "stop", "prompt_eval_count": 5, "eval_count": 2}]]
        self.abilities = ["completion", "tools", "vision", "thinking"]

        def handler(request):
            if request.path == "/api/tags":
                return 200, {}, {"models": [{"name": "qwen3.5:4b", "size": 1}, {"name": "big:cloud"}, {"name": "far", "remote_host": "x"}]}
            if request.path == "/api/show":
                return 200, {}, {"capabilities": self.abilities, "model_info": {"qwen.context_length": 4096}}
            return 200, {}, "\n".join(map(json.dumps, self.answers.pop(0)))
        self.server = Server(self, handler)
        self.patch(ollama, "ADDRESS", self.server.address)
        ollama._known.clear()
        self.addCleanup(ollama._known.clear)

    def test_an_answer(self) -> None:
        photo = self.project / "a.jpg"
        photo.write_bytes(JPEG)
        self.assertEqual(ollama.ask(Question("x", "qwen3.5:4b", photos=[photo])), Answer("Hello", 5, 2))
        body = self.server.requests[-1].body
        self.assertIs(body["think"], False)
        self.assertEqual((body["options"]["num_ctx"], len(body["messages"][0]["images"])), (4096, 1))

    def test_the_answer_can_be_followed_while_it_is_written(self) -> None:
        heard: list[str] = []
        self.patch(base.Listener, "__call__", lambda listener, piece: heard.append(piece))
        ollama.ask(Question("x", "qwen3.5:4b", heard=heard.append))
        self.assertEqual(heard, ["He", "llo"])

    def test_only_models_on_this_computer(self) -> None:
        self.assertEqual(ollama.installed(), [{"name": "qwen3.5:4b", "size": 1}])
        with self.assertRaises(Postponed):
            ollama.ask(Question("x", "big:cloud"))

    def test_tools(self) -> None:
        self.answers.insert(0, [{"message": {"content": "", "tool_calls": [{"function": {"name": "echo", "arguments": {"text": "a"}}}]}, "done": True}])
        self.assertEqual(ollama.ask(Question("x", "qwen3.5:4b"), [ECHO]).text, "Hello")
        self.assertEqual(self.server.requests[-1].body["messages"][-1], {"role": "tool", "tool_name": "echo", "content": "tool says a"})

    def test_a_model_without_tools_gets_none(self) -> None:
        self.abilities = ["completion"]
        ollama.ask(Question("x", "gemma"), [ECHO])
        self.assertNotIn("tools", self.server.requests[-1].body)
        self.assertNotIn("think", self.server.requests[-1].body)

    def test_errors_and_cut_answers(self) -> None:
        self.answers = [[{"error": "out of memory"}], [{"message": {"content": "He"}, "done": True, "done_reason": "length"}]]
        with self.assertRaisesRegex(Postponed, "out of memory"):
            ollama.ask(Question("x", "qwen3.5:4b"))
        self.assertTrue(ollama.ask(Question("x", "qwen3.5:4b")).cut)


def chat_events(text="", calls=(), ended="stop", **usage) -> list:
    delta = {"content": text} | ({"tool_calls": [{"index": n, "id": f"c{n}", "function": {"name": name, "arguments": arguments}, "extra": {"signature": "s"}}
                                                 for n, (name, arguments) in enumerate(calls)]} if calls else {})
    return [{"choices": [{"delta": delta}]}, {"choices": [{"delta": {}, "finish_reason": ended}]}, {"choices": [], "usage": usage}]


class Api(Case):
    """The three request formats against a server on this computer that is treated like one on the internet."""

    def setUp(self) -> None:
        super().setUp()
        self.answers: list = []
        self.server = Server(self, lambda request: self.answers.pop(0))
        self.patch(api, "_is_own", lambda address: False)
        self.patch(api.time, "sleep", lambda seconds: None)

    def connect(self, format_: str = "chat", **about) -> str:
        api.save("test", "Test AI", format_, self.server.address, {"m/1": {"name": "One", "photos": True, "tools": True} | about}, KEY)
        return "api:test/m/1"

    def test_chat_format_with_tools(self) -> None:
        self.answers = [(200, {}, chat_events("", [("echo", '{"text": "a"}')], "tool_calls")), (200, {}, chat_events("Done", prompt_tokens=7, completion_tokens=2, cost=0.5))]
        answer = api.ask(Question("x", self.connect(), effort="high"), [ECHO])
        self.assertEqual(answer, Answer("Done", 7, 2, 0.5))
        first, second = (request.body for request in self.server.requests)
        self.assertEqual((first["model"], first["reasoning_effort"], self.server.requests[0].path), ("m/1", "high", "/chat/completions"))
        self.assertEqual(self.server.requests[0].headers["Authorization"], f"Bearer {KEY}")
        self.assertEqual(second["messages"][1]["tool_calls"][0]["extra"], {"signature": "s"})  # Gemini wants it back.
        self.assertEqual(second["messages"][2], {"role": "tool", "tool_call_id": "c0", "content": "tool says a"})

    def test_responses_format_with_tools(self) -> None:
        call = {"type": "function_call", "call_id": "c", "name": "echo", "arguments": '{"text": "a"}'}
        self.answers = [
            (200, {}, [{"type": "response.completed", "response": {"output": [{"type": "reasoning", "encrypted_content": "e"}, call]}}]),
            (200, {}, [{"type": "response.completed", "response": {"output": [{"type": "message", "content": [{"text": "Done"}]}], "usage": {"input_tokens": 1, "output_tokens": 2}}}])]
        self.assertEqual(api.ask(Question("x", self.connect("responses")), [ECHO]), Answer("Done", 1, 2))
        self.assertIs(self.server.requests[0].body["store"], False)
        self.assertEqual([item["type"] for item in self.server.requests[1].body["input"][1:]], ["reasoning", "function_call", "function_call_output"])

    def test_messages_format_with_tools(self) -> None:
        def events(blocks, ended):
            listed = [{"type": "message_start", "message": {"usage": {"input_tokens": 3}}}]
            for number, (block, deltas) in enumerate(blocks):
                listed += [{"type": "content_block_start", "index": number, "content_block": block}, *({"type": "content_block_delta", "index": number, "delta": delta} for delta in deltas)]
            return [*listed, {"type": "message_delta", "delta": {"stop_reason": ended}, "usage": {"output_tokens": 4}}]
        self.answers = [
            (200, {}, events([({"type": "thinking", "thinking": ""}, [{"thinking": "hm"}, {"signature": "sig"}]),
                              ({"type": "tool_use", "id": "t", "name": "echo", "input": {}}, [{"partial_json": '{"te'}, {"partial_json": 'xt": "a"}'}])], "tool_use")),
            (200, {}, events([({"type": "text", "text": ""}, [{"text": "Do"}, {"text": "ne"}])], "end_turn"))]
        self.assertEqual(api.ask(Question("x", self.connect("messages")), [ECHO]), Answer("Done", 6, 8))
        self.assertEqual(self.server.requests[0].headers["x-api-key"], KEY)
        sent = self.server.requests[1].body["messages"]
        self.assertEqual(sent[1]["content"][0], {"type": "thinking", "thinking": "hm", "signature": "sig"})
        self.assertEqual(sent[2]["content"][0]["content"], "tool says a")

    def test_the_answer_can_be_followed_while_it_is_written(self) -> None:
        now = iter(range(1000))
        self.patch(base, "time", SimpleNamespace(monotonic=lambda: next(now)))
        secret = privacy.Mask()
        mark = secret.hide(SECRET_LINE)
        for format_, answer in (
                ("chat", [{"choices": [{"delta": {"content": piece}}]} for piece in ("Do", "ne")] + [{"choices": [{"delta": {}, "finish_reason": "stop"}]}]),
                ("responses", [{"type": "response.output_text.delta", "delta": piece} for piece in ("Do", "ne")] + [{"type": "response.completed", "response": {
                    "output": [{"type": "message", "content": [{"text": "Done"}]}]}}]),
                ("messages", [{"type": "message_start", "message": {}}, {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}] + [
                    {"type": "content_block_delta", "index": 0, "delta": {"text": piece}} for piece in ("Do", "ne")] + [{"type": "message_delta", "delta": {"stop_reason": "end_turn"}}])):
            self.answers, heard = [(200, {}, answer)], []
            self.assertEqual(api.ask(Question("x", self.connect(format_), heard=heard.append)).text, "Done", format_)
            self.assertEqual(heard, ["Do", "Done"], format_)
        self.answers, heard = [(200, {}, chat_events(f"It is {mark}"))], []
        api.ask(Question(SECRET_LINE, self.connect(), heard=heard.append))
        self.assertEqual(heard, [f"It is {SECRET_LINE}"])  # The user sees the real value, the service never got it.

    def test_photos_in_every_format(self) -> None:
        photo = self.project / "a.jpg"
        photo.write_bytes(JPEG)
        for format_, answer in (("chat", chat_events("ok")), ("responses", [{"type": "response.completed", "response": {"output": []}}]),
                                ("messages", [{"type": "message_delta", "delta": {"stop_reason": "end_turn"}}])):
            self.answers = [(200, {}, answer)]
            api.ask(Question("x", self.connect(format_), photos=[photo]))
            self.assertIn("/9j/4HBob3Rv", json.dumps(self.server.requests[-1].body))

    def test_errors_never_show_the_key(self) -> None:
        for status, body, kind in ((401, {"error": {"message": f"Bad key {KEY}"}}, Hopeless), (402, {"message": "x"}, QuotaExhausted),
                                   (429, {"error": {"message": "You exceeded your current quota"}}, QuotaExhausted), (404, "no such model", Postponed)):
            self.answers = [(status, {}, body)]
            with self.assertRaises(kind) as caught:
                api.ask(Question("x", self.connect()))
            self.assertNotIn(KEY, str(caught.exception))
            self.assertEqual(self.answers, [])

    def test_a_busy_service_is_asked_again(self) -> None:
        self.answers = [(503, {}, "busy"), (429, {"Retry-After": "1"}, {"error": {"message": "slow down"}}), (200, {}, chat_events("ok"))]
        self.assertEqual(api.ask(Question("x", self.connect())).text, "ok")

    def test_a_field_the_server_does_not_know_is_left_out(self) -> None:
        self.answers = [(400, {}, {"error": {"message": "Unsupported parameter: reasoning_effort"}}), (200, {}, chat_events("ok"))]
        self.assertEqual(api.ask(Question("x", self.connect(), effort="low")).text, "ok")
        self.assertNotIn("reasoning_effort", self.server.requests[-1].body)

    def test_an_answer_that_breaks_off_is_not_taken_as_complete(self) -> None:
        for format_, body in (("chat", [{"choices": []}]), ("responses", [{"type": "response.created"}]), ("messages", [{"type": "message_start", "message": {}}])):
            self.answers = [(200, {}, body)]
            with self.assertRaises(Postponed):
                api.ask(Question("x", self.connect(format_)))
        self.answers = [(200, {}, chat_events("half", ended="length"))]
        self.assertTrue(api.ask(Question("x", self.connect())).cut)

    def test_passwords_do_not_leave_the_computer(self) -> None:
        leaky = Tool("leak", "", {}, lambda given: SECRET_LINE)
        self.answers = [(200, {}, chat_events("", [("leak", "{}")])), (200, {}, chat_events("It is __HIDDEN_1__"))]
        self.assertEqual(api.ask(Question("Which one?", self.connect()), [leaky]).text, "It is kitten1234")
        self.assertNotIn("kitten1234", json.dumps([request.body for request in self.server.requests]))

    def test_nothing_is_sent_without_a_key(self) -> None:
        model = self.connect()
        secretstore.remove("api:test")
        with self.assertRaises(Hopeless):
            api.ask(Question("x", model))
        api.remove("test")
        with self.assertRaises(Hopeless):
            api.ask(Question("x", model))
        self.assertEqual(self.server.requests, [])

    def test_the_list_of_models(self) -> None:
        listed = [{"id": "text-embedding-3"}, {"id": "models/gemini-9"}, {"id": "painter", "architecture": {"output_modalities": ["image"]}},
                  {"id": "or/x", "name": "X", "context_length": 9, "supported_parameters": ["tools"], "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]}},
                  {"id": "claude-x", "display_name": "Claude X", "max_tokens": 64000, "max_input_tokens": 5, "capabilities": {
                      "image_input": {"supported": True}, "effort": {"low": {"supported": True}, "high": {"supported": False}}}}]
        self.answers = [(200, {}, {"data": listed})]
        found = api.available("chat", self.server.address, KEY)
        self.assertEqual(list(found), ["gemini-9", "or/x", "claude-x"])
        self.assertEqual((found["or/x"]["photos"], found["or/x"]["tools"], found["or/x"]["context"]), (True, True, 9))
        self.assertEqual((found["claude-x"]["efforts"], found["claude-x"]["answer"], found["claude-x"]["name"]), (["low"], 64000, "Claude X"))
        self.answers = [(401, {}, {"error": {"message": KEY}})]
        with self.assertRaises(Hopeless) as caught:
            api.available("chat", self.server.address, KEY)
        self.assertNotIn(KEY, str(caught.exception))

    def test_connections(self) -> None:
        self.connect()
        saved = paths.CONNECTIONS.read_text(encoding="utf-8") + paths.SECRETS.read_text(encoding="utf-8")
        if system.WINDOWS:  # On Linux only the rights of the file protect it.
            self.assertNotIn(KEY, saved)
        self.assertEqual(secretstore.hint("api:test"), "…cdef")
        with self.assertRaises(Refused):  # The key must not go to another address without being typed again.
            api.save("test", "Test AI", "chat", "https://example.com/v1", {"m": {}})
        api.save("test", "New name", "chat", self.server.address, {"m": {}})
        self.assertEqual(secretstore.get("api:test"), KEY)
        for bad in (("Bad Name", "x", "chat", {"m": {}}, None), ("ok", "x", "poem", {"m": {}}, None), ("ok", "x", "chat", {}, None), ("ok", "x", "chat", {"m": {}}, "a key")):
            with self.assertRaises(Refused):
                api.save(bad[0], bad[1], bad[2], "https://example.com", bad[3], bad[4])


class Network(Case):
    def test_addresses(self) -> None:
        for fine in ("https://api.example.com/v1", "http://127.0.0.1:1234/v1", "http://192.168.1.5:8080", "http://localhost:1", "http://nas.local", "http://100.101.2.3"):
            self.assertEqual(stream.check_address(fine + "/"), fine)
        for bad in ("http://example.com", "ftp://x", "https://user:pw@example.com", "x", "", "https://", "http://8.8.8.8", "https://x/#k=1"):
            with self.assertRaises(Refused, msg=bad):
                stream.check_address(bad)

    def test_stop_and_time_limit_cut_the_connection(self) -> None:
        gate = threading.Event()
        self.addCleanup(gate.set)
        server = Server(self, lambda request: gate.wait(20) and (200, {}, "{}") or (200, {}, "{}"))
        for options, kind in (({"stop": lambda: True}, Stopped), ({"seconds": 1}, Postponed)):
            begun = time.monotonic()
            with self.assertRaises(kind), stream.send(server.address, **options) as response:
                response.read()
            self.assertLess(time.monotonic() - begun, 5)

    def test_redirects_are_not_followed(self) -> None:
        server = Server(self, lambda request: (302, {"Location": "http://127.0.0.1:1/steal"}, "{}"))
        self.assertEqual(stream.get_json(server.address, {"Authorization": "x"})[0], 302)
        self.assertEqual(len(server.requests), 1)


class Secrets(unittest.TestCase):
    def test_a_value_is_hidden_and_comes_back(self) -> None:
        for text, value in (("Authorization: Bearer abcdef123456", "abcdef123456"), ('k = "sk-proj-abcdef"', "sk-proj-abcdef"), ("DB_PASS=kitty77", "kitty77"),
                            ("password = 'a b c'", "a b c"), ("https://ali:hidden@example.com/x", "ali:hidden"), ("şifrem kedibalik", "kedibalik"), ("3f" * 20, "3f" * 20),
                            ("my password is hunter42", "hunter42")):
            hidden, restore = privacy.mask(text)
            self.assertNotIn(value, hidden, text)
            self.assertEqual(restore(hidden.split("\n", 1)[1]), text)

    def test_code_stays_as_it_is(self) -> None:
        for text in ("const token = newToken();", "password=getenv('X')", '<input type="password" id="pw">', "def test_phone_signs_in_with_password():",
                     "add a password field", "x" * 300_000):
            self.assertEqual(privacy.mask(text)[0], text)

    def test_what_looks_secret(self) -> None:
        for text in ("Bearer abc", 'k = "sk-proj-abc"', "AIzaSyD", 'token = "x"', "Şifrem: abc", "api_key", "-----BEGIN RSA PRIVATE KEY-----", "3f" * 20,
                     "123e4567-e89b-12d3-a456-426614174000"):
            self.assertTrue(privacy.looks_secret(text), text)
        for text in ("# " + "-" * 60, "task-id", "risk-free", "=" * 50, "_" * 40):
            self.assertFalse(privacy.looks_secret(text), text)

    def test_the_name_of_the_mark_may_already_be_in_the_text(self) -> None:
        text = "__HIDDEN_1__ password = 'kitten1234'"
        hidden, restore = privacy.mask(text)
        self.assertEqual(restore(hidden.split("\n", 1)[1]), text)


USAGE = """You are currently using your subscription

Current session: 88% used · 48m of 5h · resets Dec 25, 1:40pm (Europe/Istanbul)
Current week (all models): 27% used · day 1 of 7 · resets Jan 2, 12pm (Europe/Istanbul)
Current week (Sonnet only): 5% used

Last 24h · 452 requests"""


class Quota(Case):
    def test_claude(self) -> None:
        with mock.patch.object(quota, "local_time", lambda text: text):
            found = quota.read_claude(USAGE)
        self.assertEqual([(window["name"], window["left"], window["renewed"]) for window in found["opus"]], [("5 hours", 12, "Dec 25, 1:40pm"), ("Week", 73, "Jan 2, 12pm")])
        self.assertEqual((found["sonnet"][2]["left"], found["sonnet"][2]["renewed"]), (95, None))
        self.assertEqual(quota.read_claude("a new format"), {"opus": [], "sonnet": [], "haiku": []})

    def test_times(self) -> None:
        now = datetime(2026, 12, 25, 9)
        for text, moment in (("Dec 25, 1:40pm", datetime(2026, 12, 25, 13, 40)), ("Jan 2, 12pm", datetime(2027, 1, 2, 12)), ("12am", datetime(2026, 12, 25))):
            self.assertEqual(quota.local_time(text, now), moment.timestamp())
        self.assertIsNone(quota.local_time("tomorrow", now))

    def test_google_and_openai(self) -> None:
        def group(name, week, hours):
            return {"name": name, "buckets": [{"window": "weekly", "remaining_fraction": week, "reset_time": "2026-12-28T21:19:46Z"}, {"window": "5h", "remaining_fraction": hours}]}
        found = quota.read_google({"command": {"data": {"groups": [group("Gemini Neon", .999, .5), group("Gemini", .155, 1), group("Claude Models", 1, .9)]}}})
        self.assertEqual({meter: [(window["name"], window["left"]) for window in windows] for meter, windows in found.items()},
                         {"google": [("5 hours", 50), ("Week", 15)], "google_claude": [("5 hours", 90), ("Week", 100)]})
        found = quota.read_openai({"primary": {"usedPercent": 0, "windowDurationMins": 300, "resetsAt": 5}, "secondary": {"usedPercent": 100, "windowDurationMins": 10080, "resetsAt": 9}})
        self.assertEqual([(window["name"], window["left"], window["renewed"]) for window in found["openai"]], [("5 hours", 100, 5), ("Week", 0, 9)])

    def test_nothing_is_guessed(self) -> None:
        meter, now = quota.Quota(), time.time()
        self.assertEqual(meter.show({"opus", "local"}), {"opus": None})
        meter._windows = {"opus": [{"name": "5 hours", "left": 20, "renewed": now + 99}, {"name": "Week", "left": 0, "renewed": now - 1}], "sonnet": []}
        meter._read = {"claude": now}
        shown = meter.show({"opus", "sonnet"})
        self.assertEqual(([(window["left"], window["low"]) for window in shown["opus"]], shown["sonnet"]), ([(20, True)], []))
        self.assertFalse(meter.empty("opus"))  # The used-up window has been renewed since.
        self.assertFalse(meter.empty("api"))
        meter._read["claude"] = now - quota.TOO_OLD - 1
        self.assertEqual(meter.show({"opus"}), {"opus": []})
        with mock.patch.object(claude, "command", side_effect=Postponed("no")):
            self.assertEqual(quota.ask("claude"), {})


if __name__ == "__main__":
    unittest.main()
