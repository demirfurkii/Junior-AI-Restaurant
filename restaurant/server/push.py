"""Notifications on the phone (Web Push).

Python doesn't come with the encryption this needs. Instead of asking the user to install a package, the small part of it that is
used stands here; the examples of RFC 8291 and RFC 6979 are among the tests. The text is encrypted with the key of the phone, so the
servers of Apple and Google in between can't read it.
"""
from __future__ import annotations

import base64
import functools
import hashlib
import hmac
import json
import secrets
import ssl
import time
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlsplit

from .. import i18n, system
from ..i18n import tr_core

_SERVERS = ("push.apple.com", "fcm.googleapis.com", "push.services.mozilla.com", "notify.windows.com")
_PERIOD = 6 * 3600  # Apple wants the same permit to be used for hours and to be valid for a day at most.

# The curve P-256: y² = x³ - 3x + _B (mod _P)
_P = 2**256 - 2**224 + 2**192 + 2**96 - 1
_B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
_G = (0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296, 0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5)
_Point = tuple[int, int] | None


def encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


# --- Points on the curve and signatures -------------------------------------------------------------------------------------

def _add(a: _Point, b: _Point) -> _Point:
    if a is None or b is None:
        return a or b
    if a[0] == b[0] and a != b:
        return None
    slope = (3 * a[0] * a[0] - 3) * pow(2 * a[1], -1, _P) if a == b else (b[1] - a[1]) * pow(b[0] - a[0], -1, _P)
    x = (slope * slope - a[0] - b[0]) % _P
    return x, (slope * (a[0] - x) - a[1]) % _P


def _times(factor: int, point: _Point = _G) -> _Point:
    result = None
    while factor:
        if factor & 1:
            result = _add(result, point)
        point, factor = _add(point, point), factor >> 1
    return result


def new_key() -> int:
    return secrets.randbelow(_N - 1) + 1


def public_key(key: int) -> bytes:
    x, y = _times(key)
    return b"\4" + x.to_bytes(32, "big") + y.to_bytes(32, "big")


def _read_point(data: bytes) -> _Point:
    x, y = int.from_bytes(data[1:33], "big"), int.from_bytes(data[33:], "big")
    if len(data) != 65 or data[0] != 4 or max(x, y) >= _P or (y * y - x**3 + 3 * x - _B) % _P:
        raise ValueError(tr_core("The notification key is not valid."))
    return x, y


def sign(key: int, data: bytes, once: int = 0) -> bytes:
    """ECDSA. once is only given in tests: a number that is used twice gives the key away."""
    once = once or new_key()
    x = _times(once)[0] % _N
    s = pow(once, -1, _N) * (int.from_bytes(hashlib.sha256(data).digest(), "big") + x * key) % _N
    return x.to_bytes(32, "big") + s.to_bytes(32, "big")


# --- AES-128-GCM ------------------------------------------------------------------------------------------------------------

def _double(a: int) -> int:
    return a << 1 ^ (0x11B if a & 128 else 0)


def _make_box() -> list[int]:
    box, p, q = [0x63] * 256, 1, 1
    while True:
        p ^= _double(p)  # p = 3p and q = q/3: each is the inverse of the other while they walk through the whole field.
        for shift in (1, 2, 4):
            q ^= q << shift & 255
        q ^= 9 if q & 128 else 0
        box[p] = 0x63 ^ q ^ functools.reduce(lambda a, shift: a ^ (q << shift | q >> 8 - shift) & 255, (1, 2, 3, 4), 0)
        if p == 1:
            return box


_BOX = _make_box()


def _aes(key: bytes, block: bytes) -> bytes:
    words, constant = [key[i:i + 4] for i in range(0, 16, 4)], 1
    for i in range(4, 44):
        last = words[-1]
        if i % 4 == 0:
            last, constant = bytes((_BOX[last[1]] ^ constant, _BOX[last[2]], _BOX[last[3]], _BOX[last[0]])), _double(constant)
        words.append(bytes(a ^ b for a, b in zip(words[i - 4], last)))
    state = bytes(a ^ b for a, b in zip(block, b"".join(words[:4])))
    for turn in range(1, 11):
        state = bytes(_BOX[state[5 * i % 16]] for i in range(16))
        if turn < 10:
            state = bytes(state[i] ^ _double(state[i] ^ state[i - i % 4 + (i + 1) % 4])
                          ^ functools.reduce(int.__xor__, state[i - i % 4:i - i % 4 + 4]) for i in range(16))
        state = bytes(a ^ b for a, b in zip(state, b"".join(words[4 * turn:4 * turn + 4])))
    return state


def _gcm(key: bytes, nonce: bytes, text: bytes) -> bytes:
    """Without additional data. The 16 bytes of the seal stand at the end."""
    def product(x: int, y: int) -> int:
        z = 0
        for i in range(127, -1, -1):
            z ^= y if x >> i & 1 else 0
            y = y >> 1 ^ (0xE1 << 120 if y & 1 else 0)
        return z

    def stream(number: int) -> bytes:
        return _aes(key, nonce + number.to_bytes(4, "big"))
    hidden = b"".join(bytes(a ^ b for a, b in zip(text[i:i + 16], stream(i // 16 + 2))) for i in range(0, len(text), 16))
    h, y = int.from_bytes(_aes(key, bytes(16)), "big"), 0
    for block in [hidden[i:i + 16].ljust(16, b"\0") for i in range(0, len(hidden), 16)] + [(8 * len(text)).to_bytes(16, "big")]:
        y = product(y ^ int.from_bytes(block, "big"), h)
    return hidden + (y ^ int.from_bytes(stream(1), "big")).to_bytes(16, "big")


# --- The message ------------------------------------------------------------------------------------------------------------

def encrypt(text: bytes, phone: bytes, auth: bytes, key: int = 0, salt: bytes = b"") -> bytes:
    """RFC 8291: in a form only this phone can open. key and salt are only given in tests."""
    key, salt = key or new_key(), salt or secrets.token_bytes(16)
    ours = public_key(key)
    shared = _times(key, _read_point(phone))[0].to_bytes(32, "big")
    mix = functools.partial(hmac.digest, digest="sha256")
    main = mix(salt, mix(mix(auth, shared), b"WebPush: info\0" + phone + ours + b"\1"))
    content_key = mix(main, b"Content-Encoding: aes128gcm\0\1")[:16]
    nonce = mix(main, b"Content-Encoding: nonce\0\1")[:12]
    return salt + (4096).to_bytes(4, "big") + bytes([len(ours)]) + ours + _gcm(content_key, nonce, text + b"\2")


@functools.lru_cache(maxsize=8)
def _permit(key: int, origin: str, period: int) -> str:
    """RFC 8292: a signed note that this restaurant sent it. A contact address is required; nobody's real one is given."""
    parts = [{"typ": "JWT", "alg": "ES256"}, {"aud": origin, "exp": (period + 2) * _PERIOD, "sub": "mailto:restaurant@example.com"}]
    body = ".".join(encode(json.dumps(part).encode()) for part in parts)
    return f"vapid t={body}.{encode(sign(key, body.encode()))}, k={encode(public_key(key))}"


def read_subscription(given: dict[str, Any]) -> dict[str, str]:
    """What the browser of the phone hands over. The restaurant sends nothing to servers other than the known ones."""
    endpoint, key, auth = given["endpoint"], given["keys"]["p256dh"], given["keys"]["auth"]
    parts = urlsplit(endpoint)
    if parts.scheme != "https" or parts.netloc != parts.hostname or len(endpoint) > 2000 or not any(
            f".{parts.hostname}".endswith("." + server) for server in _SERVERS):
        raise ValueError(tr_core("Unknown notification server."))
    _read_point(decode(key))
    if len(decode(auth)) != 16:
        raise ValueError(tr_core("The notification key is not valid."))
    return {"endpoint": endpoint, "key": key, "auth": auth}


def send(key: int, subscription: dict[str, str], title: str, body: str, link: str) -> bool:
    """Hand a notification over. False if the phone has given its subscription up; raises OSError for anything else."""
    # iOS 18.4 and later show this form on their own, older ones with the help of sw.js.
    content = {"web_push": 8030, "notification": {"title": title, "body": body, "lang": i18n.code(), "dir": i18n.direction(), "navigate": link, "silent": False}}
    parts = urlsplit(subscription["endpoint"])
    origin = f"{parts.scheme}://{parts.netloc}"
    request = urllib.request.Request(
        subscription["endpoint"], encrypt(json.dumps(content, ensure_ascii=False).encode(), decode(subscription["key"]), decode(subscription["auth"])), {
            "Authorization": _permit(key, origin, int(time.time()) // _PERIOD), "TTL": "86400", "Urgency": "high",
            "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream"})
    for last in (False, True):
        try:
            with urllib.request.urlopen(request, timeout=20, context=ssl.create_default_context()):
                return True
        except urllib.error.HTTPError as error:
            with error:
                if error.code in (404, 410):
                    return False
                raise OSError(f"{parts.hostname} {error.code} {error.read(200).decode(errors='replace')}") from None
        except urllib.error.URLError as error:
            if last or not isinstance(error.reason, ssl.SSLCertVerificationError):
                raise
            system.root_certificate(origin)
    return False
