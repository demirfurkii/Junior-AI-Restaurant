"""Kendini güncelleme. İnternete çıkmaz, restoranı açmaz; yalnızca geçici klasöre yazar."""
import hashlib
import io
import json
import msvcrt
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import guncelle as g
import sunucu
import test_restoran  # noqa: F401  (konsol UTF-8 ayarı)

# Yalnızca bu testin anahtarı; yayın anahtarıyla ilgisi yok.
N = int(("f20398c98328844d24def0ceff399cf6316bb14686fb46478976e63aeb1fe203f07b2fe83e8d1e8afb3b0e2aec03d10df732"
         "f49d348f1c82ad722dc5641999bc0c8c778325aa0f58baf961680af89636b5f2fb7a40c0e0ffdd6c689654bedcb64130cd7f"
         "812cbdc4ee7a6c33ab346f5f35293062d68e826e6baf2b4ad15cd863"), 16)
D = int(("75dfaa9afb76d079826bd37dfe716131c8005be7adf6d4d422eff652dc123b530fddf0077defdde0735ce019a7ba7428092e"
         "9855b933baff2adb61cfb26185ae4f30c7f0daf791075931badbb1958ddaf4526515e633057891f91894647e6f4917b19c2a"
         "5ac878212d0ba84c4f57fad4e84ce835bb4b05f463f3b64b1549e69"), 16)
OPENSSL = ("0a8ef22ef296f614136187cbeaa2bb73bde8607a8da8006c2e7704809f78e94aeba5bb6da15fa83832cab4d0f5a6e7a11a6c"
         "f8e8c7b3587ad0262e7caec86ae440b5d2ff615114a1b758f28acffc8801da618ddd768e27a88294ce8bde1fc3df2861be40"
         "2bb9c3b423f8d1f674b51610e7fe9536da9ede7bc2b62d606799f250")


class Guncelleme(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.k, self.saglam, self.inen, self.acilan = Path(t.name, "Çığ ev"), True, [], []
        self.surec, yer = mock.Mock(), self.k / ".junior/guncelleme"
        self.benim = {"restoran/ayar.json": "ayarım", "restoran/salon.json": "girişim", "restoran/sohbetler/a.json": "sohbetim"}
        self.koy({"restoran/surum.json": '{"no": 1, "not": "ilk"}', "restoran/salon.py": "eski", **self.benim})
        y = mock.patch.multiple(g, KOK=self.k, YER=yer, SURUYOR=yer / "suruyor", ADRES="https://yayin/", N=N, indir=self.indir,
                                acik=lambda: False, pencere_ac=lambda no: None, baslat=self.baslat, calisiyor=lambda s: self.saglam)
        y.start()
        self.addCleanup(y.stop)
        self.yayinla(2)

    def koy(self, dosyalar):
        for ad, metin in dosyalar.items():
            (self.k / ad).parent.mkdir(parents=True, exist_ok=True)
            (self.k / ad).write_text(metin, encoding="utf-8")

    def oku(self, ad):
        return (self.k / ad).read_text(encoding="utf-8")

    def yayinla(self, no, kod="yeni"):
        dosyalar = {"restoran/ek.py": "ek", "restoran/salon.py": kod, "restoran/surum.json": json.dumps({"no": no, "not": "n"})}
        with zipfile.ZipFile(z := io.BytesIO(), "w") as p:
            for ad, metin in dosyalar.items():
                p.writestr("Junior-AI-Restaurant/" + ad, metin)
        bilgi = json.dumps({"no": no, "ozet": hashlib.sha256(z.getvalue()).hexdigest()}).encode()
        self.yayin = {"surum.txt": bilgi + b"\n%x\n" % pow(g.blok(bilgi), D, N), g.ZIP: z.getvalue()}

    def indir(self, ad, sure):
        self.inen.append(ad)
        if isinstance(self.yayin, Exception):
            raise self.yayin
        return self.yayin[ad]

    def baslat(self, arg):
        self.acilan.append(self.oku("restoran/salon.py"))
        return self.surec

    def ac(self, *arg):
        """Simgeye basılmış gibi. Açılan sürümün kodunu döndürür; kullanıcının dosyaları hiçbir durumda değişmemeli."""
        self.acilan.clear()
        self.inen.clear()
        g.ac(list(arg))
        self.assertEqual({ad: self.oku(ad) for ad in self.benim}, self.benim)
        return list(self.acilan)

    def test_yeni_surum_kurulur(self):
        self.assertEqual(self.ac(), ["yeni"])
        self.assertEqual((g.surum()["no"], g.surum()["hata"], self.oku("restoran/ek.py")), (2, "", "ek"))
        self.assertFalse(g.SURUYOR.exists())
        self.assertEqual((self.ac(), self.inen), (["yeni"], ["surum.txt"]))  # Aynı sürüm bir daha inmez.
        self.yayinla(1, "daha eski")
        self.assertEqual(self.ac(), ["yeni"])

    def test_acilmayan_surumden_donulur(self):
        self.saglam = False
        self.assertEqual(self.ac(), ["yeni", "eski"])
        self.surec.kill.assert_called_once()
        self.assertEqual((g.surum()["no"], g.surum()["hata"]), (1, "Sürüm 2 bu bilgisayarda açılmadı."))
        self.saglam = True
        self.assertEqual((self.ac(), self.inen), (["eski"], ["surum.txt"]))  # Her açılışta yeniden denemez.
        self.assertIn("Sürüm 2", g.surum()["hata"])
        self.yayinla(3, "düzeltilmiş")
        self.assertEqual((self.ac(), g.surum()["hata"]), (["düzeltilmiş"], ""))

    def test_acilmayan_surum_ertesi_gun_yeniden_denenir(self):
        self.saglam = False
        self.ac()
        self.saglam = True
        with mock.patch.object(g.time, "time", return_value=g.time.time() + 90000):
            self.assertEqual(self.ac(), ["yeni"])

    def test_yarida_kesilen_guncelleme(self):
        with mock.patch.object(g, "baslat", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            g.ac([])  # Dosyalar değişti, yeni sürüm daha açılmadan bilgisayar kapandı.
        self.assertEqual((self.oku("restoran/salon.py"), g.SURUYOR.exists()), ("yeni", True))
        yarim, self.yayin = self.yayin, OSError(6, "yok")
        self.assertEqual((self.ac(), g.surum()["no"], g.SURUYOR.exists()), (["eski"], 1, False))
        self.yayin = yarim
        with mock.patch.object(g, "baslat", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            g.ac([])
        self.assertEqual((self.ac(), self.inen, g.SURUYOR.exists()), (["yeni"], ["surum.txt", g.ZIP], False))  # Baştan kurar.

    def test_degismeyen_dosya(self):
        with open(self.k / "restoran/surum.json"), mock.patch.object(g.time, "sleep"):  # Başka program tutuyor.
            self.assertEqual((self.ac(), self.oku("restoran/surum.json")), (["eski"], '{"no": 1, "not": "ilk"}'))
        self.assertTrue(g.surum()["hata"])
        self.assertEqual(self.ac(), ["yeni"])

    def test_imzasiz_surum_kurulmaz(self):
        gercek = dict(self.yayin)
        bilgi, imza = gercek["surum.txt"].strip().rsplit(b"\n", 1)
        for metin in (bilgi.replace(b'"no": 2', b'"no": 9') + b"\n" + imza, bilgi + b"\n1", bilgi + b"\n", bilgi, b"",
                      b"<html>giris yap</html>"):
            self.yayin = {**gercek, "surum.txt": metin}
            self.assertEqual((self.ac(), self.inen), (["eski"], ["surum.txt"]))
            self.assertIn("imzası tutmuyor", g.surum()["hata"])
        self.yayin = {**gercek, g.ZIP: gercek[g.ZIP][:-1]}
        self.assertEqual(self.ac(), ["eski"])
        self.assertIn("eksik indi", g.surum()["hata"])

    def test_openssl_ile_ayni(self):
        bilgi = '{"no": 7, "not": "Çığ"}'.encode()
        self.assertEqual(g.dogrula(bilgi + b"\n" + OPENSSL.encode())["no"], 7)
        self.assertEqual(f"{pow(g.blok(bilgi), D, N):0{len(OPENSSL)}x}", OPENSSL)

    def test_internet_yoksa_eldeki_acilir(self):
        self.yayin = OSError(6, "internete ulaşılamadı")
        with mock.patch.object(g.time, "sleep") as uyku:
            self.assertEqual((self.ac(), uyku.call_count), (["eski"], 0))
            self.assertEqual((self.ac("acilis"), len(self.inen)), (["eski"], 3))  # Windows açılırken biraz bekler.
            self.yayin = OSError(22, "curl 22")
            self.assertEqual((self.ac("acilis"), len(self.inen)), (["eski"], 1))
        self.assertIn("curl 22", g.surum()["hata"])

    def test_acik_restorana_ve_gelistirilen_kopyaya_dokunmaz(self):
        with mock.patch.object(g, "acik", lambda: True):
            self.assertEqual((self.ac(), self.inen), (["eski"], []))
        with mock.patch.object(g, "ADRES", ""):
            self.assertEqual((self.ac(), self.inen), (["eski"], []))
        (self.k / ".git").mkdir()
        self.assertEqual((self.ac(), self.inen), (["eski"], []))

    def test_ikinci_tiklama_beklemeye_karismaz(self):
        g.YER.mkdir(parents=True)
        with open(g.YER / "kilit", "ab") as d:
            msvcrt.locking(d.fileno(), msvcrt.LK_NBLCK, 1)
            self.assertEqual((self.ac(), self.inen), ([], []))
        self.assertEqual(self.ac(), ["yeni"])

    def test_kapi_ayni(self):
        self.assertEqual(g.KAPI, sunucu.KAPI)


if __name__ == "__main__":
    unittest.main()
