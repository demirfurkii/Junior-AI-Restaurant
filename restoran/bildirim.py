"""Telefona bildirim (Web Push).

Gereken şifreleme Python'la gelmiyor; paket kurdurmamak için bu kadarı burada ve RFC 8291, RFC 6979 örnekleriyle sınanıyor.
Metin telefonun anahtarıyla şifrelenir, aradaki Apple veya Google sunucusu okuyamaz.
"""
import base64
import functools
import hashlib
import hmac
import json
import os
import secrets
import ssl
import subprocess
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

import restoran as r
from dil import yon

SUNUCULAR = ("push.apple.com", "fcm.googleapis.com", "push.services.mozilla.com", "notify.windows.com")
DILIM = 6 * 3600  # Apple aynı izin belgesinin saatlerce kullanılmasını, en çok bir gün geçerli olmasını istiyor.

# P-256 eğrisi: y² = x³ - 3x + B (mod P)
P = 2**256 - 2**224 + 2**192 + 2**96 - 1
B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
G = (0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296,
     0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5)


def b64(veri):
    return base64.urlsafe_b64encode(veri).rstrip(b"=").decode()


def coz(metin):
    return base64.urlsafe_b64decode(metin + "=" * (-len(metin) % 4))


def topla(a, b):
    if a is None or b is None:
        return a or b
    if a[0] == b[0] and a != b:
        return None
    m = (3 * a[0] * a[0] - 3) * pow(2 * a[1], -1, P) if a == b else (b[1] - a[1]) * pow(b[0] - a[0], -1, P)
    x = (m * m - a[0] - b[0]) % P
    return x, (m * (a[0] - x) - a[1]) % P


def carp(k, nokta=G):
    sonuc = None
    while k:
        if k & 1:
            sonuc = topla(sonuc, nokta)
        nokta, k = topla(nokta, nokta), k >> 1
    return sonuc


def yeni_anahtar():
    return secrets.randbelow(N - 1) + 1


def acik_anahtar(gizli):
    x, y = carp(gizli)
    return b"\4" + x.to_bytes(32, "big") + y.to_bytes(32, "big")


def nokta_oku(veri):
    x, y = int.from_bytes(veri[1:33], "big"), int.from_bytes(veri[33:], "big")
    if len(veri) != 65 or veri[0] != 4 or max(x, y) >= P or (y * y - x**3 + 3 * x - B) % P:
        raise ValueError(yon("The notification key is not valid."))
    return x, y


def imzala(gizli, veri, k=None):
    """ECDSA P-256; k yalnızca sınamada verilir, tekrar ederse anahtar açığa çıkar."""
    k = k or yeni_anahtar()
    x = carp(k)[0] % N
    s = pow(k, -1, N) * (int.from_bytes(hashlib.sha256(veri).digest(), "big") + x * gizli) % N
    return x.to_bytes(32, "big") + s.to_bytes(32, "big")


def iki(a):
    return a << 1 ^ (0x11B if a & 128 else 0)


def _s_kutusu():
    kutu, p, q = [0x63] * 256, 1, 1
    while True:
        p ^= iki(p)  # p = 3p, q = q/3: birbirinin tersi olarak bütün alanı gezerler.
        for n in (1, 2, 4):
            q ^= q << n & 255
        q ^= 9 if q & 128 else 0
        kutu[p] = 0x63 ^ q ^ functools.reduce(lambda a, n: a ^ (q << n | q >> 8 - n) & 255, (1, 2, 3, 4), 0)
        if p == 1:
            return kutu


S = _s_kutusu()


def aes(anahtar, blok):
    """AES-128, tek blok."""
    w, rc = [anahtar[i:i + 4] for i in range(0, 16, 4)], 1
    for i in range(4, 44):
        t = w[-1]
        if i % 4 == 0:
            t, rc = bytes((S[t[1]] ^ rc, S[t[2]], S[t[3]], S[t[0]])), iki(rc)
        w.append(bytes(a ^ b for a, b in zip(w[i - 4], t)))
    d = bytes(a ^ b for a, b in zip(blok, b"".join(w[:4])))
    for tur in range(1, 11):
        d = bytes(S[d[5 * i % 16]] for i in range(16))
        if tur < 10:
            d = bytes(d[i] ^ iki(d[i] ^ d[i - i % 4 + (i + 1) % 4])
                      ^ functools.reduce(int.__xor__, d[i - i % 4:i - i % 4 + 4]) for i in range(16))
        d = bytes(a ^ b for a, b in zip(d, b"".join(w[4 * tur:4 * tur + 4])))
    return d


def gcm(anahtar, nonce, metin):
    """AES-128-GCM, ek veri yok; şifreli metnin sonunda 16 baytlık etiket."""
    def carpim(x, y):
        z = 0
        for i in range(127, -1, -1):
            z ^= y if x >> i & 1 else 0
            y = y >> 1 ^ (0xE1 << 120 if y & 1 else 0)
        return z
    def akis(n):
        return aes(anahtar, nonce + n.to_bytes(4, "big"))
    sifreli = b"".join(bytes(a ^ b for a, b in zip(metin[i:i + 16], akis(i // 16 + 2))) for i in range(0, len(metin), 16))
    h, y = int.from_bytes(aes(anahtar, bytes(16)), "big"), 0
    for blok in [sifreli[i:i + 16].ljust(16, b"\0") for i in range(0, len(sifreli), 16)] + [(8 * len(metin)).to_bytes(16, "big")]:
        y = carpim(y ^ int.from_bytes(blok, "big"), h)
    return sifreli + (y ^ int.from_bytes(akis(1), "big")).to_bytes(16, "big")


def sifrele(metin, telefon, kimlik, gizli=None, tuz=None):
    """RFC 8291: metni yalnızca bu telefonun açabileceği biçimde paketler. gizli ve tuz yalnızca sınamada verilir."""
    gizli, tuz = gizli or yeni_anahtar(), tuz or secrets.token_bytes(16)
    bizim = acik_anahtar(gizli)
    ortak = carp(gizli, nokta_oku(telefon))[0].to_bytes(32, "big")
    ozet = functools.partial(hmac.digest, digest="sha256")
    ana = ozet(tuz, ozet(ozet(kimlik, ortak), b"WebPush: info\0" + telefon + bizim + b"\1"))
    anahtar = ozet(ana, b"Content-Encoding: aes128gcm\0\1")[:16]
    nonce = ozet(ana, b"Content-Encoding: nonce\0\1")[:12]
    return tuz + (4096).to_bytes(4, "big") + bytes([len(bizim)]) + bizim + gcm(anahtar, nonce, metin + b"\2")


@functools.lru_cache(maxsize=8)
def izin(gizli, kok, dilim):
    """RFC 8292: bildirimi bu restoranın gönderdiğini gösteren imzalı belge. Adres zorunlu, kimseninki yazılmaz."""
    parca = [{"typ": "JWT", "alg": "ES256"}, {"aud": kok, "exp": (dilim + 2) * DILIM, "sub": "mailto:restoran@example.com"}]
    govde = ".".join(b64(json.dumps(p).encode()) for p in parca)
    return f"vapid t={govde}.{b64(imzala(gizli, govde.encode()))}, k={b64(acik_anahtar(gizli))}"


def abone_oku(v):
    """Tarayıcının verdiği aboneliği denetler. Restoran bilinen bildirim sunucularından başka yere istek yollamaz."""
    adres, telefon, kimlik = v["endpoint"], v["keys"]["p256dh"], v["keys"]["auth"]
    y = urlsplit(adres)
    if (y.scheme != "https" or y.netloc != y.hostname or len(adres) > 2000
            or not any(f".{y.hostname}".endswith("." + s) for s in SUNUCULAR)):
        raise ValueError(yon("Unknown notification server."))
    nokta_oku(coz(telefon))
    if len(coz(kimlik)) != 16:
        raise ValueError(yon("The notification key is not valid."))
    return {"adres": adres, "telefon": telefon, "kimlik": kimlik}


def yolla(gizli, abone, ad, durum, link):
    """Bildirimi teslim eder. Telefon aboneliği bırakmışsa False döndürür, başka sorunda hata verir."""
    # Bu biçimi iOS 18.4 ve üstü kendi başına gösterir, eskiler sw.js ile.
    veri = {"web_push": 8030, "notification": {"title": ad, "body": durum, "lang": "tr", "navigate": link, "silent": False}}
    y = urlsplit(abone["adres"])
    kok = f"{y.scheme}://{y.netloc}"
    istek = urllib.request.Request(abone["adres"], sifrele(json.dumps(veri, ensure_ascii=False).encode(),
                                                           coz(abone["telefon"]), coz(abone["kimlik"])), {
        "Authorization": izin(gizli, kok, int(time.time()) // DILIM), "TTL": "86400", "Urgency": "high",
        "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream"})
    for son in (False, True):
        try:
            with urllib.request.urlopen(istek, timeout=20, context=ssl.create_default_context()):
                return True
        except urllib.error.HTTPError as hata:
            if hata.code in (404, 410):
                return False
            raise OSError(f"{y.hostname} {hata.code} {hata.read(200).decode(errors='replace')}") from None
        except urllib.error.URLError as hata:
            if son or not isinstance(hata.reason, ssl.SSLCertVerificationError):
                raise
        # Windows kök sertifikayı ancak kendi programlarından biri sorunca indirir; Python sormaz. Bir kez sorduralım.
        subprocess.run([os.path.join(os.environ.get("SystemRoot", ""), "System32", "curl.exe"), "-sI", "--max-time", "20", kok],
                       stdout=subprocess.DEVNULL, **r.GIZLI)
