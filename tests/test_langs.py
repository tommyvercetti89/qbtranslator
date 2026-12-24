"""langs.py arama/normalizasyon testleri."""

from __future__ import annotations

import unittest

from qbtranslator.core.langs import filter_target_languages, fold_text, language_name


class LangTests(unittest.TestCase):
    def test_turkish_fold_handles_dotted_and_dotless_i(self) -> None:
        self.assertEqual(fold_text("İSTANBUL"), "istanbul")
        self.assertIn("isik", fold_text("IŞIK"))
        self.assertEqual(fold_text("Türkçe"), "turkce")

    def test_filter_matches_turkish_without_diacritics(self) -> None:
        codes = {code for _label, code in filter_target_languages("turkce")}
        self.assertIn("tr", codes)

    def test_filter_matches_english_name(self) -> None:
        codes = {code for _label, code in filter_target_languages("english")}
        self.assertIn("en", codes)

    def test_language_names(self) -> None:
        self.assertEqual(language_name("en", "en"), "English")
        self.assertEqual(language_name("pt-XX", "tr"), "Portekizce")
        self.assertEqual(language_name("xx", "tr"), "xx")

    def test_filter_returns_requested_ui_language(self) -> None:
        results = filter_target_languages("turkce", "en")
        self.assertIn(("Turkish", "tr"), results)


if __name__ == "__main__":
    unittest.main()
