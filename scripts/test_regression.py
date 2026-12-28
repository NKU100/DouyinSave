import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import regression


class RegressionTest(unittest.TestCase):
    def test_prepares_the_fixed_fixture_and_preserves_the_local_only_pin(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixture = root / "regression.json"
            fixture.write_text(json.dumps([
                {"version_code": 410101, "sha256": "a" * 64},
                {"version_code": 410301, "sha256": "b" * 64, "url": "https://example.invalid/apk"},
            ]))
            with patch.object(regression, "FIXTURES", fixture), \
                    patch.object(regression.compatibility, "supported_versions", return_value=[410101, 410301]), \
                    patch.object(regression.compatibility, "download") as download, \
                    patch.object(regression.compatibility, "verify",
                                 return_value={"version_code": 410301, "sha256": "b" * 64}):
                self.assertEqual(regression.prepare(root / "apks", root), [410301])
                download.assert_called_once_with("https://example.invalid/apk", root / "apks/douyin-410301.apk")

    def test_rejects_a_replaced_fixture_even_with_the_right_version(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixture = root / "regression.json"
            fixture.write_text(json.dumps([{"version_code": 410301, "sha256": "a" * 64,
                                            "url": "https://example.invalid/apk"}]))
            with patch.object(regression, "FIXTURES", fixture), \
                    patch.object(regression.compatibility, "supported_versions", return_value=[410301]), \
                    patch.object(regression.compatibility, "download"), \
                    patch.object(regression.compatibility, "verify",
                                 return_value={"version_code": 410301, "sha256": "b" * 64}):
                with self.assertRaisesRegex(ValueError, "pinned identity"):
                    regression.prepare(root / "apks", root)

    def test_summary_separates_matched_and_missing_fixtures(self):
        versions = [410101, 410301, 410701]
        paths = ["fixtures/douyin-410301.apk", "fixtures/douyin-410701.apk"]
        with patch.object(regression.compatibility, "supported_versions", return_value=versions):
            partial = regression.coverage_summary(paths)
            complete = regression.coverage_summary([*paths, "fixtures/douyin-410101.apk"])
        passed, skipped = partial.split("\n\n")
        self.assertIn("2/3", passed)
        self.assertIn("410301", passed)
        self.assertIn("410701", passed)
        self.assertNotIn("410101", passed)
        self.assertIn("410101", skipped)
        self.assertIn("3/3", complete)
        self.assertNotIn("跳过", complete)
