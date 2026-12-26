"""Claude, GPT ve Antigravity'de kalan hak. Yalnızca servisin kendi verdiği sayı gösterilir; soru göndermez, kota harcamaz."""
import re
import subprocess
import threading
import time
from datetime import datetime

import restoran as r
from dil import tr

TAZE, PLANDA, ESKI = 300, 60, 1800  # Saniye: normalde, onay beklerken ve en son ne zamana kadar geçerli.
AZ = 20  # Yüzde bu kadar veya altı kaldıysa plan onayından önce uyarılır.
KAYNAK = {"opus": "claude", "sonnet": "claude", "haiku": "claude", "gpt": "codex", "antigravity": "agy", "google_claude": "agy"}  # salon.hak adları
AYLAR = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def yerel_saat(metin, simdi=None):
    """'Dec 25, 1:40pm' veya '1:40pm' bu bilgisayarın saatiyle. Tanınmazsa None."""
    b = re.fullmatch(r"(?:([A-Za-z]{3})\w* (\d{1,2})(?:,| at) )?(\d{1,2})(?::(\d\d))?\s*([ap])m", metin.strip(), re.I)
    simdi = simdi or datetime.now()
    try:
        ay, gun = (AYLAR.index(b[1].lower()) + 1, int(b[2])) if b[1] else (simdi.month, simdi.day)
        z = datetime(simdi.year, ay, gun, int(b[3]) % 12 + 12 * (b[5].lower() == "p"), int(b[4] or 0))
        if (simdi - z).days > 180:  # Aralıkta görünen ocak tarihi gelecek yıldır.
            z = z.replace(year=simdi.year + 1)
        return z.timestamp()
    except (TypeError, ValueError):
        return None


def claude_coz(metin):
    """/usage çıktısı -> {"opus": [...], "sonnet": [...], ...}. Tek modele özel sınır yalnızca o modele yazılır."""
    sonuc = {ad: [] for ad, k in KAYNAK.items() if k == "claude"}
    for tur, model, yuzde, ek in re.findall(r"^Current (session|week)(?: \(([^)]*)\))?: (\d+)% used(.*)$", metin, re.M):
        saat = re.search(r"resets (.+?)(?: \(|$)", ek)
        pencere = {"ad": "5 hours" if tur == "session" else "Week", "kalan": max(0, 100 - int(yuzde)),
                   "saat": yerel_saat(saat[1]) if saat else None}
        ozel = [ad for ad in sonuc if ad in model.lower()]
        if ozel or model.lower() in ("", "all models"):
            for ad in ozel or sonuc:
                sonuc[ad].append(pencere)
    return sonuc


def agy_coz(durum):
    """Google'da iki ayrı hak var: Gemini modelleri ve Claude modelleri."""
    sonuc = {"antigravity": {}, "google_claude": {}}
    for grup in durum["command"]["data"]["groups"]:
        en_az = sonuc["google_claude" if "claude" in grup["name"].lower() else "antigravity"]
        for b in grup["buckets"]:
            ad = {"weekly": "Week", "5h": "5 hours"}.get(b.get("window"))
            kalan = b.get("remaining_fraction")
            if ad and type(kalan) in (int, float) and 0 <= kalan <= 1:
                saat = b.get("reset_time")
                p = {"ad": ad, "kalan": int(kalan * 100),
                     "saat": datetime.fromisoformat(saat.replace("Z", "+00:00")).timestamp() if saat else None}
                en_az[ad] = min(en_az.get(ad, p), p, key=lambda x: (x["kalan"], -(x["saat"] or 0)))
    return {hak: [en_az[ad] for ad in ("5 hours", "Week") if ad in en_az] for hak, en_az in sonuc.items()}


def gpt_coz(sinir):
    pencereler = [p for p in (sinir.get("primary"), sinir.get("secondary")) if p]
    return {"gpt": [{"ad": {300: "5 hours", 10080: "Week"}[p["windowDurationMins"]], "kalan": max(0, 100 - int(p["usedPercent"])),
                     "saat": p.get("resetsAt")} for p in pencereler]}


def oku(kaynak):
    """Servise sorar. Okunamazsa boş döner; tahmin yürütülmez. GPT veya Antigravity o an çalışıyorsa None: eski sayı kalsın."""
    import json
    import tempfile
    try:
        if kaynak == "claude":
            with tempfile.TemporaryDirectory() as bos:
                s = subprocess.run([*r.sef_komutu(), "/usage"], cwd=bos, env=r.temiz_ortam(), stdin=subprocess.DEVNULL,
                                   capture_output=True, encoding="utf-8", errors="replace", timeout=60, **r.GIZLI)
            return claude_coz(json.loads(s.stdout)["result"])
        chefs = r.ust_modul("chefs")
        if chefs.LOCK.locked():
            return None
        if kaynak == "codex":
            _, durum = r.ust_modul("advisors").hesap_sor(chefs.tani("codex"), chefs.clean_env())
            return gpt_coz(durum["rateLimits"])
        args, ortam = chefs.setup("agy")
        return agy_coz(json.loads(chefs.run(args + ["usage", "--json"], ortam)))
    except Exception:  # Program yok, oturum kapalı veya çıktı biçimi değişmiş: hepsi "bilinmiyor".
        return {}


class Kota:
    def __init__(self):
        self.v, self.an, self.suren, self.kilit = {}, {}, set(), threading.Lock()

    def bak(self, uyeler, planda=False):
        """Süresi geçen sayıları arkada tazeler, ekranı bekletmez."""
        simdi = time.time()
        for kaynak in {KAYNAK[ad] for ad in uyeler if ad in KAYNAK}:
            yas = simdi - self.an.get(kaynak, 0)
            yenilendi = yas > 30 and any(p["saat"] and p["saat"] < simdi for ad, k in KAYNAK.items() if k == kaynak
                                         for p in self.v.get(ad, []))
            with self.kilit:
                if kaynak in self.suren or not (yas > (PLANDA if planda else TAZE) or yenilendi):
                    continue
                self.suren.add(kaynak)
            threading.Thread(target=self._tazele, args=(kaynak,), daemon=True).start()

    def _tazele(self, kaynak):
        try:
            yeni = oku(kaynak)
            if yeni is not None:
                self.v.update({ad: yeni.get(ad, []) for ad, k in KAYNAK.items() if k == kaynak})
                self.an[kaynak] = time.time()
        finally:
            self.suren.discard(kaynak)

    def goster(self, uyeler):
        """{"opus": [pencereler]}; [] bilinmiyor, None ilk sonuç bekleniyor. Yenilenme saati geçmiş sayı gösterilmez."""
        simdi = time.time()
        return {ad: None if k not in self.an else [] if simdi - self.an[k] > ESKI else
                [{**p, "ad": tr(p["ad"]), "az": p["kalan"] <= AZ} for p in self.v[ad] if not p["saat"] or p["saat"] > simdi]
                for ad, k in KAYNAK.items() if ad in uyeler}
