import base64
import gzip
import hashlib
import http.client
import importlib.util
import json
import os
import runpy
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import winreg
from pathlib import Path
from unittest import mock

import restoran as r
import salon as s
import sunucu as u
import test_bildirim
import test_restoran  # noqa: F401  (konsol UTF-8 ayarı)


JPEG = b"\xff\xd8\xff\xe0resim"
FOTO = base64.b64encode(JPEG).decode()


class Salon(unittest.TestCase):
    def setUp(self):
        g = tempfile.TemporaryDirectory()
        self.addCleanup(g.cleanup)
        self.k = Path(g.name)
        for nesne, ad, deger in ((u, "SOHBETLER", self.k / "s"), (u, "ANAHTARLAR", self.k / "a.json"),
                                 (r, "VERITABANI", self.k / "h.db"), (s, "ollama_hazirla", lambda: None),
                                 (u, "ISLER", self.k / "isler"), (u, "ev_adresi", lambda: "127.0.0.2"), (u, "DIS_KAPI", 0),
                                 (r, "AYAR_DOSYASI", self.k / "ayar.json"), (s, "kurulu_olanlar", lambda: set(s.EKIP)),
                                 (u, "acilis", mock.Mock(return_value=False)), (u.kota, "oku", lambda kaynak: {}),
                                 (s, "MODELLER", self.k / "modeller.json"), (s, "ek_modeller", lambda tur: {}),
                                 (u.Restoran, "agi_izle", lambda _: None)):  # Test bitince de sürer, gerçek ağda kapı açardı.
            y = mock.patch.object(nesne, ad, deger)
            y.start()
            self.addCleanup(y.stop)
        self.r = u.Restoran(0)
        self.addCleanup(lambda: [x.shutdown() or x.server_close() for x in (self.r.pc, self.r.ev, self.r.net) if x])
        self.pc = self.r.kapici.v["pc"]

    def iste(self, komut, veri=None, anahtar=None, ev=False, **baslik):
        host = f"{'127.0.0.2' if ev else '127.0.0.1'}:{self.r.kapi}"
        b = http.client.HTTPConnection(host, timeout=5)
        h = {"Origin": "http://" + host, "Content-Type": "application/json", "Cookie": f"salon={anahtar or ''}", **baslik}
        # Boyu bozuk istekte gövde yollanmaz: sunucu onu okuyamadan kapatır, cevap bazen yolda kaybolurdu.
        b.request("POST", "/api/" + komut, None if "Content-Length" in baslik else json.dumps(veri or {}), h)
        y = b.getresponse()
        sonuc = y.status, json.loads(y.read()), y.getheader("Set-Cookie")
        b.close()
        return sonuc

    def test_acik_kalan_sayfa_guncellemeyi_anlar(self):
        sayfa = self.k / "sayfa.html"
        sayfa.write_bytes(u.SAYFA.read_bytes())
        with mock.patch.object(u, "SAYFA", sayfa):
            iz = self.iste("durum", {}, self.pc)[1]["sayfa"]
            b = http.client.HTTPConnection("127.0.0.1", self.r.kapi, timeout=5)
            b.request("GET", "/")
            self.assertIn(f"v.sayfa!=='{iz}'", b.getresponse().read().decode())
            b.close()
            os.utime(sayfa, (1, 1))
            self.assertNotEqual(self.iste("durum", {}, self.pc)[1]["sayfa"], iz)
        self.assertGreater(self.iste("ekip", {}, self.pc)[1]["surum"]["no"], 0)

    def test_giris_dosyasi_okundugu_yere_yazilir(self):
        """Test bittikten sonra yazan arka plan işi, kurulumda koşan testlerle telefonların girişini silmişti."""
        with mock.patch.object(u, "ANAHTARLAR", self.k / "gercek.json"):
            self.r.kapici.sakla()
        self.assertFalse((self.k / "gercek.json").exists())

    def test_kurulumdan_kalan_test_sifresi_silinir(self):
        for sifre, kalir in (("deneme sifresi 1", False), ("deneme sifresi 12", False), ("kendi sifrem 123", True)):
            self.r.kapici.sifre_koy(sifre)
            self.assertEqual(["sifre" in u.Kapici().v for _ in "ab"], [kalir] * 2, sifre)

    def test_dil_secilir(self):
        self.addCleanup(u.dil.sec, u.dil.KOD)
        iz = self.iste("durum", {}, self.pc)[1]["sayfa"]
        self.assertEqual(self.iste("dil", {"kod": "xx"}, self.pc)[0], 400)
        yenilik = mock.patch.object(u.guncelle, "surum", lambda: {"no": 9, "not": "New", "not_tr": "Yeni"})
        with yenilik:
            self.assertEqual(self.iste("ekip", {}, self.pc)[1]["surum"]["not"], "Yeni")
        self.assertEqual(self.iste("dil", {"kod": "de"}, self.pc)[:2], (200, {}))
        with yenilik:
            self.assertEqual(self.iste("ekip", {}, self.pc)[1]["surum"]["not"], "New")
        self.assertEqual(r.ayarlar()["dil"], "de")
        b = http.client.HTTPConnection("127.0.0.1", self.r.kapi, timeout=5)
        b.request("GET", "/")
        self.assertIn('<html lang="de"', b.getresponse().read().decode())
        b.close()
        self.assertNotEqual(self.iste("durum", {}, self.pc)[1]["sayfa"], iz)  # Öteki cihazların açık sayfası kendini yeniler.
        self.assertEqual(self.iste("sohbet", {"sohbet": "yok", "ad": "x"}, self.pc)[1]["hata"], u.dil.SOZLUK["Chat not found."])

    def test_mesaj_sirasi(self):
        m, kapi, gelen = self.r.mutfak, threading.Event(), []

        def sor(ad, istek, gecmis, *a, **k):
            gelen.append((istek, len(gecmis)))
            kapi.wait(5)
            if istek == "bozuk":
                raise r.Bekle("olmadı")
            return "cevap"
        with mock.patch.object(s, "sor", sor):
            no = m.gonder(None, "bir", "sohbet", "opus")
            m.gonder(no, "iki", "sohbet", "sonnet", [FOTO])
            m.gonder(no, "üç", "sohbet", "opus")
            sira = self.iste("durum", {"sohbet": no}, self.pc)[1]["sohbet"]["sira"]
            self.assertEqual([(x["metin"], x["foto"]) for x in sira], [("iki", 1), ("üç", 0)])
            self.assertEqual([x["metin"] for x in u.Mutfak().sohbet[no]["sira"]], ["iki", "üç"])  # Kapansa da durur.
            self.assertEqual(self.iste("sira_sil", {"sohbet": no, "id": sira[1]["id"]}, self.pc)[0], 200)
            kapi.set()
            c = self.bekle(no)
            self.assertEqual((gelen, c["sira"]), ([("bir", 0), ("iki", 2)], []))
            self.assertEqual([g[0] for g in c["gecmis"]], ["Sen", "Claude Opus", "Sen", "Claude Sonnet"])
            kapi.clear()  # Durdurunca sıradaki kendiliğinden gitmez, istenince gider.
            m.gonder(no, "dört", "sohbet", "opus")
            m.gonder(no, "beş", "sohbet", "opus")
            self.iste("dur", {"sohbet": no}, self.pc)
            kapi.set()
            self.assertEqual([x["metin"] for x in self.bekle(no)["sira"]], ["beş"])
            self.assertEqual(self.iste("sira_gonder", {"sohbet": no}, self.pc)[0], 200)
            self.assertEqual((self.bekle(no)["sira"], gelen[-1][0]), ([], "beş"))
            kapi.clear()  # Hatadan sonra da bekler.
            m.gonder(no, "bozuk", "sohbet", "opus")
            m.gonder(no, "altı", "sohbet", "opus")
            kapi.set()
            self.assertEqual([x["metin"] for x in self.bekle(no)["sira"]], ["altı"])

    def test_ad_arsiv_ve_arama(self):
        m = self.r.mutfak
        for no, soz in (("a", "Toplantı IRMAK kıyısında"), ("b", "başka söz")):
            m.sohbet[no] = {"baslik": no, "klasor": "x", "gecmis": [["Sen", soz], ["Claude Opus", "tamam"]], "plan": None, "zaman": 1,
                            "suren": None, "geri": {}}
        kod, v, _ = self.iste("ara", {"soz": "ırmak  kıyı"}, self.pc)
        self.assertEqual((kod, [(b["no"], b["sira"]) for b in v["bulunan"]]), (200, [("a", 0)]))
        self.assertEqual(self.iste("ara", {"soz": "ba"}, self.pc)[1], {"bulunan": []})
        self.assertEqual(self.iste("sohbet", {"sohbet": "a", "ad": "  Yeni   ad ", "arsiv": True}, self.pc)[0], 200)
        self.assertEqual(self.iste("sohbet", {"sohbet": "a", "ad": " "}, self.pc)[0], 400)
        self.assertEqual(self.iste("sohbet", {"sohbet": "a", "ad": "x"}, "yanlis")[0], 401)
        c = u.Mutfak().sohbet["a"]  # Yeniden açılınca da durur, mesajlar eksilmez.
        self.assertEqual((c["baslik"], c["arsiv"], len(c["gecmis"])), ("Yeni ad", True, 2))
        with mock.patch.object(s, "sor", return_value="cevap"):
            m.gonder("a", "selam", "sohbet", "opus")
            self.bekle("a")
        self.assertFalse(m.sohbet["a"]["arsiv"])

    def bekle(self, no):
        for _ in range(100):
            if no not in self.r.mutfak.durum:
                return self.r.mutfak.sohbet[no]
            time.sleep(0.05)
        self.fail("iş bitmedi")

    def test_yabancilar_giremez(self):
        self.assertEqual(self.iste("durum")[0], 401)
        self.assertEqual(self.iste("durum", anahtar="yanlis")[0], 401)
        self.assertEqual(self.iste("durum", anahtar=self.pc)[0], 200)
        self.assertEqual(self.iste("durum", anahtar=self.pc, Origin="http://kotu.site")[0], 403)
        self.assertEqual(self.iste("durum", anahtar=self.pc, Host="kotu.site")[0], 403)
        self.assertEqual(self.iste("gir", {"anahtar": "00000000"})[0], 400)

    def test_reddedilen_istegin_cevabi_kaybolmaz(self):
        for _ in range(30):  # Gövde okunmadan kapanınca bazen cevap yerine bağlantı hatası geliyordu.
            self.assertEqual(self.iste("durum", {"x": "y" * 50000})[0], 401)
        self.assertEqual(self.iste("durum", {"x": "y" * 60000}, self.pc, Origin="http://kotu.site")[0], 403)
        self.assertEqual(self.iste("durum", anahtar=self.pc, **{"Content-Length": "x"})[0], 400)

    def test_beklenmeyen_hata_cevapsiz_kalmaz(self):
        with mock.patch.object(self.r.mutfak, "goster", side_effect=AttributeError("bozuk")):
            kod, veri, _ = self.iste("durum", anahtar=self.pc)
        self.assertEqual((kod, veri["hata"]), (500, "Restoranda sorun: bozuk"))

    def test_telefon_sifreyle_girer_ve_cikarilir(self):
        self.iste("telefon", {"acik": True}, self.pc)
        sifre = "deneme sifresi 1"
        self.assertEqual(self.iste("gir", {"anahtar": sifre}, ev=True)[0], 400)
        self.assertEqual(self.iste("sifre", {"sifre": "kisa"}, self.pc)[0], 400)
        self.assertEqual(self.iste("sifre", {"sifre": sifre}, self.pc)[0], 200)
        self.assertNotIn(sifre, u.ANAHTARLAR.read_text(encoding="utf-8"))
        self.assertEqual(self.iste("durum", anahtar=self.pc, ev=True)[0], 401)
        cerez = self.iste("gir", {"anahtar": sifre}, ev=True)[2]
        self.assertIn("HttpOnly; SameSite=Strict", cerez)
        tel = cerez.split(";")[0].split("=", 1)[1]
        kod, veri, _ = self.iste("durum", anahtar=tel, ev=True)
        self.assertEqual((kod, veri["pc"], "telefon" in veri), (200, False, False))
        for komut in u.YALNIZ_PC:
            self.assertEqual(self.iste(komut, anahtar=tel, ev=True)[0], 403)
        self.iste("sifre", {"sifre": sifre + "2"}, self.pc)
        self.assertEqual(self.iste("durum", anahtar=tel, ev=True)[0], 401)
        self.assertEqual(self.iste("gir", {"anahtar": sifre}, ev=True)[0], 400)

    def dis_iste(self, komut, veri, anahtar="", kok="https://ev.ornek.ts.net"):
        b = http.client.HTTPConnection("127.0.0.1", self.r.net.server_port, timeout=5)
        b.request("POST", "/api/" + komut, json.dumps(veri), {"Host": kok[8:], "Origin": kok, "Cookie": f"salon={anahtar}",
                                                             "Content-Type": "application/json"})
        y = b.getresponse()
        sonuc = y.status, json.loads(y.read()), y.getheader("Set-Cookie")
        b.close()
        return sonuc

    def test_internet_kapisi(self):
        with mock.patch.object(u, "tailscale", return_value='{"Self": {"DNSName": "ev.ornek.ts.net."}}') as t:
            self.assertEqual(self.iste("dis", {"acik": True}, self.pc)[1]["dis"], "https://ev.ornek.ts.net")
            t.assert_called()
            self.iste("yeni_cihaz", {}, self.pc)  # Şifre belirlenmediyse yalnızca karekodla girilir, kapı açıkken bile.
            for deneme in ("", "None", "deneme sifresi 1"):
                self.assertEqual(self.dis_iste("gir", {"anahtar": deneme})[0], 400)
            self.iste("sifre", {"sifre": "deneme sifresi 1"}, self.pc)
            # Bilgisayar anahtarı internetten gelirse geçmez; yabancı adres ve sahte site de.
            self.assertEqual(self.dis_iste("durum", {}, self.pc)[0], 401)
            self.assertEqual(self.dis_iste("gir", {"anahtar": self.pc})[0], 400)
            self.assertEqual(self.dis_iste("durum", {}, kok="https://kotu.site")[0], 403)
            cerez = self.dis_iste("gir", {"anahtar": "deneme sifresi 1"})[2]
            self.assertIn("; Secure", cerez)
            tel = cerez.split(";")[0].split("=", 1)[1]
            self.assertEqual(self.dis_iste("durum", {}, tel)[0], 200)
            for komut in u.YALNIZ_PC:
                self.assertEqual(self.dis_iste(komut, {}, tel)[0], 403)
            # İlk girişten sonra doğru şifre bile yeni cihazı sokmaz.
            self.assertEqual(self.dis_iste("gir", {"anahtar": "deneme sifresi 1"})[0], 400)
            self.iste("yeni_cihaz", {}, self.pc)
            self.assertEqual(self.dis_iste("gir", {"anahtar": "deneme sifresi 1"})[0], 200)
            self.iste("dis", {"acik": False}, self.pc)
            self.assertIsNone(self.r.net)

    def kare_oku(self):
        """Karekodu alır; içine yazılan adresi döndürür. Çizimin doğruluğunu Karekod sınıfı sınar."""
        with mock.patch.object(u.karekod, "matris", side_effect=lambda adres: [adres]):
            kod, veri, _ = self.iste("karekod", {}, self.pc)
        self.assertEqual(kod, 200, veri)
        return veri["kare"][0].split("/#k="), veri

    def test_karekod_bir_kez_sifresiz_sokar(self):
        self.assertEqual(self.iste("karekod", {}, self.pc)[0], 400)  # Telefon erişimi kapalıyken verilecek adres yok.
        self.iste("telefon", {"acik": True}, self.pc)
        (adres, kod), veri = self.kare_oku()
        self.assertEqual((adres, len(kod), veri["giren"]), (f"http://127.0.0.2:{self.r.kapi}", 22, 0))
        self.assertTrue(590 < veri["karekod"] <= 600)
        self.assertNotIn(kod, u.ANAHTARLAR.read_text(encoding="utf-8"))
        for yanlis in ("", kod[:-1], kod + "x", None):
            self.assertEqual(self.iste("gir", {"kod": yanlis}, ev=True)[0], 400)
        durum, _, cerez = self.iste("gir", {"kod": kod}, ev=True)
        tel = cerez.split(";")[0].split("=", 1)[1]
        self.assertEqual((durum, tel), (200, self.r.kapici.v["telefon"]))
        self.assertEqual(self.iste("karekod", {}, tel, ev=True)[0], 403)  # Telefon başka telefonu sokamaz.
        bilgi = self.iste("durum", {}, self.pc)[1]["telefon"]
        self.assertEqual((bilgi["giren"], bilgi["karekod"]), (1, 0))  # Bilgisayardaki pencere bağlandığını buradan anlar.
        kod, veri, cerez = self.iste("gir", {"kod": kod}, ev=True)
        self.assertEqual((kod, cerez), (400, None))
        self.assertIn("kullanılmış", veri["hata"])

    def test_karekod_olur(self):
        k = self.r.kapici
        self.iste("telefon", {"acik": True}, self.pc)
        oldur = {"yenisi": self.kare_oku, "pencere": lambda: self.iste("karekod", {"kapat": True}, self.pc),
                 "sure": lambda: setattr(k, "kare", (k.kare[0], time.time() - 1)), "telefon_kes": lambda: self.iste("telefon_kes", {}, self.pc),
                 "sifre": lambda: self.iste("sifre", {"sifre": "deneme sifresi 1"}, self.pc)}
        for ad, is_ in oldur.items():
            (_, kod), _ = self.kare_oku()
            is_()
            self.assertEqual(self.iste("gir", {"kod": kod}, ev=True)[0], 400, ad)
        self.assertEqual((k.giren, k.hata), (0, 0))  # Bayat kod şifre denemesi sayılıp kapıyı kilitlemez.

    def test_ana_ekran_simgesi_kendi_koduyla_girer(self):
        def simge(anahtar, cihaz="iPhone; CPU iPhone OS 18_6 like Mac OS X"):
            b = http.client.HTTPConnection("127.0.0.1", self.r.kapi, timeout=5)
            b.request("GET", "/manifest.json", headers={"Cookie": "salon=" + anahtar, "User-Agent": f"Mozilla/5.0 ({cihaz})"})
            v = json.loads(b.getresponse().read())
            b.close()
            return v["start_url"]
        tel = self.r.kapici.v["telefon"]
        self.iste("telefon", {"acik": True}, self.pc)
        self.assertEqual([simge(""), simge("yanlis"), simge(self.pc), simge(tel, "Linux; Android 16")], ["/"] * 4)
        kodlar = [simge(tel).removeprefix("/#k=") for _ in range(25)]
        self.assertEqual([len(set(kodlar)), {len(a) for a in kodlar}], [25, {22}])
        self.assertEqual([self.iste("gir", {"kod": a}, ev=True)[0] for a in (kodlar[-1], kodlar[-1], kodlar[10], kodlar[0])], [200, 400, 200, 400])
        self.assertEqual(self.r.kapici.giren, 0)  # Simge, bilgisayardaki pencerede yeni telefon gibi görünmesin.
        with mock.patch.object(u.time, "time", lambda a=time.time() + u.SIMGE_SURESI + 5: a):
            self.assertEqual(self.iste("gir", {"kod": kodlar[11]}, ev=True)[0], 400)
        kod = simge(tel).removeprefix("/#k=")
        self.iste("telefon_kes", {}, self.pc)  # Çıkarılan telefon saklı simge koduyla geri giremesin.
        self.assertEqual(self.iste("gir", {"kod": kod}, ev=True)[0], 400)

    def test_ozel_hat_taninir(self):
        self.assertTrue(u.ozel_hat("100.101.102.103"))
        self.assertFalse(u.ozel_hat("192.168.1.77"))
        self.assertFalse(u.ozel_hat("100.128.0.1"))

    def test_yanlis_denemeler_kilitler(self):
        k = self.r.kapici
        k.sifre_koy("dogru sifre 123")
        for _ in range(5):
            with self.assertRaisesRegex(u.Red, "yanlış"):
                k.sifreyle_gir("yanlis")
        with self.assertRaisesRegex(u.Red, "saniye"):
            k.sifreyle_gir("dogru sifre 123")
        k.bekle = 0
        k.kapi_bitis = time.time() + 60
        self.assertEqual(k.sifreyle_gir("dogru sifre 123"), k.v["telefon"])

    def test_grup_sohbeti_saklanir(self):
        def sor(ad, *a):
            if ad == "gpt":
                raise r.Bekle("kota")
            return ad + " cevabı"
        with mock.patch.object(s, "sor", side_effect=sor):
            no = self.iste("gonder", {"metin": "@sonnet @gpt @qwen4 fikrin?", "kip": "sohbet", "sef": "opus"}, self.pc)[1]["sohbet"]
            c = self.bekle(no)
        self.assertEqual(sorted(k for k, *_ in c["gecmis"]), ["Claude Sonnet", "Mutfak", "Qwen 3.5 4B", "Sen"])
        self.assertEqual(u.Mutfak().sohbet[no]["gecmis"], c["gecmis"])
        self.assertEqual(len(self.iste("durum", {"sohbet": no, "n": 3}, self.pc)[1]["sohbet"]["yeni"]), 1)

    def gonder(self, metin="yap", kip="is", **ek):
        kod, veri, _ = self.iste("gonder", {"metin": metin, "kip": kip, "sef": "opus", **ek}, self.pc)
        self.assertEqual(kod, 200, veri)
        return veri["sohbet"]

    def test_fotograf(self):
        gelen = []

        def sor(ad, istek, gecmis, ayar, klasor, fotolar, foto_yeri, sohbet, web):
            gelen.append((istek, [f.read_bytes() for f in fotolar], foto_yeri))
            return "gördüm"
        with mock.patch.object(s, "sor", side_effect=sor):
            no = self.gonder("", "sohbet", foto=[FOTO, FOTO])
            c = self.bekle(no)
        self.assertEqual(gelen, [("Bu fotoğrafa bak.", [JPEG, JPEG], u.SOHBETLER / no)])
        kim, metin, ek = c["gecmis"][0]
        self.assertEqual((kim, metin, len(ek["foto"]), c["baslik"]), ("Sen", "", 2, "Fotoğraf"))
        self.assertEqual(u.Mutfak().sohbet[no]["gecmis"], c["gecmis"])
        host, yol = f"127.0.0.1:{self.r.kapi}", f"/foto/{no}/{ek['foto'][0]}"
        for adres, anahtar, ev, beklenen in ((yol, self.pc, host, 200), (yol, "", host, 401), (yol, self.pc, "kotu.site", 404),
                                             (f"/foto/{no}/..%2f..%2fa.json", self.pc, host, 404), ("/foto/../a.json", self.pc, host, 404),
                                             (f"/foto/yok/{ek['foto'][0]}", self.pc, host, 404)):
            with self.subTest(adres=adres, ev=ev):
                b = http.client.HTTPConnection(host, timeout=5)
                b.request("GET", adres, headers={"Host": ev, "Cookie": f"salon={anahtar}"})
                y = b.getresponse()
                veri = y.read()
                b.close()
                self.assertEqual(y.status, beklenen)
                if beklenen == 200:
                    self.assertEqual((veri, y.getheader("Content-Type")), (JPEG, "image/jpeg"))
        for kotu in (["bozuk!"], [base64.b64encode(b"<svg onload=alert(1)>").decode()], [5], [FOTO] * 7, "x"):
            with self.subTest(kotu):
                self.assertEqual(self.iste("gonder", {"metin": "x", "kip": "sohbet", "sef": "opus", "foto": kotu}, self.pc)[0], 400)

    def test_yerele_gosterilen_fotograf_claudea_gitmez(self):
        with mock.patch.object(r, "sefe_sor", return_value=("şef", 0)) as sef, \
                mock.patch.object(r, "isciye_sor", return_value=("yerel", 0, False)) as isci:
            no = self.gonder("@gemma", "sohbet", foto=[FOTO])  # Yazı olmasa da seçilene gider, şefe değil.
            ad = self.bekle(no)["gecmis"][0][2]["foto"][0]
            sef.assert_not_called()
            self.assertEqual(isci.call_args[0][3], [u.SOHBETLER / no / ad])
            self.gonder("teşekkürler", "sohbet", sohbet=no)
            self.bekle(no)
            self.assertNotIn(".jpg", sef.call_args[0][0])
            self.gonder("@gemma kaç lira?", "sohbet", sohbet=no)
            self.bekle(no)
            self.assertEqual(isci.call_args[0][3], [u.SOHBETLER / no / ad])
        self.assertTrue(r.gizli(ad))  # Claude'un okuma yasağı bu ada göre işler.
        b = http.client.HTTPConnection("127.0.0.1", self.r.kapi, timeout=5)
        b.request("GET", f"/foto/{no}/{ad}", headers={"Cookie": f"salon={self.pc}"})
        self.assertEqual(b.getresponse().status, 200)
        b.close()
        self.assertEqual(self.iste("gonder", {"metin": "@gemma", "kip": "sohbet", "sef": "opus"}, self.pc)[0], 400)

    def test_beklenmeyen_hatada_tur_geri_alinabilir(self):
        with mock.patch.object(r, "sefe_sor", return_value=(json.dumps({"isler": [{"kime": "sonnet", "dosya": "a.txt", "gorev": "x"}] * 2}), 1)):
            no = self.gonder()
            c = self.bekle(no)
        asil, kez = r.gorevi_yurut, []

        def ikincide_patlar(*a):
            kez.append(1)
            if len(kez) == 2:
                raise RuntimeError("beklenmedik")
            return asil(*a)
        with mock.patch.object(r, "gorevi_yurut", ikincide_patlar), \
                mock.patch.object(r, "sefe_sor", side_effect=[("```\nx\n```", 1), r.Bekle("limit")]):
            self.iste("onay", {"sohbet": no, "no": c["plan"]["no"]}, self.pc)
            c = self.bekle(no)
        self.assertIn(["Mutfak", "Sorun: beklenmedik", {"ton": "kotu"}], c["gecmis"])
        self.assertTrue(any(ek and "geri" in ek[0] for _, _, *ek in c["gecmis"]))
        self.assertEqual(len(c["plan"]["isler"]), 1)

    def test_kilitli_anahtar_dosyasi_sifreyi_sifirlamaz(self):
        with mock.patch.object(Path, "read_text", side_effect=[PermissionError(), u.ANAHTARLAR.read_text("utf-8")]):
            self.assertEqual(u.Kapici().v["pc"], self.pc)

    def test_gpt_ile_antigravity_sirayla_konusur(self):
        ayni, en_cok, kilit = [0], [0], threading.Lock()

        def danis(model, istek, giris, **_):
            with kilit:
                ayni[0] += 1
                en_cok[0] = max(en_cok[0], ayni[0])
            time.sleep(0.2)
            ayni[0] -= 1
            return model
        with mock.patch.dict("sys.modules", advisors=mock.Mock(advise=danis)):
            c = self.bekle(self.gonder("@gpt @antigravity fikrin?", "sohbet"))
        self.assertEqual((en_cok[0], len(c["gecmis"])), (1, 3))

    def test_dusunurken_ve_sira_beklerken_durur(self):
        def dusun(istem, ayar, *a):
            while True:
                r.dur_bak(ayar)
                time.sleep(0.02)
        self.r.mutfak.sira["yerel"].acquire()  # Başka bir iş yerel modeli kullanıyor.
        self.addCleanup(self.r.mutfak.sira["yerel"].release)
        with mock.patch.object(r, "sefe_sor", side_effect=dusun):
            no = self.gonder("@opus @qwen4 fikrin?", "sohbet")
            self.assertEqual(self.iste("gonder", {"metin": "x", "kip": "sohbet", "sef": "opus", "sohbet": no}, self.pc)[0], 200)
            self.iste("dur", {"sohbet": no}, self.pc)
            c = self.bekle(no)
        self.assertEqual(c["gecmis"][1:], [["Mutfak", "Durduruldu."]])
        self.assertEqual([x["metin"] for x in c["sira"]], ["x"])

    def test_olmayan_turun_kalani_ve_geri_alma(self):
        proje = self.k / "p"
        proje.mkdir()
        (proje / "a.txt").write_text("eski", encoding="utf-8")
        i = {"kime": "sonnet", "dosya": "a.txt", "gorev": "x"}
        plan = json.dumps({"ozet": "tamam", "isler": [i, {**i, "dosya": "b.py", "test": "assert False"}, {**i, "dosya": "c.txt"}]})
        duzen = "<<<<<<< SEARCH\neski\n=======\nyeni\n>>>>>>> REPLACE"
        self.r.mutfak.secilen.add(str(proje))
        with mock.patch.object(r, "sefe_sor", side_effect=[(plan, 1), (duzen, 1), ("```\nx = 1\n```", 1), ("```\nx = 1\n```", 1),
                                                           ("rapor", 1)]) as sef:
            no = self.gonder(klasor=str(proje))
            c = self.bekle(no)
            self.assertIn("`a.txt` (değişecek): x\n", c["gecmis"][-1][1])
            self.assertIn("`b.py` (yeni dosya): x\n", c["gecmis"][-1][1])
            ayni = self.iste("durum", {"sohbet": no, "plan": c["plan"]["no"]}, self.pc)[1]["sohbet"]["plan"]
            self.assertEqual(ayni, {"no": c["plan"]["no"], "kimler": [i["kime"] for i in c["plan"]["isler"]], "kontrol": ""})
            self.iste("onay", {"sohbet": no, "no": c["plan"]["no"]}, self.pc)
            c = self.bekle(no)
        self.assertEqual((proje / "a.txt").read_text(encoding="utf-8"), "yeni")
        self.assertEqual([x["dosya"] for x in c["plan"]["isler"]], ["b.py", "c.txt"])
        self.assertTrue(c["plan"]["kalan"])
        self.assertEqual(c["gecmis"][-1], ["Claude Opus", "rapor"])
        for parca in ("b.py olmadı", "-eski\n+yeni"):  # Şef raporu kayda ve gerçek farka bakarak yazar.
            self.assertIn(parca, sef.call_args[0][0])
        tur = c["gecmis"][-2][2]["geri"]
        self.assertEqual(self.iste("durum", {"sohbet": no}, self.pc)[1]["sohbet"]["geri"], [tur])
        # Bekleyen plan sohbetle silinmez, şef cevap veremezse de kaybolmaz.
        with mock.patch.object(r, "sefe_sor", side_effect=r.Bekle("limit")):
            self.gonder("nasıl gitti?", "sohbet", sohbet=no)
            self.bekle(no)
            self.gonder("planı değiştir", sohbet=no)
            self.assertEqual(self.bekle(no)["plan"]["isler"], c["plan"]["isler"])
        self.assertEqual(self.iste("geri", {"sohbet": no, "tur": tur}, self.pc)[0], 200)
        self.assertEqual((proje / "a.txt").read_text(encoding="utf-8"), "eski")
        self.assertEqual(self.iste("geri", {"sohbet": no, "tur": tur}, self.pc)[0], 400)

    def test_takilan_isin_yanlis_testini_sef_duzeltir(self):
        """Devam et aynı planı yeniden çalıştırır: yanlış test düzelmezse tur her seferinde aynı yerde durur."""
        i = {"kime": "sonnet", "dosya": "b.py", "kisa": "x", "gorev": "x'i 14 yap", "test": "from b import x\nassert x == 14, x", "ek": [], "var": False}
        kod, soru = ("```\nx = 13\n```", 1), "Planda kalan ilk görev takıldı"

        def tur(no, plan, *cevaplar):
            with mock.patch.object(r, "sefe_sor", side_effect=cevaplar) as sef:
                self.assertEqual(self.iste("onay", {"sohbet": no, "no": plan}, self.pc)[0], 200)
                return self.bekle(no), sef.call_args[0][0]
        with mock.patch.object(s, "planla", return_value=("tamam", [dict(i)])):
            no = self.gonder("yap", "is")
            plan = self.bekle(no)["plan"]["no"]
        c, istem = tur(no, plan, kod, kod, ('Test yanlış.\n```json\n{"test": "assert ("}\n```', 1))
        for parca in (soru, "assert x == 14, x", "AssertionError: 13"):
            self.assertIn(parca, istem)
        self.assertEqual(c["plan"]["isler"], [i])  # Okunamayan düzeltme plana girmez, kullanıcı da bunu görür.
        self.assertRegex(c["gecmis"][-1][1], r"^Test yanlış\.\n\nŞefin planı okunamadı")
        yeni = {"gorev": "x'i 13 yap", "test": "from b import x\nassert x == 13, x"}
        c, _ = tur(no, c["plan"]["no"], kod, kod, (f"Testi düzelttim.\n\n```json\n{json.dumps({**yeni, 'dosya': 'c.py', 'kime': 'opus'})}\n```\n", 1))
        self.assertEqual(c["gecmis"][-2:], [["Claude Opus", "Testi düzelttim."], ["Mutfak", s.tr(
            "The stuck task ({0}) was corrected in the plan. Open it there to see what will run, then press Continue.", "b.py")]])
        self.assertEqual(c["plan"]["isler"], [{**i, **yeni}])  # Dosyası ve yapanı değişmez.
        self.assertEqual(u.Mutfak().sohbet[no]["plan"], c["plan"])  # Diskte de öyle.
        c, istem = tur(no, c["plan"]["no"], kod, ("Bitti.", 1))
        self.assertEqual((c["plan"], c["gecmis"][-1]), (None, ["Claude Opus", "Bitti."]))
        self.assertNotIn(soru, istem)

    def test_kapanan_restoran_kaldigi_yerden_surer(self):
        u.SOHBETLER.joinpath("x.json").write_text(json.dumps({
            "klasor": str(self.k), "gecmis": [["Sen", "yap"]], "suren": {
                "no": "7", "sef": "opus", "isler": [{"dosya": "b.py"}], "klasor": str(self.k), "yedek": "yedek/1",
                "degisen": {"a.py": "iz"}, "denenen": "b.py"}}), encoding="utf-8")
        c = u.Mutfak().sohbet["x"]
        self.assertEqual((c["plan"]["isler"], c["plan"]["kalan"], c["suren"]), ([{"dosya": "b.py"}], True, None))
        self.assertEqual(c["gecmis"][-1][2], {"geri": "7"})
        self.assertEqual(c["geri"]["7"]["degisen"], {"a.py": "iz"})

    def test_eklenti_dugmesi(self):
        self.assertEqual({e["ad"] for e in self.iste("ekip", {}, self.pc)[1]["eklentiler"]}, {"graphify", "ponytail", "caveman", "antialgorithm"})
        acik = {e["ad"]: e["acik"] for e in self.iste("eklenti", {"ad": "caveman", "acik": False}, self.pc)[1]["eklentiler"]}
        self.assertEqual((acik["caveman"], acik["ponytail"]), (False, True))
        self.assertEqual(r.eklenti(r.ayarlar(), "caveman"), "")
        self.assertEqual(self.iste("eklenti", {"ad": "yok"}, self.pc)[0], 400)

    def test_telefondan_yalnizca_bilinen_klasor(self):
        self.r.mutfak.secilen.add(str(self.k))
        tel, istek = self.r.kapici.v["telefon"], {"metin": "x", "kip": "sohbet", "sef": "opus"}
        with mock.patch.object(s, "sor", return_value="x"):
            self.assertEqual(self.iste("gonder", {**istek, "klasor": "C:\\Windows"}, tel)[0], 400)
            no = self.iste("gonder", {**istek, "klasor": str(self.k)}, tel)[1]["sohbet"]
            self.assertEqual(self.bekle(no)["klasor"], str(self.k))
        self.assertEqual([k["yol"] for k in self.iste("klasorler", {}, tel)[1]["klasorler"]], [str(self.k)])
        self.assertEqual(self.iste("klasor_koy", {"sohbet": no, "klasor": "C:\\Windows"}, tel)[0], 400)
        with mock.patch.object(u, "klasor_sor", return_value=str(self.k / "s").replace("\\", "/")):
            yeni = self.iste("klasor", {}, self.pc)[1]["klasor"]
        self.assertEqual(self.iste("klasor_koy", {"sohbet": no, "klasor": yeni}, tel)[0], 200)
        self.assertEqual(self.r.mutfak.sohbet[no]["klasor"], str(self.k / "s"))

    def test_uzun_cevap_sikistirilir(self):
        with mock.patch.object(s, "sor", return_value="uzun " * 5000):
            no = self.gonder("x", "sohbet")
            self.bekle(no)
        b = http.client.HTTPConnection("127.0.0.1", self.r.kapi, timeout=5)
        kok = f"127.0.0.1:{self.r.kapi}"
        b.request("POST", "/api/durum", json.dumps({"sohbet": no}), {"Origin": "http://" + kok, "Cookie": f"salon={self.pc}",
                                                                    "Content-Type": "application/json", "Accept-Encoding": "gzip, br"})
        y = b.getresponse()
        veri = y.read()
        b.close()
        self.assertEqual((y.getheader("Content-Encoding"), len(veri) < 2000), ("gzip", True))
        self.assertEqual(len(json.loads(gzip.decompress(veri))["sohbet"]["yeni"]), 2)

    def test_onaysiz_is_baslamaz(self):
        plan = json.dumps({"ozet": "tamam", "isler": [{"kime": "qwen4", "dosya": "m.py", "gorev": "x", "test": "import m\nassert m.x == 1"}]})
        with mock.patch.object(r, "sefe_sor", side_effect=[(plan, 1), ("Bitti.", 1)]), \
                mock.patch.object(r, "isciye_sor", return_value=("```\nx = 1\n```", 1, False)) as isci:
            no = self.iste("gonder", {"metin": "yap", "kip": "is", "sef": "opus"}, self.pc)[1]["sohbet"]
            self.r.mutfak.sohbet[no]["klasor"] = str(self.k / "p")
            c = self.bekle(no)
            (self.k / "p").mkdir(exist_ok=True)
            isci.assert_not_called()
            self.assertEqual(self.iste("onay", {"sohbet": no, "no": "eski"}, self.pc)[0], 400)
            self.assertEqual(self.iste("onay", {"sohbet": no, "no": c["plan"]["no"]}, self.pc)[0], 200)
            c = self.bekle(no)
        self.assertTrue(c["gecmis"][-2][1].startswith("Servis hazır"), c["gecmis"])
        self.assertEqual(c["gecmis"][-1], ["Claude Opus", "Bitti."])
        self.assertIsNone(c["plan"])
        self.assertFalse(self.r.mutfak.is_sirasi.locked())

    def test_bilgi_karti_herkeste_var(self):
        self.assertEqual((set(s.BILGI), set(s.IS_TARIFI)), (set(s.EKIP),) * 2)

    def test_efor_uyeye_yazilir(self):
        def koy(ad, seviye):
            return self.iste("efor", {"ad": ad, "seviye": seviye}, self.r.kapici.v["telefon"])[0]
        iz = self.iste("durum", {}, self.pc)[1]["ekip"]
        self.assertEqual([koy("yok", "low"), koy("qwen4", "low"), koy("antigravity", "max"), koy("opus", None), koy("opus", ["low"])], [400] * 5)
        self.assertEqual([koy("opus", "max"), koy("sonnet", "low"), koy("sonnet", "")], [200] * 3)
        self.assertEqual(r.ayarlar()["efor"], {"opus": "max"})
        self.assertNotEqual(self.iste("durum", {}, self.pc)[1]["ekip"], iz)  # Açık duran öteki ekranlar kendini yenilesin.
        ekip = {x["ad"]: x for x in self.iste("ekip", {}, self.pc)[1]["ekip"]}
        self.assertEqual([ekip[a]["efor"] for a in ("opus", "sonnet")] + [ekip["qwen4"]["seviye"]], ["max", "", []])

    def test_saglayici_topluca_kapanir(self):
        v = self.iste("uye", {"ad": "opus", "acik": False, "grup": True}, self.pc)[1]["ekip"]
        self.assertEqual({x["ad"] for x in v if not x["acik"]}, {"opus", "sonnet", "haiku"})
        v = self.iste("uye", {"ad": "opus", "acik": True, "grup": True}, self.pc)[1]["ekip"]
        self.assertTrue(all(x["acik"] for x in v))

    def test_kurulu_olmayan_uye_listede_yok(self):
        r.AYAR_DOSYASI.write_text('{"gizli_uyeler": ["gpt", "gemma"]}', encoding="utf-8-sig")  # PowerShell böyle kaydeder.
        ekip = {u["ad"] for u in self.iste("ekip", anahtar=self.pc)[1]["ekip"] if u["acik"]}
        self.assertEqual(ekip, set(s.EKIP) - {"gpt", "gemma"})

    def test_uye_ayarlardan_acilip_kapanir(self):
        def cevir(ad, acik, anahtar=self.pc):
            kod, v = self.iste("uye", {"ad": ad, "acik": acik}, anahtar)[:2]
            return kod, {u["ad"] for u in v["ekip"] if not u["acik"]} if kod == 200 else v["hata"]
        with mock.patch.object(s, "hesap_bak", side_effect=r.Bekle("aboneliği yok")) as hesap:
            self.assertEqual(cevir("gpt", False), (200, {"gpt"}))
            self.assertEqual(cevir("gemma", False, self.r.kapici.v["telefon"]), (200, {"gpt", "gemma"}))
            self.assertEqual(cevir("gemma", True), (200, {"gpt"}))  # Yerel üyenin hesabı yok, sorulmaz.
            self.assertEqual(cevir("gpt", True), (400, "GPT-6.3 Astra açılamadı: aboneliği yok"))
            hesap.side_effect = ["ChatGPT kotan dolu"]
            self.assertEqual(cevir("gpt", True), (200, set()))
        self.assertEqual(cevir("opus", False), (200, {"opus"}))
        self.assertEqual(cevir("sonnet", False)[0], 200)  # Claude'suz da çalışır.
        with mock.patch.object(s, "kurulu_olanlar", lambda: {"opus", "sonnet", "gemma"}):
            self.assertEqual(cevir("gemma", False), (400, "En az bir üye açık kalmalı."))
        self.assertEqual(cevir("yok", False)[0], 400)

    def test_eksikler_yalnizca_bilgisayardan_kurulur(self):
        with mock.patch.object(u.os, "startfile") as ac:
            self.assertEqual(self.iste("kur", anahtar=self.r.kapici.v["telefon"])[0], 403)
            ac.assert_not_called()
            self.assertEqual(self.iste("kur", anahtar=self.pc)[0], 200)
            ac.assert_called_once_with(u.KURUCU)

    def test_acilis_yalnizca_bilgisayardan_degisir(self):
        telefon = self.r.kapici.v["telefon"]
        self.assertEqual(self.iste("acilis", {"acik": True}, telefon)[0], 403)
        self.assertNotIn("acilis", self.iste("ekip", anahtar=telefon)[1])
        u.acilis.assert_not_called()
        self.assertIs(self.iste("acilis", {"acik": True}, self.pc)[1]["acilis"], False)  # Yanıt kaydın gerçek hali.
        self.assertEqual(u.acilis.call_args_list, [mock.call(True), mock.call()])

    def bildirimli(self, **ayar):
        """Bildirimi açık bir telefon bağlar; gönderilenler (ad, durum, link) olarak listeye düşer."""
        giden = []
        y = mock.patch.object(u.bildirim, "yolla", **(ayar or {"side_effect": lambda gizli, abone, *a: giden.append(a) or True}))
        y.start()
        self.addCleanup(y.stop)
        self.r.telefon(True)
        return giden

    def son_haber(self, no, giden):
        self.bekle(no)
        for t in self.r.yolda:
            t.join(5)
        haber, giden[:] = list(giden), []
        return haber

    def abone_ol(self, adres=test_bildirim.ABONE["endpoint"]):
        return self.iste("bildirim", {"abone": {**test_bildirim.ABONE, "endpoint": adres}}, self.r.kapici.v["telefon"], ev=True)

    def test_bildirim_acilir_ve_kapanir(self):
        giden, k = self.bildirimli(), self.r.kapici
        self.assertEqual(self.iste("bildirim", {"abone": test_bildirim.ABONE}, ev=True)[0], 401)
        self.assertEqual(self.abone_ol("https://kotu.site/x")[0], 400)
        self.assertEqual(giden, [])
        kod, veri, _ = self.abone_ol()
        self.assertEqual((kod, len(u.bildirim.coz(veri["anahtar"]))), (200, 65))
        self.assertEqual(giden, [("Junior AI Restaurant", "Bildirimler açık", f"http://127.0.0.2:{self.r.kapi}/")])
        self.assertEqual(self.abone_ol()[1], veri)  # Uygulama her açılışta tazeler; aynı telefona yeniden deneme gitmez.
        self.assertEqual((len(giden), len(k.v["aboneler"])), (1, 1))
        self.assertEqual(u.Kapici().v["aboneler"], k.v["aboneler"])
        self.assertEqual(self.iste("bildirim", {"kapat": test_bildirim.ABONE["endpoint"]}, k.v["telefon"], ev=True)[0], 200)
        self.assertEqual(k.v["aboneler"], [])
        self.abone_ol()
        self.iste("telefon_kes", {}, self.pc)  # Çıkarılan telefon sohbet adlarını görmeye devam etmesin.
        self.assertNotIn("aboneler", k.v)

    def test_gitmeyen_ilk_bildirim_nedeniyle_soylenir(self):
        self.bildirimli(side_effect=OSError("web.push.apple.com 403 BadJwtToken"))
        kod, veri, _ = self.abone_ol()
        self.assertEqual((kod, veri["hata"]), (400, "Bildirim gönderilemedi: web.push.apple.com 403 BadJwtToken"))
        u.bildirim.yolla.side_effect, u.bildirim.yolla.return_value = None, False
        self.assertEqual(self.abone_ol()[0], 400)
        self.assertNotIn("aboneler", self.r.kapici.v)

    def test_bildirimde_yalnizca_ad_ve_durum(self):
        giden = self.bildirimli()
        self.abone_ol()
        giden.clear()
        is_ = {"kime": "sonnet", "dosya": "a.txt", "gorev": "GIZLI GOREV"}
        plan, soru = json.dumps({"ozet": "GIZLI OZET", "isler": [is_]}), json.dumps({"ozet": "GIZLI SORU?", "isler": []})
        kotu = json.dumps({"ozet": "x", "isler": [{**is_, "dosya": "b.py", "test": "assert False"}]})

        def dene(cevaplar, metin="yap", kip="is", no=None):
            with mock.patch.object(r, "sefe_sor", side_effect=[c if isinstance(c, Exception) else (c, 1) for c in cevaplar]):
                no = self.gonder(metin, kip, **({"sohbet": no} if no else {}))
                haber = [self.son_haber(no, giden)]
                if (p := self.r.mutfak.sohbet[no]["plan"]) and len(cevaplar) > 1:
                    self.iste("onay", {"sohbet": no, "no": p["no"]}, self.pc)
                    haber.append(self.son_haber(no, giden))
            return no, haber
        no, haber = dene([plan, "```\nGIZLI\n```", "GIZLI RAPOR"], "Adisyon yaz")
        link = f"http://127.0.0.2:{self.r.kapi}/?s={no}"
        self.assertEqual(haber, [[("Adisyon yaz", "Plan onayını bekliyor", link)], [("Adisyon yaz", "İş bitti", link)]])
        self.assertEqual(dene([kotu, *["```\nx = 1\n```"] * 2, "rapor"])[1][1][0][1], "İş yarıda kaldı")
        for cevap, kip, durum in ((soru, "is", "Şef soru sordu"), (r.Bekle("limit"), "is", "Hata verdi"), ("GIZLI CEVAP", "sohbet", "Cevap hazır"),
                                  ("Hangisi?", "sohbet", "Şef soru sordu"), (r.Bekle("GIZLI"), "sohbet", "Hata verdi")):
            self.assertEqual(dene([cevap], "@opus sor", kip, no)[1], [[("Adisyon yaz", durum, link)]])
        self.assertEqual(dene(["tamam"], "şifre: hunter2", "sohbet")[1][0][0][0], "Bir sohbet")

    def test_ekrandaki_ve_durdurulan_sohbete_bildirim_gitmez(self):
        giden, tel = self.bildirimli(), self.r.kapici.v["telefon"]
        self.abone_ol()
        giden.clear()
        with mock.patch.object(s, "sor", return_value="cevap"):
            no = self.gonder("merhaba", "sohbet")
            self.assertEqual(len(self.son_haber(no, giden)), 1)
            self.iste("durum", {"sohbet": no, "bakiyor": True}, tel, ev=True)
            self.iste("durum", {"sohbet": no}, self.pc)  # Bilgisayar ekranında açık ama başında kimse yok; telefonu bozmaz.
            self.gonder("merhaba", "sohbet", sohbet=no)
            self.assertEqual(self.son_haber(no, giden), [])
            self.iste("durum", {}, tel, ev=True)  # Uygulamadan çıkıldı.
            self.gonder("merhaba", "sohbet", sohbet=no)
            self.assertEqual(len(self.son_haber(no, giden)), 1)

        def dusun(istem, ayar, *a):
            while True:
                r.dur_bak(ayar)
                time.sleep(0.02)
        with mock.patch.object(r, "sefe_sor", side_effect=dusun):
            for kip in ("sohbet", "is"):
                self.gonder("merhaba", kip, sohbet=no)
                self.iste("dur", {"sohbet": no}, self.pc)
                self.assertEqual(self.son_haber(no, giden), [])

    def test_bildirim_gitmezse_is_bozulmaz(self):
        self.bildirimli(return_value=True)
        self.abone_ol()
        u.bildirim.yolla.side_effect = OSError("bağlantı yok")
        with mock.patch.object(s, "sor", return_value="cevap"), mock.patch.object(u, "BEKLEMELER", (0, 0, 0)):
            no = self.gonder("merhaba", "sohbet")
            self.son_haber(no, [])
            self.assertEqual(self.r.mutfak.sohbet[no]["gecmis"][1:], [["Claude Opus", "cevap"], ["Mutfak", "Telefona bildirim gönderilemedi: bağlantı yok"]])
            self.assertEqual(u.bildirim.yolla.call_count, 4)
            u.bildirim.yolla.side_effect, u.bildirim.yolla.return_value = None, False  # Telefon uygulamayı silmiş.
            self.gonder("merhaba", "sohbet", sohbet=no)
            self.son_haber(no, [])
        self.assertEqual(self.r.kapici.v["aboneler"], [])

    def test_kapanan_restoran_acilinca_haber_verir(self):
        giden = self.bildirimli()
        self.abone_ol()
        giden.clear()
        u.SOHBETLER.joinpath("x.json").write_text(json.dumps({"baslik": "Yarım", "klasor": str(self.k), "gecmis": [["Sen", "yap"]], "suren": {
            "no": "7", "sef": "opus", "isler": [], "klasor": str(self.k), "yedek": "y", "degisen": {}}}), encoding="utf-8")
        with mock.patch.object(u, "ev_adresi", lambda: "127.0.0.3"):
            yeni = u.Restoran(0)
        self.addCleanup(lambda: [x.shutdown() or x.server_close() for x in (yeni.pc, yeni.ev, yeni.net) if x])
        for t in yeni.yolda:
            t.join(5)
        self.assertEqual([a[:2] for a in giden], [("Yarım", "İş yarıda kaldı")])

    def test_uygulama_dosyalari(self):
        def al(yol, anahtar=""):
            b = http.client.HTTPConnection("127.0.0.1", self.r.kapi, timeout=5)
            b.request("GET", yol, headers={"Cookie": "salon=" + anahtar})
            y = b.getresponse()
            try:
                return y.status, y.getheader("Content-Type"), y.read().decode(), y.getheader("Content-Security-Policy") or ""
            finally:
                b.close()
        self.iste("ad", {"ad": "Şule'nin Mutfağı"}, self.pc)
        self.assertEqual(al("/sw.js")[1:3], ("text/javascript; charset=utf-8", u.SW.read_text(encoding="utf-8")))
        self.assertEqual(json.loads(al("/manifest.json", self.pc)[2])["name"], "Şule'nin Mutfağı")
        self.assertEqual(json.loads(al("/manifest.json")[2])["name"], "Junior AI Restaurant")  # Girmeyen kişi adı öğrenemez.
        b = http.client.HTTPConnection("127.0.0.1", self.r.kapi, timeout=5)
        b.request("GET", json.loads(al("/manifest.json")[2])["icons"][0]["src"])  # Ana ekran simgesinin resmi; iPhone SVG tanımaz.
        y = b.getresponse()
        self.assertEqual((y.getheader("Content-Type"), y.read()[:4]), ("image/png", b"\x89PNG"))
        b.close()
        kod, tur, sayfa, kural = al("/?s=20261224-1")
        self.assertEqual((kod, tur, sayfa.count("<html")), (200, "text/html; charset=utf-8", 1))
        self.assertIn("worker-src 'self'; manifest-src 'self'", kural)
        self.assertEqual([al(y)[0] for y in ("/salon.json", "/sunucu.py", "/x?s=1", "/sw.js/x")], [404] * 4)

    def test_web_yalnizca_secili_bas_sefte(self):
        with mock.patch.object(s, "sor", return_value="cevap") as sor:
            for metin, web in (("Koşu oyunu nedir", {"opus": True}), ("@sonnet @gemma Koşu oyunu nedir", {"sonnet": False, "gemma": False}),
                               ("@opus @sonnet Koşu oyunu nedir", {"opus": True, "sonnet": False})):
                sor.reset_mock()
                self.bekle(self.gonder(metin, "sohbet"))
                self.assertEqual({c.args[0]: c.args[8] for c in sor.call_args_list}, web)

    def test_claude_bitince_baska_sef_yonetir(self):
        plan = json.dumps({"ozet": "tamam", "isler": [{"kime": "antigravity", "dosya": "a.txt", "gorev": "x"}]})
        with mock.patch.object(r, "disari_sor", side_effect=["Merhaba", plan, "```\nx\n```", "Rapor"]) as dis, \
                mock.patch.object(r, "sef_komutu", side_effect=AssertionError("Claude çağrıldı")):
            no = self.iste("gonder", {"metin": "kodum 4417", "kip": "sohbet", "sef": "antigravity"}, self.pc)[1]["sohbet"]
            self.assertEqual(self.bekle(no)["gecmis"][-1], ["Antigravity", "Merhaba"])
            self.iste("gonder", {"metin": "yaz", "kip": "is", "sef": "antigravity", "sohbet": no}, self.pc)
            c = self.bekle(no)
            self.assertIn("kodum 4417", dis.call_args[0][1])
            self.iste("onay", {"sohbet": no, "no": c["plan"]["no"]}, self.pc)
            self.assertEqual(self.bekle(no)["gecmis"][-1], ["Antigravity", "Rapor"])
        self.assertEqual({a.args[0] for a in dis.call_args_list}, {"agy"})

    def al(self, yol, **baslik):
        b = http.client.HTTPConnection("127.0.0.1", self.r.kapi, timeout=5)
        b.request("GET", yol, headers=baslik)
        y = b.getresponse()
        veri = y.read()
        b.close()
        return y.status, veri, y.headers

    def test_sonuc_telefonda_acilir(self):
        p = self.k / "oyun"
        (p / "web").mkdir(parents=True)
        for ad, metin in (("web/index.html", "<!DOCTYPE html><html><head><title>x</title></head></html>"), ("web/oyun.js", "let a=1"),
                          ("web/ses.mp3", "0123456789"), ("web/gizli.py", "x"), ("web/.env", "SIR=1"), ("web/salon.json", "{}"),
                          ("ust.txt", "ust"), ("ciro.py", "a = int(input('Ciro? '))\nprint('Toplam', a * 2)"), ("test_x.py", "")):
            (p / ad).write_text(metin, encoding="utf-8")
        m, tur = self.r.mutfak, {"klasor": str(p), "yedek": "y", "degisen": {"web/oyun.js": "", "ciro.py": "", "test_x.py": ""}}
        m.sohbet["a"] = {"baslik": "a", "klasor": str(p), "gecmis": [], "plan": None, "zaman": 1, "suren": None, "geri": {"t": tur}}
        m.sohbet["a"]["geri"] = {"eski": {**tur, "degisen": {"ciro.py": ""}}, "t": tur}
        self.assertEqual(self.iste("durum", {"sohbet": "a"}, self.pc)[1]["sohbet"]["acilir"],
                         {"t": ["web/index.html", "ciro.py"], "eski": []})
        del m.sohbet["a"]["geri"]["eski"]
        for dosya in ("ust.txt", "web/gizli.py", "../a.json", "web/.env"):
            self.assertEqual(self.iste("ac", {"sohbet": "a", "dosya": dosya}, self.pc)[0], 400)
            self.assertEqual(self.iste("calistir", {"sohbet": "a", "dosya": dosya}, self.pc)[0], 400)
        self.assertEqual(self.iste("ac", {"sohbet": "a", "dosya": "web/index.html"}, "yanlis")[0], 401)
        adres = self.iste("ac", {"sohbet": "a", "dosya": "web/index.html"}, self.pc)[1]["adres"]
        kok = adres.rpartition("/")[0]
        host = f"127.0.0.1:{self.r.kapi}"
        kod, veri, b = self.al(adres, Host=host)
        self.assertEqual((kod, veri.startswith(b"<!DOCTYPE html><html><head><script>")), (200, True))
        csp = b["Content-Security-Policy"]
        self.assertTrue(csp.startswith("sandbox allow-scripts "))
        self.assertNotIn("allow-same-origin", csp)
        self.assertNotIn("allow-top-navigation", csp)
        self.assertEqual(self.al(kok + "/oyun.js", Host=host)[1], b"let a=1")
        kod, veri, b = self.al(kok + "/ses.mp3", Host=host, Range="bytes=2-4")
        self.assertEqual((kod, veri, b["Content-Range"]), (206, b"234", "bytes 2-4/10"))
        for ad in ("gizli.py", ".env", "salon.json", "../ust.txt", "%2e%2e/ust.txt", "..%5cust.txt", "yok.js", "C:/Windows/win.ini"):
            self.assertEqual(self.al(f"{kok}/{ad}", Host=host)[0], 404, ad)
        self.assertEqual(self.al("/ac/" + "A" * 43 + "/index.html", Host=host)[0], 404)
        self.assertEqual(self.al(adres, Host="baska.site")[0], 404)
        self.assertEqual(self.iste("durum", {}, self.pc, Origin="null")[0], 403)  # Çerçevedeki sayfa komut veremez.
        v = self.iste("calistir", {"sohbet": "a", "dosya": "ciro.py"}, self.pc)[1]
        self.assertEqual((v["tamam"], v["girdi"]), (False, True))
        v = self.iste("calistir", {"sohbet": "a", "dosya": "ciro.py", "girdi": "21"}, self.pc)[1]
        self.assertEqual((v["tamam"], v["cikti"]), (True, "Ciro? Toplam 42"))
        self.r.acik_yerler = {k: (y, 0) for k, (y, _) in self.r.acik_yerler.items()}
        self.assertEqual(self.al(adres, Host=host)[0], 404)  # Süresi doldu.
        del m.sohbet["a"]["geri"]["t"]  # Geri alınan tur açılmaz.
        self.assertEqual(self.iste("ac", {"sohbet": "a", "dosya": "web/index.html"}, self.pc)[0], 400)

    def test_kota_bitince_yedek_sef(self):
        plan = json.dumps({"ozet": "tamam", "isler": [{"kime": "antigravity", "dosya": "a.txt", "gorev": "x"}]})
        bitti = json.dumps({"is_error": True, "result": "You've hit your session limit · resets 1:40pm (Europe/Istanbul)"})
        with mock.patch.object(r, "sef_komutu", return_value=["claude"]), mock.patch.object(r, "kos", return_value=(1, bitti, "")), \
                mock.patch.object(r, "disari_sor", side_effect=["Merhaba", plan, "```\nx\n```", "Rapor"]) as dis:
            c = self.bekle(self.gonder("selam", "sohbet"))  # Seçilmediyse kimse devralmaz.
            self.assertIn("Hakkı bitti", c["gecmis"][-1][1])
            self.assertEqual(self.iste("yedek_sef", {"ad": "yok"}, self.pc)[0], 400)
            self.assertEqual(self.iste("yedek_sef", {"ad": "antigravity"}, self.pc)[0], 200)
            no = self.gonder("selam", "sohbet")
            c = self.bekle(no)
            self.assertIn("Google'a gider", c["gecmis"][-2][1])
            self.assertEqual(c["gecmis"][-1], ["Antigravity", "Merhaba"])
            c = self.bekle(self.gonder("@opus sen söyle", "sohbet", sohbet=no))  # Adıyla istenenin yerine başkası konuşmaz.
            self.assertEqual((dis.call_count, c["gecmis"][-1][0]), (1, "Mutfak"))
            self.bekle(self.gonder("bak", "sohbet", sohbet=no, foto=[FOTO]))
            self.assertEqual(dis.call_count, 1)
            c = self.bekle(self.gonder("yap", "is", sohbet=no))
            self.assertEqual(c["plan"]["sef"], "antigravity")
            c["plan"].update(sef="opus", isler=[{**c["plan"]["isler"][0], "kime": "sonnet"}])  # Hak iş sürerken biterse.
            self.iste("onay", {"sohbet": no, "no": c["plan"]["no"], "sef": "opus"}, self.pc)
            c = self.bekle(no)
        self.assertIn("Yazan: Antigravity", str(c["gecmis"]))
        self.assertEqual(c["gecmis"][-1], ["Antigravity", "Rapor"])

    def test_kalan_plani_yeni_sef_devralir(self):
        isler = [{"kime": "opus", "dosya": "a.txt", "kisa": "x", "gorev": "x", "test": "", "ek": [], "var": False}]
        with mock.patch.object(s, "planla", return_value=("tamam", isler)):
            no = self.gonder("yap", "is")
            c = self.bekle(no)
        with mock.patch.object(r, "disari_sor", side_effect=["```\nx\n```", "Rapor"]), \
                mock.patch.object(r, "sef_komutu", side_effect=AssertionError("Claude çağrıldı")):
            self.iste("onay", {"sohbet": no, "no": c["plan"]["no"], "sef": "antigravity"}, self.pc)
            c = self.bekle(no)
        self.assertEqual(c["gecmis"][-1], ["Antigravity", "Rapor"])
        self.assertIn("Yazan: Antigravity", str(c["gecmis"]))

    def test_gorev_baska_uyeye_verilir(self):
        isler = [{"kime": "opus", "dosya": f"{a}.txt", "kisa": "x", "gorev": "x", "test": "", "ek": [], "var": False} for a in "ab"]
        with mock.patch.object(s, "planla", return_value=("tamam", isler)):
            no = self.gonder("yap", "is")
            plan = self.bekle(no)["plan"]["no"]

        def ver(sira, kime, p=plan):
            return self.iste("gorev_ver", {"sohbet": no, "no": p, "sira": sira, "kime": kime}, self.pc)[0]
        self.assertEqual([ver(0, "yok"), ver(2, "sonnet"), ver(-1, "sonnet"), ver(True, "sonnet"), ver(0, "sonnet", "eski")], [400] * 5)
        self.assertEqual((ver(0, "gpt"), ver(None, "qwen4"), ver(0, "antigravity"), ver(1, "sonnet")), (200,) * 4)
        v = self.iste("durum", {"sohbet": no, "n": 0, "plan": plan}, self.pc)[1]["sohbet"]["plan"]
        self.assertEqual(v, {"no": plan, "kimler": ["antigravity", "sonnet"], "kontrol": ""})
        self.assertEqual((ver("kontrol", "yok"), ver("kontrol", "gemma"), ver("kontrol", ""), ver("kontrol", "gpt")), (400, 200, 200, 200))
        self.assertEqual(self.iste("durum", {"sohbet": no, "n": 0, "plan": plan}, self.pc)[1]["sohbet"]["plan"]["kontrol"], "gpt")
        self.assertEqual([i["kime"] for i in u.Mutfak().sohbet[no]["plan"]["isler"]], ["antigravity", "sonnet"])  # Diskte de öyle.
        onay = {"sohbet": no, "no": plan, "sef": "antigravity"}
        self.assertEqual(self.iste("onay", {**onay, "kimler": ["opus", "opus"]}, self.pc)[0], 400)
        with mock.patch.object(r, "disari_sor", side_effect=["```\nx\n```", "Rapor"]), \
                mock.patch.object(r, "sefe_sor", return_value=("```\ny\n```", 1)) as claude:
            self.assertEqual(self.iste("onay", {**onay, "kimler": ["antigravity", "sonnet"]}, self.pc)[0], 200)
            c = self.bekle(no)
        self.assertIn("a.txt hazır. Yazan: Antigravity", str(c["gecmis"]))
        self.assertIn("b.txt hazır. Yazan: Claude Sonnet", str(c["gecmis"]))  # Şef değişse de elle seçilen kalır.
        self.assertEqual(c["gecmis"][-1][0], "GPT-6.3 Astra")  # Son kontrolü seçilen üye yapar.

    def asamali(self, cevaplar, roller, **ek):
        """Cevapları sırayla verir; (sohbet, {sırayla çağrılan model: istemi}) döndürür. Cevap hata ise yükseltir."""
        self.sorulan, cevaplar = [], iter(cevaplar)

        def sef(istem, ayar, *a, **k):
            self.sorulan.append((ayar["sef"], istem, a[1] if len(a) > 1 else None, k.get("web", a[3] if len(a) > 3 else True)))
            cevap = next(cevaplar)
            if isinstance(cevap, Exception):
                raise cevap
            return cevap, 1
        y = mock.patch.object(r, "sefe_sor", sef)
        y.start()
        self.addCleanup(y.stop)
        no = self.gonder("menüyü yaz", "is", roller=roller, **ek)
        return no, self.bekle(no)

    def test_asamalar_ayri_uyelerde(self):
        hafif = json.dumps({"ozet": "Tek iş.", "isler": [{"kime": "sonnet", "dosya": "a.txt", "kisa": "Menü gelir", "gorev": "KISA", "test": ""}]})
        uzun = json.dumps({"isler": [{"gorev": "UZUN PROMPT", "test": ""}]})
        no, c = self.asamali(["Çorba 90 TL.", hafif, uzun, "```\nx\n```", "Rapor"],
                             {"arastirma": "antigravity", "plan": "antigravity", "prompt": "", "kontrol": "gpt"})
        self.assertEqual([x[0] for x in self.sorulan], ["agy", "agy", "opus"])
        self.assertEqual([x[3] for x in self.sorulan], [True, False, False])  # Araştırma bitti; kimse yeniden internete çıkmaz.
        self.assertEqual([k for k, *_ in c["gecmis"]], ["Sen", "Antigravity", "Antigravity", "Mutfak"])
        self.assertIn("Çorba 90 TL.", c["gecmis"][1][1])
        self.assertIn("Promptları Claude Opus yazdı.", c["gecmis"][3][1])
        self.assertTrue(all("Çorba 90 TL." in x[1] for x in self.sorulan[1:]))
        self.assertIn("KISA", self.sorulan[2][1])
        plan = c["plan"]
        self.assertEqual((plan["sef"], plan["kontrol"], plan["isler"][0]["gorev"], plan["isler"][0]["kisa"]), ("opus", "gpt", "UZUN PROMPT", "Menü gelir"))
        self.iste("onay", {"sohbet": no, "no": plan["no"], "sef": "opus", "kimler": ["sonnet"]}, self.pc)
        c = self.bekle(no)
        self.assertEqual([x[0] for x in self.sorulan[3:]], ["sonnet", r.GPT])
        self.assertEqual(c["gecmis"][-1], ["GPT-6.3 Astra", "Rapor"])

    def test_duzeltirken_yeniden_arastirilmaz(self):
        plan, rol = json.dumps({"ozet": "Tek iş.", "isler": [{"kime": "sonnet", "dosya": "a.txt", "gorev": "x", "test": ""}]}), {"arastirma": "antigravity"}
        no, c = self.asamali(["NOT BİR", plan], rol)
        self.assertEqual(c["plan"]["arastirma"], ["Antigravity", "NOT BİR"])
        c = self.asamali([plan], rol, sohbet=no)[1]
        self.assertEqual([(x[0], x[3]) for x in self.sorulan], [("opus", True)])  # Yeni bir şey sorulduysa planı yapan bakabilir.
        self.assertEqual(self.sorulan[0][1].count("<arastirma>\nNOT BİR"), 1)
        self.assertNotIn('"arastirma"', self.sorulan[0][1])
        self.assertIn("yeniden araştırılmadı", str(c["gecmis"]))
        self.asamali(["NOT İKİ", plan], {"arastirma": "sonnet"}, sohbet=no, foto=[FOTO])  # Yeni fotoğrafa bakılması gerekir.
        self.assertEqual([x[0] for x in self.sorulan], ["sonnet", "opus"])
        self.iste("vazgec", {"sohbet": no}, self.pc)
        self.asamali(["NOT ÜÇ", plan], rol, sohbet=no)
        self.assertEqual([x[0] for x in self.sorulan], ["agy", "opus"])

    def test_promptlar_yazilamazsa_plan_kalir(self):
        hafif = json.dumps({"ozet": "Tek iş.", "isler": [{"kime": "sonnet", "dosya": "a.txt", "gorev": "KISA", "test": ""}]})
        for hata in (r.Bekle("kapalı"), r.Durdu("Durduruldu.")):
            c = self.asamali([hafif, hata], {"prompt": "gpt"})[1]
            self.assertEqual((c["plan"]["isler"][0]["gorev"], c["plan"]["sef"]), ("KISA", "opus"))
            self.assertIn("Plan duruyor" if type(hata) is r.Bekle else "Durduruldu.", c["gecmis"][-1][1])
        soru = '{"ozet": "Hangi menü?", "isler": []}'
        self.assertEqual(self.asamali([soru], {"prompt": "gpt"})[1]["gecmis"][-1], ["Claude Opus", "Hangi menü?"])  # Soruya prompt yazılmaz.

    def test_asamada_hak_biterse_yedek_gecer(self):
        plan = json.dumps({"ozet": "Tek iş.", "isler": [{"kime": "sonnet", "dosya": "a.txt", "gorev": "x", "test": ""}]})
        self.iste("yedek_sef", {"ad": "sonnet"}, self.pc)
        c = self.asamali([r.KotaBitti("bitti"), "NOT", plan], {"arastirma": "antigravity"})[1]
        self.assertEqual([x[0] for x in self.sorulan], ["agy", "sonnet", "opus"])
        self.assertIn("Anthropic'e gider", c["gecmis"][1][1])
        self.assertEqual((c["gecmis"][2][0], c["plan"]["sef"]), ("Claude Sonnet", "opus"))  # Yalnızca o aşamayı devralır.

    def test_asama_fotografi_gorene_gider(self):
        plan = json.dumps({"ozet": "Tek iş.", "isler": [{"kime": "sonnet", "dosya": "a.txt", "gorev": "x", "test": ""}]})
        c = self.asamali(["Fotoğrafta menü var.", plan], {"arastirma": "sonnet", "plan": "gpt", "prompt": "gpt"}, foto=[FOTO])[1]
        self.assertTrue(c["plan"])
        self.assertEqual([(x[0], "fotoğraf ekledi, önce Read" in x[1], bool(x[2])) for x in self.sorulan], [("sonnet", True, True), (r.GPT, False, False)])
        c = self.asamali([], {"arastirma": "gpt", "plan": "gpt"}, foto=[FOTO])[1]  # Kimse göremiyorsa boşuna araştırılmaz.
        self.assertEqual((self.sorulan, c["plan"]), ([], None))
        self.assertIn("fotoğraf göremiyor", c["gecmis"][-1][1])

    def test_gecersiz_asama_baslamaz(self):
        self.iste("uye", {"ad": "gemma", "acik": False}, self.pc)
        for roller in ({"plan": "gemma"}, {"plan": "yok"}, {"servis": "opus"}, {"arastirma": "qwen4"}, ["plan"], {"plan": ["opus"]}):
            kod, v, _ = self.iste("gonder", {"metin": "yap", "kip": "is", "sef": "opus", "roller": roller}, self.pc)
            self.assertEqual(kod, 400, roller)
        self.assertEqual(self.r.mutfak.sohbet, {})
        with mock.patch.object(s, "sor", return_value="cevap"):  # Sohbet kipinde aşama yoktur.
            self.assertEqual(self.bekle(self.gonder("selam", "sohbet", roller={"plan": "gemma"}))["gecmis"][-1], ["Claude Opus", "cevap"])

    def test_secilen_sohbet_okunur_ve_degismez(self):
        with mock.patch.object(s, "sor", return_value="cevap"):
            bir, iki = (self.gonder(f"{ad} sohbetin konusu", "sohbet") for ad in ("birinci", "ikinci"))
            self.bekle(bir)
            self.bekle(iki)
        dosya = u.SOHBETLER / f"{bir}.json"
        once = dosya.read_bytes(), dosya.stat().st_mtime_ns

        def dene(metin, kip, **ek):
            with mock.patch.object(r, "sefe_sor", return_value=('{"ozet": "ne?", "isler": []}', 1)) as sef, \
                    mock.patch.object(r, "isciye_sor", return_value=("yerel", 1, False)) as isci:
                no = self.gonder(metin, kip, **ek)
                c = self.bekle(no)
            return no, c["gecmis"][-2], " ".join(a[0][0] for a in sef.call_args_list), " ".join(a[0][1] for a in isci.call_args_list)
        yeni, mesaj, istem, _ = dene("özetle", "sohbet", oku=bir)
        self.assertEqual(mesaj, ["Sen", "özetle", {"oku": {"ad": "birinci sohbetin konusu", "kime": "Claude Opus", "disari": True}}])
        self.assertIn("Sen: birinci sohbetin konusu", istem)
        self.assertNotIn("ikinci", istem)
        _, mesaj, istem, _ = dene("işi yap", "is", sohbet=yeni, oku=bir)
        self.assertIn("Sen: birinci sohbetin konusu", istem)
        self.assertTrue(mesaj[2]["oku"]["disari"])
        _, mesaj, istem, yerel = dene("@gemma özetle", "sohbet", sohbet=yeni, oku=bir)  # Bilgisayardan çıkmaz.
        self.assertEqual((mesaj[2]["oku"]["kime"], mesaj[2]["oku"]["disari"], istem), ("Gemma 3 4B", False, ""))
        self.assertIn("Sen: birinci sohbetin konusu", yerel)
        _, mesaj, istem, _ = dene("peki?", "sohbet", sohbet=yeni)  # Seçilmediyse okunmaz.
        self.assertEqual(len(mesaj), 2)
        self.assertNotIn("Sen: birinci sohbetin konusu", istem)
        self.assertEqual((dosya.read_bytes(), dosya.stat().st_mtime_ns), once)
        sayi = len(self.r.mutfak.sohbet)
        for metin, ek in (("x", {"oku": yeni, "sohbet": yeni}), ("x", {"oku": "yok"}), ("x", {"oku": ["a"]}), ("@gpt özetle", {"oku": bir})):
            self.assertEqual(self.iste("gonder", {"metin": metin, "kip": "sohbet", "sef": "opus", **ek}, self.pc)[0], 400, ek)
        self.assertEqual(len(self.r.mutfak.sohbet), sayi)

    def test_isim_kurulumda_sorulur(self):
        self.assertEqual(self.iste("ekip", anahtar=self.pc)[1]["ad"], "")  # Sayfa boş görünce sorar.
        self.assertEqual(self.iste("ad", {"ad": " \n "}, self.pc)[0], 400)
        self.assertEqual(self.iste("ad", {"ad": "x"}, self.r.kapici.v["telefon"])[0], 403)
        self.assertEqual(self.iste("ad", {"ad": " Şule'nin\n Mutfağı "}, self.pc)[1], {"ad": "Şule'nin Mutfağı"})
        self.assertEqual(self.iste("eklenti", {"ad": "caveman", "acik": False}, self.pc)[0], 200)
        self.assertEqual(self.iste("ekip", anahtar=self.pc)[1]["ad"], "Şule'nin Mutfağı")
        # Seçilmeyen ayar dosyaya yazılmaz; yoksa yeni sürümün varsayılanı eskiye takılır.
        self.assertEqual(set(json.loads(r.AYAR_DOSYASI.read_text(encoding="utf-8"))), {"ad", "eklentiler", "dil"})

    def test_funnel_izni_adresiyle_soylenir(self):
        bekliyor = "import time; print('Funnel is not enabled on your tailnet.\\nhttps://login.tailscale.com/f/funnel?node=abc', flush=True); time.sleep(9)"
        asil = subprocess.run
        with mock.patch.object(subprocess, "run", lambda komut, **k: asil([sys.executable, "-c", bekliyor], **{**k, "timeout": 1})), \
                self.assertRaisesRegex(u.Red, r"onayla.*https://login\.tailscale\.com/f/funnel\?node=abc$"):
            u.tailscale("funnel")
        with mock.patch.object(u, "TAILSCALE_EXE", self.k / "yok.exe"), self.assertRaisesRegex(u.Red, "kurulu değil"):
            u.tailscale("status")


class Karekod(unittest.TestCase):
    def test_duzeltme_baytlari(self):
        veri = [32, 91, 11, 120, 209, 114, 220, 77, 67, 64, 236, 17, 236, 17, 236, 17]  # "HELLO WORLD", 1-M; bilinen örnek.
        self.assertEqual(u.karekod.duzeltme(veri, 10), [196, 35, 39, 119, 235, 215, 231, 226, 93, 23])

    def test_cizim(self):
        for uzunluk, boy in ((1, 21), (17, 21), (18, 25), (32, 25), (53, 29), (78, 33), (106, 37), (134, 41)):
            m = u.karekod.matris("x" * uzunluk)
            self.assertEqual({len(m), *map(len, m)}, {boy}, uzunluk)
        with self.assertRaises(ValueError):
            u.karekod.matris("x" * 135)
        # Bu çizimi bağımsız bir okuyucu (OpenCV) doğru okudu; değişirse yeniden okutmadan geçme.
        m = "\n".join(u.karekod.matris("https://ev.ornek.ts.net/#k=0123456789abcdefABCDEF"))
        self.assertEqual(hashlib.sha256(m.encode()).hexdigest(), "4db5d80b282134ebfbaf7a97a8f919fe7c7f95e9abae026c094115dc27238a49")


class Pencere(unittest.TestCase):
    def setUp(self):
        g = tempfile.TemporaryDirectory()
        self.addCleanup(g.cleanup)
        y = mock.patch.object(r, "AYAR_DOSYASI", Path(g.name) / "ayar.json")  # main() dili yazar.
        y.start()
        self.addCleanup(y.stop)

    def test_restoran_pencere_kapanana_dek_acik_kalir(self):
        saat, rst = [0], mock.MagicMock()
        rst.mutfak.durum = {}

        def uyu(sure):
            saat[0] += sure
        with mock.patch.object(u, "Restoran", return_value=rst), mock.patch.object(u, "pencere_ac") as ac, \
                mock.patch.object(u, "pencere_acik", lambda: 10 < saat[0] < 500), \
                mock.patch.object(u, "time", mock.Mock(time=lambda: saat[0], sleep=uyu)):
            u.main()  # Başlatılan Edge süreci hemen bitse de pencere 500. saniyeye kadar açık.
        ac.assert_called_once()
        self.assertTrue(500 < saat[0] < 510, saat[0])

    def test_kapanirken_yoldaki_bildirim_beklenir(self):
        saat, rst = [0], mock.MagicMock()
        rst.mutfak.durum, rst.yolda = {}, [mock.Mock(is_alive=lambda: saat[0] < 90)]
        with mock.patch.object(u, "Restoran", return_value=rst), mock.patch.object(u, "pencere_ac"), \
                mock.patch.object(u, "pencere_acik", lambda: False), \
                mock.patch.object(u, "time", mock.Mock(time=lambda: saat[0], sleep=lambda sn: saat.__setitem__(0, saat[0] + sn))):
            u.main()
        self.assertEqual(saat[0], 90)

    def test_zaten_aciksa_ikinci_kez_acilmaz(self):
        with tempfile.TemporaryDirectory() as g, mock.patch.object(u, "Restoran", side_effect=OSError("kapı dolu")), \
                mock.patch.object(u, "ANAHTARLAR", Path(g) / "a.json"), mock.patch.object(u, "pencere_ac") as ac, \
                mock.patch.object(u, "pencere_one_al", return_value=True) as one:
            u.ANAHTARLAR.write_text('{"pc": "x"}', encoding="utf-8")
            u.main(acilista=True)
            one.assert_not_called()  # Bilgisayar açılırken kimsenin önüne pencere atlamasın.
            u.main()
            one.assert_called_once()
            ac.assert_not_called()
            one.return_value = False  # Pencere kapanmış, iş bitsin diye restoran hâlâ açık.
            u.main()
            ac.assert_called_once_with(u.KAPI, "x")

    def test_acilis_kaydi(self):
        yer = r"Software\Junior AI Restaurant deneme"
        self.addCleanup(lambda: winreg.DeleteKey(winreg.HKEY_CURRENT_USER, yer))
        with mock.patch.object(u, "ACILIS", (yer, "x")):
            self.assertEqual([u.acilis(), u.acilis(False), u.acilis(True), u.acilis()], [False, False, True, True])
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, yer) as k:
                komut = winreg.QueryValueEx(k, "x")[0]
            self.assertEqual([u.acilis(False), u.acilis()], [False, False])
        self.assertTrue(komut.endswith("salon.py acilis") or komut.endswith('salon.py" acilis'), komut)
        # Kayıtlı komut restoranı "acilis" ile başlatmalı; yoksa zaten açıkken pencere öne atlar.
        with tempfile.TemporaryDirectory() as g, mock.patch.object(subprocess, "Popen") as ac, \
                mock.patch.object(sys, "argv", ["salon.py", "acilis"]), \
                mock.patch.multiple(u.guncelle, ADRES="", YER=Path(g)), self.assertRaises(SystemExit):
            runpy.run_path(str(r.BURASI / "salon.py"), run_name="__main__")
        self.assertEqual(ac.call_args[0][0][1:], [str(r.BURASI / "sunucu.py"), "acilis"])


@unittest.skipUnless(importlib.util.find_spec("graphify"), "graphify kurulu değil")
class Harita(unittest.TestCase):
    def test_kod_haritasi(self):
        with tempfile.TemporaryDirectory() as k:
            proje, cikti = Path(k, "p"), Path(k, "h")
            proje.mkdir()
            (proje / "hesap.py").write_text("def topla(a, b):\n    return a + b\n\n\ndef hepsi(l):\n    return topla(*l)\n")
            (proje / "json.py").write_text("raise SystemExit('projedeki dosya calisti')\n")
            istek = [("initialize", {"protocolVersion": "2025-06-18"}), ("tools/list", {}), ("yok", {})]
            istek += [("tools/call", {"name": "ara", "arguments": {"komut": a, "ad": b}})
                      for a, b in (("callers", "topla"), ("def", "--help"), ("sil", "x"))]
            girdi = "".join(json.dumps({"jsonrpc": "2.0", "id": n, "method": a, "params": b}) + "\n" for n, (a, b) in enumerate(istek))
            y = subprocess.run([sys.executable, str(r.BURASI / "harita.py"), str(proje), str(cikti)], input=girdi, cwd=proje,
                               capture_output=True, encoding="utf-8", timeout=100)
            c = [json.loads(x) for x in y.stdout.splitlines()]
            self.assertEqual(len(c), 6, y.stderr)
            self.assertEqual(c[1]["result"]["tools"][0]["name"], "ara")
            self.assertIn("error", c[2])
            self.assertIn("hepsi", c[3]["result"]["content"][0]["text"])
            self.assertTrue(c[4]["result"]["isError"] and c[5]["result"]["isError"])
            self.assertEqual(sorted(x.name for x in proje.iterdir()), ["hesap.py", "json.py"])


if __name__ == "__main__":
    unittest.main()
