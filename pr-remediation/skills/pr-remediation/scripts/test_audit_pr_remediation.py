#!/usr/bin/env python3
"""Tests for WF-E2 package audit and builder."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


PACKAGE_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = PACKAGE_ROOT / "scripts" / "audit_pr_remediation.py"
SPEC = importlib.util.spec_from_file_location("audit_pr_remediation", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)


class AuditTests(unittest.TestCase):
    def test_repository_wf_e2_resources_pass_audit(self) -> None:
        self.assertEqual(audit.audit_tree(PACKAGE_ROOT, run_build=True), [])

    def test_empty_tree_reports_missing_files(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            errors = audit.audit_tree(Path(directory), run_build=False)
            self.assertTrue(errors)
            self.assertTrue(any("missing required file" in error for error in errors))


class BuilderTests(unittest.TestCase):
    def test_builder_check_detects_drift(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            kit = root / "skills" / "pr-remediation" / "tools" / "workflow-kit"
            kit.mkdir(parents=True)
            for name in ("build.py", "core.ts", "body.ts"):
                shutil.copy2(PACKAGE_ROOT / "tools/workflow-kit" / name, kit / name)
            output = root / "workflows" / "pr-remediation.dwf.ts"

            built = subprocess.run(
                [sys.executable, "-S", str(kit / "build.py"), "--output", str(output)],
                cwd=root,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)

            body = kit / "body.ts"
            body.write_text(body.read_text(encoding="utf-8") + "\n// drift\n", encoding="utf-8")
            checked = subprocess.run(
                [sys.executable, "-S", str(kit / "build.py"), "--check", "--output", "workflows/pr-remediation.dwf.ts"],
                cwd=root,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )
            self.assertEqual(checked.returncode, 1)
            self.assertIn("WORKFLOW DRIFT DETECTED", checked.stderr)


if __name__ == "__main__":
    unittest.main()
