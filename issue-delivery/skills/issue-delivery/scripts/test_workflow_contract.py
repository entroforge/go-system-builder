#!/usr/bin/env python3
"""Static and real-CLI contract tests for the WF-E1 workflow body."""

from __future__ import annotations

import re
import subprocess
import sys
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SKILLS_ROOT = SKILL_ROOT.parent
RESOURCE_ROOT = None if SKILLS_ROOT.parent.name == ".agents" else SKILL_ROOT.parents[2]
BODY = SKILL_ROOT / "tools" / "workflow-kit" / "issue-delivery.body.ts"
SCRIPTS = SKILL_ROOT / "scripts"


def _script_blocks(source: str, script: str) -> list[str]:
    pattern = rf'scriptArgs\s*\(\s*skillRoot\s*,\s*["\']{re.escape(script)}["\']\s*,\s*\[(.*?)\]\s*\)'
    return re.findall(pattern, source, flags=re.DOTALL)


class WorkflowContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source = BODY.read_text(encoding="utf-8")

    def test_all_script_calls_use_skill_root(self) -> None:
        calls = re.findall(r"\bscriptArgs\s*\(", self.source)
        rooted_calls = re.findall(r"\bscriptArgs\s*\(\s*skillRoot\s*,", self.source)
        self.assertGreater(len(calls), 0)
        self.assertEqual(len(rooted_calls), len(calls))
        self.assertNotIn("agentic-issue-delivery/scripts/", self.source)

    def test_all_run_checks_calls_pass_slot_id_without_mandatory_config(self) -> None:
        blocks = _script_blocks(self.source, "run_checks.py")
        self.assertEqual(len(blocks), 4)
        for block in blocks:
            self.assertIn('"--slot-id"', block)
            self.assertTrue("String(slotId)" in block or "String(slot.slot_id)" in block)
            self.assertNotIn('"--config"', block)
            self.assertIn("...checkAdapterArgs", block)

    def test_allocate_and_release_pass_artifacts_dir_without_config_or_receipt(self) -> None:
        blocks = _script_blocks(self.source, "slot_manager.py")
        allocate = [block for block in blocks if '"allocate"' in block]
        release = [block for block in blocks if '"release"' in block]
        self.assertEqual(len(allocate), 1)
        self.assertEqual(len(release), 1)
        self.assertIn('"--artifacts-dir"', allocate[0])
        self.assertIn('"--artifacts-dir"', release[0])
        self.assertNotIn('"--config"', allocate[0])
        self.assertNotIn('"--config"', release[0])
        self.assertNotIn('"--receipt-status"', release[0])
        self.assertNotIn("claimReceipt", self.source)

    def test_publish_call_matches_real_cli(self) -> None:
        blocks = _script_blocks(self.source, "publish_pr.py")
        self.assertEqual(len(blocks), 1)
        self.assertNotIn('"--config"', blocks[0])
        self.assertIn('"--artifacts-dir"', blocks[0])

    def test_branch_and_dcr_use_canonical_helpers(self) -> None:
        self.assertIn("deliveryBranch(planKey", self.source)
        self.assertIn("dcrArtifactPath(artifactsDir)", self.source)
        self.assertNotIn("`feat/${planKey}", self.source)
        self.assertIn("git-branch-governance/SKILL.md", self.source)
        self.assertIn("issue-delivery-git-collaboration/SKILL.md", self.source)

    def test_exit_2_is_terminal_wait_human(self) -> None:
        self.assertIn("governance.exitCode === 2", self.source)
        self.assertIn("published.exitCode === 2", self.source)
        self.assertIn("HumanRedlineError", self.source)
        self.assertIn('type: "human_redline"', self.source)
        self.assertIn('"wait_human"', self.source)

    def test_progress_and_artifact_are_not_phase_0_only(self) -> None:
        self.assertGreaterEqual(self.source.count("report("), 4)
        self.assertIn("artifact.markdown", self.source)

    def test_real_cli_help_exposes_required_flags(self) -> None:
        cases = [
            ("run_checks.py", ["--help"], ["--slot-id", "--adapter"]),
            ("slot_manager.py", ["allocate", "--help"], ["--artifacts-dir"]),
            ("slot_manager.py", ["release", "--help"], ["--artifacts-dir"]),
            ("publish_pr.py", ["--help"], ["--artifacts-dir", "--smoke", "--issue-ref"]),
        ]
        for script, prefix, flags in cases:
            with self.subTest(script=script, prefix=prefix):
                proc = subprocess.run(
                    [sys.executable, str(SCRIPTS / script), *prefix],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                for flag in flags:
                    self.assertIn(flag, proc.stdout)


if __name__ == "__main__":
    unittest.main()
