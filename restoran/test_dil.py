"""Dil dosyalarının tam olduğuna ve dilin doğru seçildiğine bakar; modele veya ağa dokunmaz."""
import ast
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from xml.etree import ElementTree

import dil
import restoran as r
import salon as s
import sunucu

for akis in (sys.stdout, sys.stderr):
    if hasattr(akis, "reconfigure"):
        akis.reconfigure(encoding="utf-8", errors="replace")

KODLAR = [p for p in (*dil.BURASI.glob("*.py"), dil.BURASI.parent / "chefs.py", dil.BURASI.parent / "advisors.py") if not p.name.startswith("test_")]
SAYFA = sunucu.SAYFA.read_text(encoding="utf-8")
KURUCU, PENCERE = ((dil.BURASI / ad).read_text(encoding="utf-8") for ad in ("install.ps1", "install.xaml"))


def sayfada(metin):
    """Sayfanın betiğinde tırnağı veya satır sonu kaçışlı da yazılmış olabilir."""
    metin = metin.replace("\n", "\\n")
    return any(m in SAYFA for m in (metin, metin.replace("'", "\\'"), metin.replace('"', '\\"')))


def kod_metinleri():
    """(tr ile çevrilenler, yalnızca Türkçesi olanlar, koddaki bütün metinler)"""
    genel, dar, hepsi = set(re.findall(r"\{\{(.+?)\}\}", SAYFA + PENCERE)), set(), set()
    genel |= {m.replace("''", "'") for m in re.findall(r"\bL '((?:[^']|'')+)'", KURUCU)}
    for yol in KODLAR:
        for d in ast.walk(ast.parse(yol.read_text(encoding="utf-8"))):
            if isinstance(d, ast.Constant) and isinstance(d.value, str):
                hepsi.add(d.value)
            if isinstance(d, ast.Call) and isinstance(d.func, ast.Name) and d.func.id in ("tr", "yon") and d.args:
                ilk = d.args[0]
                for m in (ilk.body, ilk.orelse) if isinstance(ilk, ast.IfExp) else (ilk,):
                    if isinstance(m, ast.Constant):
                        (genel if d.func.id == "tr" else dar).add(m.value)
    return genel, dar, hepsi


def yerler(metin):
    return sorted(re.findall(r"\{\d\}", metin))


class Diller(unittest.TestCase):
    def setUp(self):
        self.addCleanup(dil.sec, dil.KOD)

    def test_dosyalar_tam(self):
        self.assertEqual({p.stem for p in (dil.BURASI / "diller").glob("*.json")}, set(dil.DILLER) - {"en"})
        ortak = set(dil.sozluk("de"))
        for kod in set(dil.DILLER) - {"en", "tr"}:
            self.assertEqual(set(dil.sozluk(kod)) ^ ortak, set(), kod)
        self.assertEqual(ortak - set(dil.sozluk("tr")), set())

    def test_ceviriler_yerlerini_korur(self):
        ortak = dil.sozluk("de")
        for kod in set(dil.DILLER) - {"en"}:
            for ing, ceviri in dil.sozluk(kod).items():
                with self.subTest(kod, metin=ing[:60]):
                    self.assertTrue(ceviri.strip())
                    if ing in ortak:
                        self.assertEqual((yerler(ceviri), ceviri.count("**"), ceviri.count("\n")), (yerler(ing), ing.count("**"), ing.count("\n")))
                    else:  # Türkçe yönerge cevabın dilini kendisi söyler, o yeri boş geçer.
                        self.assertLessEqual(set(yerler(ceviri)), set(yerler(ing)))

    def test_her_metin_cevrilmis(self):
        genel, dar, hepsi = kod_metinleri()
        turkce, almanca = dil.sozluk("tr"), dil.sozluk("de")
        self.assertEqual((genel | dar) - set(turkce), set())
        self.assertEqual(genel - set(almanca), set())
        self.assertEqual({m for m in set(turkce) - hepsi - genel if not sayfada(m)}, set(), "artık kullanılmayan metin")
        dil.sec("de")
        gelen = json.JSONDecoder().raw_decode(sunucu.sayfa_yaz("n").partition("SOZLUK=")[2])[0]
        self.assertEqual({m for m in almanca if sayfada(m)} - set(gelen), set(), "sayfaya gitmeyen çeviri")

    def test_sayfa_her_dilde_dolar(self):
        for kod in dil.DILLER:
            dil.sec(kod)
            s = sunucu.sayfa_yaz("deneme")
            with self.subTest(kod):
                self.assertNotRegex(s, r"\{\{|__(NONCE|SAYFA|DIL|YON|SOZLUK)__")
                self.assertIn(f'<html lang="{kod}" dir="{"rtl" if kod == "ar" else "ltr"}"', s)

    def test_kurulum_penceresi(self):
        """Pencere ancak kurulumda çizilir; betikte adı geçen parça tasarımda yoksa bu en erken burada görülür."""
        ElementTree.fromstring(PENCERE)
        self.assertEqual(set(re.findall(r"\$ui\.([A-Z]\w+)", KURUCU)) - set(re.findall(r'x:Name="(\w+)"', PENCERE)), set())
        self.assertTrue(KURUCU.isascii(), "Windows PowerShell BOM'suz dosyada yalnızca ASCII'yi doğru okur")

    def test_hangi_dilde_acilir(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(dil, "BURASI", Path(t)):
            self.assertEqual(dil.kayitli(), "en")  # Yeni kopya.
            (Path(t) / "salon.json").touch()
            self.assertEqual(dil.kayitli(), "tr")  # Dil seçilebilir olmadan önce kurulmuş kopya.
            for ayar, kod in (({"ad": "Mutfak"}, "tr"), ({"dil": "ja"}, "ja"), ({"dil": "yok"}, "en")):
                (Path(t) / "ayar.json").write_text(json.dumps(ayar), encoding="utf-8")
                self.assertEqual(dil.kayitli(), kod)

    def test_komutla_secilir(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(r, "AYAR_DOSYASI", Path(t) / "ayar.json"):
            for komut, kod in (("dil", "ko"), ("language", "pt-BR")):
                with mock.patch.multiple(sys, argv=["restoran.py", komut, kod], stdout=mock.Mock(), stderr=mock.Mock()):
                    self.assertFalse(r.main())
                self.assertEqual(json.loads(r.AYAR_DOSYASI.read_text(encoding="utf-8"))["dil"], kod)

    def test_eksik_metin_ingilizce_kalir(self):
        dil.sec("de")
        self.assertEqual(dil.tr("Not in any file: {0}", 3), "Not in any file: 3")
        self.assertIn("German", dil.cevap())

    def test_plan_alanlari_yonergenin_dilinde(self):
        """İngilizce yönergede Türkçe alan adı gören küçük yerel model, İngilizce isteğe Türkçe cevap veriyordu."""
        turkce = {"ozet": "t", "isler": [{"kime": "gemma", "dosya": "a.txt", "kisa": "k", "gorev": "x", "ek": ["b.txt"]}]}
        self.assertFalse([m[0] for k in dil.sozluk("tr") for m in re.finditer(r'"(%s)"' % "|".join(s.ALANLAR), k)])
        dil.sec("tr")
        self.assertEqual(json.loads(s.json_yaz(turkce)), turkce)
        dil.sec("de")
        ingilizce = s.json_yaz(turkce)
        self.assertEqual(json.loads(ingilizce), {"summary": "t", "tasks": [{"member": "gemma", "file": "a.txt", "outcome": "k", "task": "x", "extra": ["b.txt"]}]})
        self.assertEqual(s.plani_oku(f"Here it is:\n{ingilizce}"), s.plani_oku(json.dumps(turkce)))
        self.assertEqual(s.istenen_dosyalar('{"read": ["a.py"]}'), ["a.py"])


if __name__ == "__main__":
    unittest.main()
