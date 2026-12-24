"""Yeni sürüm denetimi."""

from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from qbtranslator.core import updates


def reply(**fields):
    return patch.object(updates, "http_get", return_value=json.dumps(fields))


class UpdateTests(unittest.TestCase):
    def test_versions_are_compared_as_numbers(self) -> None:
        for tag, found in (("v2.10.0", True), ("2.9.1", True), ("v2.9.0", False), ("v1.99.99", False)):
            with reply(tag_name=tag):
                self.assertEqual(updates.find_update("2.9.0") is not None, found, tag)

    def test_link_never_comes_from_the_response(self) -> None:
        with reply(tag_name="v9.0.0", html_url="https://kotu.example/indir.exe"):
            release = updates.find_update("2.0.0")
        self.assertEqual(
            release.url, "https://github.com/tommyvercetti89/qbtranslator/releases/tag/v9.0.0"
        )

    def test_drafts_and_unexpected_replies_are_ignored(self) -> None:
        for fields in (
            {"tag_name": "v9.0.0", "draft": True},
            {"tag_name": "v9.0.0", "prerelease": True},
            {"tag_name": "v9.0.0-beta"},
            {"tag_name": "../../9.0.0"},
            {"tag_name": None},
            {},
        ):
            with reply(**fields):
                self.assertIsNone(updates.find_update("2.0.0"), fields)

    def test_only_the_version_address_is_requested(self) -> None:
        with reply() as get:
            updates.find_update()
        get.assert_called_once_with(
            "https://api.github.com/repos/tommyvercetti89/qbtranslator/releases/latest"
        )


if __name__ == "__main__":
    unittest.main()
