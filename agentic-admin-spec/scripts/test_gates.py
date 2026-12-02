#!/usr/bin/env python3
"""Unit tests for Gate 0 ~ Gate 4, Design Manifest / S4 TASK DAG, DCR & Readiness Stage 1."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from validate_gates import (
    compute_readiness_stage1,
    validate_change_brief,
    validate_dcr,
    validate_design_manifest,
    validate_gate_0,
    validate_gate_1a,
    validate_gate_1b,
    validate_gate_1c,
    validate_gate_3,
    validate_gate_4,
    validate_task_dag,
)


VALID_SCOPE = {
    "moduleId": "03A-L1a-catalog",
    "moduleName": "L1-a 商品模块",
    "stage": "L1-a",
    "programBaselineVersion": "1",
    "walkingSkeleton": {
        "backboneSteps": ["创建商品与SKU", "上架售卖", "下单扣减库存"],
        "minimalSliceGoal": "跑通第一笔真实商品上架与原子扣库存闭环",
    },
    "outOfScopeList": [
        {"item": "商品版本快照", "deferredToStage": "L1-b", "reason": "L1-a 不涉及履约快照追溯"}
    ],
    "entitiesDependencyGraph": [
        {"entity": "Product", "dependsOn": [], "closureLevel": 1, "isCoreKernel": True},
        {"entity": "Order", "dependsOn": ["Product"], "closureLevel": 2, "isCoreKernel": False},
    ],
    "subScenarioRouting": [
        {"subScenario": "商品建档与权限", "routes": ["01A", "01C"], "rationale": "实体嵌套且需实时预览"}
    ],
}

VALID_ORCA = {
    "moduleId": "03A-L1a-catalog",
    "objects": [
        {"name": "Product", "isFirstClass": True, "parentObject": None, "sipCheck": {"structure": True, "instances": True, "purpose": True}},
        {"name": "SKU", "isFirstClass": False, "parentObject": "Product", "sipCheck": {"structure": True, "instances": True, "purpose": True}},
    ],
    "nomMatrix": [
        {"fromObject": "Product", "toObject": "SKU", "cardinality": "1..N", "cascadeRule": "无SKU禁止上架"}
    ],
    "rbacAbacMatrix": [
        {
            "role": "OPERATOR",
            "object": "Product",
            "action": "listProducts",
            "actionType": "READ_LIST",
            "rowScope": "ALL",
            "fieldMasks": [],
        },
        {
            "role": "OPERATOR",
            "object": "SKU",
            "action": "adjustStock",
            "actionType": "WRITE",
            "rowScope": "ALL",
            "fieldMasks": [],
            "negativeCases": {
                "L0_formatOutOfBounds": "负数输入返回 400",
                "L1_crossFieldConflict": "下架商品不允许负向扣减",
                "L1_invalidState": "已删除商品返回 422",
                "L2_concurrencyBreach": "并发扣减由 stock_qty >= 0 约束拦截",
            },
        },
    ],
    "objectMaps": [
        {
            "object": "SKU",
            "fields": [
                {
                    "name": "stock_qty",
                    "category": "METADATA",
                    "dataType": "integer",
                    "sensitivity": "STOCK",
                    "validation": {
                        "L0_syntactic": "integer >= 0",
                        "L1_semantic": "商品未删除",
                        "L2_db_constraint": "CHECK (stock_qty >= 0)",
                    },
                }
            ],
        }
    ],
}

VALID_FLOW = {
    "moduleId": "03A-L1a-catalog",
    "exampleMapping": [
        {
            "cta": "adjustStock",
            "rules": ["库存不可为负"],
            "happyPaths": ["50 调整为 80 成功"],
            "edgeCases": ["调整为 -1 报错"],
            "questions": [
                {"id": "Q1", "question": "是否允许调至0触发售罄？", "status": "RESOLVED", "resolution": "允许"}
            ],
        }
    ],
    "states": [
        {
            "object": "Product",
            "fieldName": "status",
            "orthogonalGroup": "sale_lifecycle",
            "stateValue": "ON_SALE",
            "stateKind": "STORED",
            "derivedFormula": None,
            "setByCommands": ["PublishProduct"],
        },
        {
            "object": "Product",
            "fieldName": "display_badge",
            "orthogonalGroup": "stock_badge",
            "stateValue": "SOLD_OUT",
            "stateKind": "DERIVED",
            "derivedFormula": "status == 'ON_SALE' && total_stock == 0",
            "setByCommands": [],
        },
    ],
    "commandsAndSaga": [
        {
            "command": "PublishProduct",
            "targetObject": "Product",
            "isHighRisk": True,
            "preconditions": ["至少 1 个启用 SKU"],
            "emittedEvent": "ProductPublished",
            "sideEffectCommands": [],
            "concurrencyMechanism": "version 乐观锁",
            "idempotencyKeyRule": "Idempotency-Key header",
            "compensationAction": "回退至 DRAFT",
        }
    ],
    "exceptionSlices": [
        {"command": "PublishProduct", "dimension": "PRECONDITION_STALE", "given": "草稿", "when": "并发删除后上架", "then": "返回 409"},
        {"command": "PublishProduct", "dimension": "RESOURCE_EXHAUSTED", "given": "无SKU", "when": "上架", "then": "返回 422"},
        {"command": "PublishProduct", "dimension": "EXTERNAL_TIMEOUT_UNKNOWN", "given": "审核超时", "when": "重试", "then": "幂等复用请求号"},
        {"command": "PublishProduct", "dimension": "MIDWAY_REVERSAL", "given": "上架中取消", "when": "触发补偿", "then": "恢复 DRAFT"},
    ],
}

VALID_UX = {
    "moduleId": "03A-L1a-catalog",
    "navigationTree": [{"menuLabel": "商品管理", "boundObject": "Product", "routePath": "/products"}],
    "actionClusters": [
        {"action": "pauseProduct", "targetObject": "Product", "frequency": "HIGH", "fieldCount": 1, "hasRichMediaOrSubtable": False, "isDestructive": False, "container": "INLINE_OR_POPOVER"},
        {"action": "deleteProduct", "targetObject": "Product", "frequency": "LOW", "fieldCount": 1, "hasRichMediaOrSubtable": False, "isDestructive": True, "container": "MODAL"},
        {"action": "createProduct", "targetObject": "Product", "frequency": "LOW", "fieldCount": 10, "hasRichMediaOrSubtable": True, "isDestructive": False, "container": "FLAT_VIEW"},
    ],
    "pages": [
        {
            "pageId": "product-worklist",
            "title": "商品控盘台",
            "floorplan": "WORKLIST",
            "boundObject": "Product",
            "usesMultiTabForm": False,
            "usesCardForDenseTable": False,
            "uiStates": {
                "ideal": "表格正常展示",
                "emptyFirstUse": "插画 + 新建第一个商品",
                "emptyNoMatch": "未找到匹配商品 + 重置筛选",
                "loading": "表格骨架屏",
                "partialOverflow": "单行省略 + Tooltip + 分页",
                "error": "保留已填内容 + 重试按钮",
                "conflict409": "乐观锁弹窗提示最新库存",
            },
        }
    ],
}

VALID_AUDIT = {
    "moduleId": "03A-L1a-catalog",
    "iteration": 1,
    "overallStatus": "PASS",
    "checklistResults": [
        {"itemNumber": i, "category": "A_SCOPE", "title": f"Item {i}", "status": "PASS", "evidence": "verified"}
        for i in range(1, 17)
    ],
    "reworkTargets": [],
}

VALID_DESIGN_MANIFEST = {
    "schema_version": "1.0",
    "workflow_version": "2",
    "module_id": "03A-L1a-catalog",
    "change_class": "B",
    "program_manifest": {"path": "docs/handoff/program-manifest.json", "baseline_version": "1"},
    "spec_path": "modules/03A-L1a-catalog/SPEC.md",
    "scope_status": "locked",
    "covers": ["S1", "S2", "S3", "S4", "S5"],
    "architecture_refs": ["modules/03A-L1a-catalog/diagrams/schema.dbml"],
    "contract_refs": ["modules/03A-L1a-catalog/01A-orca.json", "modules/03A-L1a-catalog/01B-flow.json"],
    "task_index": "modules/03A-L1a-catalog/SPEC.md#tasks",
    "tasks": [
        {
            "id": "TASK-001-DB",
            "role": "backend-builder",
            "depends_on": [],
            "write_paths": ["migrations/001_catalog.sql"],
            "check_profile": "sql-lint",
        },
        {
            "id": "TASK-001-API",
            "role": "backend-builder",
            "depends_on": ["TASK-001-DB"],
            "write_paths": ["internal/catalog/"],
            "check_profile": "go-test",
        },
    ],
    "review": {
        "spec_consistency": "passed",
        "task_executability": "passed",
        "audit_16_points": "passed",
        "reviewer_assignment": "审计-r1·03A-L1a-catalog",
        "confirmer_assignment": None,
        "fresh_final_reviewer_assignment": "终审·03A-L1a-catalog",
        "report_paths": ["modules/03A-L1a-catalog/audit-report.json"],
    },
    "risks": [],
    "status": "ready_for_implementation",
    "supersedes": None,
    "change_request_id": None,
}


class GateValidatorTests(unittest.TestCase):
    def test_gate_0_valid_and_cycle_detection(self) -> None:
        self.assertEqual(validate_gate_0(VALID_SCOPE), [])

        cyclic = copy.deepcopy(VALID_SCOPE)
        cyclic["entitiesDependencyGraph"][0]["dependsOn"] = ["Order"]
        errs = validate_gate_0(cyclic)
        self.assertTrue(any("零环尺失败" in e for e in errs))

    def test_gate_0_rejects_unknown_dependency_and_nonmax_core(self) -> None:
        unknown_dep = copy.deepcopy(VALID_SCOPE)
        unknown_dep["entitiesDependencyGraph"][1]["dependsOn"] = ["Ghost"]
        errs = validate_gate_0(unknown_dep)
        self.assertTrue(any("未知依赖" in e for e in errs))

        nonmax_core = copy.deepcopy(VALID_SCOPE)
        nonmax_core["entitiesDependencyGraph"].extend(
            [
                {"entity": "Customer", "dependsOn": [], "closureLevel": 2, "isCoreKernel": False},
                {"entity": "Invoice", "dependsOn": ["Customer"], "closureLevel": 2, "isCoreKernel": False},
                {"entity": "CreditNote", "dependsOn": ["Customer"], "closureLevel": 2, "isCoreKernel": False},
                {"entity": "OrderLine", "dependsOn": ["Order", "Invoice"], "closureLevel": 3, "isCoreKernel": False},
            ]
        )
        errs = validate_gate_0(nonmax_core)
        self.assertTrue(any("入度最高" in e for e in errs))

    def test_gate_1a_valid_and_missing_l2(self) -> None:
        self.assertEqual(validate_gate_1a(VALID_ORCA), [])

        missing_l2 = copy.deepcopy(VALID_ORCA)
        missing_l2["objectMaps"][0]["fields"][0]["validation"]["L2_db_constraint"] = ""
        errs = validate_gate_1a(missing_l2)
        self.assertTrue(any("三端归属尺失败" in e for e in errs))

    def test_gate_1b_valid_and_missing_slice(self) -> None:
        errs, open_qs = validate_gate_1b(VALID_FLOW, orca_data=VALID_ORCA)
        self.assertEqual(errs, [])
        self.assertEqual(open_qs, [])

        missing_slice = copy.deepcopy(VALID_FLOW)
        missing_slice["exceptionSlices"].pop()
        errs, _ = validate_gate_1b(missing_slice, orca_data=VALID_ORCA)
        self.assertTrue(any("异常四维穷举尺失败" in e for e in errs))

    def test_gate_1b_rejects_open_and_unresolved_questions(self) -> None:
        open_q = copy.deepcopy(VALID_FLOW)
        open_q["exampleMapping"][0]["questions"] = [
            {"id": "Q-open", "question": "退款阈值未定", "status": "OPEN"}
        ]
        errs, open_qs = validate_gate_1b(open_q, orca_data=VALID_ORCA)
        self.assertTrue(any("OPEN" in e for e in errs))
        self.assertEqual(len(open_qs), 1)

        resolved_without_text = copy.deepcopy(VALID_FLOW)
        resolved_without_text["exampleMapping"][0]["questions"] = [
            {"id": "Q-resolved", "question": "退款阈值未定", "status": "RESOLVED", "resolution": None}
        ]
        errs, _ = validate_gate_1b(resolved_without_text, orca_data=VALID_ORCA)
        self.assertTrue(any("resolution" in e for e in errs))

    def test_gate_1b_requires_orthogonal_group(self) -> None:
        bad = copy.deepcopy(VALID_FLOW)
        bad["states"][1].pop("orthogonalGroup")
        errs, _ = validate_gate_1b(bad, orca_data=VALID_ORCA)
        self.assertTrue(any("orthogonalGroup" in e for e in errs))

    def test_gate_1c_valid_and_subobject_in_nav(self) -> None:
        self.assertEqual(validate_gate_1c(VALID_UX, orca_data=VALID_ORCA), [])

        bad_nav = copy.deepcopy(VALID_UX)
        bad_nav["navigationTree"].append({"menuLabel": "SKU列表", "boundObject": "SKU", "routePath": "/skus"})
        errs = validate_gate_1c(bad_nav, orca_data=VALID_ORCA)
        self.assertTrue(any("全局导航铁律失败" in e for e in errs))

    def test_gate_1c_enforces_schema_required_fields(self) -> None:
        bad = copy.deepcopy(VALID_UX)
        bad["pages"][0].pop("title")
        errs = validate_gate_1c(bad, orca_data=VALID_ORCA)
        self.assertTrue(any("title" in e for e in errs))

    def test_gate_3_audit_report(self) -> None:
        self.assertEqual(validate_gate_3(VALID_AUDIT), [])

        bad = copy.deepcopy(VALID_AUDIT)
        bad["checklistResults"][0]["status"] = "FAIL"
        errs = validate_gate_3(bad)
        self.assertTrue(any("审计结论矛盾" in e for e in errs))

    def test_gate_3_requires_evidence(self) -> None:
        bad = copy.deepcopy(VALID_AUDIT)
        bad["checklistResults"][0].pop("evidence")
        errs = validate_gate_3(bad)
        self.assertTrue(any("evidence" in e for e in errs))

    def test_gate_4_prototype_and_seed_data(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proto_dir = Path(tmp) / "prototype"
            proto_dir.mkdir(parents=True)
            (proto_dir / "seed-data.json").write_text(
                json.dumps({"samples": {"normal": [1], "overflow": [1], "derivedState": [1], "maskedPii": [1]}}),
                encoding="utf-8",
            )
            (proto_dir / "index.html").write_text(
                "<div>Harness: ideal emptyFirstUse emptyNoMatch loading error conflict409</div>",
                encoding="utf-8",
            )
            self.assertEqual(validate_gate_4(Path(tmp)), [])

    def test_gate_4_rejects_incomplete_harness(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proto_dir = Path(tmp) / "prototype"
            proto_dir.mkdir(parents=True)
            (proto_dir / "seed-data.json").write_text(
                json.dumps({"samples": {"normal": [1], "overflow": [1], "derivedState": [1], "maskedPii": [1]}}),
                encoding="utf-8",
            )
            (proto_dir / "index.html").write_text(
                "<div>Harness: emptyFirstUse emptyNoMatch loading 409</div>", encoding="utf-8"
            )
            errs = validate_gate_4(Path(tmp))
            self.assertTrue(any("ideal" in e for e in errs))
            self.assertTrue(any("error" in e for e in errs))
            self.assertTrue(any("conflict409" in e for e in errs))

    def test_design_manifest_and_s4_task_dag(self) -> None:
        self.assertEqual(validate_design_manifest(VALID_DESIGN_MANIFEST), [])

        cyclic_tasks = copy.deepcopy(VALID_DESIGN_MANIFEST)
        cyclic_tasks["tasks"][0]["depends_on"] = ["TASK-001-API"]
        errs = validate_design_manifest(cyclic_tasks)
        self.assertTrue(any("S4 TASK DAG 零环校验失败" in e for e in errs))

        no_wpaths = copy.deepcopy(VALID_DESIGN_MANIFEST)
        no_wpaths["tasks"][0]["write_paths"] = []
        errs = validate_design_manifest(no_wpaths)
        self.assertTrue(any("write_paths" in e for e in errs))

    def test_task_dag_standalone_validation(self) -> None:
        self.assertEqual(validate_task_dag({"tasks": VALID_DESIGN_MANIFEST["tasks"]}), [])
        cyclic = {"tasks": copy.deepcopy(VALID_DESIGN_MANIFEST["tasks"])}
        cyclic["tasks"][0]["depends_on"] = ["TASK-001-API"]
        errs = validate_task_dag(cyclic)
        self.assertTrue(any("S4 TASK DAG 零环校验失败" in e for e in errs))

    def test_dcr_validation(self) -> None:
        valid_mod_dcr = {
            "schema_version": "1.0",
            "workflow_version": "2",
            "id": "DCR-001",
            "target": "module",
            "program_scenario": None,
            "source_workflow": "implementation",
            "source_stage": "verify",
            "finding": "退款幂等单号规则缺失",
            "evidence": ["reports/verify-01.json"],
            "current_manifest_version": "1",
            "impacted_module_ids": ["03A-L1a-catalog"],
            "impact_scope": "01B-flow",
            "expected_outcome": "补齐退款幂等单号与超时重试切片",
            "status": "open",
        }
        self.assertEqual(validate_dcr(valid_mod_dcr), [])
        self.assertEqual(validate_dcr(valid_mod_dcr, expected_target="module", expected_module_id="03A-L1a-catalog"), [])

        wrong_target = validate_dcr(valid_mod_dcr, expected_target="program")
        self.assertTrue(any("target" in error for error in wrong_target))
        wrong_module = validate_dcr(valid_mod_dcr, expected_module_id="other-module")
        self.assertTrue(any("impacted_module_ids" in error for error in wrong_module))

        bad_prog_dcr = copy.deepcopy(valid_mod_dcr)
        bad_prog_dcr["target"] = "program"
        errs = validate_dcr(bad_prog_dcr)
        self.assertTrue(any("program_scenario" in e for e in errs))

    def test_readiness_stage1_ready_not_ready_and_stale(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mod = Path(tmp)
            (mod / "00-scope.json").write_text(json.dumps(VALID_SCOPE), encoding="utf-8")
            (mod / "01A-orca.json").write_text(json.dumps(VALID_ORCA), encoding="utf-8")
            (mod / "01B-flow.json").write_text(json.dumps(VALID_FLOW), encoding="utf-8")
            (mod / "01C-ux.json").write_text(json.dumps(VALID_UX), encoding="utf-8")
            (mod / "audit-report.json").write_text(json.dumps(VALID_AUDIT), encoding="utf-8")
            (mod / "SPEC.md").write_text("# Spec\n\n完整规格与 TASK DAG。\n", encoding="utf-8")
            (mod / "REVIEW.md").write_text(
                "# Review\n\nreviewer_assignment: 审计-r1·03A-L1a-catalog\nfresh_final_reviewer_assignment: 终审·03A-L1a-catalog\nstatus: PASS\n",
                encoding="utf-8",
            )
            (mod / "task-dag.json").write_text(
                json.dumps({"tasks": VALID_DESIGN_MANIFEST["tasks"]}), encoding="utf-8"
            )
            (mod / "ASSETS.md").write_text(
                "| asset | summary | path |\n| --- | --- | --- |\n| catalog | 商品模块 | `modules/03A-L1a-catalog/` |\n",
                encoding="utf-8",
            )

            res_ready = compute_readiness_stage1(mod, change_class="B", expected_program_baseline="1")
            self.assertEqual(res_ready["status"], "ready")
            self.assertEqual(len(res_ready["covered_concerns"]), 5)

            res_stale = compute_readiness_stage1(mod, change_class="B", expected_program_baseline="2")
            self.assertEqual(res_stale["status"], "stale")
            self.assertTrue(any("stale" in b for b in res_stale["blockers"]))

            # Class A Change Brief readiness
            cb = {
                "schema_version": "1.0",
                "workflow_version": "2",
                "id": "CB-001",
                "change_class": "A",
                "goal": "修正商品列表空态提示文案",
                "reason": "运营反馈提示不清",
                "referenced_module_ids": ["03A-L1a-catalog"],
                "referenced_contracts": ["modules/03A-L1a-catalog/01C-ux.json"],
                "impacted_areas": ["product-worklist"],
                "write_paths": ["web/src/pages/products/index.tsx"],
                "verification": ["单测与空态截图"],
                "risks": [],
                "rollback": "git revert",
                "classification_review": {"status": "confirmed", "reviewer_assignment": "rev-cb-001"},
                "program_manifest": {"path": "docs/handoff/program-manifest.json", "baseline_version": "1"},
                "status": "ready_for_implementation",
            }
            self.assertEqual(validate_change_brief(cb), [])
            (mod / "change-brief.json").write_text(json.dumps(cb), encoding="utf-8")
            res_a = compute_readiness_stage1(mod, change_class="A", expected_program_baseline="1")
            self.assertEqual(res_a["status"], "ready")

    def test_readiness_requires_spec_review_task_dag_and_asset_row(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mod = Path(tmp)
            (mod / "00-scope.json").write_text(json.dumps(VALID_SCOPE), encoding="utf-8")
            (mod / "01A-orca.json").write_text(json.dumps(VALID_ORCA), encoding="utf-8")
            (mod / "01B-flow.json").write_text(json.dumps(VALID_FLOW), encoding="utf-8")
            (mod / "01C-ux.json").write_text(json.dumps(VALID_UX), encoding="utf-8")
            (mod / "audit-report.json").write_text(json.dumps(VALID_AUDIT), encoding="utf-8")
            (mod / "task-dag.json").write_text(
                json.dumps({"tasks": VALID_DESIGN_MANIFEST["tasks"]}), encoding="utf-8"
            )

            res = compute_readiness_stage1(mod, change_class="B")
            self.assertEqual(res["status"], "not_ready")
            joined = "\n".join(res["blockers"])
            self.assertIn("SPEC.md", joined)
            self.assertIn("REVIEW.md", joined)
            self.assertIn("ASSETS.md", joined)

    def test_readiness_respects_selective_routing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mod = Path(tmp)
            scope = copy.deepcopy(VALID_SCOPE)
            scope["subScenarioRouting"] = [
                {"subScenario": "对象与交互", "routes": ["01A", "01C"], "rationale": "无强流程"}
            ]
            (mod / "00-scope.json").write_text(json.dumps(scope), encoding="utf-8")
            (mod / "01A-orca.json").write_text(json.dumps(VALID_ORCA), encoding="utf-8")
            (mod / "01C-ux.json").write_text(json.dumps(VALID_UX), encoding="utf-8")
            (mod / "audit-report.json").write_text(json.dumps(VALID_AUDIT), encoding="utf-8")
            (mod / "SPEC.md").write_text("# Spec\n\n## TASK DAG\n", encoding="utf-8")
            (mod / "REVIEW.md").write_text(
                "reviewer_assignment: audit\nfresh_final_reviewer_assignment: fresh\nstatus: PASS\n",
                encoding="utf-8",
            )
            (mod / "task-dag.json").write_text(
                json.dumps({"tasks": VALID_DESIGN_MANIFEST["tasks"]}), encoding="utf-8"
            )
            (mod / "ASSETS.md").write_text(
                "| asset | summary | path |\n| --- | --- | --- |\n| catalog | 商品模块 | `modules/03A-L1a-catalog/` |\n",
                encoding="utf-8",
            )

            res = compute_readiness_stage1(mod, change_class="B")
            self.assertEqual(res["status"], "ready")
            self.assertFalse(any("01B-flow.json" in b for b in res["blockers"]))

    def test_change_brief_draft_is_not_ready(self) -> None:
        cb = {
            "schema_version": "1.0",
            "workflow_version": "2",
            "id": "CB-DRAFT",
            "change_class": "A",
            "goal": "probe",
            "reason": "probe",
            "referenced_module_ids": ["m"],
            "referenced_contracts": ["c"],
            "impacted_areas": ["a"],
            "write_paths": ["p"],
            "verification": ["v"],
            "risks": ["需升级为 Class B/C"],
            "rollback": "revert",
            "classification_review": {"status": "confirmed", "reviewer_assignment": "reviewer"},
            "program_manifest": {"path": "pm", "baseline_version": "1"},
            "status": "draft",
        }
        with tempfile.TemporaryDirectory() as tmp:
            mod = Path(tmp)
            (mod / "change-brief.json").write_text(json.dumps(cb), encoding="utf-8")
            res = compute_readiness_stage1(mod, change_class="A", expected_program_baseline="1")
            self.assertEqual(res["status"], "not_ready")
            self.assertTrue(any("draft" in b for b in res["blockers"]))


if __name__ == "__main__":
    unittest.main()
