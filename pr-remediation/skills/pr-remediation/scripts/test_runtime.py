#!/usr/bin/env python3
"""Tests for WF-E2 Python runtime helpers."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


PACKAGE_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = PACKAGE_ROOT / "scripts" / "pr_remediation_runtime.py"
SPEC = importlib.util.spec_from_file_location("pr_remediation_runtime", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
runtime = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runtime)


class RuntimeTests(unittest.TestCase):
    def run_cli(self, *args: str) -> dict:
        proc = subprocess.run(
            [sys.executable, "-S", str(SCRIPT), *args],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return json.loads(proc.stdout)

    def test_validate_event_with_python_no_site(self) -> None:
        result = self.run_cli(
            "validate-event",
            "--event", str(PACKAGE_ROOT / "tests/fixtures/ci-failed.json"),
            "--schema-dir", str(PACKAGE_ROOT / "schemas"),
            "--project-root", str(PACKAGE_ROOT),
        )
        self.assertEqual(result["exitCode"], 0)

    def test_effect_ledger_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            event = root / "event.json"
            event.write_text(
                json.dumps({
                    "event_id": "evt-1",
                    "issue": {"plan_key": "DEMO-01"},
                }),
                encoding="utf-8",
            )
            common = ["--event", str(event), "--effect", "push", "--key", "branch", "--project-root", str(root)]
            self.assertFalse(self.run_cli("effect-check", *common)["data"]["applied"])
            self.run_cli("effect-record", *common)
            self.assertTrue(self.run_cli("effect-check", *common)["data"]["applied"])

    def test_atomic_json_write_and_read(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "value.json"
            runtime.artifact_io.write_json(path, {"ok": True})
            self.assertEqual(runtime.artifact_io.read_json(path), {"ok": True})
            self.assertFalse(path.with_name(path.name + ".tmp").exists())


if __name__ == "__main__":
    unittest.main()
