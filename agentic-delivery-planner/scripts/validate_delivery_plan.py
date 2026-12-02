#!/usr/bin/env python3
"""Zero-dependency deterministic gate validator & DAG scheduler for agentic-delivery-planner.

Gates:
  - Gate 0: Upstream subsystem manifests exist, status=ready_for_assembly, docs_root exists
  - Gate 1: issues-plan.json structure, DAG cycle detection, ready_frontier & critical_path,
            physical docs_anchors check (file + markdown heading/anchor), Steel Thread rule,
            SPIDR size cap (L/XL requires split_waiver_reason), Risk-Difficulty consistency
  - Gate 2: Concurrent write_paths prefix conflict detection within same milestone & wildcard ban
  - Gate 3: delivery-plan-manifest.json integrity & (in plan_and_publish mode) external_issue_ref completeness

Usage:
    python3 scripts/validate_delivery_plan.py --gate all --project-root /path/to/repo --mode plan_only
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict, deque
from pathlib import Path
from typing import Any


VALID_SLICE_TYPES = {
    "shared_infra",
    "contract_stub",
    "steel_thread",
    "vertical_slice",
    "spike",
    "verification",
}
VALID_TIERS = {"T1", "T2", "T3", "T4"}
VALID_SCOPES = {"S", "M", "L", "XL"}
VALID_VERIFY_TYPES = {"unit", "contract", "e2e", "ci_fitness"}
VALID_RISK_TAGS = {
    "security_auth",
    "payment_money",
    "data_migration",
    "concurrency",
    "state_machine",
    "cross_subsystem",
    "ui_e2e",
    "breaking_api",
}
VALID_BLOCKS = {
    "worktree_build",
    "fast_check",
    "strong_check",
    "independent_review",
    "e2e_browser_verify",
    "readonly_investigate",
    "confirmer_triage",
    "security_migration_audit",
    "pr_ci_gate",
    "human_release_gate",
}

T4_RISK_TAGS = {"security_auth", "payment_money", "data_migration", "breaking_api"}
T3_MIN_RISK_TAGS = {"concurrency", "state_machine", "cross_subsystem"}
FORBIDDEN_WILDCARD_PATHS = {".", "./", "*", "./*", "**", "/**", "/"}


def _load_json(path: Path) -> tuple[Any | None, str | None]:
    if not path.is_file():
        return None, f"文件不存在: {path}"
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except json.JSONDecodeError as exc:
        return None, f"JSON 解析失败 ({path}): {exc}"


def _slugify_heading(text: str) -> str:
    """GitHub/Markdown-compatible heading slug preserving CJK characters."""
    s = text.strip().lower()
    s = re.sub(r"`([^`]*)`", r"\1", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    s = re.sub(r"[^\w\u4e00-\u9fff\s-]", "", s)
    s = re.sub(r"\s+", "-", s).strip("-")
    return s


def _extract_markdown_anchors(md_text: str) -> set[str]:
    anchors: set[str] = set()
    for line in md_text.splitlines():
        m = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*$", line)
        if m:
            raw_heading = m.group(1)
            # Support explicit {#custom-id}
            explicit = re.search(r"\{#([a-zA-Z0-9_-]+)\}\s*$", raw_heading)
            if explicit:
                anchors.add(explicit.group(1).lower())
                raw_heading = raw_heading[: explicit.start()].strip()
            slug = _slugify_heading(raw_heading)
            if slug:
                anchors.add(slug)
        for html_id in re.findall(r'<a\s+[^>]*(?:id|name)=["\']([^"\']+)["\']', line, flags=re.IGNORECASE):
            anchors.add(html_id.strip().lower())
    return anchors


def _normalize_path(raw: str) -> str:
    p = raw.strip().replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p.rstrip("/")


def _paths_overlap(p1: str, p2: str) -> bool:
    n1 = _normalize_path(p1)
    n2 = _normalize_path(p2)
    if not n1 or not n2:
        return True
    if n1 == n2:
        return True
    return n1.startswith(n2 + "/") or n2.startswith(n1 + "/")


def compute_dag_schedule(issues: list[dict[str, Any]]) -> tuple[list[str], list[str], list[str], list[str]]:
    """Return (topo_order, ready_frontier, critical_path, errors)."""
    errors: list[str] = []
    by_key: dict[str, dict[str, Any]] = {}
    for item in issues:
        key = item.get("plan_key", "")
        if not key:
            continue
        if key in by_key:
            errors.append(f"[Gate 1] 存在重复的 plan_key: {key}")
        by_key[key] = item

    adj: dict[str, list[str]] = defaultdict(list)
    in_degree: dict[str, int] = {k: 0 for k in by_key}

    for key, item in by_key.items():
        for dep in item.get("depends_on", []):
            if dep == key:
                errors.append(f"[Gate 1] Issue {key} 存在自依赖环")
                continue
            if dep not in by_key:
                errors.append(f"[Gate 1] Issue {key} 引用了不存在的前置依赖 depends_on={dep}")
                continue
            adj[dep].append(key)
            in_degree[key] += 1

    if errors:
        return [], [], [], errors

    ready_frontier = sorted([k for k, deg in in_degree.items() if deg == 0])
    queue: deque[str] = deque(ready_frontier)
    topo_order: list[str] = []

    while queue:
        curr = queue.popleft()
        topo_order.append(curr)
        for nxt in sorted(adj[curr]):
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                queue.append(nxt)

    if len(topo_order) != len(by_key):
        cycled = sorted(set(by_key.keys()) - set(topo_order))
        errors.append(f"[Gate 1] depends_on 存在循环依赖，涉及节点: {cycled}")
        return [], [], [], errors

    # Compute critical path (longest path in DAG)
    dist: dict[str, int] = {k: 1 for k in topo_order}
    parent: dict[str, str | None] = {k: None for k in topo_order}

    for u in topo_order:
        for v in sorted(adj[u]):
            cand = dist[u] + 1
            if cand > dist[v]:
                dist[v] = cand
                parent[v] = u

    end_node = max(topo_order, key=lambda k: (dist[k], k)) if topo_order else None
    critical_path: list[str] = []
    while end_node is not None:
        critical_path.append(end_node)
        end_node = parent[end_node]
    critical_path.reverse()

    return topo_order, ready_frontier, critical_path, []


def validate_gate_0(project_root: Path, subsystems_filter: list[str] | None = None) -> list[str]:
    errors: list[str] = []
    sub_dir = project_root / "docs" / "handoff" / "subsystems"
    if not sub_dir.is_dir():
        return [f"[Gate 0] 缺少子系统 Manifest 目录: {sub_dir}"]

    manifests = sorted(sub_dir.glob("*.manifest.json"))
    if not manifests:
        return [f"[Gate 0] {sub_dir} 下未找到任何 *.manifest.json"]

    found_ids: set[str] = set()
    for mf in manifests:
        data, err = _load_json(mf)
        if err or not isinstance(data, dict):
            errors.append(f"[Gate 0] {err or 'Manifest 格式非法'}")
            continue
        sub_id = str(data.get("subsystem_id", "")).strip()
        if not sub_id:
            errors.append(f"[Gate 0] {mf.name} 缺少 subsystem_id")
            continue
        found_ids.add(sub_id)
        if subsystems_filter and sub_id not in subsystems_filter:
            continue
        status = data.get("status")
        if status != "ready_for_assembly":
            errors.append(f"[Gate 0] 子系统 {sub_id} 状态为 '{status}'，必须为 'ready_for_assembly'")
        docs_root = str(data.get("docs_root", "")).strip()
        if not docs_root or not (project_root / docs_root).exists():
            errors.append(f"[Gate 0] 子系统 {sub_id} 引用的 docs_root 不存在: {docs_root}")

    if subsystems_filter:
        missing = sorted(set(subsystems_filter) - found_ids)
        if missing:
            errors.append(f"[Gate 0] 指定的子系统缺少 Manifest: {missing}")

    return errors


def validate_gate_1(project_root: Path, out_schedule: Path | None = None) -> tuple[list[str], dict[str, Any]]:
    errors: list[str] = []
    schedule_info: dict[str, Any] = {"topo_order": [], "ready_frontier": [], "critical_path": []}

    # If consistency report exists, ensure not BLOCKED
    report_path = project_root / "docs" / "03-delivery-plan" / "consistency-report.json"
    if report_path.is_file():
        rep, err = _load_json(report_path)
        if err or not isinstance(rep, dict):
            errors.append(f"[Gate 1] consistency-report.json 无法解析: {err}")
        elif rep.get("overall_status") != "PASS":
            errors.append("[Gate 1] consistency-report.json overall_status 不是 PASS，禁止拆单")

    plan_path = project_root / "docs" / "03-delivery-plan" / "issues-plan.json"
    plan, err = _load_json(plan_path)
    if err or not isinstance(plan, dict):
        return [f"[Gate 1] {err or 'issues-plan.json 格式非法'}"], schedule_info

    milestones = plan.get("milestones")
    issues = plan.get("issues")
    if not isinstance(milestones, list) or not milestones:
        errors.append("[Gate 1] milestones 必须为非空数组")
    if not isinstance(issues, list) or not issues:
        errors.append("[Gate 1] issues 必须为非空数组")
        return errors, schedule_info

    milestone_ids = {m.get("id") for m in (milestones or []) if isinstance(m, dict) and m.get("id")}
    anchor_cache: dict[Path, set[str]] = {}
    subsystems_with_non_trivial: set[str] = set()
    subsystems_with_steel_thread: set[str] = set()

    for idx, item in enumerate(issues):
        if not isinstance(item, dict):
            errors.append(f"[Gate 1] issues[{idx}] 必须为对象")
            continue
        key = str(item.get("plan_key", "")).strip() or f"issues[{idx}]"

        if item.get("milestone_id") not in milestone_ids:
            errors.append(f"[Gate 1] {key} 引用了未定义的 milestone_id='{item.get('milestone_id')}'")

        slice_type = item.get("slice_type")
        if slice_type not in VALID_SLICE_TYPES:
            errors.append(f"[Gate 1] {key} slice_type 非法: {slice_type}")

        tier = item.get("difficulty_tier")
        if tier not in VALID_TIERS:
            errors.append(f"[Gate 1] {key} difficulty_tier 非法: {tier}")

        scope = item.get("estimated_scope")
        if scope not in VALID_SCOPES:
            errors.append(f"[Gate 1] {key} estimated_scope 非法: {scope}")
        elif scope in {"L", "XL"} and not str(item.get("split_waiver_reason") or "").strip():
            errors.append(f"[Gate 1] {key} 规模为 {scope}，必须按 SPIDR 拆分为 S/M 或填写 split_waiver_reason")

        risk_tags = set(item.get("risk_tags") or [])
        unknown_risks = risk_tags - VALID_RISK_TAGS
        if unknown_risks:
            errors.append(f"[Gate 1] {key} 包含未知 risk_tags: {sorted(unknown_risks)}")

        required_blocks = set(item.get("required_blocks") or [])
        unknown_blocks = required_blocks - VALID_BLOCKS
        if unknown_blocks:
            errors.append(f"[Gate 1] {key} 包含未知 required_blocks: {sorted(unknown_blocks)}")

        # Risk-Difficulty consistency rules (03 §6)
        if risk_tags & T4_RISK_TAGS:
            if tier != "T4":
                errors.append(f"[Gate 1] {key} 含高危风险标签 {sorted(risk_tags & T4_RISK_TAGS)}，difficulty_tier 必须为 T4（当前为 {tier}）")
            for must_block in ("security_migration_audit", "human_release_gate"):
                if must_block not in required_blocks:
                    errors.append(f"[Gate 1] {key} 为 T4 高危任务，required_blocks 必须包含 '{must_block}'")

        if slice_type == "steel_thread" or (risk_tags & T3_MIN_RISK_TAGS):
            if tier not in {"T3", "T4"}:
                errors.append(f"[Gate 1] {key} 为核心/高复杂度切片，difficulty_tier 不得低于 T3（当前为 {tier}）")

        if "ui_e2e" in risk_tags and "e2e_browser_verify" not in required_blocks:
            errors.append(f"[Gate 1] {key} 含 ui_e2e 风险标签，required_blocks 必须包含 'e2e_browser_verify'")

        if slice_type != "spike":
            for base_block in ("worktree_build", "pr_ci_gate"):
                if base_block not in required_blocks:
                    errors.append(f"[Gate 1] {key} 的 required_blocks 缺少基础积木 '{base_block}'")

        # Steel thread tracking per subsystem
        sub_id = str(item.get("subsystem_id", "")).strip()
        change_class = item.get("change_class")
        if sub_id and change_class in {"B", "C"} and slice_type not in {"shared_infra", "spike"}:
            subsystems_with_non_trivial.add(sub_id)
        if sub_id and slice_type == "steel_thread":
            subsystems_with_steel_thread.add(sub_id)

        # Acceptance criteria & verification commands
        acs = item.get("acceptance_criteria")
        if not isinstance(acs, list) or not acs:
            errors.append(f"[Gate 1] {key} 缺少 acceptance_criteria")
        else:
            for ac in acs:
                if not isinstance(ac, dict) or ac.get("verify_type") not in VALID_VERIFY_TYPES:
                    errors.append(f"[Gate 1] {key} 的 acceptance_criteria 必须包含合法 verify_type ({sorted(VALID_VERIFY_TYPES)})")
                    break

        vcmds = item.get("verification_commands")
        if not isinstance(vcmds, list) or not any(str(c).strip() for c in vcmds):
            errors.append(f"[Gate 1] {key} 缺少可执行的 verification_commands")

        # Physical docs_anchors verification
        anchors = item.get("docs_anchors")
        if not isinstance(anchors, list) or not anchors:
            errors.append(f"[Gate 1] {key} 缺少 docs_anchors")
        else:
            for raw_anchor in anchors:
                anchor_str = str(raw_anchor).strip()
                if "#" in anchor_str:
                    file_part, frag = anchor_str.split("#", 1)
                else:
                    file_part, frag = anchor_str, ""
                target_file = project_root / file_part
                if not target_file.is_file():
                    errors.append(f"[Gate 1] {key} 的 docs_anchor 文件不存在: {file_part}")
                    continue
                if frag and target_file.suffix.lower() == ".md":
                    if target_file not in anchor_cache:
                        anchor_cache[target_file] = _extract_markdown_anchors(target_file.read_text(encoding="utf-8"))
                    if frag.strip().lower() not in anchor_cache[target_file]:
                        errors.append(f"[Gate 1] {key} 的 docs_anchor 标题锚点不存在: {anchor_str}")

    # Enforce Steel Thread for every B/C subsystem
    missing_st = sorted(subsystems_with_non_trivial - subsystems_with_steel_thread)
    if missing_st:
        errors.append(f"[Gate 1] 以下子系统缺少 steel_thread（曳光弹垂直主线）切片: {missing_st}")

    # DAG schedule
    topo_order, ready_frontier, critical_path, dag_errors = compute_dag_schedule(issues)
    errors.extend(dag_errors)
    schedule_info = {
        "topo_order": topo_order,
        "ready_frontier": ready_frontier,
        "critical_path": critical_path,
    }

    if out_schedule and not errors:
        out_schedule.parent.mkdir(parents=True, exist_ok=True)
        out_schedule.write_text(json.dumps(schedule_info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return errors, schedule_info


def validate_gate_2(project_root: Path) -> list[str]:
    errors: list[str] = []
    plan_path = project_root / "docs" / "03-delivery-plan" / "issues-plan.json"
    plan, err = _load_json(plan_path)
    if err or not isinstance(plan, dict):
        return [f"[Gate 2] {err or 'issues-plan.json 格式非法'}"]

    issues = plan.get("issues") or []
    by_key = {item["plan_key"]: item for item in issues if isinstance(item, dict) and item.get("plan_key")}

    # Wildcard check
    for key, item in by_key.items():
        wpaths = item.get("write_paths")
        if not isinstance(wpaths, list) or not wpaths:
            errors.append(f"[Gate 2] {key} 缺少 write_paths")
            continue
        for wp in wpaths:
            s = str(wp).strip()
            if s in FORBIDDEN_WILDCARD_PATHS or "*" in s:
                errors.append(f"[Gate 2] {key} 的 write_paths 包含禁止的通配符路径: '{s}'")

    # Compute transitive ancestors for every node
    ancestors: dict[str, set[str]] = {}

    def get_ancestors(node: str, visiting: set[str]) -> set[str]:
        if node in ancestors:
            return ancestors[node]
        if node in visiting:
            return set()
        visiting.add(node)
        res: set[str] = set()
        for dep in by_key.get(node, {}).get("depends_on", []):
            if dep in by_key:
                res.add(dep)
                res.update(get_ancestors(dep, visiting))
        visiting.remove(node)
        ancestors[node] = res
        return res

    for k in by_key:
        get_ancestors(k, set())

    # Group by milestone and check concurrent pairs
    by_milestone: dict[str, list[str]] = defaultdict(list)
    for k, item in by_key.items():
        by_milestone[str(item.get("milestone_id", ""))].append(k)

    for ms_id, keys in by_milestone.items():
        keys = sorted(keys)
        for i in range(len(keys)):
            for j in range(i + 1, len(keys)):
                a, b = keys[i], keys[j]
                if a in ancestors[b] or b in ancestors[a]:
                    continue  # Sequentially ordered, no concurrency conflict
                for pa in by_key[a].get("write_paths", []):
                    for pb in by_key[b].get("write_paths", []):
                        if _paths_overlap(str(pa), str(pb)):
                            errors.append(
                                f"[Gate 2] Milestone '{ms_id}' 中可并发 Issue ({a}, {b}) 存在 write_paths 重叠: '{pa}' <-> '{pb}'"
                            )

    return errors


def validate_gate_3(project_root: Path, mode: str = "plan_only") -> list[str]:
    errors: list[str] = []
    manifest_path = project_root / "docs" / "handoff" / "delivery-plan-manifest.json"
    manifest, err = _load_json(manifest_path)
    if err or not isinstance(manifest, dict):
        return [f"[Gate 3] {err or 'delivery-plan-manifest.json 格式非法'}"]

    if manifest.get("workflow_id") != "delivery-planner":
        errors.append("[Gate 3] delivery-plan-manifest.json 的 workflow_id 必须为 'delivery-planner'")

    crev = manifest.get("consistency_review") or {}
    if crev.get("status") != "PASS":
        errors.append(f"[Gate 3] consistency_review.status 必须为 PASS（当前: {crev.get('status')}）")

    prev = manifest.get("plan_review") or {}
    if prev.get("status") != "PASS" or not str(prev.get("reviewer_assignment") or "").strip():
        errors.append("[Gate 3] plan_review 必须为 PASS 且记录独立 reviewer_assignment")

    readiness = manifest.get("readiness") or {}
    if readiness.get("status") != "ready":
        errors.append(f"[Gate 3] readiness.status 必须为 ready（当前: {readiness.get('status')}）")

    if not manifest.get("ready_frontier") or not manifest.get("critical_path"):
        errors.append("[Gate 3] delivery-plan-manifest.json 必须包含非空的 ready_frontier 与 critical_path")

    for path_key in ("issues_plan_path", "roadmap_path"):
        rel = str(manifest.get(path_key, "")).strip()
        if not rel or not (project_root / rel).is_file():
            errors.append(f"[Gate 3] {path_key} 指向的文件不存在: {rel}")

    if mode == "plan_and_publish":
        plan_rel = str(manifest.get("issues_plan_path", "docs/03-delivery-plan/issues-plan.json"))
        plan, perr = _load_json(project_root / plan_rel)
        if perr or not isinstance(plan, dict):
            errors.append(f"[Gate 3] 无法读取 issues-plan.json 校验提单映射: {perr}")
        else:
            seen_refs: dict[str, str] = {}
            for item in plan.get("issues") or []:
                key = item.get("plan_key", "?")
                ref = str(item.get("external_issue_ref") or "").strip()
                if not ref:
                    errors.append(f"[Gate 3] plan_and_publish 模式下 Issue {key} 缺少回写的 external_issue_ref")
                elif ref in seen_refs:
                    errors.append(f"[Gate 3] 检测到重复的 external_issue_ref='{ref}'（同时映射给 {seen_refs[ref]} 与 {key}）")
                else:
                    seen_refs[ref] = key

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Deterministic Gate Validator (Gate 0~3) for agentic-delivery-planner.")
    parser.add_argument("--gate", required=True, choices=["0", "1", "2", "3", "all"], help="要执行的门禁编号")
    parser.add_argument("--project-root", required=True, help="目标项目根目录路径")
    parser.add_argument("--mode", default="plan_only", choices=["plan_only", "plan_and_publish"], help="工作流运行模式")
    parser.add_argument("--subsystems", default="", help="可选：逗号分隔的目标子系统 ID 列表")
    parser.add_argument("--out", default="", help="可选：输出 ready_frontier 与 critical_path 的 JSON 路径")
    args = parser.parse_args()

    project_root = Path(args.project_root).resolve()
    subsystems_filter = [s.strip() for s in args.subsystems.split(",") if s.strip()] or None
    out_schedule = Path(args.out) if args.out else None

    errors: list[str] = []
    schedule_info: dict[str, Any] = {}

    if args.gate in ("0", "all"):
        errors.extend(validate_gate_0(project_root, subsystems_filter))
    if args.gate in ("1", "all"):
        g1_errors, schedule_info = validate_gate_1(project_root, out_schedule=out_schedule)
        errors.extend(g1_errors)
    if args.gate in ("2", "all"):
        errors.extend(validate_gate_2(project_root))
    if args.gate in ("3", "all"):
        errors.extend(validate_gate_3(project_root, mode=args.mode))

    if errors:
        print(f"GATE {args.gate} FAILED ({len(errors)} issues):")
        for e in errors:
            print(f"  - {e}")
        return 1

    print(f"GATE {args.gate} PASSED (mode={args.mode})")
    if schedule_info.get("ready_frontier"):
        print(f"  ready_frontier: {schedule_info['ready_frontier']}")
        print(f"  critical_path:  {schedule_info['critical_path']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
