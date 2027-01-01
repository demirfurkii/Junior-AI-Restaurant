"""The kitchen: takes the user's messages and lets the team work on them, several chats at a time."""
from __future__ import annotations

import base64
import binascii
import contextlib
import os
import json
import logging
import re
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Iterator, Sequence, TypeVar

from .. import paths, process, settings, team
from ..chats.photos import ONLY_LOCAL
from ..chats.store import KITCHEN, USER, Chat, Chats, Request, Round, new_id, title_of
from ..errors import ContextExhausted, KitchenError, Postponed, QuotaExhausted, Refused, Stopped
from ..i18n import later, tr, tr_core
from ..plugins import skills
from ..providers import ollama
from ..quota import Quota
from ..privacy import Mask
from ..team import Member
from . import browser, computer, conversation, planning, project, rounds
from .conversation import Talk
from .plan import Plan, new_id as new_plan_id
from .prompts import STAGES

LONGEST_QUEUE = 10
MOST_PHOTOS, BIGGEST_PHOTO = 6, 3_000_000  # The page makes photos smaller and turns them into JPEG before it sends them.
PERMISSION_SECONDS = 1800  # So long the team waits for the user's answer.
PROGRAM_SECONDS = 20  # For a program of the team that the user runs in the app.
_KEPT_ROUNDS = 10  # So many rounds of a chat can be undone.
_ASKS_FOR_FILES = re.compile(r"\s*(`{0,3}$|\{|```json)")
_log = logging.getLogger(__name__)
_T = TypeVar("_T")

# What a piece of work ended with. These texts also go to the phone as a notification, translated there.
ANSWER, QUESTION, PLAN_READY, FINISHED, HALFWAY, PROBLEM, PERMISSION = (
    later(("Answer ready", "The chef has a question", "Plan waiting for your approval", "Work finished", "Stopped halfway", "Something went wrong",
           "Waiting for your permission")))


def _photo(text: Any) -> bytes:
    try:
        data = base64.b64decode(text, validate=True) if isinstance(text, str) else b""
    except binascii.Error:
        data = b""
    if not data.startswith(b"\xff\xd8\xff") or len(data) > BIGGEST_PHOTO:
        raise Refused(tr("The photo could not be read or is too large."))
    return data


@dataclass
class Asking:
    """A step on the computer that waits for the user's answer."""
    by: str
    step: computer.Step | browser.Step
    id: str = field(default_factory=new_plan_id)
    answer: str = ""  # "allow", "rest": everything until this answer is finished, or "deny"
    given: threading.Event = field(default_factory=threading.Event)

    def show(self) -> dict[str, Any]:
        return {"id": self.id, "by": self.by} | self.step.show()


class Kitchen:
    def __init__(self, chats: Chats, quota: Quota | None = None) -> None:
        self.chats, self.quota = chats, quota or Quota()
        self.lock = chats.lock
        self.status: dict[str, str] = {}  # Chat -> what is going on in it right now.
        self.writing: dict[str, dict[str, str]] = {}  # Chat -> name of a member -> its answer so far. Only for the screen, never saved.
        self.asking: dict[str, list[Asking]] = {}  # Chat -> steps on the computer the user has to decide about.
        self.finished: Callable[[str, str], None] = lambda chat, result: None  # Set by the server, for notifications.
        self._begun: dict[str, float] = {}
        self._stopping: set[str] = set()
        self._turns = {service: threading.BoundedSemaphore(count) for service, count in rounds.AT_ONCE.items()}
        self._work = threading.Lock()  # Guards _working.
        self._working: dict[str, str] = {}  # Chat -> its project folder while a round or an undo changes it. Two chats may work at once, not in the same folder.
        self._chosen_folders: set[str] = set()  # Picked on the computer since the start.
        self.interrupted = [name for name, chat in chats if chat.running]
        for name in self.interrupted:
            self._close_interrupted(name)

    def _close_interrupted(self, name: str) -> None:
        chat = self.chats.get(name)
        with contextlib.suppress(OSError):
            rounds.count_half_done(chat.running)
        done = self._close_round(chat)
        self.chats.say(name, KITCHEN, tr("The restaurant was closed while work was going on, the round stopped halfway."), undo=done)

    # --- Work in the background -------------------------------------------------------------------------------------------

    def busy(self) -> list[str]:
        return list(self.status)

    def seconds(self, name: str) -> int:
        """How long the current piece of work has been going on."""
        return int(time.time() - self._begun.get(name, time.time())) if name in self.status else 0

    def _set_status(self, name: str, text: str) -> None:
        with self.lock:
            if name in self.status:
                self.status[name] = text
                self.chats.touch(name)

    def _is_stopping(self, name: str) -> Callable[[], bool]:
        return lambda: name in self._stopping

    def stop(self, name: str) -> None:
        with self.lock:
            if name in self.status:
                self._stopping.add(name)
                self.chats.touch(name)

    def stopping(self, name: str) -> bool:
        return name in self._stopping

    def _idle(self, name: str) -> Chat:
        chat = self.chats.get(name)
        if name in self.status:
            raise Refused(tr("Work is in progress in this chat."))
        return chat

    def _begin(self, name: str, status: str, work: Callable[[], str | None]) -> None:
        """Run work beside the server. When it ends well the next waiting message follows."""
        with self.lock:
            self.status[name], self._begun[name] = status, time.time()
            self.chats.touch(name)

        def run() -> None:
            result = None
            try:
                try:
                    result = work()
                except Stopped:
                    self.chats.say(name, KITCHEN, tr("Stopped."))
                except Exception as error:  # An error in the background must not get lost; it is shown in the chat.
                    result = PROBLEM
                    if not isinstance(error, KitchenError):
                        _log.exception("Work in a chat failed")
                    self.chats.say(name, KITCHEN, tr("Problem: {0}", error), tone="bad")
                if result:
                    self.finished(name, result)
            finally:
                with self.lock:  # No new message may slip in before the one that waits.
                    go_on = name not in self._stopping and result not in (PROBLEM, HALFWAY)
                    self.status.pop(name, None)
                    self.writing.pop(name, None)
                    self._stopping.discard(name)
                    self.chats.touch(name)
                    if go_on:
                        self.next(name)
        threading.Thread(target=run, daemon=True, name=f"chat {name}").start()

    def next(self, name: str) -> None:
        """Start the first waiting message. After a stop, an error or a restart only the user does this."""
        with self.lock:
            chat = self._idle(name)
            if chat.queue:
                request = chat.queue.pop(0)
                try:
                    self._start(name, request)
                except (KitchenError, OSError) as error:
                    self.chats.say(name, KITCHEN, tr("Problem: the next message could not be sent: {0}", error), tone="bad")

    @contextlib.contextmanager
    def _turn(self, name: str, member: Member) -> Iterator[None]:
        """Wait until the service is free. Stop works here too."""
        turns = self._turns[member.service]
        while not turns.acquire(timeout=0.5):
            process.check(self._is_stopping(name))
        try:
            process.check(self._is_stopping(name))
            if member.service == "local" and not ollama.start(stop=self._is_stopping(name)):
                raise Postponed(tr("Ollama could not be started."))
            yield
        finally:
            turns.release()

    # --- The backup chef ----------------------------------------------------------------------------------------------------

    def _backup(self, member: Member, photos: bool = False) -> Member | None:
        """The one from Settings, unless it uses the same quota or can't see the photos of this job."""
        other = team.active().get(settings.load()["backup_chef"])
        return other if other and other.account != member.account and (other.photos or not photos) else None

    def _with_backup(self, name: str, member: Member, work: Callable[[Member], _T], photos: bool = False) -> tuple[Member, _T]:
        """(who did it, result). When the member runs out of quota the backup chef does the same."""
        try:
            with self._turn(name, member):
                return member, work(member)
        except (QuotaExhausted, ContextExhausted):
            other = self._backup(member, photos)
            if not other:
                raise
        self.chats.say(name, KITCHEN, tr("{0} is out of quota, backup chef {1} took over.", member.name, other.name) + rounds.destination(other))
        self._set_status(name, tr("{0} is working", other.name))
        with self._turn(name, other):
            return other, work(other)

    # --- Messages -----------------------------------------------------------------------------------------------------------

    def _check_roles(self, roles: Any) -> dict[str, str]:
        if not isinstance(roles or {}, dict) or set(roles or {}) - set(STAGES):
            raise Refused(tr_core("Invalid stage."))
        roles = {stage: str(member) for stage, member in (roles or {}).items() if member}
        for stage, member in roles.items():
            if member not in team.active():
                raise Refused(tr("The member you picked for {0} is off or not installed. Pick another one under Stages.", tr(STAGES[stage])))
            if stage == "research" and not planning.searches_web(team.active()[member]):
                raise Refused(tr("{0} can't search the web. Pick another member for research, or add a web search plugin in Settings.",
                                 team.active()[member].name))
        return roles

    def _other_chat(self, name: str | None, other: str, readers: list[Member]) -> dict[str, Any]:
        """The chat whose text the user wants to be read. It is only read, never changed."""
        if other == name:
            raise Refused(tr("This chat is already being read, pick another one."))
        return {"title": self.chats.get(other).title, "by": ", ".join(member.name for member in readers),
                "outside": any(team.goes_to(member) for member in readers)}

    def send(self, name: str | None, text: str, mode: str = "chat", chef: str = "", photos: Sequence[str] = (), folder: str | None = None,
             other: str | None = None, roles: dict[str, str] | None = None) -> str:
        """A message from the user; name None begins a new chat. Returns the chat's id."""
        text = text.strip()
        words = team.without_mentions(text)
        if not isinstance(photos, (list, tuple)) or len(photos) > MOST_PHOTOS:
            raise Refused(tr("A message can have at most {0} photos.", MOST_PHOTOS))
        if not words and not photos or len(text) > settings.LIMIT_MESSAGE:
            raise Refused(tr("The message is empty or too long."))
        members, chef = team.active(), chef or team.default_chef()
        if chef not in members:
            raise Refused(tr("No AI is ready yet. Open Settings > AI services and connect one.") if not members else
                          tr("The chosen head chef is off or not installed. Pick another one."))
        if mode not in ("chat", "work"):
            raise Refused(tr_core("Invalid choice."))
        roles = self._check_roles(roles) if mode == "work" else {}
        pictures = [_photo(photo) for photo in photos]
        question = text if words else tr_core("{0} Look at this photo.", text).strip()  # "@gemma" with a photo is meant for Gemma, not for the chef.
        targets = [list(pair) for pair in team.share_out(question, members)]
        if missing := [one for one, _ in targets if one not in members]:
            raise Refused(tr("{0} is not installed on this computer or is turned off in Settings.", team.known()[missing[0]].name))
        to_chef = not targets
        targets = targets or [[chef, question]]
        only_local = mode == "chat" and all(not team.goes_to(members[member]) for member, _ in targets)
        with self.lock:
            readers = [members[roles.get("plan", chef)]] if mode == "work" else [members[member] for member, _ in targets]
            read = self._other_chat(name, other, readers) if other is not None else None
            if name is None:
                if folder is not None:
                    self.check_folder(folder)
                name = new_id()
                self.chats.add(name, Chat(title_of(words or tr("Photo")), folder or str(paths.WORK / name)))
            chat = self.chats.get(name)
            if len(chat.queue) >= LONGEST_QUEUE:
                raise Refused(tr("At most {0} messages can wait in line.", LONGEST_QUEUE))
            chat.archived = False  # A chat that goes on comes back to the list.
            chat.choices = {"chef": chef, "roles": roles if mode == "work" else chat.choices.get("roles", {})}  # A chat message keeps the roles of the work.
            files = []
            for picture in pictures:
                self.chats.photo_folder(name).mkdir(parents=True, exist_ok=True)
                files.append(secrets.token_hex(8) + (ONLY_LOCAL if only_local else ".jpg"))
                (self.chats.photo_folder(name) / files[-1]).write_bytes(picture)
            request = Request(text, question, mode, chef, targets, to_chef, files, read, other, roles, skills.called(text))
            if name in self.status:
                chat.queue.append(request)
                self.chats.save(name)
            else:
                self._start(name, request)
        return name

    def _start(self, name: str, request: Request) -> None:
        chat, photo_folder = self.chats.get(name), self.chats.photo_folder(name)
        other = (self.chats.get(request.other).title, list(self.chats.get(request.other).messages)) if request.other is not None else None
        talk = Talk(request.question, list(chat.messages), Path(chat.folder), [photo_folder / photo for photo in request.photos],
                    photo_folder if photo_folder.is_dir() else None, other, request.skills, self._is_stopping(name))
        known = team.known()
        if any(member not in known for member in (request.chef, *request.roles.values(), *(member for member, _ in request.targets))):
            raise Refused(tr("The chosen head chef is off or not installed. Pick another one."))
        self.chats.say(name, USER, request.text, photos=request.photos, read=request.read)
        if request.mode == "work":
            pending, chat.plan = chat.plan, None
            first = request.roles.get("research")
            status = tr("{0} is researching", known[first].name) if first else \
                tr("{0} is splitting the job", known[request.roles.get("plan", request.chef)].name)
            self._begin(name, status, lambda: self._plan(name, request, talk, pending))
        else:
            self._begin(name, tr("Thinking: {0}", ", ".join(known[member].name for member, _ in request.targets)),
                        lambda: self._answer(name, request, talk))

    def unqueue(self, name: str, request: str) -> None:
        with self.lock:
            chat = self.chats.get(name)
            chat.queue = [one for one in chat.queue if one.id != request]
            self.chats.save(name)

    # --- Chat mode ----------------------------------------------------------------------------------------------------------

    def _hear(self, name: str, by: str, text: str) -> None:
        """An answer that is still being written. A list of files the member wants to see is not one."""
        with self.lock:
            if name not in self.status:
                return
            answers = self.writing.setdefault(name, {})
            if _ASKS_FOR_FILES.match(text):
                answers.pop(by, None)
            else:
                answers[by] = text
            self.chats.touch(name)

    def _describe_photos(self, name: str, talk: Talk, members: Sequence[Member]) -> Talk:
        """If one of them can't see the photos, somebody who can writes down first what is on them. If that fails, whoever is asked says so."""
        blind, reader = [member for member in members if not member.photos], team.photo_reader()
        photos = conversation.unread_photos(talk, blind) if blind and reader else []
        if not photos or team.goes_to(reader) and not talk.photos:  # The page has said who reads the photos of this message, not older ones.
            return talk
        with self.lock:
            before = self.status.get(name, "")
        self._set_status(name, tr("{0} is reading the photo", reader.name))
        try:
            with self._turn(name, reader):
                text = conversation.describe(reader, photos, talk.stop)
        except Stopped:
            raise
        except KitchenError as error:
            _log.warning("%s couldn't read a photo: %s", reader.name, error)
            return talk
        finally:
            if before:
                self._set_status(name, before)
        self.chats.say(name, reader.name, text, seen=[photo.name for photo in photos])
        return replace(talk, messages=[*talk.messages, self.chats.get(name).messages[-1]], described=True)

    def _answer(self, name: str, request: Request, talk: Talk) -> str:
        known = team.known()
        talk = self._describe_photos(name, talk, [known[member] for member, _ in request.targets])
        waiting, results = [known[member].name for member, _ in request.targets], set()

        def one(target: Sequence[str]) -> None:
            member, steps = known[target[0]], []

            def reply(who: Member) -> str:
                return conversation.reply(who, replace(talk, request=target[1], steps=tuple(steps), heard=lambda text: self._hear(name, who.name, text)))
            try:
                by, free = member, False
                while True:
                    if request.to_chef:
                        by, answer = self._with_backup(name, by, reply, bool(talk.photos) and not talk.described)
                    else:
                        with self._turn(name, by):
                            answer = reply(by)
                    step = browser.wanted(answer) or (computer.wanted(answer) if computer.mode() != computer.OFF else None)
                    if not step:
                        break
                    if len(steps) >= computer.MOST:
                        raise Postponed(tr("It was stopped after {0} steps on the computer. Write again to let it go on.", computer.MOST))
                    if isinstance(step, browser.Step):
                        steps.append(self._take_browser_step(name, by, step, talk, steps))
                        continue
                    free, outcome = self._take_step(name, by, step, talk, free)
                    steps.append(outcome)
                with self.lock:  # The finished answer takes the place of the one that was being written.
                    self.writing.get(name, {}).pop(by.name, None)
                    self.chats.say(name, by.name, answer or tr("(empty answer)"))
                results.add(QUESTION if answer.endswith("?") and (request.to_chef or member.service != "local") else ANSWER)
            except Stopped:
                pass
            except Exception as error:  # When one can't answer the others go on.
                if not isinstance(error, KitchenError):
                    _log.exception("An answer failed")
                self.chats.say(name, KITCHEN, tr("{0} couldn't answer: {1}", member.name, error), tone="bad")
            finally:
                browser.finish(steps)
                with self.lock:
                    self.writing.get(name, {}).pop(member.name, None)
                    waiting.remove(member.name)
                    if waiting:
                        self._set_status(name, tr("Thinking: {0}", ", ".join(waiting)))
        with ThreadPoolExecutor(len(request.targets)) as pool:
            list(pool.map(one, request.targets))
        process.check(talk.stop)
        return QUESTION if QUESTION in results else ANSWER if results else PROBLEM

    def _take_step(self, name: str, member: Member, step: computer.Step, talk: Talk, free: bool) -> tuple[bool, str]:
        """(whether the user has allowed the rest of this answer too, the step and its result for the member)"""
        local = member.service == "local"
        with self.lock:
            self.writing.get(name, {}).pop(member.name, None)
        try:
            computer.check(step, talk.folder)
        except Refused as error:
            self.chats.say(name, KITCHEN, str(error), tone="bad")
            return free, computer.result(step, False, str(error), local)
        if computer.mode() == computer.ASK and not free:
            answer = self._ask_permission(name, member, step, talk.stop)
            if answer not in ("allow", "rest"):
                self.chats.say(name, KITCHEN, tr("Not allowed: {0}", f"`{step.what[:300]}`"))
                return free, computer.result(step, False, tr_core("The user did not allow this step. Don't try it in another way; answer without it."), local)
            free = answer == "rest"
        if computer.mode() == computer.OFF:  # Turned off while the question was open.
            return free, computer.result(step, False, tr_core("Working on the computer has been turned off."), local)
        self._set_status(name, tr("{0} is working on the computer", member.name))
        well, output = computer.do(step, talk.folder, talk.stop)
        _log.info("Step on the computer in chat %s by %s: %s, %s", name, member.id, step.kind, "ok" if well else "failed")
        line = f"**{member.name}** · {step.title()}: `{step.what[:300]}`"
        self.chats.say(name, KITCHEN, line if well else f"{line}\n{output[:200]}", tone="good" if well else "bad")
        self._set_status(name, tr("Thinking: {0}", member.name))
        return free, computer.result(step, well, output, local)

    def _take_browser_step(self, name: str, member: Member, step: browser.Step, talk: Talk, owner: list[str]) -> str:
        """The step and its result for the member. Whatever could change something is asked every time, also if everything on the computer is allowed."""
        with self.lock:
            self.writing.get(name, {}).pop(member.name, None)
        try:
            if step.kind == "open" and (new := browser.asks_for(step, owner)):
                goes = team.goes_to(member) or member.name
                new = replace(new, why=tr("A browser window opens on your computer, for this answer only. What is read there goes to {0}.", goes))
                if self._ask_permission(name, member, new, talk.stop) != "allow":
                    self.chats.say(name, KITCHEN, tr("Not allowed: {0}", f"`{new.what}`"))
                    return f"[browser open] {new.what}\n{tr_core('Failed')}:\n" + tr_core("The user did not allow this step. Don't try it in another way; answer without it.") + "\n"
                browser.connect(new.what, owner)
            if step.kind != "look":
                step = browser.prepare(step, talk.folder, owner)
        except Refused as error:
            return f"[browser {step.kind}] {tr_core('Failed')}:\n{error}\n"
        told = Mask().hide(step.what.partition("?")[0][:300])  # An address can have a key after the "?".
        if step.kind != "look" and not step.free and self._ask_permission(name, member, step, talk.stop) != "allow":
            self.chats.say(name, KITCHEN, tr("Not allowed: {0}", f"`{told}`"))
            return f"[browser {step.kind}] {told}\n{tr_core('Failed')}:\n" + tr_core("The user did not allow this step. Don't try it in another way; answer without it.") + "\n"
        self._set_status(name, tr("{0} is working in the browser", member.name))
        well, output = browser.do(step, talk.stop, owner)
        _log.info("Step in the browser in chat %s by %s: %s, %s", name, member.id, step.kind, "ok" if well else "failed")
        if step.kind != "look":
            line = f"**{member.name}** · {step.title()}: `{told}`"
            self.chats.say(name, KITCHEN, line if well else f"{line}\n{output[:200]}", tone="good" if well else "bad")
        self._set_status(name, tr("Thinking: {0}", member.name))
        told += f" = {json.dumps(step.content, ensure_ascii=False)}" if step.kind == "type" else ""  # Only for the member, which starts anew with every step.
        return f"[browser {step.kind}] {told}\n{tr_core('Result') if well else tr_core('Failed')}:\n{output}\n"

    def _ask_permission(self, name: str, member: Member, step: computer.Step | browser.Step, stop: Callable[[], bool]) -> str:
        asking = Asking(member.name, step)
        with self.lock:
            self.asking.setdefault(name, []).append(asking)
            self._set_status(name, tr("{0} is waiting for your permission", member.name))
        self.finished(name, PERMISSION)
        end = time.monotonic() + PERMISSION_SECONDS
        try:
            while not asking.given.wait(0.3):
                process.check(stop)
                if isinstance(step, browser.Step):
                    if time.monotonic() > end or step.kind != "connect" and not browser.connected():
                        return "deny"
                elif time.monotonic() > end or computer.mode() != computer.ASK:  # Changed in the meantime: then the setting decides.
                    return "allow" if computer.mode() == computer.ALL else "deny"
            return asking.answer
        finally:
            with self.lock:
                self.asking[name].remove(asking)
                if not self.asking[name]:
                    del self.asking[name]
                self.chats.touch(name)

    def permit(self, name: str, asked: str, answer: str) -> None:
        with self.lock:
            asking = next((one for one in self.asking.get(name, ()) if one.id == asked and not one.given.is_set()), None)
            if not asking:
                raise Refused(tr("This question has already been answered."))
            if answer not in ("allow", "rest", "deny") or answer == "rest" and isinstance(asking.step, browser.Step):
                raise Refused(tr_core("Invalid choice."))
            asking.answer = answer
            asking.given.set()

    # --- Work mode: the plan ------------------------------------------------------------------------------------------------

    def _plan(self, name: str, request: Request, talk: Talk, pending: Plan | None) -> str:
        """Research, plan and task texts. A stage without a member of its own is done by the chef; if the plan and the texts stay with the
        same member they are written in one go."""
        chat, known, roles = self.chats.get(name), team.known(), request.roles
        chef = known[request.chef]
        planner = known[roles.get("plan", request.chef)]
        writer = known[roles.get("prompts", request.chef)]
        writer = None if writer is planner else writer
        note = None
        try:
            talk.folder.mkdir(parents=True, exist_ok=True)
            researcher = known[roles["research"]] if "research" in roles else None
            if not (researcher and researcher.photos):  # Otherwise the research note says what is on the photo.
                talk = self._describe_photos(name, talk, [planner, *([researcher] if researcher else [])])
            photos_seen = talk.photos
            if "research" in roles:
                note, photos_seen = self._research(name, known[roles["research"]], planner, talk, pending)
            empty = [member.meter for member in team.active().values() if self.quota.empty(member.meter)]
            own = replace(talk, photos=photos_seen)
            by, (summary, tasks) = self._with_backup(name, planner, lambda who: planning.make(
                who, who if planner is chef else chef, own, pending, writer, note, empty), bool(photos_seen) and not talk.described)
        except Exception:
            chat.plan = pending  # The plan the user already had must not get lost because nobody could answer.
            raise
        if planner is chef:
            chef = by  # Whoever takes over from a chef without quota keeps the job.
        if tasks is None:  # Nothing to plan: the chef does it as in the chat, with the same permissions.
            chat.plan = pending
            self._set_status(name, tr("Thinking: {0}", chef.name))
            return self._answer(name, replace(request, targets=[[chef.id, request.question]], to_chef=True), talk)
        plan = Plan(chef.id, tasks, checker=roles.get("check", ""), research=note, skills=request.skills, asked=request.chef)
        lines = [f"{number}. **{known[task.member].name}** → `{task.file}` ({tr('will change') if task.exists else tr('new file')}): {task.outcome}"
                 for number, task in enumerate(tasks, 1)]
        with self.lock:
            if not (tasks and writer):  # If there is only a question, the plan the user has stays.
                chat.plan = plan if tasks else pending
            self.chats.say(name, by.name, "\n".join([summary, *lines]))
        if tasks and writer:
            self._write_texts(name, plan, writer, by, chef, talk)
        return PLAN_READY if tasks else QUESTION

    def _research(self, name: str, member: Member, planner: Member, talk: Talk, pending: Plan | None) -> tuple[list[str], Sequence[Path]]:
        """([researcher, note], photos the planner still has to look at)"""
        if pending and pending.research and not talk.photos:  # The user corrects a plan; the same research must not use quota twice.
            self.chats.say(name, KITCHEN, tr("The research note ({0}) is still here, no new research was done.", pending.research[0]))
            self._set_status(name, tr("{0} is splitting the job", planner.name))
            return pending.research, ()
        if talk.photos and not (member.photos or planner.photos or talk.described):
            raise Postponed(tr("{0} can't see photos while splitting a job. Describe the photo in words.", planner.name))
        unseen = bool(talk.photos) and not member.photos and not talk.described
        own = replace(talk, photos=() if unseen else talk.photos, other=None)
        by, text = self._with_backup(name, member, lambda who: planning.research(who, planner, own, unseen), bool(own.photos) and not talk.described)
        self.chats.say(name, by.name, f"**{tr('Research')}**\n\n{text}")
        self._set_status(name, tr("{0} is splitting the job", planner.name))
        return [by.name, text], talk.photos if planner.photos else ()  # Otherwise the researcher has described it in the note.

    def _write_texts(self, name: str, plan: Plan, writer: Member, planner: Member, chef: Member, talk: Talk) -> None:
        self._set_status(name, tr("{0} is writing the prompts", writer.name))
        own = replace(talk, photos=talk.photos if writer.photos else (), other=None)
        try:
            by, plan.tasks = self._with_backup(name, writer, lambda who: planning.write_texts(who, planner.name, plan.tasks, own, plan.research))
            if writer is chef:
                plan.chef = by.id
            self.chats.say(name, KITCHEN, tr("The prompts were written by {0}.", by.name))
        except Stopped:
            raise
        except Exception as error:
            raise Postponed(tr("{0} couldn't write the prompts: {1}\nThe plan is still here, but its tasks have only a short description and no "
                               "tests. You can approve it as it is, or pick another member under Stages and write \"write the prompts\" in Work mode.",
                               writer.name, error)) from error
        finally:
            with self.lock:
                self.chats.get(name).plan = plan
                self.chats.save(name)

    def _pending(self, name: str, plan: str) -> tuple[Chat, Plan]:
        chat = self._idle(name)
        if not chat.plan or chat.plan.id != plan:
            raise Refused(tr("This plan is no longer valid."))
        return chat, chat.plan

    def assign(self, name: str, plan: str, task: int | str | None, member: str) -> None:
        """Give one task, all of them (None) or the final check ("check") of a plan to another member."""
        with self.lock:
            _, pending = self._pending(name, plan)
            if member not in team.active() and (task, member) != ("check", ""):  # Empty: the chef checks.
                raise Refused(tr("This member is off or not installed."))
            if task == "check":
                pending.checker = member
            else:
                if task is not None and (type(task) is not int or not 0 <= task < len(pending.tasks)):
                    raise Refused(tr_core("Task not found."))
                for one in pending.tasks if task is None else [pending.tasks[task]]:
                    one.member, one.chosen = member, True
            self.chats.save(name)

    def drop_plan(self, name: str) -> None:
        with self.lock:
            self._idle(name).plan = None
            self.chats.save(name)

    # --- Work mode: carrying it out -----------------------------------------------------------------------------------------

    @staticmethod
    def _key(folder: str | Path) -> str:
        return os.path.normcase(os.path.realpath(folder))

    def _claim(self, name: str, folder: str | Path) -> bool:
        """False if another chat is changing this folder right now."""
        with self._work:
            if self._key(folder) in self._working.values():
                return False
            self._working[name] = self._key(folder)
            return True

    def _release(self, name: str) -> None:
        with self._work:
            self._working.pop(name, None)

    def _changing(self, folder: str | Path) -> bool:
        with self._work:
            return self._key(folder) in self._working.values()

    def approve(self, name: str, plan: str, chef: str = "", members: list[str] | None = None) -> None:
        """members: those on the user's screen. If somebody changed them on another device, nobody approves what they haven't seen."""
        with self.lock:
            chat, approved = self._pending(name, plan)
            if members is not None and members != [task.member for task in approved.tasks]:
                raise Refused(tr("The members who will do the tasks have changed. Take a look and approve again."))
            if not self._claim(name, chat.folder):
                raise Refused(tr("Another chat is changing this project folder. Approve when it's done."))
            chat.plan, chat.running = None, approved
            new, known = team.active().get(chef), team.known()
            if new and new.id not in (approved.chef, approved.asked or approved.chef):
                # The user has picked another chef since, mostly because the old one's quota is used up: the new one goes on with the plan.
                old, approved.chef = known[approved.chef], new.id
                for task in approved.tasks:
                    if known[task.member].service == old.service and not task.chosen and new.service != "local":
                        task.member = new.id
                self.chats.say(name, KITCHEN, tr("{0} took over the plan.", new.name))
            self.chats.save(name)
            self._begin(name, tr("The kitchen is working"), lambda: self._cook(name, approved))

    def _close_round(self, chat: Chat) -> str:
        """What is left becomes a plan to approve again, what has changed can be undone. Returns the round's id if there is something to undo."""
        plan, chat.running = chat.running, None
        chat.plan = plan.rest() or chat.plan
        if not plan.changed:
            return ""
        chat.rounds[plan.id] = Round(**rounds.as_round(plan))
        while len(chat.rounds) > _KEPT_ROUNDS:
            chat.rounds.pop(next(iter(chat.rounds)))
        return plan.id

    def _cook(self, name: str, plan: Plan) -> str | None:
        chat, known, stop, record = self.chats.get(name), team.known(), self._is_stopping(name), []
        talk = Talk("", list(chat.messages), Path(chat.folder), stop=stop)
        backup = self._backup(known[plan.chef])
        everyone = [*(known[task.member] for task in plan.tasks), known[plan.chef], *([backup] if backup else [])]
        local = next((member for member in everyone if member.service == "local"), None)

        def say(text: str, tone: str = "") -> None:
            record.append(text)
            self.chats.say(name, KITCHEN, text, tone=tone)
        complete = False
        try:
            with self._turn(name, local) if local else contextlib.nullcontext():
                complete = rounds.carry_out(plan, chat.folder, say, lambda text: self._set_status(name, text), stop, backup)
        except Stopped:
            say(tr("Stopped."))
        except Exception as error:  # Whatever happens, the round is closed and what was written can be undone.
            if not isinstance(error, KitchenError):
                _log.exception("A round failed")
            say(tr("Problem: {0}", error), tone="bad")
        finally:
            with self.lock:
                done = self._close_round(chat)
                self.chats.save(name)
            self._release(name)
        if done:
            text = tr("Order up! Files written: {0}.", len(plan.changed)) if complete else \
                tr("The round stopped halfway. Files written: {0}.", len(plan.changed))
            self.chats.say(name, KITCHEN, text, undo=done, tone="good" if complete else "")
        if stop():
            return None
        self._report(name, plan, "\n".join(record), talk)
        return FINISHED if complete else HALFWAY

    def _report(self, name: str, plan: Plan, record: str, talk: Talk) -> None:
        member = team.active().get(plan.checker) or team.known()[plan.chef]
        self._set_status(name, tr("{0} is checking the result", member.name))
        try:
            by, (text, correction) = self._with_backup(name, member, lambda who: planning.report(who, plan, record, talk))
        except Stopped:
            return
        except Postponed as error:
            self.chats.say(name, KITCHEN, tr("The chef couldn't write the report: {0}", error), tone="bad")
            return
        with self.lock:
            self.chats.say(name, by.name, text)
            rest = self.chats.get(name).plan
            if correction and rest:  # The user may have dropped the plan while the report was being written.
                for field, value in correction.items():
                    setattr(rest.tasks[0], field, value)
                rest.id = new_plan_id()  # A page that is still open must not approve a test it hasn't shown.
                self.chats.say(name, KITCHEN, tr("The stuck task ({0}) was corrected in the plan. Open it there to see what will run, then press "
                                                 "Continue.", rest.tasks[0].file))

    def undo(self, name: str, done: str) -> None:
        with self.lock:
            chat = self._idle(name)
            if done not in chat.rounds:
                raise Refused(tr("This round has already been undone."))
            if not self._claim(name, chat.rounds[done].folder):
                raise Refused(tr("The kitchen is busy. Undo when it's done."))
            try:
                files = list(chat.rounds[done].changed)
                skipped = rounds.undo(chat.rounds[done])
            except (OSError, KitchenError) as error:
                raise Refused(tr("Could not undo: {0}", error)) from error
            finally:
                self._release(name)
            del chat.rounds[done]
            back = [file for file in files if file not in skipped]
            self.chats.say(name, KITCHEN, (tr("Undone: {0}.", ", ".join(back)) if back else tr("No file was undone."))
                           + (" " + tr("Left alone because they changed afterwards: {0}.", ", ".join(skipped)) if skipped else ""))

    # --- Results that can be opened -----------------------------------------------------------------------------------------

    @staticmethod
    def openable(chat: Chat) -> dict[str, list[str]]:
        """Round -> files. Only the last state is on the disk, so a file belongs to the newest round that changed it."""
        seen, found = set(), {}
        for name, done in reversed(list(chat.rounds.items())):
            found[name] = [file for file in rounds.openable(done) if (done.folder, file) not in seen]
            seen |= {(done.folder, file) for file in found[name]}
        return found

    def folder_of_result(self, name: str, file: str) -> Path:
        with self.lock:
            for done in reversed(list(self.chats.get(name).rounds.values())):
                if file in rounds.openable(done):
                    return Path(done.folder)
        raise Refused(tr("This file no longer exists or was undone."))

    def files_of(self, name: str, files: list[str]) -> dict[str, Path]:
        """The files of the chat's project folder among those that a message mentions. A name without a folder may be anywhere in it."""
        with self.lock:
            folder = self.chats.get(name).folder
        found, by_name = {}, None
        for asked in files if folder else ():
            file = asked.replace("\\", "/")
            if file.startswith("//"):  # An address of another computer is never looked up: Windows would sign in there.
                continue
            with contextlib.suppress(Refused, OSError, ValueError):
                path = project.inside(folder, file)
                if not path.is_file() and "/" not in file:
                    if by_name is None:
                        by_name = {}
                        for one in sorted(project.files(folder), key=lambda one: one.stat().st_mtime):
                            by_name[one.name.lower()] = one  # The newest of those with the same name.
                    if one := by_name.get(file.lower()):
                        path = project.inside(folder, one.relative_to(folder).as_posix())
                if path.is_file():
                    found[asked] = path
        return found

    def file_of(self, name: str, file: str) -> Path:
        if path := self.files_of(name, [file]).get(file):
            return path
        raise Refused(tr("This file no longer exists or was undone."))

    def run_result(self, name: str, file: str, text: str) -> dict[str, Any]:
        """Run a program the team has written. text: what the user types for its input() calls."""
        folder = self.folder_of_result(name, file)
        if not file.endswith(".py"):
            raise Refused(tr("Only Python programs can be run."))
        if self._changing(folder):
            raise Refused(tr("The kitchen is busy. Run it when it's done."))
        well, output, late = process.run_written([project.python_of(folder), str(project.inside(folder, file))], folder, PROGRAM_SECONDS, text)
        return {"ok": well, "output": output.strip(), "late": late, "wants_input": "EOFError" in output}

    # --- Project folders ----------------------------------------------------------------------------------------------------

    def allow_folder(self, folder: str) -> None:
        """Chosen on the computer itself."""
        self._chosen_folders.add(folder)

    def folders(self) -> list[dict[str, str]]:
        """The folders that can also be picked from the phone: those a chat uses and those chosen on the computer."""
        names = {folder: Path(folder).name or folder for folder in sorted(self._chosen_folders)}
        for _, chat in sorted(self.chats, key=lambda pair: -pair[1].time):
            path = Path(chat.folder)
            if str(path) in names:
                continue
            with contextlib.suppress(OSError, StopIteration):  # Deleted folders are not listed, nor the empty ones of the restaurant.
                path.parent != paths.WORK or next(path.iterdir())
                if path.is_dir():
                    names[str(path)] = chat.title if path.parent == paths.WORK else path.name or str(path)
        return [{"path": path, "name": name} for path, name in names.items()]

    def check_folder(self, folder: str) -> None:
        if Path(folder) not in {Path(one["path"]) for one in self.folders()}:  # C:/a and C:\\a are the same folder.
            raise Refused(tr("This folder has to be chosen on the computer first."))

    def set_folder(self, name: str, folder: str) -> None:
        with self.lock:
            self.check_folder(folder)
            chat = self._idle(name)
            if chat.plan:
                raise Refused(tr("The folder can't change while a plan is waiting."))
            chat.folder = folder
            self.chats.save(name)
