"""The code map: finds definitions, callers and tests without reading whole files.

Made by the graphify package. It is not part of the setup, the user can install it in the settings. Nothing is written into the
project and no AI service is called. Claude gets the map as an MCP server (``python -m restaurant.codemap PROJECT``), the other
members as an ordinary tool.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from . import paths, process, storage, system
from .errors import Refused
from .i18n import tr, tr_core

COMMANDS = ["def", "outline", "callers", "callees", "tests", "importers", "query"]
NAME = "search_code_map"
_fresh: set[str] = set()  # Maps that this process has already brought up to date.


# --- The package -----------------------------------------------------------------------------------------------------------------

VERSION = "0.9.129"  # The one this program has been tried with.
MEGABYTES = 30  # About so much is downloaded from pypi.org.


def _own() -> Path:
    """The package if this program has installed it: apart from the user's own ones, and for this version of Python, since parts of it are compiled."""
    return paths.PACKAGES / f"{sys.version_info[0]}.{sys.version_info[1]}"


def installed() -> bool:
    return (_own() / "graphify").is_dir() or importlib.util.find_spec("graphify") is not None


def install(stop: process.Stop) -> None:
    paths.PACKAGES.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="new-", dir=paths.PACKAGES, ignore_cleanup_errors=True) as folder:
        pip = ["-m", "pip"]
        if importlib.util.find_spec("pip") is None:  # Debian and Ubuntu leave it out. This is the same program in one file, from its makers.
            pip = [str(Path(folder) / "pip.pyz")]
            Path(pip[0]).write_bytes(system.download("https://bootstrap.pypa.io/pip/pip.pyz", 60))
        done = process.run([sys.executable, *pip, "install", "--target", str(Path(folder) / "all"), "--only-binary", ":all:", "--no-input",
                            "--disable-pip-version-check", f"graphifyy=={VERSION}"], folder=folder, seconds=1800, stop=stop)
        if done.code:
            raise Refused(tr("{0} could not be installed. Check your internet connection and try again.", "graphify") + f"\n{done.errors.strip()[-300:]}")
        shutil.rmtree(_own(), ignore_errors=True)
        storage.persist(os.replace, Path(folder) / "all", _own())


def removable() -> bool:
    return paths.PACKAGES.is_dir()


def remove() -> None:
    for folder in (paths.PACKAGES, paths.MAPS):
        shutil.rmtree(folder, ignore_errors=True)
    _fresh.clear()


# --- Searching -------------------------------------------------------------------------------------------------------------------


def description() -> str:
    return tr_core("Searches the project's code map; much cheaper than reading files, use this first. "
                   "def NAME: where it is defined. outline FILE: classes and functions in the file, with line numbers. "
                   "callers NAME: who calls it. callees NAME: what it calls. tests NAME: which tests try it. "
                   "importers FILE: who imports it. query QUESTION: broad search (with the names used in the code).")


PARAMETERS: dict[str, Any] = {"type": "object", "additionalProperties": False, "required": ["command", "name"], "properties": {
    "command": {"type": "string", "enum": COMMANDS}, "name": {"type": "string", "maxLength": 200}}}


def _graphify(folder: Path, *arguments: str) -> tuple[int, str]:
    # Runs in the map's folder, not in the project: a file there called json.py must not be loaded instead of the library.
    done = subprocess.run([sys.executable, "-X", "utf8", "-m", "graphify", *arguments], cwd=folder, stdin=subprocess.DEVNULL,
                          env=os.environ | {"PYTHONPATH": str(_own())}, capture_output=True, encoding="utf-8", errors="replace", timeout=90, **system.QUIET)
    return done.returncode, (done.stdout or done.stderr).strip()


def search(project: Path | str, given: dict[str, Any]) -> str:
    command, name = given.get("command"), str(given.get("name") or "").strip()
    if command not in COMMANDS or not name or name.startswith("-") or len(name) > 200 or "\n" in name:
        raise ValueError(tr_core("Invalid search."))
    project = Path(project).resolve()
    folder = paths.MAPS / hashlib.sha1(str(project).lower().encode()).hexdigest()[:12]
    if str(folder) not in _fresh:  # Takes a second if no file has changed.
        folder.mkdir(parents=True, exist_ok=True)
        code, text = _graphify(folder, "extract", str(project), "--code-only", "--no-cluster", "--out", str(folder))
        if code:
            raise ValueError(tr_core("The map could not be made, use Grep. ") + text[-300:])
        _fresh.add(str(folder))
    return _graphify(folder, command, name, "--graph", str(folder / "graphify-out/graph.json"))[1][:8000] or tr_core("No results.")


def outdated(project: Path | str) -> None:
    """The files have changed; bring the map up to date before the next search."""
    _fresh.discard(str(paths.MAPS / hashlib.sha1(str(Path(project).resolve()).lower().encode()).hexdigest()[:12]))


def _answer(request: dict[str, Any], project: str) -> dict[str, Any]:
    method = request.get("method")
    if method == "initialize":
        return {"protocolVersion": request["params"]["protocolVersion"], "capabilities": {"tools": {}},
                "serverInfo": {"name": "codemap", "version": "1"}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [{"name": NAME, "description": description(), "inputSchema": PARAMETERS, "annotations": {"readOnlyHint": True}}]}
    if method == "tools/call":
        try:
            return {"content": [{"type": "text", "text": search(project, request["params"].get("arguments") or {})}]}
        except (ValueError, OSError, subprocess.TimeoutExpired) as error:
            return {"isError": True, "content": [{"type": "text", "text": str(error)[:500]}]}
    raise KeyError(method)


def server(project: Path) -> dict[str, Any]:
    """How Claude Code starts it."""
    return {"command": sys.executable, "args": ["-X", "utf8", "-m", "restaurant.codemap", str(project)],
            "env": {"PYTHONPATH": str(paths.ROOT), "JUNIOR_DATA": str(paths.DATA)}}


def main() -> None:
    for line in sys.stdin.buffer:
        request = json.loads(line)
        if "id" not in request:
            continue
        try:
            answer = {"result": _answer(request, sys.argv[1])}
        except (KeyError, TypeError, AttributeError):
            answer = {"error": {"code": -32601, "message": "Not supported"}}
        print(json.dumps({"jsonrpc": "2.0", "id": request["id"], **answer}), flush=True)


if __name__ == "__main__":
    main()
