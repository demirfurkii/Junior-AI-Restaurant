"""Masaüstü simgesi ve Windows açılışı buradan geçer: yeni sürüm varsa kurar, sonra restoranı açar.

Yalnızca Python'un kendisine dayanır: restoranın öteki dosyaları bozuk çıksa bile düzeltmesi buradan gelebilsin.
"""
import contextlib
import hashlib
import http.client
import io
import json
import msvcrt
import os
import socket
import subprocess
import sys
import time
import zipfile
from pathlib import Path

try:
    from dil import tr, yon
except Exception:  # Dil dosyası bozuksa da güncelleme sürsün.
    def tr(metin, *deger):
        return metin.format(*deger)
    yon = tr

KOK = Path(__file__).resolve().parents[1]
YER = KOK / ".junior/guncelleme"  # Önceki sürümün yedeği ve son kontrolün sonucu.
SURUYOR = YER / "suruyor"  # Dosyalar değişmeye başlayınca konur, yeni sürüm açılınca kalkar.
ADRES = "https://github.com/demirfurkii/Junior-AI-Restaurant/releases/latest/download/"  # surum.txt ve zip burada. Boşsa bakılmaz.
ZIP = "Junior-AI-Restaurant.zip"
# Yayın anahtarının herkese açık yarısı. Gizli yarısı yalnızca yayınlayanda durur; onunla imzalanmayan sürüm kurulmaz.
N = int(
    "d424ada0c914e0f77394fb8371e5cea90c1d72e45212e9d594a554faed2b8d37c9b72d1c460f40e9de225186beaf9fd83519ed297212cf"
    "f9ff670d6626a1f22c15e211d1ed980d0c3887b5d9f40c20692f2c25035208010b7e52791743beb040ec743c5f7acb9c71225c33776463"
    "ae9341c8fb61154258f9f510ce8eb25cbc10856d911751e17ea8ecdc3954748c48b167555c57d08fb0b94f262deedf699e4c67ce5d7f19"
    "18f35d31a75a3644067b22bcabd08833317fdbf34594db8d8e230f533b73b2aa4fa32605c61202e04987bd1ab9b6dce910a23ec3d4fcbf"
    "36821c292de3aaa4e0ab12670d83ac3c50aa9504ddf492a29cc531d30e42ee33beba9aaf616d3f2c9603d71c8ab3d052a68188e67cd8ab"
    "4aff17fd09003086f415835fa8437a18727117baa83b6b809d7fa96db7f6eeed5f3bfce19c4efe3a1a8b65fd943434ccb1c6127ede044d"
    "b3467b48fd7e637bb8c21c8303674b51adb0167239e15e2f75f31e20eb807326d38b131dcd2c61f3ae9730df0e236c25e7d718fe2dbd", 16)
CURL = os.path.join(os.environ.get("SystemRoot", ""), "System32", "curl.exe")
KAPI = 8765  # sunucu.py'deki ile aynı; o dosya bozuksa da bilinsin diye burada yazılı.
GIZLI = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}


def oku(yol):
    with contextlib.suppress(OSError, ValueError):
        return json.loads(yol.read_text(encoding="utf-8"))
    return {}


def surum():
    """Eldeki sürüm ve son kontrolün sonucu; Ayarlar'da görünür."""
    return {"no": 0, **oku(KOK / "restoran/surum.json"), **oku(YER / "durum.json")}


def blok(bilgi):
    """İmza açılınca çıkması gereken sayı (RSA, PKCS#1 v1.5, SHA-256)."""
    son = bytes.fromhex("003031300d060960864801650304020105000420") + hashlib.sha256(bilgi).digest()
    return int.from_bytes(b"\1" + son.rjust((N.bit_length() + 7) // 8 - 2, b"\xff"), "big")


def dogrula(metin):
    """surum.txt: ilk satır sürüm bilgisi, ikinci satır imzası."""
    bilgi, _, imza = metin.strip().rpartition(b"\n")
    if pow(int(imza, 16), 65537, N) != blok(bilgi):
        raise ValueError
    return json.loads(bilgi)


def indir(ad, sure):
    """Windows'un kendi curl'ü: süre sınırı ad çözmeyi de kapsar, eksik kök sertifikayı Windows'a getirtir."""
    s = subprocess.run([CURL, "-q", "-fsSL", "--max-time", str(sure), "--max-filesize", "20000000", ADRES + ad],
                       capture_output=True, **GIZLI)
    if s.returncode:
        raise OSError(s.returncode, tr("the internet could not be reached") if s.returncode in (6, 7, 28) else f"curl {s.returncode}")
    return s.stdout


def bak(acilista):
    """Yayındaki sürüm eldekinden yeniyse bilgisi, değilse None."""
    for bekle in (5, 10, 0) if acilista else (0,):  # Windows yeni açılmışken internet daha gelmemiş olabilir.
        try:
            yeni = dogrula(indir("surum.txt", 5))
            break
        except OSError as hata:
            if not bekle or hata.errno not in (6, 7):  # Adres bulunamadı, bağlanılamadı.
                raise
        time.sleep(bekle)
    return yeni if yeni["no"] > surum()["no"] else None


def yaz(dosyalar):
    """Önce hepsini yanına yazar, sonra yer değiştirir: elektrik kesilirse dosya ya eski ya yeni kalır, yarım kalmaz."""
    for ad, veri in dosyalar.items():
        yol = KOK / (ad + ".yeni")
        yol.parent.mkdir(parents=True, exist_ok=True)
        with open(yol, "wb") as d:
            d.write(veri)
            d.flush()
            os.fsync(d.fileno())
    for ad in dosyalar:
        for bekle in (.2, .5, 1, 2, 0):  # Virüs tarayıcısı yeni dosyayı bir an tutabiliyor.
            try:
                os.replace(KOK / (ad + ".yeni"), KOK / ad)
                break
            except PermissionError:
                if not bekle:
                    raise
                time.sleep(bekle)


def kur(yeni):
    """Yalnızca paketteki dosyalar değişir; sohbet, ayar, giriş ve iş dosyaları pakette olmaz."""
    veri = indir(ZIP, 60)
    if hashlib.sha256(veri).hexdigest() != yeni["ozet"]:
        raise OSError(0, yon("the download was incomplete"))  # Yayın o an yenileniyor olabilir, sonraki açılışta yeniden denenir.
    with zipfile.ZipFile(io.BytesIO(veri)) as z:
        dosyalar = {ad.partition("/")[2]: z.read(ad) for ad in z.namelist()}
    with zipfile.ZipFile(YER / "onceki.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for ad in dosyalar:
            if (KOK / ad).exists():
                z.write(KOK / ad, ad)
    SURUYOR.touch()
    yaz(dosyalar)


def geri_al():
    """Eski dosyalar yerine konamazsa işaret kalır, sonraki açılışta yeniden denenir."""
    with contextlib.suppress(OSError, zipfile.BadZipFile), zipfile.ZipFile(YER / "onceki.zip") as z:
        yaz({ad: z.read(ad) for ad in z.namelist()})
        SURUYOR.unlink()


def acik():
    with socket.socket() as k:
        try:
            k.bind(("127.0.0.1", KAPI))
        except OSError:
            return True
    return False


def baslat(arg):
    # Güvenlik duvarı izni pythonw için değil python.exe için var; telefon ancak öyle bağlanabilir.
    return subprocess.Popen([str(Path(sys.executable).with_name("python.exe")), str(KOK / "restoran/sunucu.py"), *arg],
                            cwd=KOK / "restoran", **GIZLI)


def calisiyor(surec):
    """Yeni sürüm sayfasını veriyor ve ayakta kalıyor mu?"""
    bitis = time.time() + 60
    while surec.poll() is None and time.time() < bitis:
        with contextlib.suppress(OSError, http.client.HTTPException):
            b = http.client.HTTPConnection("127.0.0.1", KAPI, timeout=5)
            b.request("GET", "/")
            if b.getresponse().status == 200:
                time.sleep(2)
                return surec.poll() is None
        time.sleep(.3)
    return False


def pencere_ac(no):
    """Kurulum birkaç saniye sürer; simgeye basan ne beklediğini görsün."""
    with contextlib.suppress(Exception):
        import tkinter
        p = tkinter.Tk()
        p.title("Junior AI Restaurant")
        p.resizable(False, False)
        p.attributes("-topmost", True)
        tkinter.Label(p, text=tr("Installing version {0}.\nThe restaurant will open by itself in a moment.", no), font=("Segoe UI", 12),
                      padx=40, pady=30).pack()
        p.iconphoto(True, tkinter.PhotoImage(file=KOK / "restoran/simge.png"))
        p.eval("tk::PlaceWindow . center")
        p.update()
        return p


def ac(arg):
    """Güncelleme olmasa da, yarıda kalsa da restoran açılır."""
    YER.mkdir(parents=True, exist_ok=True)
    with open(YER / "kilit", "ab") as kilit:
        try:
            msvcrt.locking(kilit.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return  # Öteki açılış güncelleme kuruyor, pencereyi o getirecek.
        if not ADRES or (KOK / ".git").exists() or acik():  # Geliştirilen kopya ve açık duran restoran değişmez.
            baslat(arg)
            return
        durum, yeni, pencere = {**oku(YER / "durum.json"), "zaman": int(time.time()), "hata": ""}, None, None
        try:
            if SURUYOR.exists():  # Geçen güncelleme yarıda kesilmiş.
                geri_al()
            yeni = bak("acilis" in arg)
            if yeni and yeni["no"] == durum.get("olmadi") and time.time() < durum["yeniden"]:
                yeni, durum["hata"] = None, tr("Version {0} did not start on this computer.", yeni["no"])
            if yeni:
                pencere = pencere_ac(yeni["no"])
                kur(yeni)
        except Exception as hata:
            neden = yon("its signature doesn't match") if isinstance(hata, ValueError) else getattr(hata, "strerror", "") or hata
            yeni, durum["hata"] = None, tr("The new version was not installed: {0}.", neden)
            if SURUYOR.exists():
                geri_al()
        surec = baslat(arg)
        if yeni and calisiyor(surec):
            SURUYOR.unlink()
        elif yeni:
            surec.kill()
            surec.wait()
            geri_al()
            durum.update(olmadi=yeni["no"], yeniden=int(time.time()) + 86400, hata=tr("Version {0} did not start on this computer.", yeni["no"]))
            baslat(arg)
        if pencere:
            pencere.destroy()
        (YER / "durum.json").write_text(json.dumps(durum, ensure_ascii=False), encoding="utf-8")
