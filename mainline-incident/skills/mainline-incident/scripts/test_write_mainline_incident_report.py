#!/usr/bin/env python3
"""Tests for write_mainline_incident_report.py."""

from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WRITER = ROOT / "scripts" / "write_mainline_incident_report.py"
SCHEMA = ROOT / "schemas" / "mainline-incident-report.schema.json"


class WriteMainlineIncidentReportTests(unittest.TestCase):
    def test_writes_reconciled_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            st = Path(tmp) / "state.json"
            out = Path(tmp) / "report.json"
            st.write_text(json.dumps({"slot": {"id": "slot-1", "released": True}}), encoding="utf-8")
            facts = {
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
            proc = subprocess.run(
                [
                    "python3",
                    "-B",
                    str(WRITER),
                    "--facts-json",
                    json.dumps(facts),
                    "--narrative-text",
                    "事故叙述",
                    "--state",
                    str(st),
                    "--schema",
                    str(SCHEMA),
                    "--output",
                    str(out),
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            written = json.loads(out.read_text(encoding="utf-8"))
            self.assertTrue(written["slot"]["released"])
            self.assertEqual(written["narrative"], "事故叙述")


if __name__ == "__main__":
    unittest.main()
