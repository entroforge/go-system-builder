#!/usr/bin/env python3
"""Zero-dependency deterministic gate validator, execution-profile deriver & DAG scheduler
for agentic-delivery-planner.

Gates & Enrichment:
  - Gate 0: Project root ASSETS.md exists, valid 3-column table, all registered paths exist
  - Derive (--enrich): Deterministically computes difficulty_tier (T1-T4), required_blocks,
            human_gates, and computed_schedule (topo_order, ready_frontier, critical_path)
            directly from slice_type / estimated_scope / risk_tags / optional upward tier_override
  - Gate 1: issues-plan.json structure, DAG cycle detection, physical docs_anchors check,
            Steel Thread rule, SPIDR size cap (L/XL requires split_waiver_reason),
            no downward tier_override, illegal difficulty_tier / unknown required_blocks blocked
            (enforced with and without --enrich)
  - Gate 2: Concurrent write_paths prefix conflict detection within same milestone & wildcard ban
  - Gate 3: delivery-plan is registered on ASSETS.md & (if --require-published) unique external_issue_ref

Usage:
    python3 scripts/validate_delivery_plan.py --gate 1 --project-root <dir> --enrich
    python3 scripts/validate_delivery_plan.py --gate all --project-root <dir> [--require-published]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools"))
import asset_board  # noqa: E402

TOOLKIT_ROOT = Path(__file__).resolve().parents[1]
ISSUES_PLAN_SCHEMA_PATH = TOOLKIT_ROOT / "schemas" / "issues-plan.schema.json"

# Explicit baseline sets: used when the Schema file cannot be read.
# The Schema is the single source of truth and always takes precedence.
FALLBACK_SLICE_TYPES = {
    "shared_infra",
    "contract_stub",
    "steel_thread",
    "vertical_slice",
    "spike",
    "verification",
}
FALLBACK_SCOPES = {"S", "M", "L", "XL"}
FALLBACK_VERIFY_TYPES = {"unit", "contract", "e2e", "ci_fitness"}
FALLBACK_RISK_TAGS = {
    "security_auth",
    "payment_money",
    "data_migration",
    "concurrency",
    "state_machine",
    "cross_subsystem",
    "ui_e2e",
    "breaking_api",
}
FALLBACK_TIERS = {"T1", "T2", "T3", "T4"}
FALLBACK_REQUIRED_BLOCKS = {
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


def _schema_enum(*path: str) -> set[str] | None:
    """Read an enum constant straight out of issues-plan.schema.json.

    Returns None when the Schema is unreadable or the node has no enum, so the
    caller can fall back to the explicit baseline set.
    """
    try:
        data = json.loads(ISSUES_PLAN_SCHEMA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    node: Any = data
    for key in path:
        if not isinstance(node, dict) or key not in node:
            return None
        node = node[key]
    if isinstance(node, dict) and isinstance(node.get("enum"), list):
        values = {str(v) for v in node["enum"] if v is not None}
        return values or None
    return None


def _enum_or_fallback(path: tuple[str, ...], fallback: set[str]) -> set[str]:
    values = _schema_enum(*path)
    return values if values else set(fallback)


_ISSUE_PROPS = ("properties", "issues", "items", "properties")

VALID_SLICE_TYPES = _enum_or_fallback(_ISSUE_PROPS + ("slice_type", "enum"), FALLBACK_SLICE_TYPES)
TIER_RANK = {"T1": 1, "T2": 2, "T3": 3, "T4": 4}
VALID_TIERS = _enum_or_fallback(_ISSUE_PROPS + ("difficulty_tier", "enum"), FALLBACK_TIERS) | set(
    TIER_RANK.keys()
)
VALID_SCOPES = _enum_or_fallback(_ISSUE_PROPS + ("estimated_scope", "enum"), FALLBACK_SCOPES)
VALID_VERIFY_TYPES = _enum_or_fallback(
    _ISSUE_PROPS + ("acceptance_criteria", "items", "properties", "verify_type", "enum"),
    FALLBACK_VERIFY_TYPES,
)
VALID_RISK_TAGS = _enum_or_fallback(
    _ISSUE_PROPS + ("risk_tags", "items", "enum"),
    FALLBACK_RISK_TAGS,
)

T4_RISK_TAGS = {"security_auth", "payment_money", "data_migration", "breaking_api"}
T3_MIN_RISK_TAGS = {"concurrency", "state_machine", "cross_subsystem"}
FORBIDDEN_WILDCARD_PATHS = {".", "./", "*", "./*", "**", "/**", "/"}
DB_ONLY_TOP_PREFIXES = {"migrations", "db", "sql", "schema"}

TIER_DEFAULT_BLOCKS = {
    "T1": ["worktree_build", "fast_check", "pr_ci_gate"],
    "T2": ["worktree_build", "fast_check", "independent_review", "pr_ci_gate"],
    "T3": [
        "worktree_build",
        "strong_check",
        "independent_review",
        "confirmer_triage",
        "readonly_investigate",
        "pr_ci_gate",
    ],
    "T4": [
        "worktree_build",
        "strong_check",
        "independent_review",
        "confirmer_triage",
        "readonly_investigate",
        "security_migration_audit",
        "pr_ci_gate",
        "human_release_gate",
    ],
}

# Legal execution building blocks: Schema constants first, unioned with the
# vocabulary the deriver itself can emit so the two never contradict.
VALID_REQUIRED_BLOCKS = _enum_or_fallback(
    _ISSUE_PROPS + ("required_blocks", "items", "enum"),
    FALLBACK_REQUIRED_BLOCKS,
) | {block for blocks in TIER_DEFAULT_BLOCKS.values() for block in blocks} | {"fast_check"}


def _load_json(path: Path) -> tuple[Any | None, str | None]:
    if not path.is_file():
        return None, f"文件不存在: {path}"
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except json.JSONDecodeError as exc:
        return None, f"JSON 解析失败 ({path}): {exc}"


def _slugify_heading(text: str) -> str:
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


def derive_execution_profile(item: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Deterministically derive difficulty_tier, required_blocks, and human_gates from declared facts."""
    errors: list[str] = []
    key = str(item.get("plan_key", "?"))
    slice_type = str(item.get("slice_type", ""))
    scope = str(item.get("estimated_scope", "M"))
    risk_tags = set(item.get("risk_tags") or [])

    # 1. Compute base tier from objective rules
    if risk_tags & T4_RISK_TAGS:
        base_tier = "T4"
    elif slice_type in {"steel_thread", "verification"} or (risk_tags & T3_MIN_RISK_TAGS):
        base_tier = "T3"
    elif slice_type == "spike":
        base_tier = "T1"
    elif scope == "S" and not risk_tags and item.get("change_class") == "A":
        base_tier = "T1"
    else:
        base_tier = "T2"

    # 2. Apply optional upward-only tier_override
    override = item.get("tier_override")
    final_tier = base_tier
    if override is not None and str(override).strip():
        ov = str(override).strip()
        if ov not in VALID_TIERS:
            errors.append(f"[Gate 1] {key} 的 tier_override 非法: {ov}")
        elif TIER_RANK[ov] < TIER_RANK[base_tier]:
            errors.append(
                f"[Gate 1] {key} 试图用 tier_override={ov} 低于规则推导最低档位 {base_tier}（只允许向上提级）"
            )
        else:
            final_tier = ov

    # 3. Compute required_blocks
    if slice_type == "spike":
        blocks = ["fast_check", "independent_review"] if final_tier != "T1" else ["fast_check"]
    else:
        blocks = list(TIER_DEFAULT_BLOCKS[final_tier])

    if "ui_e2e" in risk_tags and "e2e_browser_verify" not in blocks:
        insert_at = blocks.index("pr_ci_gate") if "pr_ci_gate" in blocks else len(blocks)
        blocks.insert(insert_at, "e2e_browser_verify")

    # 4. Compute human_gates
    human_gates: list[str] = []
    if final_tier == "T4":
        human_gates.append("human_release_approval")
    if "data_migration" in risk_tags:
        human_gates.append("migration_rollback_signoff")

    return {
        "difficulty_tier": final_tier,
        "required_blocks": blocks,
        "human_gates": human_gates,
    }, errors


def compute_dag_schedule(issues: list[dict[str, Any]]) -> tuple[list[str], list[str], list[str], list[str]]:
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
    rows, errors = asset_board.load_asset_board(project_root)
    if errors:
        return [f"[Gate 0] {e}" for e in errors]
    if not rows:
        return ["[Gate 0] ASSETS.md 为空表，尚未登记任何上游资产目录"]

    registered_names = {r.name for r in rows}
    for row in rows:
        if not (project_root / row.path).exists():
            errors.append(f"[Gate 0] ASSETS.md 登记的资产 '{row.name}' 路径不存在: {row.path}")

    if subsystems_filter:
        missing = sorted(set(subsystems_filter) - registered_names)
        if missing:
            errors.append(f"[Gate 0] 指定的资产未在 ASSETS.md 中登记: {missing}")

    return errors


def validate_gate_1(
    project_root: Path,
    enrich: bool = False,
    out_schedule: Path | None = None,
) -> tuple[list[str], dict[str, Any]]:
    errors: list[str] = []
    schedule_info: dict[str, Any] = {"topo_order": [], "ready_frontier": [], "critical_path": []}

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

        scope = item.get("estimated_scope")
        if scope not in VALID_SCOPES:
            errors.append(f"[Gate 1] {key} estimated_scope 非法: {scope}")
        elif scope in {"L", "XL"} and not str(item.get("split_waiver_reason") or "").strip():
            errors.append(f"[Gate 1] {key} 规模为 {scope}，必须按 SPIDR 拆分为 S/M 或填写 split_waiver_reason")

        risk_tags = set(item.get("risk_tags") or [])
        unknown_risks = risk_tags - VALID_RISK_TAGS
        if unknown_risks:
            errors.append(f"[Gate 1] {key} 包含未知 risk_tags: {sorted(unknown_risks)}")

        # Deterministically derive execution profile
        derived, derive_errs = derive_execution_profile(item)
        errors.extend(derive_errs)

        # Declared execution profile must stay inside the Schema constants, otherwise a
        # hand-written typo (e.g. "T5" / "fast-check") silently passes the gate.
        declared_tier = item.get("difficulty_tier")
        if declared_tier is not None and str(declared_tier).strip():
            if str(declared_tier).strip() not in VALID_TIERS:
                errors.append(
                    f"[Gate 1] {key} 的 difficulty_tier 非法: {declared_tier}"
                    f"（合法值: {sorted(VALID_TIERS)}）"
                )
        declared_blocks = item.get("required_blocks")
        if isinstance(declared_blocks, list):
            unknown_blocks = sorted(
                {str(b).strip() for b in declared_blocks if str(b).strip()} - VALID_REQUIRED_BLOCKS
            )
            if unknown_blocks:
                errors.append(
                    f"[Gate 1] {key} 的 required_blocks 包含未知积木: {unknown_blocks}"
                    f"（合法积木: {sorted(VALID_REQUIRED_BLOCKS)}）"
                )

        if enrich:
            item["difficulty_tier"] = derived["difficulty_tier"]
            item["required_blocks"] = derived["required_blocks"]
            item["human_gates"] = derived["human_gates"]
        else:
            # If already populated, verify it doesn't undercut derived minimums
            existing_tier = item.get("difficulty_tier")
            if existing_tier and existing_tier in VALID_TIERS:
                if TIER_RANK[existing_tier] < TIER_RANK[derived["difficulty_tier"]]:
                    errors.append(
                        f"[Gate 1] {key} 的 difficulty_tier={existing_tier} 低于规则最低要求 {derived['difficulty_tier']}"
                    )
            existing_blocks = set(item.get("required_blocks") or [])
            if existing_blocks:
                missing_blocks = sorted(set(derived["required_blocks"]) - existing_blocks)
                if missing_blocks:
                    errors.append(f"[Gate 1] {key} 的 required_blocks 缺少必选积木: {missing_blocks}")

        sub_id = str(item.get("subsystem_id", "")).strip()
        change_class = item.get("change_class")
        if sub_id and change_class in {"B", "C"} and slice_type not in {"shared_infra", "spike"}:
            subsystems_with_non_trivial.add(sub_id)
        if sub_id and slice_type == "steel_thread":
            subsystems_with_steel_thread.add(sub_id)

        acs = item.get("acceptance_criteria")
        if not isinstance(acs, list) or not acs:
            errors.append(f"[Gate 1] {key} 缺少 acceptance_criteria")
        else:
            for ac_idx, ac in enumerate(acs, start=1):
                if not isinstance(ac, dict) or ac.get("verify_type") not in VALID_VERIFY_TYPES:
                    errors.append(
                        f"[Gate 1] {key} 的 acceptance_criteria 必须包含合法 verify_type ({sorted(VALID_VERIFY_TYPES)})"
                    )
                    break
                ac_id = str(ac.get("id") or f"AC-{ac_idx}").strip()
                cmd = str(ac.get("command") or "").strip()
                if not cmd:
                    errors.append(f"[Gate 1] {key} 的 {ac_id} 缺少 1:1 绑定的可机验 command")
                elif ac.get("verify_type") == "e2e":
                    cmd_lower = cmd.lower()
                    if cmd_lower.startswith("go test") and "e2e" not in cmd_lower:
                        errors.append(
                            f"[Gate 1] {key} 的 {ac_id} 声明 verify_type=e2e，禁止用普通 go test 冒充端到端验证: {cmd}"
                        )

        # Anti-fake steel_thread & hidden-bloat defenses
        wpaths = item.get("write_paths") or []
        top_dirs = {
            _normalize_path(str(wp)).split("/", 1)[0].lower()
            for wp in wpaths
            if _normalize_path(str(wp))
        }
        if slice_type == "steel_thread" and top_dirs and top_dirs.issubset(DB_ONLY_TOP_PREFIXES):
            errors.append(
                f"[Gate 1] {key} 声明为 steel_thread，但 write_paths 仅覆盖数据库迁移目录 {sorted(top_dirs)}（疑似纯建表伪装曳光弹）"
            )
        has_waiver = bool(str(item.get("split_waiver_reason") or "").strip())
        if scope in {"S", "M"} and not has_waiver:
            if isinstance(acs, list) and len(acs) > 5:
                errors.append(
                    f"[Gate 1] {key} 声明规模为 {scope}，但 acceptance_criteria 有 {len(acs)} 条（超过 5 条上限），请按 SPIDR 拆分或填写 split_waiver_reason"
                )
            if len(top_dirs) >= 3:
                errors.append(
                    f"[Gate 1] {key} 声明规模为 {scope}，但 write_paths 横跨 {len(top_dirs)} 个顶层目录 {sorted(top_dirs)}（疑似隐性臃肿），请按 SPIDR 拆分或填写 split_waiver_reason"
                )

        anchors = item.get("docs_anchors")
        if not isinstance(anchors, list) or not anchors:
            errors.append(f"[Gate 1] {key} 缺少 docs_anchors")
        else:
            for raw_anchor in anchors:
                anchor_str = str(raw_anchor).strip()
                file_part, frag = anchor_str.split("#", 1) if "#" in anchor_str else (anchor_str, "")
                target_file = project_root / file_part
                if not target_file.is_file():
                    errors.append(f"[Gate 1] {key} 的 docs_anchor 文件不存在: {file_part}")
                    continue
                if frag and target_file.suffix.lower() == ".md":
                    if target_file not in anchor_cache:
                        anchor_cache[target_file] = _extract_markdown_anchors(target_file.read_text(encoding="utf-8"))
                    if frag.strip().lower() not in anchor_cache[target_file]:
                        errors.append(f"[Gate 1] {key} 的 docs_anchor 标题锚点不存在: {anchor_str}")

    missing_st = sorted(subsystems_with_non_trivial - subsystems_with_steel_thread)
    if missing_st:
        errors.append(f"[Gate 1] 以下子系统缺少 steel_thread（曳光弹垂直主线）切片: {missing_st}")

    topo_order, ready_frontier, critical_path, dag_errors = compute_dag_schedule(issues)
    errors.extend(dag_errors)
    schedule_info = {
        "topo_order": topo_order,
        "ready_frontier": ready_frontier,
        "critical_path": critical_path,
    }

    if not errors:
        if enrich:
            plan["computed_schedule"] = schedule_info
            plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if out_schedule:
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

    for key, item in by_key.items():
        wpaths = item.get("write_paths")
        if not isinstance(wpaths, list) or not wpaths:
            errors.append(f"[Gate 2] {key} 缺少 write_paths")
            continue
        for wp in wpaths:
            s = str(wp).strip()
            if s in FORBIDDEN_WILDCARD_PATHS or "*" in s:
                errors.append(f"[Gate 2] {key} 的 write_paths 包含禁止的通配符路径: '{s}'")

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

    by_milestone: dict[str, list[str]] = defaultdict(list)
    for k, item in by_key.items():
        by_milestone[str(item.get("milestone_id", ""))].append(k)

    for ms_id, keys in by_milestone.items():
        keys = sorted(keys)
        for i in range(len(keys)):
            for j in range(i + 1, len(keys)):
                a, b = keys[i], keys[j]
                if a in ancestors[b] or b in ancestors[a]:
                    continue
                for pa in by_key[a].get("write_paths", []):
                    for pb in by_key[b].get("write_paths", []):
                        if _paths_overlap(str(pa), str(pb)):
                            errors.append(
                                f"[Gate 2] Milestone '{ms_id}' 中可并发 Issue ({a}, {b}) 存在 write_paths 重叠: '{pa}' <-> '{pb}'"
                            )

    return errors


def validate_gate_3(project_root: Path, require_published: bool = False) -> list[str]:
    rows, errors = asset_board.load_asset_board(project_root)
    if errors:
        return [f"[Gate 3] {e}" for e in errors]
    if not asset_board.path_is_registered(rows, "docs/03-delivery-plan"):
        errors.append("[Gate 3] 交付计划目录 docs/03-delivery-plan/ 尚未登记到 ASSETS.md")

    plan_path = project_root / "docs" / "03-delivery-plan" / "issues-plan.json"
    roadmap_path = project_root / "docs" / "03-delivery-plan" / "roadmap.md"
    if not roadmap_path.is_file():
        errors.append("[Gate 3] 缺少 docs/03-delivery-plan/roadmap.md")

    plan, perr = _load_json(plan_path)
    if perr or not isinstance(plan, dict):
        errors.append(f"[Gate 3] 无法读取 issues-plan.json: {perr}")
        return errors

    if require_published:
        seen_refs: dict[str, str] = {}
        for item in plan.get("issues") or []:
            key = item.get("plan_key", "?")
            ref = str(item.get("external_issue_ref") or "").strip()
            if not ref:
                errors.append(f"[Gate 3] --require-published 模式下 Issue {key} 缺少回写的 external_issue_ref")
            elif ref in seen_refs:
                errors.append(f"[Gate 3] 检测到重复的 external_issue_ref='{ref}'（同时映射给 {seen_refs[ref]} 与 {key}）")
            else:
                seen_refs[ref] = key

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Deterministic Gate Validator & Execution Profile Deriver (Gate 0~3).")
    parser.add_argument("--gate", required=True, choices=["0", "1", "2", "3", "all"])
    parser.add_argument("--project-root", required=True)
    parser.add_argument("--subsystems", default="")
    parser.add_argument("--enrich", action="store_true", help="自动派生 difficulty_tier / required_blocks / computed_schedule 并写回 issues-plan.json")
    parser.add_argument("--require-published", action="store_true", help="Gate 3 强制检查全部 Issue 已回写唯一 external_issue_ref")
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    project_root = Path(args.project_root).resolve()
    subsystems_filter = [s.strip() for s in args.subsystems.split(",") if s.strip()] or None
    out_schedule = Path(args.out) if args.out else None

    errors: list[str] = []
    schedule_info: dict[str, Any] = {}

    if args.gate in ("0", "all"):
        errors.extend(validate_gate_0(project_root, subsystems_filter))
    if args.gate in ("1", "all"):
        g1_errors, schedule_info = validate_gate_1(project_root, enrich=args.enrich, out_schedule=out_schedule)
        errors.extend(g1_errors)
    if args.gate in ("2", "all"):
        errors.extend(validate_gate_2(project_root))
    if args.gate in ("3", "all"):
        errors.extend(validate_gate_3(project_root, require_published=args.require_published))

    if errors:
        print(f"GATE {args.gate} FAILED ({len(errors)} issues):")
        for e in errors:
            print(f"  - {e}")
        return 1

    print(f"GATE {args.gate} PASSED (enrich={args.enrich}, require_published={args.require_published})")
    if schedule_info.get("ready_frontier"):
        print(f"  ready_frontier: {schedule_info['ready_frontier']}")
        print(f"  critical_path:  {schedule_info['critical_path']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
