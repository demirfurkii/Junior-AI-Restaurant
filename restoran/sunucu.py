"""Salon penceresinin arkası. Bu bilgisayarı, izin verilirse Tailscale hattını ve Funnel ile interneti dinler."""
import base64
import contextlib
import ctypes
import gzip
import hashlib
import hmac
import html
import ipaddress
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote

import bildirim
import dil
import guncelle
import karekod
import kota
import restoran as r
import salon as s
import yedek
from dil import tr, yon

KAPI, DIS_KAPI = 8765, 8766
TAILSCALE_EXE = Path(os.environ.get("ProgramFiles", "")) / "Tailscale/tailscale.exe"
KAPI_SURESI = 600  # Yeni cihaz bu kadar saniye içinde girmeli; ekrandaki karekod da bu kadar yaşar.
SIMGE_SURESI = 86400
BEKLEMELER = 0, 5, 30  # Bildirim gitmezse yeniden dene: bilgisayar yeni açılmış, internet daha gelmemiş olabilir.
MODEL_ARASI = 6 * 3600  # Google ve GPT'nin model listesine bu kadar saniyede bir yeniden bakılır.
BAKMA = 8  # Sayfa ekrandaki sohbeti en geç 3 saniyede bir sorar; bu süre sormazsa kimse bakmıyordur.
SOHBETLER = r.BURASI / "sohbetler"
ISLER = r.BURASI / "isler"  # Klasör seçilmemiş sohbetlerin çalışma yeri.
ANAHTARLAR = r.BURASI / "salon.json"
SAYFA, SW = r.BURASI / "arayuz.html", r.BURASI / "sw.js"
EN_KISA_SIFRE = 12
KURUCU = r.BURASI.parent / "Install.cmd"
YALNIZ_PC = {"ad", "sifre", "yeni_cihaz", "dis", "klasor", "telefon", "telefon_kes", "karekod", "kur", "acilis", "yedek_yeri"}
EN_COK_SIRA = 10
EN_COK_FOTO, EN_BUYUK_FOTO = 6, 3_000_000  # Sayfa fotoğrafı göndermeden önce küçültüp JPEG yapar.
GOVDE = {"gonder": 25_000_000}  # Ötekiler için sınır 200 bin.
PROFIL = Path(os.environ.get("LOCALAPPDATA", "")) / "Junior-AI-Restaurant" / "pencere"
ACILIS = r"Software\Microsoft\Windows\CurrentVersion\Run", "Junior AI Restaurant"


AC_SURESI, CALISMA_SURESI = 6 * 3600, 20
# Ekibin yaptığı sayfanın açabileceği dosyalar. Kaynak kod, veritabanı ve ayar dosyaları bilerek yok.
AC_TURU = {"html": "text/html; charset=utf-8", "htm": "text/html; charset=utf-8", "js": "text/javascript; charset=utf-8",
           "mjs": "text/javascript; charset=utf-8", "css": "text/css; charset=utf-8", "json": "application/json; charset=utf-8",
           "txt": "text/plain; charset=utf-8", "csv": "text/csv; charset=utf-8", "svg": "image/svg+xml", "png": "image/png",
           "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp", "ico": "image/x-icon", "mp3": "audio/mpeg",
           "wav": "audio/wav", "ogg": "audio/ogg", "m4a": "audio/mp4", "mp4": "video/mp4", "webm": "video/webm", "woff": "font/woff",
           "woff2": "font/woff2", "ttf": "font/ttf", "wasm": "application/wasm", "glb": "model/gltf-binary", "gltf": "model/gltf+json"}
AC_CDN = ("https://cdn.jsdelivr.net https://unpkg.com https://cdnjs.cloudflare.com https://cdn.tailwindcss.com "
          "https://fonts.googleapis.com https://fonts.gstatic.com")
# Kapalı çerçevede tarayıcı kaydı yasaktır; rekor saklayan oyun bu yüzden çökmesin diye kayıt sayfa kapanana dek bellekte durur.
AC_KAYIT = b"""<script>for(const a of['localStorage','sessionStorage'])try{window[a]}catch{const d={},k={getItem:x=>x in d?d[x]:null,
setItem:(x,v)=>{d[x]=String(v)},removeItem:x=>{delete d[x]},clear:()=>{for(const x in d)delete d[x]},key:n=>Object.keys(d)[n]??null};
Object.defineProperty(window,a,{value:new Proxy(d,{get:(_,x)=>x==='length'?Object.keys(d).length:k[x]||d[x],set:(_,x,v)=>{d[x]=String(v);return true}})})}</script>"""


class Red(Exception):
    """Kullanıcıya gösterilecek geçersiz istek."""


def foto_coz(metin):
    veri = base64.b64decode(metin, validate=True) if isinstance(metin, str) else b""
    if not veri.startswith(b"\xff\xd8\xff") or len(veri) > EN_BUYUK_FOTO:
        raise Red(tr("The photo could not be read or is too large."))
    return veri


class Mutfak:
    def __init__(self):
        self.kilit = threading.RLock()
        # Ekran kartı tek kişilik. GPT ile Antigravity aynı danışma kilidini kullanır; sırayla girmezlerse biri hata verir.
        danisma = threading.Lock()
        self.sira = {"yerel": threading.Lock(), "danisman": danisma, "usta": danisma, "claude": threading.BoundedSemaphore(2)}
        self.is_sirasi = threading.Lock()
        self.durum, self.bas, self.dur, self.sohbet, self.secilen = {}, {}, set(), {}, set()
        self.bakan, self.yarim, self.haber = {}, [], lambda no, durum: None
        SOHBETLER.mkdir(exist_ok=True)
        for yol in SOHBETLER.glob("*.json"):
            with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
                k = json.loads(yol.read_text(encoding="utf-8"))
                c = {"baslik": k.get("baslik") or self.baslik(k["gecmis"][0][1]), "plan": k.get("plan"),
                     "klasor": k["klasor"], "gecmis": k["gecmis"], "zaman": k.get("zaman") or yol.stat().st_mtime,
                     "suren": k.get("suren"), "geri": k.get("geri") or {}, "arsiv": k.get("arsiv") is True,
                     "sira": k.get("sira") or []}
                if c["suren"]:
                    with contextlib.suppress(OSError):
                        s.yarim_dosya(c["suren"])
                    tur = self.turu_kapat(c)
                    c["gecmis"].append(["Mutfak", tr("The restaurant was closed while work was going on, the round stopped halfway."), *([{"geri": tur}] if tur else [])])
                    self.yarim.append(yol.stem)
                self.sohbet[yol.stem] = c

    @staticmethod
    def baslik(metin):
        tek = " ".join(s.ANMA.sub("", metin).split()).strip(" ,") or metin.strip()
        return tek[:48] + ("…" if len(tek) > 48 else "")

    @staticmethod
    def turu_kapat(c):
        """Biten veya yarıda kalan turun kalan işlerini yeniden onaya sunar, değişen dosyalarını geri alınabilir yapar."""
        plan, c["suren"] = c["suren"], None
        if plan["isler"]:
            c["plan"] = {"no": secrets.token_hex(8), **{k: plan[k] for k in ("sef", "kontrol", "arastirma", "isler") if k in plan}, "kalan": True}
        if not plan.get("degisen"):
            return None
        c["geri"][plan["no"]] = {k: plan[k] for k in ("klasor", "yedek", "degisen")}
        while len(c["geri"]) > 10:
            c["geri"].pop(next(iter(c["geri"])))
        return plan["no"]

    @staticmethod
    def sade(metin):
        """Aramada büyük küçük harf ve ı/i ayrımı olmasın; uzunluk aynı kalır."""
        return metin.replace("İ", "i").replace("I", "i").lower().replace("ı", "i")

    def ara(self, soz):
        """Mesajların içinde arar; her sohbetten en yeni eşleşme."""
        soz, bulunan = self.sade(" ".join(soz.split())), []
        if len(soz) < 3:
            return bulunan
        with self.kilit:
            sohbetler = [(no, list(c["gecmis"])) for no, c in self.sohbet.items()]
        for no, gecmis in sohbetler:
            for n in range(len(gecmis) - 1, -1, -1):
                if (yer := self.sade(gecmis[n][1]).find(soz)) >= 0:
                    parca = " ".join(gecmis[n][1][max(0, yer - 25):yer + 70].split())
                    bulunan.append({"no": no, "sira": n, "parca": ("…" if yer > 25 else "") + parca})
                    break
        return bulunan

    def bul(self, no):
        if no not in self.sohbet:
            raise Red(tr("Chat not found."))
        return self.sohbet[no]

    def bos(self, no):
        c = self.bul(no)
        if no in self.durum:
            raise Red(tr("Work is in progress in this chat."))
        return c

    def kaydet(self, no):
        r.yaz(SOHBETLER / f"{no}.json", self.sohbet[no])

    def al(self, no, k, zaman):
        """Drive'dan gelen sohbet. Bekleyen plan, sıra ve geri alma öteki bilgisayarın dosyalarına bağlıdır, onlar gelmez."""
        gecmis = [[str(m[0]), str(m[1]), *(e for e in m[2:3] if isinstance(e, dict))] for m in k["gecmis"]]
        c = {"baslik": str(k.get("baslik") or self.baslik(gecmis[0][1])), "plan": None, "gecmis": gecmis, "zaman": float(k.get("zaman") or zaman),
             "klasor": k["klasor"] if Path(k["klasor"]).is_dir() else str(ISLER / no), "suren": None, "geri": {},
             "arsiv": k.get("arsiv") is True, "sira": []}
        with self.kilit:
            if no not in self.sohbet:
                self.sohbet[no] = c
                self.kaydet(no)
                os.utime(SOHBETLER / f"{no}.json", (zaman, zaman))  # Değişmeden Drive'dakinin üstüne yazılmasın.

    def soyle(self, no, kim, metin, **ek):
        """ek: foto=[dosya adları], oku={okutulan sohbet}, geri=tur numarası, ton="iyi" veya "kotu" (ekrandaki rengi)."""
        with self.kilit:
            c = self.sohbet[no]
            c["gecmis"].append([kim, metin, ek] if ek else [kim, metin])
            c["zaman"] = time.time()
            self.kaydet(no)

    def arkada(self, no, durum, is_):
        """is_ sonucu kısaca döndürürse telefona o haber gider. Sorunsuz biterse sıradaki mesaja geçer."""
        self.durum[no], self.bas[no] = durum, time.time()

        def kos():
            sonuc = None
            try:
                try:
                    sonuc = is_()
                except r.Durdu:
                    self.soyle(no, "Mutfak", tr("Stopped."))
                except Exception as hata:  # Arka plandaki hata kaybolmasın, sohbette görünsün.
                    sonuc = "Something went wrong"
                    self.soyle(no, "Mutfak", tr("Problem: {0}", hata), ton="kotu")
                if sonuc:
                    self.haber(no, sonuc)
            finally:
                with self.kilit:  # Araya yeni mesaj girip sıradakinin önüne geçmesin.
                    surer = no not in self.dur and sonuc not in ("Something went wrong", "Stopped halfway")
                    self.durum.pop(no, None)
                    self.dur.discard(no)
                    if surer:
                        self.siradaki(no)
        threading.Thread(target=kos, daemon=True).start()

    def siradaki(self, no):
        """Bekleyen ilk mesajı başlatır. Durdurma, hata veya yeniden açılıştan sonra kendiliğinden çağrılmaz; kullanıcı gönderir."""
        with self.kilit:
            c = self.bos(no)
            if c.get("sira"):
                mesaj = c["sira"].pop(0)
                try:
                    self.baslat(no, mesaj)
                except Exception as hata:
                    self.soyle(no, "Mutfak", tr("Problem: the next message could not be sent: {0}", hata), ton="kotu")

    @contextlib.contextmanager
    def sirada(self, no, tur):
        """Sırasını bekler; beklerken de durdurulabilir."""
        while True:
            if no in self.dur:
                raise r.Durdu(tr("Stopped."))
            if self.sira[tur].acquire(timeout=0.5):
                break
        try:
            yield
        finally:
            self.sira[tur].release()

    @contextlib.contextmanager
    def sefte(self, no, sef):
        tur = s.EKIP[sef][1]
        with self.sirada(no, tur):
            if tur == "yerel":
                s.ollama_hazirla()
            yield

    def yedek_sef(self, sef, foto=False, oku=False):
        """Ayarlar'da seçilen yedek; aynı hakkı kullanıyorsa veya bu işi göremeyecekse None."""
        ad = r.ayarlar().get("yedek_sef")
        if ad not in s.uyeler(r.ayarlar()):
            return None
        tur = s.EKIP[ad][1]
        return None if s.grup(ad) == s.grup(sef) or foto and tur != "claude" or oku and tur not in s.OKUR else ad

    def sefle(self, no, sef, is_, **kosul):
        """is_(şef) sonucunu (çalışan şef, sonuç) döndürür; şefin hakkı bittiyse yedek şefle yineler."""
        try:
            with self.sefte(no, sef):
                return sef, is_(sef)
        except r.KotaBitti:
            yeni = self.yedek_sef(sef, **kosul)
            if not yeni:
                raise
        self.soyle(no, "Mutfak", tr("{0} is out of quota, backup chef {1} took over.", s.EKIP[sef][0], s.EKIP[yeni][0]) + s.gider(yeni))
        self.durum[no] = tr("{0} is working", s.EKIP[yeni][0])
        with self.sefte(no, yeni):
            return yeni, is_(yeni)

    def ayar(self, no):
        return {**r.ayarlar(), "dur": lambda: no in self.dur}

    def gonder(self, no, metin, kip, sef, foto=(), klasor=None, oku=None, roller=None):
        """roller: {aşama: üye}, baş şefin yapmayacağı aşamalar. Yalnızca İş yap kipinde geçer."""
        metin = metin.strip()
        soz = s.ANMA.sub("", metin).strip(" \n\t,;:")
        if not isinstance(foto, (list, tuple)) or len(foto) > EN_COK_FOTO:
            raise Red(tr("A message can have at most {0} photos.", EN_COK_FOTO))
        if not soz and not foto or len(metin) > r.EN_FAZLA_KARAKTER:
            raise Red(tr("The message is empty or too long."))
        if sef not in s.EKIP or kip not in ("sohbet", "is"):
            raise Red(yon("Invalid choice."))
        if not isinstance(roller or {}, dict) or set(roller or {}) - set(s.ASAMALAR):
            raise Red(yon("Invalid stage."))
        roller = {a: str(ad) for a, ad in (roller or {}).items() if ad} if kip == "is" else {}
        for a, ad in roller.items():
            if ad not in s.uyeler(r.ayarlar()):
                raise Red(tr("The member you picked for {0} is off or not installed. Pick another one under Stages.", tr(s.ASAMALAR[a])))
            if a == "arastirma" and s.EKIP[ad][1] == "yerel":
                raise Red(tr("A local member can't look at the web. Pick another one for research."))
        resimler = [foto_coz(f) for f in foto]
        istek = metin if soz else yon("{0} Look at this photo.", metin).strip()  # "@gemma" ve fotoğraf: Gemma'ya gitsin, şefe değil.
        hedef = s.dagit(istek, s.uyeler(r.ayarlar()))
        devir = not hedef
        hedef = hedef or [(sef, istek)]
        # Yalnızca yerel modele gösterilen fotoğrafı Claude sonradan da açamasın.
        uzanti = ".yerel.jpg" if kip == "sohbet" and all(s.EKIP[a][1] == "yerel" for a, _ in hedef) else ".jpg"
        with self.kilit:
            sohbet, ek = None, {}
            if oku is not None:  # Seçilen sohbetten yalnızca okunur; adı ve mesajları kopyalanıp isteme girer.
                if oku == no:
                    raise Red(tr("This chat is already being read, pick another one."))
                sohbet = self.bul(oku)["baslik"], list(self.bul(oku)["gecmis"])
                okuyan = [roller.get("plan", sef)] if kip == "is" else [a for a, _ in hedef]
                okur = [s.EKIP[a] for a in okuyan if s.EKIP[a][1] in s.OKUR]
                if not okur:
                    raise Red(tr("{0} can't read other chats. Ask Claude or a local model.", ", ".join(s.EKIP[a][0] for a in okuyan)))
                ek["oku"] = {"ad": sohbet[0], "kime": ", ".join(g for g, _, _ in okur), "disari": any(t != "yerel" for _, t, _ in okur)}
            if no is None:
                if klasor is not None:
                    self.izinli(klasor)
                no = time.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(2)
                self.sohbet[no] = {"baslik": self.baslik(soz or tr("Photo")), "klasor": klasor or str(ISLER / no),
                                   "gecmis": [], "plan": None, "zaman": 0, "suren": None, "geri": {}}
            c = self.bul(no)
            if len(c.setdefault("sira", [])) >= EN_COK_SIRA:
                raise Red(tr("At most {0} messages can wait in line.", EN_COK_SIRA))
            c["arsiv"] = False  # Yazılan sohbet listeye geri döner.
            yer, adlar = SOHBETLER / no, []
            for veri in resimler:
                yer.mkdir(exist_ok=True)
                adlar.append(secrets.token_hex(8) + uzanti)
                (yer / adlar[-1]).write_bytes(veri)
            if adlar:
                ek["foto"] = adlar
            mesaj = {"id": secrets.token_hex(4), "metin": metin, "istek": istek, "kip": kip, "sef": sef, "hedef": hedef, "devir": devir,
                     "ek": ek, "oku": oku, "roller": roller}
            if no in self.durum:
                c["sira"].append(mesaj)
                self.kaydet(no)
            else:
                self.baslat(no, mesaj)
        return no

    def baslat(self, no, mesaj):
        c, sef, istek, hedef, yer = self.sohbet[no], mesaj["sef"], mesaj["istek"], mesaj["hedef"], SOHBETLER / no
        okunan = self.bul(mesaj["oku"]) if mesaj["oku"] is not None else None
        sohbet = (okunan["baslik"], list(okunan["gecmis"])) if okunan else None
        gecmis, ayar, fotolar = list(c["gecmis"]), self.ayar(no), [yer / a for a in mesaj["ek"].get("foto", ())]
        foto_yeri = yer if yer.is_dir() else None
        self.soyle(no, "Sen", mesaj["metin"], **mesaj["ek"])
        if mesaj["kip"] == "is":
            bekleyen, c["plan"], roller = c["plan"], None, mesaj.get("roller") or {}
            ilk = tr("{0} is researching", s.EKIP[roller['arastirma']][0]) if "arastirma" in roller else tr("{0} is splitting the job", s.EKIP[roller.get('plan', sef)][0])
            self.arkada(no, ilk, lambda: self.planla(no, sef, istek, gecmis, ayar, fotolar, foto_yeri, bekleyen, sohbet, roller))
        else:
            self.arkada(no, tr("Thinking: {0}", ", ".join(s.EKIP[a][0] for a, _ in hedef)),
                        lambda: self.konus(no, sef, hedef, gecmis, ayar, fotolar, foto_yeri, sohbet, mesaj.get("devir", False)))

    def sira_sil(self, no, id_):
        with self.kilit:
            c = self.bul(no)
            c["sira"] = [x for x in c.get("sira", []) if x["id"] != id_]
            self.kaydet(no)

    def planla(self, no, sef, metin, gecmis, ayar, fotolar, foto_yeri, bekleyen, sohbet, roller):
        """Araştırma, plan ve promptlar. roller'de olmayan aşama baş şefindir; aynı üyede kalan plan ve promptlar tek seferde yazılır."""
        c, arastiran = self.sohbet[no], roller.get("arastirma")
        planci, yazar, plan_foto = roller.get("plan", sef), roller.get("prompt", sef), fotolar
        notu = (bekleyen or {}).get("arastirma") if arastiran and not fotolar else None
        try:
            Path(c["klasor"]).mkdir(parents=True, exist_ok=True)
            if notu:  # Kullanıcı eldeki planı düzelttiriyor; aynı araştırma ikinci kez hak harcamasın.
                self.soyle(no, "Mutfak", tr("The research note ({0}) is still here, no new research was done.", notu[0]))
                self.durum[no] = tr("{0} is splitting the job", s.EKIP[planci][0])
            elif arastiran:
                gorur = [a for a in (arastiran, planci) if s.EKIP[a][1] == "claude"]
                if fotolar and not gorur:
                    raise r.Bekle(tr("{0} can't see photos while splitting a job. Describe the photo in words.", s.EKIP[planci][0]))
                kim, cevap = self.sefle(no, arastiran, lambda kim: s.arastir(
                    kim, planci, metin, gecmis, c["klasor"], ayar, fotolar, foto_yeri), foto=bool(fotolar) and arastiran in gorur)
                notu = [s.EKIP[kim][0], cevap]
                self.soyle(no, notu[0], f"**{tr('Research')}**\n\n{cevap}")
                self.durum[no] = tr("{0} is splitting the job", s.EKIP[planci][0])
                plan_foto = fotolar if planci in gorur else ()  # Fotoğrafı araştıran gördü, notunda anlattı.
            kim, (ozet, isler) = self.sefle(no, planci, lambda kim: s.planla(
                kim, metin, gecmis, c["klasor"], ayar, plan_foto, foto_yeri, bekleyen, sohbet, kim if planci == sef else sef,
                yazar if yazar != planci else None, notu), foto=bool(plan_foto), oku=bool(sohbet))
        except Exception:
            c["plan"] = bekleyen  # Şef cevap veremedi diye eldeki plan kaybolmasın.
            raise
        sef, yazar = kim if planci == sef else sef, yazar if yazar != planci else None  # Hakkı biten baş şefin yerine geçen sürdürür.
        plan = {"no": secrets.token_hex(8), "sef": sef, "isler": isler, "kontrol": roller.get("kontrol", ""), **({"arastirma": notu} if notu else {})}
        satir = [f"{n}. **{s.EKIP[i['kime']][0]}** → `{i['dosya']}` ({tr('will change') if i['var'] else tr('new file')}): {i['kisa']}"
                 for n, i in enumerate(isler, 1)]
        with self.kilit:
            if not (isler and yazar):  # Şef yalnızca soru sorduysa eldeki plan yerinde kalsın.
                c["plan"] = plan if isler else bekleyen
            self.soyle(no, s.EKIP[kim][0], "\n".join([ozet, *satir]))
        if isler and yazar:
            self.durum[no] = tr("{0} is writing the prompts", s.EKIP[yazar][0])
            try:
                kim, plan["isler"] = self.sefle(no, yazar, lambda yazan: s.prompt_yaz(
                    yazan, s.EKIP[kim][0], isler, metin, gecmis, c["klasor"], ayar, fotolar, foto_yeri, notu))
                plan["sef"] = kim if yazar == sef else sef
                self.soyle(no, "Mutfak", tr("The prompts were written by {0}.", s.EKIP[kim][0]))
            except r.Durdu:
                raise
            except Exception as hata:
                raise r.Bekle(tr("{0} couldn't write the prompts: {1}\nThe plan is still here, but its tasks have only a short description and no "
                                 "tests. You can approve it as it is, or pick another member under Stages and write \"write the prompts\" in Work mode.", s.EKIP[yazar][0], hata)) from hata
            finally:
                with self.kilit:
                    c["plan"] = plan
                    self.kaydet(no)
        return "Plan waiting for your approval" if isler else "The chef has a question"

    def konus(self, no, sef, hedef, gecmis, ayar, fotolar, foto_yeri, sohbet, devir=False):
        """devir: kimsenin adı yazılmadı, soru şefe geldi; hakkı bittiyse yedek şef cevaplayabilir."""
        kalan, sonuc = [s.EKIP[ad][0] for ad, _ in hedef], set()

        def tek(cift):
            ad, istek = cift
            gorunen, tur, _ = s.EKIP[ad]
            def cevapla(kim):
                return s.sor(kim, istek, gecmis, ayar, self.sohbet[no]["klasor"], fotolar, foto_yeri, sohbet, devir or kim == sef).strip()
            try:
                if devir:
                    kim, cevap = self.sefle(no, ad, cevapla, foto=bool(fotolar), oku=bool(sohbet))
                else:
                    with self.sefte(no, ad):
                        kim, cevap = ad, cevapla(ad)
                self.soyle(no, s.EKIP[kim][0], cevap or tr("(empty answer)"))
                sonuc.add("The chef has a question" if (tur == "claude" or ad == sef) and cevap.endswith("?") else "Answer ready")
            except r.Durdu:
                pass
            except Exception as hata:  # Biri cevap veremezse ötekiler sürsün.
                self.soyle(no, "Mutfak", tr("{0} couldn't answer: {1}", gorunen, hata), ton="kotu")
            finally:
                with self.kilit:
                    kalan.remove(gorunen)
                    if kalan:
                        self.durum[no] = tr("Thinking: {0}", ", ".join(kalan))
        with ThreadPoolExecutor(len(hedef)) as havuz:
            list(havuz.map(tek, hedef))
        if no in self.dur:
            raise r.Durdu
        return "The chef has a question" if "The chef has a question" in sonuc else max(sonuc, default="Something went wrong")

    def bekleyen_plan(self, no, plan_no):
        c = self.bos(no)
        if not c["plan"] or c["plan"]["no"] != plan_no:
            raise Red(tr("This plan is no longer valid."))
        return c, c["plan"]

    def gorev_ver(self, no, plan_no, sira, kime):
        """Onay bekleyen plandaki bir görevi, sira None ise hepsini, "kontrol" ise son kontrolü başka üyeye verir."""
        with self.kilit:
            _, plan = self.bekleyen_plan(no, plan_no)
            if kime not in s.uyeler(r.ayarlar()) and (sira, kime) != ("kontrol", ""):  # Boşsa son kontrol baş şefindir.
                raise Red(tr("This member is off or not installed."))
            if sira == "kontrol":
                plan["kontrol"] = kime
                return self.kaydet(no)
            if sira is not None and (type(sira) is not int or not 0 <= sira < len(plan["isler"])):
                raise Red(yon("Task not found."))
            for i in plan["isler"] if sira is None else [plan["isler"][sira]]:
                i.update(kime=kime, secildi=True)
            self.kaydet(no)

    def onayla(self, no, plan_no, sef=None, kimler=None):
        """kimler: kullanıcının ekranında yazan üyeler; başka cihazda değiştiyse görmediği dağılımı onaylamış olmasın."""
        with self.kilit:
            c, plan = self.bekleyen_plan(no, plan_no)
            if kimler is not None and kimler != [i["kime"] for i in plan["isler"]]:
                raise Red(tr("The members who will do the tasks have changed. Take a look and approve again."))
            if not self.is_sirasi.acquire(False):
                raise Red(tr("The kitchen is busy with another job. Approve when it's done."))
            c["plan"], c["suren"] = None, plan
            if sef in s.uyeler(r.ayarlar()) and s.EKIP[sef][1] != "claude" and sef != plan["sef"]:
                # Kullanıcı şefi değiştirdi (çoğunlukla Claude kotası bittiği için): planı yeni şef sürdürür.
                plan["sef"] = sef
                if s.EKIP[sef][1] in s.DISARI:
                    for i in plan["isler"]:
                        i["kime"] = sef if s.EKIP[i["kime"]][1] == "claude" and not i.get("secildi") else i["kime"]
                self.soyle(no, "Mutfak", tr("{0} took over the plan.", s.EKIP[sef][0]))
            self.kaydet(no)
            self.arkada(no, tr("The kitchen is working"), lambda: self.pisir(no, plan))

    def pisir(self, no, plan):
        c, ayar, kayit = self.sohbet[no], self.ayar(no), []
        klasor, gecmis = c["klasor"], list(c["gecmis"])
        yedek = self.yedek_sef(plan["sef"])
        yerel = any(s.EKIP[ad][1] == "yerel" for ad in [i["kime"] for i in plan["isler"]] + [yedek] * bool(yedek))

        def bildir(metin, **ek):
            kayit.append(metin)
            self.soyle(no, "Mutfak", metin, **ek)
        bitti = False
        try:
            with self.sirada(no, "yerel") if yerel else contextlib.nullcontext():
                if yerel:
                    s.ollama_hazirla()
                with contextlib.redirect_stdout(s.Satirlar(lambda m: self.durum.__setitem__(no, m))):
                    bitti = s.isleri_yap(plan, klasor, ayar, bildir, ayar["dur"], yedek)
        except Exception as hata:  # Ne olursa olsun tur kapansın, yazılanlar geri alınabilsin.
            bildir(tr("Stopped.")) if isinstance(hata, r.Durdu) else bildir(tr("Problem: {0}", hata), ton="kotu")
        finally:
            with self.kilit:
                tur = self.turu_kapat(c)
                self.kaydet(no)
            self.is_sirasi.release()
        if tur:
            metin = tr("Order up! Files written: {0}.", len(plan["degisen"])) if bitti else tr("The round stopped halfway. Files written: {0}.", len(plan["degisen"]))
            self.soyle(no, "Mutfak", metin, geri=tur, **({"ton": "iyi"} if bitti else {}))
        if no in self.dur:
            return
        son = plan.get("kontrol") if plan.get("kontrol") in s.uyeler(ayar) else plan["sef"]
        self.durum[no] = tr("{0} is checking the result", s.EKIP[son][0])
        try:
            sef, (rapor, yeni) = self.sefle(no, son, lambda sef: s.raporla({**plan, "sef": sef}, "\n".join(kayit), gecmis, klasor, ayar))
            with self.kilit:
                self.soyle(no, s.EKIP[sef][0], rapor)
                if yeni and c["plan"]:  # Rapor yazılırken plandan vazgeçilmiş olabilir.
                    c["plan"]["isler"][0].update(yeni)
                    c["plan"]["no"] = secrets.token_hex(8)  # Açık kalan sayfa, göstermediği testi onaylatmasın.
                    self.soyle(no, "Mutfak", tr("The stuck task ({0}) was corrected in the plan. Open it there to see what will run, then press Continue.", c["plan"]["isler"][0]["dosya"]))
        except r.Durdu:
            pass
        except r.Bekle as hata:
            self.soyle(no, "Mutfak", tr("The chef couldn't write the report: {0}", hata), ton="kotu")
        return "Work finished" if bitti else "Stopped halfway"

    def geri_al(self, no, tur):
        with self.kilit:
            c = self.bos(no)
            if tur not in c["geri"]:
                raise Red(tr("This round has already been undone."))
            if not self.is_sirasi.acquire(False):
                raise Red(tr("The kitchen is busy. Undo when it's done."))
            try:
                dosyalar = list(c["geri"][tur]["degisen"])
                atlanan = s.geri_al(c["geri"][tur])
            except (OSError, ValueError) as hata:
                raise Red(tr("Could not undo: {0}", hata)) from hata
            finally:
                self.is_sirasi.release()
            del c["geri"][tur]
            alinan = [d for d in dosyalar if d not in atlanan]
            self.soyle(no, "Mutfak", (tr("Undone: {0}.", ', '.join(alinan)) if alinan else tr("No file was undone."))
                       + (tr(" Left alone because they changed afterwards: {0}.", ', '.join(atlanan)) if atlanan else ""))

    @staticmethod
    def acilirler(c):
        """{tur: [dosyalar]}. Diskte yalnızca son hal var; aynı dosyanın düğmesi eski turlarda çıkmasın."""
        gorulen, sonuc = set(), {}
        for no, tur in reversed(c["geri"].items()):
            sonuc[no] = [d for d in s.acilir(tur) if (tur["klasor"], d) not in gorulen]
            gorulen |= {(tur["klasor"], d) for d in sonuc[no]}
        return sonuc

    def acilan(self, no, dosya):
        """Dosya bu sohbetteki bir turun açılabilir sonucuysa projenin klasörü."""
        with self.kilit:
            for tur in reversed(self.bul(no)["geri"].values()):
                if dosya in s.acilir(tur):
                    return Path(tur["klasor"])
        raise Red(tr("This file no longer exists or was undone."))

    def calistir(self, no, dosya, girdi):
        klasor = self.acilan(no, dosya)
        if not dosya.endswith(".py"):
            raise Red(tr("Only Python programs can be run."))
        if self.is_sirasi.locked():
            raise Red(tr("The kitchen is busy. Run it when it's done."))
        # Alt satır sonu olmadan son input() da okunur; program bitince veya süre dolunca kapanır.
        tamam, cikti = r.testi_calistir([r.proje_pythonu(klasor), str(r.proje_yolu(klasor, dosya))], klasor, CALISMA_SURESI, girdi)
        sure = tr("\nThe test did not finish in {0} seconds.", CALISMA_SURESI)
        return {"tamam": tamam, "cikti": cikti.replace(sure, "").strip(), "sure_doldu": cikti.endswith(sure), "girdi": "EOFError" in cikti}

    def klasorler(self):
        """Telefondan da seçilebilen yerler: bir sohbetin kullandığı veya bilgisayardan seçilmiş klasörler."""
        with self.kilit:
            adlar = {yol: Path(yol).name or yol for yol in self.secilen}
            for c in sorted(self.sohbet.values(), key=lambda c: -c["zaman"]):
                yol = Path(c["klasor"])
                with contextlib.suppress(OSError, StopIteration):  # Boş veya silinmiş klasörü listeleme.
                    next(yol.iterdir())
                    adlar.setdefault(str(yol), c["baslik"] if yol.parent == ISLER else yol.name or str(yol))
            return [{"yol": yol, "ad": ad} for yol, ad in adlar.items()]

    def izinli(self, klasor):
        if klasor not in {k["yol"] for k in self.klasorler()}:
            raise Red(tr("This folder has to be chosen on the computer first."))

    def klasor_koy(self, no, klasor):
        with self.kilit:
            self.izinli(klasor)
            c = self.bos(no)
            if c["plan"]:
                raise Red(tr("The folder can't change while a plan is waiting."))
            c["klasor"] = klasor
            self.kaydet(no)

    def goster(self, no, n, plan_no):
        with self.kilit:
            liste = [{"no": k, "baslik": c["baslik"], "zaman": c["zaman"], "arsiv": bool(c.get("arsiv")), "mesgul": k in self.durum, "plan": bool(c["plan"])}
                     for k, c in self.sohbet.items()]
            liste.sort(key=lambda c: -c["zaman"])
            if no not in self.sohbet:
                return {"liste": liste, "sohbet": None}
            c = self.sohbet[no]
            plan = c["plan"]
            return {"liste": liste, "sohbet": {
                "no": no, "baslik": c["baslik"], "klasor": c["klasor"], "toplam": len(c["gecmis"]), "yeni": c["gecmis"][n:],
                "durum": self.durum.get(no), "sure": int(time.time() - self.bas.get(no, 0)) if no in self.durum else 0,
                "sira": [{"id": x["id"], "metin": x["metin"], "kip": x["kip"], "foto": len(x["ek"].get("foto", ()))} for x in c.get("sira", ())],
                "duruyor": no in self.dur, "geri": list(c["geri"]), "acilir": self.acilirler(c),
                # Plan büyük olabilir; telefondaki sayfada zaten varsa yeniden gönderme.
                "plan": {"no": plan["no"], "kimler": [i["kime"] for i in plan["isler"]], "kontrol": plan.get("kontrol", "")}
                if plan and plan["no"] == plan_no else plan}}


class Kapici:
    """Kim girebilir: PC anahtarı ve eşleşmiş telefon anahtarı ayrıdır."""

    def __init__(self):
        self.yol = ANAHTARLAR  # Hep okunduğu yere yazılır; biten bir testin arka plan işi gerçek girişi ezmesin.
        with contextlib.suppress(FileNotFoundError, ValueError):  # Kilitli dosyayı yok sanıp şifreyi sıfırlama.
            self.v = json.loads(r.israrla(self.yol.read_text, "utf-8"))
        if not isinstance(getattr(self, "v", None), dict) or not {"pc", "telefon", "acik"} <= set(self.v):
            self.v = {"pc": secrets.token_urlsafe(32), "telefon": secrets.token_urlsafe(32), "acik": False}
            self.sakla()
        k = self.v.get("sifre")
        # 1-3. sürümlerin kurulumu, testlerin herkesin okuyabildiği şifresini burada bırakabiliyordu.
        if k and any(self.ozet(t, k["tuz"]) == k["ozet"] for t in ("deneme sifresi 1", "deneme sifresi 12")):
            del self.v["sifre"]
            self.sakla()
        self.kilit, self.hata, self.bekle, self.kapi_bitis = threading.Lock(), 0, 0, 0
        self.kare, self.simge, self.giren = ("", 0), {}, 0  # Tek seferlik kodlar yalnızca bellekte durur: (kod, bitiş), {kod: bitiş}.

    def sakla(self):
        r.yaz(self.yol, self.v)

    def kim(self, anahtar, yerelden):
        for ad in ("pc", "telefon"):
            if anahtar and hmac.compare_digest(anahtar.encode(), self.v[ad].encode()):
                return ad if ad == "telefon" or yerelden else None
        return None

    @staticmethod
    def ozet(sifre, tuz):
        return hashlib.scrypt(sifre.encode(), salt=bytes.fromhex(tuz), n=2**15, r=8, p=1, maxmem=2**26).hex()

    def sifre_koy(self, sifre):
        if not EN_KISA_SIFRE <= len(sifre) <= 200:
            raise Red(tr("The password needs at least {0} characters.", EN_KISA_SIFRE))
        tuz = secrets.token_hex(16)
        with self.kilit:
            self.v["sifre"] = {"tuz": tuz, "ozet": self.ozet(sifre, tuz)}
            self.hata = self.bekle = 0
        self.telefonlari_kes()  # Eski şifreyle girenler de çıksın.
        self.kapi_bitis = time.time() + KAPI_SURESI

    def sifreyle_gir(self, sifre):
        """Yalnızca bilgisayardan kapı açılmışsa çalışır ve ilk girişte kapanır; şifreyi çalan da giremez."""
        with self.kilit:
            if time.time() > self.kapi_bitis:
                raise Red(tr("New devices can't enter right now. Click \"Allow a new device\" on the computer."))
            kalan = self.bekle - time.time()
            if kalan > 0:
                raise Red(tr("Too many wrong tries. Try again in {0} seconds.", int(kalan) + 1))
            k = self.v.get("sifre")
            if not k:
                raise Red(tr("First set a password on the computer."))
            if len(sifre) > 200 or not hmac.compare_digest(self.ozet(sifre, k["tuz"]), k["ozet"]):
                self.hata += 1
                if self.hata >= 5:
                    self.bekle = time.time() + min(60 * 2 ** (self.hata - 5), 3600)
                raise Red(tr("Wrong password."))
            self.hata = self.kapi_bitis = 0
            return self.v["telefon"]

    def kare_kodu(self):
        """Bilgisayar ekranındaki karekodun kodu; yenisi eskisini geçersiz kılar."""
        self.kare = secrets.token_urlsafe(16), time.time() + KAPI_SURESI
        return self.kare[0]

    def simge_kodu(self):
        """Girmiş telefonun ana ekrana ekleyeceği simge için. iPhone simgeye tarayıcıdaki girişi taşımaz, simge bununla girer."""
        with self.kilit:
            self.simge = dict([(k, b) for k, b in self.simge.items() if b > time.time()][-19:])
            kod = secrets.token_urlsafe(16)
            self.simge[kod] = time.time() + SIMGE_SURESI
            return kod

    def kodla_gir(self, kod):
        """Karekodun ve simgenin kodu şifre istemez, bir kez işe yarar."""
        with self.kilit:
            bitis = self.simge.pop(kod, 0)
            kareden = hmac.compare_digest(kod.encode(), self.kare[0].encode())
            if kareden:
                bitis, self.kare = self.kare[1], ("", 0)
            if time.time() > bitis:
                raise Red(tr("This QR code has been used or has expired, scan a new one."))
            self.giren += kareden
            return self.v["telefon"]

    def telefonlari_kes(self):
        with self.kilit:
            self.kare, self.simge = ("", 0), {}
            self.v["telefon"] = secrets.token_urlsafe(32)
            self.v.pop("aboneler", None)  # Çıkarılan telefona bildirim de gitmesin.
            self.sakla()

    def bildirim_anahtari(self):
        """Telefon yalnızca bununla imzalanan bildirimi kabul eder; ilk kullanımda üretilir."""
        with self.kilit:
            if "bildirim" not in self.v:
                self.v["bildirim"] = bildirim.yeni_anahtar()
                self.sakla()
            return self.v["bildirim"]

    def abone(self, adres, yeni=None):
        """Bildirim alacak telefonu ekler; yeni verilmezse çıkarır."""
        with self.kilit:
            oteki = [a for a in self.v.get("aboneler", []) if a["adres"] != adres]
            self.v["aboneler"] = oteki[-9:] + ([yeni] if yeni else [])
            self.sakla()


TAILSCALE = ipaddress.ip_network("100.64.0.0/10")


def ev_adresi():
    """Tailscale açıksa yalnızca onun şifreli adresi, değilse ev ağındaki adres.

    100.100.100.100 Tailscale'in kendi adresidir. UDP connect paket göndermez, yalnızca yolu seçer.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as k:
        k.connect(("100.100.100.100", 9))
        return k.getsockname()[0]


def ozel_hat(adres):
    return ipaddress.ip_address(adres) in TAILSCALE


class Sunucu(ThreadingHTTPServer):
    daemon_threads = True
    # Windows'ta SO_REUSEADDR aynı kapıyı iki programa açar; ikinci restoran bunu fark etmeli.
    allow_reuse_address = os.name != "nt"

    def __init__(self, adres, kok=None):
        super().__init__(adres, Istek)
        self.kok = kok or f"http://{adres[0]}:{self.server_port}"
        self.yer = threading.BoundedSemaphore(64)  # Yığılan bağlantılar bilgisayarı yormasın.

    def process_request(self, istek, adres):
        if self.yer.acquire(False):
            super().process_request(istek, adres)
        else:
            self.shutdown_request(istek)

    def process_request_thread(self, istek, adres):
        try:
            super().process_request_thread(istek, adres)
        finally:
            self.yer.release()


def tailscale(*arg):
    try:
        s_ = subprocess.run([str(TAILSCALE_EXE), *arg], capture_output=True, encoding="utf-8", errors="replace",
                            timeout=25, **r.GIZLI)
    except OSError as hata:
        raise Red(tr("Tailscale is not installed. You can install it with the \"Install what's missing\" button in Settings.")) from hata
    except subprocess.TimeoutExpired as hata:  # Funnel hesapta kapalıysa Tailscale izin adresini yazıp bekler.
        izin = re.search(r"https://login\.tailscale\.com/[\w/?=&.-]+", f"{hata.stdout} {hata.stderr}")
        raise Red(tr("Tailscale is asking for permission. Open this address, approve, then try again: {0}", izin[0]) if izin
                  else tr("Tailscale did not answer.")) from hata
    if s_.returncode:
        raise Red("Tailscale: " + (s_.stderr or s_.stdout).strip()[:200])
    return s_.stdout


class Restoran:
    def __init__(self, kapi=KAPI):
        self.pc = Sunucu(("127.0.0.1", kapi))  # Kapı doluysa dosyalara dokunmadan burada hata verir.
        s.ekip_yukle()
        self.kapi = self.pc.server_port
        self.mutfak, self.kapici, self.ev, self.net = Mutfak(), Kapici(), None, None
        self.kota, self.yedek = kota.Kota(), yedek.Yedekci(SOHBETLER, self.mutfak.kilit, self.mutfak.al)
        self.pc.restoran = self
        self.acik_yerler = {}  # Tahmin edilemeyen anahtar -> (klasör, bitiş). Yalnızca bellekte durur.
        self.ev_hata, self.ag_kilidi, self.yolda = "", threading.RLock(), []
        self.mutfak.haber = self.haber
        threading.Thread(target=self.pc.serve_forever, daemon=True).start()
        if self.kapici.v["acik"]:
            self.telefon(True)
        if self.kapici.v.get("dis"):
            try:
                self.dis_dinle()
            except OSError as hata:  # Yoksa "restoran zaten açık" sanılıp kapanırdı.
                self.ev_hata = tr("The internet door could not be opened: {0}", hata)
        threading.Thread(target=self.agi_izle, daemon=True).start()
        threading.Thread(target=self.modelleri_izle, daemon=True).start()
        for no in self.mutfak.yarim:
            self.haber(no, "Stopped halfway")

    def agi_izle(self):
        """Tailscale sonradan açılırsa veya adres değişirse telefon kapısını oraya taşır."""
        while True:
            time.sleep(10)
            with contextlib.suppress(OSError), self.ag_kilidi:
                if self.kapici.v["acik"] and (not self.ev or self.ev.server_address[0] != ev_adresi()):
                    self.telefon(True)

    def modelleri_izle(self):
        """Google ve GPT'nin bu hesaba açtığı modeller ekibe kendiliğinden gelir. Servis cevap vermezse eldeki liste kalır."""
        while True:
            for tur in s.ANA:
                with contextlib.suppress(Exception):
                    if not r.ust_modul("chefs").LOCK.locked():
                        liste = s.ek_modeller(tur)
                        with self.mutfak.kilit:
                            s.modelleri_isle(tur, liste)
            time.sleep(MODEL_ARASI)

    def dis_dinle(self):
        """Funnel'dan gelenler ayrı kapıdan girer; böylece hiçbir zaman bilgisayar yetkisi alamazlar."""
        self.net = Sunucu(("127.0.0.1", DIS_KAPI), "https://" + self.kapici.v["dis"])
        self.net.restoran = self
        threading.Thread(target=self.net.serve_forever, daemon=True).start()

    def dis(self, ac):
        with self.ag_kilidi:
            if self.net:  # Önce kendi kapımız kapanır; Tailscale cevap vermese de erişim biter.
                self.net.shutdown()
                self.net.server_close()
                self.net = None
            self.kapici.v["dis"] = ""
            self.kapici.sakla()
            if not ac:
                if TAILSCALE_EXE.exists():
                    tailscale("funnel", "--https=443", "off")
                return
            ad = json.loads(tailscale("status", "--json"))["Self"]["DNSName"].rstrip(".")
            tailscale("funnel", "--bg", f"http://127.0.0.1:{DIS_KAPI}")
            self.kapici.v["dis"] = ad
            self.kapici.sakla()
            self.dis_dinle()

    def telefon(self, ac):
        with self.ag_kilidi:
            self._telefon(ac)

    def _telefon(self, ac):
        if self.ev:
            self.ev.shutdown()
            self.ev.server_close()
            self.ev = None
        self.ev_hata = ""
        if ac:
            try:
                self.ev = Sunucu((ev_adresi(), self.kapi))
                self.ev.restoran = self
                threading.Thread(target=self.ev.serve_forever, daemon=True).start()
            except OSError as hata:
                self.ev_hata = tr("The network could not be opened: {0}", hata)
        self.kapici.v["acik"] = ac
        self.kapici.sakla()

    def telefon_bilgi(self):
        return {"acik": bool(self.ev), "dis": self.net.kok if self.net else "",
                "karekod": max(0, int(self.kapici.kare[1] - time.time())), "giren": self.kapici.giren,
                "kapi": max(0, int(self.kapici.kapi_bitis - time.time())), "sifre": "sifre" in self.kapici.v, "hata": self.ev_hata,
                "ozel": bool(self.ev) and ozel_hat(self.ev.server_address[0]),
                "adres": f"http://{self.ev.server_address[0]}:{self.kapi}" if self.ev else ""}

    def haber(self, no, durum):
        """Sohbet o an bir ekranda açık değilse telefona haber verir. Yalnızca sohbetin adı ve durumu gider."""
        aboneler = self.kapici.v.get("aboneler")
        if not aboneler or any(b[0] == no and time.time() - b[1] < BAKMA for b in list(self.mutfak.bakan.values())):
            return
        durum, ad = tr(durum), self.mutfak.sohbet[no]["baslik"]
        if r.ust_modul("chefs").secret(ad):  # Ad ilk mesajın başıdır; şifre gibi duranı gitmesin.
            ad = tr("A chat")
        yeni = [threading.Thread(target=self.bildir, args=(a, ad, durum, no), daemon=True) for a in aboneler]
        self.yolda = [t for t in self.yolda if t.is_alive()] + yeni
        for is_ in yeni:
            is_.start()

    def bildir(self, abone, ad, durum, no):
        for bekle in BEKLEMELER:
            time.sleep(bekle)
            try:
                if not bildirim.yolla(self.kapici.bildirim_anahtari(), abone, ad, durum, f"{abone['kok']}/?s={no}"):
                    self.kapici.abone(abone["adres"])
                return
            except OSError as hata:
                sorun = hata
        self.mutfak.soyle(no, "Mutfak", tr("The notification could not be sent to the phone: {0}", sorun))

    def bildirim_ac(self, abone):
        """Yeni telefona hemen bir deneme bildirimi yollar; gitmezse kaydetmez, nedenini söyler."""
        if abone in self.kapici.v.get("aboneler", []):
            return
        try:
            gitti = bildirim.yolla(self.kapici.bildirim_anahtari(), abone, r.ayarlar().get("ad") or "Junior AI Restaurant",
                                   tr("Notifications are on"), abone["kok"] + "/")
        except OSError as hata:
            raise Red(tr("The notification could not be sent: {0}", hata)) from hata
        if not gitti:
            raise Red(tr("The phone has dropped its notification subscription. Try again."))
        self.kapici.abone(abone["adres"], abone)

    def yap(self, komut, v, kim, kok=""):
        m = self.mutfak
        if komut == "durum":
            n = v.get("n", 0)
            if not isinstance(n, int) or n < 0:
                raise Red(yon("Invalid request."))
            m.bakan[kim] = (v.get("sohbet"), time.time()) if v.get("bakiyor") else (None, 0)
            ayar, acik = r.ayarlar(), m.sohbet.get(v.get("sohbet"))
            uyeler = {s.hak(a) for a in s.uyeler(ayar)}
            if v.get("bakiyor"):
                self.kota.bak(uyeler, bool(acik and acik["plan"]))
            return {**m.goster(v.get("sohbet"), n, v.get("plan")), "pc": kim == "pc", "ekip": ekip_izi(ayar), "sayfa": sayfa_izi(),
                    "kota": self.kota.goster(uyeler), "yedek": self.yedek.goster(),
                    **({"telefon": self.telefon_bilgi()} if kim == "pc" else {})}
        if komut == "ekip":
            ayar, kurulu, surum = r.ayarlar(), s.kurulu_olanlar(), guncelle.surum()
            return {"ad": ayar.get("ad", ""), "yedek_sef": ayar.get("yedek_sef", ""), "eklentiler": eklentiler(), **({"acilis": acilis()} if kim == "pc" else {}),
                    "kurucu": KURUCU.exists() and (any(a not in kurulu for a in s.EKIP if a not in s.EK) or not TAILSCALE_EXE.exists()),
                    "iz": ekip_izi(ayar), "surum": {**surum, "not": dil.KOD == "tr" and surum.get("not_tr") or surum.get("not", "")}, "diller": [[kod, ad] for kod, (_, ad) in dil.DILLER.items()],
                    "ekip": [{"ad": a, "isim": g, "tur": t, **dict(zip(("iyi", "zayif", "bedel"), s.bilgi(a))), "ana": a not in s.EK,
                              "grup": s.grup(a), "hak": s.hak(a), "seviye": s.seviyeler(a), "efor": ayar["efor"].get(model, ""),
                              "kurulu": a in kurulu, "acik": a in kurulu and a not in ayar["gizli_uyeler"]}
                             for a, (g, t, model) in s.EKIP.items() if a in kurulu or a not in s.EK]}
        if komut == "uye":
            ad, acik = v.get("ad"), v.get("acik") is True
            if ad not in s.EKIP:
                raise Red(yon("Unknown member."))
            if acik and s.EKIP[ad][1] in s.DISARI:  # Aboneliği yoksa nedenini şimdi söylesin.
                try:
                    s.hesap_bak(ad)
                except r.Bekle as hata:
                    raise Red(tr("{0} could not be turned on: {1}", s.EKIP[ad][0], hata)) from hata
            adlar = {a for a in s.EKIP if s.grup(a) == s.grup(ad)} if v.get("grup") is True else {ad}
            with m.kilit:
                gizli = [a for a in r.ayarlar()["gizli_uyeler"] if a not in adlar] + ([] if acik else sorted(adlar))
                if s.kurulu_olanlar() <= set(gizli):
                    raise Red(tr("At least one member has to stay on."))
                r.ayar_koy(gizli_uyeler=gizli)
            return self.yap("ekip", {}, kim)
        if komut == "efor":  # Modelin ne kadar düşüneceği; boşsa modelin kendi varsayılanı.
            ad, seviye = v.get("ad"), v.get("seviye")
            if ad not in s.EKIP or seviye not in ("", *s.seviyeler(ad)):
                raise Red(yon("This member has no such effort level."))
            with m.kilit:
                efor = {k: x for k, x in r.ayarlar()["efor"].items() if k != s.EKIP[ad][2]}
                r.ayar_koy(efor={**efor, s.EKIP[ad][2]: seviye} if seviye else efor)
            return {"iz": ekip_izi(r.ayarlar())}
        if komut == "yedek_sef":
            ad = v.get("ad", "")
            if ad and ad not in s.uyeler(r.ayarlar()):
                raise Red(tr("This member is off or not installed."))
            with m.kilit:
                r.ayar_koy(yedek_sef=ad)
            return {}
        if komut == "bildirim":
            if "kapat" in v:
                self.kapici.abone(v["kapat"])
            elif "abone" in v:
                self.bildirim_ac({**bildirim.abone_oku(v["abone"]), "kok": kok})
            return {"anahtar": bildirim.b64(bildirim.acik_anahtar(self.kapici.bildirim_anahtari()))}
        if komut == "acilis":
            acilis(v.get("acik") is True)
            return self.yap("ekip", {}, kim)
        if komut == "kur":
            os.startfile(KURUCU)
            return {}
        if komut == "eklenti":
            if v.get("ad") not in s.EKLENTILER:
                raise Red(yon("Unknown add-on."))
            with m.kilit:
                r.ayar_koy(eklentiler={**r.ayarlar()["eklentiler"], v["ad"]: v.get("acik") is True})
            return {"eklentiler": eklentiler()}
        if komut == "dil":  # Uygulamanın tek dili vardır: sayfa, mesajlar, bildirimler ve üyelerin cevapları.
            if v.get("kod") not in dil.DILLER:
                raise Red(yon("Invalid choice."))
            with m.kilit:
                r.ayar_koy(dil=v["kod"])
                dil.sec(v["kod"])
            return {}
        if komut == "ad":
            ad = " ".join(str(v.get("ad", "")).split())[:40]
            if not ad:
                raise Red(tr("Write a name."))
            with m.kilit:
                r.ayar_koy(ad=ad)
            return {"ad": ad}
        if komut == "gonder":
            return {"sohbet": m.gonder(v.get("sohbet"), str(v.get("metin", "")), v.get("kip"), v.get("sef"),
                                       v.get("foto") or (), v.get("klasor"), v.get("oku"), v.get("roller"))}
        if komut == "ara":
            return {"bulunan": m.ara(str(v.get("soz", ""))[:200])}
        if komut == "sohbet":  # Adını değiştirir veya arşive kaldırır; hiçbir şey silinmez.
            with m.kilit:
                c = m.bul(v.get("sohbet"))
                if "ad" in v:
                    ad = " ".join(str(v["ad"]).split())[:60]
                    if not ad:
                        raise Red(tr("Write a name for the chat."))
                    c["baslik"] = ad
                if "arsiv" in v:
                    c["arsiv"] = v["arsiv"] is True
                m.kaydet(v["sohbet"])
            return {}
        if komut == "ac":
            dosya, simdi = str(v.get("dosya", "")), time.time()
            yol = r.proje_yolu(m.acilan(v.get("sohbet"), dosya), dosya)
            if yol.suffix.lower() not in (".html", ".htm"):
                raise Red(yon("Only pages can be opened."))
            anahtar = secrets.token_urlsafe(32)
            self.acik_yerler = {k: x for k, x in self.acik_yerler.items() if x[1] > simdi} | {anahtar: (yol.parent, simdi + AC_SURESI)}
            return {"adres": f"/ac/{anahtar}/{quote(yol.name)}"}
        if komut == "calistir":
            return m.calistir(v.get("sohbet"), str(v.get("dosya", "")), str(v.get("girdi", ""))[:5000])
        if komut == "klasorler":
            return {"klasorler": m.klasorler()}
        if komut == "onay":
            m.onayla(v.get("sohbet"), v.get("no"), str(v.get("sef")), v.get("kimler"))
        elif komut == "gorev_ver":
            m.gorev_ver(v.get("sohbet"), v.get("no"), v.get("sira"), str(v.get("kime")))
        elif komut == "vazgec":
            with m.kilit:
                m.bul(v.get("sohbet"))["plan"] = None
                m.kaydet(v["sohbet"])
        elif komut == "dur":
            if v.get("sohbet") in m.durum:
                m.dur.add(v["sohbet"])
        elif komut == "sira_sil":
            m.sira_sil(v.get("sohbet"), v.get("id"))
        elif komut == "sira_gonder":
            m.siradaki(v.get("sohbet"))
        elif komut == "geri":
            m.geri_al(v.get("sohbet"), v.get("tur"))
        elif komut == "klasor":  # Bilgisayarda klasör penceresi açar; seçilen yer listeye girer.
            yol = klasor_sor(str(r.BURASI.parent.parent))
            if yol:
                yol = str(Path(yol))
                m.secilen.add(yol)
            return {"klasor": yol}
        elif komut == "yedek_yeri":
            yol = klasor_sor(str(Path.home()))
            if yol:
                with m.kilit:
                    r.ayar_koy(yedek_klasoru=str(Path(yol)))
                self.yedek.deneme = 0
                self.yedek.bak()
        elif komut == "klasor_koy":
            m.klasor_koy(v.get("sohbet"), v.get("klasor"))
        elif komut == "telefon":
            self.telefon(v.get("acik") is True)
            return self.telefon_bilgi()
        elif komut == "dis":
            self.dis(v.get("acik") is True)
            return self.telefon_bilgi()
        elif komut == "karekod":
            if v.get("kapat"):  # Pencere kapanınca ekrandaki kod da ölür.
                self.kapici.kare = "", 0
                return {}
            adres = self.net.kok if self.net else self.telefon_bilgi()["adres"]
            if not adres:
                raise Red(self.ev_hata or tr("First turn on phone access."))
            kare = karekod.matris(f"{adres}/#k={self.kapici.kare_kodu()}")  # # sonrası sunucuya ve önizlemelere gitmez.
            return {**self.telefon_bilgi(), "kare": kare}
        elif komut == "yeni_cihaz":
            self.kapici.kapi_bitis = time.time() + KAPI_SURESI
            return self.telefon_bilgi()
        elif komut == "sifre":
            self.kapici.sifre_koy(str(v.get("sifre", "")))
        elif komut == "telefon_kes":
            self.kapici.telefonlari_kes()
        else:
            raise Red(yon("Unknown command."))
        return {}


def ekip_izi(ayar):
    """Ekip, açık üyeler veya efor değişince değişir; açık duran öteki ekranlar kendini yeniler."""
    return zlib.crc32(json.dumps([s.EK, ayar["gizli_uyeler"], ayar["efor"]]).encode())


def sayfa_izi():
    """Güncelleme sayfayı veya kullanıcı dili değiştirince değişir; başka ekranda açık kalan eski sayfa kendini yeniler."""
    return f"{SAYFA.stat().st_mtime_ns}{dil.KOD}"


def sayfa_yaz(nonce):
    """Sayfa seçilen dilde. Duran yazılar {{English}} biçimindedir, betiktekiler için yalnızca sayfada geçen çeviriler gider."""
    ham = SAYFA.read_text(encoding="utf-8")
    sozluk = json.dumps({k: c for k, c in dil.SOZLUK.items() if k in ham}, ensure_ascii=False).replace("<", "\\u003c")
    sayfa = re.sub(r"\{\{(.+?)\}\}", lambda m: re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(tr(m[1]))), ham)
    for ad, deger in {"__NONCE__": nonce, "__SAYFA__": sayfa_izi(), "__DIL__": dil.KOD, "__YON__": "rtl" if dil.KOD in dil.SAGDAN else "ltr",
                      "__SOZLUK__": sozluk}.items():
        sayfa = sayfa.replace(ad, deger)
    return sayfa


def eklentiler():
    ayar = r.ayarlar()
    return [{"ad": ad, "isim": ad, "kisa": kisa, "iyi": iyi, "zayif": zayif, "bedel": bedel, "acik": bool(r.eklenti(ayar, ad)),
             "kurulu": bool(r.eklenti({}, ad))} for ad, (kisa, iyi, zayif, bedel) in s.EKLENTILER.items()]


def acilis(ac=None):
    """Windows oturumu açılınca restoran kendiliğinden başlıyor mu? ac verilirse önce onu değiştirir."""
    import winreg as w
    hak = w.KEY_READ | (0 if ac is None else w.KEY_WRITE)
    with w.CreateKeyEx(w.HKEY_CURRENT_USER, ACILIS[0], 0, hak) as k, contextlib.suppress(FileNotFoundError):
        if ac:
            w.SetValueEx(k, ACILIS[1], 0, w.REG_SZ, subprocess.list2cmdline(
                [str(Path(sys.executable).with_name("pythonw.exe")), str(r.BURASI / "salon.py"), "acilis"]))
        elif ac is not None:
            w.DeleteValue(k, ACILIS[1])
        w.QueryValueEx(k, ACILIS[1])
        return True
    return False


def klasor_sor(simdiki):
    kod = ("import sys,tkinter as t;from tkinter import filedialog as f;k=t.Tk();k.withdraw();"
           "k.attributes('-topmost',True);sys.stdout.reconfigure(encoding='utf-8');"
           "print(f.askdirectory(parent=k,title=sys.argv[2],initialdir=sys.argv[1]))")
    return subprocess.run([sys.executable, "-c", kod, simdiki, tr("Work folder")], capture_output=True, encoding="utf-8",
                          **r.GIZLI).stdout.strip()


class Istek(BaseHTTPRequestHandler):
    timeout = 30

    def log_message(self, *a):
        pass

    def yolla(self, kod, veri, tur="application/json; charset=utf-8", ek=()):
        govde = veri if isinstance(veri, bytes) else json.dumps(veri, ensure_ascii=False).encode()
        # Uzun sohbetler 1 MB'ı buluyor; telefonda üçte birine iner.
        if len(govde) > 5000 and kod != 206 and not tur.startswith(("image/jpeg", "audio", "video", "font")) and "gzip" in self.headers.get("Accept-Encoding", ""):
            govde, ek = gzip.compress(govde, 5), [*ek, ("Content-Encoding", "gzip")]
        with contextlib.suppress(ConnectionError):  # Telefon beklemeden kopmuş olabilir.
            self.send_response(kod)
            for ad, deger in {"Content-Type": tur, "Content-Length": str(len(govde)), "Cache-Control": "no-store",
                              "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                              "Cross-Origin-Resource-Policy": "same-origin", **dict(ek)}.items():
                self.send_header(ad, deger)
            self.end_headers()
            self.wfile.write(govde)

    def adres_dogru(self):
        # Başka bir site, alan adını bu adrese çevirip sayfaya erişemesin.
        return self.headers.get("Host") == self.server.kok.split("//")[1]

    def kim(self):
        try:
            cerez = SimpleCookie(self.headers.get("Cookie", "")).get("salon")
        except CookieError:
            return None
        return self.server.restoran.kapici.kim(cerez.value if cerez else "", self.server is self.server.restoran.pc)

    def sonuc_ver(self, anahtar, ad):
        """Ekibin yaptığı sayfa. Kapalı çerçevede çalışır: restoranın girişine, komutlarına ve öteki dosyalara ulaşamaz.

        Çerçeveye giriş çerezi gitmediği için izin adresteki anahtardır; o da yalnızca sayfanın kendi klasörünü açar.
        """
        yer, bitis = self.server.restoran.acik_yerler.get(anahtar, (None, 0))
        try:
            if bitis < time.time():
                raise ValueError
            yol = r.proje_yolu(yer, unquote(ad))
            tur, veri = AC_TURU[yol.suffix.lower()[1:]], yol.read_bytes()
        except (OSError, ValueError, KeyError):
            return self.yolla(404, {"hata": tr("Not found")})
        kok = f"{self.server.kok}/ac/{anahtar}/"
        ek = [("Access-Control-Allow-Origin", "*"), ("Cross-Origin-Resource-Policy", "cross-origin"), (
            "Content-Security-Policy", "sandbox allow-scripts allow-modals allow-pointer-lock allow-forms; "
            f"default-src {kok} {AC_CDN} 'unsafe-inline' 'unsafe-eval' data: blob:; connect-src {kok} data: blob:; "
            f"form-action 'none'; base-uri 'none'; frame-ancestors {self.server.kok}")]
        if tur.startswith("text/html"):
            bas = next(filter(None, (re.search(e, veri, re.I) for e in (rb"<head(?:\s[^>]*)?>", rb"<html[^>]*>", rb"<!doctype[^>]*>"))), None)
            yer_ = bas.end() if bas else 0
            veri = veri[:yer_] + AC_KAYIT + veri[yer_:]
        aralik = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))  # iPhone sesi ve videoyu parça parça ister.
        if aralik and int(aralik[1]) < len(veri):
            bas_, son = int(aralik[1]), min(int(aralik[2] or len(veri)), len(veri) - 1)
            return self.yolla(206, veri[bas_:son + 1], tur, [*ek, ("Content-Range", f"bytes {bas_}-{son}/{len(veri)}")])
        self.yolla(200, veri, tur, [*ek, ("Accept-Ranges", "bytes")])

    def do_GET(self):
        if self.adres_dogru() and (m := re.fullmatch(r"/ac/([\w-]{43})/([^?#]+)(?:\?.*)?", self.path)):
            return self.sonuc_ver(m[1], m[2])
        if self.adres_dogru() and (m := re.fullmatch(r"/foto/([\w-]+)/([0-9a-f]{16}(?:\.yerel)?\.jpg)", self.path)):
            if not self.kim():
                return self.yolla(401, {"hata": tr("Sign-in required")})
            with contextlib.suppress(OSError):
                if m[1] in self.server.restoran.mutfak.sohbet:
                    return self.yolla(200, (SOHBETLER / m[1] / m[2]).read_bytes(), "image/jpeg")
        yol = self.path.partition("?")[0]  # Bildirim /?s=sohbet adresini açar.
        if not self.adres_dogru() or yol not in ("/", "/sw.js", "/manifest.json", "/simge.png"):
            return self.yolla(404, {"hata": tr("Not found")})
        if yol == "/sw.js":
            return self.yolla(200, SW.read_bytes(), "text/javascript; charset=utf-8")
        if yol == "/simge.png":
            return self.yolla(200, (r.BURASI / "simge.png").read_bytes(), "image/png")
        if yol == "/manifest.json":  # iPhone simgeyi bununla uygulama sayar. Restoranın adını yalnızca girmiş olan görür.
            kim = self.kim()
            ad = kim and r.ayarlar().get("ad") or "Junior AI Restaurant"
            # Yalnızca Apple: Android simgeyle tarayıcının girişi ortak, üstelik Chrome bu adresi Google'a yollar.
            bas = f"/#k={self.server.restoran.kapici.simge_kodu()}" if kim == "telefon" and "Mac OS X" in self.headers.get("User-Agent", "") else "/"
            return self.yolla(200, {"name": ad, "short_name": ad, "id": "/", "start_url": bas, "scope": "/", "display": "standalone",
                                    "icons": [{"src": "/simge.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}],
                                    "lang": dil.KOD, "dir": "rtl" if dil.KOD in dil.SAGDAN else "ltr"}, "application/manifest+json")
        n = secrets.token_urlsafe(16)
        self.yolla(200, sayfa_yaz(n).encode(), "text/html; charset=utf-8", [(
            "Content-Security-Policy", f"default-src 'none'; connect-src 'self'; style-src 'unsafe-inline'; "
            f"img-src 'self' data: blob:; script-src 'nonce-{n}'; worker-src 'self'; manifest-src 'self'; frame-src {self.server.kok}/ac/; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")])

    def geri_cevir(self, kod, hata, boy):
        """Gövdeyi işlemeden reddeder. Küçük gövdeyi yine de okur: okunmadan kapanan bağlantıda cevap kaybolabiliyor."""
        if 0 < boy <= 65536:
            self.rfile.read(boy)
        self.close_connection = True
        self.yolla(kod, {"hata": hata})

    def do_POST(self):
        try:
            boy = int(self.headers.get("Content-Length") or 0)
            komut, rst = self.path.removeprefix("/api/"), self.server.restoran
            if (not self.adres_dogru() or self.headers.get("Origin") != self.server.kok
                    or self.headers.get("Content-Type") != "application/json" or not 0 < boy <= GOVDE.get(komut, 200_000)):
                return self.geri_cevir(403, tr("Not allowed"), boy)
            yerelden, kim = self.server is rst.pc, self.kim()
            if komut != "gir" and not kim or komut == "gir" and boy > 2000:
                return self.geri_cevir(401, tr("Sign-in required"), boy)
            v = json.loads(self.rfile.read(boy))
            if not isinstance(v, dict):
                raise Red(yon("Invalid request."))
            if komut == "gir":
                anahtar = str(v.get("anahtar", ""))
                if "kod" in v:
                    anahtar = rst.kapici.kodla_gir(str(v["kod"]))
                elif not yerelden or rst.kapici.kim(anahtar, True) != "pc":
                    anahtar = rst.kapici.sifreyle_gir(anahtar)
                return self.yolla(200, {}, ek=[("Set-Cookie", f"salon={anahtar}; HttpOnly; SameSite=Strict; Path=/; "
                                                              "Max-Age=31536000"
                                                              + ("; Secure" if self.server.kok[4] == "s" else ""))])
            if komut in YALNIZ_PC and kim != "pc":
                return self.yolla(403, {"hata": tr("This can only be done on the computer.")})
            kod, cevap = 200, rst.yap(komut, v, kim, self.server.kok)
        except Red as hata:
            kod, cevap = 400, {"hata": str(hata)}
        except (ValueError, TypeError, KeyError):
            kod, cevap = 400, {"hata": yon("Invalid request.")}
        except Exception as hata:  # Disk dolu gibi; sayfa bunu "ulaşılamıyor" sanmasın.
            kod, cevap = 500, {"hata": tr("Problem in the restaurant: {0}", hata)}
        self.yolla(kod, cevap)


def pencere_ac(kapi, anahtar):
    """Adres çubuğu olmayan uygulama penceresi; kendi Edge profiliyle açılır."""
    edge = next(y for k in ("ProgramFiles(x86)", "ProgramFiles")
                if (y := Path(os.environ.get(k, "")) / "Microsoft/Edge/Application/msedge.exe").exists())
    subprocess.Popen([str(edge), f"--app=http://127.0.0.1:{kapi}/#{anahtar}", "--no-first-run", f"--user-data-dir={PROFIL}",
                      "--disable-background-mode", "--disable-sync", "--window-size=1240,820"])


def pencere_acik():
    """Edge bu dosyayı profil açıkken tutar, son pencere kapanınca siler.

    Başlattığımız süreci beklemek yetmez: Edge kendini yeniden başlatabilir veya pencereyi açık olan sürecine devredebilir.
    """
    return (PROFIL / "lockfile").exists()


def pencere_one_al():
    """Restoranın penceresi zaten açıksa öne getirir, değilse False döndürür."""
    w = ctypes.windll.user32
    p = w.FindWindowW("Chrome_WidgetWin_1", r.ayarlar().get("ad") or "Junior AI Restaurant")
    if p:  # Arkadaki pencereyi doğrudan öne almaya Windows izin vermiyor; küçültüp geri açınca öne geçiyor.
        w.ShowWindow(p, 6)
        w.ShowWindow(p, 9)
    return bool(p)


def main(acilista=False):
    try:
        rst = Restoran()
    except OSError:  # Zaten açık: ikinci restoran başlamaz. Açılışta sessizce biter, simgeye basılınca pencere öne gelir.
        if not acilista and not pencere_one_al():
            pencere_ac(KAPI, json.loads(ANAHTARLAR.read_text(encoding="utf-8"))["pc"])
        return
    if "dil" not in r.ayarlar():  # Yazılmazsa sonraki açılış bu kopyayı Türkçe günlerden kalma sanır.
        r.ayar_koy()
    threading.Thread(target=rst.yedek.izle, daemon=True).start()
    pencere_ac(rst.kapi, rst.kapici.v["pc"])
    bitis = time.time() + (300 if acilista else 30)  # Edge'in açılması için; bilgisayar yeni açılmışken yavaştır.
    # Pencere kapansa da başlamış iş bitsin, bildirimi yola çıksın.
    while time.time() < bitis or rst.mutfak.durum or any(t.is_alive() for t in rst.yolda):
        time.sleep(1)
        if pencere_acik():
            bitis = time.time() + 5


if __name__ == "__main__":
    main("acilis" in sys.argv[1:])
