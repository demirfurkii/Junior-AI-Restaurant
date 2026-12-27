"""Are all texts translated, and does every translation fit its place?"""
from __future__ import annotations

import os
import re
import sys
import unittest
from collections import Counter
from pathlib import Path

from restaurant import i18n, system

from .support import Case

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import texts  # noqa: E402

CODES = sorted(set(i18n.LANGUAGES) - {"en"})


def marks(text: str) -> Counter:
    """What has to be the same in every language: places for values, bold text, code and line breaks."""
    return Counter(re.findall(r"\{\d\}|\*\*|`|\n", text))


class Languages(Case):
    def test_the_files(self) -> None:
        self.assertEqual(texts.languages(), CODES)
        self.assertEqual([place for place in texts.Python().unclear if "(" not in place], [])

    def test_every_text_is_translated_once(self) -> None:
        for code in CODES:
            known, wanted = texts.dictionary(code), texts.wanted(code)
            with self.subTest(code):
                self.assertEqual([text for text in wanted if text not in known], [], "missing")
                self.assertEqual([text for text in known if text not in wanted], [], "not used any more")
                self.assertEqual([text for text, translation in known.items() if not translation.strip()], [], "empty")

    def test_every_translation_fits(self) -> None:
        everyone = texts.wanted("de")
        for code in CODES:
            for text, translation in texts.dictionary(code).items():
                with self.subTest(code, text=text[:60]):
                    if text in everyone:
                        self.assertEqual(marks(translation), marks(text))
                        self.assertEqual((text[:1].isspace(), text[-1:].isspace()), (translation[:1].isspace(), translation[-1:].isspace()))
                    else:  # A Turkish instruction says itself in which language to answer and may leave that place out.
                        self.assertLessEqual(set(re.findall(r"\{\d\}", translation)), set(re.findall(r"\{\d\}", text)))

    def test_a_missing_text_stays_english(self) -> None:
        i18n.choose("de")
        self.assertEqual(i18n.tr("Not in any file: {0}", 3), "Not in any file: 3")
        self.assertIn("German", i18n.reply_language())
        i18n.choose("xx")
        self.assertEqual((i18n.code(), i18n.direction()), ("en", "ltr"))

    @unittest.skipIf(system.WINDOWS, "Windows tells its language in another way")
    def test_the_language_of_the_computer(self) -> None:
        self.patch(os, "environ", dict(os.environ))
        for name in ("LC_ALL", "LC_MESSAGES"):
            os.environ.pop(name, None)
        for system_name, code in (("tr_TR.UTF-8", "tr"), ("pt_PT.UTF-8", "pt-BR"), ("zh_CN.UTF-8", "zh-Hans"), ("zh_TW.UTF-8", "en"), ("C.UTF-8", "en"), ("", "en")):
            os.environ["LANG"] = system_name
            self.assertEqual(i18n.from_system(), code, system_name)


if __name__ == "__main__":
    unittest.main()
