"""Pages and games the team has made, shown inside the app in a frame that is closed off from it."""
from __future__ import annotations

import re

# What such a page may load. Source code, databases and settings are left out on purpose.
TYPES = {"html": "text/html; charset=utf-8", "htm": "text/html; charset=utf-8", "js": "text/javascript; charset=utf-8",
         "mjs": "text/javascript; charset=utf-8", "css": "text/css; charset=utf-8", "json": "application/json; charset=utf-8",
         "txt": "text/plain; charset=utf-8", "csv": "text/csv; charset=utf-8", "svg": "image/svg+xml", "png": "image/png",
         "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp", "ico": "image/x-icon", "mp3": "audio/mpeg",
         "wav": "audio/wav", "ogg": "audio/ogg", "m4a": "audio/mp4", "mp4": "video/mp4", "webm": "video/webm", "woff": "font/woff",
         "woff2": "font/woff2", "ttf": "font/ttf", "wasm": "application/wasm", "glb": "model/gltf-binary", "gltf": "model/gltf+json"}
_LIBRARIES = ("https://cdn.jsdelivr.net https://unpkg.com https://cdnjs.cloudflare.com https://cdn.tailwindcss.com "
              "https://fonts.googleapis.com https://fonts.gstatic.com")
# In a closed frame the browser's storage is forbidden. So that a game with a high score doesn't crash, its entries live in memory until the page
# is closed.
_MEMORY = b"""<script>for(const name of['localStorage','sessionStorage'])try{window[name]}catch{const data={},own={getItem:key=>key in data?data[key]:null,
setItem:(key,value)=>{data[key]=String(value)},removeItem:key=>{delete data[key]},clear:()=>{for(const key in data)delete data[key]},
key:index=>Object.keys(data)[index]??null};Object.defineProperty(window,name,{value:new Proxy(data,{get:(_,key)=>key==='length'?Object.keys(data).length:
own[key]||data[key],set:(_,key,value)=>{data[key]=String(value);return true}})})}</script>"""


def policy(origin: str, key: str) -> str:
    place = f"{origin}/open/{key}/"
    return ("sandbox allow-scripts allow-modals allow-pointer-lock allow-forms; "
            f"default-src {place} {_LIBRARIES} 'unsafe-inline' 'unsafe-eval' data: blob:; connect-src {place} data: blob:; "
            f"form-action 'none'; base-uri 'none'; frame-ancestors {origin}")


def with_memory(page: bytes) -> bytes:
    start = next(filter(None, (re.search(tag, page, re.I) for tag in (rb"<head(?:\s[^>]*)?>", rb"<html[^>]*>", rb"<!doctype[^>]*>"))), None)
    place = start.end() if start else 0
    return page[:place] + _MEMORY + page[place:]
