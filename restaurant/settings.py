"""The user's choices. Only what differs from the defaults is saved, so new versions can improve the defaults."""
from __future__ import annotations

import threading
from typing import Any

from . import i18n, paths, storage

DEFAULTS: dict[str, Any] = {
    "language": "",  # Empty until the first start or the setup writes it.
    "name": "",  # Of the restaurant.
    "chef": "",  # Empty: the first member that is ready.
    "backup_chef": "",
    "worker": "",  # The local member that gets the small tasks: the winner of the benchmark. Empty: the ones we know to be good.
    "chef_may_write": True,  # The chef writes the file itself when a local member is stuck.
    "worker_attempts": 2,
    "local_context": 16384,  # Tokens.
    "local_seconds": 240,
    "test_seconds": 60,
    "addons": {},  # name -> bool. A built-in plugin that isn't listed is on.
    "hidden_members": [],  # Turned off in Settings. What isn't installed is not shown anyway.
    "auto_members": [],  # API members that may be given work without being named; each request costs the user money.
    "effort": {},  # model -> level. A model that isn't listed uses its own default.
    "computer": "ask",  # What the team may do on this computer in a chat: "off", "ask" before every step or "all", see kitchen/computer.py.
    "frame": "#1f43a8",  # The colour of the window's title bar: that of the panel below it.
    "browser_sites": [],  # Where the team may work in the browser, see kitchen/browser.py.
    "paid_claude": False,  # Lets Claude Code work with a sign-in that is billed per use.
    "chat_location": "computer",  # Or "drive": also copied to a folder that syncs.
    "drive_folder": "",
    "google_account": "",  # Its address, if the restaurant itself is connected to Google Drive, see google.py.
    "last_backup": 0,
    "backup_problem": "",
    "setup_done": False,
    "server": "",  # user@server[:port] of the restaurant that was set up from here, see remote.py.
    "port": 0,  # 0: the usual one, see launcher.py.
}
LIMIT_MESSAGE = 100_000  # Characters in one message.
LIMIT_FILE = 20_000  # Characters of a file in the prompt; bigger ones are read from the folder.
LIMIT_LOCAL = 14_000  # A local model writes the whole file: the file, the last attempt and the new version must fit in its context.
_lock = threading.RLock()


def load() -> dict[str, Any]:
    return {**DEFAULTS, **storage.read_json(paths.SETTINGS, {})}


def save(**changes: Any) -> None:
    unknown = set(changes) - set(DEFAULTS)
    if unknown:
        raise KeyError(", ".join(unknown))
    with _lock:
        current = storage.read_json(paths.SETTINGS, {})
        current.setdefault("language", i18n.code())
        storage.write_json(paths.SETTINGS, {**current, **changes})
