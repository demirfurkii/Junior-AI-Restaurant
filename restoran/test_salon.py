import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import dil
import restoran as r
import salon as s
import test_restoran  # noqa: F401  (konsol UTF-8 ayarı)


class Dagitim(unittest.TestCase):
    def test_herkes_is_yapar_ve_gorevin_ozeti_olur(self):
        def oku(**is_):
            return s.plani_oku(json.dumps({"ozet": "x", "isler": [{"dosya": "a.py", "gorev": "uzun  metin\n" * 99, "test": "", **is_}]}))[1][0]
        self.assertEqual([oku(kime=ad)["kime"] for ad in s.IS_TARIFI], list(s.IS_TARIFI))
        self.assertEqual(oku(kime="gpt", kisa=" Menüye\nfiyat gelir ")["kisa"], "Menüye fiyat gelir")
        self.assertTrue(oku(kime="gpt")["kisa"].startswith("uzun metin uzun"))  # Şef özet yazmadıysa görevin başı.
        self.assertEqual(len(oku(kime="gpt")["kisa"]), 201)

    def test_yalnizca_kurulu_olanlar_gorunur(self):
        with mock.patch.object(r.ust_modul("chefs"), "bul", lambda ad: ad == "codex"), \
                mock.patch.object(s, "OLLAMA_UYGULAMA", Path("yok.exe")), \
                mock.patch.object(s.shutil, "which", return_value="ollama.exe") as ollama_yeri, \
                mock.patch.object(r, "ollama", return_value={"models": [{"name": "qwen3.5:4b"}, {"name": "baska"}]}) as ollama:
            self.assertEqual(s.kurulu_olanlar(), {"opus", "sonnet", "haiku", "gpt", "qwen4"})
            ollama.side_effect = r.Bekle("kapalı")
            self.assertEqual(s.kurulu_olanlar(), {"opus", "sonnet", "haiku", "gpt", "qwen4", "qwen8", "gemma"})
            ollama_yeri.return_value = None
            self.assertEqual(s.kurulu_olanlar(), {"opus", "sonnet", "haiku", "gpt"})

    def test_kurulum_hesabi_olmayani_kapatir(self):
        chefs = r.ust_modul("chefs")
        with tempfile.TemporaryDirectory() as k, mock.patch.object(r, "AYAR_DOSYASI", Path(k) / "ayar.json"), \
                mock.patch.object(s, "kurulu_olanlar", lambda: {"opus", "sonnet", "gpt", "antigravity"}), \
                mock.patch.object(r, "sef_komutu"), mock.patch("sys.stdout", new_callable=io.StringIO) as ekran, \
                mock.patch.object(chefs, "inspect_account", side_effect=chefs.Dolu("Antigravity kotan dolu.")), \
                mock.patch.object(r.ust_modul("advisors"), "check_codex", side_effect=chefs.Blocked("Aboneliği yok.")):
            self.assertEqual(s.kontrol(), 0)
            self.assertEqual(r.ayarlar()["gizli_uyeler"], [])  # Yalnızca kurulum kapatır.
            s.kontrol(kapat=True)
            self.assertEqual(r.ayarlar()["gizli_uyeler"], ["gpt"])  # Kotası dolan abonelik açık kalır.
            self.assertIn("\n- GPT-6.3 Astra: Aboneliği yok. Kapattım", ekran.getvalue())
            self.assertIn("Gemma 3 4B: kurulu değil", ekran.getvalue())
            s.kontrol(kapat=True)
            self.assertEqual(r.ayarlar()["gizli_uyeler"], ["gpt"])  # Kapalıya bir daha bakılmaz.
            self.assertEqual([s.kontrol(kapat=True, yalniz=u) for u in ("gpt", "gemma")], [1, 1])
            r.ust_modul("advisors").check_codex.side_effect = chefs.Caresiz("Aboneliği yok.")
            self.assertEqual(s.kontrol(kapat=True, yalniz="gpt"), 2)  # Kurucu girişi beklemez.
            r.ust_modul("advisors").check_codex.side_effect = None  # Kullanıcı kurucuda GPT'yi seçti ve hesabına girdi.
            self.assertEqual(s.kontrol(kapat=True, yalniz="gpt"), 0)
            self.assertEqual(r.ayarlar()["gizli_uyeler"], [])
            r.sef_komutu.side_effect = r.Bekle("Claude oturumu kapalı.")
            self.assertEqual(s.kontrol(), 1)

    def test_sir_gizlenip_gider_dosyada_yerinde_kalir(self):
        chefs, advisors, giden = r.ust_modul("chefs"), r.ust_modul("advisors"), []
        satir, isaretli = "password = 'kedi1234'", "password = '__GIZLI_1__'"

        def calis(args, env, veri, sure, dur=None):
            giden.append((args, veri))
            return json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": isaretli}} if "exec" in args else
                              {"result": {"status": "SUCCESS", "response": isaretli}})
        with mock.patch.object(chefs, "setup", return_value=([], {})), mock.patch.object(chefs, "clean_env", return_value={}), \
                mock.patch.object(chefs, "check") as hak, mock.patch.object(advisors, "check_codex", return_value="codex"), \
                mock.patch.object(chefs, "run", side_effect=calis):
            for sef in ("agy", r.GPT, "agy/gemini-helium", "gpt-6.1-sol"):
                self.assertEqual(r.sefe_sor(satir, {"sef": sef, "efor": {sef: "low"}})[0], satir)
            self.assertEqual(hak.call_args.args[3], "agy/gemini-helium")  # Yalnızca seçilen modelin hakkına bakılır.
            chefs.run.side_effect = chefs.Blocked("Durduruldu.")
            with self.assertRaises(r.Durdu):
                r.sefe_sor("x", {"sef": "agy", "dur": lambda: True})
        for args, veri in giden:
            self.assertNotIn("kedi1234", veri)
            self.assertIn(isaretli, veri)
        self.assertEqual([[a for a in args if a in ("low", "gemini-helium", "gpt-6.1-sol") or "effort=" in a] for args, _ in giden],
                         [["low"], ['model_reasoning_effort="low"'], ["gemini-helium", "low"], ['model_reasoning_effort="low"', "gpt-6.1-sol"]])

    def test_efor_claude_komutuna_girer(self):
        with mock.patch.object(r, "sef_komutu", side_effect=lambda: ["claude"]), \
                mock.patch.object(r, "kos", return_value=(0, '{"result": "tamam"}', "")) as calis:
            for efor, beklenen in (({"opus": "max"}, "max"), ({"sonnet": "low"}, None)):
                r.sefe_sor("x", {"sef": "opus", "efor": efor})
                komut = calis.call_args[0][0]
                self.assertEqual(komut[komut.index("--effort") + 1] if "--effort" in komut else None, beklenen)

    def test_danismana_eski_panelin_yonergesi_gitmez(self):
        sys.path.append(str(r.BURASI.parent))
        import chefs
        with mock.patch.object(chefs, "setup", return_value=([], {})), mock.patch.object(chefs, "check"), \
                mock.patch.object(s, "kurulu_olanlar", lambda: set(s.EKIP)), \
                mock.patch.object(chefs, "agy_answer", return_value="selam") as sorulan:
            self.assertEqual(s.sor("antigravity", "selam ver", [], r.VARSAYILAN), "selam")
            chefs.agy_answer.side_effect = chefs.Blocked("Durduruldu.")
            with self.assertRaises(r.Durdu):
                s.sor("antigravity", "selam ver", [], {**r.VARSAYILAN, "dur": lambda: True})
        istem = sorulan.call_args[0][2]
        self.assertTrue(istem.endswith("\nselam ver"))
        self.assertNotIn("yol tarifi", istem)

    def test_gizlilik_filtresi(self):
        sys.path.append(str(r.BURASI.parent))
        import chefs
        for g in ("Bearer abc", 'k = "sk-proj-abc"', "AIzaSyD", 'token = "x"', "parola", 'sifre = "abc"', "Şifrem: abc", "api_key",
                  "-----BEGIN RSA PRIVATE KEY-----", "3f" * 20, "123e4567-e89b-12d3-a456-426614174000"):
            self.assertTrue(chefs.secret(g), g)
        for a in ("# " + "-" * 60, "task-id", "risk-free", "def test_telefon_sifreyle_girer_ve_cikarilir_iste():", "=" * 50, "_" * 40):
            self.assertFalse(chefs.secret(a), a)

    def test_kisimlar_ayri_kisilere_gider(self):
        self.assertEqual(s.dagit("Kafe için. @qwen4 menü yaz, @opus hesabı yap"),
                         [("qwen4", "Kafe için.\nmenü yaz"), ("opus", "Kafe için.\nhesabı yap")])

    def test_ayni_soru_birkac_kisiye(self):
        self.assertEqual(s.dagit("@opus @gpt sen ne yapardın?"), [("opus", "sen ne yapardın?"), ("gpt", "sen ne yapardın?")])
        self.assertEqual([a for a, _ in s.dagit("@herkes fikrin ne")], list(s.EKIP))
        self.assertEqual(s.dagit("@everyone any ideas"), s.dagit("@herkes any ideas"))
        self.assertEqual(s.dagit("bunu sen çöz @sonnet"), [("sonnet", "bunu sen çöz")])

    def test_adressiz_ve_eposta(self):
        self.assertEqual(s.dagit("merhaba a@opus.com"), [])


def plan(**kw):
    return json.dumps({"ozet": "o", "isler": [{"kime": "qwen4", "dosya": "m.py", "gorev": "f yaz", **kw}]})


class Plan(unittest.TestCase):
    def test_kod_blogu_icindeki_plan_okunur(self):
        ozet, isler = s.plani_oku("```json\n" + plan(test="assert 1") + "\n```")
        self.assertEqual((ozet, isler[0]["test"], isler[0]["ek"]), ("o", "assert 1", []))

    def test_kotu_planlar_reddedilir(self):
        for p in (plan(dosya="../m.py"), plan(dosya="C:/m.py"), plan(dosya=".git/config"), plan(dosya=""),
                  plan(kime="yok"), plan(ek=["../salon.json"]), plan(ek=["C:/x"]), plan(ek=["a/client_credentials.json"]), "plan yok", '{"isler": [1]}', '[]'):
            with self.subTest(p), self.assertRaises(r.Bekle):
                s.plani_oku(p)


class EkModeller(unittest.TestCase):
    """Google ve GPT'nin öteki modelleri servisin kendi listesinden gelir."""
    def setUp(self):
        g = tempfile.TemporaryDirectory()
        self.addCleanup(g.cleanup)
        self.k = Path(g.name)
        for nesne, ad, deger in ((s, "MODELLER", self.k / "m.json"), (r, "AYAR_DOSYASI", self.k / "ayar.json"),
                                 *((s, ad, getattr(s, ad)) for ad in ("EK", "EKIP", "ADLAR", "ANMA"))):
            y = mock.patch.object(nesne, ad, deger)
            y.start()
            self.addCleanup(y.stop)
        modeller = [{"slug": slug, "visibility": gorunur, "display_name": isim, "supported_reasoning_levels": [{"effort": e} for e in ("low", "max", "ultra")]}
                    for slug, isim, gorunur in ((r.GPT, "GPT-6.3-Astra", "list"), ("gpt-6.1-sol", "GPT-6.1-Sol", "list"), ("ic", "İç", "hide"))]
        (self.k / ".codex").mkdir()
        (self.k / ".codex/models_cache.json").write_text(json.dumps({"models": modeller}), encoding="utf-8")

    def listele(self, agy="gemini-helium-low\tGemini Helium (Low)\r\ngemini-helium-high\tGemini Helium (High)\n"
                          "claude-opus-5-5-high\tClaude Opus 5.5 (High)\ngemini-orchestrator\tGemini Orchestrator"):
        chefs = r.ust_modul("chefs")
        with mock.patch.object(Path, "home", return_value=self.k), mock.patch.object(chefs, "setup", return_value=(["agy"], {})), \
                mock.patch.object(chefs, "run", return_value=agy):
            for tur in s.ANA:
                s.modelleri_isle(tur, s.ek_modeller(tur))

    def test_ekibe_girer(self):
        self.listele()
        ek = ["gpt_6_1_sol", "gemini_helium", "claude_opus_5_5"]
        self.assertEqual({ad: (m["isim"], m["seviye"]) for ad, m in s.EK.items()},
                         dict(zip(ek, (("GPT-6.1 Sol", ["low", "max"]), ("Gemini Helium", ["low", "high"]), ("Claude Opus 5.5 (Google)", ["high"])))))
        self.assertEqual([(s.grup(a), s.hak(a)) for a in ek], [("gpt", "gpt"), ("gemini", "antigravity"), ("google_claude", "google_claude")])
        self.assertTrue(all(len(s.bilgi(a)) == 3 and all(s.bilgi(a)) for a in s.EKIP))
        self.assertEqual(s.dagit("@gemini_helium merhaba"), [("gemini_helium", "merhaba")])
        self.assertEqual([a for a, _ in s.dagit("@herkes merhaba", s.EKIP)], [a for a in s.EKIP if a not in ek])
        with mock.patch.object(s, "kurulu_olanlar", lambda: set(s.EKIP)), \
                mock.patch.object(r, "sefe_sor", return_value=(plan(kime="gemini_helium"), 1)) as sef:
            self.assertEqual(s.planla("antigravity", "@gemini_helium yapsın", [], self.k, r.VARSAYILAN)[1][0]["kime"], "gemini_helium")
            self.assertNotIn("gpt_6_1_sol", sef.call_args[0][0])  # Adı yazılmayan ek modelle şefin listesi şişmez.

    def test_kalkan_model_gizlenir_silinmez(self):
        self.listele()
        self.listele("gemini-neon-high\tGemini Neon (High)")
        self.assertEqual({ad for ad, m in s.EK.items() if m["var"]}, {"gpt_6_1_sol", "gemini_neon"})
        self.assertIn("gemini_helium", s.EKIP)
        with mock.patch.object(r.ust_modul("chefs"), "bul", return_value="x"):
            self.assertFalse({"gemini_helium", "claude_opus_5_5"} & s.kurulu_olanlar())
            self.assertIn("gemini_neon", s.kurulu_olanlar())

    def test_kapali_saglayicinin_modeli_kapali_gelir(self):
        r.ayar_koy(gizli_uyeler=["gpt"])
        self.listele()
        self.assertEqual(r.ayarlar()["gizli_uyeler"], ["gpt", "gpt_6_1_sol"])


class Klasor(unittest.TestCase):
    def setUp(self):
        g = tempfile.TemporaryDirectory()
        self.addCleanup(g.cleanup)
        self.k = Path(g.name)
        y = mock.patch.object(s, "kurulu_olanlar", lambda: set(s.EKIP))  # Test, bilgisayarda ne kurulu olduğuna bağlı kalmasın.
        y.start()
        self.addCleanup(y.stop)

    def test_onbellek_asil_kodu_gizlemez(self):
        (self.k / "aonbellek/x").mkdir(parents=True)
        (self.k / "kod").mkdir()
        for n in range(250):
            (self.k / f"aonbellek/x/{n}.json").touch()
        (self.k / "kod/asil.py").touch()
        self.assertIn("kod/asil.py", s.dosyalar(self.k, "x"))

    def test_kimlik_dosyasinin_icerigi_isteme_girmez(self):
        for ad in ("client_credentials.json", "client_secret_x.json", "site.pem", "not.txt"):
            (self.k / ad).write_text(f"içi {ad}", encoding="utf-8")
        metin = s.dosyalar(self.k, "client_credentials.json client_secret_x.json site.pem not.txt oku")
        self.assertEqual(metin.count("içi "), 1)
        self.assertIn("içi not.txt", metin)

    def test_claude_klasoru_salt_okur(self):
        with mock.patch.object(r, "sef_komutu", side_effect=lambda: ["claude", "--restricted"]), \
                mock.patch.object(r.importlib.util, "find_spec", return_value=True), \
                mock.patch.object(r, "kos", return_value=(0, '{"result": "tamam"}', "")) as calis:
            s.sor("opus", "dosya nerede?", [], r.VARSAYILAN, str(self.k))
            komut, istem, yer = calis.call_args[0][:3]
            self.assertEqual(komut[komut.index("--tools") + 1], "Read,Glob,Grep,WebSearch,WebFetch")
            self.assertIn("Read(//**/.env*)", komut)
            self.assertIn("mcp__graphify__ara", komut)
            self.assertIn("<caveman>", istem)
            self.assertEqual(yer, str(self.k))
            s.sor("opus", "selam", [], {**r.VARSAYILAN, "eklentiler": {"graphify": False, "caveman": False}}, str(self.k))
            self.assertNotIn("--mcp-config", calis.call_args[0][0])
            self.assertNotIn("caveman", calis.call_args[0][1])
            s.sor("opus", "selam", [], r.VARSAYILAN, str(self.k / "yok"))
            komut = calis.call_args[0][0]
            self.assertEqual(komut[komut.index("--tools") + 1], "WebSearch,WebFetch")
            self.assertNotIn("--mcp-config", komut)

    def test_fotograf_gorene_gider(self):
        foto = self.k / "f.jpg"
        gecmis = [["Sen", "bak", {"foto": ["eski.jpg"]}], ["Claude Opus", "gördüm"]]
        for ad in ("gpt", "antigravity", "qwen8"):
            with self.assertRaisesRegex(r.Bekle, "göremiyor"):
                s.sor(ad, "ne var", [], r.VARSAYILAN, None, [foto], self.k)
        with mock.patch.object(r, "isciye_sor", return_value=("x", 1, False)) as isci:
            s.sor("gemma", "ne var", gecmis, r.VARSAYILAN, None, [foto], self.k)
            self.assertEqual(isci.call_args[0][3], [foto])
            s.sor("qwen4", "peki kaç tane?", gecmis, r.VARSAYILAN, None, [], self.k)
            self.assertEqual(isci.call_args[0][3], [self.k / "eski.jpg"])
            self.assertNotIn("eski.jpg", isci.call_args[0][1])
        with mock.patch.object(r, "sefe_sor", return_value=("x", 1)) as sef:
            s.sor("opus", "ne var", gecmis, r.VARSAYILAN, None, [foto], self.k)
        self.assertIn(str(foto), sef.call_args[0][0])
        self.assertIn(str(self.k / "eski.jpg"), sef.call_args[0][0])
        self.assertEqual(sef.call_args[0][3], self.k)

    def test_kurulu_olmayan_uyeye_is_gitmez(self):
        ayar = {**r.VARSAYILAN, "gizli_uyeler": ["antigravity", "qwen4", "gpt"]}
        self.assertNotIn("gpt", dict(s.dagit("@herkes selam", s.uyeler(ayar))))
        with self.assertRaisesRegex(r.Bekle, "kurulu değil"):
            s.sor("gpt", "selam", [], ayar)
        with mock.patch.object(r, "sefe_sor", return_value=(plan(), 1)) as sef:
            self.assertEqual(len(s.planla("opus", "yap", [], self.k, r.VARSAYILAN)[1]), 1)
            self.assertIn("- antigravity:", sef.call_args[0][0])
            with self.assertRaisesRegex(r.Bekle, "qwen4 iş yapamaz"):
                s.planla("opus", "yap", [], self.k, ayar)
        istem = sef.call_args[0][0]
        self.assertIn("- sonnet:", istem)
        for yok in ("- antigravity:", "- qwen4:", "<ekip>"):
            self.assertNotIn(yok, istem)

    def test_secilen_sohbet_okutulur(self):
        kisa = "Kısa", [["Sen", "eski istek"], ["Claude Opus", "KARAR 48000"]]
        uzun = "Uzun", [["Sen", "BASTAKI"], ["Sen", "x" * 7000 + "KESILEN"], *[["Sen", "y" * 6000]] * 5, ["Sen", "SON SOZ"]]
        gorulen = []

        def kos(komut, istem, yer, *a):
            kopya = [Path(komut[n + 1]) / "okutulan-sohbet.txt" for n, k in enumerate(komut) if k == "--add-dir"]
            gorulen.append((komut, istem, kopya, [k.read_text(encoding="utf-8") for k in kopya]))
            return 0, json.dumps({"result": plan()}), ""
        with mock.patch.object(r, "sef_komutu", side_effect=lambda: ["claude", "--restricted"]), mock.patch.object(r, "kos", side_effect=kos):
            s.sor("opus", "özetle", [], r.VARSAYILAN, sohbet=kisa)
            s.sor("opus", "özetle", [], r.VARSAYILAN, sohbet=uzun)
            s.planla("opus", "özetle", [], self.k, r.VARSAYILAN, sohbet=uzun)
            s.sor("opus", "özetle", [], r.VARSAYILAN)
        (komut, istem, kopya, _), uzunlar, sade = gorulen[0], gorulen[1:3], gorulen[3]
        self.assertIn('"Kısa"', istem)
        self.assertIn("KARAR 48000", istem)
        self.assertEqual((komut[komut.index("--tools") + 1], kopya), ("WebSearch,WebFetch", []))  # Tamamı istemde; dosya araçları gerekmez.
        for komut, istem, kopya, icerik in uzunlar:  # Sığmayanın tamamını geçici kopyadan okur.
            self.assertIn("SON SOZ", istem)
            self.assertNotIn("BASTAKI", istem)
            self.assertIn(str(kopya[0]), istem)
            self.assertTrue(icerik[0].startswith("Sen: BASTAKI") and "KESILEN" in icerik[0] and "SON SOZ" in icerik[0])
            self.assertFalse(kopya[0].exists())
            self.assertTrue(komut[komut.index("--tools") + 1].startswith("Read,Glob,Grep"))
            self.assertIn("Read(//**/restoran/sohbetler/*.json)", komut)
        self.assertIn("görev metnine yaz", uzunlar[1][1])
        self.assertNotIn("okutulan", sade[1])
        with mock.patch.object(r, "isciye_sor", return_value=("x", 1, False)) as isci:
            s.sor("qwen4", "özetle", [], r.VARSAYILAN, sohbet=uzun)
        self.assertIn("SON SOZ", isci.call_args[0][1])
        self.assertLess(len(isci.call_args[0][1]), 10000)  # Küçük modelin hafızasını taşırmaz.
        for ad in ("gpt", "antigravity"):
            with self.assertRaisesRegex(r.Bekle, "okuyamıyor"):
                s.sor(ad, "özetle", [], r.VARSAYILAN, sohbet=kisa)

    def test_secilmeyen_sohbet_dosyadan_da_okunmaz(self):
        kok = self.k / "restoran"
        (kok / "sohbetler").mkdir(parents=True)
        (kok / "sohbetler/baska.json").write_text("BASKA SOHBET", encoding="utf-8")
        (kok / "veri.json").write_text("NORMAL", encoding="utf-8")
        for klasor in (self.k, kok, kok / "sohbetler"):
            self.assertNotIn("BASKA SOHBET", s.dosyalar(klasor, "baska.json ve veri.json oku"))
        self.assertIn("NORMAL", s.dosyalar(kok, "baska.json ve veri.json oku"))
        with self.assertRaisesRegex(ValueError, "gizli"):  # Antigravity ve yerellere ek dosya olarak da verilemez.
            r.proje_yolu(kok, "sohbetler/baska.json")
        self.assertEqual(r.proje_yolu(kok, "veri.json"), (kok / "veri.json").resolve())

    def test_claude_olmayan_sef_dosya_ister(self):
        (self.k / "menu.py").write_text("FIYAT = 7", encoding="utf-8")
        (self.k / ".env").write_text("GIZLI = 1", encoding="utf-8")
        p = plan().replace('"qwen4"', '"antigravity"')
        with mock.patch.object(r, "sefe_sor", side_effect=[('{"oku": ["menu.py", ".env"]}', 0), (p, 0)]) as sef:
            self.assertEqual(len(s.planla("antigravity", "fiyatı artır", [], self.k, r.VARSAYILAN)[1]), 1)
        bir, iki = (a.args[0] for a in sef.call_args_list)
        self.assertNotIn("FIYAT = 7", bir)
        self.assertIn("FIYAT = 7", iki)
        self.assertNotIn("GIZLI = 1", iki)
        self.assertNotIn("- sonnet:", bir)
        self.assertNotIn("Read, Glob", bir)
        with mock.patch.object(r, "isciye_sor", return_value=(p, 1, False)) as isci:
            s.planla("qwen8", "yap", [], self.k, r.VARSAYILAN)
        self.assertEqual(isci.call_args[0][0], "qwen3:8b")

    def test_asamalarin_istemleri(self):
        (self.k / "menu.py").write_text("FIYAT = 7", encoding="utf-8")
        with mock.patch.object(r, "sefe_sor", side_effect=[('{"oku": ["menu.py"]}', 0), (" Fiyat 7 TL. ", 0)]) as sef:
            self.assertEqual(s.arastir("antigravity", "opus", "fiyatı artır", [], self.k, r.VARSAYILAN), "Fiyat 7 TL.")
        self.assertIn("Planı Claude Opus yapacak", sef.call_args[0][0])
        self.assertIn("FIYAT = 7", sef.call_args[0][0])
        self.assertTrue(sef.call_args[1]["web"])
        with mock.patch.object(r, "sefe_sor", return_value=(" ", 0)), self.assertRaisesRegex(r.Bekle, "boş döndü"):
            s.arastir("opus", "opus", "x", [], self.k, r.VARSAYILAN)
        with mock.patch.object(r, "sefe_sor", return_value=(plan(dosya="menu.py", kime="sonnet"), 1)) as sef:
            isler = s.planla("antigravity", "fiyatı artır", [], self.k, r.VARSAYILAN, bas="opus", yazar="gpt", arastirma=("Antigravity", "NOT"))[1]
        istem = sef.call_args[0][0]
        self.assertIn("<arastirma>\nNOT", istem)
        self.assertIn("- sonnet:", istem)  # Planı Google yapsa da baş şef Claude: ekibi iş alabilir.
        self.assertIn("GPT-6.3 Astra yazacak, sen yazma", istem)
        self.assertNotIn(dil.yon(s.PROMPT_KURALI), istem)
        self.assertNotIn(dil.yon(s.TEST_ORNEGI), istem)
        yeni = {"gorev": "UZUN", "test": "assert 1", "kime": "opus", "dosya": "../x"}
        with mock.patch.object(r, "sefe_sor", return_value=(json.dumps({"isler": [yeni]}), 1)) as sef:
            son = s.prompt_yaz("gpt", "Antigravity", isler, "artır", [], self.k, r.VARSAYILAN)
        self.assertEqual(son, [{**isler[0], "gorev": "UZUN", "test": "assert 1"}])  # Yapanı ve dosyayı değiştiremez.
        self.assertIn(dil.yon(s.PROMPT_KURALI), sef.call_args[0][0])
        self.assertIn("FIYAT = 7", sef.call_args[0][0])  # Planda adı geçen dosyanın içeriğini istemeden görür.
        for kotu in ("yok", '{"isler": []}', '{"isler": [{"test": ""}]}', '{"isler": ["x"]}'):
            with mock.patch.object(r, "sefe_sor", return_value=(kotu, 1)), self.assertRaisesRegex(r.Bekle, "beklenen biçimde"):
                s.prompt_yaz("opus", "Antigravity", isler, "artır", [], self.k, r.VARSAYILAN)

    def test_plan_eski_plani_ve_ponytaili_gorur(self):
        (self.k / "m.py").touch()
        with mock.patch.object(r, "sefe_sor", return_value=(plan(), 1)) as sef:
            isler = s.planla("opus", "ikinci işi çıkar", [], self.k, r.VARSAYILAN, bekleyen={"isler": ["ESKI IS"]})[1]
            self.assertIn("ESKI IS", sef.call_args[0][0])
            self.assertIn("<ponytail>", sef.call_args[0][0])
            self.assertIn("<antialgorithm>", sef.call_args[0][0])
            s.planla("opus", "x", [], self.k, {**r.VARSAYILAN, "eklentiler": {"antialgorithm": False}})
            self.assertNotIn("<antialgorithm>", sef.call_args[0][0])
        self.assertTrue(isler[0]["var"])
        self.assertIn("## Interfaces", r.ozgunluk(r.VARSAYILAN, "index.html"))
        self.assertNotIn("## Interfaces", r.ozgunluk(r.VARSAYILAN, "a.py"))
        self.assertIsNone(r.ust_modul("chefs").secret(r.ozgunluk(r.VARSAYILAN, "a.html")))  # Süzgece takılırsa Antigravity hiç çalışmaz.


class Isler(unittest.TestCase):
    def setUp(self):
        g = tempfile.TemporaryDirectory()
        self.addCleanup(g.cleanup)
        self.k = Path(g.name)
        y = mock.patch.object(r, "VERITABANI", self.k / "h.db")
        y.start()
        self.addCleanup(y.stop)
        self.sozler = []

    def bildir(self, soz, **ek):
        self.sozler.append(soz)

    def yap(self, isler, isci=(), sef=(), **kw):
        with mock.patch.object(r, "isciye_sor", side_effect=[(f"```\n{x}\n```", 1, False) for x in isci]) as self.isci, \
                mock.patch.object(r, "sefe_sor", side_effect=[(f"```\n{x}\n```", 1) for x in sef]) as self.sef:
            self.plan = {"no": "1", "sef": "opus", "isler": isler}
            return s.isleri_yap(self.plan, self.k, r.VARSAYILAN, self.bildir, **kw)

    def test_yerel_ve_sef_kendi_isini_yazar(self):
        isler = [{"kime": "qwen8", "dosya": "a.py", "gorev": "a", "test": "from a import a\nassert a == 1", "ek": []},
                 {"kime": "sonnet", "dosya": "b.py", "gorev": "b", "test": "from b import b\nassert b == 2", "ek": ["a.py"]}]
        self.assertTrue(self.yap(isler, ["a = 1"], ["from a import a\nb = a + 1"]))
        self.assertEqual(self.isci.call_args[0][0], "qwen3:8b")
        self.assertEqual(self.sef.call_args[0][1]["sef"], "sonnet")
        self.assertEqual((self.k / "b.py").read_text(encoding="utf-8"), "from a import a\nb = a + 1\n")

    def test_olmayan_is_sonrakileri_durdurur(self):
        i = {"kime": "sonnet", "dosya": "a.py", "gorev": "a", "test": "assert False", "ek": []}
        ilk = {**i, "dosya": "ilk.py", "test": ""}
        self.assertFalse(self.yap([ilk, i, {**i, "dosya": "b.py"}], sef=["x = 1"] * 3))
        self.assertFalse((self.k / "a.py").exists())
        self.assertIn("olmadı", self.sozler[-1])
        self.assertEqual([x["dosya"] for x in self.plan["isler"]], ["a.py", "b.py"])
        self.assertEqual(list(self.plan["degisen"]), ["ilk.py"])

    def test_antigravity_yapamazsa_sef_devralir(self):
        i = {"kime": "antigravity", "dosya": "a.py", "gorev": "a", "test": "", "ek": []}
        self.plan = {"no": "1", "sef": "opus", "isler": [i]}
        with mock.patch.object(r, "sefe_sor", side_effect=[r.Bekle("kota"), ("```\na = 1\n```", 1)]) as sef:
            self.assertTrue(s.isleri_yap(self.plan, self.k, r.VARSAYILAN, self.bildir))
        self.assertEqual([c[0][1]["sef"] for c in sef.call_args_list], ["agy", "opus"])
        self.assertIn("devralıyor. Neden: kota", self.sozler[1])
        self.assertIn("Yazan: Claude Opus", self.sozler[-1])
        with r.hafiza() as db:  # "restoran.py devam" bu işi ikinci kez yapmasın.
            self.assertEqual([d for d, in db.execute("SELECT durum FROM gorev")], ["birakildi", "kontrol_et"])

    def test_geri_al(self):
        (self.k / "Var.txt").write_bytes(b"eski\r\n")
        i = {"kime": "qwen4", "dosya": "Var.txt", "gorev": "a", "test": "", "ek": []}
        # Aynı dosya iki kez, ikincide başka harflerle: yedekte yine ilk hali kalmalı.
        self.assertTrue(self.yap([i, {**i, "dosya": "var.txt" if os.name == "nt" else "Var.txt"}, {**i, "dosya": "yeni.txt"}],
                                 ["bir", "iki", "uc"]))
        self.assertEqual((self.k / "Var.txt").read_bytes(), b"iki\r\n")
        self.assertEqual((self.k / ".restoran/.gitignore").read_text(), "*\n")
        self.assertEqual(s.geri_al(self.plan), [])
        self.assertEqual((self.k / "Var.txt").read_bytes(), b"eski\r\n")
        self.assertFalse((self.k / "yeni.txt").exists())
        saklanan = self.k / ".restoran" / self.plan["yedek"] / "geri-alinan"
        self.assertEqual((saklanan / "yeni.txt").read_text(), "uc\n")
        self.assertEqual(s.geri_al(self.plan), ["Var.txt", "yeni.txt"])

    def test_geri_al_sonradan_degisene_dokunmaz(self):
        self.yap([{"kime": "qwen4", "dosya": "a.txt", "gorev": "a", "test": "", "ek": []}], ["bir"])
        (self.k / "a.txt").write_text("elle", encoding="utf-8")
        self.assertEqual(s.geri_al(self.plan), ["a.txt"])
        self.assertEqual((self.k / "a.txt").read_text(encoding="utf-8"), "elle")

    def test_yarida_kapanan_deneme_geri_alinabilir(self):
        yedek = self.k / ".restoran/yedek/1"
        yedek.mkdir(parents=True)
        (yedek / "a.py").write_text("eski")
        tur = {"klasor": str(self.k), "yedek": "yedek/1", "degisen": {}, "denenen": "a.py"}
        (self.k / "a.py").write_text("eski")
        s.yarim_dosya(tur)
        self.assertEqual(tur["degisen"], {})
        (self.k / "a.py").write_text("yarım", encoding="utf-8")
        s.yarim_dosya(tur)
        self.assertEqual(s.geri_al(tur), [])
        self.assertEqual((self.k / "a.py").read_text(), "eski")

    def test_yerel_sef_takilan_isi_duzeltmez(self):
        """Küçük model yönergeyi cevaba kopyalar; ona düzeltme sorulmaz, cevabı olduğu gibi görünür."""
        plan = {"isler": [{"dosya": "a.py", "gorev": "x", "test": "assert 0"}], "takildi": "AssertionError"}
        cevap = 'Rapor\n```json\n{"test": "assert 1"}\n```'
        for sef, beklenen in (("gemma", (cevap, {})), ("opus", ("Rapor", {"test": "assert 1"}))):
            with mock.patch.object(r, "sefe_sor", return_value=(cevap, 1)) as sor:
                self.assertEqual(s.raporla({**plan, "sef": sef}, "", [], str(self.k), {}), beklenen)
            self.assertEqual("AssertionError" in sor.call_args[0][0], sef == "opus")

    def test_durdur(self):
        self.assertFalse(self.yap([{"kime": "qwen4"}], dur=lambda: True))
        self.assertEqual(len(self.plan["isler"]), 1)
        self.isci.assert_not_called()


if __name__ == "__main__":
    unittest.main()
