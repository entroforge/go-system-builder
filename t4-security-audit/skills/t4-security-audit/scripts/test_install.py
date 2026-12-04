#!/usr/bin/env python3
"""Tests for the WF-E3 skill installer."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
RESOURCE_ROOT = PACKAGE_ROOT.parents[1]
INSTALLER = PACKAGE_ROOT / "scripts" / "install.py"


class InstallTests(unittest.TestCase):
    def run_install(self, target: Path, *extra: str):
        return subprocess.run(
            [sys.executable, "-B", str(INSTALLER), "--target", str(target), *extra],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_installs_skill_and_generates_workflow(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "project"
            proc = self.run_install(target, "--ignore-zcode")
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            skill = target / ".agents" / "skills" / "t4-security-audit"
            self.assertTrue((skill / "SKILL.md").is_file())
            self.assertTrue((skill / "references" / "agents-md.md").is_file())
            self.assertTrue((skill / "scripts" / "t4_audit.py").is_file())
            workflow = target / ".zcode" / "workflows" / "t4-security-audit.dwf.ts"
            self.assertTrue(workflow.is_file())
            self.assertIn("AUTO-GENERATED", workflow.read_text(encoding="utf-8"))
            self.assertIn("/.zcode/", (target / ".gitignore").read_text(encoding="utf-8"))
            self.assertFalse((target / "AGENTS.md").exists())

    def test_second_install_requires_force(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "project"
            self.assertEqual(self.run_install(target).returncode, 0)
            proc = self.run_install(target)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("--force", proc.stderr)
            self.assertEqual(self.run_install(target, "--force").returncode, 0)

    def test_resource_root_cannot_install_into_itself(self):
        proc = self.run_install(RESOURCE_ROOT)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("资源目录不能安装到自身", proc.stderr)


if __name__ == "__main__":
    unittest.main()
