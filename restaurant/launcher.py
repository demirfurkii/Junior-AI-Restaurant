"""Starting the restaurant: with its window on a desktop, without one on a server, and anew after an update.

One restaurant at a time works with a data folder; a lock in that folder makes sure of it.
"""
from __future__ import annotations

import contextlib
import http.client
import json
import logging
import os
import signal
import subprocess
import sys
import threading
import time
from typing import IO, Any, Iterator

from . import i18n, migrate, paths, settings, storage, system, updates
from .errors import KitchenError, Refused
from .i18n import tr, tr_core
from .server.app import Restaurant
from .server.http import OLD_COOKIE as COOKIE

PORT = 8765  # The door for the internet is the next one.
_OTHER_PORTS = (18765, 28765)  # If another program has taken the usual one.
_PROVE_SECONDS = 75  # So long a new version may take to show its page.
_UPDATE_EVERY, _QUIET_SECONDS = 86_400, 1800  # A server looks for a new version once a day and restarts only when nobody uses it.
_UNSEEN_SECONDS = 600  # A page in an ordinary browser asks less often in the background, but never this seldom.
_log = logging.getLogger(__name__)


class NotRunning(KitchenError):
    pass


# --- Talking to the one that is running -----------------------------------------------------------------------------------------

def _request(port: int, method: str, path: str, body: str | None = None, headers: dict[str, str] | None = None, seconds: float = 60) -> tuple[int, bytes]:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=seconds)
    try:
        connection.request(method, path, body, headers or {})
        answer = connection.getresponse()
        return answer.status, answer.read()
    finally:
        connection.close()


def ask(command: str, seconds: float = 60, **given: Any) -> dict[str, Any]:
    """Let the running restaurant do something, with the rights of the computer."""
    port, key = storage.read_json(paths.DATA / "running.json", {}).get("port", PORT), storage.read_json(paths.ACCESS, {}).get("computer", "")
    try:
        status, body = _request(port, "POST", f"/api/{command}", json.dumps(given), {
            "Origin": f"http://127.0.0.1:{port}", "Content-Type": "application/json", "Cookie": f"{COOKIE}={key}"}, seconds)
        answer = json.loads(body)
    except (OSError, ValueError, http.client.HTTPException):
        raise NotRunning(tr_core("The restaurant isn't running.")) from None
    if status == 401:  # Another program, or a restaurant with other data, stands behind this port.
        raise NotRunning(tr_core("The restaurant isn't running."))
    if status != 200:
        raise Refused(answer.get("error") or f"HTTP {status}")
    return answer


def _lock() -> IO[bytes] | None:
    """None if another restaurant works with this data folder. The lock ends with the program, however that ends."""
    paths.DATA.mkdir(parents=True, exist_ok=True)
    file = open(paths.DATA / "lock", "ab")
    if system.lock(file):
        return file
    file.close()
    return None


# --- Starting -------------------------------------------------------------------------------------------------------------------

@contextlib.contextmanager
def _restaurant(port: int = 0, language: str = "") -> Iterator[Restaurant]:
    """An open restaurant that has shown its page once. port and language: empty takes the ones from the settings."""
    if migrate.is_needed():
        migrate.run()
    chosen = settings.load()
    i18n.choose(language or chosen["language"] or i18n.from_system())
    if i18n.code() != chosen["language"]:
        settings.save(language=i18n.code())
    if port and port != chosen["port"]:
        settings.save(port=port)
    wanted = port or chosen["port"] or PORT
    for one in (wanted, *(() if port else _OTHER_PORTS)):
        try:
            restaurant = Restaurant(one, one + 1)
            break
        except OSError as error:
            problem = error
    else:
        raise Refused(tr("Port {0} is used by another program: {1}", wanted, problem.strerror or problem))
    if one != wanted:
        settings.save(port=one)
    restaurant.open()
    try:
        storage.write_json(paths.DATA / "running.json", {"port": restaurant.port, "pid": os.getpid()})
        if _request(restaurant.port, "GET", "/", seconds=20)[0] != 200:
            raise Refused(tr("The restaurant's page can't be shown. The reason is in the log."))
        updates.confirm()
        migrate.confirm()
        system.register(updates.current()["number"])
        _log.info("Version %s is open on port %s", updates.current()["number"], restaurant.port)
        yield restaurant
    finally:
        restaurant.close()
        (paths.DATA / "running.json").unlink(missing_ok=True)
        _log.info("Closed")


def _in_use(restaurant: Restaurant) -> bool:
    """Somebody has the window open. An ordinary browser doesn't tell; there the questions of the page show it."""
    open_ = system.window_open()
    return time.time() - restaurant.pages < _UNSEEN_SECONDS if open_ is None else open_


def open_window(at_login: bool = False, updated: bool = False, language: str = "") -> int:
    """The restaurant with its window. It ends when the window is closed and the work that was going on is finished."""
    lock = _lock()
    if lock is None:  # At the start of the computer it stays silent, a click on the icon brings the window to the front.
        if not at_login:
            show_window()
        return 0
    with lock:
        if not updated and updates.prepare(patient=at_login):
            lock.close()
            return _hand_over()
        with _restaurant(language=language) as restaurant:
            system.show_window(link(restaurant.port, restaurant.access.link_code()), window_title(), settings.load()["frame"])
            end = time.time() + (300 if at_login else 30)  # Right after the start of the computer a browser can take long.
            while (time.time() < end or restaurant.busy()) and not restaurant.renew.is_set():
                time.sleep(1)
                if _in_use(restaurant):
                    end = time.time() + 5
            again = restaurant.renew.is_set()
        lock.close()
        return _hand_over() if again else 0


def _hand_over() -> int:
    """Start the version that was just installed and watch it. If it doesn't show its page, the one before comes back and starts instead."""
    command = [sys.executable, str(paths.ROOT / "start.pyw"), "open", "--updated"]
    new = subprocess.Popen(command, cwd=paths.ROOT, **system.QUIET)
    end = time.monotonic() + _PROVE_SECONDS
    while updates.on_trial():
        if new.poll() is not None or time.monotonic() > end:
            if new.poll() is None:
                system.kill_tree(new)
            updates.undo()
            subprocess.Popen(command, cwd=paths.ROOT, **system.QUIET)
            return 1
        time.sleep(0.5)
    return 0


def serve(port: int = 0, language: str = "", update: bool = True, updated: bool = False, ready: Any = None) -> int:
    """Without a window, until the system or Ctrl+C ends it. ready: is called with the restaurant when it is open."""
    lock = _lock()
    if lock is None:
        raise Refused(tr("The restaurant is already open."))
    again = [*(("--port", str(port)) if port else ()), *(("--language", language) if language else ())]
    if update and not updated and updates.prepare():
        lock.close()
        _start_anew(again)
    ended = threading.Event()
    for name in ("SIGTERM", "SIGINT", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), lambda *_: ended.set())
    with lock, _restaurant(port, language) as restaurant:
        if ready:
            ready(restaurant)
        looked = time.time()
        while not ended.wait(1) and not restaurant.renew.is_set():
            if update and time.time() - looked > _UPDATE_EVERY and not restaurant.busy() and time.time() - restaurant.pages > _QUIET_SECONDS:
                looked = time.time()
                if updates.prepare():
                    restaurant.renew.set()
    if restaurant.renew.is_set():
        _start_anew(again)
    return 0


def _start_anew(options: list[str]) -> None:
    """The program replaces itself, so that systemd or the terminal still knows it. A version that ends before it has shown its page is taken back
    at the next start, which systemd makes at once and without --updated."""
    os.chdir(paths.ROOT)
    arguments = [sys.executable, "-X", "utf8", "-m", "restaurant", "serve", "--updated", *options]
    if system.WINDOWS:  # Can't replace a program; the terminal waits for the new one.
        sys.exit(subprocess.run(arguments).returncode)
    os.execv(sys.executable, arguments)


# --- The window and the way in ----------------------------------------------------------------------------------------------------

def window_title() -> str:
    return settings.load()["name"] or "Junior AI Restaurant"


def link(port: int, code: str) -> str:
    """The code after # is sent to no server; the page trades it in for a sign-in, once."""
    return f"http://127.0.0.1:{port}/#k={code}"


def show_window() -> None:
    """The window of the restaurant that is running already."""
    way_in = ask("link", seconds=20)
    system.show_window(link(way_in["port"], way_in["code"]), window_title(), settings.load()["frame"], only_front=True)


def test_start() -> int:
    """Open with empty data on any free port, show the page, close again. An update has to pass this before it is used."""
    import tempfile
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        paths.use(folder)
        restaurant = Restaurant(0)
        restaurant.local.start()
        page = _request(restaurant.port, "GET", "/", seconds=20)
        state = _request(restaurant.port, "POST", "/api/state", "{}", {"Origin": restaurant.local.origin, "Content-Type": "application/json",
                                                                      "Cookie": f"{COOKIE}={restaurant.access.computer_key}"}, 20)
        restaurant.close()
        return 0 if (page[0], state[0]) == (200, 200) else 1
