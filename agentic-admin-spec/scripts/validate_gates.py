#!/usr/bin/env python3
"""Deterministic Gate 0 ~ Gate 4, S4 TASK DAG & Readiness Stage 1 validator for agentic-admin-spec.

Zero external dependencies (Python 3.9+ stdlib only).
Usage:
    python3 scripts/validate_gates.py --gate all --dir modules/<module-id>
    python3 scripts/validate_gates.py --gate manifest --dir modules/<module-id>
    python3 scripts/validate_gates.py --gate readiness --dir modules/<module-id> --change-class B
    python3 scripts/validate_gates.py --gate readiness --dir modules/<module-id> --change-class B --program-baseline-version 2 --out modules/<module-id>/readiness-stage1.json
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from pathlib import Path
from typing import Any


CALCULATION_RULE_VERSION = "1.0"

REQUIRED_NEGATIVE_CASES = (
    "L0_formatOutOfBounds",
    "L1_crossFieldConflict",
    "L1_invalidState",
    "L2_concurrencyBreach",
)

REQUIRED_EXCEPTION_DIMENSIONS = {
    "PRECONDITION_STALE",
    "RESOURCE_EXHAUSTED",
    "EXTERNAL_TIMEOUT_UNKNOWN",
    "MIDWAY_REVERSAL",
}

REQUIRED_UI_STATES = (
    "ideal",
    "emptyFirstUse",
    "emptyNoMatch",
    "loading",
    "partialOverflow",
    "error",
    "conflict409",
)

STRICT_L2_SENSITIVITIES = {"MONEY", "STOCK", "UNIQUE_ID", "STATE"}
REQUIRED_DESIGN_COVERS = {"S1", "S2", "S3", "S4", "S5"}


def _non_empty_str(val: Any) -> bool:
    return isinstance(val, str) and len(val.strip()) > 0


def _load_json(path: Path) -> tuple[dict[str, Any] | None, list[str]]:
    if not path.exists():
        return None, [f"缺少必需文件: {path}"]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return None, [f"JSON 根节点必须为对象: {path}"]
        return data, []
    except json.JSONDecodeError as exc:
        return None, [f"JSON 解析失败 ({path}): {exc}"]


def validate_gate_0(data: dict[str, Any]) -> list[str]:
    """Gate 0: 阶段纯洁性 + 拓扑零环尺 + 内核定锚校验."""
    errors: list[str] = []

    for key in ("moduleId", "moduleName", "stage", "walkingSkeleton", "outOfScopeList", "entitiesDependencyGraph", "subScenarioRouting"):
        if key not in data:
            errors.append(f"[Gate 0] 缺少必填顶层字段: {key}")
    if errors:
        return errors

    if data.get("stage") not in {"L1-a", "L1-b", "L2", "L3"}:
        errors.append(f"[Gate 0] 非法演进阶段 stage: {data.get('stage')}")

    out_of_scope = data.get("outOfScopeList", [])
    if not isinstance(out_of_scope, list) or len(out_of_scope) == 0:
        errors.append("[Gate 0] 阶段纯洁性失败: outOfScopeList（本阶段明确不做清单）不能为空")

    graph = data.get("entitiesDependencyGraph", [])
    if not isinstance(graph, list) or len(graph) == 0:
        errors.append("[Gate 0] entitiesDependencyGraph 不能为空")
        return errors

    nodes = {item["entity"] for item in graph if isinstance(item, dict) and _non_empty_str(item.get("entity"))}
    in_degree: dict[str, int] = {n: 0 for n in nodes}
    adj: dict[str, list[str]] = {n: [] for n in nodes}
    zero_out_nodes: list[str] = []
    has_core_kernel = False

    for item in graph:
        ent = item.get("entity")
        deps = item.get("dependsOn", [])
        if not _non_empty_str(ent):
            errors.append("[Gate 0] entitiesDependencyGraph 中存在空实体名")
            continue
        if len(deps) == 0:
            zero_out_nodes.append(ent)
        if item.get("isCoreKernel") is True or item.get("closureLevel") == 1:
            if len(deps) > 0:
                errors.append(f"[Gate 0] 内核实体 '{ent}' 出度必须为 0，当前依赖: {deps}")
            else:
                has_core_kernel = True
        for dep in deps:
            if dep == ent:
                errors.append(f"[Gate 0] 检测到自环依赖: {ent} -> {ent}")
                continue
            if dep not in nodes:
                continue
            adj[ent].append(dep)
            in_degree[dep] += 1

    queue = deque([n for n, deg in in_degree.items() if deg == 0])
    visited = 0
    while queue:
        curr = queue.popleft()
        visited += 1
        for nxt in adj[curr]:
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                queue.append(nxt)

    if visited < len(nodes):
        cyclic = sorted([n for n, deg in in_degree.items() if deg > 0])
        errors.append(f"[Gate 0] 零环尺失败: 检测到循环依赖环，涉及实体: {cyclic}")

    if not zero_out_nodes or not has_core_kernel:
        errors.append("[Gate 0] 内核定锚失败: 必须存在至少 1 个出度为 0 且标记为闭包 1 / isCoreKernel 的核心事实源对象")

    return errors


def validate_gate_1a(data: dict[str, Any]) -> list[str]:
    """Gate 1A: SIP 对象校验 + 三端校验归属尺 + 四类反例尺 + ABAC 行级隔离."""
    errors: list[str] = []
    for key in ("moduleId", "objects", "nomMatrix", "rbacAbacMatrix", "objectMaps"):
        if key not in data:
            errors.append(f"[Gate 1A] 缺少必填顶层字段: {key}")
    if errors:
        return errors

    for obj in data.get("objects", []):
        sip = obj.get("sipCheck", {})
        if obj.get("isFirstClass") is True:
            if not (sip.get("structure") and sip.get("instances") and sip.get("purpose")):
                errors.append(f"[Gate 1A] 一等对象 '{obj.get('name')}' 未全部通过 SIP 三准则")

    for obj_map in data.get("objectMaps", []):
        obj_name = obj_map.get("object", "<unknown>")
        for field in obj_map.get("fields", []):
            fname = field.get("name", "<unknown>")
            sens = field.get("sensitivity", "NORMAL")
            val = field.get("validation", {})
            if sens in STRICT_L2_SENSITIVITIES and not _non_empty_str(val.get("L2_db_constraint")):
                errors.append(
                    f"[Gate 1A] 三端归属尺失败: {obj_name}.{fname} (sensitivity={sens}) 缺少 L2_db_constraint 数据库硬约束"
                )

    for entry in data.get("rbacAbacMatrix", []):
        label = f"{entry.get('role')}:{entry.get('object')}.{entry.get('action')}"
        if entry.get("actionType") == "READ_LIST" and not _non_empty_str(entry.get("rowScope")):
            errors.append(f"[Gate 1A] ABAC 行级隔离失败: 列表查询 {label} 必须显式声明 rowScope")
        if entry.get("actionType") == "WRITE":
            neg = entry.get("negativeCases") or {}
            missing = [k for k in REQUIRED_NEGATIVE_CASES if not _non_empty_str(neg.get(k))]
            if missing:
                errors.append(f"[Gate 1A] 四类反例尺失败: 写操作 {label} 缺少反例 {missing}")

    return errors


def validate_gate_1b(
    data: dict[str, Any],
    orca_data: dict[str, Any] | None = None,
    require_questions_closed: bool = False,
) -> tuple[list[str], list[dict[str, Any]]]:
    """Gate 1B: 漂移反证尺 + 专属命令尺 + 四维异常切片 + 口径一致性 + 未决 Question 检查."""
    errors: list[str] = []
    open_questions: list[dict[str, Any]] = []

    for key in ("moduleId", "exampleMapping", "states", "commandsAndSaga", "exceptionSlices"):
        if key not in data:
            errors.append(f"[Gate 1B] 缺少必填顶层字段: {key}")
    if errors:
        return errors, open_questions

    for card in data.get("exampleMapping", []):
        for q in card.get("questions", []):
            if q.get("status") == "OPEN":
                open_questions.append({"cta": card.get("cta"), **q})

    if require_questions_closed and open_questions:
        errors.append(
            f"[Gate 1B] 零未决问题尺失败: 仍有 {len(open_questions)} 个未关闭的 Question，严禁进入融合或签发 Readiness"
        )

    known_objects = (
        {o["name"] for o in orca_data.get("objects", []) if _non_empty_str(o.get("name"))}
        if orca_data
        else set()
    )

    commands = {c["command"]: c for c in data.get("commandsAndSaga", []) if _non_empty_str(c.get("command"))}
    for cmd_name, cmd in commands.items():
        if known_objects and cmd.get("targetObject") not in known_objects:
            errors.append(
                f"[Gate 1B] 口径漂移: Command '{cmd_name}' 引用了未在 01A 定义的对象 '{cmd.get('targetObject')}'"
            )

    for st in data.get("states", []):
        st_label = f"{st.get('object')}.{st.get('fieldName')}={st.get('stateValue')}"
        if known_objects and st.get("object") not in known_objects:
            errors.append(f"[Gate 1B] 口径漂移: 状态 '{st_label}' 引用了未在 01A 定义的对象 '{st.get('object')}'")
        kind = st.get("stateKind")
        if kind == "STORED":
            setters = st.get("setByCommands") or []
            if len(setters) == 0:
                errors.append(f"[Gate 1B] 专属命令尺失败: 持久化状态 '{st_label}' 未绑定任何专属写入 Command")
            else:
                unknown_cmds = [c for c in setters if c not in commands]
                if unknown_cmds:
                    errors.append(f"[Gate 1B] 状态 '{st_label}' 绑定了未定义的 Command: {unknown_cmds}")
        elif kind == "DERIVED":
            if not _non_empty_str(st.get("derivedFormula")):
                errors.append(f"[Gate 1B] 漂移反证尺失败: 派生状态 '{st_label}' 必须给出 derivedFormula 计算公式")

    slices_by_cmd: dict[str, set[str]] = {}
    for sl in data.get("exceptionSlices", []):
        c = sl.get("command")
        d = sl.get("dimension")
        if c and d:
            slices_by_cmd.setdefault(c, set()).add(d)

    for cmd_name, cmd in commands.items():
        if cmd.get("isHighRisk") is True:
            covered = slices_by_cmd.get(cmd_name, set())
            missing = sorted(REQUIRED_EXCEPTION_DIMENSIONS - covered)
            if missing:
                errors.append(
                    f"[Gate 1B] 异常四维穷举尺失败: 高敏命令 '{cmd_name}' 缺少故障切片 {missing}"
                )

    return errors, open_questions


def validate_gate_1c(data: dict[str, Any], orca_data: dict[str, Any] | None = None) -> list[str]:
    """Gate 1C: 全局导航铁律 + 容器定量路由尺 + 五态一冲突填表尺 + 负向禁令."""
    errors: list[str] = []
    for key in ("moduleId", "navigationTree", "actionClusters", "pages"):
        if key not in data:
            errors.append(f"[Gate 1C] 缺少必填顶层字段: {key}")
    if errors:
        return errors

    first_class_objects = (
        {
            o["name"]
            for o in orca_data.get("objects", [])
            if o.get("isFirstClass") is True and _non_empty_str(o.get("name"))
        }
        if orca_data
        else set()
    )

    if first_class_objects:
        for nav in data.get("navigationTree", []):
            bound = nav.get("boundObject")
            if bound not in first_class_objects:
                errors.append(
                    f"[Gate 1C] 全局导航铁律失败: 一级菜单 '{nav.get('menuLabel')}' 绑定了非一等对象 '{bound}'"
                )

    for act in data.get("actionClusters", []):
        name = f"{act.get('targetObject')}.{act.get('action')}"
        container = act.get("container")
        field_count = act.get("fieldCount", 0)
        is_destructive = act.get("isDestructive") is True
        has_rich = act.get("hasRichMediaOrSubtable") is True

        if is_destructive and container == "INLINE_OR_POPOVER":
            errors.append(f"[Gate 1C] 容器合规尺失败: 高危破坏性操作 '{name}' 禁止使用 INLINE_OR_POPOVER，必须使用 MODAL")
        if (field_count >= 6 or has_rich) and container != "FLAT_VIEW":
            errors.append(
                f"[Gate 1C] 容器合规尺失败: 重度录入操作 '{name}' (fields={field_count}, rich={has_rich}) 必须路由至 FLAT_VIEW"
            )

    for page in data.get("pages", []):
        pid = page.get("pageId", "<unknown>")
        if page.get("usesMultiTabForm") is True:
            errors.append(f"[Gate 1C] 负向禁令失败: 页面 '{pid}' 禁止在重度表单中使用多 Tab")
        if page.get("usesCardForDenseTable") is True:
            errors.append(f"[Gate 1C] 负向禁令失败: 页面 '{pid}' 禁止用 Card 堆砌高密度结构化列表")
        states = page.get("uiStates") or {}
        missing_states = [s for s in REQUIRED_UI_STATES if not _non_empty_str(states.get(s))]
        if missing_states:
            errors.append(f"[Gate 1C] 五态一冲突填表尺失败: 页面 '{pid}' 缺少界面状态定义 {missing_states}")

    return errors


def validate_gate_3(data: dict[str, Any]) -> list[str]:
    """Gate 3: 16 条完备性审计报告结构与结论一致性校验."""
    errors: list[str] = []
    for key in ("moduleId", "iteration", "overallStatus", "checklistResults", "reworkTargets"):
        if key not in data:
            errors.append(f"[Gate 3] 缺少必填顶层字段: {key}")
    if errors:
        return errors

    results = data.get("checklistResults", [])
    item_nums = [r.get("itemNumber") for r in results if isinstance(r, dict)]
    if sorted(item_nums) != list(range(1, 17)):
        errors.append(f"[Gate 3] checklistResults 必须完整且唯一覆盖 1..16 条审计项，当前: {sorted(item_nums)}")

    failed_items = [r.get("itemNumber") for r in results if r.get("status") != "PASS"]
    overall = data.get("overallStatus")
    if failed_items and overall != "FAIL":
        errors.append(f"[Gate 3] 审计结论矛盾: 存在未通过项 {failed_items}，但 overallStatus 为 '{overall}'")
    if not failed_items and overall != "PASS":
        errors.append(f"[Gate 3] 审计结论矛盾: 16 项全部 PASS，但 overallStatus 为 '{overall}'")
    if overall == "FAIL" and len(data.get("reworkTargets", [])) == 0:
        errors.append("[Gate 3] overallStatus 为 FAIL 时，reworkTargets 不能为空")

    return errors


def validate_gate_4(module_dir: Path) -> list[str]:
    """Gate 4: 六态可测 Seed Data 完备性与原型白名单净度校验."""
    errors: list[str] = []
    seed_path = module_dir / "prototype" / "seed-data.json"
    seed_data, load_errs = _load_json(seed_path)
    if load_errs:
        return [f"[Gate 4] {e}" for e in load_errs]
    assert seed_data is not None

    samples = seed_data.get("samples", {})
    for required_sample in ("normal", "overflow", "derivedState", "maskedPii"):
        bucket = samples.get(required_sample)
        if not isinstance(bucket, list) or len(bucket) == 0:
            errors.append(f"[Gate 4] 边界种子数据不全: seed-data.json 缺少 '{required_sample}' 类别样本")

    proto_dir = module_dir / "prototype"
    code_files = [
        p for p in proto_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in {".html", ".tsx", ".jsx", ".vue", ".ts", ".js"}
    ]
    if not code_files:
        errors.append(f"[Gate 4] 原型目录 {proto_dir} 中未找到可执行原型源码文件")
        return errors

    combined_source = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in code_files)
    for marker in ("409", "emptyFirstUse", "emptyNoMatch", "loading"):
        if marker not in combined_source:
            errors.append(f"[Gate 4] 六态可点击尺失败: 原型代码中未检测到调试浮窗状态标识 '{marker}'")

    return errors


def validate_design_manifest(data: dict[str, Any]) -> list[str]:
    """Manifest Gate: Design Manifest 交接契约 + S4 TASK DAG 无环与 write_paths 校验."""
    errors: list[str] = []
    required_keys = (
        "schema_version",
        "workflow_version",
        "req_id",
        "module_id",
        "change_class",
        "program_manifest",
        "req_path",
        "req_status",
        "covers",
        "contract_refs",
        "task_index",
        "tasks",
        "review",
        "status",
    )
    for key in required_keys:
        if key not in data:
            errors.append(f"[Manifest] 缺少必填顶层字段: {key}")
    if errors:
        return errors

    if data.get("change_class") not in {"B", "C"}:
        errors.append(f"[Manifest] Design Manifest 仅适用于 Class B/C，当前: {data.get('change_class')}")
    if data.get("req_status") != "locked":
        errors.append(f"[Manifest] 需求未锁定: req_status 必须为 'locked'，当前: {data.get('req_status')}")

    covers = set(data.get("covers") or [])
    missing_covers = sorted(REQUIRED_DESIGN_COVERS - covers)
    if missing_covers:
        errors.append(f"[Manifest] 关注点覆盖不全: 缺少 {missing_covers}")

    review = data.get("review") or {}
    for flag in ("spec_consistency", "task_executability", "audit_16_points"):
        if review.get(flag) != "passed":
            errors.append(f"[Manifest] 独立审查未通过: review.{flag} = {review.get(flag)}")
    if not _non_empty_str(review.get("reviewer_assignment")):
        errors.append("[Manifest] 缺少独立审查者标识: review.reviewer_assignment 不能为空")

    # S4 TASK DAG validation
    tasks = data.get("tasks") or []
    if not isinstance(tasks, list) or len(tasks) == 0:
        errors.append("[Manifest] S4 TASK DAG 不能为空")
        return errors

    task_ids: set[str] = set()
    for t in tasks:
        tid = t.get("id")
        if not _non_empty_str(tid):
            errors.append("[Manifest] 存在空 TASK id")
            continue
        if tid in task_ids:
            errors.append(f"[Manifest] 重复的 TASK id: {tid}")
        task_ids.add(tid)
        if not _non_empty_str(t.get("role")):
            errors.append(f"[Manifest] TASK '{tid}' 缺少 role")
        if not _non_empty_str(t.get("check_profile")):
            errors.append(f"[Manifest] TASK '{tid}' 缺少 check_profile")
        wpaths = t.get("write_paths") or []
        if not isinstance(wpaths, list) or len(wpaths) == 0 or not all(_non_empty_str(p) for p in wpaths):
            errors.append(f"[Manifest] TASK '{tid}' 缺少有效的 write_paths（供多 REQ 并发防冲突检查）")

    in_degree: dict[str, int] = {tid: 0 for tid in task_ids}
    adj: dict[str, list[str]] = {tid: [] for tid in task_ids}
    for t in tasks:
        tid = t.get("id")
        if tid not in task_ids:
            continue
        for dep in t.get("depends_on") or []:
            if dep not in task_ids:
                errors.append(f"[Manifest] TASK '{tid}' 依赖了不存在的任务 '{dep}'")
                continue
            adj[dep].append(tid)
            in_degree[tid] += 1

    queue = deque([tid for tid, deg in in_degree.items() if deg == 0])
    visited = 0
    while queue:
        curr = queue.popleft()
        visited += 1
        for nxt in adj[curr]:
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                queue.append(nxt)

    if visited < len(task_ids):
        cyclic = sorted([tid for tid, deg in in_degree.items() if deg > 0])
        errors.append(f"[Manifest] S4 TASK DAG 零环校验失败: 检测到任务循环依赖 {cyclic}")

    return errors


def validate_change_brief(data: dict[str, Any]) -> list[str]:
    """Class A Change Brief 校验."""
    errors: list[str] = []
    for key in ("schema_version", "workflow_version", "id", "change_class", "goal", "write_paths", "classification_review", "program_manifest", "status"):
        if key not in data:
            errors.append(f"[ChangeBrief] 缺少必填字段: {key}")
    if errors:
        return errors

    if data.get("change_class") != "A":
        errors.append(f"[ChangeBrief] change_class 必须为 'A'，当前: {data.get('change_class')}")
    if not (isinstance(data.get("write_paths"), list) and len(data["write_paths"]) > 0):
        errors.append("[ChangeBrief] write_paths 不能为空")
    cr = data.get("classification_review") or {}
    if cr.get("status") != "confirmed" or not _non_empty_str(cr.get("reviewer_assignment")):
        errors.append("[ChangeBrief] 必须经独立 Reviewer 确认分级 (classification_review.status='confirmed' 且含 reviewer_assignment)")
    return errors


def validate_dcr(data: dict[str, Any]) -> list[str]:
    """DCR (Design Change Request) 跨工作流回退契约校验."""
    errors: list[str] = []
    for key in ("schema_version", "workflow_version", "id", "target", "source_workflow", "source_stage", "finding", "evidence", "current_manifest_version", "impacted_req_ids", "expected_outcome", "status"):
        if key not in data:
            errors.append(f"[DCR] 缺少必填字段: {key}")
    if errors:
        return errors

    target = data.get("target")
    if target not in {"requirement", "program"}:
        errors.append(f"[DCR] 非法 target: {target}")
    if target == "program" and not _non_empty_str(data.get("program_scenario")):
        errors.append("[DCR] target='program' 时必须指定 program_scenario")
    if not (isinstance(data.get("impacted_req_ids"), list) and len(data["impacted_req_ids"]) > 0):
        errors.append("[DCR] impacted_req_ids 不能为空")
    return errors


def compute_readiness_stage1(
    module_dir: Path,
    change_class: str = "B",
    expected_program_baseline: str | None = None,
) -> dict[str, Any]:
    """Readiness 阶段一：纯确定性计算（零模型参与），派生 ready / not_ready / blocked / stale 与精确缺口."""
    blockers: list[str] = []
    covered_concerns: list[dict[str, Any]] = []
    stale = False

    if change_class == "A":
        cb_path = module_dir / "change-brief.json"
        cb, errs = _load_json(cb_path)
        if errs:
            blockers.extend(errs)
        else:
            assert cb is not None
            blockers.extend(validate_change_brief(cb))
            pm = cb.get("program_manifest") or {}
            if expected_program_baseline and pm.get("baseline_version") != expected_program_baseline:
                stale = True
                blockers.append(
                    f"[Readiness] 基线漂移 (stale): Change Brief 引用 Program 基线 {pm.get('baseline_version')} != 当前基线 {expected_program_baseline}"
                )
            if not blockers:
                covered_concerns = [
                    {"concern": "S1", "evidence_paths": [str(cb_path)]},
                    {"concern": "S3", "evidence_paths": [str(cb_path)]},
                ]
    else:
        orca_data: dict[str, Any] | None = None

        scope_path = module_dir / "00-scope.json"
        scope, errs = _load_json(scope_path)
        blockers.extend(errs if errs else validate_gate_0(scope))  # type: ignore[arg-type]

        orca_path = module_dir / "01A-orca.json"
        orca, errs = _load_json(orca_path)
        if errs:
            blockers.extend(errs)
        else:
            orca_data = orca
            blockers.extend(validate_gate_1a(orca))  # type: ignore[arg-type]

        flow_path = module_dir / "01B-flow.json"
        flow, errs = _load_json(flow_path)
        if errs:
            blockers.extend(errs)
        else:
            f_errs, _ = validate_gate_1b(flow, orca_data=orca_data, require_questions_closed=True)  # type: ignore[arg-type]
            blockers.extend(f_errs)

        ux_path = module_dir / "01C-ux.json"
        ux, errs = _load_json(ux_path)
        blockers.extend(errs if errs else validate_gate_1c(ux, orca_data=orca_data))  # type: ignore[arg-type]

        audit_path = module_dir / "audit-report.json"
        audit, errs = _load_json(audit_path)
        if errs:
            blockers.extend(errs)
        else:
            assert audit is not None
            blockers.extend(validate_gate_3(audit))
            if audit.get("overallStatus") != "PASS":
                blockers.append("[Readiness] 16 条完备性审计尚未 PASS")

        dm_path = module_dir / "design-manifest.json"
        dm, errs = _load_json(dm_path)
        if errs:
            blockers.extend(errs)
        else:
            assert dm is not None
            blockers.extend(validate_design_manifest(dm))
            pm = dm.get("program_manifest") or {}
            if expected_program_baseline and pm.get("baseline_version") != expected_program_baseline:
                stale = True
                blockers.append(
                    f"[Readiness] 基线漂移 (stale): Design Manifest 引用 Program 基线 {pm.get('baseline_version')} != 当前基线 {expected_program_baseline}"
                )

        if not blockers:
            covered_concerns = [
                {"concern": "S1", "evidence_paths": [str(scope_path)]},
                {"concern": "S2", "evidence_paths": [str(orca_path), str(flow_path), str(ux_path)]},
                {"concern": "S3", "evidence_paths": [str(orca_path), str(flow_path)]},
                {"concern": "S4", "evidence_paths": [str(dm_path)]},
                {"concern": "S5", "evidence_paths": [str(audit_path), str(dm_path)]},
            ]

    if stale:
        status = "stale"
    elif blockers:
        status = "not_ready"
    else:
        status = "ready"

    return {
        "status": status,
        "change_class": change_class,
        "calculation_rule_version": CALCULATION_RULE_VERSION,
        "blockers": blockers,
        "covered_concerns": covered_concerns,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate agentic-admin-spec stage gates & Readiness Stage 1.")
    parser.add_argument(
        "--gate",
        required=True,
        choices=["0", "1A", "1B", "1C", "3", "4", "manifest", "dcr", "readiness", "all"],
        help="要校验的门禁编号（或 manifest / dcr / readiness / all）",
    )
    parser.add_argument("--dir", required=True, help="模块产物目录路径，如 modules/03A-L1a-catalog")
    parser.add_argument(
        "--require-questions-closed",
        action="store_true",
        help="启用零未决问题尺（融合或 Readiness 前必开）",
    )
    parser.add_argument("--change-class", choices=["A", "B", "C"], default="B", help="Readiness 校验使用的变更分级")
    parser.add_argument("--program-baseline-version", default=None, help="当前上游 Program Manifest 基线版本（用于检测 stale 漂移）")
    parser.add_argument("--dcr-file", default=None, help="指定 DCR JSON 路径（默认 <dir>/dcr.json）")
    parser.add_argument("--out", default=None, help="将 Readiness 阶段一计算结果写入指定 JSON 文件")
    args = parser.parse_args()

    module_dir = Path(args.dir)

    if args.gate == "readiness":
        result = compute_readiness_stage1(
            module_dir,
            change_class=args.change_class,
            expected_program_baseline=args.program_baseline_version,
        )
        if args.out:
            Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["status"] == "ready" else 1

    if args.gate == "dcr":
        dcr_path = Path(args.dcr_file) if args.dcr_file else module_dir / "dcr.json"
        data, errs = _load_json(dcr_path)
        all_errors = errs if errs else validate_dcr(data)  # type: ignore[arg-type]
        if all_errors:
            print(f"GATE CHECK FAILED ({len(all_errors)} errors):")
            for err in all_errors:
                print(f"  - {err}")
            return 1
        print(f"GATE CHECK PASSED: gates=dcr file={dcr_path}")
        return 0

    gates_to_run = ["0", "1A", "1B", "1C", "3", "manifest", "4"] if args.gate == "all" else [args.gate]

    all_errors: list[str] = []
    orca_cache: dict[str, Any] | None = None
    orca_path = module_dir / "01A-orca.json"
    if orca_path.exists():
        orca_cache, _ = _load_json(orca_path)

    for g in gates_to_run:
        if g == "0":
            data, errs = _load_json(module_dir / "00-scope.json")
            all_errors.extend(errs if errs else validate_gate_0(data))  # type: ignore[arg-type]
        elif g == "1A":
            data, errs = _load_json(module_dir / "01A-orca.json")
            if errs:
                all_errors.extend(errs)
            else:
                orca_cache = data
                all_errors.extend(validate_gate_1a(data))  # type: ignore[arg-type]
        elif g == "1B":
            data, errs = _load_json(module_dir / "01B-flow.json")
            if errs:
                all_errors.extend(errs)
            else:
                g_errs, open_qs = validate_gate_1b(
                    data,  # type: ignore[arg-type]
                    orca_data=orca_cache,
                    require_questions_closed=args.require_questions_closed,
                )
                all_errors.extend(g_errs)
                if open_qs and not args.require_questions_closed:
                    print(f"[INFO] 检测到 {len(open_qs)} 个待人工确认的 OPEN Question（需通过 Escalation 或主对话澄清）")
        elif g == "1C":
            data, errs = _load_json(module_dir / "01C-ux.json")
            all_errors.extend(errs if errs else validate_gate_1c(data, orca_data=orca_cache))  # type: ignore[arg-type]
        elif g == "3":
            data, errs = _load_json(module_dir / "audit-report.json")
            all_errors.extend(errs if errs else validate_gate_3(data))  # type: ignore[arg-type]
        elif g == "manifest":
            data, errs = _load_json(module_dir / "design-manifest.json")
            all_errors.extend(errs if errs else validate_design_manifest(data))  # type: ignore[arg-type]
        elif g == "4":
            all_errors.extend(validate_gate_4(module_dir))

    if all_errors:
        print(f"GATE CHECK FAILED ({len(all_errors)} errors):")
        for err in all_errors:
            print(f"  - {err}")
        return 1

    print(f"GATE CHECK PASSED: gates={','.join(gates_to_run)} dir={module_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
