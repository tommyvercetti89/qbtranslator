"""Panodaki gizli veri denetimi. Örneklerin tamamı uydurma veya herkese açık test değeridir."""

from __future__ import annotations

import unittest

from qbtranslator.core.sensitive import detect


class SensitiveTests(unittest.TestCase):
    def test_private_data_is_recognized(self) -> None:
        for text, kind in (
            ("-----BEGIN OPENSSH PRIVATE KEY-----\nabc", "private_key"),
            ("token: " + "ghp_" + "a1B2" * 9, "api_key"),
            ("sk-" + "x9Y8" * 8, "api_key"),
            ("Kartım 4111 1111 1111 1111, son kullanma 01/30", "card"),
            ("5555-5555-5555-4444", "card"),
            ("TR33 0006 1005 1978 6457 8413 26", "iban"),
            ("DE89370400440532013000", "iban"),
            ("TC: 10000000146", "identity"),
            ("Qw3rty!uiop", "password"),
        ):
            self.assertEqual(detect(text), kind, text)

    def test_ordinary_text_is_not_flagged(self) -> None:
        for text in (
            "",
            "Merhaba dünya",
            "The meeting is at 10:30 on 24.12.2026.",
            "Sipariş numaranız 4111 1111 1111 1112",
            "0532 123 45 67",
            "12345678901",
            "0000 0000 0000 0000",
            "Windows11",
            "C:\\Users\\Ali\\Belgeler",
            "https://Example.com/A1?b=2",
            "Ali.Veli1@ornek.com",
            "getUserById(42)",
            "self.assertEqual(a, 1)",
        ):
            self.assertEqual(detect(text), "", text)


if __name__ == "__main__":
    unittest.main()
