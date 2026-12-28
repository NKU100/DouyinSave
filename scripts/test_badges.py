import json
import tempfile
import unittest
from pathlib import Path

from scripts import badges


class BadgeTest(unittest.TestCase):
    def setUp(self):
        self.run = {
            "path": badges.COMPATIBILITY, "event": "schedule", "conclusion": "success",
            "status": "completed", "head_branch": "main",
            "head_repository": {"full_name": badges.REPOSITORY},
            "run_number": 3, "run_attempt": 2, "id": 10, "head_sha": "1" * 40,
        }
        self.report = {
            "version_name": "42.1.0", "version_code": 420101, "sha256": "a" * 64,
            "newer": "true", "verified": "false",
        }
        self.jobs = {
            "candidate": {"steps": []},
            "static": {"conclusion": "success"},
            "smoke": {"conclusion": "skipped"},
        }

    def test_shared_checker_requires_independent_judgment_for_green(self):
        jobs = {"prepare": {"conclusion": "success", "steps": []}, "result": {"conclusion": "success"},
                "smoke": {"conclusion": "success"}}
        self.assertEqual(badges.appearance(self.run, self.report, jobs), ("运行通过", "brightgreen"))
        jobs["result"]["conclusion"] = "skipped"
        self.assertNotEqual(badges.appearance(self.run, self.report, jobs)[1], "brightgreen")

    def test_shared_reuse_is_not_a_fresh_pass(self):
        self.report.update(verified="true", newer="false")
        confirmed = {"name":"Confirm reusable runtime acceptance", "conclusion":"success"}
        jobs = {"prepare": {"conclusion":"success", "steps":[confirmed]},
                "result": {"conclusion":"success"}, "smoke":{"conclusion":"skipped"}}
        self.assertEqual(badges.appearance(self.run, self.report, jobs), ("已兼容", "brightgreen"))
        confirmed["conclusion"] = "skipped"
        self.assertNotEqual(badges.appearance(self.run, self.report, jobs)[1], "brightgreen")

    def test_pending_and_static_only_are_not_green(self):
        pending = badges.badge_record(self.run, self.report, self.jobs)
        self.assertEqual((pending["message"], pending["color"]), ("42.1.0 · 待运行验证", "yellow"))
        self.report.update(newer="false", verified="true")
        static = badges.badge_record(self.run, self.report, self.jobs)
        self.assertEqual((static["message"], static["color"]), ("42.1.0 · 固定样本回归通过", "blue"))

    def test_green_requires_runtime_and_candidate_evidence(self):
        self.jobs["smoke"]["conclusion"] = "success"
        self.assertEqual(badges.appearance(self.run, self.report, self.jobs), ("运行通过", "brightgreen"))
        self.assertEqual(badges.appearance(self.run, {}, self.jobs)[1], "lightgrey")

    def test_runtime_success_cannot_replace_static_regression(self):
        self.jobs["static"]["conclusion"] = "skipped"
        self.jobs["smoke"]["conclusion"] = "success"
        self.assertEqual(badges.appearance(self.run, self.report, self.jobs)[1], "lightgrey")

    def test_reuse_requires_confirmed_evidence_and_current_static_success(self):
        self.report.update(newer="false", verified="true")
        step = {"name": "Confirm reusable runtime acceptance", "conclusion": "success"}
        self.jobs["acceptance"] = {"conclusion": "success", "steps": [step]}
        self.assertEqual(badges.appearance(self.run, self.report, self.jobs), ("已兼容", "brightgreen"))
        step["conclusion"] = "skipped"
        self.assertEqual(badges.appearance(self.run, self.report, self.jobs)[1], "blue")
        step["conclusion"] = "success"
        self.jobs["static"]["conclusion"] = "failure"
        self.assertEqual(badges.appearance(self.run, self.report, self.jobs)[1], "red")

    def test_download_failure_does_not_invent_a_version(self):
        self.run["conclusion"] = "failure"
        self.jobs["candidate"]["steps"] = [
            {"name": "Find and verify the Douyin APK", "conclusion": "failure"},
        ]
        record = badges.badge_record(self.run, {}, self.jobs)
        self.assertEqual((record["message"], record["color"]), ("APK 获取或校验失败", "red"))
        self.assertNotIn("versionCode", record)

    def test_only_trusted_main_events_are_accepted(self):
        event = {"repository": {"full_name": badges.REPOSITORY}, "workflow_run": self.run}
        self.assertIs(badges.trusted_run(event), self.run)
        self.run["head_repository"]["full_name"] = "someone/Fork"
        with self.assertRaisesRegex(ValueError, "first-party main"):
            badges.trusted_run(event)

    def test_invalid_evidence_cannot_supply_a_version(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "candidate.json"
            path.write_text(json.dumps(self.report))
            self.assertEqual(badges.read_evidence(path), self.report)
            path.write_text(json.dumps({**self.report, "version_name": "bad value\n"}))
            self.assertEqual(badges.read_evidence(path), {})

    def test_newer_run_takes_priority_over_old_rerun(self):
        old_rerun = {"runNumber": 3, "runAttempt": 9}
        new_run = {"runNumber": 4, "runAttempt": 1}
        self.assertLess(badges.run_order(old_rerun), badges.run_order(new_run))
        self.assertLess(badges.run_order(new_run), badges.run_order({**new_run, "runAttempt": 2}))
