"""The project folder: which files the team may see and which it may change."""
from __future__ import annotations

import fnmatch
import os
import sys
from pathlib import Path
from typing import Iterator, Sequence

from .. import paths, system
from ..errors import Refused
from ..i18n import tr, tr_core
from ..settings import LIMIT_LOCAL, LIMIT_MESSAGE

# Nobody reads or writes these. *.local.jpg is a photo that was only shown to a local model.
HIDDEN = (".env*", "*.pem", "*.key", "id_rsa*", "id_ed25519*", "*credentials*.json", "client_secret*.json", "salon.json", "*.local.jpg", "*.yerel.jpg")
# Chats: those of versions 1-6 stay in their place after the move to data/, and there may be a copy in a synchronized folder.
_CHAT_FOLDERS = ("restoran/sohbetler", "Junior AI Restaurant/chats")
_NOT_CODE = {"node_modules", "__pycache__", "venv", "site-packages"}


def is_hidden(path: Path) -> bool:
    """Secrets, and the restaurant's own data: a chat may only be read if the user picked it."""
    path = Path(os.path.abspath(path))
    if any(fnmatch.fnmatchcase(path.name.lower(), pattern) for pattern in HIDDEN) or any(
            f"/{folder.lower()}/" in path.as_posix().lower() for folder in _CHAT_FOLDERS):
        return True
    return path.is_relative_to(paths.DATA) and not path.is_relative_to(paths.WORK)


def hidden_for_claude() -> list[str]:
    """The same rule in the language of Claude Code. It applies to its Read, Grep and Glob tools."""
    data = paths.DATA.as_posix()
    data = f"//{data[0].lower()}{data[2:]}" if data[1:2] == ":" else "/" + data
    # Not simply data/*: that would close data/work too, where the chats without a project keep their files.
    closed = ["*.json", "*.db*", *(f"{name}/**" for name in ("chats", "plugins", "updates", "scratch", "maps"))]
    return [f"Read(//**/{name})" for name in (*HIDDEN, *(f"{folder}/**" for folder in _CHAT_FOLDERS))] + [f"Read({data}/{name})" for name in closed]


def inside(folder: Path | str, name: str) -> Path:
    """The full path of a file the chef named: inside the project folder and not hidden, otherwise Refused."""
    folder = Path(folder).resolve()
    path = (folder / name).resolve()
    if path == folder or not path.is_relative_to(folder) or ":" in str(path.relative_to(folder)):
        raise Refused(tr("{0}: the file can't be outside the project folder.", name))
    if is_hidden(path) or any(part.startswith(".") for part in path.relative_to(folder).parts):
        raise Refused(tr("{0}: hidden files and folders are left alone.", name))
    return path


def python_of(folder: Path | str) -> str:
    """The project's own Python if it has one: only that one has the packages the project needs."""
    # An environment may have any name; pyvenv.cfg is what makes it one.
    others = sorted(path.parent.name for path in Path(folder).glob("*/pyvenv.cfg"))
    for name in (".venv", "venv", *others):
        path = Path(folder) / name / ("Scripts/python.exe" if system.WINDOWS else "bin/python")
        if path.exists():
            return str(path)
    return sys.executable


def read_text(path: Path, name: str) -> str:
    try:
        return path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise Refused(tr_core("{0} is not a UTF-8 text file.", name)) from None


def files(folder: Path | str, limit: int = 20_000) -> Iterator[Path]:
    """Every visible file, without packages, caches and folders whose names start with a dot."""
    count = 0
    for root, folders, names in os.walk(folder):
        folders[:] = sorted(name for name in folders if not name.startswith(".") and name not in _NOT_CODE and not is_hidden(Path(root) / name / "x")
                            and not (Path(root) / name / "pyvenv.cfg").exists())
        for name in sorted(names):
            path = Path(root) / name
            if not name.startswith(".") and not is_hidden(path):
                yield path
                count += 1
        if count > limit:
            return


def overview(folder: Path | str, mentioned: str = "", asked: Sequence[str] = (), room: int = 0) -> str:
    """The names of the files, and the contents of those that are mentioned by name in a text or were asked for.

    room: characters for all contents together. 0: the reader can open files itself, so no single file gets longer than a message.
    """
    folder, contents = Path(folder), ""
    # The deepest last, so that a cache folder doesn't fill the list and leave the real code out.
    names = sorted((path.relative_to(folder).as_posix() for path in files(folder)), key=lambda name: name.count("/"))
    mentioned, wanted = mentioned.lower(), [name.replace("\\", "/").removeprefix("./").lower() for name in asked]
    found = [name for name in names if name.lower() in wanted]
    found += [name for name in names if name not in found and (name.rpartition("/")[2].lower() in mentioned
                                                               or name.rpartition("/")[2].lower() in wanted)]
    for name in found:
        try:
            text = (folder / name).read_text(encoding="utf-8")[:max(0, room - len(contents)) if room else LIMIT_MESSAGE]
        except (OSError, UnicodeDecodeError):
            continue
        contents += f"\n{name}:\n```\n{text}\n```" if text else ""
    here = {name.lower() for name in names} | {name.rpartition("/")[2].lower() for name in names}
    contents += "".join(tr_core("\n{0}: there is no such file, or it is hidden.", name) for name in wanted if name not in here and not name.startswith("skills/"))

    def sized(name: str) -> str:
        try:
            size = (folder / name).stat().st_size
        except OSError:
            return name
        return tr_core("{0} ({1} thousand characters)", name, size // 1000) if size > LIMIT_LOCAL else name
    more = tr_core(" and {0} more", len(names) - 200) if len(names) > 200 else ""
    return tr_core("Files in the folder: ") + (", ".join(map(sized, names[:200])) + more or tr_core("empty")) + contents
