#!/usr/bin/env python3
"""Tests for validate_mainline_incident.py."""

from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = ROOT / "scripts" / "validate_mainline_incident.py"
SCHEMAS = ROOT / "schemas"


class ValidateMainlineIncidentTests(unittest.TestCase):
    def test_valid_input_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            inp = Path(tmp) / "input.json"
            inp.write_text(
                json.dumps(
                    {
                        "incident_id": "e4-12345678-87654321",
                        "repo": "acme/app",
                        "failed_main_sha": "deadbeef",
                        "last_green_sha": "cafebabe",
                        "failure_fingerprint": "TestAuth/500",
                        "failed_tests": [{"name": "TestAuth", "signature": "TestAuth/500"}],
                        "evidence": {"trace": "trace.log", "repro_command": ["go", "test", "./..."]},
                        "docs_anchors": ["docs/architecture.md"],
                        "slot": {"id": "slot-1"},
                    }
                ),
                encoding="utf-8",
            )
            proc = subprocess.run(
                ["python3", "-B", "-S", str(VALIDATOR), "--input", str(inp), "--kind", "input", "--schema", str(SCHEMAS / "ci2-mainline-incident.schema.json")],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_confirmed_culprit_outside_window_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            inp = Path(tmp) / "culprit.json"
            inp.write_text(
                json.dumps(
                    {
                        "incidentId": "e4-1",
                        "repo": "acme/app",
                        "failedMainSha": "sha2",
                        "lastGreenSha": "sha0",
                        "culpritSha": "unknown-sha",
                        "confidence": "confirmed",
                        "affectedFlows": [],
                        "pathPrior": [],
                        "bisect": {
                            "orderedShas": ["sha0", "sha1", "sha2"],
                            "maxSteps": 3,
                            "observations": [{"sha": "sha0", "result": "pass"}, {"sha": "sha1", "result": "fail"}],
                            "noisePolicy": "strict",
                        },
                        "ddl": {"classification": "none", "files": [], "reasons": []},
                        "evidenceRefs": ["trace.log"],
                    }
                ),
                encoding="utf-8",
            )
            proc = subprocess.run(
                [
                    "python3",
                    "-B",
                    "-S",
                    str(VALIDATOR),
                    "--input",
                    str(inp),
                    "--kind",
                    "culprit",
                    "--schema",
                    str(SCHEMAS / "culprit-report.schema.json"),
                    "--window-shas",
                    "sha0,sha1,sha2",
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 1)


if __name__ == "__main__":
    unittest.main()
