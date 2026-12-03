import json
from pathlib import Path
import tempfile
import unittest

from scripts import acceptance


class AcceptanceTest(unittest.TestCase):
    candidate = {"version_code": 410401, "version_name": "41.4.0", "sha256": "a" * 64,
                 "url": "https://lf9-apk.ugapk.cn/package/apk/aweme/5072_410401/test.apk"}
    status = {"result": "passed", "versionCode": 410401, "nativeBaseline": "no new video",
              "longPress": {"hookMatched": True, "softwareWindowApplied": True, "entryRestored": True,
                            "entryCounts": {"native baseline": 0, "module save": 1}},
              "videoSha256": "b" * 64}

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        (self.root / "versions.json").write_text("[410301]\n")
        (self.root / "regression.json").write_text('[{"version_code": 410301}]\n')

    def test_registers_new_candidate_and_reuses_exact_inputs(self):
        path = acceptance.register(self.root, self.candidate, self.status, "c" * 64, 25, 1)
        self.assertTrue(acceptance.reusable(self.root, self.candidate, "c" * 64))
        self.assertFalse(acceptance.reusable(self.root, self.candidate, "d" * 64))
        self.assertFalse(acceptance.reusable(self.root, dict(self.candidate, sha256="e" * 64), "c" * 64))
        self.assertEqual(json.loads((self.root / "versions.json").read_text()), [410301, 410401])
        self.assertEqual(json.loads((self.root / "regression.json").read_text())[-1]["sha256"], "a" * 64)
        original = path.read_bytes()
        acceptance.register(self.root, self.candidate, self.status, "c" * 64, 26, 1)
        self.assertEqual(path.read_bytes(), original)

    def test_rejects_invalid_evidence_without_registering(self):
        for status in (dict(self.status, versionCode=410301), dict(self.status, result="failed"),
                       dict(self.status, longPress=dict(self.status["longPress"], entryRestored=False))):
            with self.subTest(status=status), self.assertRaises(ValueError):
                acceptance.register(self.root, self.candidate, status, "c" * 64, 25, 1)
        self.assertEqual(json.loads((self.root / "versions.json").read_text()), [410301])
        self.assertFalse((self.root / "acceptance").exists())
