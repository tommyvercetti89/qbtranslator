"""i18n catalog and formatting tests."""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from qbtranslator.i18n import I18n, resolve_language

LOCALES = Path(__file__).resolve().parents[1] / "src" / "qbtranslator" / "locales"


class I18nTests(unittest.TestCase):
    @staticmethod
    def _catalog(language: str) -> dict[str, str]:
        with open(LOCALES / f"{language}.json", encoding="utf-8") as handle:
            return json.load(handle)

    def test_catalog_keys_match(self) -> None:
        self.assertEqual(set(self._catalog("tr")), set(self._catalog("en")))

    def test_turkish_and_english_lookup(self) -> None:
        self.assertEqual(I18n("tr").t("nav.history"), "Geçmiş")
        self.assertEqual(I18n("en").t("nav.history"), "History")

    def test_format_parameters(self) -> None:
        english = I18n("en")
        self.assertEqual(english.t("translate.char_count", count=5), "5 characters")
        self.assertEqual(
            english.t("settings.engine_host", host="example.com"),
            "Text is sent to example.com.",
        )

    def test_placeholders_match(self) -> None:
        english = self._catalog("en")
        for key, value in self._catalog("tr").items():
            self.assertEqual(
                set(re.findall(r"{(\w+)}", value)), set(re.findall(r"{(\w+)}", english[key])), key
            )

    def test_every_key_in_code_exists(self) -> None:
        catalog = self._catalog("en")
        source = "\n".join(p.read_text(encoding="utf-8") for p in LOCALES.parent.rglob("*.py"))
        used = set(re.findall(r'\bt\(\s*"([a-z_.0-9]+)"', source))
        self.assertGreater(len(used), 100)
        self.assertEqual(used - set(catalog), set())

    def test_resolve_explicit_language(self) -> None:
        self.assertEqual(resolve_language("en"), "en")
        self.assertEqual(resolve_language("tr"), "tr")

    def test_catalogs_have_no_em_dash(self) -> None:
        for language in ("tr", "en"):
            for key, value in self._catalog(language).items():
                self.assertNotIn("\u2014", value, f"{language}:{key}")
                self.assertNotIn("\u2013", value, f"{language}:{key}")


if __name__ == "__main__":
    unittest.main()
