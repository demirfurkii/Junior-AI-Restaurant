"""The photos of the chats. The page makes every photo a JPEG; imported chats also bring other kinds along."""
from __future__ import annotations

import base64
from pathlib import Path

KINDS = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp", "gif": "image/gif"}
ONLY_LOCAL = ".local.jpg"  # Ending of a photo that was only shown to a local model; nobody else may open it later.
NAME = r"[0-9a-f]{16}(?:\.local)?\.(?:jpg|png|webp|gif)"


def ending(data: bytes) -> str:
    """The kind of a picture by its first bytes, whatever its name says. Empty if it is none."""
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return "gif" if data[:6] in (b"GIF87a", b"GIF89a") else ""


def is_photo(path: Path) -> bool:
    return path.suffix[1:] in KINDS


def data_url(path: Path) -> str:
    return f"data:{media_type(path.name)};base64,{base64.b64encode(path.read_bytes()).decode()}"


def media_type(name: str) -> str:
    return KINDS.get(name.rpartition(".")[2], "application/octet-stream")
