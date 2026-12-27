"""Builds a release and, if it is told what is new, publishes it on GitHub.

python tools/release.py                                puts the current version into dist/
python tools/release.py "What is new" "Yeni olan ne"   raises the version number, runs all tests, builds it and publishes it

A published version installs itself in every restaurant that is out there the next time it opens. That is why it is signed, and why only the
files named here can be part of it: chats, settings and sign-ins have no way in.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from restaurant import updates  # noqa: E402

NAME, DIST = updates.PACKAGE.removesuffix(".zip"), ROOT / "dist"
KEY = ROOT / ".junior/yayin.key"  # The private half of updates._KEY. Whoever has it can put code on every one of these computers.
HISTORY = ROOT / ".junior/yayin.git"  # The history of what was published, apart from any repository this folder belongs to.
_PROGRAM = ("restaurant", "setup", "restoran/salon.py", "restoran/sunucu.py", "start.pyw", "Install.cmd", "LICENSE", "README.md", "README.tr.md")
_ONLY_ON_GITHUB = ("tests", "tools", "docs", ".github", ".gitignore", ".gitattributes")
_API = "https://api.github.com"


def files(*names: str) -> dict[str, Path]:
    """name in the release -> file"""
    found = {}
    for name in names:
        path = ROOT / name
        for file in sorted(path.rglob("*")) if path.is_dir() else [path]:
            if file.is_file() and "__pycache__" not in file.parts:
                found[file.relative_to(ROOT).as_posix()] = file
    return found


def raise_version(note: str, note_tr: str) -> None:
    about = {"number": updates.current()["number"] + 1, "date": datetime.date.today().isoformat(), "note": note, "note_tr": note_tr}
    updates.paths.VERSION.write_text(json.dumps(about, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    updates._version.cache_clear()


def _for_old_copies(about: dict[str, Any]) -> dict[str, Any]:
    return {"no": about["number"], "tarih": about["date"], "not": about["note"], "not_tr": about["note_tr"]}


def sign(about: dict[str, Any], key: dict[str, str]) -> bytes:
    line = json.dumps(about, ensure_ascii=False).encode()
    return line + b"\n%x\n" % pow(updates.block(line), int(key["d"], 16), int(key["n"], 16))


def build(key: dict[str, str]) -> list[Path]:
    """The three files of a release: the program, its signed description and the setup for Linux."""
    about = updates.current()
    content = {name: file.read_bytes() for name, file in files(*_PROGRAM).items()}
    content["restoran/surum.json"] = json.dumps(_for_old_copies(about), ensure_ascii=False).encode()  # Versions 1-6 look into it.
    DIST.mkdir(exist_ok=True)
    package, manifest, setup = DIST / updates.PACKAGE, DIST / updates.MANIFEST, DIST / "install.sh"
    # The time of the release and not a fixed one: Python recognizes a changed file by its time and size.
    now = datetime.datetime.now().timetuple()[:6]
    with zipfile.ZipFile(package, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as packed:
        for name in sorted(content):
            packed.writestr(zipfile.ZipInfo(f"{NAME}/{name}", now), content[name], zipfile.ZIP_DEFLATED)
    manifest.write_bytes(sign({**_for_old_copies(about), "date": about["date"], "note": about["note"], "note_tr": about["note_tr"],
                               "ozet": hashlib.sha256(package.read_bytes()).hexdigest()}, key))
    setup.write_bytes((ROOT / "setup/linux.sh").read_bytes())
    updates.verify(manifest.read_bytes())
    print(f"Version {about['number']}: {package.stat().st_size // 1024} KB in {DIST}")
    return [package, manifest, setup]


# --- GitHub ----------------------------------------------------------------------------------------------------------------------

def _token() -> str:
    """The sign-in that git keeps on this computer. It is neither shown nor written anywhere."""
    answer = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n", capture_output=True, text=True, check=True,
                            env={**os.environ, "GCM_INTERACTIVE": "never", "GIT_TERMINAL_PROMPT": "0"}).stdout
    return re.search(r"(?m)^password=(.*)$", answer)[1]


def _github(method: str, address: str, content: Any = None) -> dict[str, Any]:
    raw = isinstance(content, bytes)
    request = urllib.request.Request(address, content if raw or content is None else json.dumps(content).encode(), {
        "Authorization": f"Bearer {_token()}", "Accept": "application/vnd.github+json",
        "Content-Type": "application/octet-stream" if raw else "application/json"}, method=method)
    with urllib.request.urlopen(request, timeout=120) as answer:
        return json.load(answer)


def _push(message: str) -> None:
    with tempfile.TemporaryDirectory() as folder:
        for name, file in files(*_PROGRAM, *_ONLY_ON_GITHUB).items():
            target = Path(folder) / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(file.read_bytes())
        for command in (["add", "-A"], ["commit", "-q", "-m", message], ["push", "-q", "origin", "HEAD:main"]):
            subprocess.run(["git", f"--git-dir={HISTORY}", f"--work-tree={folder}", *command], cwd=folder, check=True)


def publish(built: list[Path]) -> None:
    """The release is a draft until all its files are there; no restaurant ever sees half of one."""
    about = updates.current()
    _push(f"Version {about['number']}: {about['note']}")
    repository = re.search(r"github\.com/([^/]+/[^/]+)/", updates.ADDRESS)[1]
    release = _github("POST", f"{_API}/repos/{repository}/releases", {
        "tag_name": f"v{about['number']}", "target_commitish": "main", "name": f"Version {about['number']}", "draft": True,
        "body": f"{about['note']}\n\n**Windows:** download `{updates.PACKAGE}`, extract it and double-click **Install.cmd**.\n\n"
                f"**Linux:** `curl -fsSL {updates.ADDRESS}install.sh | sh`\n\n**Already installed:** the restaurant updates itself the next time it opens."})
    for file in built:
        _github("POST", f"{release['upload_url'].partition('{')[0]}?name={file.name}", file.read_bytes())
    print("Published:", _github("PATCH", release["url"], {"draft": False, "make_latest": "true"})["html_url"])


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    key = json.loads(KEY.read_text(encoding="utf-8"))
    if not sys.argv[1:]:
        build(key)
        return
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    before = updates.paths.VERSION.read_bytes()
    raise_version(*sys.argv[1:])
    built = build(key)
    if subprocess.run([sys.executable, "-B", "-X", "utf8", "-m", "unittest", "discover", "-b", "-s", "tests", "-t", "."], cwd=ROOT).returncode:
        updates.paths.VERSION.write_bytes(before)
        sys.exit("The tests failed; nothing was published.")
    publish(built)


if __name__ == "__main__":
    main()
