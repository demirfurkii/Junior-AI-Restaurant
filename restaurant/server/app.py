"""The running restaurant: the kitchen with its chats, the doors people come in through and what goes on in the background."""
from __future__ import annotations

import logging
import secrets
import threading
import time
import zlib
from pathlib import Path
from typing import Any, Callable

from .. import process, services, settings, team
from ..backup import Backup
from ..chats.importing.desk import Imports
from ..chats.store import Chats
from ..errors import KitchenError, Refused
from ..i18n import tr
from ..kitchen.service import Kitchen
from ..privacy import looks_secret
from ..quota import Quota
from . import push, tunnel
from .access import Access
from .http import Door

_LOOKING = 8  # Seconds. A page that shows a chat asks more often than this; after that nobody is looking at it.
_TRIES = (0, 5, 30)  # Pauses before each attempt to send a notification: right after the computer wakes up there may be no internet yet.
_MODELS_EVERY, _LOCAL_EVERY, _NETWORK_EVERY, _BACKUP_EVERY = 6 * 3600, 20, 10, 30
_RESULT_SECONDS = 6 * 3600  # So long a page made by the team stays open under its secret address.
_log = logging.getLogger(__name__)


def _forever(work: Callable[[], None], seconds: float, name: str) -> None:
    """Repeat something in the background. One failure doesn't end it."""
    def run() -> None:
        while True:
            try:
                work()
            except Exception:
                _log.exception("Background work failed: %s", name)
            time.sleep(seconds)
    threading.Thread(target=run, daemon=True, name=name).start()


class Restaurant:
    def __init__(self, port: int, internet_port: int = 0) -> None:
        """Raises OSError if the port is taken, before a single file is touched."""
        self.local = Door(("127.0.0.1", port), self, local=True)
        self.port, self._internet_port = self.local.server_port, internet_port
        self.run = secrets.token_hex(4)  # Tells a page that it talks to a restaurant that was started anew.
        self.access = Access()
        self.chats, self.quota = Chats(), Quota()
        self.kitchen, self.backup, self.imports = Kitchen(self.chats, self.quota), Backup(self.chats), Imports(self.chats)
        self.kitchen.finished = self._notify
        self.home: Door | None = None
        self.internet: Door | None = None
        self.home_problem = self.internet_problem = ""
        self._doors = threading.RLock()
        self._looking: dict[str, tuple[str | None, float]] = {}
        self._results: dict[str, tuple[Path, float]] = {}
        self.sending: list[threading.Thread] = []
        self.pages = 0.0  # When a page last asked for something.
        self.renew = threading.Event()  # A new version is installed: close and start again.

    def open(self) -> None:
        self.local.start()
        _forever(self._watch_network, _NETWORK_EVERY, "network")
        _forever(self._refresh_models, _MODELS_EVERY, "models")
        _forever(self._refresh_local, _LOCAL_EVERY, "local models")
        _forever(self.backup.look, _BACKUP_EVERY, "backup")
        for name in self.kitchen.interrupted:
            self._notify(name, "Stopped halfway")

    def busy(self) -> bool:
        """Something is going on that should be finished before the restaurant closes."""
        return bool(self.kitchen.busy()) or services.installing() or any(thread.is_alive() for thread in self.sending)

    def close(self, seconds: float = 20) -> None:
        """Let the running work end in an orderly way; what it has written so far stays and can be undone."""
        for name in self.kitchen.busy():
            self.kitchen.stop(name)
        end = time.monotonic() + seconds
        while self.kitchen.busy() and time.monotonic() < end:
            time.sleep(0.1)
        for door in (self.internet, self.home, self.local):
            if door:
                door.stop()
        process.end_all()
        self.imports.close()
        self.chats.refresh_copies()

    # --- Doors ------------------------------------------------------------------------------------------------------------

    def open_home(self, on: bool) -> None:
        """The door for phones in the home network or on the Tailscale line."""
        with self._doors:
            if self.home:
                self.home.stop()
                self.home = None
            self.home_problem = ""
            if on:
                try:
                    address = tunnel.home_address()
                    if tunnel.is_public(address):
                        self.home_problem = tr("This computer has a public address. Reach it over Tailscale, an SSH tunnel or your own domain with HTTPS.")
                    else:
                        self.home = Door((address, self.port), self)
                        self.home.start()
                except OSError as error:
                    self.home_problem = tr("The network could not be opened: {0}", error)
            if self.access.home != on:
                self.access.home = on

    def _watch_network(self) -> None:
        """Opens the doors at the start and keeps them open: Tailscale may be started later, the address may change, a port may become free.
        The user may be far away with nothing but the phone."""
        with self._doors:
            if self.access.internet and not self.internet:
                try:
                    self._open_internet(self.access.internet, self.access.own_name)
                    self.internet_problem = ""
                except (OSError, KitchenError) as error:
                    self.internet_problem = tr("The internet door could not be opened: {0}", error)
            if self.access.home and (not self.home or self.home.server_address[0] != tunnel.home_address()):
                self.open_home(True)

    def _open_internet(self, name: str, own: bool) -> None:
        """Whoever comes over the internet gets a door of their own, so that they can never have the rights of the computer.

        name: empty if Tailscale still has to give one. The user's own web server knows only one port; Tailscale is told which one it is.
        """
        try:
            door = Door(("127.0.0.1", self._internet_port), self)
        except OSError as error:
            if own:
                raise Refused(tr("Port {0} is used by another program: {1}", self._internet_port, error.strerror or error)) from None
            door = Door(("127.0.0.1", 0), self)
        try:
            if not own and (not name or door.server_port != (self.access.internet_port or self._internet_port)):
                name = tunnel.open_funnel(door.server_port)
            self.access.set_internet(name, own, door.server_port)
        except BaseException:
            door.server_close()
            raise
        door.origin = "https://" + name
        door.start()
        self.internet = door

    def set_internet(self, on: bool, own_name: str = "") -> None:
        """own_name: the user's own domain, whose web server leads to the internet door. Otherwise Tailscale's Funnel is used."""
        with self._doors:
            if self.internet:  # First our own door closes: then nobody can come in even if Tailscale doesn't answer.
                self.internet.stop()
                self.internet = None
            by_tailscale, self.internet_problem = bool(self.access.internet) and not self.access.own_name, ""
            self.access.set_internet("")
            if by_tailscale and not on:
                tunnel.close_funnel()
            if on or own_name:
                self._open_internet(own_name, bool(own_name))

    def phone_state(self) -> dict[str, Any]:
        home = self.home.server_address[0] if self.home else ""
        return {"home": bool(home), "address": self.home.origin if self.home else "", "private_line": bool(home) and tunnel.is_private_line(home),
                "internet": self.internet.origin if self.internet else "", "internet_port": self._internet_port, "own_name": self.access.own_name,
                "problem": self.internet_problem or self.home_problem,
                "password": self.access.has_password, "door": self.access.door_seconds, "qr": self.access.qr_seconds, "arrived": self.access.arrived,
                "devices": self.access.devices()}

    # --- Models -----------------------------------------------------------------------------------------------------------

    @staticmethod
    def _refresh_models() -> None:
        """The models Google and OpenAI offer to this account join the team by themselves. If a service doesn't answer the last list stays."""
        for service in ("openai", "google"):
            try:
                team.refresh(service)
            except Exception as error:  # Not installed or signed out; both are normal.
                _log.info("No new model list from %s: %s", service, type(error).__name__)

    @staticmethod
    def _refresh_local() -> None:
        team.refresh_local()

    def team_print(self) -> int:
        """Changes when the page has to ask for the team again."""
        chosen = settings.load()
        shown = [sorted((member.id, member.name, member.offered) for member in team.installed().values()),
                 *(chosen[name] for name in ("hidden_members", "effort", "auto_members", "addons", "chef", "backup_chef", "name", "language", "computer", "server", "google_account", "chat_location"))]
        return zlib.crc32(repr(shown).encode())

    # --- Notifications ----------------------------------------------------------------------------------------------------

    def look(self, who: str, chat: str | None) -> None:
        """Somebody has this chat on the screen right now."""
        self._looking[who] = chat, time.time()
        self.pages = time.time()

    def _notify(self, name: str, result: str) -> None:
        """Tell the phones, unless somebody is looking at the chat anyway. Only its title and the result are sent."""
        subscriptions, now = self.access.subscriptions(), time.time()
        if not subscriptions or any(chat == name and now - seen < _LOOKING for chat, seen in list(self._looking.values())):
            return
        title = self.chats.get(name).title
        if looks_secret(title):  # The title is the beginning of the first message.
            title = tr("A chat")
        new = [threading.Thread(target=self._deliver, args=(subscription, title, tr(result), name), daemon=True) for subscription in subscriptions]
        self.sending = [thread for thread in self.sending if thread.is_alive()] + new
        for thread in new:
            thread.start()

    def _deliver(self, subscription: dict[str, str], title: str, text: str, name: str) -> None:
        problem: Exception | None = None
        for pause in _TRIES:
            time.sleep(pause)
            try:
                if not push.send(self.access.push_key(), subscription, title, text, f"{subscription['origin']}/?s={name}"):
                    self.access.unsubscribe(subscription["endpoint"])
                return
            except OSError as error:
                problem = error
        _log.warning("A notification could not be sent: %s", problem)

    def subscribe(self, given: dict[str, Any], origin: str, device: str) -> None:
        """A new phone gets a notification at once. If that fails it isn't saved, and the user learns why."""
        entry = {**push.read_subscription(given), "origin": origin, "device": device}
        if entry in self.access.subscriptions():
            return
        try:
            arrived = push.send(self.access.push_key(), entry, settings.load()["name"] or "Junior AI Restaurant", tr("Notifications are on"), origin + "/")
        except OSError as error:
            raise Refused(tr("The notification could not be sent: {0}", error)) from error
        if not arrived:
            raise Refused(tr("The phone has dropped its notification subscription. Try again."))
        self.access.subscribe(entry)

    # --- Pages made by the team -------------------------------------------------------------------------------------------

    def show_result(self, folder: Path) -> str:
        """A secret address under which only this folder can be read."""
        now, key = time.time(), secrets.token_urlsafe(32)
        self._results = {old: entry for old, entry in self._results.items() if entry[1] > now} | {key: (folder, now + _RESULT_SECONDS)}
        return key

    def result_folder(self, key: str) -> Path | None:
        folder, until = self._results.get(key, (None, 0))
        return folder if time.time() < until else None
