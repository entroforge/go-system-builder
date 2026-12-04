#!/usr/bin/env python3
"""End-to-end deterministic adapter and real-git workflow tests for WF-E4."""

from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "scripts" / "mainline_incident_adapter.py"


class MainlineIncidentWorkflowTests(unittest.TestCase):
    def _incident(self, repo_path: str = ".") -> dict:
        return {
            "incident_id": "e4-12345678-87654321",
            "repo": "acme/app",
            "repo_path": repo_path,
            "failed_main_sha": "sha2",
            "last_green_sha": "sha0",
            "failure_fingerprint": "TestAuth/500",
            "failed_tests": [{"name": "TestAuth", "signature": "TestAuth/500"}],
            "evidence": {"trace": "trace.log", "repro_command": ["true"]},
            "docs_anchors": ["docs/arch.md"],
            "affected_paths": ["internal/auth/handler.go"],
            "plan_key": "PLAN-001",
            "slot": {"id": "slot-e4-1"},
        }

    def test_fake_adapter_idempotent_revert_and_issue(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            inc = base / "incident.json"
            state = base / "state.json"
            plan = base / "plan.json"
            pr = base / "pr.json"
            issue = base / "issue.json"
            rel = base / "release.json"
            inc.write_text(json.dumps(self._incident()), encoding="utf-8")
            state.write_text(
                json.dumps(
                    {
                        "approvals": [
                            {
                                "ref": "appr-1",
                                "scope": "e4-12345678-87654321",
                                "status": "approved",
                                "approved_by": "lead",
                                "actions": ["push_branch", "create_pr", "create_issue"],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            subprocess.run(["python3", "-B", str(ADAPTER), "plan-revert", "--input", str(inc), "--state", str(state), "--adapter", "fake", "--culprit-sha", "sha1", "--base-sha", "sha2", "--ddl-class", "none", "--output", str(plan)], check=True)
            subprocess.run(["python3", "-B", str(ADAPTER), "apply-revert", "--input", str(inc), "--state", str(state), "--adapter", "fake", "--plan", str(plan), "--approval-ref", "appr-1", "--apply", "--output", str(pr)], check=True)
            # Second call is idempotent
            subprocess.run(["python3", "-B", str(ADAPTER), "apply-revert", "--input", str(inc), "--state", str(state), "--adapter", "fake", "--plan", str(plan), "--approval-ref", "appr-1", "--apply", "--output", str(pr)], check=True)
            pr_data = json.loads(pr.read_text(encoding="utf-8"))
            self.assertEqual(pr_data["sideEffects"][0]["status"], "already_applied")

            subprocess.run(["python3", "-B", str(ADAPTER), "ensure-issue", "--input", str(inc), "--state", str(state), "--adapter", "fake", "--kind", "defect", "--approval-ref", "appr-1", "--apply", "--output", str(issue)], check=True)
            issue_data = json.loads(issue.read_text(encoding="utf-8"))
            self.assertTrue(issue_data["readyFrontier"])
            subprocess.run(["python3", "-B", str(ADAPTER), "release-slot", "--input", str(inc), "--state", str(state), "--adapter", "fake", "--output", str(rel)], check=True)
            self.assertTrue(json.loads(rel.read_text(encoding="utf-8"))["released"])

    def test_real_temp_git_inspect_window(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "ci@example.com"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.name", "CI"], cwd=repo, check=True)
            (repo / "app.go").write_text("package main\n", encoding="utf-8")
            subprocess.run(["git", "add", "app.go"], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-m", "green"], cwd=repo, check=True, capture_output=True)
            green = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
            (repo / "app.go").write_text("package main\n// broken\n", encoding="utf-8")
            subprocess.run(["git", "add", "app.go"], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-m", "bad"], cwd=repo, check=True, capture_output=True)
            bad = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()

            inc_data = self._incident(str(repo))
            inc_data["last_green_sha"] = green
            inc_data["failed_main_sha"] = bad
            inc = Path(tmp) / "incident.json"
            state = Path(tmp) / "state.json"
            win = Path(tmp) / "window.json"
            inc.write_text(json.dumps(inc_data), encoding="utf-8")
            state.write_text("{}", encoding="utf-8")

            subprocess.run(["python3", "-B", str(ADAPTER), "inspect-window", "--input", str(inc), "--state", str(state), "--adapter", "github", "--project-root", str(repo), "--output", str(win)], check=True)
            win_data = json.loads(win.read_text(encoding="utf-8"))
            self.assertEqual([c["sha"] for c in win_data["commits"]], [green, bad])


if __name__ == "__main__":
    unittest.main()
