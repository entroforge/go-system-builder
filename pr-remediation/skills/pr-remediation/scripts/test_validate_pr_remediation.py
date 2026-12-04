#!/usr/bin/env python3
"""Tests for scripts/validate_pr_remediation.py."""

from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "validate_pr_remediation.py"
FIXTURES = ROOT / "tests" / "fixtures"
SPEC = importlib.util.spec_from_file_location("validate_pr_remediation", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
validator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(validator)


def fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def valid_result() -> dict:
    event = fixture("ci-failed.json")
    return {
        "schema_version": "1.0",
        "run_id": "run-test",
        "workflow_version": "1.2.0",
        "event_id": event["event_id"],
        "status": "pr_repushed",
        "pr_number": event["pr_number"],
        "issue_number": event["issue"]["issue_number"],
        "plan_key": event["issue"]["plan_key"],
        "branch": event["issue"]["branch"],
        "round": 1,
        "same_failure_rounds": 0,
        "root_cause": "implementation_defect",
        "reason": "fixed",
        "actions": [
            {
                "phase": "P2",
                "actor": "remediator",
                "summary": "fixed",
                "evidence_paths": [".artifacts/fix.json"],
            }
        ],
        "push": {
            "branch": event["issue"]["branch"],
            "force_with_lease": False,
            "before_sha": "before",
            "after_sha": "after",
        },
        "slot": {"id": "slot-1", "acquired": True, "released": True},
        "gates": {"static": "passed", "failed_flow": "passed", "test_suite": "passed"},
        "cleanup": {"released": True, "worktree_preserved": False, "errors": []},
    }


class EventValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def write(self, name: str, value: dict) -> Path:
        path = self.root / name
        path.write_text(json.dumps(value), encoding="utf-8")
        return path

    def test_all_actionable_fixtures_are_valid(self) -> None:
        for name in ("ci-failed.json", "merge-conflict.json", "review-request-changes.json", "t4-reject.json"):
            with self.subTest(name=name):
                report = validator.validate_event(FIXTURES / name, ROOT / "schemas" / "pr-remediation-event.schema.json")
                self.assertTrue(report["valid"])
                self.assertTrue(report["actionable"])

    def test_flaky_and_infra_are_valid_but_non_actionable(self) -> None:
        for name, status in (("flaky.json", "ignored_flaky"), ("infra-failure.json", "ignored_infra")):
            with self.subTest(name=name):
                report = validator.validate_event(FIXTURES / name, ROOT / "schemas" / "pr-remediation-event.schema.json")
                self.assertTrue(report["valid"])
                self.assertFalse(report["actionable"])
                self.assertEqual(status, report["status"])

    def test_cli_returns_three_for_flaky(self) -> None:
        self.assertEqual(validator.main(["--event", str(FIXTURES / "flaky.json"), "--project-root", str(ROOT)]), 3)

    def test_missing_trigger_payload_is_rejected(self) -> None:
        event = fixture("merge-conflict.json")
        event.pop("merge")
        with self.assertRaises(validator.ValidationError):
            validator.validate_event(self.write("event.json", event), ROOT / "schemas" / "pr-remediation-event.schema.json")

    def test_ci_failed_before_retries_exhausted_is_rejected(self) -> None:
        event = fixture("ci-failed.json")
        event["ci"]["attempt"] = 1
        with self.assertRaises(validator.ValidationError):
            validator.validate_event(self.write("event.json", event), ROOT / "schemas" / "pr-remediation-event.schema.json")

    def test_branch_must_contain_plan_key(self) -> None:
        event = fixture("ci-failed.json")
        event["issue"]["branch"] = "feat/OTHER-01"
        with self.assertRaises(validator.ValidationError):
            validator.validate_event(self.write("event.json", event), ROOT / "schemas" / "pr-remediation-event.schema.json")

    def test_unknown_property_is_rejected(self) -> None:
        event = fixture("ci-failed.json")
        event["unexpected"] = True
        with self.assertRaises(validator.ValidationError):
            validator.validate_event(self.write("event.json", event), ROOT / "schemas" / "pr-remediation-event.schema.json")

    def test_shell_repro_command_is_rejected(self) -> None:
        event = fixture("ci-failed.json")
        event["repro_argv"] = ["sh", "-c", "echo injected"]
        with self.assertRaises(validator.ValidationError):
            validator.validate_event(self.write("event.json", event), ROOT / "schemas" / "pr-remediation-event.schema.json")

    def test_plan_key_path_traversal_is_rejected(self) -> None:
        event = fixture("ci-failed.json")
        event["issue"]["plan_key"] = "../DEMO"
        with self.assertRaises(validator.ValidationError):
            validator.validate_event(self.write("event.json", event), ROOT / "schemas" / "pr-remediation-event.schema.json")

    def test_design_target_path_traversal_is_rejected(self) -> None:
        event = fixture("ci-failed.json")
        event["design_target"] = {
            "asset_dir": "../docs",
            "target": "subsystem:demo",
            "change_class": "Class B",
        }
        with self.assertRaises(validator.ValidationError):
            validator.validate_event(self.write("event.json", event), ROOT / "schemas" / "pr-remediation-event.schema.json")


class ResultValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def write(self, value: dict) -> Path:
        path = self.root / "result.json"
        path.write_text(json.dumps(value), encoding="utf-8")
        return path

    def test_valid_repushed_result(self) -> None:
        report = validator.validate_result(self.write(valid_result()), ROOT / "schemas" / "pr-remediation-result.schema.json")
        self.assertEqual(report["status"], "pr_repushed")

    def test_push_to_another_branch_is_rejected(self) -> None:
        result = valid_result()
        result["push"]["branch"] = "feat/OTHER-01"
        with self.assertRaises(validator.ValidationError):
            validator.validate_result(self.write(result), ROOT / "schemas" / "pr-remediation-result.schema.json")

    def test_repushed_requires_released_slot_and_green_gates(self) -> None:
        result = valid_result()
        result["slot"]["released"] = False
        result["cleanup"]["released"] = False
        result["cleanup"]["errors"] = ["cleanup failed"]
        with self.assertRaises(validator.ValidationError):
            validator.validate_result(self.write(result), ROOT / "schemas" / "pr-remediation-result.schema.json")

        result = valid_result()
        result["gates"]["test_suite"] = "failed"
        with self.assertRaises(validator.ValidationError):
            validator.validate_result(self.write(result), ROOT / "schemas" / "pr-remediation-result.schema.json")

    def test_blocked_design_requires_dcr(self) -> None:
        result = valid_result()
        result["status"] = "blocked::design"
        result["cleanup"]["worktree_preserved"] = True
        result.pop("push")
        with self.assertRaises(validator.ValidationError):
            validator.validate_result(self.write(result), ROOT / "schemas" / "pr-remediation-result.schema.json")

        result["dcr"] = {"id": "DCR-1", "path": ".artifacts/dcr.json"}
        report = validator.validate_result(self.write(result), ROOT / "schemas" / "pr-remediation-result.schema.json")
        self.assertEqual(report["status"], "blocked::design")

    def test_ignored_result_cannot_push(self) -> None:
        result = valid_result()
        result["status"] = "ignored_flaky"
        with self.assertRaises(validator.ValidationError):
            validator.validate_result(self.write(result), ROOT / "schemas" / "pr-remediation-result.schema.json")

    def test_wait_human_preserves_worktree_and_forbids_push(self) -> None:
        result = valid_result()
        result["status"] = "wait_human"
        result.pop("push")
        with self.assertRaises(validator.ValidationError):
            validator.validate_result(self.write(result), ROOT / "schemas" / "pr-remediation-result.schema.json")

        result["cleanup"]["worktree_preserved"] = True
        report = validator.validate_result(self.write(result), ROOT / "schemas" / "pr-remediation-result.schema.json")
        self.assertEqual(report["status"], "wait_human")


if __name__ == "__main__":
    unittest.main()
