#!/usr/bin/env python3
"""Zero-token Terraform-style Apply & Dry-Run publisher for agentic-delivery-planner.

Responsibilities:
  1. Re-runs Gate 0 (ASSETS.md) & Gate 1 (--enrich) & Gate 2 before any external action so manual edits
     cannot slip through broken and no remote write happens on an invalid asset board
  2. Deterministically renders every Issue into the 5-section Markdown body + `<!-- issue-envelope ... -->`
  3. `--dry-run` (default): prints/writes preview summary & rendered issues without touching any remote platform
  4. `--dry-run --register`: additionally registers `delivery-plan` on `ASSETS.md` through the wrapped
     `asset_board.upsert_asset` (the only asset-board entry point of this toolkit)
  5. `--apply`: auto-detects GitHub (`gh`) or GitLab (`glab`) from `git remote -v` (or `--platform`),
     idempotently checks `plan_key` on remote in `topo_order`, creates/updates issues,
     immediately writes back `external_issue_ref` to `issues-plan.json`, registers `delivery-plan` on `ASSETS.md`,
     and verifies Gate 3 (`--require-published`).
  6. Every failure returns a structured receipt (never a raw traceback) carrying the number of Issues
     already created / updated, so an interrupted publish can be resumed idempotently.

Usage:
    python3 scripts/publish_issues.py --project-root <dir> --dry-run [--register]
    python3 scripts/publish_issues.py --project-root <dir> --apply [--platform github|gitlab]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]
sys.path.insert(0, str(SCRIPT_DIR))
sys.path.insert(0, str(REPO_ROOT / "tools"))

import asset_board  # noqa: E402
import validate_delivery_plan as vdp  # noqa: E402

# Single source of truth for the `delivery-plan` row on ASSETS.md.
DELIVERY_PLAN_ASSET = "delivery-plan"
DELIVERY_PLAN_ASSET_SUMMARY = (
    "Issues DAG, auto-derived execution profiles, and rendered previews for this wave"
)
DELIVERY_PLAN_ASSET_PATH = "docs/03-delivery-plan"

# Optional envelope extension fields (purely additive & backward compatible).
# They are emitted into the hidden `<!-- issue-envelope -->` payload ONLY when the
# source issue actually carries them, so issues authored under the previous schema
# keep a byte-identical envelope. The visible 5-section body is never affected.
OPTIONAL_ENVELOPE_FIELDS = ("docs_anchors", "acceptance_criteria")


def _optional_envelope_payload(issue: dict[str, Any]) -> dict[str, Any]:
    """Collect the optional envelope contribution of a source issue.

    A field is contributed only when the source issue provides it (the key is
    present and its value is not None). The source payload is preserved verbatim
    so downstream consumers receive the exact same anchors / acceptance criteria.
    """
    payload: dict[str, Any] = {}
    for field in OPTIONAL_ENVELOPE_FIELDS:
        if field not in issue:
            continue
        value = issue[field]
        if value is None:
            continue
        payload[field] = value
    return payload


def render_issue_body(
    issue: dict[str, Any],
    plan_version: str,
    ref_map: dict[str, str],
) -> str:
    """Deterministically render the slim 5-section coder-facing Issue body + hidden issue-envelope trailer.

    The visible body keeps exactly the 5 sections. The hidden envelope carries the
    legacy orchestrator metadata plus the optional `docs_anchors` /
    `acceptance_criteria` payload, which is emitted only when the source issue
    provides those fields (backward compatible: legacy issues render unchanged).
    """
    plan_key = issue["plan_key"]
    tier = issue.get("difficulty_tier", "T2")
    risk_tags = issue.get("risk_tags") or []
    out_of_scope = issue.get("out_of_scope") or []
    oos_str = "；".join(out_of_scope) if out_of_scope else "无额外排除项"

    def _fmt_dep(dep_key: str) -> str:
        ref = ref_map.get(dep_key)
        return f"`{ref}`（`{dep_key}`）" if ref else f"`{dep_key}`"

    deps = issue.get("depends_on") or []
    rels = issue.get("related_to") or []
    deps_str = "、".join(_fmt_dep(d) for d in deps) if deps else "无（可直接并行领取）"
    rels_str = "、".join(_fmt_dep(r) for r in rels) if rels else "无"

    anchors_md = "\n".join(f"- `{a}`" for a in (issue.get("docs_anchors") or []))
    wpaths_md = "、".join(f"`{p}`" for p in (issue.get("write_paths") or []))

    ac_lines: list[str] = []
    for ac in issue.get("acceptance_criteria") or []:
        cmd = str(ac.get("command") or "").strip()
        ac_lines.append(f"- [ ] `[{ac['verify_type']}]` {ac['id']}：{ac['description']}")
        if cmd:
            ac_lines.append(f"  - 验证命令：`{cmd}`")
    acs_md = "\n".join(ac_lines)

    extra_cmds = [str(c).strip() for c in (issue.get("verification_commands") or []) if str(c).strip()]
    extra_cmds_md = ""
    if extra_cmds:
        joined = "\n".join(extra_cmds)
        extra_cmds_md = f"\n\n### 补充验证命令\n```bash\n{joined}\n```"

    human_gates = issue.get("human_gates") or []
    envelope = {
        "plan_key": plan_key,
        "plan_version": plan_version,
        "subsystem_id": issue.get("subsystem_id"),
        "slice_type": issue.get("slice_type"),
        "difficulty_tier": tier,
        "estimated_scope": issue.get("estimated_scope"),
        "risk_tags": risk_tags,
        "required_blocks": issue.get("required_blocks") or [],
        "human_gates": human_gates,
        "write_paths": issue.get("write_paths") or [],
    }
    # Purely additive envelope extension: the optional fields are appended after
    # the legacy keys (keeping the legacy key order untouched) and only when the
    # source issue provides them.
    envelope.update(_optional_envelope_payload(issue))
    envelope_json = json.dumps(envelope, ensure_ascii=False, indent=2)

    return (
        f"## 1. 任务目标与切片边界\n"
        f"- **子系统与里程碑**：`{issue.get('subsystem_id')}` / `{issue.get('milestone_id')}`\n"
        f"- **一句话目标**：{issue.get('summary')}\n"
        f"- **明确不做（Out of Scope）**：{oos_str}\n\n"
        f"## 2. 权威设计锚点（单一事实源，禁止猜测）\n"
        f"{anchors_md}\n\n"
        f"## 3. 代码边界（`write_paths` 与禁止区）\n"
        f"- **允许写入**：{wpaths_md}\n"
        f"- **禁止修改**：`docs/` 锁定设计正文与其他子系统目录\n\n"
        f"## 4. 依赖与关联\n"
        f"- **前置阻塞（`depends_on`）**：{deps_str}\n"
        f"- **关联参考（`related_to`）**：{rels_str}\n\n"
        f"## 5. 可机验验收标准与绑定验证命令\n"
        f"{acs_md}{extra_cmds_md}\n\n"
        f"<!-- issue-envelope\n"
        f"{envelope_json}\n"
        f"-->\n"
    )


def detect_platform(project_root: Path) -> str | None:
    proc = subprocess.run(
        ["git", "remote", "-v"],
        cwd=str(project_root),
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return None
    out = proc.stdout.lower()
    if "github.com" in out:
        return "github"
    if "gitlab" in out:
        return "gitlab"
    return None


def _run_cli(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True)


def _find_existing_github_issue(project_root: Path, plan_key: str) -> str | None:
    proc = _run_cli(
        [
            "gh",
            "issue",
            "list",
            "--state",
            "all",
            "--search",
            f'"plan_key": "{plan_key}" in:body',
            "--json",
            "number",
            "--limit",
            "1",
        ],
        project_root,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"gh issue list 失败: {proc.stderr.strip()}")
    items = json.loads(proc.stdout or "[]")
    if items:
        return f"#{items[0]['number']}"
    return None


def _sync_github_issue(
    project_root: Path,
    issue: dict[str, Any],
    body: str,
) -> tuple[str, str]:
    plan_key = issue["plan_key"]
    existing_ref = str(issue.get("external_issue_ref") or "").strip() or _find_existing_github_issue(
        project_root, plan_key
    )
    if existing_ref:
        num = existing_ref.lstrip("#")
        proc = _run_cli(
            ["gh", "issue", "edit", num, "--title", issue["title"], "--body", body],
            project_root,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"gh issue edit #{num} 失败: {proc.stderr.strip()}")
        return f"#{num}", "updated"

    cmd = ["gh", "issue", "create", "--title", issue["title"], "--body", body]
    for lbl in issue.get("labels") or []:
        cmd.extend(["--label", str(lbl)])
    proc = _run_cli(cmd, project_root)
    if proc.returncode != 0:
        raise RuntimeError(f"gh issue create ({plan_key}) 失败: {proc.stderr.strip()}")
    m = re.search(r"/issues/(\d+)", proc.stdout)
    ref = f"#{m.group(1)}" if m else proc.stdout.strip()
    return ref, "created"


def _find_existing_gitlab_issue(project_root: Path, plan_key: str) -> str | None:
    proc = _run_cli(
        ["glab", "issue", "list", "--all", "--search", plan_key, "--output", "json"],
        project_root,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"glab issue list 失败: {proc.stderr.strip()}")
    items = json.loads(proc.stdout or "[]")
    for it in items:
        if f'"plan_key": "{plan_key}"' in str(it.get("description") or ""):
            return f"#{it['iid']}"
    return None


def _sync_gitlab_issue(
    project_root: Path,
    issue: dict[str, Any],
    body: str,
) -> tuple[str, str]:
    plan_key = issue["plan_key"]
    existing_ref = str(issue.get("external_issue_ref") or "").strip() or _find_existing_gitlab_issue(
        project_root, plan_key
    )
    if existing_ref:
        iid = existing_ref.lstrip("#")
        proc = _run_cli(
            ["glab", "issue", "update", iid, "--title", issue["title"], "--description", body],
            project_root,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"glab issue update #{iid} 失败: {proc.stderr.strip()}")
        return f"#{iid}", "updated"

    cmd = ["glab", "issue", "create", "--title", issue["title"], "--description", body]
    if issue.get("labels"):
        cmd.extend(["--label", ",".join(str(x) for x in issue["labels"])])
    proc = _run_cli(cmd, project_root)
    if proc.returncode != 0:
        raise RuntimeError(f"glab issue create ({plan_key}) 失败: {proc.stderr.strip()}")
    m = re.search(r"/issues/(\d+)", proc.stdout)
    ref = f"#{m.group(1)}" if m else proc.stdout.strip()
    return ref, "created"


def register_delivery_plan(project_root: Path) -> None:
    """登记交付计划到 ASSETS.md（复用脚本内封装的 asset_board.upsert_asset，单一入口）。"""
    asset_board.upsert_asset(
        project_root,
        DELIVERY_PLAN_ASSET,
        DELIVERY_PLAN_ASSET_SUMMARY,
        DELIVERY_PLAN_ASSET_PATH,
    )


def publish_plan(
    project_root: Path,
    apply: bool = False,
    platform_override: str = "",
    preview_dir: Path | None = None,
    register: bool = False,
) -> tuple[int, dict[str, Any]]:
    """Plan/Apply 两段式发布入口。

    任何异常都被收敛为结构化回执（绝不抛裸 traceback），并如实汇报已创建 / 已更新的数量。
    """
    counters = {"created": 0, "updated": 0}
    try:
        return _publish_plan(project_root, apply, platform_override, preview_dir, register, counters)
    except Exception as exc:  # noqa: BLE001 - 外部副作用不允许抛裸 traceback
        return 1, {
            "status": "publish_interrupted",
            "stage": "unexpected",
            "created": counters["created"],
            "updated": counters["updated"],
            "errors": [f"{type(exc).__name__}: {exc}"],
        }


def _publish_plan(
    project_root: Path,
    apply: bool,
    platform_override: str,
    preview_dir: Path | None,
    register: bool,
    counters: dict[str, int],
) -> tuple[int, dict[str, Any]]:
    # Step 0: Gate 0 —— 资产看板必须先合法，否则不得触发任何外部副作用
    g0_errs = vdp.validate_gate_0(project_root)
    if g0_errs:
        return 1, {
            "status": "gate_failed",
            "stage": "gate_0",
            "created": 0,
            "updated": 0,
            "errors": g0_errs,
        }

    # Step 1: Always run Gate 1 (--enrich) & Gate 2 before any external action
    g1_errs, sched = vdp.validate_gate_1(project_root, enrich=True)
    g2_errs = vdp.validate_gate_2(project_root)
    all_errs = g1_errs + g2_errs
    if all_errs:
        return 1, {
            "status": "gate_failed",
            "stage": "gate_1_2",
            "created": 0,
            "updated": 0,
            "errors": all_errs,
        }

    plan_path = project_root / "docs" / "03-delivery-plan" / "issues-plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    plan_version = str(plan.get("plan_version", "1.0.0"))
    by_key = {item["plan_key"]: item for item in plan["issues"]}
    topo_order = sched["topo_order"]

    ref_map: dict[str, str] = {
        k: str(item["external_issue_ref"])
        for k, item in by_key.items()
        if item.get("external_issue_ref")
    }

    if not apply:
        out_dir = preview_dir or (project_root / "docs" / "03-delivery-plan" / "rendered-issues")
        out_dir.mkdir(parents=True, exist_ok=True)
        rendered_files: list[str] = []
        for key in topo_order:
            body = render_issue_body(by_key[key], plan_version, ref_map)
            target = out_dir / f"{key}.md"
            target.write_text(f"# {by_key[key]['title']}\n\n{body}", encoding="utf-8")
            rendered_files.append(str(target.relative_to(project_root)))
        result: dict[str, Any] = {
            "status": "dry_run_ok",
            "issue_count": len(topo_order),
            "ready_frontier": sched["ready_frontier"],
            "critical_path": sched["critical_path"],
            "rendered_files": rendered_files,
        }
        if register:
            try:
                register_delivery_plan(project_root)
            except Exception as exc:  # noqa: BLE001
                return 1, {
                    "status": "publish_interrupted",
                    "stage": "asset_registration",
                    "created": 0,
                    "updated": 0,
                    "errors": [f"{type(exc).__name__}: {exc}"],
                }
            result["registered_asset"] = DELIVERY_PLAN_ASSET
        return 0, result

    try:
        detected_platform = detect_platform(project_root)
    except Exception as exc:  # noqa: BLE001 - 例如 git 不可用
        return 1, {
            "status": "platform_detection_failed",
            "created": 0,
            "updated": 0,
            "errors": [f"{type(exc).__name__}: {exc}"],
        }
    platform = platform_override.strip().lower() or (detected_platform or "")
    if platform not in {"github", "gitlab"}:
        return 1, {
            "status": "unsupported_platform",
            "created": 0,
            "updated": 0,
            "errors": [
                "未能自动识别 GitHub 或 GitLab 远端（可使用 --platform github|gitlab，或对非常规平台交由 Agent 按平台 Skill 消费 rendered-issues/ 发布）"
            ],
        }

    for key in topo_order:
        item = by_key[key]
        body = render_issue_body(item, plan_version, ref_map)
        try:
            if platform == "github":
                ref, action = _sync_github_issue(project_root, item, body)
            else:
                ref, action = _sync_gitlab_issue(project_root, item, body)
        except Exception as exc:  # noqa: BLE001 - gh/glab 缺失、鉴权失败、返回非法 JSON 等
            return 1, {
                "status": "publish_interrupted",
                "stage": "issue_sync",
                "platform": platform,
                "created": counters["created"],
                "updated": counters["updated"],
                "failed_plan_key": key,
                "errors": [f"{type(exc).__name__}: {exc}"],
                "resume_hint": "已同步条目的 external_issue_ref 已即时回写，重跑同一条命令即可按 plan_key 幂等续跑",
            }
        item["external_issue_ref"] = ref
        ref_map[key] = ref
        if action == "created":
            counters["created"] += 1
        else:
            counters["updated"] += 1
        # Persist immediately after every issue for crash-safe idempotency
        plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Register delivery-plan on ASSETS.md and verify Gate 3
    try:
        register_delivery_plan(project_root)
    except Exception as exc:  # noqa: BLE001
        return 1, {
            "status": "publish_interrupted",
            "stage": "asset_registration",
            "platform": platform,
            "created": counters["created"],
            "updated": counters["updated"],
            "errors": [f"{type(exc).__name__}: {exc}"],
        }
    g3_errs = vdp.validate_gate_3(project_root, require_published=True)
    if g3_errs:
        return 1, {
            "status": "gate3_failed",
            "platform": platform,
            "created": counters["created"],
            "updated": counters["updated"],
            "errors": g3_errs,
        }

    return 0, {
        "status": "published",
        "platform": platform,
        "created": counters["created"],
        "updated": counters["updated"],
        "ready_frontier": sched["ready_frontier"],
        "critical_path": sched["critical_path"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Zero-token Terraform-style Dry-Run / Apply Issue Publisher.")
    parser.add_argument("--project-root", required=True)
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--dry-run", action="store_true", help="默认模式：校核门禁、派生处方并渲染预览 Markdown，不触碰远端")
    mode_group.add_argument("--apply", action="store_true", help="按拓扑序以 plan_key 幂等同步至 GitHub/GitLab 并回写 external_issue_ref")
    parser.add_argument("--platform", default="", choices=["", "github", "gitlab"], help="显式指定目标托管平台")
    parser.add_argument("--register", action="store_true", help="把交付计划登记到 ASSETS.md（复用脚本内封装的 asset_board.upsert_asset）")
    args = parser.parse_args()

    try:
        code, result = publish_plan(
            Path(args.project_root).resolve(),
            apply=args.apply,
            platform_override=args.platform,
            register=args.register,
        )
    except Exception as exc:  # noqa: BLE001 - 绝不抛裸 traceback
        code, result = 1, {
            "status": "publish_interrupted",
            "stage": "unexpected",
            "created": 0,
            "updated": 0,
            "errors": [f"{type(exc).__name__}: {exc}"],
        }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
