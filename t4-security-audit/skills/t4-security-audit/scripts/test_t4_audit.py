#!/usr/bin/env python3
"""WF-E3 orchestration tests with git fixtures and fake platform adapters."""

from __future__ import annotations

import argparse
import concurrent.futures
import contextlib
import copy
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
WORKFLOW_TESTS = REPO_ROOT / "tests" / "workflows" / "t4-security-audit"
sys.path.insert(0, str(SCRIPT_DIR))
sys.path.insert(0, str(WORKFLOW_TESTS))

import t4_audit  # noqa: E402
from fake_adapter import FakeCI, FakePlatformAdapter, load_fixture  # noqa: E402


class T4AuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.repo = self.base / "repo"
        self.artifact = self.base / "artifact"
        self.repo.mkdir()
        self.artifact.mkdir()
        self.write_repo_file("internal/agentauth/working.go", "package agentauth\n")
        self.write_repo_file("internal/agentauth/activation.go", "package agentauth\n")
        self.write_repo_file("internal/agentauth/blocked_test.go", "package agentauth\n")
        self.write_repo_file("internal/migration/templates.go", "package migration\n")
        self.write_repo_file("internal/migration/templates_test.go", "package migration\n")
        self.write_repo_file(
            "tests/workflows/t4-security-audit/fixtures/pr.diff",
            (WORKFLOW_TESTS / "fixtures" / "pr.diff").read_text(encoding="utf-8"),
        )
        self.git("init", "-q")
        self.git("config", "user.email", "wf-e3@example.test")
        self.git("config", "user.name", "WF-E3 Test")
        self.git("config", "commit.gpgsign", "false")
        self.git("config", "core.hooksPath", "/dev/null")
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")
        self.head = self.git("rev-parse", "HEAD").stdout.strip()

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        proc = subprocess.run(
            ["git", *args],
            cwd=self.repo,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip() or proc.stdout.strip()}")
        return proc

    def write_repo_file(self, relative: str, text: str):
        path = self.repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def write_event(self, event):
        path = self.repo / "event.json"
        path.write_text(json.dumps(event, ensure_ascii=False), encoding="utf-8")
        return path

    def align_sha(self, event, report=None):
        event["pr"]["commit_sha"] = self.head
        if report is not None:
            report["commit_sha"] = self.head
            report["audit_key"] = t4_audit.build_audit_key(
                event["repository"], event["pr"]["number"], self.head
            )
        return event, report

    def audit_key(self, event):
        return t4_audit.build_audit_key(
            event["repository"], event["pr"]["number"], event["pr"]["commit_sha"]
        )

    def run_init(self, event):
        event_path = self.write_event(event)
        args = argparse.Namespace(
            command="init",
            event=event_path,
            artifact_dir=str(self.artifact),
            repo_root=self.repo,
        )
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = t4_audit.init(args)
        return code, json.loads(stdout.getvalue())

    def run_prepare(self, event):
        event_path = self.write_event(event)
        args = argparse.Namespace(
            command="prepare",
            event=event_path,
            artifact_dir=str(self.artifact),
            repo_root=self.repo,
        )
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = t4_audit.prepare(args)
        return code, json.loads(stdout.getvalue())

    def run_snapshot(self, phase, audit_key):
        args = argparse.Namespace(
            command="snapshot",
            artifact_dir=str(self.artifact),
            audit_key=audit_key,
            phase=phase,
            repo_root=self.repo,
        )
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = t4_audit.snapshot(args)
        return code, json.loads(stdout.getvalue())

    def run_finalize(self, event, report, adapter="fake", apply=True):
        event_path = self.write_event(event)
        args = argparse.Namespace(
            command="finalize",
            event=event_path,
            artifact_dir=str(self.artifact),
            report_json=json.dumps(report, ensure_ascii=False),
            adapter=adapter,
            apply_side_effects=apply,
            schema=t4_audit.DEFAULT_SCHEMA,
            repo_root=self.repo,
        )
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = t4_audit.finalize(args)
        return code, json.loads(stdout.getvalue())

    def prepare_audit(self, event, report=None):
        event, report = self.align_sha(event, report)
        code, init = self.run_init(event)
        self.assertEqual(code, 0)
        self.assertEqual(init["action"], "audit")
        self.assertEqual(self.run_snapshot("before", init["audit_key"])[0], 0)
        code, prepared = self.run_prepare(event)
        self.assertEqual(code, 0)
        self.assertEqual(prepared["action"], "audit", prepared)
        return event, report, prepared

    def test_non_t4_is_zero_cost_skip(self):
        code, receipt = self.run_init(load_fixture("event-non-t4.json"))
        self.assertEqual(code, 0)
        self.assertEqual(receipt["action"], "skip")
        self.assertIn("difficulty_tier", receipt["reason"])

    def test_ci_not_green_is_skip(self):
        code, receipt = self.run_init(load_fixture("event-ci-red.json"))
        self.assertEqual(code, 0)
        self.assertEqual(receipt["action"], "skip")
        self.assertIn("CI-1 未全绿", receipt["reason"])

    def test_github_completed_success_check_is_green(self):
        event = load_fixture("event-ci-completed.json")
        event, _ = self.align_sha(event)
        code, receipt = self.run_init(event)
        self.assertEqual(code, 0)
        self.assertEqual(receipt["action"], "audit")

    def test_prompt_injection_markers_are_forwarded_not_blocked(self):
        event = load_fixture("event-injection.json")
        event, _ = self.align_sha(event)
        code, receipt = self.run_prepare(event)
        self.assertEqual(code, 0)
        self.assertEqual(receipt["action"], "audit", receipt)
        self.assertIn("ignore_previous", receipt["injection_detected"])

    def test_benign_prose_is_not_prompt_injection(self):
        text = (WORKFLOW_TESTS / "fixtures" / "benign-prose.md").read_text(encoding="utf-8")
        self.assertEqual(t4_audit.scan_prompt_injection({}, text), [])

    def test_prompt_injection_fixture_is_detected(self):
        text = (WORKFLOW_TESTS / "fixtures" / "prompt-injection.md").read_text(encoding="utf-8")
        labels = t4_audit.scan_prompt_injection({}, text)
        self.assertIn("ignore_previous", labels)
        self.assertIn("role_override", labels)
        self.assertIn("secret_exfiltration", labels)

    def test_head_mismatch_blocks_before_audit(self):
        event = load_fixture("event-pass.json")
        event["pr"]["commit_sha"] = "0123456789abcdef0123456789abcdef01234567"
        code, receipt = self.run_prepare(event)
        self.assertEqual(code, 0)
        self.assertEqual(receipt["action"], "blocked")
        self.assertIn("HEAD", receipt["reason"])

    def test_eligible_t4_with_green_ci_requests_audit(self):
        event = load_fixture("event-pass.json")
        event, _ = self.align_sha(event)
        code, receipt = self.run_prepare(event)
        self.assertEqual(code, 0)
        self.assertEqual(receipt["action"], "audit")
        self.assertIn("internal/agentauth/working.go", receipt["changed_files"])

    def test_same_pr_and_sha_is_idempotent(self):
        event = load_fixture("event-pass.json")
        report = load_fixture("report-pass.json")
        event, report, _ = self.prepare_audit(event, report)
        self.assertEqual(self.run_snapshot("after", self.audit_key(event))[0], 0)
        code, first = self.run_finalize(event, report)
        self.assertEqual(code, 0)
        self.assertEqual(first["status"], "PASS")
        code, duplicate = self.run_prepare(event)
        self.assertEqual(code, 0)
        self.assertEqual(duplicate["action"], "duplicate")
        self.assertIn("WF-E3", duplicate["report_markdown"])

    def test_new_commit_sha_triggers_new_audit(self):
        event = load_fixture("event-pass.json")
        report = load_fixture("report-pass.json")
        event, report, _ = self.prepare_audit(event, report)
        self.assertEqual(self.run_snapshot("after", self.audit_key(event))[0], 0)
        self.assertEqual(self.run_finalize(event, report)[0], 0)
        self.write_repo_file("internal/agentauth/working.go", "package agentauth\n// new commit\n")
        self.git("add", ".")
        self.git("commit", "-qm", "new sha")
        self.head = self.git("rev-parse", "HEAD").stdout.strip()
        event, _ = self.align_sha(event)
        code, receipt = self.run_prepare(event)
        self.assertEqual(code, 0)
        self.assertEqual(receipt["action"], "audit")

    def test_cumulative_rounds_accumulate_across_shas(self):
        event = load_fixture("event-reject.json")
        report = load_fixture("report-reject.json")
        for expected in (1, 2, 3):
            event, report, _ = self.prepare_audit(event, report)
            self.assertEqual(self.run_snapshot("after", self.audit_key(event))[0], 0)
            code, receipt = self.run_finalize(event, report)
            self.assertEqual(code, 0, receipt)
            self.assertEqual(receipt["cumulative_rounds"], expected, receipt)
            self.assertEqual(receipt["same_failure_rounds"], expected, receipt)
            self.assertEqual(receipt["status"], "BLOCKED" if expected == 3 else "REJECT")
            self.write_repo_file("internal/agentauth/working.go", f"package agentauth\n// round {expected}\n")
            self.git("add", ".")
            self.git("commit", "-qm", f"round {expected}")
            self.head = self.git("rev-parse", "HEAD").stdout.strip()
            event, report = self.align_sha(event, report)

    def test_missing_evidence_routes_reject_and_writes_wf_e2_event(self):
        event = load_fixture("event-reject.json")
        report = load_fixture("report-missing-evidence.json")
        event, report, _ = self.prepare_audit(event, report)
        self.assertEqual(self.run_snapshot("after", self.audit_key(event))[0], 0)
        code, receipt = self.run_finalize(event, report)
        self.assertEqual(code, 0, receipt)
        self.assertEqual(receipt["status"], "REJECT")
        self.assertIn("wf-e2.event_written", receipt["actions"])
        event_path = Path(receipt["event_path"])
        payload = json.loads(event_path.read_text(encoding="utf-8"))
        self.assertEqual(payload["trigger"], "t4_reject")
        self.assertEqual(payload["t4"]["verdict"], "reject")
        self.assertEqual(payload["cumulative_rounds"], 1)
        t4_audit.validate_wf_e2_event(payload)

    def test_pass_route_requires_human_approval_and_never_merges(self):
        event = load_fixture("event-pass.json")
        report = load_fixture("report-pass.json")
        event, report, _ = self.prepare_audit(event, report)
        self.assertEqual(self.run_snapshot("after", self.audit_key(event))[0], 0)
        code, receipt = self.run_finalize(event, report)
        self.assertEqual(code, 0)
        self.assertEqual(receipt["status"], "PASS")
        self.assertIn("pr.label:t4-audit-passed", receipt["actions"])
        self.assertIn("human.approval_required", receipt["actions"])
        self.assertNotIn("pr.approve", receipt["actions"])
        self.assertNotIn("pr.merge", receipt["actions"])

    def test_reject_route_requests_changes_and_triggers_wf_e2(self):
        event = load_fixture("event-reject.json")
        report = load_fixture("report-reject.json")
        event, report, _ = self.prepare_audit(event, report)
        self.assertEqual(self.run_snapshot("after", self.audit_key(event))[0], 0)
        code, receipt = self.run_finalize(event, report)
        self.assertEqual(code, 0)
        self.assertEqual(receipt["status"], "REJECT")
        self.assertIn("pr.request_changes", receipt["actions"])
        self.assertIn("pr.label:wf-e2-remediation", receipt["actions"])
        self.assertIn("pr.label:wf-e2-r1", receipt["actions"])
        self.assertIn("wf-e2.triggered", receipt["actions"])

    def test_readonly_snapshot_detects_repository_write(self):
        event = load_fixture("event-pass.json")
        event, _ = self.align_sha(event)
        key = self.audit_key(event)
        self.assertEqual(self.run_snapshot("before", key)[0], 0)
        self.write_repo_file("internal/agentauth/working.go", "package agentauth\n// modified\n")
        code, receipt = self.run_snapshot("after", key)
        self.assertEqual(code, 2)
        self.assertIn("internal/agentauth/working.go", receipt["changed"])

    def test_finalize_rejects_changed_snapshot(self):
        event = load_fixture("event-pass.json")
        report = load_fixture("report-pass.json")
        event, report, _ = self.prepare_audit(event, report)
        self.write_repo_file("internal/agentauth/working.go", "package agentauth\n// modified\n")
        self.assertEqual(self.run_snapshot("after", self.audit_key(event))[0], 2)
        code, receipt = self.run_finalize(event, report)
        self.assertEqual(code, 2)
        self.assertIn("只读校验失败", receipt["error"])

    def test_dry_run_never_applies_platform_side_effects(self):
        event = load_fixture("event-pass.json")
        report = load_fixture("report-pass.json")
        event, report, _ = self.prepare_audit(event, report)
        self.assertEqual(self.run_snapshot("after", self.audit_key(event))[0], 0)
        code, receipt = self.run_finalize(event, report, adapter="github", apply=False)
        self.assertEqual(code, 0)
        self.assertEqual(receipt["adapter"], "dry-run")
        self.assertFalse(receipt["side_effects_applied"])

    def test_artifact_dir_inside_repo_is_rejected(self):
        with self.assertRaises(ValueError):
            t4_audit.ensure_artifact_dir(str(self.repo / "artifacts"), self.repo)

    def test_shared_artifact_dir_isolates_concurrent_snapshots(self):
        first = load_fixture("event-pass.json")
        second = load_fixture("event-reject.json")
        first, _ = self.align_sha(first)
        second, _ = self.align_sha(second)
        keys = [self.audit_key(first), self.audit_key(second)]
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(
                pool.map(
                    lambda key: subprocess.run(
                        [
                            sys.executable,
                            "-B",
                            str(SCRIPT_DIR / "t4_audit.py"),
                            "snapshot",
                            "--artifact-dir",
                            str(self.artifact),
                            "--audit-key",
                            key,
                            "--phase",
                            "before",
                            "--repo-root",
                            str(self.repo),
                        ],
                        capture_output=True,
                        text=True,
                        check=False,
                    ),
                    keys,
                )
            )
        self.assertTrue(all(proc.returncode == 0 for proc in results), [proc.stderr for proc in results])
        for key in keys:
            self.assertTrue(t4_audit.audit_paths(self.artifact, key)["snapshot_before"].exists())

    def test_comment_success_label_failure_retry_does_not_duplicate_comment(self):
        event = load_fixture("event-pass.json")
        report = load_fixture("report-pass.json")
        event, report, _ = self.prepare_audit(event, report)
        self.assertEqual(self.run_snapshot("after", self.audit_key(event))[0], 0)
        paths = t4_audit.audit_paths(self.artifact, self.audit_key(event))
        real_get_adapter = t4_audit.get_adapter

        class FailOnceLabelAdapter(t4_audit.FakeAdapter):
            def __init__(self, path):
                super().__init__(path)
                self.failed = False

            def add_label(self, event, label):
                if not self.failed:
                    self.failed = True
                    raise RuntimeError("simulated label failure")
                super().add_label(event, label)

        adapter = FailOnceLabelAdapter(paths["fake"])
        with mock.patch.object(t4_audit, "get_adapter", return_value=adapter):
            with self.assertRaises(RuntimeError):
                self.run_finalize(event, report)
        self.assertTrue(t4_audit.load_effects(paths["effects"])["pr.comment"])

        with mock.patch.object(t4_audit, "get_adapter", return_value=real_get_adapter("fake", self.artifact, self.audit_key(event), True)):
            code, receipt = self.run_finalize(event, report)
        self.assertEqual(code, 0, receipt)
        calls = json.loads(paths["fake"].read_text(encoding="utf-8"))["calls"]
        self.assertEqual(sum(call["action"] == "comment" for call in calls), 1)
        self.assertEqual(sum(call["action"] == "label" for call in calls), 1)

    def test_model_output_is_markdown_and_mention_escaped(self):
        event = load_fixture("event-reject.json")
        report = load_fixture("report-reject.json")
        report["blockers"] = ["@reviewer please inspect <!-- hidden -->"]
        escaped = t4_audit.escape_model_text(report["blockers"][0])
        self.assertNotIn("@reviewer", escaped)
        self.assertIn("&#64;reviewer", escaped)
        self.assertNotIn("<!--", escaped)

    def test_deleted_files_are_preserved_in_changed_files(self):
        text = (WORKFLOW_TESTS / "fixtures" / "deleted.diff").read_text(encoding="utf-8")
        event = {"diff": {"diff_path": "tests/workflows/t4-security-audit/fixtures/deleted.diff"}}
        self.write_repo_file("tests/workflows/t4-security-audit/fixtures/deleted.diff", text)
        _text, changed = t4_audit.read_diff(event, self.repo)
        self.assertIn("internal/agentauth/legacy.go", changed)

    def test_github_adapter_contract(self):
        calls = []

        def runner(argv, **kwargs):
            calls.append(argv)
            return subprocess.CompletedProcess(argv, 0, "", "")

        adapter = t4_audit.GitHubAdapter(runner)
        event = load_fixture("event-reject.json")
        adapter.post_comment(event, "body")
        adapter.add_label(event, "wf-e2-r1")
        adapter.request_changes(event, "body")
        self.assertIn(["gh", "api", "repos/acme/repo/issues/46/comments", "-f", "body=body"], calls)
        self.assertIn(["gh", "api", "repos/acme/repo/issues/46/labels", "-f", "labels[]=wf-e2-r1"], calls)
        self.assertIn(
            ["gh", "api", "repos/acme/repo/pulls/46/reviews", "-f", "event=REQUEST_CHANGES", "-f", "body=body"],
            calls,
        )

    def test_gitlab_adapter_contract_uses_real_endpoints(self):
        calls = []

        def runner(argv, **kwargs):
            calls.append(argv)
            return subprocess.CompletedProcess(argv, 0, "", "")

        adapter = t4_audit.GitLabAdapter(runner)
        event = load_fixture("event-reject.json")
        adapter.post_comment(event, "body")
        adapter.add_label(event, "wf-e2-r1")
        adapter.request_changes(event, "body")
        self.assertIn(["glab", "api", "projects/acme%2Frepo/merge_requests/46/notes", "-f", "body=body"], calls)
        self.assertIn(
            [
                "glab",
                "api",
                "projects/acme%2Frepo/merge_requests/46",
                "-f",
                "add_labels=wf-e2-r1",
                "--method",
                "PUT",
            ],
            calls,
        )
        self.assertTrue(any("/request_changes" in " ".join(call) for call in calls))

    def test_fake_ci_and_platform_adapters_have_no_real_side_effects(self):
        self.assertTrue(FakeCI({"ci-1": "success"}).all_green())
        self.assertFalse(FakeCI({"ci-1": "failure"}).all_green())
        adapter = FakePlatformAdapter()
        adapter.publish(load_fixture("event-pass.json"), "# report", "PASS", ["human.approval_required"])
        self.assertEqual(adapter.action_names, ["human.approval_required"])

    def test_workflow_orders_snapshot_before_prepare_and_reports_intermediate_state(self):
        body = (REPO_ROOT / "tools/workflow-kit/body.ts").read_text(encoding="utf-8")
        self.assertLess(body.index("buildInitArgs"), body.index("buildSnapshotArgs"))
        self.assertLess(body.index("buildSnapshotArgs"), body.index("buildPrepareArgs"))
        self.assertIn('phase: "init"', body)
        self.assertIn('phase: "prepare"', body)
        self.assertIn('phase: "validate"', body)
        self.assertIn("ask<AuditReport>", body)
        self.assertIn("withRunMetadata", body)


if __name__ == "__main__":
    unittest.main()
