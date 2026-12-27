"""Adding plugins: skills from GitHub, a zip file or a folder, and MCP servers from an address, a command or the public registry.

Nothing is added before the user has seen what it is. Programs that come with a skill are copied, because its text may refer to them,
but they are never run.
"""
from __future__ import annotations

import contextlib
import http.client
import io
import json
import re
import secrets
import shutil
import threading
import time
import urllib.parse
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

from .. import paths, storage
from ..errors import Postponed, Refused
from ..i18n import tr
from ..providers.stream import check_address, get_json, send
from . import servers, skills

_REGISTRY = "https://registry.modelcontextprotocol.io/v0.1/servers"
_BIGGEST_DOWNLOAD, _BIGGEST_FILE, _BIGGEST_SKILL, _MOST_FILES = 60_000_000, 3_000_000, 25_000_000, 6000
_SKIPPED = {".git", "node_modules", "__pycache__"}
_WAITS = 1800  # Seconds an offer can be accepted.
_lock = threading.Lock()


# --- Looking at a source --------------------------------------------------------------------------------------------------

def _github(text: str) -> tuple[str, str, str, str] | None:
    """(owner, repository, branch, folder) of "owner/name" or an address on GitHub."""
    found = re.fullmatch(r"(?:https?://(?:www\.)?github\.com/)?([\w.-]+)/([\w.-]+?)(?:\.git)?(?:/(?:tree|blob)/([^/]+)(?:/(.*))?)?/?", text.strip())
    if not found or "/" not in text or not text.startswith("http") and "." in found[1]:
        return None
    folder = (found[4] or "").removesuffix("SKILL.md").strip("/")
    return found[1], found[2], found[3] or "HEAD", folder


def _download(url: str) -> bytes:
    """A file from the web. Follows redirects, because no key is sent along."""
    for _ in range(4):
        try:
            with send(check_address(url), {"Accept": "*/*"}, seconds=120) as response:
                if response.status in (301, 302, 303, 307, 308):
                    url = urllib.parse.urljoin(url, response.headers.get("Location") or "")
                    continue
                if response.status != 200:
                    raise Postponed(tr("{0} returned an error: {1}", urllib.parse.urlsplit(url).hostname, response.status))
                data = response.read(_BIGGEST_DOWNLOAD + 1)
        except (OSError, http.client.HTTPException) as error:
            raise Postponed(tr("{0} could not be reached: {1}", urllib.parse.urlsplit(url).hostname, str(error)[:200])) from error
        if len(data) > _BIGGEST_DOWNLOAD:
            raise Refused(tr("This file is too big."))
        return data
    raise Postponed(tr("{0} could not be reached: {1}", urllib.parse.urlsplit(url).hostname, "redirects"))


def _unpack(data: bytes, target: Path) -> None:
    """Only ordinary files whose names stay inside the folder."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise Refused(tr("This is not a zip file.")) from None
    with archive:
        entries = [entry for entry in archive.infolist() if not entry.is_dir()]
        if len(entries) > _MOST_FILES or sum(entry.file_size for entry in entries) > 4 * _BIGGEST_DOWNLOAD:
            raise Refused(tr("This file is too big."))
        for entry in entries:
            name = PurePosixPath(entry.filename.replace("\\", "/"))
            link = entry.external_attr >> 16 & 0o170000 == 0o120000
            if link or name.is_absolute() or ".." in name.parts or ":" in str(name) or _SKIPPED & set(name.parts) or entry.file_size > _BIGGEST_FILE:
                continue
            path = target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(archive.read(entry))


def _skills_in(folder: Path, source: str) -> list[dict[str, Any]]:
    found = []
    for file in sorted(folder.rglob("SKILL.md"), key=lambda path: (len(path.parts), path)):
        home = file.parent
        if _SKIPPED & set(home.relative_to(folder).parts):
            continue
        with contextlib.suppress(OSError, UnicodeDecodeError):
            text = file.read_text(encoding="utf-8-sig")
            fields, body = skills.parse(text)
            if not body:
                continue
            title = fields.get("name") or (home.name if home != folder else source.rstrip("/").rpartition("/")[2])
            found.append({"name": servers.clean_name(title), "title": title[:60], "description": fields.get("description", "")[:1000], "text": body[:4000],
                          "folder": home.relative_to(folder).as_posix(), "files": sum(1 for path in home.rglob("*") if path.is_file())})
    return found[:200]


def _servers_in(folder: Path) -> list[dict[str, Any]]:
    """Servers a plugin for Claude Code or Gemini brings along. What needs a file of the plugin itself is left out."""
    found: dict[str, dict[str, Any]] = {}
    for name in (".mcp.json", "mcp.json", "gemini-extension.json", ".claude-plugin/plugin.json"):
        for file in [folder / name, *folder.glob("*/" + name)]:
            with contextlib.suppress(OSError, ValueError, Refused, AttributeError, TypeError):
                content = json.loads(file.read_text(encoding="utf-8-sig"))
                listed = content.get("mcpServers") if "mcpServers" in content or name != ".mcp.json" else content
                for one, entry in servers.read(json.dumps({"mcpServers": listed})).items():
                    if "${" not in json.dumps({**entry, "values": None}):
                        found[one] = entry
    return [_shown(name, name, entry) for name, entry in found.items()]


def _shown(name: str, title: str, entry: dict[str, Any], description: str = "", needs: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """An entry as the page shows it. Values are left to the user to fill in or confirm."""
    wanted = needs if needs is not None else [{"name": field, "about": "", "filled": bool(value) and not re.search(r"[<>]|\$\{|your[_ -]|xxx", value, re.I)}
                                              for field, value in entry["values"].items()]
    return {"name": name, "title": title, "description": description, "where": entry.get("url") or " ".join([entry["command"], *entry["args"]]),
            "program": "" if entry.get("url") else entry["command"], "needs": wanted, "entry": entry}


def _offer(content: dict[str, Any]) -> dict[str, Any]:
    """Remember what was found until the user decides, and give the page its part."""
    token = secrets.token_hex(8)
    _clean_up()
    storage.write_json(paths.PLUGINS / "offers" / token / "offer.json", content, private=True)
    hidden = {"entry"}
    return {"token": token, "source": content["source"], "skills": content["skills"],
            "servers": [{name: value for name, value in server.items() if name not in hidden} for server in content["servers"]]}


def _clean_up() -> None:
    with _lock:
        for folder in (paths.PLUGINS / "offers").glob("*"):
            with contextlib.suppress(OSError):
                if time.time() - folder.stat().st_mtime > _WAITS:
                    shutil.rmtree(folder)


def look(text: str, local: bool = True) -> dict[str, Any]:
    """What is behind an address, a path, a command or a piece of JSON. local: may also be a folder or a file of this computer."""
    text = text.strip()
    if not text:
        raise Refused(tr("Write an address, a command or the JSON from the plugin's page."))
    place = _github(text)
    path = Path(text.strip("\"'")).expanduser() if local and not text.startswith(("{", "http")) and len(text) < 500 else None
    if place or path and path.exists() or re.match(r"https?://\S+\.zip$", text, re.I):
        incoming = paths.PLUGINS / "offers" / ("incoming-" + secrets.token_hex(4))
        try:
            if path and path.is_dir():
                root = path
            else:
                _unpack(path.read_bytes() if path and path.is_file() else _download(
                    "https://codeload.github.com/{0}/{1}/zip/{2}".format(*place) if place else text), incoming)
                inside = list(incoming.iterdir())
                root = inside[0] if len(inside) == 1 and inside[0].is_dir() else incoming
                if place and place[3]:
                    root = root / place[3]
                    if not root.resolve().is_relative_to(incoming.resolve()) or not root.is_dir():
                        raise Refused(tr("This folder doesn't exist: {0}", place[3]))
            listed, tools = _skills_in(root, text), _servers_in(root)
            if not listed and not tools:
                raise Refused(tr("There is no skill (SKILL.md) and no MCP server in it."))
            shown = _offer({"source": text, "root": str(root), "skills": listed, "servers": tools})
            if root != path:  # Kept next to the offer until the user has decided.
                kept = paths.PLUGINS / "offers" / shown["token"] / "files"
                shutil.move(str(root), kept)
                _change_root(shown["token"], kept)
            return shown
        finally:
            shutil.rmtree(incoming, ignore_errors=True)
    if path and re.match(r"^(?:[A-Za-z]:[\\/]|[/~\\])", text) and " " not in text:
        raise Refused(tr("This folder doesn't exist: {0}", text))
    return _offer({"source": "", "root": "", "skills": [], "servers": [_shown(name, name, entry) for name, entry in servers.read(text).items()]})


def _change_root(token: str, folder: Path) -> None:
    file = paths.PLUGINS / "offers" / token / "offer.json"
    storage.write_json(file, storage.read_json(file) | {"root": str(folder)}, private=True)


# --- Adding what the user has chosen --------------------------------------------------------------------------------------

def _free_name(name: str, source: str, taken: dict[str, str]) -> str:
    """The same skill from the same place is replaced, another one with this name gets a number."""
    for number in range(1, 100):
        candidate = name if number == 1 else f"{name}-{number}"
        if candidate not in taken or taken[candidate] == source:
            return candidate
    raise Refused(tr("There are too many plugins with this name."))


def _copy_skill(home: Path, target: Path) -> None:
    files = [path for path in home.rglob("*") if path.is_file() and not path.is_symlink() and not _SKIPPED & set(path.relative_to(home).parts)
             and path.stat().st_size <= _BIGGEST_FILE]
    if sum(path.stat().st_size for path in files) > _BIGGEST_SKILL or len(files) > _MOST_FILES:
        raise Refused(tr("This file is too big."))
    new = target.with_name(target.name + ".new")
    shutil.rmtree(new, ignore_errors=True)
    for path in files:
        copy = new / path.relative_to(home)
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, copy)
    shutil.rmtree(target, ignore_errors=True)
    storage.persist(new.replace, target)


def add(token: str, chosen_skills: list[str], chosen_servers: list[str], values: dict[str, dict[str, str]] | None = None) -> dict[str, list[str]]:
    """values: server -> {name: value} the user has typed, such as keys. Returns the names of what was added."""
    if not re.fullmatch(r"[0-9a-f]{16}", token):
        raise Refused(tr("This is no longer available. Look it up again."))
    offer = storage.read_json(paths.PLUGINS / "offers" / token / "offer.json")
    if not offer:
        raise Refused(tr("This is no longer available. Look it up again."))
    done: dict[str, list[str]] = {"skills": [], "servers": []}
    for skill in offer["skills"]:
        if skill["folder"] in chosen_skills:
            taken = {name: one.source for name, one in skills.added().items()} | {name: "" for name in skills.BUILT_IN}
            source = f"{offer['source']} · {skill['folder']}"
            name = _free_name(skill["name"], source, taken)
            _copy_skill(Path(offer["root"]) / skill["folder"], skills.folder() / name)
            skills.store(name, {"title": skill["title"], "description": skill["description"], "way": "fits", "source": source})
            done["skills"].append(name)
    for server in offer["servers"]:
        if server["name"] in chosen_servers:
            name = _free_name(server["name"], server["where"], {name: entry.get("url") or " ".join([entry["command"], *entry["args"]])
                                                                for name, entry in servers.saved().items()})
            typed = {field: str(value).strip() for field, value in ((values or {}).get(server["name"]) or {}).items()}
            kept = {field: value for field, value in {**server["entry"]["values"], **{field: value for field, value in typed.items() if value}}.items() if value}
            servers.add(name, server["title"], {**server["entry"], "values": kept}, offer["source"])
            done["servers"].append(name)
    shutil.rmtree(paths.PLUGINS / "offers" / token, ignore_errors=True)
    return done


def remove_skill(name: str) -> None:
    if name in skills.added():
        skills.store(name, None)
        shutil.rmtree(skills.folder() / name, ignore_errors=True)


# --- The public registry --------------------------------------------------------------------------------------------------

def _from_registry(server: dict[str, Any]) -> dict[str, Any] | None:
    """An entry we can start: an address, or a package for npx, uvx or Docker."""
    def wanted(fields: list[dict[str, Any]]) -> tuple[dict[str, str], list[dict[str, Any]]]:
        kept = [field for field in fields if field.get("name") and (field.get("isRequired") or field.get("value") or field.get("default"))]
        filled = {field["name"]: str(field.get("value") or field.get("default") or "") for field in kept}
        filled = {name: "" if "{" in value else value for name, value in filled.items()}
        return filled, [{"name": field["name"], "about": str(field.get("description") or "")[:200], "filled": bool(filled[field["name"]])} for field in kept]
    name, title = servers.clean_name(server["name"].rpartition("/")[2]), str(server.get("title") or server["name"].rpartition("/")[2])[:60]
    about = str(server.get("description") or "")[:300]
    for remote in server.get("remotes") or ():
        if remote.get("type") == "streamable-http" and "{" not in str(remote.get("url")):
            values, needs = wanted(remote.get("headers") or [])
            return _shown(name, title, {"url": check_address(remote["url"]), "values": values}, about, needs)
    for package in server.get("packages") or ():
        starter = {"npm": ("npx", ["-y"], "@"), "pypi": ("uvx", [], "@"), "oci": ("docker", ["run", "-i", "--rm"], ":")}.get(package.get("registryType"))
        if not starter or (package.get("transport") or {}).get("type") != "stdio" or package.get("packageArguments") or package.get("runtimeArguments"):
            continue  # Arguments have to be explained to the user first; such servers are added with their JSON.
        command, arguments, sign = starter
        values, needs = wanted(package.get("environmentVariables") or [])
        named = package["identifier"] + (f"{sign}{package['version']}" if package.get("version") and sign not in package["identifier"][1:] else "")
        passed = [part for field in values for part in ("-e", field)] if command == "docker" else []
        return _shown(name, title, {"command": command, "args": [*arguments, *passed, named], "values": values}, about, needs)
    return None


def search(words: str) -> dict[str, Any]:
    """Servers of the official MCP registry. Their makers have written the entries; nobody has checked them."""
    query = urllib.parse.urlencode({"search": words.strip()[:60], "limit": 60, "version": "latest"})
    try:
        status, content = get_json(f"{_REGISTRY}?{query}")
    except (OSError, http.client.HTTPException) as error:
        raise Postponed(tr("{0} could not be reached: {1}", "registry.modelcontextprotocol.io", str(error)[:200])) from error
    if status != 200 or not isinstance(content, dict):
        raise Postponed(tr("{0} returned an error: {1}", "registry.modelcontextprotocol.io", status))
    found: dict[str, dict[str, Any]] = {}
    for listed in content.get("servers") or ():
        with contextlib.suppress(KeyError, TypeError, AttributeError, Refused):
            entry = _from_registry(listed["server"])
            if entry and entry["where"] not in {one["where"] for one in found.values()}:
                name = entry["name"] if entry["name"] not in found else f"{entry['name']}-{len(found)}"
                found[name] = entry | {"name": name}
    return _offer({"source": "registry.modelcontextprotocol.io", "root": "", "skills": [], "servers": list(found.values())[:30]})


def suggested() -> dict[str, Any]:
    """The hand-picked free servers that aren't added yet."""
    here = {entry.get("url") for entry in servers.saved().values()}
    return _offer({"source": "", "root": "", "skills": [], "servers": [
        _shown(name, title, {"url": url, "values": {}}, tr(about)) for name, (title, about, url) in servers.SUGGESTED.items() if url not in here]})
