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

from json_schema import validate_instance


ROOT = Path(__file__).resolve().parents[1]
SCHEMAS_DIR = ROOT / "schemas"
CALCULATION_RULE_VERSION = "2.0"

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

REQUIRED_HARNESS_STATES = (
    "ideal",
    "emptyFirstUse",
    "emptyNoMatch",
    "loading",
    "error",
    "conflict409",
)

STRICT_L2_SENSITIVITIES = {"MONEY", "STOCK", "UNIQUE_ID", "STATE"}
REQUIRED_DESIGN_COVERS = {"S1", "S2", "S3", "S4", "S5"}
SCHEMA_FILES = {
    "0": "00-scope.schema.json",
    "1A": "01A-orca.schema.json",
    "1B": "01B-flow.schema.json",
    "1C": "01C-ux.schema.json",
    "3": "audit-report.schema.json",
    "manifest": "design-manifest.schema.json",
    "change-brief": "change-brief.schema.json",
    "dcr": "dcr.schema.json",
    "task-dag": "task-dag.schema.json",
}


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


def _schema_errors(data: dict[str, Any], schema_key: str) -> list[str]:
    schema_path = SCHEMAS_DIR / SCHEMA_FILES[schema_key]
    try:
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"[Schema] 无法加载 {schema_path}: {exc}"]
    return [f"[Schema:{schema_key}] {error}" for error in validate_instance(data, schema)]


def _enabled_routes(scope: dict[str, Any]) -> set[str]:
    routes: set[str] = set()
    for scenario in scope.get("subScenarioRouting", []):
        for route in scenario.get("routes", []):
            if route in {"01A", "01B", "01C"}:
                routes.add(route)
    return routes


def validate_gate_0(data: dict[str, Any]) -> list[str]:
    """Gate 0: 阶段纯洁性 + 拓扑零环尺 + 内核定锚校验."""
    errors: list[str] = _schema_errors(data, "0")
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
    core_candidates: list[str] = []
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
                core_candidates.append(ent)
        for dep in deps:
            if dep == ent:
                errors.append(f"[Gate 0] 检测到自环依赖: {ent} -> {ent}")
                continue
            if dep not in nodes:
                errors.append(f"[Gate 0] 未知依赖: 实体 '{ent}' 依赖了未定义的实体 '{dep}'")
                continue
            adj[ent].append(dep)
            in_degree[dep] += 1

    original_in_degree = in_degree.copy()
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
    elif core_candidates:
        max_in_degree = max(original_in_degree.values()) if original_in_degree else 0
        if not any(original_in_degree[candidate] == max_in_degree for candidate in core_candidates):
            errors.append(
                f"[Gate 0] 内核定锚失败: 核心事实源必须是入度最高的对象之一，当前核心候选 {core_candidates}，最大入度 {max_in_degree}"
            )

    routes = _enabled_routes(data)
    if not routes:
        errors.append("[Gate 0] 路由失败: subScenarioRouting 至少启用一个分线")
    if routes & {"01B", "01C"} and "01A" not in routes:
        errors.append("[Gate 0] 因果顺序失败: 启用 01B/01C 时必须同时启用 01A 以锁定对象词表")

    return errors


def validate_gate_1a(data: dict[str, Any]) -> list[str]:
    """Gate 1A: SIP 对象校验 + 三端校验归属尺 + 四类反例尺 + ABAC 行级隔离."""
    errors: list[str] = _schema_errors(data, "1A")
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
) -> tuple[list[str], list[dict[str, Any]]]:
    """Gate 1B: 漂移反证尺 + 专属命令尺 + 四维异常切片 + 口径一致性检查."""
    errors: list[str] = _schema_errors(data, "1B")
    open_questions: list[dict[str, Any]] = []
    if errors:
        return errors, open_questions

    for card in data.get("exampleMapping", []):
        for q in card.get("questions", []):
            if q.get("status") == "OPEN":
                open_questions.append({"cta": card.get("cta"), **q})
                errors.append(
                    f"[Gate 1B] 未决口径失败: CTA '{card.get('cta')}' 的 Question '{q.get('id')}' 仍为 OPEN；必须采用保守默认策略写入 resolution 并置为 RESOLVED"
                )
            elif q.get("status") == "RESOLVED" and not _non_empty_str(q.get("resolution")):
                errors.append(
                    f"[Gate 1B] 口径留痕失败: CTA '{card.get('cta')}' 的 Question '{q.get('id')}' 已置 RESOLVED，但 resolution 为空"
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
    errors: list[str] = _schema_errors(data, "1C")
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
    errors: list[str] = _schema_errors(data, "3")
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
    for marker in REQUIRED_HARNESS_STATES:
        if marker not in combined_source:
            errors.append(f"[Gate 4] 六态可点击尺失败: 原型代码中未检测到调试浮窗状态标识 '{marker}'")

    return errors


def validate_task_dag(data: dict[str, Any]) -> list[str]:
    """S4 TASK DAG：结构、写范围、依赖存在性与零环校验。"""
    errors: list[str] = _schema_errors(data, "task-dag")
    if errors:
        return errors

    tasks = data.get("tasks") or []
    task_ids: set[str] = set()
    for task in tasks:
        task_id = task.get("id")
        if not _non_empty_str(task_id):
            errors.append("[TASK DAG] 存在空 TASK id")
            continue
        if task_id in task_ids:
            errors.append(f"[TASK DAG] 重复的 TASK id: {task_id}")
        task_ids.add(task_id)
        if not _non_empty_str(task.get("role")):
            errors.append(f"[TASK DAG] TASK '{task_id}' 缺少 role")
        if not _non_empty_str(task.get("check_profile")):
            errors.append(f"[TASK DAG] TASK '{task_id}' 缺少 check_profile")
        write_paths = task.get("write_paths") or []
        if not isinstance(write_paths, list) or len(write_paths) == 0 or not all(_non_empty_str(path) for path in write_paths):
            errors.append(f"[TASK DAG] TASK '{task_id}' 缺少有效的 write_paths")

    in_degree: dict[str, int] = {task_id: 0 for task_id in task_ids}
    adj: dict[str, list[str]] = {task_id: [] for task_id in task_ids}
    for task in tasks:
        task_id = task.get("id")
        if task_id not in task_ids:
            continue
        for dependency in task.get("depends_on") or []:
            if dependency not in task_ids:
                errors.append(f"[TASK DAG] TASK '{task_id}' 依赖了不存在的任务 '{dependency}'")
                continue
            adj[dependency].append(task_id)
            in_degree[task_id] += 1

    queue = deque([task_id for task_id, degree in in_degree.items() if degree == 0])
    visited = 0
    while queue:
        current = queue.popleft()
        visited += 1
        for next_task in adj[current]:
            in_degree[next_task] -= 1
            if in_degree[next_task] == 0:
                queue.append(next_task)

    if visited < len(task_ids):
        cyclic = sorted([task_id for task_id, degree in in_degree.items() if degree > 0])
        errors.append(f"[TASK DAG] S4 TASK DAG 零环校验失败: 检测到任务循环依赖 {cyclic}")

    return errors


def validate_design_manifest(data: dict[str, Any]) -> list[str]:
    """旧版 Design Manifest 兼容校验；新工作流不再产出该文件。"""
    errors: list[str] = _schema_errors(data, "manifest")
    if errors:
        return errors

    if data.get("change_class") not in {"B", "C"}:
        errors.append(f"[Manifest] Design Manifest 仅适用于 Class B/C，当前: {data.get('change_class')}")
    if data.get("scope_status") != "locked":
        errors.append("[Manifest] 模块范围未锁定: scope_status 必须为 'locked'")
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

    errors.extend(validate_task_dag({"tasks": data.get("tasks", [])}))
    return errors


def validate_change_brief(data: dict[str, Any]) -> list[str]:
    """Class A Change Brief 校验。"""
    errors: list[str] = _schema_errors(data, "change-brief")
    if errors:
        return errors

    if data.get("change_class") != "A":
        errors.append(f"[ChangeBrief] change_class 必须为 'A'，当前: {data.get('change_class')}")
    if not (isinstance(data.get("write_paths"), list) and len(data["write_paths"]) > 0):
        errors.append("[ChangeBrief] write_paths 不能为空")
    review = data.get("classification_review") or {}
    if review.get("status") != "confirmed" or not _non_empty_str(review.get("reviewer_assignment")):
        errors.append("[ChangeBrief] 必须经独立 Reviewer 确认分级 (classification_review.status='confirmed' 且含 reviewer_assignment)")
    return errors


def validate_dcr(
    data: dict[str, Any],
    expected_target: str | None = None,
    expected_module_id: str | None = None,
) -> list[str]:
    """DCR (Design Change Request) 跨工作流回退契约校验."""
    errors: list[str] = _schema_errors(data, "dcr")
    if errors:
        return errors

    target = data.get("target")
    if target not in {"module", "program"}:
        errors.append(f"[DCR] 非法 target: {target}")
    if expected_target and target != expected_target:
        errors.append(f"[DCR] target 必须为 {expected_target!r}，当前为 {target!r}")
    if target == "program" and not _non_empty_str(data.get("program_scenario")):
        errors.append("[DCR] target='program' 时必须指定 program_scenario")
    impacted = data.get("impacted_module_ids") or []
    if not (isinstance(impacted, list) and len(impacted) > 0):
        errors.append("[DCR] impacted_module_ids 不能为空")
    if expected_module_id and expected_module_id not in impacted:
        errors.append(f"[DCR] impacted_module_ids 必须包含当前模块 {expected_module_id!r}")
    return errors


def _project_root_for_module(module_dir: Path) -> Path:
    return module_dir.parent.parent if module_dir.parent.name == "modules" else module_dir


def _validate_spec(module_dir: Path) -> list[str]:
    spec_path = module_dir / "SPEC.md"
    if not spec_path.is_file():
        return [f"[Readiness] 缺少 SPEC.md: {spec_path}"]
    text = spec_path.read_text(encoding="utf-8", errors="ignore").strip()
    if not text:
        return ["[Readiness] SPEC.md 为空"]
    if "TASK DAG" not in text:
        return ["[Readiness] SPEC.md 缺少 TASK DAG 章节"]
    return []


def _validate_review(module_dir: Path) -> list[str]:
    review_path = module_dir / "REVIEW.md"
    if not review_path.is_file():
        return [f"[Readiness] 缺少 REVIEW.md: {review_path}"]
    fields: dict[str, str] = {}
    for line in review_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            fields[key.strip()] = value.strip()
    errors: list[str] = []
    for key in ("reviewer_assignment", "fresh_final_reviewer_assignment"):
        if not fields.get(key):
            errors.append(f"[Readiness] REVIEW.md 缺少非空 {key}")
    if fields.get("status") != "PASS":
        errors.append("[Readiness] REVIEW.md  status 必须为 PASS")
    return errors


def _validate_asset_board(module_dir: Path, module_id: str) -> list[str]:
    project_root = _project_root_for_module(module_dir)
    board_path = project_root / "ASSETS.md"
    if not board_path.is_file():
        return [f"[Readiness] 缺少 ASSETS.md: {board_path}"]
    expected = f"modules/{module_id}".strip("/")
    registered: set[str] = set()
    for line in board_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if len(cells) != 3 or cells[0] in {"asset", ""} or set(cells[0]) <= {"-", ":"}:
            continue
        raw_path = cells[2].strip("`").replace("\\", "/").strip("/")
        while raw_path.startswith("./"):
            raw_path = raw_path[2:]
        registered.add(raw_path)
    if expected not in registered:
        return [f"[Readiness] ASSETS.md 未登记模块目录: {expected}"]
    return []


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
        brief_path = module_dir / "change-brief.json"
        brief, errors = _load_json(brief_path)
        blockers.extend(errors)
        if brief is not None:
            blockers.extend(validate_change_brief(brief))
            if brief.get("status") != "ready_for_implementation":
                blockers.append(
                    f"[Readiness] Change Brief 状态为 {brief.get('status')!r}；只有 ready_for_implementation 才能签发"
                )
            baseline = (brief.get("program_manifest") or {}).get("baseline_version")
            if expected_program_baseline and baseline != expected_program_baseline:
                stale = True
                blockers.append(
                    f"[Readiness] 基线漂移 (stale): Change Brief 引用 Program 基线 {baseline} != 当前基线 {expected_program_baseline}"
                )
            if not blockers:
                covered_concerns = [
                    {"concern": "S1", "evidence_paths": [str(brief_path)]},
                    {"concern": "S3", "evidence_paths": [str(brief_path)]},
                ]
    else:
        scope_path = module_dir / "00-scope.json"
        scope, errors = _load_json(scope_path)
        blockers.extend(errors)
        routes: set[str] = set()
        if scope is not None:
            blockers.extend(validate_gate_0(scope))
            routes = _enabled_routes(scope)
            baseline = scope.get("programBaselineVersion")
            if expected_program_baseline and baseline != expected_program_baseline:
                stale = True
                blockers.append(
                    f"[Readiness] 基线漂移 (stale): 00-scope.json 引用 Program 基线 {baseline} != 当前基线 {expected_program_baseline}"
                )

        orca_data: dict[str, Any] | None = None
        contract_paths: dict[str, Path] = {}
        if "01A" in routes:
            orca_path = module_dir / "01A-orca.json"
            contract_paths["01A"] = orca_path
            orca, errors = _load_json(orca_path)
            blockers.extend(errors)
            if orca is not None:
                orca_data = orca
                blockers.extend(validate_gate_1a(orca))

        if "01B" in routes:
            flow_path = module_dir / "01B-flow.json"
            contract_paths["01B"] = flow_path
            flow, errors = _load_json(flow_path)
            blockers.extend(errors)
            if flow is not None:
                flow_errors, _ = validate_gate_1b(flow, orca_data=orca_data)
                blockers.extend(flow_errors)

        if "01C" in routes:
            ux_path = module_dir / "01C-ux.json"
            contract_paths["01C"] = ux_path
            ux, errors = _load_json(ux_path)
            blockers.extend(errors)
            if ux is not None:
                blockers.extend(validate_gate_1c(ux, orca_data=orca_data))

        audit_path = module_dir / "audit-report.json"
        audit, errors = _load_json(audit_path)
        blockers.extend(errors)
        if audit is not None:
            blockers.extend(validate_gate_3(audit))
            if audit.get("overallStatus") != "PASS":
                blockers.append("[Readiness] 16 条完备性审计尚未 PASS")

        spec_path = module_dir / "SPEC.md"
        review_path = module_dir / "REVIEW.md"
        task_dag_path = module_dir / "task-dag.json"
        blockers.extend(_validate_spec(module_dir))
        blockers.extend(_validate_review(module_dir))
        task_dag, errors = _load_json(task_dag_path)
        blockers.extend(errors)
        if task_dag is not None:
            blockers.extend(validate_task_dag(task_dag))
        if scope is not None:
            blockers.extend(_validate_asset_board(module_dir, str(scope.get("moduleId", ""))))

        if not blockers:
            enabled_paths = [str(path) for path in contract_paths.values()]
            covered_concerns = [
                {"concern": "S1", "evidence_paths": [str(scope_path)]},
                {"concern": "S2", "evidence_paths": enabled_paths},
                {"concern": "S3", "evidence_paths": enabled_paths},
                {"concern": "S4", "evidence_paths": [str(task_dag_path), str(spec_path)]},
                {"concern": "S5", "evidence_paths": [str(audit_path), str(review_path), str(spec_path)]},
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
        choices=["0", "1A", "1B", "1C", "3", "4", "manifest", "dcr", "readiness", "task-dag", "spec", "assets", "all"],
        help="要校验的门禁编号（或 manifest / dcr / readiness / task-dag / spec / assets / all）",
    )
    parser.add_argument("--dir", required=True, help="模块产物目录路径，如 modules/03A-L1a-catalog")
    parser.add_argument("--change-class", choices=["A", "B", "C"], default="B", help="Readiness 校验使用的变更分级")
    parser.add_argument("--program-baseline-version", default=None, help="当前上游 Program Manifest 基线版本（用于检测 stale 漂移）")
    parser.add_argument("--dcr-file", default=None, help="指定 DCR JSON 路径（默认 <dir>/dcr.json）")
    parser.add_argument("--expected-target", choices=["module", "program"], default=None, help="DCR 目标类型必须匹配")
    parser.add_argument("--expected-module-id", default=None, help="DCR impacted_module_ids 必须包含当前模块")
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
        all_errors = errs if errs else validate_dcr(  # type: ignore[arg-type]
            data,
            expected_target=args.expected_target,
            expected_module_id=args.expected_module_id,
        )
        if all_errors:
            print(f"GATE CHECK FAILED ({len(all_errors)} errors):")
            for err in all_errors:
                print(f"  - {err}")
            return 1
        print(f"GATE CHECK PASSED: gates=dcr file={dcr_path}")
        return 0

    if args.gate in {"spec", "assets"}:
        if args.gate == "spec":
            all_errors = _validate_spec(module_dir)
        else:
            scope, errs = _load_json(module_dir / "00-scope.json")
            all_errors = errs if errs else _validate_asset_board(module_dir, str(scope.get("moduleId", "")))  # type: ignore[union-attr]
        if all_errors:
            print(f"GATE CHECK FAILED ({len(all_errors)} errors):")
            for err in all_errors:
                print(f"  - {err}")
            return 1
        print(f"GATE CHECK PASSED: gates={args.gate} dir={module_dir}")
        return 0

    if args.gate == "all":
        scope, scope_errors = _load_json(module_dir / "00-scope.json")
        routes = _enabled_routes(scope) if scope is not None else set()
        gates_to_run = ["0"]
        gates_to_run.extend(route for route in ("01A", "01B", "01C") if route in routes)
        gates_to_run.extend(["3", "task-dag", "spec", "assets"])
        if (module_dir / "prototype").exists():
            gates_to_run.append("4")
    else:
        gates_to_run = [args.gate]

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
                g_errs, _ = validate_gate_1b(
                    data,  # type: ignore[arg-type]
                    orca_data=orca_cache,
                )
                all_errors.extend(g_errs)
        elif g == "1C":
            data, errs = _load_json(module_dir / "01C-ux.json")
            all_errors.extend(errs if errs else validate_gate_1c(data, orca_data=orca_cache))  # type: ignore[arg-type]
        elif g == "3":
            data, errs = _load_json(module_dir / "audit-report.json")
            all_errors.extend(errs if errs else validate_gate_3(data))  # type: ignore[arg-type]
        elif g == "manifest":
            data, errs = _load_json(module_dir / "design-manifest.json")
            all_errors.extend(errs if errs else validate_design_manifest(data))  # type: ignore[arg-type]
        elif g == "task-dag":
            data, errs = _load_json(module_dir / "task-dag.json")
            all_errors.extend(errs if errs else validate_task_dag(data))  # type: ignore[arg-type]
        elif g == "spec":
            all_errors.extend(_validate_spec(module_dir))
        elif g == "assets":
            scope, errs = _load_json(module_dir / "00-scope.json")
            all_errors.extend(errs if errs else _validate_asset_board(module_dir, str(scope.get("moduleId", ""))))  # type: ignore[union-attr]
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
