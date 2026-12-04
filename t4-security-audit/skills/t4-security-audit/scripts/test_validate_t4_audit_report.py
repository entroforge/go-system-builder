#!/usr/bin/env python3
"""Unit tests for the zero-dependency WF-E3 report validator."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

import validate_t4_audit_report as validator  # noqa: E402

FIXTURES = REPO_ROOT / "tests" / "workflows" / "t4-security-audit" / "fixtures"


class ValidateT4AuditReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo_root = Path(self.tmp.name)
        for rel, content in (
            ("internal/agentauth/working.go", "package agentauth\n"),
            ("internal/agentauth/activation.go", "package agentauth\n"),
            ("internal/agentauth/blocked_test.go", "package agentauth\n"),
            ("internal/migration/templates.go", "package migration\n"),
            ("internal/migration/templates_test.go", "package migration\n"),
        ):
            target = self.repo_root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def load(self, name: str):
        return json.loads((FIXTURES / name).read_text(encoding="utf-8"))

    def test_valid_pass_report_with_all_four_risk_tags(self):
        event = self.load("event-pass.json")
        report = self.load("report-pass.json")
        self.assertEqual(validator.validate_report(report, event, repo_root=self.repo_root), [])

    def test_valid_reject_report(self):
        event = self.load("event-reject.json")
        report = self.load("report-reject.json")
        self.assertEqual(validator.validate_report(report, event, repo_root=self.repo_root), [])

    def test_missing_evidence_is_normalized_to_blocker_reject(self):
        event = self.load("event-reject.json")
        report = self.load("report-missing-evidence.json")
        normalized, gaps = validator.normalize_report(report, event)
        self.assertEqual(normalized["conclusion"], "REJECT")
        self.assertTrue(any("missing_evidence" in gap for gap in gaps))
        self.assertEqual(validator.validate_report(report, event, repo_root=self.repo_root), [])

    def test_missing_required_check_is_normalized_to_blocker_reject(self):
        event = self.load("event-reject.json")
        report = self.load("report-reject.json")
        report["checks"] = [check for check in report["checks"] if check["check_id"] != "auth.object_authz"]
        normalized, gaps = validator.normalize_report(report, event)
        self.assertEqual(normalized["conclusion"], "REJECT")
        self.assertTrue(any("auth.object_authz" in gap for gap in gaps))
        self.assertEqual(validator.validate_report(report, event, repo_root=self.repo_root), [])

    def test_pass_conclusion_with_blocker_is_normalized_to_reject(self):
        event = self.load("event-reject.json")
        report = self.load("report-reject.json")
        report["conclusion"] = "PASS"
        normalized, _gaps = validator.normalize_report(report, event)
        self.assertEqual(normalized["conclusion"], "REJECT")
        self.assertEqual(validator.validate_report(report, event, repo_root=self.repo_root), [])

    def test_human_approval_boundary_is_enforced(self):
        event = self.load("event-reject.json")
        report = self.load("report-reject.json")
        report["human_approval_required"] = False
        report["automated_merge"] = True
        errors = validator.validate_report(report, event, repo_root=self.repo_root)
        self.assertTrue(any("human_approval_required" in error for error in errors), errors)
        self.assertTrue(any("automated_merge" in error for error in errors), errors)

    def test_path_traversal_is_rejected(self):
        event = self.load("event-reject.json")
        report = self.load("report-reject.json")
        report["checks"][0]["evidence"][0]["path"] = "../outside.go"
        self.assertTrue(validator.validate_report(report, event, repo_root=self.repo_root))

    def test_line_out_of_range_is_rejected(self):
        event = self.load("event-reject.json")
        report = self.load("report-reject.json")
        report["checks"][0]["evidence"][0]["line_start"] = 999999
        errors = validator.validate_report(report, event, repo_root=self.repo_root)
        self.assertTrue(any("line_start 越界" in error for error in errors), errors)

    def test_audit_identity_mismatch_is_rejected(self):
        event = self.load("event-reject.json")
        report = self.load("report-reject.json")
        report["commit_sha"] = "5123456789abcdef0123456789abcdef01234567"
        errors = validator.validate_report(report, event, repo_root=self.repo_root)
        self.assertTrue(any("commit_sha" in error for error in errors), errors)

    def test_risk_tag_mismatch_is_rejected(self):
        event = self.load("event-reject.json")
        report = self.load("report-reject.json")
        report["risk_tags"] = ["security_auth", "payment_money"]
        errors = validator.validate_report(report, event, repo_root=self.repo_root)
        self.assertTrue(any("risk_tags" in error for error in errors), errors)

    def test_duplicate_check_is_rejected(self):
        event = self.load("event-reject.json")
        report = self.load("report-reject.json")
        report["checks"].append(dict(report["checks"][0]))
        errors = validator.validate_report(report, event, repo_root=self.repo_root)
        self.assertTrue(any("重复检查项" in error for error in errors), errors)

    def test_excerpt_must_match_source(self):
        event = self.load("event-reject.json")
        report = self.load("report-reject.json")
        report["checks"][0]["evidence"][0]["excerpt"] = "this excerpt does not exist"
        errors = validator.validate_report(report, event, repo_root=self.repo_root)
        self.assertTrue(any("excerpt 与原文不匹配" in error for error in errors), errors)

    def test_cli_runs_without_third_party_site_packages(self):
        proc = subprocess.run(
            [
                sys.executable,
                "-S",
                str(SCRIPT_DIR / "validate_t4_audit_report.py"),
                str(FIXTURES / "report-pass.json"),
                "--event",
                str(FIXTURES / "event-pass.json"),
                "--repo-root",
                str(self.repo_root),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertTrue(json.loads(proc.stdout)["valid"])


if __name__ == "__main__":
    unittest.main()
