import json
import os
import site
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import dil
import restoran as r
from sinav import SORULAR

dil.sec("tr")  # Testlerin beklediği metinler Türkçe; öteki dillere test_dil.py bakar.

# Windows konsolu cp1252 olabilir; Turkce ciktilar testleri dusurmesin.
for akis in (sys.stdout, sys.stderr):
    if hasattr(akis, "reconfigure"):
        akis.reconfigure(encoding="utf-8", errors="replace")

IYI = "```python\ndef f():\n    return 1\n```"
KOTU = "```python\ndef f():\n    return 0\n```"
TEST = [sys.executable, "-c", "from m import f; assert f() == 1, 'f 1 olmali'"]


def parca(ara, yeni):
    return f"<<<<<<< SEARCH\n{ara}\n=======\n{yeni}\n>>>>>>> REPLACE"


class Duzenle(unittest.TestCase):
    def test_satir_sonlari_korunur(self):
        for once, ara, yeni, sonra in (
                ("a\r\nb\r\nc\r\n", "b\n", "B\nB2\n", "a\r\nB\r\nB2\r\nc\r\n"),
                ("a\nb\r\nc\n", "a\n", "A\n", "A\nb\r\nc\n"),
                ("a\r\nb", "b\n", "B\nC\n", "a\r\nB\r\nC"),
                ("a\nb  \nc\n", "b\n", "", "a\nc\n"),
                ("a\n\nb\n", "a\n\n", "a\nx\n\n", "a\nx\n\nb\n")):
            with self.subTest(once):
                self.assertEqual(r.duzenle(once, [(ara, yeni)]), sonra)

    def test_belirsiz_yer_reddedilir(self):
        for ara, neden in (("a\n", "2 yerde"), ("yok\n", "birebir yok"), ("\n", "boş")):
            with self.subTest(ara), self.assertRaisesRegex(r.Olmadi, neden):
                r.duzenle("a\nb\na\n", [(ara, "x\n")])

    def test_ic_ice_kod_bloklari(self):
        icerik = "# Baslik\n```py\nx = 1\n```\nson\n"
        self.assertEqual(r.kodu_ayikla(f"````md\n{icerik}````", "a.md"), icerik)
        self.assertEqual(r.kodu_ayikla(f"Iste:\n```md\n{icerik}```\n", "a.md"), icerik)
        self.assertEqual(r.kodu_ayikla("```\nkisa\n```\n```py\ndaha uzun\n```", "a.py"), "daha uzun\n")


class Akis(unittest.TestCase):
    def setUp(self):
        gecici = tempfile.TemporaryDirectory()
        self.addCleanup(gecici.cleanup)
        self.k = Path(gecici.name)
        self.ayar = {**r.VARSAYILAN, "test_sure": 10}

    def pisir(self, isci, sef=(), test=TEST, **kw):
        self.isci = mock.Mock(side_effect=[x if isinstance(x, (tuple, Exception)) else (x, 5, False) for x in isci])
        self.sef = mock.Mock(side_effect=[x if isinstance(x, Exception) else (x, 5) for x in sef])
        with mock.patch.object(r, "isciye_sor", self.isci), mock.patch.object(r, "sefe_sor", self.sef):
            return r.pisir("f yaz", "m.py", test, self.k, self.ayar, **kw)

    def test_isci_ilkinde_yapar(self):
        self.assertEqual(self.pisir([IYI])[:2], ("tamam", "qwen3.5:4b"))
        self.sef.assert_not_called()

    def test_hata_ikinci_denemeye_gider(self):
        self.assertEqual(self.pisir([KOTU, IYI])[0], "tamam")
        self.assertIn("f 1 olmali", self.isci.call_args_list[1][0][1])

    def test_sef_talimat_verir_isci_uygular(self):
        self.assertEqual(self.pisir([KOTU, KOTU, IYI], ["1 dondur"])[1], "qwen3.5:4b")
        self.assertIn("1 dondur", self.isci.call_args_list[2][0][1])

    def test_son_care_sef_yazar(self):
        self.assertEqual(self.pisir([KOTU] * 3, ["ipucu", IYI])[1], "sonnet")

    def test_basarisizlikta_dosya_geri_gelir(self):
        (self.k / "m.py").write_bytes(b"# eski\r\n")
        self.assertEqual(self.pisir([KOTU] * 3, ["ipucu", KOTU])[0], "basarisiz")
        self.assertEqual((self.k / "m.py").read_bytes(), b"# eski\r\n")

    def test_sef_limiti_dolunca_dosya_temiz_kalir(self):
        with self.assertRaises(r.Bekle):
            self.pisir([KOTU, KOTU], [r.Bekle("limit")])
        self.assertFalse((self.k / "m.py").exists())

    def test_kesik_ve_bloksuz_yanit(self):
        self.assertEqual(self.pisir([(IYI, 5, True), "0000", IYI], ["x"])[0], "tamam")

    def test_testsiz_is_tamam_sayilmaz(self):
        self.assertEqual(self.pisir([IYI], test=None)[0], "kontrol_et")

    def test_klasor_disina_cikmaz(self):
        for dosya, ekler in (("../m.py", ()), ("m.py", ["../gizli.txt"]), (".git/config", ()), ("m.py", ["C:/Windows/win.ini"])):
            with self.subTest(dosya=dosya, ekler=ekler), self.assertRaises(ValueError):
                r.pisir("x", dosya, None, self.k, self.ayar, ekler)

    def buyuk(self):
        self.eski = ("def f():\r\n    return 0\r\n" + "# dolgu satırı\r\n" * 3000).encode()
        (self.k / "m.py").write_bytes(self.eski)

    def test_buyuk_dosyada_yalniz_istenen_satir_degisir(self):
        self.buyuk()
        self.assertEqual(self.pisir([], [parca("    return 0", "    return 1")])[:2], ("tamam", "sonnet"))
        self.assertEqual((self.k / "m.py").read_bytes(), self.eski.replace(b"return 0", b"return 1"))
        self.assertNotIn("dolgu", self.sef.call_args[0][0])  # Claude dosyayı klasörden okur.
        self.isci.assert_not_called()

    def test_antigravity_buyuk_dosyayi_istemde_gorur(self):
        self.buyuk()
        self.ayar.update(sef="agy", sef_yazsin=True)
        self.pisir([], [parca("    return 0", "    return 1")])
        self.assertIn("dolgu", self.sef.call_args[0][0])

    def test_olmayan_duzenleme_geri_alinir(self):
        self.buyuk()
        self.assertEqual(self.pisir([], [parca("    return 0", "    return 5"), parca("yok", "x")])[0], "basarisiz")
        self.assertEqual((self.k / "m.py").read_bytes(), self.eski)
        self.assertIn("f 1 olmali", self.sef.call_args_list[1][0][0])

    def test_eksik_yanit_dosyanin_kalanini_silmez(self):
        (self.k / "m.py").write_text("def onemli():\n    pass\n\n\ndef f():\n    return 0\n", encoding="utf-8")
        tam = "```python\ndef onemli():\n    pass\n\n\ndef f():\n    return 1\n```"
        self.assertEqual(self.pisir([IYI, tam])[0], "tamam")
        self.assertIn("kaybolmuş: onemli", self.isci.call_args_list[1][0][1])
        self.ayar["sef_yazsin"] = True
        self.assertEqual(self.pisir([], [IYI, IYI])[0], "basarisiz")
        self.assertIn("onemli", (self.k / "m.py").read_text(encoding="utf-8"))
        with self.assertRaisesRegex(r.Olmadi, "kaybolmuş: iki"):  # Sınıfın metodu da kaybolmasın.
            r.yeni_hal("class A:\n    def bir(self): pass\n    def iki(self): pass\n",
                       "```\nclass A:\n    def bir(self): return 1\n```", "m.py", False, "bir 1 döndürsün")

    def test_bom_korunur(self):
        (self.k / "m.py").write_bytes(b"\xef\xbb\xbfdef f():\r\n    return 0\r\n")
        self.ayar["sef_yazsin"] = True
        self.assertEqual(self.pisir([], [parca("def f():\n    return 0", "def f():\n    return 1")])[0], "tamam")
        self.assertEqual((self.k / "m.py").read_bytes(), b"\xef\xbb\xbfdef f():\r\n    return 1\r\n")

    def test_projenin_pythonu_bulunur(self):
        self.assertEqual(r.proje_pythonu(self.k), sys.executable)
        yol = self.k / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        yol.parent.mkdir(parents=True)
        yol.touch()
        self.assertEqual(r.proje_pythonu(self.k), str(yol))

    @unittest.skipUnless(os.name == "nt", "Windows")
    def test_test_gercek_uygulama_verisini_gormez(self):
        kod = "import os, site; print(os.listdir(os.environ['LOCALAPPDATA']), os.listdir(os.environ['APPDATA']), site.getusersitepackages())"
        gecti, cikti = r.testi_calistir([sys.executable, "-c", kod], self.k, 20)
        self.assertTrue(gecti, cikti)
        self.assertEqual(cikti.strip(), f"[] [] {site.getusersitepackages()}")

    def test_dur_calisan_sureci_oldurur(self):
        kod = "import time\nwhile True:\n    open('iz', 'a').write('x'); time.sleep(.05)"
        bas = time.time()
        with self.assertRaises(r.Durdu):
            r.kos([sys.executable, "-c", kod], "", self.k, 60, {"dur": lambda: (self.k / "iz").exists()})
        self.assertLess(time.time() - bas, 10)
        boy = (self.k / "iz").stat().st_size
        time.sleep(0.4)
        self.assertEqual((self.k / "iz").stat().st_size, boy)

    def test_sonsuz_test_kesilir(self):
        bas = time.time()
        gecti, cikti = r.testi_calistir([sys.executable, "-c", "while True: pass"], self.k, 1)
        self.assertFalse(gecti)
        self.assertIn("bitmedi", cikti)
        self.assertLess(time.time() - bas, 8)

    def test_kuyruk_devam_eder(self):
        with mock.patch.object(r, "VERITABANI", self.k / "h.db"):
            a = SimpleNamespace(gorev="f yaz", dosya="m.py", test=None, ek=[], klasor=str(self.k))
            with mock.patch.object(r, "isciye_sor", side_effect=r.Bekle("kapali")):
                self.assertEqual(r.komut_yap(a, self.ayar), 1)
            with mock.patch.object(r, "isciye_sor", return_value=(IYI, 5, False)):
                self.assertEqual(r.komut_devam(a, self.ayar), 0)
            self.assertTrue((self.k / "m.py").exists())
            self.assertEqual(r.komut_rapor(a, self.ayar), 0)


class Maliyet(unittest.TestCase):
    def test_anahtarlar_gizlenir(self):
        with mock.patch.dict(os.environ, {"DEEPSEEK_API_KEY": "x", "ANTHROPIC_BASE_URL": "x",
                                          "CLAUDE_CODE_USE_VERTEX": "1", "NORMAL": "1"}):
            o = r.temiz_ortam()
        self.assertIn("NORMAL", o)
        self.assertFalse({"DEEPSEEK_API_KEY", "ANTHROPIC_BASE_URL", "CLAUDE_CODE_USE_VERTEX"} & set(o))

    def test_acan_oturumun_ayarlari_sefe_gecmez(self):
        kalan = {"CLAUDE_CONFIG_DIR": "x", "CLAUDE_CODE_OAUTH_TOKEN": "x"}
        with mock.patch.dict(os.environ, {"CLAUDE_EFFORT": "max", "CLAUDECODE": "1", "MCP_TIMEOUT": "1", **kalan}):
            o = r.temiz_ortam()
        self.assertEqual({a for a in o if a.startswith(("CLAUDE", "MCP_"))}, set(kalan))

    def test_sefin_bozuk_yaniti_bekletir(self):
        for cikti in ('{"subtype": "error_during_execution"}', '{"is_error": true, "result": "limit"}', "metin", ""):
            with self.subTest(cikti), mock.patch.object(r, "sef_komutu", return_value=["claude"]), \
                    mock.patch.object(r, "kos", return_value=(0, cikti, "")), self.assertRaises(r.Bekle):
                r.sefe_sor("x", r.VARSAYILAN)

    def test_abonelik_disi_oturum_reddedilir(self):
        durum = {"loggedIn": True, "apiProvider": "firstParty", "authMethod": "api_key"}
        with mock.patch.object(r, "_sef_hazir", None), mock.patch("shutil.which", return_value="claude"), \
                mock.patch("subprocess.run", return_value=SimpleNamespace(stdout=json.dumps(durum))):
            with self.assertRaises(r.Bekle):
                r.sef_komutu()

    def test_bulut_modeli_reddedilir(self):
        with self.assertRaises(r.Bekle):
            r.isciye_sor("qwen3:480b-cloud", "x", r.VARSAYILAN)


class SahteOllama(BaseHTTPRequestHandler):
    gelen, protocol_version = [], "HTTP/1.1"

    def do_POST(self):
        veri = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.gelen.append(veri)
        kod = 500 if veri["model"] == "bozuk" else 200
        self.send_response(kod)
        self.send_header("Transfer-Encoding", "chunked") if veri["model"] == "cokuyor" else self.send_header("Connection", "close")
        self.end_headers()
        if veri["model"] == "cokuyor":
            self.close_connection = True
            return self.wfile.write(b'20\r\n{"mess')
        for j in ({"message": {"content": IYI[:9]}}, {"error": "bellek"} if veri["model"] == "yarim" else {},
                  {"message": {"content": IYI[9:]}, "eval_count": 7, "done_reason": "stop"}):
            self.wfile.write(json.dumps(j).encode() + b"\n")

    def log_message(self, *a):
        pass


class Ollama(unittest.TestCase):
    def test_http(self):
        s = HTTPServer(("127.0.0.1", 0), SahteOllama)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        with mock.patch.object(r, "OLLAMA", f"http://127.0.0.1:{s.server_port}"):
            self.assertEqual(r.isciye_sor("qwen3:8b", "x", r.VARSAYILAN), (IYI, 7, False))
            self.assertIs(SahteOllama.gelen[-1]["think"], False)
            self.assertEqual(SahteOllama.gelen[-1]["options"]["num_ctx"], 16384)
            r.isciye_sor("gemma3:4b", "x", r.VARSAYILAN)
            self.assertNotIn("think", SahteOllama.gelen[-1])
            for model in ("bozuk", "yarim", "cokuyor"):
                with self.assertRaises(r.Bekle):
                    r.isciye_sor(model, "x", r.VARSAYILAN)
            with self.assertRaises(r.Durdu):
                r.isciye_sor("gemma3:4b", "x", {**r.VARSAYILAN, "dur": lambda: True})
            with tempfile.TemporaryDirectory() as k:
                Path(k, "f.jpg").write_bytes(b"resim")
                r.isciye_sor("gemma3:4b", "x", r.VARSAYILAN, [Path(k, "f.jpg")])
            self.assertEqual(SahteOllama.gelen[-1]["messages"][0]["images"], ["cmVzaW0="])


class Sinav(unittest.TestCase):
    def test_sorular_dogru(self):
        self.assertEqual(len(SORULAR), 10)
        for ad, _, test, cozum in SORULAR:
            for kod, beklenen in ((cozum, True), ("", False)):
                with self.subTest(ad), tempfile.TemporaryDirectory() as k:
                    Path(k, "cozum.py").write_text(kod, encoding="utf-8")
                    Path(k, "test_cozum.py").write_text(test, encoding="utf-8")
                    self.assertEqual(subprocess.run([sys.executable, "test_cozum.py"], cwd=k,
                                                    capture_output=True).returncode == 0, beklenen)


if __name__ == "__main__":
    unittest.main()
