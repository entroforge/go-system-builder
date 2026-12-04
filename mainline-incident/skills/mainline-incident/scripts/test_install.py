#!/usr/bin/env python3
"""Tests for the WF-E4 install.py contract."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / "scripts" / "install.py"


class InstallTests(unittest.TestCase):
    def test_installs_skill_workflow_and_blueprint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "target"
            target.mkdir()
            result = subprocess.run(
                ["python3", "-B", str(INSTALL), "--target", str(target), "--ignore-zcode"],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            skill = target / ".agents" / "skills" / "mainline-incident"
            self.assertTrue((skill / "SKILL.md").exists())
            self.assertTrue((target / ".agents" / "skills" / "mainline-incident-git-collaboration" / "SKILL.md").exists())
            self.assertTrue((target / ".agents" / "skills" / "git-branch-governance" / "SKILL.md").exists())
            self.assertTrue((target / ".agents" / "skills" / "issue-forge-cli" / "SKILL.md").exists())
            self.assertTrue((skill / "references" / "personas" / "e4-culprit-finder.md").exists())
            self.assertTrue((skill / "references" / "blueprint" / "L3-wf-mainline-incident.md").exists())
            workflow = target / ".zcode" / "workflows" / "mainline-incident.dwf.ts"
            self.assertTrue(workflow.exists())
            self.assertIn("/.zcode/", (target / ".gitignore").read_text(encoding="utf-8").splitlines())
            check = subprocess.run(
                ["python3", "-B", str(skill / "tools" / "workflow-kit" / "build.py"), "--check", "--output", str(workflow)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(check.returncode, 0, check.stdout + check.stderr)

    def test_rejects_self_install(self) -> None:
        result = subprocess.run(
            ["python3", "-B", str(INSTALL), "--target", str(ROOT)],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 2)

    def test_force_reinstalls(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "target"
            target.mkdir()
            first = subprocess.run(["python3", "-B", str(INSTALL), "--target", str(target)], text=True, capture_output=True, check=False)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            second = subprocess.run(["python3", "-B", str(INSTALL), "--target", str(target)], text=True, capture_output=True, check=False)
            self.assertEqual(second.returncode, 2)
            third = subprocess.run(["python3", "-B", str(INSTALL), "--target", str(target), "--force"], text=True, capture_output=True, check=False)
            self.assertEqual(third.returncode, 0, third.stdout + third.stderr)


if __name__ == "__main__":
    unittest.main()
