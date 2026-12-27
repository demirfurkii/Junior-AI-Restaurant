"""Who may come in.

The computer the restaurant runs on has a key of its own; whoever can read the user's files has it. Every other device gets its own
key when it signs in for the first time, and can be signed out alone. Of these keys only a fingerprint is saved.
"""
from __future__ import annotations

import hashlib
import hmac
import math
import secrets
import threading
import time
from typing import Any

from .. import paths, storage
from ..errors import Refused
from ..i18n import tr
from . import push

COMPUTER = "computer"
SHORTEST_PASSWORD, _LONGEST_PASSWORD = 12, 200
DOOR_SECONDS = 600  # A new device has to come in within this time; a QR code lives as long.
_ICON_SECONDS = 86_400  # Until the icon on the home screen of a phone is opened for the first time.
_FREE_TRIES, _LONGEST_PAUSE = 5, 3600
_MOST_DEVICES = 50
_SEEN_EVERY = 3600  # Seconds between two notes of when a device was here; more often would only wear out the disk.


def _fingerprint(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def _hash(password: str, salt: str) -> str:
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**15, r=8, p=1, maxmem=2**26).hex()


class Access:
    def __init__(self) -> None:
        self._path = paths.ACCESS  # Always written to where it was read from.
        self._data: dict[str, Any] = storage.read_json(self._path, {})  # A damaged file raises: the password must not vanish silently.
        self._lock = threading.RLock()
        self._wrong, self._pause_until, self._door_until = 0, 0.0, 0.0
        self._codes: dict[str, tuple[str, float]] = {}  # One-time code -> (what it is for, valid until). Only in memory.
        self.arrived = 0  # Devices that came in with a QR code since the start; the open window sees that it worked.
        if not self._data.get("computer"):
            self._data["computer"] = secrets.token_urlsafe(32)
            self._save()

    def _save(self) -> None:
        storage.write_json(self._path, self._data, private=True)

    # --- Doors ------------------------------------------------------------------------------------------------------------

    @property
    def computer_key(self) -> str:
        return self._data["computer"]

    @property
    def cookie(self) -> str:
        """The name of the sign-in cookie. A browser keeps one cookie per name and host, whatever the port is; two restaurants, one of them at the
        other end of an SSH tunnel, must not sign each other out."""
        return "restaurant_" + _fingerprint("cookie" + self.computer_key)[:8]

    @property
    def home(self) -> bool:
        """Devices in the user's own network may knock."""
        return self._data.get("home") is True

    @home.setter
    def home(self, on: bool) -> None:
        with self._lock:
            self._data["home"] = on
            self._save()

    @property
    def internet(self) -> str:
        """The host name under which the restaurant is reached from the internet, or an empty text."""
        return self._data.get("internet") or ""

    @property
    def own_name(self) -> bool:
        """The name belongs to the user and a web server of theirs stands in front; otherwise it comes from Tailscale."""
        return self._data.get("own_name") is True

    @property
    def internet_port(self) -> int:
        """The port that was behind this name last time, or 0 if that was never written down."""
        return self._data.get("internet_port", 0)

    def set_internet(self, name: str, own: bool = False, port: int = 0) -> None:
        with self._lock:
            self._data |= {"internet": name, "own_name": own, "internet_port": port}
            self._save()

    # --- Devices ----------------------------------------------------------------------------------------------------------

    def who(self, key: str, local: bool) -> str | None:
        """COMPUTER, the id of a device or None. The computer's key opens only the door on the computer itself."""
        if not key:
            return None
        if hmac.compare_digest(key.encode(), self.computer_key.encode()):
            return COMPUTER if local else None
        print_ = _fingerprint(key)
        for name, device in self._data.get("sessions", {}).items():
            if hmac.compare_digest(device["key"], print_):
                if time.time() - device.get("seen", 0) > _SEEN_EVERY:
                    with self._lock:
                        device["seen"] = int(time.time())
                        self._save()
                return name
        return None

    def devices(self) -> list[dict[str, Any]]:
        with self._lock:
            told = {one["device"] for one in self._data.get("subscriptions", ())}
            return [{"id": name, "name": device["name"], "seen": device.get("seen", 0), "notified": name in told}
                    for name, device in sorted(self._data.get("sessions", {}).items(), key=lambda pair: -pair[1].get("seen", 0))]

    def _admit(self, name: str) -> str:
        """A new device. Returns its key, which is never shown again."""
        key, now = secrets.token_urlsafe(32), int(time.time())
        with self._lock:
            sessions = self._data.setdefault("sessions", {})
            sessions[secrets.token_hex(8)] = {"key": _fingerprint(key), "name": name[:40] or tr("Device"), "added": now, "seen": now}
            while len(sessions) > _MOST_DEVICES:
                self._forget(min(sessions, key=lambda one: sessions[one].get("seen", 0)))
            self._save()
        return key

    def _forget(self, device: str) -> None:
        self._data.get("sessions", {}).pop(device, None)
        self._data["subscriptions"] = [one for one in self._data.get("subscriptions", ()) if one["device"] != device]

    def sign_out(self, device: str | None = None) -> None:
        """One device, or all of them (None). They get no notifications either any more."""
        with self._lock:
            for name in [device] if device else list(self._data.get("sessions", {})):
                self._forget(name)
            if device is None:
                self._codes.clear()
            self._save()

    # --- Password ---------------------------------------------------------------------------------------------------------

    @property
    def has_password(self) -> bool:
        return bool(self._data.get("password"))

    def set_password(self, password: str) -> None:
        if not SHORTEST_PASSWORD <= len(password) <= _LONGEST_PASSWORD:
            raise Refused(tr("The password needs at least {0} characters.", SHORTEST_PASSWORD))
        salt = secrets.token_hex(16)
        with self._lock:
            self._data["password"] = {"salt": salt, "hash": _hash(password, salt)}
            self._wrong, self._pause_until = 0, 0.0
            self.sign_out()  # Whoever came in with the old password has to go too.
            self.open_door()

    def open_door(self) -> None:
        """Let one new device in with the password. Without this even somebody who knows the password can't come in."""
        self._door_until = time.time() + DOOR_SECONDS

    @property
    def door_seconds(self) -> int:
        return max(0, int(self._door_until - time.time()))

    def enter_with_password(self, password: str, device: str) -> str:
        with self._lock:
            if not self.door_seconds:
                raise Refused(tr("New devices can't enter right now. Click \"Allow a new device\" on the computer."))
            if (left := self._pause_until - time.time()) > 0:
                raise Refused(tr("Too many wrong tries. Try again in {0} seconds.", math.ceil(left)))
            saved = self._data.get("password")
            if not saved:
                raise Refused(tr("First set a password on the computer."))
            if len(password) > _LONGEST_PASSWORD or not hmac.compare_digest(_hash(password, saved["salt"]), saved["hash"]):
                self._wrong += 1
                if self._wrong >= _FREE_TRIES:
                    self._pause_until = time.time() + min(60 * 2 ** (self._wrong - _FREE_TRIES), _LONGEST_PAUSE)
                raise Refused(tr("Wrong password."))
            self._wrong, self._door_until = 0, 0.0
            return self._admit(device)

    # --- One-time codes ---------------------------------------------------------------------------------------------------

    def _code(self, purpose: str, seconds: float, keep: int = 0) -> str:
        """keep: so many older codes of this kind stay valid."""
        with self._lock:
            now = time.time()
            valid = {code: entry for code, entry in self._codes.items() if entry[1] > now}
            older = [code for code, entry in valid.items() if entry[0] == purpose]
            for code in older[:max(0, len(older) - keep)]:
                del valid[code]
            code = secrets.token_urlsafe(16)
            self._codes = valid | {code: (purpose, now + seconds)}
            return code

    def link_code(self) -> str:
        """For a browser on the computer itself, also through an SSH tunnel. It gets the rights of the computer."""
        return self._code(COMPUTER, DOOR_SECONDS, keep=5)

    def qr_code(self) -> str:
        """For the QR code on the screen. A new one makes the old one useless."""
        return self._code("qr", DOOR_SECONDS)

    def close_qr(self) -> None:
        with self._lock:
            self._codes = {code: entry for code, entry in self._codes.items() if entry[0] != "qr"}

    @property
    def qr_seconds(self) -> int:
        with self._lock:
            return max([0, *(int(until - time.time()) for purpose, until in self._codes.values() if purpose == "qr")])

    def icon_code(self) -> str:
        """For the icon a phone puts on its home screen: the iPhone doesn't hand the sign-in of the browser on to it."""
        return self._code("icon", _ICON_SECONDS, keep=19)

    def enter_with_code(self, code: str, local: bool, device: str) -> str:
        """Every code works once."""
        with self._lock:
            purpose, until = self._codes.get(code, ("", 0.0))
            if time.time() > until or purpose == COMPUTER and not local:
                raise Refused(tr("This QR code has been used or has expired, scan a new one.") if purpose != COMPUTER and not local else
                              tr("This link has been used or has expired. Get a new one."))
            del self._codes[code]
            if purpose == COMPUTER:
                return self.computer_key
            self.arrived += purpose == "qr"
            return self._admit(device)

    # --- Notifications ----------------------------------------------------------------------------------------------------

    def push_key(self) -> int:
        """Phones accept only notifications that are signed with it. Made when it is needed for the first time."""
        with self._lock:
            if "push_key" not in self._data:
                self._data["push_key"] = push.new_key()
                self._save()
            return self._data["push_key"]

    def subscriptions(self) -> list[dict[str, str]]:
        with self._lock:
            return list(self._data.get("subscriptions", ()))

    def subscribe(self, entry: dict[str, str]) -> None:
        with self._lock:
            others = [one for one in self._data.get("subscriptions", ()) if one["endpoint"] != entry["endpoint"]]
            self._data["subscriptions"] = [*others[-19:], entry]
            self._save()

    def unsubscribe(self, endpoint: str) -> None:
        with self._lock:
            self._data["subscriptions"] = [one for one in self._data.get("subscriptions", ()) if one["endpoint"] != endpoint]
            self._save()


def device_name(user_agent: str) -> str:
    """What the list of devices calls it."""
    places = {"iPhone": "iPhone", "iPad": "iPad", "Android": "Android", "Windows": "Windows", "CrOS": "Chromebook", "Mac OS X": "Mac", "Linux": "Linux"}
    browsers = {"EdgA/": "Edge", "EdgiOS/": "Edge", "Edg/": "Edge", "OPR/": "Opera", "SamsungBrowser/": "Samsung Internet", "FxiOS/": "Firefox",
                "Firefox/": "Firefox", "CriOS/": "Chrome", "Chrome/": "Chrome", "Safari/": "Safari"}
    place = next((name for sign, name in places.items() if sign in user_agent), "")
    browser = next((name for sign, name in browsers.items() if sign in user_agent), "")
    return " · ".join(filter(None, (place, browser)))
