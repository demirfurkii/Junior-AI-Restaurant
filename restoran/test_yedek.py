import json
import os
import tempfile
import threading
import time
import unittest
import zipfile
from datetime import datetime
from pathlib import Path
from unittest import mock

import dil
import kota
import restoran as r
import sunucu as u
import test_restoran  # noqa: F401  (Türkçe metinler)
import yedek as y

KULLANIM = """You are currently using your subscription

Current session: 88% used · 48m of 5h · resets Dec 25, 1:40pm (Europe/Istanbul)
Current week (all models): 27% used · day 1 of 7 · resets Jan 2, 12pm (Europe/Istanbul)
Current week (Sonnet only): 5% used

Last 24h · 452 requests"""


class KotaTesti(unittest.TestCase):
    def test_claude(self):
        with mock.patch.object(kota, "yerel_saat", lambda m: m):
            v = kota.claude_coz(KULLANIM)
        self.assertEqual([(p["ad"], p["kalan"], p["saat"]) for p in v["opus"]],
                         [("5 hours", 12, "Dec 25, 1:40pm"), ("Week", 73, "Jan 2, 12pm")])
        self.assertEqual((v["sonnet"][2]["kalan"], v["sonnet"][2]["saat"]), (95, None))
        self.assertEqual(kota.claude_coz("biçim değişti"), {"opus": [], "sonnet": [], "haiku": []})

    def test_saat(self):
        simdi = datetime(2026, 12, 25, 9)
        for metin, beklenen in (("Dec 25, 1:40pm", datetime(2026, 12, 25, 13, 40)), ("Jan 2, 12pm", datetime(2027, 1, 2, 12)),
                                ("12am", datetime(2026, 12, 25, 0))):
            self.assertEqual(kota.yerel_saat(metin, simdi), beklenen.timestamp())
        self.assertIsNone(kota.yerel_saat("yarın", simdi))

    def test_google_gruplari_ayri(self):
        def grup(ad, hafta, bes):
            return {"name": ad, "buckets": [{"window": "weekly", "remaining_fraction": hafta, "reset_time": "2026-12-28T21:19:46Z"},
                                {"window": "5h", "remaining_fraction": bes}]}
        v = kota.agy_coz({"command": {"data": {"groups": [grup("Gemini Neon", .999, .5), grup("Gemini", .155, 1), grup("Claude Models", 1, .9)]}}})
        self.assertEqual({ad: [(p["ad"], p["kalan"]) for p in pencere] for ad, pencere in v.items()},
                         {"antigravity": [("5 hours", 50), ("Week", 15)], "google_claude": [("5 hours", 90), ("Week", 100)]})

    def test_gpt(self):
        v = kota.gpt_coz({"primary": {"usedPercent": 0, "windowDurationMins": 300, "resetsAt": 5},
                          "secondary": {"usedPercent": 100, "windowDurationMins": 10080, "resetsAt": 9}})["gpt"]
        self.assertEqual([(p["ad"], p["kalan"], p["saat"]) for p in v], [("5 hours", 100, 5), ("Week", 0, 9)])

    def test_bilinmeyen_ve_eski_sayi_gosterilmez(self):
        k, simdi = kota.Kota(), time.time()
        self.assertEqual(k.goster({"opus", "qwen4"}), {"opus": None})
        k.v, k.an = {"opus": [{"ad": "5 hours", "kalan": 20, "saat": simdi + 99}, {"ad": "Week", "kalan": 9, "saat": simdi - 1}],
                     "sonnet": []}, {"claude": simdi}
        v = k.goster({"opus", "sonnet"})
        self.assertEqual(([(p["ad"], p["az"]) for p in v["opus"]], v["sonnet"]), ([("5 saat", True)], []))
        k.an["claude"] = simdi - kota.ESKI - 1
        self.assertEqual(k.goster({"opus"}), {"opus": []})

    def test_okunamazsa_tahmin_yok(self):
        with mock.patch.object(r, "sef_komutu", side_effect=r.Bekle("yok")):
            self.assertEqual(kota.oku("claude"), {})


class YedekTesti(unittest.TestCase):
    def setUp(self):
        g = tempfile.TemporaryDirectory()
        self.addCleanup(g.cleanup)
        self.k = Path(g.name)
        self.s, self.drive = self.k / "sohbetler", self.k / "drive"
        self.s.mkdir()
        self.drive.mkdir()
        r.ust_modul("chefs")  # BURASI değişince bulunamaz.
        for ad, deger in (("AYAR_DOSYASI", self.k / "ayar.json"), ("BURASI", self.k)):
            m = mock.patch.object(r, ad, deger)
            m.start()
            self.addCleanup(m.stop)
        (self.k / "salon.json").write_text(json.dumps({"pc": "giris-anahtari-Q1w2E3r4", "acik": True}), encoding="utf-8")
        self.gecmis = [["Sen", "Merhaba, halı saha nasıl?", {"foto": ["a.jpg"]}], ["Claude Opus", "root şifresi: Abc123!x\nikinci satır\nbot 123456789:" + "Aa1-" * 8 + "xyz"],
                       ["Sen", "kodda giris-anahtari-Q1w2E3r4 var"], ["Claude Opus", "Sunucu şifresini yaz"], ["Sen", "Halisaha77!"],
                       ["Sen", "Teşekkürler"]]
        (self.s / "a.json").write_text(json.dumps({"baslik": "Halı saha", "klasor": "C:/x", "gecmis": self.gecmis, "plan": {"no": "1"},
                                                   "zaman": 5}), encoding="utf-8")
        self.y = y.Yedekci(self.s, threading.RLock())

    def bak(self, simdi, drive=True):
        with mock.patch.object(y, "drive_bul", lambda: self.drive if drive else None):
            self.y.bak(simdi)
        return sorted((self.drive / dil.yon(y.KLASOR)).glob("*"))

    def test_gizler_ve_acilir(self):
        once = (self.s / "a.json").read_bytes()
        zipler = self.bak(time.time())
        self.assertEqual((len(zipler), self.y.hata, (self.s / "a.json").read_bytes()), (1, "", once))
        with zipfile.ZipFile(zipler[0]) as z:
            self.assertEqual(sorted(z.namelist()), ["OKU.txt", "sohbetler/a.json"])
            z.extractall(self.k / "acilan")
        metin = (self.k / "acilan/sohbetler/a.json").read_text(encoding="utf-8")
        for sir in ("Abc123!x", "Q1w2E3r4", "Halisaha77!"):
            self.assertNotIn(sir, metin)
        with mock.patch.object(u, "SOHBETLER", self.k / "acilan/sohbetler"):
            c = u.Mutfak().sohbet["a"]
        self.assertEqual((c["baslik"], len(c["gecmis"]), c["gecmis"][1][1], c["gecmis"][5][1]),
                         ("Halı saha", 6, "[gizlendi]\nikinci satır\n[gizlendi]", "Teşekkürler"))
        self.assertIn("Merhaba, halı saha nasıl?\n[1 fotoğraf yedeğe alınmadı]", c["gecmis"][0][1])

    def test_diskte_kalsin_denirse_drive_bos_kalir(self):
        r.ayar_koy(sohbet_yeri="disk")
        self.assertEqual((self.bak(time.time()), list(self.drive.iterdir()), self.y.goster()["yer"], self.y.hata), ([], [], "disk", ""))

    def test_drive_esitlenir_ve_yeni_bilgisayara_gelir(self):
        r.ayar_koy(sohbet_yeri="drive")
        foto = "0123456789abcdef.jpg"
        (self.s / "a").mkdir()
        (self.s / "a" / foto).write_bytes(b"resim")
        self.bak(time.time())
        uzak, asil = self.drive / y.CANLI, self.s / "a.json"
        self.assertEqual((self.y.hata, (uzak / "a.json").read_bytes(), (uzak / "a" / foto).read_bytes()), ("", asil.read_bytes(), b"resim"))
        self.assertTrue(r.gizli(uzak / "a.json"))  # Şef bu kopyayı da okuyamaz.
        # Değişen sohbet yeniden gider; Drive yokken hata görünür, gelince kapanır.
        r.yaz(asil, {**json.loads(asil.read_text(encoding="utf-8")), "baslik": "Yeni ad"})
        os.utime(asil, (time.time() + 500,) * 2)  # Bu bilgisayarın saati ileri.
        self.bak(time.time(), drive=False)
        self.assertIn("bulunamadı", self.y.hata)
        self.bak(time.time())
        self.assertEqual((self.y.hata, (uzak / "a.json").read_bytes()), ("", asil.read_bytes()))
        # Yeni bilgisayar: sohbet, fotoğraf gelir; plan gelmez, Drive'daki dosya değişmez. Bozuk dosya ötekileri engellemez.
        once, yeni = (uzak / "a.json").read_bytes(), self.k / "yeni"
        (uzak / "bozuk.json").write_text("{", encoding="utf-8")
        with mock.patch.object(u, "SOHBETLER", yeni):
            m = u.Mutfak()
            self.y = y.Yedekci(yeni, m.kilit, m.al)
            self.bak(time.time())
            c = m.sohbet["a"]
            self.assertEqual((c["baslik"], c["gecmis"], c["plan"], (yeni / "a" / foto).read_bytes()), ("Yeni ad", self.gecmis, None, b"resim"))
            self.assertEqual(self.y.hata, "1 sohbet Drive'dan okunamadı")
            self.y = y.Yedekci(yeni, m.kilit, m.al)  # Restoran yeniden açıldı.
            self.bak(time.time())
            self.assertEqual((uzak / "a.json").read_bytes(), once)
            m.soyle("a", "Sen", "devam")
            self.bak(time.time())
            self.assertIn("devam", (uzak / "a.json").read_text(encoding="utf-8"))
            self.assertEqual(len(u.Mutfak().sohbet["a"]["gecmis"]), len(self.gecmis) + 1)

    def test_gunde_bir_kez_ve_kacan_gun(self):
        g = datetime(2026, 12, 25, 9).timestamp()
        self.assertEqual(len(self.bak(g)), 1)  # 04.00'te kapalıydı, açılınca alındı.
        time.sleep(1.1)  # Dosya adı saniyeyle ayrılır.
        self.assertEqual(len(self.bak(g + 3600)), 1)
        self.assertEqual(len(self.bak(g + 18 * 3600)), 1)  # Ertesi gün 03.00
        self.assertEqual(len(self.bak(g + 19 * 3600 + 60)), 2)  # 04.01; eskisi duruyor.

    def test_sorun_gorunur_ve_yeniden_denenir(self):
        simdi = time.time()
        self.bak(simdi, drive=False)
        self.assertIn("Google Drive", self.y.goster()["hata"])
        with mock.patch.object(y.Path, "write_bytes", side_effect=OSError("disk dolu")):
            self.bak(simdi)
        self.assertEqual(self.y.goster(), {"son": 0, "hata": "disk dolu", "yer": None})
        self.assertEqual(self.bak(simdi + 5), [])
        self.assertEqual((len(self.bak(simdi + y.YENIDEN + 1)), self.y.hata), (1, ""))

    def test_bozuk_sohbet_soylenir(self):
        (self.s / "b.json").write_text("{", encoding="utf-8")
        self.bak(time.time())
        self.assertIn("1 sohbet okunamadı", self.y.hata)
        self.bak(time.time())
        self.assertIn("1 sohbet okunamadı", self.y.hata)
