import io
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import compatibility as check


class CompatibilityTest(unittest.TestCase):
    download = ("http://imtt2.dd.qq.com/sjy.00009/apk/example.apk"
                "?fsname=com.ss.android.ugc.aweme_41.3.0.apk")
    tools = Path("/build-tools")
    apk = Path("douyin.apk")

    def test_manual_apk_is_forwarded_only_to_read_only_validation(self):
        workflow = Path(__file__).resolve().parents[1] / ".github/workflows/compatibility.yml"
        validation, register = workflow.read_text().split("\n  register:\n", 1)
        inputs = validation.split("\n    with:\n", 1)[1].split("\n    secrets:\n", 1)[0]
        self.assertIn("      apk_url: ${{ inputs.apk_url || '' }}", inputs.splitlines())
        self.assertRegex(inputs, r"operation: .*inputs\.apk_url == '' .*'track' \|\| 'verify'")
        self.assertIn("inputs.apk_url == ''", register)

    def test_discovery_ignores_lite_and_duplicate_links(self):
        lite = self.download.replace("ugc.aweme_", "ugc.aweme.lite_")
        page = " ".join(f'{{"download_url":"{url}"}}' for url in (lite, self.download, self.download))
        self.assertEqual(check.discover(page), self.download.replace("http:", "https:", 1))

    def test_discovery_rejects_ambiguous_links(self):
        other = self.download.replace("example.apk", "other.apk")
        page = " ".join(f'{{"download_url":"{url}"}}' for url in (self.download, other))
        with self.assertRaisesRegex(ValueError, "found 2"):
            check.discover(page)

    def test_url_rejects_injected_workflow_output_and_other_hosts(self):
        url = self.download.replace("http:", "https:", 1)
        for invalid in (url + "\nnewer=true", url.replace("dd.qq.com", "example.com")):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                check.validate_url(invalid)

    def test_download_rejects_a_range_for_different_bytes(self):
        class Response(io.BytesIO):
            status = 206
            headers = {"Content-Range": "bytes 0-2/6"}

        with patch.object(check, "get", side_effect=lambda *args, **kwargs: Response(b"abc")), \
                patch.object(check.time, "sleep") as sleep:
            with self.assertRaisesRegex(ValueError, "did not return the requested range"):
                check.download_chunk(self.download, 3, 6)
        self.assertEqual(sleep.call_count, 2)

    def test_signature_and_package_are_both_required(self):
        certificate = f"V3.0 Signer: certificate SHA-256 digest: {check.SIGNER}\n"
        manifest = "package: name='com.ss.android.ugc.aweme' versionCode='410301' versionName='41.3.0'\n"
        with patch.object(check, "command", side_effect=[certificate, manifest]), \
                patch.object(check, "digest", return_value="apk-sha"):
            self.assertEqual(check.verify(self.apk, self.tools),
                             {"version_code": 410301, "version_name": "41.3.0", "sha256": "apk-sha"})
        with patch.object(check, "command", return_value=certificate.replace(check.SIGNER, "a" * 64)):
            with self.assertRaisesRegex(ValueError, "signing certificate"):
                check.verify(self.apk, self.tools)
        with patch.object(check, "command", side_effect=[certificate, manifest.replace("aweme", "aweme.lite")]):
            with self.assertRaisesRegex(ValueError, "package or version"):
                check.verify(self.apk, self.tools)


if __name__ == "__main__":
    unittest.main()
