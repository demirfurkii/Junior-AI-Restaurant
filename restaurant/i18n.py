"""The language of the program. English is in the code; the other languages are in locales/<code>.json.

To add a language, copy a file in locales/, translate the right-hand sides and add its code to LANGUAGES. A text that is
missing in a file is shown in English.
"""
from __future__ import annotations

import json
import os
from typing import TypeVar

from . import paths

_T = TypeVar("_T")

LANGUAGES = {  # code: (English name, own name)
    "en": ("English", "English"), "tr": ("Turkish", "Türkçe"), "de": ("German", "Deutsch"), "fr": ("French", "Français"),
    "es": ("Spanish", "Español"), "pt-BR": ("Brazilian Portuguese", "Português (Brasil)"), "it": ("Italian", "Italiano"),
    "nl": ("Dutch", "Nederlands"), "pl": ("Polish", "Polski"), "ru": ("Russian", "Русский"), "uk": ("Ukrainian", "Українська"),
    "ar": ("Arabic", "العربية"), "hi": ("Hindi", "हिन्दी"), "id": ("Indonesian", "Bahasa Indonesia"),
    "vi": ("Vietnamese", "Tiếng Việt"), "ja": ("Japanese", "日本語"), "ko": ("Korean", "한국어"),
    "zh-Hans": ("Simplified Chinese", "简体中文"),
}
RIGHT_TO_LEFT = {"ar"}
# The word "password" in these languages. The value next to it is hidden before a text is backed up or leaves the computer.
PASSWORD_WORDS = (
    r"passwort|kennwort|contraseña|mot de passe|\bsenha|wachtwoord|hasł[oa]|парол[ьяі]|كلمة (?:المرور|السر)|पासवर्ड|mật khẩu"
    r"|kata sandi|パスワード|비밀번호|암호(?!화)|密[码碼]"
)
_code, _words = "en", {}


def dictionary(code: str) -> dict[str, str]:
    path = paths.LOCALES / f"{code}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def choose(code: str) -> None:
    global _code, _words
    _code = code if code in LANGUAGES else "en"
    _words = dictionary(_code)


def code() -> str:
    return _code


def words() -> dict[str, str]:
    return _words


def direction() -> str:
    return "rtl" if _code in RIGHT_TO_LEFT else "ltr"


def from_system() -> str:
    """The language of the computer if the program speaks it, else English."""
    names = [os.environ.get(name, "") for name in ("LC_ALL", "LC_MESSAGES", "LANG")]
    if os.name == "nt":
        import ctypes
        import locale
        names.insert(0, locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), ""))
    wanted = next((name.split(".")[0].replace("_", "-").lower() for name in names if name), "")
    if wanted.startswith("zh") and not wanted.startswith(("zh-tw", "zh-hk", "zh-mo")):
        return "zh-Hans"
    known = {name.lower(): name for name in LANGUAGES}
    return known.get(wanted) or known.get(wanted.split("-")[0]) or next(
        (name for name in LANGUAGES if name.lower().split("-")[0] == wanted.split("-")[0] and name != "zh-Hans"), "en")


def tr(text: str, *values) -> str:
    """The text in the chosen language, with the values in the places of {0}, {1}."""
    text = _words.get(text, text)
    return text.format(*values) if values else text


# Instructions for the models, terminal output and very rare errors: these exist only in English and Turkish.
tr_core = tr


def later(texts: _T) -> _T:
    """Marks texts that stand in a table and are translated where they are shown. tools/texts.py finds them by it."""
    return texts


def reply_language() -> str:
    """For the instructions, which would otherwise be answered in their own language, or in the one of the computer's time zone."""
    return tr_core("in the language the user's request is written in, wherever they live (if unclear, {0})", LANGUAGES[_code][0])


choose(os.environ.get("JUNIOR_LANGUAGE", "en"))
