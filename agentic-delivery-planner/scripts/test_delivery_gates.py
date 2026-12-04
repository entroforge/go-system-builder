#!/usr/bin/env python3
"""Unit tests for validate_delivery_plan.py (Gate 0~3 + auto-derivation + red-team defenses)
and publish_issues.py (slim 5-section Dry-Run & idempotent Apply)."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]
sys.path.insert(0, str(SCRIPT_DIR))
sys.path.insert(0, str(REPO_ROOT / "tools"))

import asset_board  # noqa: E402
import publish_issues as pub  # noqa: E402
import validate_delivery_plan as vdp  # noqa: E402


EXPECTED_ASSET_SUMMARY = "Issues DAG, auto-derived execution profiles, and rendered previews for this wave"

# The visible coder-facing body must keep exactly these 5 sections.
EXPECTED_VISIBLE_SECTIONS = [
    "## 1. 任务目标与切片边界",
    "## 2. 权威设计锚点（单一事实源，禁止猜测）",
    "## 3. 代码边界（`write_paths` 与禁止区）",
    "## 4. 依赖与关联",
    "## 5. 可机验验收标准与绑定验证命令",
]

# Legacy (pre-extension) envelope keys, in their historical order.
LEGACY_ENVELOPE_KEYS = [
    "plan_key",
    "plan_version",
    "subsystem_id",
    "slice_type",
    "difficulty_tier",
    "estimated_scope",
    "risk_tags",
    "required_blocks",
    "human_gates",
    "write_paths",
]

ENVELOPE_MARKER = "<!-- issue-envelope"


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _split_rendered_body(body: str) -> tuple[str, dict]:
    """Split a rendered Issue body into (visible 5-section body, parsed envelope payload)."""
    if ENVELOPE_MARKER not in body:
        raise AssertionError(f"渲染正文缺少隐藏信封: {body[:200]!r}")
    visible, trailer = body.split(ENVELOPE_MARKER, 1)
    payload = trailer.rsplit("-->", 1)[0].strip()
    return visible, json.loads(payload)


def _visible_sections(visible: str) -> list[str]:
    """Return the visible '## ' headings of the coder-facing body (in order)."""
    return [line.strip() for line in visible.splitlines() if line.startswith("## ")]


def _legacy_issue_payload() -> dict:
    """An issue authored under the previous schema: no docs_anchors / acceptance_criteria."""
    return {
        "plan_key": "CAT-01",
        "milestone_id": "M1-L1a",
        "subsystem_id": "catalog",
        "slice_type": "steel_thread",
        "estimated_scope": "M",
        "difficulty_tier": "T3",
        "risk_tags": ["state_machine"],
        "required_blocks": ["worktree_build", "fast_check"],
        "human_gates": [],
        "summary": "打通商品核心表、最小 API 与烟雾测试。",
        "out_of_scope": ["多规格 SKU"],
        "depends_on": [],
        "related_to": [],
        "write_paths": ["internal/catalog/core/"],
    }


def _build_valid_fixture(root: Path, published: bool = False, register_plan: bool = True) -> None:
    spec = root / "docs" / "02-subsystems" / "catalog" / "SPEC.md"
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text(
        "# Catalog SPEC\n\n## DDL Schema {#ddl}\n...\n\n## State Commands {#state-commands}\n...\n",
        encoding="utf-8",
    )
    asset_board.upsert_asset(root, "catalog-spec", "Catalog subsystem design", "docs/02-subsystems/catalog")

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
                    "estimated_scope": "M",
                    "risk_tags": ["state_machine"],
                    "title": "[catalog][L1-a] 曳光弹主线：创建并查看最小商品记录",
                    "labels": ["subsystem::catalog", "slice::steel_thread"],
                    "depends_on": [],
                    "write_paths": ["internal/catalog/core/"],
                    "docs_anchors": ["docs/02-subsystems/catalog/SPEC.md#ddl"],
                    "summary": "打通商品核心表、最小 API 与烟雾测试。",
                    "out_of_scope": ["多规格 SKU"],
                    "acceptance_criteria": [
                        {
                            "id": "AC-1",
                            "description": "创建并读取商品成功",
                            "verify_type": "unit",
                            "command": "go test ./internal/catalog/core/...",
                        }
                    ],
                    "external_issue_ref": "#101" if published else None,
                },
                {
                    "plan_key": "CAT-02",
                    "milestone_id": "M1-L1a",
                    "subsystem_id": "catalog",
                    "change_class": "B",
                    "slice_type": "vertical_slice",
                    "estimated_scope": "S",
                    "risk_tags": ["data_migration", "ui_e2e"],
                    "title": "[catalog][L1-a] 商品迁移与列表交互",
                    "labels": ["subsystem::catalog"],
                    "depends_on": ["CAT-01"],
                    "write_paths": ["internal/catalog/command/", "web/src/modules/catalog/"],
                    "docs_anchors": ["docs/02-subsystems/catalog/SPEC.md#state-commands"],
                    "summary": "实现状态迁移与端到端页面交互。",
                    "out_of_scope": ["批量导入"],
                    "acceptance_criteria": [
                        {
                            "id": "AC-1",
                            "description": "迁移可回滚",
                            "verify_type": "contract",
                            "command": "go test -race ./internal/catalog/command/...",
                        },
                        {
                            "id": "AC-2",
                            "description": "列表页筛选端到端通过",
                            "verify_type": "e2e",
                            "command": "pnpm --filter web exec playwright test catalog.spec.ts",
                        },
                    ],
                    "external_issue_ref": "#102" if published else None,
                },
            ],
        },
    )

    if register_plan:
        asset_board.upsert_asset(
            root, "delivery-plan", EXPECTED_ASSET_SUMMARY, "docs/03-delivery-plan"
        )


class DeliveryPlannerTest(unittest.TestCase):
    def test_valid_plan_enriches_tiers_and_passes_all_gates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root, published=False)
            self.assertEqual(vdp.validate_gate_0(root), [])
            g1_errs, sched = vdp.validate_gate_1(root, enrich=True)
            self.assertEqual(g1_errs, [])
            self.assertEqual(sched["ready_frontier"], ["CAT-01"])
            self.assertEqual(sched["critical_path"], ["CAT-01", "CAT-02"])

            enriched = json.loads((root / "docs/03-delivery-plan/issues-plan.json").read_text(encoding="utf-8"))
            self.assertEqual(enriched["issues"][0]["difficulty_tier"], "T3")
            self.assertEqual(enriched["issues"][1]["difficulty_tier"], "T4")
            self.assertIn("security_migration_audit", enriched["issues"][1]["required_blocks"])
            self.assertIn("e2e_browser_verify", enriched["issues"][1]["required_blocks"])
            self.assertEqual(vdp.validate_gate_2(root), [])
            self.assertEqual(vdp.validate_gate_3(root, require_published=False), [])

    def test_gate1_catches_fake_steel_thread_and_hidden_bloat(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root)
            p = root / "docs" / "03-delivery-plan" / "issues-plan.json"
            data = json.loads(p.read_text(encoding="utf-8"))
            # Fake steel_thread: DB migrations only
            data["issues"][0]["write_paths"] = ["migrations/catalog/"]
            # Hidden bloat: S/M issue with 6 ACs + 3 top-level dirs + e2e faked by plain go test
            data["issues"][1]["write_paths"] = ["migrations/catalog/", "internal/catalog/", "web/src/catalog/"]
            data["issues"][1]["acceptance_criteria"] = [
                {"id": f"AC-{i}", "description": f"rule {i}", "verify_type": "unit", "command": "go test ./..."}
                for i in range(1, 6)
            ] + [
                {"id": "AC-6", "description": "ui e2e", "verify_type": "e2e", "command": "go test ./internal/catalog/..."}
            ]
            _write_json(p, data)
            errs, _ = vdp.validate_gate_1(root)
            self.assertTrue(any("伪装曳光弹" in e for e in errs))
            self.assertTrue(any("超过 5 条上限" in e for e in errs))
            self.assertTrue(any("横跨 3 个顶层目录" in e for e in errs))
            self.assertTrue(any("冒充端到端验证" in e for e in errs))

    def test_gate1_requires_command_per_ac_and_rejects_downward_override(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root)
            p = root / "docs" / "03-delivery-plan" / "issues-plan.json"
            data = json.loads(p.read_text(encoding="utf-8"))
            data["issues"][0]["acceptance_criteria"][0]["command"] = ""
            data["issues"][1]["tier_override"] = "T2"
            _write_json(p, data)
            errs, _ = vdp.validate_gate_1(root, enrich=True)
            self.assertTrue(any("1:1 绑定" in e for e in errs))
            self.assertTrue(any("只允许向上提级" in e for e in errs))

    def test_gate1_detects_cycle_broken_anchor_and_spidr(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root)
            p = root / "docs" / "03-delivery-plan" / "issues-plan.json"
            data = json.loads(p.read_text(encoding="utf-8"))
            data["issues"][0]["depends_on"] = ["CAT-02"]
            data["issues"][0]["docs_anchors"] = ["docs/02-subsystems/catalog/SPEC.md#missing-heading"]
            data["issues"][1]["estimated_scope"] = "XL"
            _write_json(p, data)
            errs, _ = vdp.validate_gate_1(root)
            self.assertTrue(any("循环依赖" in e for e in errs))
            self.assertTrue(any("标题锚点不存在" in e for e in errs))
            self.assertTrue(any("SPIDR" in e for e in errs))

    def test_gate2_detects_concurrent_write_path_overlap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root)
            p = root / "docs" / "03-delivery-plan" / "issues-plan.json"
            data = json.loads(p.read_text(encoding="utf-8"))
            data["issues"][1]["depends_on"] = []
            data["issues"][1]["write_paths"] = ["internal/catalog/core/sub/"]
            _write_json(p, data)
            errs = vdp.validate_gate_2(root)
            self.assertTrue(any("write_paths 重叠" in e for e in errs))

    def test_gate3_requires_asset_board_and_unique_refs_when_published(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root, published=False, register_plan=False)
            errs = vdp.validate_gate_3(root, require_published=True)
            self.assertTrue(any("尚未登记到 ASSETS.md" in e for e in errs))
            self.assertTrue(any("缺少回写的 external_issue_ref" in e for e in errs))

    def test_publish_dry_run_renders_slim_5_section_body_without_noise(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root, published=False)
            code, res = pub.publish_plan(root, apply=False)
            self.assertEqual(code, 0)
            self.assertEqual(res["status"], "dry_run_ok")
            rendered = (root / "docs/03-delivery-plan/rendered-issues/CAT-02.md").read_text(encoding="utf-8")
            # Slim visible body: 5 sections, 1:1 AC+command, NO visible Section 7 orchestrator noise
            self.assertIn("## 5. 可机验验收标准与绑定验证命令", rendered)
            self.assertIn("playwright test catalog.spec.ts", rendered)
            self.assertNotIn("## 7. 执行底线", rendered)
            # Orchestrator metadata preserved cleanly in hidden trailer
            self.assertIn("<!-- issue-envelope", rendered)
            self.assertIn('"difficulty_tier": "T4"', rendered)
            self.assertIn("security_migration_audit", rendered)

    # ------------------------------------------------------------------
    # issue-envelope 纯增量扩展：可选字段 docs_anchors / acceptance_criteria
    # ------------------------------------------------------------------
    def test_render_envelope_omits_optional_fields_for_legacy_issue(self) -> None:
        """旧 issue（无新字段）→ envelope 不含 docs_anchors / acceptance_criteria，旧行为不变。"""
        body = pub.render_issue_body(_legacy_issue_payload(), "1.0.0", {})
        visible, envelope = _split_rendered_body(body)

        self.assertNotIn("docs_anchors", envelope)
        self.assertNotIn("acceptance_criteria", envelope)
        # 旧字段及其顺序完全不变（向后兼容）
        self.assertEqual(list(envelope.keys()), LEGACY_ENVELOPE_KEYS)
        # 可见正文仍是可解析的 5 区块
        self.assertEqual(_visible_sections(visible), EXPECTED_VISIBLE_SECTIONS)

    def test_render_envelope_treats_explicit_null_optional_fields_as_absent(self) -> None:
        """显式 None 视为未提供，不得写入 envelope。"""
        issue = _legacy_issue_payload()
        issue["docs_anchors"] = None
        issue["acceptance_criteria"] = None
        _, envelope = _split_rendered_body(pub.render_issue_body(issue, "1.0.0", {}))

        self.assertNotIn("docs_anchors", envelope)
        self.assertNotIn("acceptance_criteria", envelope)
        self.assertEqual(list(envelope.keys()), LEGACY_ENVELOPE_KEYS)

    def test_render_envelope_preserves_optional_fields_when_provided(self) -> None:
        """新 issue（有字段）→ envelope 完整保留新字段，且正文仍可解析。"""
        issue = _legacy_issue_payload()
        anchors = [
            "docs/02-subsystems/catalog/SPEC.md#ddl",
            "docs/02-subsystems/catalog/SPEC.md#state-commands",
        ]
        criteria = [
            {
                "id": "AC-1",
                "description": "创建并读取商品成功",
                "verify_type": "unit",
                "command": "go test ./internal/catalog/core/...",
            },
            {
                "id": "AC-2",
                "description": "列表页筛选端到端通过",
                "verify_type": "e2e",
                "command": "pnpm --filter web exec playwright test catalog.spec.ts",
            },
        ]
        issue["docs_anchors"] = anchors
        issue["acceptance_criteria"] = criteria

        body = pub.render_issue_body(issue, "1.0.0", {})
        visible, envelope = _split_rendered_body(body)

        # 新字段逐字段完整保留（不做任何裁剪 / 改写）
        self.assertEqual(envelope["docs_anchors"], anchors)
        self.assertEqual(envelope["acceptance_criteria"], criteria)
        # 旧字段与顺序保持不变，新字段追加在尾部
        self.assertEqual(
            list(envelope.keys()),
            LEGACY_ENVELOPE_KEYS + ["docs_anchors", "acceptance_criteria"],
        )
        # 可见正文仍是可解析的 5 区块，且未泄漏新字段
        self.assertEqual(_visible_sections(visible), EXPECTED_VISIBLE_SECTIONS)
        self.assertIn("playwright test catalog.spec.ts", visible)
        self.assertNotIn("issue-envelope", visible)

    def test_publish_dry_run_renders_extended_envelope_end_to_end(self) -> None:
        """Dry-Run 真实链路：渲染文件里的信封含新字段，正文仍可解析。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root, published=False)
            code, res = pub.publish_plan(root, apply=False)
            self.assertEqual(code, 0)
            self.assertEqual(res["status"], "dry_run_ok")

            rendered = (
                root / "docs/03-delivery-plan/rendered-issues/CAT-01.md"
            ).read_text(encoding="utf-8")
            visible, envelope = _split_rendered_body(rendered)

            self.assertEqual(
                envelope["docs_anchors"],
                ["docs/02-subsystems/catalog/SPEC.md#ddl"],
            )
            self.assertEqual(len(envelope["acceptance_criteria"]), 1)
            self.assertEqual(envelope["acceptance_criteria"][0]["id"], "AC-1")
            self.assertEqual(
                envelope["acceptance_criteria"][0]["command"],
                "go test ./internal/catalog/core/...",
            )
            self.assertEqual(
                list(envelope.keys()),
                LEGACY_ENVELOPE_KEYS + ["docs_anchors", "acceptance_criteria"],
            )
            self.assertEqual(_visible_sections(visible), EXPECTED_VISIBLE_SECTIONS)

    def test_publish_apply_is_idempotent_across_reruns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root, published=False, register_plan=False)
            remote_db: dict[str, str] = {}
            counter = {"n": 10}

            def fake_sync(proj: Path, issue: dict, body: str) -> tuple[str, str]:
                key = issue["plan_key"]
                if key in remote_db:
                    return remote_db[key], "updated"
                counter["n"] += 1
                ref = f"#{counter['n']}"
                remote_db[key] = ref
                return ref, "created"

            with mock.patch.object(pub, "_sync_github_issue", side_effect=fake_sync):
                code1, res1 = pub.publish_plan(root, apply=True, platform_override="github")
                self.assertEqual(code1, 0)
                self.assertEqual(res1["created"], 2)
                self.assertEqual(res1["updated"], 0)
                code2, res2 = pub.publish_plan(root, apply=True, platform_override="github")
                self.assertEqual(code2, 0)
                self.assertEqual(res2["created"], 0)
                self.assertEqual(res2["updated"], 2)

    # ------------------------------------------------------------------
    # Gate 1：非法 difficulty_tier / 拼错的 required_blocks 必须被确定性拦截
    # ------------------------------------------------------------------
    def test_gate1_rejects_illegal_tier_and_unknown_required_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root)
            p = root / "docs" / "03-delivery-plan" / "issues-plan.json"
            data = json.loads(p.read_text(encoding="utf-8"))
            data["issues"][0]["difficulty_tier"] = "T5"
            data["issues"][1]["required_blocks"] = ["worktree_build", "fast-check", "pr_ci_gate"]
            _write_json(p, data)

            errs, _ = vdp.validate_gate_1(root, enrich=False)
            self.assertTrue(any("difficulty_tier 非法" in e for e in errs), errs)
            self.assertTrue(
                any("required_blocks" in e and "fast-check" in e for e in errs), errs
            )

            # --gate all 不带 --enrich 也必须拦截（CLI 端到端）
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_DIR / "validate_delivery_plan.py"),
                    "--gate",
                    "all",
                    "--project-root",
                    str(root),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            self.assertIn("difficulty_tier 非法", proc.stdout)
            self.assertIn("fast-check", proc.stdout)

    def test_gate1_accepts_schema_legal_values_without_enrich(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root)
            p = root / "docs" / "03-delivery-plan" / "issues-plan.json"
            data = json.loads(p.read_text(encoding="utf-8"))
            data["issues"][0]["difficulty_tier"] = "T3"
            data["issues"][0]["required_blocks"] = [
                "worktree_build",
                "strong_check",
                "independent_review",
                "confirmer_triage",
                "readonly_investigate",
                "pr_ci_gate",
            ]
            _write_json(p, data)
            errs, _ = vdp.validate_gate_1(root, enrich=False)
            self.assertEqual(errs, [])

    # ------------------------------------------------------------------
    # publish_issues.py：Gate 0 前置 + 结构化失败回执 + 幂等恢复
    # ------------------------------------------------------------------
    def test_publish_apply_runs_gate0_before_any_remote_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root, published=False, register_plan=False)
            # 看板登记了不存在的目录 → Gate 0 必须失败
            (root / "ASSETS.md").write_text(
                "# Assets\n\n"
                "| asset | summary | path |\n"
                "| --- | --- | --- |\n"
                "| ghost | Ghost asset | `docs/ghost/` |\n",
                encoding="utf-8",
            )
            calls: list[str] = []

            def fake_sync(proj: Path, issue: dict, body: str) -> tuple[str, str]:
                calls.append(issue["plan_key"])
                return "#900", "created"

            with mock.patch.object(pub, "_sync_github_issue", side_effect=fake_sync):
                code, res = pub.publish_plan(root, apply=True, platform_override="github")

            self.assertEqual(code, 1)
            self.assertEqual(res["status"], "gate_failed")
            self.assertEqual(calls, [], "Gate 0 未通过时不得产生任何外部副作用")
            self.assertEqual(res["created"], 0)
            self.assertEqual(res["updated"], 0)
            self.assertTrue(res["errors"])

    def test_publish_apply_returns_structured_receipt_instead_of_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root, published=False, register_plan=False)

            def boom(proj: Path, issue: dict, body: str) -> tuple[str, str]:
                raise FileNotFoundError(2, "No such file or directory: 'gh'")

            with mock.patch.object(pub, "_sync_github_issue", side_effect=boom):
                code, res = pub.publish_plan(root, apply=True, platform_override="github")

            self.assertEqual(code, 1)
            self.assertEqual(res["status"], "publish_interrupted")
            self.assertEqual(res["created"], 0)
            self.assertEqual(res["updated"], 0)
            self.assertEqual(res["failed_plan_key"], "CAT-01")
            self.assertIn("FileNotFoundError", res["errors"][0])

    def test_publish_main_emits_structured_json_without_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root, published=False, register_plan=False)
            (root / "ASSETS.md").unlink()
            argv = [
                "publish_issues.py",
                "--project-root",
                str(root),
                "--apply",
                "--platform",
                "github",
            ]
            buf = io.StringIO()
            with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(buf):
                code = pub.main()
            out = buf.getvalue()
            self.assertEqual(code, 1)
            self.assertNotIn("Traceback", out)
            payload = json.loads(out)
            self.assertEqual(payload["status"], "gate_failed")
            self.assertTrue(payload["errors"])

    def test_publish_apply_resumes_idempotently_after_interruption(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root, published=False, register_plan=False)
            remote_db: dict[str, str] = {}
            counter = {"n": 100}
            attempted: set[str] = set()

            def flaky_sync(proj: Path, issue: dict, body: str) -> tuple[str, str]:
                key = issue["plan_key"]
                if key in remote_db:
                    return remote_db[key], "updated"
                if key == "CAT-02" and key not in attempted:
                    attempted.add(key)
                    raise RuntimeError("gh issue create (CAT-02) 失败: transient network error")
                counter["n"] += 1
                ref = f"#{counter['n']}"
                remote_db[key] = ref
                return ref, "created"

            with mock.patch.object(pub, "_sync_github_issue", side_effect=flaky_sync):
                code1, res1 = pub.publish_plan(root, apply=True, platform_override="github")
                self.assertEqual(code1, 1)
                self.assertEqual(res1["status"], "publish_interrupted")
                self.assertEqual(res1["created"], 1)
                self.assertEqual(res1["updated"], 0)
                self.assertEqual(res1["failed_plan_key"], "CAT-02")

                # 崩溃安全：已建单的 external_issue_ref 必须已即时回写
                plan_path = root / "docs" / "03-delivery-plan" / "issues-plan.json"
                plan = json.loads(plan_path.read_text(encoding="utf-8"))
                self.assertIsNotNone(plan["issues"][0]["external_issue_ref"])

                # 幂等恢复：重跑不重复建单
                code2, res2 = pub.publish_plan(root, apply=True, platform_override="github")
                self.assertEqual(code2, 0)
                self.assertEqual(res2["created"], 1)
                self.assertEqual(res2["updated"], 1)
                self.assertEqual(len(remote_db), 2)

    def test_publish_dry_run_register_uses_unified_asset_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_valid_fixture(root, published=False, register_plan=False)
            code, res = pub.publish_plan(root, apply=False, register=True)
            self.assertEqual(code, 0)
            self.assertEqual(res["status"], "dry_run_ok")
            self.assertEqual(res["registered_asset"], "delivery-plan")
            board = (root / "ASSETS.md").read_text(encoding="utf-8")
            self.assertIn("delivery-plan", board)
            self.assertIn(EXPECTED_ASSET_SUMMARY, board)

    def test_asset_summary_constant_is_single_source_of_truth(self) -> None:
        self.assertEqual(pub.DELIVERY_PLAN_ASSET_SUMMARY, EXPECTED_ASSET_SUMMARY)

    def test_workflow_has_no_external_relative_tool_dependency(self) -> None:
        body = (
            Path(__file__).resolve().parents[1]
            / "tools"
            / "workflow-kit"
            / "delivery-planner.body.ts"
        ).read_text(encoding="utf-8")
        self.assertNotIn("../tools/", body, "工作流不得再直接调用套件外的相对路径脚本")
        self.assertNotIn("asset_board.py", body, "资产看板登记必须复用 publish_issues.py 的封装")

    def test_audit_r6_detects_relative_path_escaping_the_toolkit(self) -> None:
        import audit_workflow_design as awd

        toolkit_root = Path(__file__).resolve().parents[1]
        self.assertEqual(awd.check_r6_dependency_boundary(toolkit_root), [])

        with tempfile.TemporaryDirectory() as tmp:
            fake_root = Path(tmp)
            wf_dir = fake_root / "workflows"
            wf_dir.mkdir(parents=True, exist_ok=True)
            (wf_dir / "bad.dwf.ts").write_text(
                'const x = await world.run("python3", ["../tools/asset_board.py", "register"]);\n',
                encoding="utf-8",
            )
            errs = awd.check_r6_dependency_boundary(fake_root)
            self.assertEqual(len(errs), 1)
            self.assertIn("R6 依赖边界", errs[0])


if __name__ == "__main__":
    unittest.main()
