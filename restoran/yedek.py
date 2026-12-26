"""Sohbetlerin Google Drive kopyaları: günde bir zip ve kullanıcı "Drive" seçtiyse her değişiklik. Hiçbir kopyayı silmez."""
import ctypes
import io
import json
import os
import re
import string
import time
import zipfile
from pathlib import Path

import restoran as r
from dil import SIFRE, tr, yon

ANAHTAR = re.compile(  # Bilinen anahtar biçimleri, "şifre: x" kalıpları, adres içindeki giriş bilgileri ve uzun rastgele diziler.
    r"(?i)bearer\s+\S+|sk-[\w-]{10}|AIza[\w-]{15}|gh[pousr]_|github_pat_|xox[baprs]-|eyJ[A-Za-z0-9_-]{12}|AKIA[A-Z0-9]{12}|\b\d{8,10}:[\w-]{30}"
    rf"|(?:{SIFRE}|secret|token|password|şifre|parola|cookie|passwd|api[_ -]?key|authorization|private[_ -]?key|access[_ -]?key|oturum anahtarı)"
    r"[\"'\s:=：]+[^ ]+|(?:\w+://)[^/\s]+:[^/\s]+@|[?&#](?:key|code|sig|auth|token|k)=|[A-Za-z0-9_+/=-]{48,}")
SAAT = 4  # Her gün 04.00. Restoran o an kapalıysa açılınca alınır.
YENIDEN = 600  # Alınamazsa bu kadar saniye sonra yine dener.
KLASOR = "Junior AI Restaurant Backup"
CANLI = "Junior AI Restaurant/restoran/sohbetler"  # Sonu asıl klasörle aynı: şefin okuma yasağı bu kopyayı da kapsar.
SIFRE_SOZU = re.compile(rf"(?i){SIFRE}|şifre|sifre|parola|password|passwd|\bpwd\b|\bpass\b|\bpin\b|token|secret|anahtar|api[_ -]?key|credential")
DEGER = re.compile(r"\S*\d\S*|\S*[^\w\s.,:;?]\S*")
OZEL_ANAHTAR = re.compile(r"-----BEGIN [^\n]*PRIVATE KEY-----[\s\S]*?(?:-----END [^\n]*PRIVATE KEY-----|\Z)")


def drive_bul():
    """Google Drive uygulamasının klasörü; kullanıcı seçtiyse o. Yoksa None."""
    secilen = r.ayarlar().get("yedek_klasoru")
    if secilen:
        return Path(secilen) if Path(secilen).is_dir() else None
    adaylar = [Path.home() / ad for ad in ("My Drive", "Drive'ım", "Google Drive")]
    for harf in string.ascii_uppercase[3:]:
        kok, ad = harf + ":\\", ctypes.create_unicode_buffer(261)
        if os.path.exists(kok) and ctypes.windll.kernel32.GetVolumeInformationW(kok, ad, 261, None, None, None, None, 0) \
                and ad.value.startswith("Google Drive"):
            adaylar += [Path(kok) / k for k in ("My Drive", "Drive'ım")]
    return next((k for k in adaylar if k.is_dir()), None)


def gizli_degerler():
    """salon.json içindeki giriş değerleri; sohbette geçerlerse aynen aranıp gizlenir."""
    def gez(v):
        if isinstance(v, dict):
            for x in v.values():
                yield from gez(x)
        elif isinstance(v, list):
            for x in v:
                yield from gez(x)
        elif isinstance(v, str) and len(v) >= 16 and not v.startswith("http"):
            yield v
    try:
        return set(gez(json.loads((r.BURASI / "salon.json").read_text(encoding="utf-8"))))
    except (OSError, ValueError):
        return set()


class Gizleyici:
    """Şifre gibi görünen satırları gizler. Şifre sözünden hemen sonra tek başına gelen değer de gizlenir (sonraki mesajda da)."""
    def __init__(self, degerler=()):
        self.degerler, self.bekle, self.sayi = degerler, False, 0
        self.chefs = r.ust_modul("chefs")

    def __call__(self, metin):
        cikan = []
        for satir in OZEL_ANAHTAR.sub("[gizlendi]", metin).split("\n"):
            tek = satir.strip().strip("`*'\"")
            sozlu = bool(SIFRE_SOZU.search(satir))
            gizle = (any(d in satir for d in self.degerler) or ANAHTAR.search(satir) or self.chefs.secret(satir)
                     # "root şifresi Abc123!" gibi: sözün yanında rakam veya işaret içeren bir değer.
                     or sozlu and any(len(k) >= 4 and re.search(r"\d", k) for k in satir.split())
                     or self.bekle and tek and len(tek.split()) == 1 and len(tek) >= 4 and DEGER.fullmatch(tek))
            if tek and not tek.startswith("```"):
                self.bekle = sozlu
            self.sayi += bool(gizle)
            cikan.append("[gizlendi]" if gizle else satir)
        return "\n".join(cikan)


def paketle(sohbetler):
    """Zip baytları, içindeki sohbet sayısı ve okunamayan dosyalar. Fotoğraf girmez: içindeki şifre gizlenemez."""
    tampon, degerler, sayi, bozuk = io.BytesIO(), gizli_degerler(), 0, []
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        for yol in sorted(Path(sohbetler).glob("*.json")):
            try:
                k = json.loads(r.israrla(yol.read_text, "utf-8"))
                gizle, gecmis = Gizleyici(degerler), []
                for kim, metin, *ek in k["gecmis"]:
                    foto = len(ek[0].get("foto", ())) if ek else 0
                    gecmis.append([kim, gizle(metin) + (yon("\n[photos not included in the backup: {0}]", foto) if foto else "")])
                kopya = {"baslik": Gizleyici(degerler)(k.get("baslik") or ""), "klasor": k["klasor"], "gecmis": gecmis,
                         "zaman": k.get("zaman") or yol.stat().st_mtime}
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                bozuk.append(yol.name)
                continue
            z.writestr(f"sohbetler/{yol.name}", json.dumps(kopya, ensure_ascii=False, indent=1))
            sayi += 1
        z.writestr(yon("README.txt"), yon("Chat backup of Junior AI Restaurant. To open it, extract the zip to a separate folder; every chat is a JSON file.\n"
                                          "Lines that look like passwords were hidden. Photos, plans, sign-in keys and settings are not in the backup.\n"))
    return tampon.getvalue(), sayi, bozuk


def al(sohbetler, drive):
    """Yedeği yazar, geri okuyup doğrular. (dosya, sohbet sayısı, okunamayanlar)"""
    veri, sayi, bozuk = paketle(sohbetler)
    if not sayi:
        raise OSError(tr("No chat could be read") if bozuk else tr("There is no chat to back up"))
    yer = Path(drive) / yon(KLASOR)
    yer.mkdir(exist_ok=True)
    hedef = yer / (yon("restaurant-chats") + time.strftime("-%Y-%m-%d-%H%M%S.zip"))
    gecici = hedef.with_suffix(".tmp")
    gecici.write_bytes(veri)
    if gecici.read_bytes() != veri:
        raise OSError(yon("The backup was different when it was read back"))
    r.israrla(os.rename, gecici, hedef)  # Aynı adda dosya varsa üstüne yazmaz, hata verir.
    return hedef, sayi, bozuk


def son_vakit(simdi):
    """Yedeğin alınmış olması gereken en son an."""
    t = time.localtime(simdi)
    bugun = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, SAAT, 0, 0, 0, 0, -1))
    return bugun if bugun <= simdi else time.mktime((t.tm_year, t.tm_mon, t.tm_mday - 1, SAAT, 0, 0, 0, 0, -1))


class Yedekci:
    def __init__(self, sohbetler, kilit, geldi=lambda no, sohbet, zaman: None):
        """geldi: Drive'da olup bu bilgisayarda olmayan sohbeti restorana ekler."""
        self.sohbetler, self.kilit, self.geldi, self.hata, self.deneme = sohbetler, kilit, geldi, "", 0
        self.giden, self.esit, self.yer = {}, 0, None

    def bak(self, simdi=None):
        """Kullanıcının seçtiği yere göre çalışır: "disk" ise Drive'a hiçbir şey yazmaz, "drive" ise günlük zip'e ek olarak eşitler."""
        self.yer = r.ayarlar().get("sohbet_yeri")
        if self.yer == "disk":
            self.hata = ""
            return
        self.gunluk(simdi)
        if self.yer == "drive":
            try:
                if not (drive := drive_bul()):
                    raise OSError(tr("The Google Drive folder was not found"))
                if okunamayan := self.esitle(Path(drive) / CANLI):
                    raise OSError(tr("Chats that could not be read from Drive: {0}", okunamayan))
                self.esit = simdi or time.time()
            except Exception as hata:
                self.hata = str(hata) or type(hata).__name__

    def esitle(self, uzak):
        """Değişen dosyaları Drive'a yazar, Drive'da olup burada olmayan sohbetleri getirir. Drive'daki daha yeniyse dokunmaz."""
        uzak.mkdir(parents=True, exist_ok=True)
        for yol in [*self.sohbetler.glob("*.json"), *self.sohbetler.glob("*/*.jpg")]:
            hedef, an = uzak / yol.relative_to(self.sohbetler), yol.stat().st_mtime
            if self.giden.get(hedef) == an:
                continue
            # Bir kez eşitlenen sohbette zamana bakılmaz: öteki bilgisayarın saati ileri olabilir. .01: Drive zamanı yuvarlayabilir.
            if hedef in self.giden or not hedef.exists() or an - hedef.stat().st_mtime > .01:
                hedef.parent.mkdir(exist_ok=True)
                gecici = hedef.with_suffix(".yeni")
                gecici.write_bytes(r.israrla(yol.read_bytes))
                os.utime(gecici, (an, an))
                r.israrla(os.replace, gecici, hedef)
            self.giden[hedef] = an
        okunamayan = 0
        for yol in uzak.glob("*.json"):
            burada = self.sohbetler / yol.name
            if burada.exists() or not re.fullmatch(r"[\w-]{1,64}", yol.stem):
                continue
            try:
                sohbet, zaman = json.loads(r.israrla(yol.read_text, "utf-8")), yol.stat().st_mtime
                for foto in (uzak / yol.stem).glob("*.jpg"):
                    (self.sohbetler / yol.stem).mkdir(exist_ok=True)
                    (self.sohbetler / yol.stem / foto.name).write_bytes(foto.read_bytes())
                self.geldi(yol.stem, sohbet, zaman)
            except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
                okunamayan += 1
        return okunamayan

    def gunluk(self, simdi=None):
        """Vakti geldiyse yedek alır. Hata ekranda kalır, süre dolunca yeniden denenir."""
        simdi = simdi or time.time()
        try:
            if r.ayarlar().get("yedek_son", 0) >= son_vakit(simdi):
                self.hata = r.ayarlar().get("yedek_eksik", "")
                return
            if not any(self.sohbetler.glob("*.json")):  # Yeni kurulum: yedeklenecek bir şey yok, sorun da yok.
                self.hata = ""
                return
            drive = drive_bul()
            if not drive:
                self.hata = tr("The Google Drive folder was not found")
                return
            if simdi - self.deneme < YENIDEN:
                return
            self.deneme = simdi
            _, _, bozuk = al(self.sohbetler, drive)
            self.hata = tr("Chats that could not be read and are not in the backup: {0}", len(bozuk)) if bozuk else ""
            with self.kilit:
                r.ayar_koy(yedek_son=simdi, yedek_eksik=self.hata)
        except Exception as hata:  # Yedek ne yüzden alınamazsa alınamasın ekranda görünsün, döngü sürsün.
            self.hata = str(hata) or type(hata).__name__

    def izle(self):
        while True:
            self.bak()
            time.sleep(30)

    def goster(self):
        return {"son": self.esit if self.yer == "drive" else r.ayarlar().get("yedek_son", 0), "hata": self.hata, "yer": self.yer}
