"""Taking chats out of the restaurant: as Markdown, a web page, plain text, or JSON that can be imported again."""
from __future__ import annotations

import html
import io
import json
import re
import time
import zipfile
from pathlib import Path
from typing import Any, Iterable

from .. import i18n
from ..errors import Refused
from ..i18n import tr
from ..privacy import LineHider
from .markdown import to_html
from .photos import data_url
from .store import KITCHEN, USER, Chat

FORMATS = {"md": "text/markdown; charset=utf-8", "html": "text/html; charset=utf-8", "txt": "text/plain; charset=utf-8", "json": "application/json; charset=utf-8"}
SIGN = "junior-ai-restaurant/chat"  # Marks our own JSON for the import.
_STYLE = """:root{color-scheme:light dark}body{font:16px/1.6 system-ui,sans-serif;max-width:46rem;margin:0 auto;padding:2rem 1rem;color:#1d1b18;background:#fff}
h1{font-size:1.6rem;line-height:1.25;margin:0 0 .25rem}header p,.when{color:#6d6860;font-size:.85rem;margin:0}article{margin-top:1.75rem;padding-top:1.25rem;border-top:1px solid #e4e0d8}
article>h2{font-size:1rem;margin:0 0 .4rem}article>h2 .when{font-weight:400;margin-inline-start:.5rem}pre{overflow-x:auto;background:#f5f3ee;padding:.8rem 1rem;border-radius:.5rem;font-size:.88rem}
code{font-family:ui-monospace,Consolas,monospace}:not(pre)>code{background:#f5f3ee;padding:.1em .3em;border-radius:.25rem}table{border-collapse:collapse;display:block;overflow-x:auto}
th,td{border:1px solid #d9d4ca;padding:.35rem .6rem;text-align:start}blockquote{margin:0;padding-inline-start:1rem;border-inline-start:3px solid #d9d4ca}img{max-width:100%;border-radius:.5rem}
.user{background:#faf8f4;border:0;border-radius:.75rem;padding:1rem 1.25rem}.kitchen{color:#6d6860;font-size:.92rem}
@media(prefers-color-scheme:dark){body{color:#eae6de;background:#171614}article{border-color:#37342f}pre,:not(pre)>code{background:#24221f}.user{background:#201e1b}th,td,blockquote{border-color:#45413b}
header p,.when,.kitchen{color:#a29c92}a{color:#8ab4ff}}@media print{article{break-inside:avoid-page}}"""


def _when(moment: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(moment)) if moment else ""


def _name(by: str) -> str:
    return {USER: tr("You"), KITCHEN: tr("Kitchen")}.get(by, by)


def file_name(chat: Chat) -> str:
    """The title without characters a file name can't have."""
    name = re.sub(r"[\s_]+", " ", re.sub(r'[\x00-\x1f<>:"/\\|?*]', " ", chat.title)).strip(" .")[:60].strip(" .")
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", name):  # Reserved by Windows.
        name += "_"
    return name or tr("Chat")


def content(name: str, chat: Chat, hide: bool = True, known: Iterable[str] = ()) -> dict[str, Any]:
    """The chat as data. hide: lines that look like they hold a password are left out."""
    hidden = LineHider(known) if hide else lambda text: text
    title = LineHider(known)(chat.title) if hide else chat.title
    messages = [{"by": message.by, "text": hidden(message.text), **({"time": message.time} if message.time else {}),
                 **({"photos": len(message.photos)} if message.photos else {})} for message in chat.messages]
    return {"format": SIGN, "version": 1, "id": name, "title": title, "time": chat.time, **({"source": chat.source} if chat.source else {}), "messages": messages}


def _photos(count: int) -> str:
    return tr("[photos: {0}]", count)


def _as_text(data: dict[str, Any], marks: bool) -> str:
    """Markdown with marks, plain text without."""
    parts = [f"# {data['title']}" if marks else data["title"], _when(data["time"])]
    for message in data["messages"]:
        head = " · ".join(filter(None, (_name(message["by"]), _when(message.get("time", 0)))))
        photos = [_photos(message["photos"])] if message.get("photos") else []
        parts.append("\n\n".join([f"## {head}" if marks else f"--- {head} ---", *photos, message["text"]]))
    return "\n\n".join(filter(None, parts)) + "\n"


def _as_page(data: dict[str, Any], chat: Chat, photos: Path | None) -> str:
    def pictures(number: int) -> str:
        files = chat.messages[number].photos
        if not files or photos is None:
            return f"<p>{html.escape(_photos(len(files)))}</p>" if files else ""
        found = [photos / file for file in files if (photos / file).is_file()]
        return "".join(f'<p><img alt="" src="{data_url(path)}"></p>' for path in found)
    title = html.escape(data["title"])
    articles = "".join(
        f'<article class="{message["by"] if message["by"] in (USER, KITCHEN) else "member"}"><h2>{html.escape(_name(message["by"]))}'
        f'<span class="when">{_when(message.get("time", 0))}</span></h2>{pictures(number)}{to_html(message["text"])}</article>'
        for number, message in enumerate(data["messages"]))
    return (f'<!DOCTYPE html>\n<html lang="{i18n.code()}" dir="{i18n.direction()}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f"<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'; img-src data:\">"
            f"<title>{title}</title><style>{_STYLE}</style></head><body><header><h1>{title}</h1><p>{_when(data['time'])}</p></header>{articles}</body></html>\n")


def render(name: str, chat: Chat, format_: str, hide: bool = True, photos: Path | None = None, known: Iterable[str] = ()) -> bytes:
    """photos: the folder with the photos of all chats, if the file should contain them. Only web pages and JSON can."""
    if format_ not in FORMATS:
        raise Refused(tr("Unknown file format."))
    data = content(name, chat, hide, known)
    if format_ == "json":
        if photos:
            for given, message in zip(data["messages"], chat.messages):
                if files := [photos / name / file for file in message.photos if (photos / name / file).is_file()]:
                    given["photos"] = [data_url(path) for path in files]
        return json.dumps(data, ensure_ascii=False, indent=1).encode()
    return (_as_page(data, chat, photos and photos / name) if format_ == "html" else _as_text(data, format_ == "md")).encode()


def archive(chats: Iterable[tuple[str, Chat]], format_: str, hide: bool = True, photos: Path | None = None, known: Iterable[str] = ()) -> bytes:
    """Many chats in one zip file, each in a file of its own."""
    result, taken = io.BytesIO(), set()
    with zipfile.ZipFile(result, "w", zipfile.ZIP_DEFLATED) as target:
        for name, chat in chats:
            wanted = base = f"{time.strftime('%Y-%m-%d', time.localtime(chat.time)) if chat.time else '0000-00-00'} {file_name(chat)}"
            number = 1
            while wanted.lower() in taken:
                number += 1
                wanted = f"{base} ({number})"
            taken.add(wanted.lower())
            entry = zipfile.ZipInfo(f"{wanted}.{format_}", time.localtime(max(chat.time, 315_619_200))[:6])  # Zip files know no time before 1980.
            entry.external_attr = 0o644 << 16
            target.writestr(entry, render(name, chat, format_, hide, photos, known), zipfile.ZIP_DEFLATED)
    return result.getvalue()
