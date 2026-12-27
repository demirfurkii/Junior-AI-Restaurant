"""What is left of the Claude, ChatGPT and Google quota. Only numbers the services give themselves; asking for them uses no quota."""
from __future__ import annotations

import re
import threading
import time
from datetime import datetime
from typing import Any, Iterable

from .i18n import later, tr
from .providers import claude, google, openai

FRESH, WHILE_PLANNING, TOO_OLD = 300, 60, 1800  # Seconds: normally, while a plan waits for approval, and valid at most.
HOURS, WEEK = later(("5 hours", "Week"))
LITTLE = 20  # Percent. With this much or less left the user is warned before approving a plan.
SOURCES = {"opus": "claude", "sonnet": "claude", "haiku": "claude", "openai": "openai", "google": "google", "google_claude": "google"}
_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def local_time(text: str, now: datetime | None = None) -> float | None:
    """"Dec 25, 1:40pm" or "1:40pm" in the time of this computer. None if it isn't understood."""
    found = re.fullmatch(r"(?:([A-Za-z]{3})\w* (\d{1,2})(?:,| at) )?(\d{1,2})(?::(\d\d))?\s*([ap])m", text.strip(), re.I)
    now = now or datetime.now()
    try:
        month, day = (_MONTHS.index(found[1].lower()) + 1, int(found[2])) if found[1] else (now.month, now.day)
        moment = datetime(now.year, month, day, int(found[3]) % 12 + 12 * (found[5].lower() == "p"), int(found[4] or 0))
        if (now - moment).days > 180:  # A date in January seen in December is next year's.
            moment = moment.replace(year=now.year + 1)
        return moment.timestamp()
    except (TypeError, ValueError):
        return None


def _iso_time(text: str) -> float | None:
    if not text:
        return None
    return datetime.fromisoformat(re.sub(r"\.\d+", "", text).replace("Z", "+00:00")).timestamp()


def read_claude(text: str) -> dict[str, list[dict]]:
    """The /usage page of Claude Code. A limit for a single model is only counted for that model."""
    result: dict[str, list[dict]] = {name: [] for name, source in SOURCES.items() if source == "claude"}
    for kind, model, used, rest in re.findall(r"^Current (session|week)(?: \(([^)]*)\))?: (\d+)% used(.*)$", text, re.M):
        renewed = re.search(r"resets (.+?)(?: \(|$)", rest)
        window = {"name": HOURS if kind == "session" else WEEK, "left": max(0, 100 - int(used)), "renewed": local_time(renewed[1]) if renewed else None}
        single = [name for name in result if name in model.lower()]
        if single or model.lower() in ("", "all models"):
            for name in single or result:
                result[name].append(window)
    return result


def read_google(status: dict[str, Any]) -> dict[str, list[dict]]:
    """Google has two separate quotas: for its Gemini models and for its Claude models."""
    lowest: dict[str, dict[str, dict]] = {"google": {}, "google_claude": {}}
    for group in status["command"]["data"]["groups"]:
        windows = lowest["google_claude" if "claude" in group["name"].lower() else "google"]
        for bucket in group["buckets"]:
            name, left = {"weekly": WEEK, "5h": HOURS}.get(bucket.get("window")), bucket.get("remaining_fraction")
            if name and type(left) in (int, float) and 0 <= left <= 1:
                window = {"name": name, "left": int(left * 100), "renewed": _iso_time(bucket.get("reset_time") or "")}
                windows[name] = min(windows.get(name, window), window, key=lambda one: (one["left"], -(one["renewed"] or 0)))
    return {meter: [windows[name] for name in (HOURS, WEEK) if name in windows] for meter, windows in lowest.items()}


def read_openai(limits: dict[str, Any]) -> dict[str, list[dict]]:
    windows = [window for window in (limits.get("primary"), limits.get("secondary")) if window]
    return {"openai": [{"name": {300: HOURS, 10080: WEEK}[window["windowDurationMins"]], "left": max(0, 100 - int(window["usedPercent"])),
                        "renewed": window.get("resetsAt")} for window in windows]}


def ask(source: str) -> dict[str, list[dict]] | None:
    """Empty if it can't be read; nothing is guessed. None while the service is answering a question: the old number stays."""
    try:
        if source == "claude":
            return read_claude(claude.usage_report())
        if {"openai": openai, "google": google}[source].LOCK.locked():
            return None
        return read_openai(openai.limits()) if source == "openai" else read_google(google.usage())
    except Exception:  # No program, signed out or a new output format: all of them mean "unknown".
        return {}


class Quota:
    def __init__(self) -> None:
        self._windows: dict[str, list[dict]] = {}
        self._read: dict[str, float] = {}
        self._running: set[str] = set()
        self._lock = threading.Lock()

    def refresh(self, meters: Iterable[str], planning: bool = False) -> None:
        """Renew what is too old in the background; the screen doesn't wait for it."""
        now = time.time()
        for source in {SOURCES[meter] for meter in meters if meter in SOURCES}:
            age = now - self._read.get(source, 0)
            renewed = age > 30 and any(window["renewed"] and window["renewed"] < now for meter, one in SOURCES.items() if one == source
                                       for window in self._windows.get(meter, []))
            with self._lock:
                if source in self._running or not (age > (WHILE_PLANNING if planning else FRESH) or renewed):
                    continue
                self._running.add(source)
            threading.Thread(target=self._refresh, args=(source,), daemon=True).start()

    def _refresh(self, source: str) -> None:
        try:
            new = ask(source)
            if new is not None:
                self._windows.update({meter: new.get(meter, []) for meter, one in SOURCES.items() if one == source})
                self._read[source] = time.time()
        finally:
            self._running.discard(source)

    def _current(self, meter: str) -> list[dict]:
        """Without numbers that are too old or whose quota has been renewed since."""
        now = time.time()
        if now - self._read.get(SOURCES[meter], 0) > TOO_OLD:
            return []
        return [window for window in self._windows.get(meter, []) if not window["renewed"] or window["renewed"] > now]

    def empty(self, meter: str) -> bool:
        """The service says that nothing is left."""
        return meter in SOURCES and any(window["left"] == 0 for window in self._current(meter))

    def show(self, meters: Iterable[str]) -> dict[str, list[dict] | None]:
        """meter -> windows; an empty list means unknown, None that the first answer hasn't come yet."""
        return {meter: None if SOURCES[meter] not in self._read else
                [{**window, "name": tr(window["name"]), "low": window["left"] <= LITTLE} for window in self._current(meter)]
                for meter in SOURCES if meter in meters}
