"""Where the program and the user's data live.

Other modules read these as ``paths.CHATS`` at the moment they need them, so that ``use()`` can move everything at once.
"""
from __future__ import annotations

import os
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE.parent
WEB = PACKAGE / "web"
LOCALES = PACKAGE / "locales"
SKILLS = PACKAGE / "skills"
VERSION = PACKAGE / "version.json"

DATA = SETTINGS = ACCESS = CHATS = WORK = MODELS = CONNECTIONS = SECRETS = PLUGINS = LEDGER = MAPS = PACKAGES = UPDATES = SCRATCH = Path()


def use(folder: Path) -> None:
    """Keep everything that belongs to the user in this folder."""
    global DATA, SETTINGS, ACCESS, CHATS, WORK, MODELS, CONNECTIONS, SECRETS, PLUGINS, LEDGER, MAPS, PACKAGES, UPDATES, SCRATCH
    DATA = Path(folder)
    SETTINGS = DATA / "settings.json"
    ACCESS = DATA / "access.json"  # Sign-in keys. Never shown, logged, exported or backed up.
    SECRETS = DATA / "secrets.json"  # Keys the user typed for API models and plugins, under the same rule.
    CHATS = DATA / "chats"
    WORK = DATA / "work"  # Folders of the chats that were started without choosing a project.
    MODELS = DATA / "models.json"
    CONNECTIONS = DATA / "connections.json"
    PLUGINS = DATA / "plugins"
    LEDGER = DATA / "ledger.db"
    MAPS = DATA / "maps"
    PACKAGES = DATA / "packages"  # What a built-in plugin needs beyond the app; the user installs and removes it in the settings.
    UPDATES = DATA / "updates"
    SCRATCH = DATA / "scratch"  # Empty working folder of the AI programs that only answer text.


use(Path(os.environ.get("JUNIOR_DATA") or ROOT / "data").expanduser().absolute())
