import json
from pathlib import Path
import tempfile
import unittest

from scripts import acceptance


class AcceptanceTest(unittest.TestCase):
    candidate = {"version_code": 410401, "version_name": "41.4.0", "sha256": "a" * 64,
                 "url": "https://lf9-apk.ugapk.cn/package/apk/aweme/5072_410401/test.apk"}
    status = {"result": "passed", "versionCode": 410401, "apkSha256": "a" * 64, "nativeBaseline": "no new video",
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

    failure = {"result": "failed", "versionCode": 410401, "apkSha256": "a" * 64,
               "stage": "video validation", "validationFailure": True, "signals": []}
    network = {"active_default": True, "android_error_markers": [],
               "android_https": {"douyin_web": "http_200", "douyin_api_host": "http_404"}}

    def test_confirmed_failure_requires_fresh_success_before_reuse(self):
        fingerprint = "c" * 64
        path = acceptance.register(self.root, self.candidate, self.status, fingerprint, 25, 1)
        fixtures = (self.root / "regression.json").read_bytes()
        self.assertTrue(acceptance.invalidate(self.root, self.candidate, self.failure, fingerprint))
        self.assertFalse(acceptance.reusable(self.root, self.candidate, fingerprint))
        self.assertFalse(acceptance.invalidate(self.root, self.candidate, self.failure, fingerprint))
        self.assertEqual((self.root / "regression.json").read_bytes(), fixtures)
        self.assertEqual(json.loads((self.root / "versions.json").read_text()), [410301, 410401])
        acceptance.register(self.root, self.candidate, self.status, fingerprint, 27, 1)
        self.assertTrue(acceptance.reusable(self.root, self.candidate, fingerprint))
        self.assertEqual(json.loads(path.read_text())["runId"], 27)

    def test_environment_and_unrelated_failures_preserve_acceptance(self):
        fingerprint = "c" * 64
        path = acceptance.register(self.root, self.candidate, self.status, fingerprint, 25, 1)
        original = path.read_bytes()
        for changes in ({"stage": "framework setup"}, {"validationFailure": False},
                        {"signals": ["network_error"]}, {"result": "passed"}, {"versionCode": 410301},
                        {"apkSha256": "b" * 64}, {"stage": "module save", "network": {"active_default": False}}):
            with self.subTest(changes=changes):
                self.assertFalse(acceptance.invalidate(self.root, self.candidate,
                                                       dict(self.failure, **changes), fingerprint))
        self.assertFalse(acceptance.invalidate(self.root, self.candidate, self.failure, "d" * 64))
        self.assertEqual(path.read_bytes(), original)

    def test_save_and_long_press_failures_invalidate_only_verified_inputs(self):
        for stage in ("module save", "long-press hook verification"):
            with self.subTest(stage=stage):
                acceptance.register(self.root, self.candidate, self.status, "c" * 64, 25, 1)
                status = dict(self.failure, stage=stage, network=self.network)
                self.assertTrue(acceptance.invalidate(self.root, self.candidate, status, "c" * 64))

    def test_default_route_alone_does_not_prove_douyin_is_reachable(self):
        fingerprint = "c" * 64
        path = acceptance.register(self.root, self.candidate, self.status, fingerprint, 25, 1)
        original = path.read_bytes()
        for changes in ({"android_https": {"probe": "unavailable"}},
                        {"android_https": {"douyin_web": "http_200", "douyin_api_host": "dns_failed"}},
                        {"android_https": {"douyin_web": "timeout", "douyin_api_host": "http_403"}},
                        {"android_https": {"douyin_web": "http_503", "douyin_api_host": "http_404"}},
                        {"android_error_markers": ["UnknownHostException"]}):
            with self.subTest(changes=changes):
                status = dict(self.failure, stage="module save", network=dict(self.network, **changes))
                self.assertFalse(acceptance.invalidate(self.root, self.candidate, status, fingerprint))
                self.assertEqual(path.read_bytes(), original)

    def test_success_for_another_apk_cannot_restore_acceptance(self):
        with self.assertRaises(ValueError):
            acceptance.register(self.root, self.candidate, dict(self.status, apkSha256="b" * 64), "c" * 64, 23, 1)
        self.assertFalse(acceptance.reusable(self.root, self.candidate, "c" * 64))
