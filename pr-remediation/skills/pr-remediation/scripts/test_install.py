#!/usr/bin/env python3
"""Tests for the WF-E2 install.py contract."""

from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


PACKAGE_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = PACKAGE_ROOT / "scripts" / "install.py"
SPEC = importlib.util.spec_from_file_location("install_pr_remediation", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
installer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(installer)


class InstallTests(unittest.TestCase):
    def test_installs_visible_skill_and_generates_hidden_target_workflow(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            receipt = installer.install(target, ignore_zcode=True)
            self.assertTrue(receipt["ok"])
            self.assertTrue((target / ".agents/skills/pr-remediation/SKILL.md").is_file())
            self.assertTrue((target / ".agents/skills/pr-remediation-git-collaboration/SKILL.md").is_file())
            self.assertTrue((target / ".agents/skills/git-branch-governance/SKILL.md").is_file())
            self.assertTrue((target / ".agents/skills/issue-forge-cli/SKILL.md").is_file())
            self.assertTrue((target / ".zcode/workflows/pr-remediation.dwf.ts").is_file())
            self.assertIn("/.zcode/", (target / ".gitignore").read_text(encoding="utf-8").splitlines())
            self.assertFalse((target / "AGENTS.md").exists())

    def test_refuses_self_install(self) -> None:
        with self.assertRaises(ValueError):
            installer.install(PACKAGE_ROOT)

    def test_existing_target_requires_force(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            installer.install(target)
            with self.assertRaises(ValueError):
                installer.install(target)
            receipt = installer.install(target, force=True)
            self.assertTrue(receipt["ok"])

    def test_cli_emits_json(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            import contextlib
            import io

            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = installer.main(["--target", directory])
            self.assertEqual(code, 0)
            self.assertTrue(json.loads(output.getvalue())["ok"])


if __name__ == "__main__":
    unittest.main()
