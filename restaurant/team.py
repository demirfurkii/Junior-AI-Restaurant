"""The team: who is installed, who is turned on, what each member can do and where a text goes that is sent to it.

No service is required. Any member that is ready can be the head chef.
"""
from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, replace

from . import paths, settings, storage, system
from .errors import Hopeless, Postponed
from .i18n import later, tr, tr_core
from .providers import api, claude, google, ollama, openai

SERVICES = ("claude", "openai", "google", "local", "api")


@dataclass(frozen=True)
class Member:
    id: str  # What the user writes after @.
    name: str
    service: str
    model: str
    efforts: tuple[str, ...] = ()
    core: bool = False  # Belongs to @everyone and to the list the planner chooses from.
    offered: bool = True  # The service still has this model. Old plans keep the names of those it doesn't have any more.
    photos: bool = False
    tools: bool = False  # Only for local and API models: they can look into the folder with our tools.

    @property
    def group(self) -> str:
        """The heading the member stands under."""
        return "google_claude" if self.meter == "google_claude" else self.service

    @property
    def meter(self) -> str:
        """The quota the member uses. Google counts Gemini and Claude separately, Anthropic has limits for single models."""
        if self.service == "google":
            return "google_claude" if google.family(self.model) == "claude" else "google"
        return self.id if self.service == "claude" else self.service

    @property
    def account(self) -> str:
        """What a member shares with others when its quota or balance is used up."""
        return f"api:{api.split(self.model)[0]}" if self.service == "api" else self.group

    @property
    def opens_files(self) -> bool:
        """Looks into the project folder itself. The others get the files they ask for from the kitchen."""
        return self.service == "claude" or self.tools


_CORE = {
    "opus": Member("opus", "Claude Opus", "claude", "opus", tuple(claude.EFFORTS), True, photos=True),
    "sonnet": Member("sonnet", "Claude Sonnet", "claude", "sonnet", tuple(claude.EFFORTS), True, photos=True),
    "haiku": Member("haiku", "Claude Haiku", "claude", "haiku", tuple(claude.EFFORTS), True, photos=True),
    "gpt": Member("gpt", "GPT-6.3 Astra", "openai", openai.DEFAULT, tuple(claude.EFFORTS), True, photos=True),
    "antigravity": Member("antigravity", "Antigravity", "google", google.DEFAULT, tuple(google.LEVELS[:4]), True),
}
LOCAL_NAMES = {"qwen3.5:4b": ("qwen4", "Qwen 3.5 4B"), "qwen3:8b": ("qwen8", "Qwen 3 8B"), "gemma3:4b": ("gemma", "Gemma 3 4B")}
_PREFERRED = ("sonnet", "gpt", "antigravity", "opus", "haiku")  # As head chef, when the user hasn't chosen one.

# What the user reads about a member: good at, weak at, cost. The scores of the local ones come from benchmark.py.
_ABOUT = later({
    "opus": ("Head chef work: splitting big jobs, tracking down hard bugs, changing existing code. Can see photos",
             "Slower than Sonnet and uses up quota the fastest", "Claude quota"),
    "sonnet": ("Everyday coding, bug fixes, well-written text. Can see photos", "Opus is better at very complex plans", "Claude quota"),
    "haiku": ("Quick questions, summaries, small clear tasks. Can see photos", "Sonnet and Opus are better at complex work", "Claude quota"),
    "gpt": ("Complex code, research, a second opinion. The most capable GPT model",
            "The text and the files it needs go to OpenAI. It doesn't open the folder itself, it asks the kitchen for files", "ChatGPT quota"),
    "antigravity": ("Single-file code and writing; a strong pair of hands. Runs Google's default model",
                    "The text and the files it needs go to Google. It doesn't open the folder itself and can't see photos", "Google quota"),
    "qwen4": ("Small, clear Python tasks, simple maths, format conversion. 6/10 in our test and the fastest. Can see photos",
              "Skips rules and mixes up names; don't trust it without a test", "Free, runs on your computer"),
    "qwen8": ("Small code that takes a bit more thought, such as classes and algorithms. 5/10 in our test",
              "About 4 times slower than Qwen 4B, can't see photos", "Free, runs on your computer"),
    "gemma": ("Short summaries, simple text, sorting into categories. Can see photos, and they never leave your computer",
              "Weak at code: 3/10 in our test", "Free, runs on your computer"),
})
# Good at, for the other models: the service's own description, found by a word in the model's name.
_GOOD_AT = later({"claude": "The previous version of Claude, runs on your Google account: doesn't use your Claude quota",
            "neon": "Work that needs deep thinking; Antigravity's default model", "carbon": "Work that needs deep thinking",
            "helium": "Fast and economical; focused code", "hydrogen": "The model Google uses when Helium is unavailable",
            "astra": "Complex code and expert work", "sol": "Code and everyday work", "terra": "Fast and economical; clear, clean text",
            "luna": "Easy work: summaries, small clear code. Fast and economical"})
# What the planner reads about a member.
_FOR_PLANNER = {
    "qwen4": "fast local model, simple and clear tasks",
    "qwen8": "slow local model",
    "gemma": "weakest local model, only very simple text tasks",
    "sonnet": "strong, limited by quota; hard tasks and changing existing code. Can read the project folder itself",
    "opus": "like sonnet, stronger, and uses up quota faster",
    "haiku": "like sonnet but lighter; small and clear tasks",
}
_SERVICE_FOR_PLANNER = {
    "openai": "strong, limited by quota, the text goes to OpenAI; hard tasks. Don't give it tasks that contain passwords, keys or personal data",
    "google": "strong, limited by quota, the text goes to Google; hard tasks. Don't give it tasks that contain passwords, keys or personal data",
    "api": "the user pays for every request and the text goes to {0}; only when the user asks for it or nobody else can do the task",
    "local": "local model, simple and clear tasks",
}

_lock = threading.RLock()
_found: dict[str, Member] = {}  # Models of Google, OpenAI and Ollama beyond the core ones.
_programs: dict[str, tuple[float, bool]] = {}
mention = re.compile("")  # Matches "@name"; made new when the team changes.


def _slug(text: str) -> str:
    return re.sub(r"\W+", "_", text).strip("_").lower()


# --- Who there is ---------------------------------------------------------------------------------------------------------

def load() -> None:
    """The models that were found earlier. They are known before a service has been asked again."""
    saved = storage.read_json(paths.MODELS, {})
    with _lock:
        _found.clear()
        _found.update({name: Member(name, entry["name"], entry["service"], entry["model"], tuple(entry.get("efforts", ())), entry.get("core", False),
                                    entry.get("offered", True), entry.get("photos", False), entry.get("tools", False)) for name, entry in saved.items()})
    _renew()


def _renew() -> None:
    global mention
    mention = re.compile(r"(?<!\w)@(everyone|herkes|" + "|".join(sorted(map(re.escape, known()), key=len, reverse=True)) + r")\b", re.I)


def _api_members() -> dict[str, Member]:
    found = {}
    for connection, entry in api.connections().items():
        for model, about in entry["models"].items():
            name = _slug(f"{connection}_{model.rpartition('/')[2]}")
            if name in found or name in _CORE:
                name = _slug(f"{connection}_{model}")
            found[name] = Member(name, f"{about.get('name') or model} ({entry['name']})", "api", f"{api.PREFIX}{connection}/{model}",
                                 tuple(about.get("efforts", ())), photos=about.get("photos", False), tools=about.get("tools", True))
    return found


def known() -> dict[str, Member]:
    """Everyone, also those that aren't installed or not offered any more."""
    return {**_CORE, **_found, **_api_members()}


def name_of(model: str) -> str:
    return next((member.name for member in known().values() if member.model == model), model)


def _here(program: str) -> bool:
    checked, present = _programs.get(program, (0.0, False))
    if time.monotonic() - checked > 20 or not checked:
        present = system.find_program(program) is not None
        _programs[program] = time.monotonic(), present
    return present


def installed() -> dict[str, Member]:
    """Those whose program or model is on this computer, and the connected API models."""
    program = {"claude": "claude", "openai": "codex", "google": "agy"}
    return {name: member for name, member in known().items()
            if member.offered and (member.service in ("local", "api") or _here(program[member.service]))}


def active() -> dict[str, Member]:
    """Those that are on the screen and can be given work."""
    hidden = settings.load()["hidden_members"]
    return {name: member for name, member in installed().items() if name not in hidden}


def default_chef() -> str:
    """The chosen head chef, or the first member that is ready."""
    team, chosen = active(), settings.load()["chef"]
    if chosen in team:
        return chosen
    order = [*(name for name in _PREFERRED if name in team), *(name for name, member in team.items() if member.service != "api"), *team]
    return order[0] if order else ""


def photo_reader() -> Member | None:
    """Who describes a photo for the members that can't see it: a local model if there is one, because then the photo stays here. Never an
    API model, it costs money. Qwen 4B copies text more exactly than Gemma."""
    seeing = [member for member in active().values() if member.photos and member.service != "api"]
    best = settings.load()["worker"]
    return min(seeing, key=lambda member: (member.service != "local", member.id != best, member.id != "qwen4"), default=None)


def may_be_picked(member: Member) -> bool:
    """Without being asked for by name. An API model costs money with every request, so the user has to allow it."""
    return member.service != "api" or member.id in settings.load()["auto_members"]


# --- Asking the services what they offer ----------------------------------------------------------------------------------

def _store(service: str, listed: dict[str, Member]) -> bool:
    """Put the current list of a service into the team. What it no longer offers is hidden, not removed."""
    with _lock:
        new = {name: replace(member, offered=member.offered and member.service != service) for name, member in _found.items()}
        new |= {name: member for name, member in listed.items() if name not in _CORE}
        if new == _found:
            return False
        hidden = settings.load()["hidden_members"]
        main = {"openai": "gpt", "google": "antigravity"}.get(service)
        if main in hidden:  # The user doesn't use this service; its new models shouldn't appear either.
            settings.save(hidden_members=[*hidden, *(name for name in new if name not in _found and name not in hidden)])
        storage.write_json(paths.MODELS, {name: {"name": member.name, "service": member.service, "model": member.model, "efforts": member.efforts,
                                                 "core": member.core, "offered": member.offered, "photos": member.photos, "tools": member.tools}
                                          for name, member in new.items()})
        _found.clear()
        _found.update(new)
        _renew()
        return True


def refresh(service: str) -> bool:
    """Ask OpenAI's or Google's program for the models of this account. Sends no question and uses no quota."""
    source = {"openai": openai, "google": google}[service]
    listed = {}
    for model, (name, efforts) in source.models().items():
        if model != source.DEFAULT:
            slug = _slug(model.removeprefix("agy/"))
            listed[slug] = Member(slug, name, service, model, tuple(level for level in claude.EFFORTS if level in efforts), photos=service == "openai")
    return _store(service, listed)


def refresh_local() -> bool:
    """Every model in Ollama is a member. While Ollama is closed the last known list stays. Windows needs two seconds to find out that it is
    closed, so nothing that somebody waits for calls this."""
    listed = {}
    try:
        for model in ollama.installed():
            about = ollama.details(model["name"])
            if about["abilities"] and "completion" not in about["abilities"]:  # Such as models for search indexes.
                continue
            name, title = LOCAL_NAMES.get(model["name"], (_slug(model["name"].removesuffix(":latest")), model["name"].removesuffix(":latest")))
            listed[name] = Member(name, title, "local", model["name"], core=model["name"] in LOCAL_NAMES,
                                  photos="vision" in about["abilities"], tools="tools" in about["abilities"])
    except Postponed:
        return False
    if listed and not any(member.core for member in listed.values()):
        first = next(iter(listed))
        listed[first] = replace(listed[first], core=True)
    return _store("local", listed)


def forget_checks() -> None:
    """Look for the programs again at once, for example after one was installed."""
    _programs.clear()


def check(member: Member) -> str:
    """Can the member work? Sends no question. Returns a text if only its quota is used up, raises Postponed if it can't work."""
    if member.service == "api":
        api.details(member.model)
        return ""
    if member.service == "local":
        ollama.call("/api/version", seconds=3)
        return ""
    return {"claude": claude, "openai": openai, "google": google}[member.service].check(member.model)


# --- What the user and the planner read about them ------------------------------------------------------------------------

def goes_to(member: Member) -> str:
    """The company or the server that receives the text. Empty: it stays on this computer or in the user's own network."""
    if member.service == "api":
        try:
            return api.goes_to(member.model)
        except Hopeless:
            return member.name
    return {"claude": "Anthropic", "openai": "OpenAI", "google": "Google"}.get(member.service, "")


def about(member: Member) -> tuple[str, str, str]:
    """(good at, weak at, cost) in the user's language."""
    if member.id in _ABOUT:
        good, weak, cost = map(tr, _ABOUT[member.id])
        return good, weak, cost
    if member.service == "local":
        return (tr("Small, clear tasks and short texts. Can see photos") if member.photos else tr("Small, clear tasks and short texts"),
                tr("Check its work; small models make mistakes"), tr("Free, runs on your computer"))
    if member.service == "api":
        place = goes_to(member)
        weak = tr("The text and the files it needs go to {0}", place) if place else tr("Depends on the model and the computer it runs on")
        return (tr("Code and writing. Can see photos") if member.photos else tr("Code and writing"), weak,
                tr("You pay {0} for every request", place) if place else tr("Free, runs in your own network"))
    good = next((tr(text) for word, text in _GOOD_AT.items() if word in member.model), tr("Code and writing"))
    main = "gpt" if member.service == "openai" else "antigravity"
    return good, tr(_ABOUT[main][1]), tr("Google quota, the share reserved for Claude") if member.meter == "google_claude" else tr(_ABOUT[main][2])


def for_planner(member: Member) -> str:
    if member.id in _FOR_PLANNER:
        return tr_core(_FOR_PLANNER[member.id])
    text = tr_core(_SERVICE_FOR_PLANNER.get(member.service, "strong"), goes_to(member) or tr_core("the user's own server"))
    return text if member.core else tr_core("the {0} model. {1}", member.name, text)


# --- "@name" in a message -------------------------------------------------------------------------------------------------

def without_mentions(text: str) -> str:
    return mention.sub("", text).strip(" \n\t,;:")


def mentioned(text: str) -> set[str]:
    return {name.lower() for name in mention.findall(text)}


def share_out(text: str, team: dict[str, Member]) -> list[tuple[str, str]]:
    """"@sonnet do this @gpt do that" -> [(member, question)]. What stands before the first @ is for all of them."""
    parts = mention.split(text)
    common, result, waiting = parts[0].strip(), [], []
    for name, question in zip(parts[1::2], parts[2::2]):
        everyone = name.lower() in ("everyone", "herkes")
        # Not all of a service's twenty models at once, and none the user would have to pay for.
        waiting += [one for one, member in team.items() if member.core or one in settings.load()["auto_members"]] if everyone else [name.lower()]
        question = question.strip(" \n\t,;:")
        if question:
            result += [(one, f"{common}\n{question}".strip()) for one in dict.fromkeys(waiting)]
            waiting = []
    return result + [(one, common) for one in dict.fromkeys(waiting) if common]


load()
