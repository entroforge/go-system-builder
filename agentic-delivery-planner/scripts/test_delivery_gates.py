#!/usr/bin/env python3
"""Unit tests for scripts/validate_delivery_plan.py (Gate 0~3 & DAG scheduling)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validate_delivery_plan as vdp  # noqa: E402


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _build_valid_fixture(root: Path, published: bool = False) -> None:
    # Subsystem manifest + docs
    spec = root / "docs" / "02-subsystems" / "catalog" / "SPEC.md"
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text(
        "# Catalog SPEC\n\n## DDL Schema {#ddl}\n...\n\n## State Commands {#state-commands}\n...\n",
        encoding="utf-8",
    )
    _write_json(
        root / "docs" / "handoff" / "subsystems" / "catalog.manifest.json",
        {
            "subsystem_id": "catalog",
            "version": "1.0.0",
            "docs_root": "docs/02-subsystems/catalog/",
            "status": "ready_for_assembly",
        },
    )
    _write_json(
        root / "docs" / "03-delivery-plan" / "consistency-report.json",
        {
            "schema_version": "1.0",
            "auditor_assignment": "跨子系统审计·v1",
            "audited_subsystems": ["catalog"],
            "overall_status": "PASS",
            "checks": [],
            "shared_infra_prerequisites": [],
            "missing_ui_components": [],
        },
    )
    (root / "docs" / "03-delivery-plan" / "roadmap.md").write_text("# Roadmap\n", encoding="utf-8")

    _write_json(
        root / "docs" / "03-delivery-plan" / "issues-plan.json",
        {
            "schema_version": "2.0",
            "plan_version": "1.0.0",
            "milestones": [
                {"id": "M1-L1a", "title": "Wave 1 L1-a", "wave": 1, "subsystems": ["catalog"]}
            ],
            "issues": [
                {
                    "plan_key": "CAT-01",
                    "milestone_id": "M1-L1a",
                    "subsystem_id": "catalog",
                    "change_class": "B",
                    "slice_type": "steel_thread",
                    "difficulty_tier": "T3",
                    "estimated_scope": "M",
                    "risk_tags": ["state_machine"],
                    "required_blocks": ["worktree_build", "strong_check", "independent_review", "pr_ci_gate"],
                    "human_gates": [],
                    "title": "[catalog][L1-a] 曳光弹主线：创建并查看最小商品记录",
                    "labels": ["subsystem::catalog", "slice::steel_thread"],
                    "depends_on": [],
                    "write_paths": ["internal/catalog/core/"],
                    "docs_anchors": ["docs/02-subsystems/catalog/SPEC.md#ddl"],
                    "summary": "打通商品核心表、最小 API 与烟雾测试。",
                    "out_of_scope": ["多规格 SKU"],
                    "acceptance_criteria": [
                        {"id": "AC-1", "description": "创建并读取商品成功", "verify_type": "unit"}
                    ],
                    "verification_commands": ["go test ./internal/catalog/core/..."],
                    "external_issue_ref": "#101" if published else None,
                },
                {
                    "plan_key": "CAT-02",
                    "milestone_id": "M1-L1a",
                    "subsystem_id": "catalog",
                    "change_class": "B",
                    "slice_type": "vertical_slice",
                    "difficulty_tier": "T3",
                    "estimated_scope": "S",
                    "risk_tags": ["concurrency"],
                    "required_blocks": ["worktree_build", "strong_check", "independent_review", "pr_ci_gate"],
                    "human_gates": [],
                    "title": "[catalog][L1-a] 上下架专属命令与乐观锁 409",
                    "labels": ["subsystem::catalog"],
                    "depends_on": ["CAT-01"],
                    "write_paths": ["internal/catalog/command/"],
                    "docs_anchors": ["docs/02-subsystems/catalog/SPEC.md#state-commands"],
                    "summary": "实现上下架命令与 409 冲突返回。",
                    "out_of_scope": [],
                    "acceptance_criteria": [
                        {"id": "AC-1", "description": "过期 version 返回 409", "verify_type": "contract"}
                    ],
                    "verification_commands": ["go test ./internal/catalog/command/..."],
                    "external_issue_ref": "#102" if published else None,
                },
            ],
        },
    )

    _write_json(
        root / "docs" / "handoff" / "delivery-plan-manifest.json",
        {
            "schema_version": "2.0",
            "workflow_id": "delivery-planner",
            "workflow_version": "1",
            "version": "1.0.0",
            "mode": "plan_and_publish" if published else "plan_only",
            "upstream": {"subsystems": [{"id": "catalog", "version": "1.0.0"}]},
            "consistency_review": {
                "status": "PASS",
                "report_path": "docs/03-delivery-plan/consistency-report.json",
                "auditor_assignment": "跨子系统审计·v1",
            },
            "plan_review": {"status": "PASS", "reviewer_assignment": "计划审查·v1"},
            "issues_plan_path": "docs/03-delivery-plan/issues-plan.json",
            "roadmap_path": "docs/03-delivery-plan/roadmap.md",
            "ready_frontier": ["CAT-01"],
            "critical_path": ["CAT-01", "CAT-02"],
            "readiness": {"status": "ready", "blockers": []},
            "supersedes": None,
            "change_request_id": None,
        },
    )


class DeliveryGatesTest(unittest.TestCase):
    def test_valid_plan_only_passes_all_gates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root, published=False)
            self.assertEqual(vdp.validate_gate_0(root), [])
            g1_errs, sched = vdp.validate_gate_1(root)
            self.assertEqual(g1_errs, [])
            self.assertEqual(sched["ready_frontier"], ["CAT-01"])
            self.assertEqual(sched["critical_path"], ["CAT-01", "CAT-02"])
            self.assertEqual(vdp.validate_gate_2(root), [])
            self.assertEqual(vdp.validate_gate_3(root, mode="plan_only"), [])

    def test_gate1_detects_dependency_cycle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root)
            p = root / "docs" / "03-delivery-plan" / "issues-plan.json"
            data = json.loads(p.read_text(encoding="utf-8"))
            data["issues"][0]["depends_on"] = ["CAT-02"]
            _write_json(p, data)
            errs, _ = vdp.validate_gate_1(root)
            self.assertTrue(any("循环依赖" in e for e in errs))

    def test_gate1_detects_broken_markdown_anchor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root)
            p = root / "docs" / "03-delivery-plan" / "issues-plan.json"
            data = json.loads(p.read_text(encoding="utf-8"))
            data["issues"][0]["docs_anchors"] = ["docs/02-subsystems/catalog/SPEC.md#non-existent"]
            _write_json(p, data)
            errs, _ = vdp.validate_gate_1(root)
            self.assertTrue(any("标题锚点不存在" in e for e in errs))

    def test_gate1_rejects_unsplit_large_issue_and_missing_steel_thread(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root)
            p = root / "docs" / "03-delivery-plan" / "issues-plan.json"
            data = json.loads(p.read_text(encoding="utf-8"))
            data["issues"][0]["slice_type"] = "vertical_slice"
            data["issues"][1]["estimated_scope"] = "XL"
            _write_json(p, data)
            errs, _ = vdp.validate_gate_1(root)
            self.assertTrue(any("steel_thread" in e for e in errs))
            self.assertTrue(any("SPIDR" in e for e in errs))

    def test_gate1_enforces_risk_difficulty_consistency(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root)
            p = root / "docs" / "03-delivery-plan" / "issues-plan.json"
            data = json.loads(p.read_text(encoding="utf-8"))
            data["issues"][1]["risk_tags"] = ["data_migration", "ui_e2e"]
            data["issues"][1]["difficulty_tier"] = "T2"
            _write_json(p, data)
            errs, _ = vdp.validate_gate_1(root)
            self.assertTrue(any("必须为 T4" in e for e in errs))
            self.assertTrue(any("security_migration_audit" in e for e in errs))
            self.assertTrue(any("e2e_browser_verify" in e for e in errs))

    def test_gate2_detects_concurrent_write_path_overlap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root)
            p = root / "docs" / "03-delivery-plan" / "issues-plan.json"
            data = json.loads(p.read_text(encoding="utf-8"))
            # Remove dependency so CAT-01 and CAT-02 become concurrent, and overlap write_paths
            data["issues"][1]["depends_on"] = []
            data["issues"][1]["write_paths"] = ["internal/catalog/core/sub/"]
            _write_json(p, data)
            errs = vdp.validate_gate_2(root)
            self.assertTrue(any("write_paths 重叠" in e for e in errs))

    def test_gate3_publish_mode_requires_unique_external_refs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root, published=False)
            errs = vdp.validate_gate_3(root, mode="plan_and_publish")
            self.assertTrue(any("缺少回写的 external_issue_ref" in e for e in errs))

            _build_valid_fixture(root, published=True)
            self.assertEqual(vdp.validate_gate_3(root, mode="plan_and_publish"), [])


if __name__ == "__main__":
    unittest.main()
