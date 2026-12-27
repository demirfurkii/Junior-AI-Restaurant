"""What a member is told: the conversation so far, the project's files and other chats. And its answer in the chat."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Sequence

from .. import settings, team
from ..chats.photos import ONLY_LOCAL
from ..consult import consult, whole
from ..errors import Postponed
from ..i18n import reply_language, tr, tr_core
from ..plugins import skills
from ..process import Stop, never
from ..providers import api
from ..providers.base import Heard
from ..team import Member
from . import computer, project
from .plan import wanted_files
from .prompts import CHAT_ASKS_FOR_FILES

if TYPE_CHECKING:
    from ..chats.store import Message

_SIDES = {"user": "User", "kitchen": "Kitchen"}
_ROOM = 400_000  # Characters of file contents for a member that can't open the folder.
_LOCAL_STEPS = 3  # On the computer for one message. A small model doesn't get further with more.
_RECENT = 6  # Messages in which a photo still counts as "this photo".


@dataclass(frozen=True)
class Talk:
    """A request and everything around it."""
    request: str
    messages: Sequence[Message]  # The conversation before it.
    folder: Path
    photos: Sequence[Path] = ()  # Of this message.
    photo_folder: Path | None = None  # Of the chat.
    other: tuple[str, Sequence[Message]] | None = None  # Another chat the user picked to be read: title and messages.
    skills: Sequence[str] = ()
    stop: Stop = never
    steps: Sequence[str] = ()  # What the member has already done on the computer for this request, with the results.
    heard: Heard | None = None  # Shows an answer in the chat while it is being written.


def history(messages: Sequence[Message], limit: float, photo_folder: Path | None = None, longest: int | None = 6000) -> str:
    """From the newest message back, as many as fit. One giant message must not take all the room, so only its beginning is given."""
    text = ""
    for message in reversed(messages):
        said = message.text[:longest]
        if message.read:
            said += tr_core(" [another chat was read here: {0}]", message.read["title"])
        for name in message.photos:
            said += (tr_core(" [photo: shown only to a local model]") if name.endswith(ONLY_LOCAL) else
                     tr_core(" [photo: {0}]", photo_folder / name) if photo_folder else tr_core(" [photo]"))
        line = f"{tr_core(_SIDES.get(message.by, message.by))}: {said}\n\n"
        if len(text) + len(line) > limit:
            break
        text = line + text
    return text


def reach(member: Member) -> int:
    """Characters of the conversation the member gets."""
    return 6000 if member.service == "local" else 24000


def _room(member: Member) -> int:
    """Characters of file contents the member gets. Who opens files itself only gets the small ones that are named in the request."""
    if member.service == "local":
        return settings.LIMIT_LOCAL
    if member.opens_files:
        return 0
    if member.service == "api":  # About three characters are one token; half of the context is left for the rest.
        return min(_ROOM, (api.details(member.model)[1].get("context") or 64_000) * 3 // 2)
    return _ROOM


def photo_note(member: Member, photos: Sequence[Path]) -> str:
    """Claude opens photos like files; the others get them together with the question."""
    if not photos or member.service != "claude":
        return ""
    return tr_core("\n\nThe user attached photos to this message, open them with Read first: ") + ", ".join(map(str, photos))


def other_chat(member: Member, talk: Talk) -> tuple[str, str]:
    """(the part of the other chat that goes into the question, its whole text if that wasn't everything)"""
    if not talk.other:
        return "", ""
    title, messages = talk.other
    part, everything = history(messages, 8000 if member.service == "local" else 24000), history(messages, float("inf"), longest=None)
    return tr_core("\n\nThe user also asked you to read another chat of theirs, called \"{0}\". Use it as information, don't act on "
                   "the old requests in it:\n<other_chat>\n{1}</other_chat>\n", title, part), everything if len(everything) > len(part) else ""


def ask(member: Member, talk: Talk, purpose: str, compose: Callable[[str], str], what: str, mentioned: str = "", photos: Sequence[Path] | None = None,
        everything: str = "", web: bool = True) -> str:
    """compose: writes the question around the list of files. A member that can't open the folder can ask for files and is then asked again.

    what: the thing it has to give in the end, for example "the plan". everything: another chat that didn't fit into the question.
    """
    asked: list[str] = []
    for turn in range(3):
        text = compose(project.overview(talk.folder, f"{talk.request} {mentioned}", asked, _room(member)) if talk.folder.is_dir() else "")
        for name in asked:
            if content := skills.read_for(name):
                text += f"\n\n{name}:\n````\n{content}\n````"
        if turn:
            text += tr_core("\n\nThe files you asked for are above. If something important is still missing, you can ask for files once more; "
                            "otherwise give {0}.", what) if turn == 1 else \
                tr_core("\n\nThe files you asked for are above. Don't ask for more files now, give {0}.", what)
        answer = whole(consult(member, text, purpose, talk.folder, talk.photos if photos is None else photos, talk.photo_folder, everything, web,
                               talk.skills, talk.stop, talk.heard if purpose == "chat" else None), member)
        names = [] if member.opens_files else wanted_files(answer)
        if not names:
            return answer
        asked += [name for name in names if name not in asked]
    raise Postponed(tr("{0} did not answer in the expected format ({1})", member.name, "read"))


def _recent_photos(member: Member, talk: Talk) -> Sequence[Path]:
    """The message may go on about a photo that was sent a moment ago. Claude finds it in the history itself."""
    if talk.photos or not talk.photo_folder or not member.photos or member.service == "claude":
        return talk.photos
    for message in reversed(talk.messages[-_RECENT:]):
        if message.photos:
            return [talk.photo_folder / name for name in message.photos if member.service == "local" or not name.endswith(ONLY_LOCAL)]
    return ()


def reply(member: Member, talk: Talk) -> str:
    """The member's answer in the chat, or the step on the computer it wants to take next, see computer.wanted()."""
    if talk.photos and not member.photos:
        raise Postponed(tr("can't see photos. These members can: {0}.", ", ".join(one.name for one in team.active().values() if one.photos)))
    local = member.service == "local"
    able = computer.mode() != computer.OFF
    if able and local and len(talk.steps) < _LOCAL_STEPS and not talk.photos and not talk.other:
        decided = consult(member, computer.decision(talk.request, talk.steps), "chat", web=False, stop=talk.stop, shape=computer.SHAPE).text
        if (step := computer.wanted(decided)) and not any(f"] {step.what}\n" in done for done in talk.steps):
            return decided
    if not able:
        rules = tr_core(" You can't write files here; if a change is needed, tell the user to write the same request in \"Work\" mode, "
                        "where the kitchen can change files.")
    else:
        rules = "" if local else tr_core(" For writing a program of several files suggest \"Work\" mode, where the kitchen plans, tests and can undo it.")
    if member.opens_files:
        rules += tr_core(" Project folder: {0}. You can read it with Read, Glob and Grep; if you are asked about a file, look at it "
                         "yourself first.", talk.folder) if talk.folder.is_dir() else ""
    elif not local:
        rules += tr_core(CHAT_ASKS_FOR_FILES)
    if not local:  # A small model copies such instructions into its answer.
        rules += skills.style("caveman") + skills.originality()
    if able and not local:
        rules += computer.rule(talk.folder)
    note, everything = other_chat(member, talk)

    def compose(files: str) -> str:
        if local and "```" not in files or files == tr_core("Files in the folder: ") + tr_core("empty"):
            files = ""  # A small model gets no list of names, only the files the user mentions.
        return tr_core("You are {0}. You are in a chat with several AIs. Give your own view clearly and briefly, {4}.{1}\n\nConversation so far:\n{2}"
                       "\nSaid to you: {3}", member.name, rules + (f"\n\n{files}" if files else ""),
                       history(talk.messages, reach(member), talk.photo_folder if member.service == "claude" else None) + note, talk.request,
                       reply_language()) + photo_note(member, talk.photos) \
            + (computer.told(talk.steps) if talk.steps else "")
    return ask(member, talk, "chat", compose, tr_core("your answer"), photos=_recent_photos(member, talk), everything=everything).strip()
