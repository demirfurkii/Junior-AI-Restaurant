import io
import json
import ssl
import unittest
import urllib.error
from unittest import mock

import bildirim as b
import test_restoran  # noqa: F401  (konsol UTF-8 ayarı)

# RFC 8291 Ek A'daki telefon.
TELEFON = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
KIMLIK = "BTBZMqHH6r4Tts7J_aSIgg"
ABONE = {"endpoint": "https://web.push.apple.com/Qx", "expirationTime": None, "keys": {"p256dh": TELEFON, "auth": KIMLIK}}


class Sifre(unittest.TestCase):
    def test_resmi_ornekler(self):
        self.assertEqual(b.b64(b.sifrele(  # RFC 8291 Ek A
            b"When I grow up, I want to be a watermelon", b.coz(TELEFON), b.coz(KIMLIK),
            int.from_bytes(b.coz("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"), "big"), b.coz("DGv6ra1nlYgDCS1FRnbzlw"))),
            "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl"
            "7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN")
        self.assertEqual(b.imzala(  # RFC 6979 A.2.5
            0xC9AFA9D845BA75166B5C215767B1D6934E50C3DB36E89B127B8A622B120F6721, b"sample",
            0xA6E3C57DD01ABE90086538398355DD4C3B17AA873382B0F24D6129493D8AAD60).hex(),
            "efd48b2aacb6a8fd1140dd9cd45e81d69d2c877b56aaf991c34d0ea84eaf3716"
            "f7cb1c942d657c41d436c7a1b6e29f65f3e900dbb9aff4064dc4ab2f843acda8")
        self.assertEqual(b.aes(bytes(range(16)), bytes.fromhex("00112233445566778899aabbccddeeff")).hex(),  # FIPS 197 C.1
                         "69c4e0d86a7b0430d8cdb78070b4c55a")

    def test_yalnizca_bilinen_bildirim_sunuculari(self):
        for adres in ("https://web.push.apple.com/Q", "https://fcm.googleapis.com/fcm/send/x", "https://wns2-par02p.notify.windows.com/w/?token=x"):
            self.assertEqual(b.abone_oku({**ABONE, "endpoint": adres}), {"adres": adres, "telefon": TELEFON, "kimlik": KIMLIK})
        for adres in ("http://web.push.apple.com/Q", "https://192.168.1.1/x", "https://kotupush.apple.com.kotu.site/x", "https://xpush.apple.com/x",
                      "https://web.push.apple.com@kotu.site/x", "https://web.push.apple.com:22/x", "https://localhost/x", "", "x"):
            with self.assertRaises(ValueError, msg=adres):
                b.abone_oku({**ABONE, "endpoint": adres})
        for ek in ({"p256dh": TELEFON[:-4] + "AAAA"}, {"p256dh": "AAAA"}, {"auth": "AAAA"}):  # Eğri dışı nokta, kısa anahtar.
            with self.assertRaises(ValueError, msg=ek):
                b.abone_oku({**ABONE, "keys": {**ABONE["keys"], **ek}})


class Yolla(unittest.TestCase):
    def yolla(self, *cevaplar):
        with mock.patch.object(b.urllib.request, "urlopen", side_effect=cevaplar) as ac, mock.patch.object(b.subprocess, "run") as curl:
            try:
                return b.yolla(7, b.abone_oku(ABONE), "Sohbet", "İş bitti", "https://ev.ornek/?s=1"), ac, curl
            except OSError as hata:
                return str(hata), ac, curl

    def hata(self, kod, neden):
        return urllib.error.HTTPError("https://web.push.apple.com/Qx", kod, "", {}, io.BytesIO(json.dumps({"reason": neden}).encode()))

    def test_sunucunun_cevabi(self):
        sonuc, ac, _ = self.yolla(mock.MagicMock())
        istek = ac.call_args[0][0]
        self.assertTrue(sonuc)
        self.assertEqual((istek.get_method(), istek.get_header("Ttl"), istek.get_header("Content-encoding")), ("POST", "86400", "aes128gcm"))
        self.assertNotIn(b"Sohbet", istek.data)
        # Apple belgenin saatte birden sık yenilenmesini istemiyor.
        self.assertEqual(self.yolla(mock.MagicMock())[1].call_args[0][0].get_header("Authorization"), istek.get_header("Authorization"))
        self.assertIs(self.yolla(self.hata(410, "Unregistered"))[0], False)
        self.assertIn("web.push.apple.com 403", self.yolla(self.hata(403, "BadJwtToken"))[0])

    def test_eksik_kok_sertifika_bir_kez_getirilir(self):
        yok = urllib.error.URLError(ssl.SSLCertVerificationError("unable to get local issuer certificate"))
        sonuc, ac, curl = self.yolla(yok, mock.MagicMock())
        self.assertEqual((sonuc, ac.call_count), (True, 2))
        self.assertEqual(curl.call_args[0][0][-1], "https://web.push.apple.com")
        sonuc, ac, _ = self.yolla(yok, yok)
        self.assertEqual(ac.call_count, 2)
        self.assertIn("unable to get local issuer", sonuc)
        _, ac, curl = self.yolla(urllib.error.URLError("ağ yok"))
        self.assertEqual((ac.call_count, curl.called), (1, False))


if __name__ == "__main__":
    unittest.main()
