"""The log of the program: what started, what failed and why. No question, no answer and no key is ever written into it."""
from __future__ import annotations

import logging
import logging.handlers
import sys
from pathlib import Path

from . import paths

_FORM = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def file() -> Path:
    return paths.DATA / "logs" / "restaurant.log"


def begin(console: bool = False) -> None:
    """console: also to the terminal; systemd keeps that in its journal."""
    file().parent.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger("restaurant")
    root.setLevel(logging.INFO)
    root.propagate = False
    for old in list(root.handlers):
        root.removeHandler(old)
        old.close()
    kept = logging.handlers.RotatingFileHandler(file(), maxBytes=1_000_000, backupCount=3, encoding="utf-8", delay=True)
    kept.setFormatter(logging.Formatter(_FORM))
    root.addHandler(kept)
    if console:
        shown = logging.StreamHandler(sys.stdout)
        shown.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
        root.addHandler(shown)


def last(count: int = 50) -> str:
    try:
        return "\n".join(file().read_text(encoding="utf-8", errors="replace").splitlines()[-count:])
    except OSError:
        return ""
