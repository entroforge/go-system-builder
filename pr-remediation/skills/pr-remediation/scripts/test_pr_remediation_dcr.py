#!/usr/bin/env python3
"""Tests for blueprint-compliant WF-E2 DCR writing."""

from __future__ import annotations

import importlib.util
import os
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "pr_remediation_dcr.py"
SPEC = importlib.util.spec_from_file_location("pr_remediation_dcr", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
dcr = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dcr)


class DcrTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        previous = Path.cwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, previous)

    def write(self, event_id: str = "evt-1", resolution: str = "澄清状态机冲突") -> dict:
        return dcr.write_dcr(
            target_asset_dir="docs/demo",
            plan_key="DEMO-01",
            event_id=event_id,
            source_pr=12,
            source_branch="feat/DEMO-01-fix",
            target="subsystem:demo",
            change_class="Class B",
            conflicting_anchors=["docs/demo/SPEC.md#state"],
            factual_evidence=[".artifacts/demo/ci.log"],
            proposed_resolution=resolution,
            run_id=f"run-{event_id}",
            workflow_version="1.2.0",
        )

    def test_writes_expected_path_and_fields(self) -> None:
        receipt = self.write()
        self.assertEqual(receipt["path"], "docs/demo/dcr/DCR-DEMO-01-01.md")
        text = Path(receipt["path"]).read_text(encoding="utf-8")
        for marker in (
            "`dcr_id`: DCR-DEMO-01-01",
            "`source_plan_key`: DEMO-01",
            "`source_pr`: #12",
            "`target`: subsystem:demo",
            "`change_class`: Class B",
            "`status`: blocked::design",
            "`run_id`: run-evt-1",
            "`workflow_version`: 1.2.0",
            "docs/demo/SPEC.md#state",
            ".artifacts/demo/ci.log",
        ):
            self.assertIn(marker, text)

    def test_sequence_increments(self) -> None:
        first = self.write("evt-1")
        second = self.write("evt-2", "再次澄清")
        self.assertEqual(first["sequence"], 1)
        self.assertEqual(second["sequence"], 2)
        self.assertEqual(second["path"], "docs/demo/dcr/DCR-DEMO-01-02.md")

    def test_target_path_traversal_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            dcr.write_dcr(
                target_asset_dir="../docs",
                plan_key="DEMO-01",
                event_id="evt-1",
                source_pr=12,
                source_branch="feat/DEMO-01-fix",
                target="subsystem:demo",
                change_class="Class B",
                conflicting_anchors=["docs/demo/SPEC.md#state"],
                factual_evidence=[".artifacts/demo/ci.log"],
                proposed_resolution="x",
                run_id="run-1",
                workflow_version="1.2.0",
            )


if __name__ == "__main__":
    unittest.main()
