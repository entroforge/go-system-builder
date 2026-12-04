#!/usr/bin/env python3
"""Tests for audit_mainline_incident.py."""

from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
AUDITOR = ROOT / "scripts" / "audit_mainline_incident.py"


class AuditMainlineIncidentTests(unittest.TestCase):
    def test_valid_released_report_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rep = Path(tmp) / "report.json"
            st = Path(tmp) / "state.json"
            rep.write_text(
                json.dumps(
                    {
                        "incidentId": "e4-1",
                        "status": "wait_human",
                        "phase": "P2",
                        "slot": {"id": "slot-1", "released": True},
                        "reproduction": {"classification": "stable_failure", "evidenceRefs": ["trace.log"]},
                        "approvals": [],
                        "sideEffects": [],
                        "artifacts": [],
                        "summary": "waiting",
                    }
                ),
                encoding="utf-8",
            )
            st.write_text("{}", encoding="utf-8")
            proc = subprocess.run(
                ["python3", "-B", str(AUDITOR), "--report", str(rep), "--state", str(st), "--adapter", "fake"],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_unreleased_slot_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rep = Path(tmp) / "report.json"
            st = Path(tmp) / "state.json"
            rep.write_text(
                json.dumps(
                    {
                        "incidentId": "e4-1",
                        "status": "wait_human",
                        "phase": "P2",
                        "slot": {"id": "slot-1", "released": False},
                        "reproduction": {"classification": "stable_failure", "evidenceRefs": ["trace.log"]},
                        "approvals": [],
                        "sideEffects": [],
                        "artifacts": [],
                        "summary": "waiting",
                    }
                ),
                encoding="utf-8",
            )
            st.write_text("{}", encoding="utf-8")
            proc = subprocess.run(
                ["python3", "-B", str(AUDITOR), "--report", str(rep), "--state", str(st), "--adapter", "fake"],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 1)


if __name__ == "__main__":
    unittest.main()
