"""Uygulamanın dili. Metinlerin İngilizcesi kodda durur, öteki dillerdeki karşılıkları diller/<kod>.json dosyalarında.

Dil eklemek: diller/ klasöründe bir dosyayı yeni kodla çoğalt, sağ tarafları çevir, kodu DILLER'e ekle. Eksik metin İngilizce görünür.
"""
import json
import os
from pathlib import Path

BURASI = Path(__file__).resolve().parent
DILLER = {  # kod: (İngilizce adı, kendi adı)
    "en": ("English", "English"), "tr": ("Turkish", "Türkçe"), "de": ("German", "Deutsch"), "fr": ("French", "Français"),
    "es": ("Spanish", "Español"), "pt-BR": ("Brazilian Portuguese", "Português (Brasil)"), "it": ("Italian", "Italiano"),
    "nl": ("Dutch", "Nederlands"), "pl": ("Polish", "Polski"), "ru": ("Russian", "Русский"), "uk": ("Ukrainian", "Українська"),
    "ar": ("Arabic", "العربية"), "hi": ("Hindi", "हिन्दी"), "id": ("Indonesian", "Bahasa Indonesia"), "vi": ("Vietnamese", "Tiếng Việt"),
    "ja": ("Japanese", "日本語"), "ko": ("Korean", "한국어"), "zh-Hans": ("Simplified Chinese", "简体中文")}
SAGDAN = {"ar"}  # Sağdan sola yazılanlar.
# "Şifre" sözcüğü: yedeğe ve internetteki modellere gitmeden önce yanındaki değer gizlenir.
SIFRE = (r"passwort|kennwort|contraseña|mot de passe|\bsenha|wachtwoord|hasł[oa]|парол[ьяі]|كلمة (?:المرور|السر)|पासवर्ड|mật khẩu|kata sandi"
         r"|パスワード|비밀번호|암호(?!화)|密[码碼]")
KOD, SOZLUK = "en", {}


def sozluk(kod):
    yol = BURASI / f"diller/{kod}.json"
    return json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else {}


def sec(kod):
    global KOD, SOZLUK
    KOD, SOZLUK = kod, sozluk(kod)


def kayitli():
    """Dil seçilebilir olmadan önce uygulama Türkçeydi: ayarı veya girişi olup dili yazmayan kopya Türkçe kalır, yeni kopya İngilizce başlar."""
    try:
        kod = json.loads((BURASI / "ayar.json").read_text(encoding="utf-8-sig")).get("dil", "tr")
    except OSError:
        kod = "tr" if (BURASI / "salon.json").exists() else "en"
    return kod if kod in DILLER else "en"


def tr(metin, *deger):
    """Metnin seçilen dildeki karşılığı; {0}, {1} yerlerine değerler girer."""
    metin = SOZLUK.get(metin, metin)
    return metin.format(*deger) if deger else metin


yon = tr  # Modele giden yönerge, komut çıktısı ve çok seyrek hatalar: yalnızca İngilizcesi ve Türkçesi vardır, öteki dillerde İngilizce kalır.


def cevap():
    """Türkçe yönergelerde "Türkçe" yazar; İngilizce yönerge cevabın dilini buradan alır."""
    return f"in the language the user writes in (if unclear, {DILLER[KOD][0]})"


sec(os.environ.get("RESTORAN_DIL") or kayitli())  # Kurucunun penceresi her yazıyı gösteremeyebilir, İngilizce veya Türkçe ister.
