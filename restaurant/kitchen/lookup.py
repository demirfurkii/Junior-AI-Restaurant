"""Looking into the project folder, for API and local models. Claude has the same three tools built in."""
from __future__ import annotations

import fnmatch
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from .. import process
from ..chats.photos import ONLY_LOCAL
from ..errors import Refused
from ..i18n import tr_core
from ..process import Stop
from ..providers.tools import Tool
from . import project

_WORKER = Path(__file__).with_name("search.py")


def _text(description: str) -> dict[str, str]:
    return {"type": "string", "description": description}


def tools(folder: Path | None, shelves: Sequence[Path], stop: Stop) -> list[Tool]:
    """folder: the project. shelves: other folders the model may read, such as a copy of the chat the user picked."""
    roots = [Path(root).resolve() for root in ([folder] if folder else []) + list(shelves)]

    def locate(name: str) -> Path:
        for root in roots:
            path = (root / name).resolve()
            if path.is_relative_to(root):
                hidden = project.is_hidden(path) if root not in shelves else path.name.endswith((ONLY_LOCAL, ".yerel.jpg"))
                if hidden or any(part.startswith(".") for part in path.relative_to(root).parts):
                    raise Refused(tr_core("{0} is hidden.", name))
                return path
        raise Refused(tr_core("{0} is outside the folder", name))

    def visible(pattern: str) -> list[tuple[str, Path]]:
        pattern = pattern.replace("\\", "/").removeprefix("./") or "**/*"
        listed = []
        for root in roots:
            for path in project.files(root) if root not in shelves else sorted(root.glob("*.txt")):
                name = path.relative_to(root).as_posix() if root not in shelves else str(path)
                if fnmatch.fnmatch(name, pattern) or fnmatch.fnmatch("/" + name, pattern.replace("**/", "*/")):
                    listed.append((name, path))
        return listed

    def find(given: dict[str, Any]) -> str:
        names = [name for name, _ in visible(str(given.get("pattern") or "**/*"))]
        return "\n".join(names[:400]) + (tr_core("\n... and {0} more, use a narrower pattern", len(names) - 400) if len(names) > 400 else "") \
            or tr_core("No file matches.")

    def search(given: dict[str, Any]) -> str:
        question = {"pattern": str(given["pattern"]), "ignore_case": given.get("ignore_case") is True, "limit": 200,
                    "files": [(name, str(path)) for name, path in visible(str(given.get("glob") or "**/*"))]}
        done = process.run([sys.executable, "-I", "-B", _WORKER], json.dumps(question), seconds=20, stop=stop)
        if done.code:
            raise ValueError(done.errors.strip().rpartition("\n")[2])
        return done.output or tr_core("Nothing found.")

    def read(given: dict[str, Any]) -> str:
        path = locate(str(given["file_path"]))
        lines = project.read_text(path, path.name).splitlines()
        start, count = max(1, int(given.get("offset") or 1)), max(1, int(given.get("limit") or 1500))
        part = lines[start - 1:start - 1 + count]
        rest = len(lines) - (start - 1 + len(part))
        return "\n".join(part) + (tr_core("\n({0} more lines, read on with offset {1})", rest, start + len(part)) if rest > 0 else "")
    if not roots:
        return []
    return [
        Tool("Glob", "Lists the files of the project folder that match a pattern such as **/*.py.",
             {"type": "object", "properties": {"pattern": _text("Pattern of the file names")}, "required": ["pattern"]}, find),
        Tool("Grep", "Searches the files of the project folder for a regular expression. Gives file, line number and line.",
             {"type": "object", "properties": {"pattern": _text("Python regular expression"), "glob": _text("Only files with this pattern"),
                                               "ignore_case": {"type": "boolean"}}, "required": ["pattern"]}, search),
        Tool("Read", "Reads a text file. Long files can be read in parts.",
             {"type": "object", "properties": {"file_path": _text("Path in the project folder"),
                                               "offset": {"type": "integer", "description": "First line, from 1"},
                                               "limit": {"type": "integer", "description": "Number of lines"}}, "required": ["file_path"]}, read)]
