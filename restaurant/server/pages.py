"""The files of the page: the frame with the chosen language, the scripts and styles, and what makes it an app on the phone."""
from __future__ import annotations

import json
import time
import zlib
from pathlib import Path
from typing import Any

from .. import i18n, paths, updates

TYPES = {"html": "text/html; charset=utf-8", "css": "text/css; charset=utf-8", "js": "text/javascript; charset=utf-8", "png": "image/png",
         "svg": "image/svg+xml", "json": "application/json; charset=utf-8", "webmanifest": "application/manifest+json"}
_LOOK_EVERY = 2  # Seconds. The files can be edited while the restaurant runs.


class _Files:
    """Everything in web/, read once and again when a file changes."""

    def __init__(self) -> None:
        self._looked, self._root, self.print, self.content = 0.0, Path(), "", dict[str, bytes]()

    def current(self) -> _Files:
        if time.monotonic() - self._looked > _LOOK_EVERY or self._root != paths.WEB:
            files = sorted(path for path in paths.WEB.rglob("*") if path.is_file())
            state = "".join(f"{path.relative_to(paths.WEB).as_posix()} {path.stat().st_mtime_ns} {path.stat().st_size}\n" for path in files)
            new = f"{zlib.crc32(state.encode()):08x}"
            if new != self.print or self._root != paths.WEB:
                self.content = {path.relative_to(paths.WEB).as_posix(): path.read_bytes() for path in files}
                self.print, self._root = new, paths.WEB
            self._looked = time.monotonic()
        return self


_files = _Files()


def fingerprint() -> str:
    """Changes with every update and with the language. A page that is still open then loads itself again."""
    return f"{updates.current()['number']}-{_files.current().print}-{i18n.code()}"


def asset(name: str) -> tuple[bytes, str] | None:
    """A file and its type. Only names that exist are answered, so no path can lead out of the folder."""
    content = _files.current().content.get(name)
    return None if content is None else (content, TYPES.get(name.rpartition(".")[2], "application/octet-stream"))


def _script(data: Any) -> str:
    """JSON that can stand inside a <script> element."""
    return json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")


def _in_script(text: str) -> str:
    """How a text stands between double quotes in a script."""
    return json.dumps(text, ensure_ascii=False)[1:-1]


def index() -> bytes:
    files = _files.current()
    scripts = "\n".join(content.decode() for name, content in files.content.items() if name.endswith(".js"))
    values = {"language": i18n.code(), "direction": i18n.direction(), "files": f"/static/{files.print}", "print": fingerprint(),
              "words": _script({text: translation for text, translation in i18n.words().items() if _in_script(text) in scripts}),
              "modules": "\n".join(f'<link rel="modulepreload" href="/static/{files.print}/{name}">'  # All at once instead of one after the other.
                                   for name in files.content if name.endswith(".js") and name not in ("sw.js", "js/early.js", "js/app.js"))}
    page = files.content["index.html"].decode()
    for name, value in values.items():
        page = page.replace("{{" + name + "}}", value)
    return page.encode()


def policy(origin: str) -> str:
    """Only our own files, no script inside the page, and frames only for the pages the team makes."""
    return ("default-src 'none'; connect-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data: blob:; media-src 'self'; worker-src 'self'; manifest-src 'self'; "
            f"frame-src {origin}/open/; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def manifest(name: str, start: str) -> dict[str, Any]:
    """With this the iPhone treats the icon on the home screen as an app of its own."""
    return {"name": name, "short_name": name, "id": "/", "start_url": start, "scope": "/", "display": "standalone", "lang": i18n.code(), "dir": i18n.direction(),
            "background_color": "#171614", "theme_color": "#171614",
            "icons": [{"src": "/icon.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}]}
