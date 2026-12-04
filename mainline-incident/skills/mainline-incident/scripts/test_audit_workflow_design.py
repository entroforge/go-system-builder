#!/usr/bin/env python3
"""Tests for audit_workflow_design.py."""

from __future__ import annotations

import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODULE_ROOT = ROOT.parents[1]
SPEC = importlib.util.spec_from_file_location("audit_workflow_design", ROOT / "scripts" / "audit_workflow_design.py")
assert SPEC and SPEC.loader
auditor = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(auditor)


class WorkflowDesignAuditTests(unittest.TestCase):
    def test_current_package_passes(self) -> None:
        result = auditor.audit(MODULE_ROOT)
        self.assertTrue(result["ok"], result)

    def test_detects_hidden_persona_reference(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            copied = Path(tmp) / "repo"
            shutil.copytree(ROOT, copied / "skills" / "mainline-incident", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            (copied / "workflows").mkdir(parents=True, exist_ok=True)
            shutil.copy2(MODULE_ROOT / "workflows" / "mainline-incident.dwf.ts", copied / "workflows" / "mainline-incident.dwf.ts")
            body = copied / "skills" / "mainline-incident" / "tools" / "workflow-kit" / "body.ts"
            body.write_text(body.read_text(encoding="utf-8") + '\nconst forbidden = ".zcode/agents/e4";\n', encoding="utf-8")
            result = auditor.audit(copied)
            self.assertFalse(result["ok"])
            self.assertIn("R3_HIDDEN_PERSONA", {item["code"] for item in result["findings"]})


if __name__ == "__main__":
    unittest.main()
