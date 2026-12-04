#!/usr/bin/env python3
"""WF-E1 Phase 4 PR/MR 推送器（publish_pr.py）。

职责：
  1. **幂等** 查找既有 PR/MR：同一分支已有 PR/MR 时直接复用，绝不重复创建。
  2. **1 Issue = 1 Branch = 1 PR**：分支必须包含 ``plan_key``；若平台上已存在携带同一
     ``plan_key`` 但分支不同的 PR/MR，判定为违规并拒绝创建。
  3. **绝不 merge**：本脚本不含任何 merge / merge-queue / approve 调用。
  4. ``--smoke``：冒烟模式，**禁止 push 与任何远端写操作**，直接返回 fake ``pr_opened`` 回执。
  5. 输出结构化回执并落盘 ``<artifacts-dir>/<plan_key>/delivery-receipt.json``。

用法：
    python3 scripts/publish_pr.py --project-root <worktree> --issue-envelope <path> \
        --branch <branch> --base-ref main --platform <auto|github|gitlab> \
        --plan-key <key> --artifacts-dir <dir> [--smoke] [--json]

退出码：0 成功（PR 已存在或已创建）；1 普通失败；2 人工红线（1:1:1 违规）。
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
PACKAGE_ROOT = SCRIPT_DIR.parent
SKILL_ROOT = PACKAGE_ROOT
SKILLS_ROOT = PACKAGE_ROOT.parent
RESOURCE_ROOT = None if SKILLS_ROOT.parent.name == ".agents" else PACKAGE_ROOT.parents[2]

_JSON_SCHEMA_DIR = SKILL_ROOT / "tools"
if not (_JSON_SCHEMA_DIR / "json_schema.py").is_file() and RESOURCE_ROOT is not None:
    _JSON_SCHEMA_DIR = RESOURCE_ROOT / "tools"
if str(_JSON_SCHEMA_DIR) not in sys.path:
    sys.path.insert(0, str(_JSON_SCHEMA_DIR))

import json_schema  # noqa: E402

SCHEMA_DIR = SKILL_ROOT / "schemas"
ISSUE_ENVELOPE_SCHEMA = SCHEMA_DIR / "issue-envelope.schema.json"
DELIVERY_RECEIPT_SCHEMA = SCHEMA_DIR / "delivery-receipt.schema.json"

# 禁止出现的远端写语义：任何 merge / approve / close 动作都不得出现在本脚本中。
FORBIDDEN_VERBS = ("merge", "approve", "reopen", "close")
SMOKE_PR_URL_TEMPLATE = "https://smoke.invalid/pr/{plan_key}"
MOCK_PR_URL_TEMPLATE = "https://mock.invalid/pr/{plan_key}"
URL_RE = re.compile(r"https?://[^\s]+")


# --------------------------------------------------------------------------- #
# 通用工具
# --------------------------------------------------------------------------- #
def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _write_json_atomic(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _run(argv: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    lowered = [part.lower() for part in argv]
    for verb in FORBIDDEN_VERBS:
        if verb in lowered:
            raise RuntimeError(f"publish_pr 绝不执行合并类动作，收到: {' '.join(argv)}")
    try:
        return subprocess.run(argv, cwd=str(cwd), capture_output=True, text=True, shell=False)
    except OSError as exc:
        raise RuntimeError(f"无法执行 {' '.join(argv)}: {exc}") from exc


def _resolve_registry_root(project_root: Path) -> Path:
    """Worktree 的 slots.json 位于主仓根；通过 git-common-dir 反推主仓。"""
    try:
        proc = subprocess.run(
            ["git", "-C", str(project_root), "rev-parse", "--path-format=absolute", "--git-common-dir"],
            capture_output=True,
            text=True,
            shell=False,
        )
    except OSError:
        return project_root
    if proc.returncode != 0:
        return project_root
    common = Path((proc.stdout or "").strip())
    if not common.is_absolute():
        common = (project_root / common).resolve()
    if common.name == ".git":
        return common.parent
    return common.parent if common.is_dir() else project_root


def detect_platform(project_root: Path, requested: str) -> str:
    if requested and requested != "auto":
        if requested not in ("github", "gitlab", "mock"):
            raise RuntimeError(f"不支持的托管平台: {requested}")
        return requested
    proc = subprocess.run(
        ["git", "remote", "-v"],
        cwd=str(project_root),
        capture_output=True,
        text=True,
        shell=False,
    )
    output = (proc.stdout or "").lower()
    if "github.com" in output or "github" in output:
        return "github"
    if "gitlab" in output:
        return "gitlab"
    raise RuntimeError("无法从 git remote -v 判定托管平台，请显式传入 --platform github|gitlab")


# --------------------------------------------------------------------------- #
# PR/MR 列举与解析
# --------------------------------------------------------------------------- #
def _normalize_pr(item: dict[str, Any], platform: str) -> dict[str, Any]:
    if platform == "github":
        return {
            "number": item.get("number"),
            "url": item.get("url") or "",
            "state": item.get("state") or "",
            "head": item.get("headRefName") or "",
            "title": item.get("title") or "",
            "body": item.get("body") or "",
        }
    return {
        "number": item.get("iid") or item.get("id"),
        "url": item.get("web_url") or item.get("url") or "",
        "state": item.get("state") or "",
        "head": item.get("source_branch") or item.get("sourceBranch") or "",
        "title": item.get("title") or "",
        "body": item.get("description") or item.get("body") or "",
    }


def _parse_pr_list(platform: str, stdout: str) -> list[dict[str, Any]]:
    text = (stdout or "").strip()
    if not text:
        return []
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        data = None
    if isinstance(data, list):
        return [_normalize_pr(item, platform) for item in data if isinstance(item, dict)]
    if isinstance(data, dict) and isinstance(data.get("nodes"), list):
        return [_normalize_pr(item, platform) for item in data["nodes"] if isinstance(item, dict)]

    # 退化为文本解析：抽取 (分支, URL) 组合。
    results: list[dict[str, Any]] = []
    for line in text.splitlines():
        match = URL_RE.search(line)
        if not match:
            continue
        url = match.group(0).rstrip(".,)")
        head = ""
        for token in re.split(r"[\s|]+", line):
            token = token.strip()
            if "/" in token and not token.startswith("http") and "://" not in token:
                head = token
                break
        results.append(
            {
                "number": None,
                "url": url,
                "state": "",
                "head": head,
                "title": line.strip(),
                "body": "",
            }
        )
    return results


def list_pull_requests(platform: str, branch: str, project_root: Path) -> list[dict[str, Any]]:
    if platform == "github":
        argv = [
            "gh",
            "pr",
            "list",
            "--state",
            "all",
            "--limit",
            "100",
            "--json",
            "number,url,state,headRefName,title,body",
        ]
    else:
        argv = ["glab", "mr", "list", "--all", "--output", "json"]

    proc = _run(argv, project_root)
    if proc.returncode != 0:
        raise RuntimeError(
            f"列举 PR/MR 失败（{platform}，退出码 {proc.returncode}）：{(proc.stderr or proc.stdout or '').strip()}"
        )
    return _parse_pr_list(platform, proc.stdout or "")


# --------------------------------------------------------------------------- #
# PR 正文
# --------------------------------------------------------------------------- #
def render_pr_body(
    plan_key: str,
    envelope: dict[str, Any],
    issue: dict[str, Any] | None,
    justification: dict[str, Any] | None,
) -> str:
    lines: list[str] = []
    lines.append(f"**Plan Key**: `{plan_key}`")
    lines.append("")
    lines.append("## 验收标准")
    lines.append("")
    acs = envelope.get("acceptance_criteria") or []
    if acs:
        lines.append("| AC-ID | 类型 | 描述 | 验证命令 |")
        lines.append("| --- | --- | --- | --- |")
        for ac in acs:
            if not isinstance(ac, dict):
                continue
            lines.append(
                f"| {ac.get('id', '')} | {ac.get('verify_type', '')} | {ac.get('description', '')} "
                f"| `{ac.get('command', '')}` |"
            )
    else:
        lines.append("_（无验收标准）_")
    lines.append("")

    anchors = envelope.get("docs_anchors") or []
    if anchors:
        lines.append("## 权威设计锚点")
        lines.append("")
        for anchor in anchors:
            lines.append(f"- `{anchor}`")
        lines.append("")

    write_paths = envelope.get("write_paths") or []
    if write_paths:
        lines.append("## 写入范围")
        lines.append("")
        for path in write_paths:
            lines.append(f"- `{path}`")
        lines.append("")

    if justification and justification.get("rows"):
        lines.append("<!-- test-diff-justification -->")
        lines.append("| test_file | modified_test | docs_anchor | reason_type | justification |")
        lines.append("| --- | --- | --- | --- | --- |")
        for row in justification.get("rows") or []:
            if not isinstance(row, dict):
                continue
            lines.append(
                f"| {row.get('test_file', '')} | {row.get('modified_test', '')} | {row.get('docs_anchor', '')} "
                f"| {row.get('reason_type', '')} | {row.get('justification', '')} |"
            )
        lines.append("<!-- /test-diff-justification -->")
        lines.append("")

    if issue and issue.get("issue_ref"):
        issue_ref_str = str(issue.get("issue_ref"))
        lines.append(f"来源 Issue: {issue_ref_str}（claim_ref: {issue.get('claim_ref', '')}）")
        num_match = re.search(r"(?:#|/(?:issues|work_items)/)([1-9][0-9]*)(?:$|[/?#\s])", issue_ref_str)
        if not num_match and re.fullmatch(r"[1-9][0-9]*", issue_ref_str.strip()):
            num_match = re.fullmatch(r"([1-9][0-9]*)", issue_ref_str.strip())
        if num_match:
            lines.append("")
            lines.append(f"Closes #{num_match.group(1)}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #
def publish_pr(
    project_root: Path,
    issue_envelope_path: Path,
    branch: str,
    base_ref: str,
    platform: str,
    plan_key: str,
    artifacts_dir: Path,
    smoke: bool = False,
    remote: str = "origin",
    title: str = "",
    issue_ref_override: str = "",
    claim_ref_override: str = "",
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "status": "failed",
        "script": "publish_pr",
        "plan_key": plan_key,
        "issue_ref": "",
        "claim_ref": "",
        "branch": branch,
        "base_ref": base_ref,
        "platform": platform,
        "slot_id": None,
        "artifacts_dir": "",
        "issue_envelope": str(issue_envelope_path),
        "pr_url": "",
        "reused": False,
        "smoke": bool(smoke),
        "merged": False,
        "errors": [],
        "warnings": [],
    }

    plan_dir = artifacts_dir / plan_key
    result["artifacts_dir"] = str(plan_dir)

    envelope = _read_json(issue_envelope_path)
    if not isinstance(envelope, dict):
        result["errors"].append(f"无法读取 issue envelope: {issue_envelope_path}")
        return result

    schema = _read_json(ISSUE_ENVELOPE_SCHEMA) or {}
    envelope_errors = json_schema.validate_instance(envelope, schema)
    if envelope_errors:
        result["errors"].extend(f"issue envelope: {msg}" for msg in envelope_errors)
        return result

    envelope_plan_key = str(envelope.get("plan_key") or "")
    if plan_key and envelope_plan_key and envelope_plan_key != plan_key:
        result["errors"].append(
            f"issue envelope plan_key={envelope_plan_key!r} 与 --plan-key {plan_key!r} 不一致"
        )
        return result
    if not plan_key:
        plan_key = envelope_plan_key

    if not branch:
        result["errors"].append("--branch 不能为空")
        return result
    if plan_key.lower() not in branch.lower():
        result["errors"].append(
            f"分支 {branch!r} 必须包含 plan_key {plan_key!r}（1 Issue = 1 Branch = 1 PR）"
        )
        result["status"] = "red_line"
        return result

    issue_payload = _read_json(plan_dir / "issue.json")
    issue_info: dict[str, Any] = {}
    if isinstance(issue_payload, dict):
        issue_info = {
            "issue_ref": str(issue_payload.get("issue_ref") or ""),
            "claim_ref": str((issue_payload.get("claim_receipt") or {}).get("claim_ref") or ""),
            "title": str(((issue_payload.get("fetched_issue") or {}) or {}).get("title") or ""),
        }
    result["issue_ref"] = issue_info.get("issue_ref", "") or issue_ref_override
    result["claim_ref"] = issue_info.get("claim_ref", "") or claim_ref_override
    registry_root = _resolve_registry_root(project_root)
    registry = _read_json(registry_root / ".issue-delivery" / "slots.json")
    if isinstance(registry, dict):
        lease = (registry.get("slots") or {}).get(plan_key)
        if isinstance(lease, dict):
            try:
                result["slot_id"] = int(lease.get("slot_id", 0))
            except (TypeError, ValueError):
                result["slot_id"] = 0
    if not result["issue_ref"]:
        result["issue_ref"] = "unknown"
        result["warnings"].append("缺少 issue.json 且未提供 --issue-ref：回执 issue_ref 使用占位值 unknown")
    if not result["claim_ref"]:
        result["claim_ref"] = "unknown"
        result["warnings"].append("缺少 issue.json 且未提供 --claim-ref：回执 claim_ref 使用占位值 unknown")

    justification = _load_justification(plan_dir)

    issue_num_match = re.search(r"(?:#|/(?:issues|work_items)/)([1-9][0-9]*)(?:$|[/?#\s])", result["issue_ref"])
    if not issue_num_match and re.fullmatch(r"[1-9][0-9]*", result["issue_ref"].strip()):
        issue_num_match = re.fullmatch(r"([1-9][0-9]*)", result["issue_ref"].strip())
    issue_suffix = f" (#{issue_num_match.group(1)})" if issue_num_match else ""
    default_summary = f"{envelope.get('subsystem_id', 'core')} slice delivery".strip()
    pr_title = title or issue_info.get("title") or f"feat({plan_key.lower()}): {default_summary}{issue_suffix}"
    body = render_pr_body(plan_key, envelope, issue_info or None, justification)

    # ---- smoke / mock 平台：禁止 push 与任何远端写操作 ----
    if smoke:
        result["status"] = "pr_opened"
        result["pr_url"] = SMOKE_PR_URL_TEMPLATE.format(plan_key=plan_key)
        result["reused"] = False
        result["warnings"].append("smoke 模式：未执行 push / PR 创建等任何远端写操作")
        _write_delivery_receipt(project_root, plan_dir, plan_key, result, artifacts_dir)
        return result

    try:
        resolved_platform = detect_platform(project_root, platform)
    except RuntimeError as exc:
        result["errors"].append(str(exc))
        return result
    result["platform"] = resolved_platform

    if resolved_platform == "mock":
        result["status"] = "pr_opened"
        result["pr_url"] = MOCK_PR_URL_TEMPLATE.format(plan_key=plan_key)
        result["reused"] = False
        result["warnings"].append("mock 平台：未执行 push / PR 创建等任何远端读写操作")
        _write_delivery_receipt(project_root, plan_dir, plan_key, result, artifacts_dir)
        return result

    try:
        existing = list_pull_requests(resolved_platform, branch, project_root)
    except RuntimeError as exc:
        result["errors"].append(str(exc))
        return result

    same_branch = [item for item in existing if item.get("head") == branch]
    other_plan_key = [
        item
        for item in existing
        if item.get("head") != branch
        and plan_key.lower() in f"{item.get('title', '')} {item.get('body', '')}".lower()
    ]
    if other_plan_key:
        result["status"] = "red_line"
        result["errors"].append(
            f"平台已存在携带 plan_key {plan_key} 的其他 PR/MR（分支 {other_plan_key[0].get('head')}），"
            "违反 1 Issue = 1 Branch = 1 PR，拒绝创建"
        )
        return result

    if same_branch:
        result["status"] = "pr_opened"
        result["pr_url"] = same_branch[0].get("url") or ""
        result["reused"] = True
        result["warnings"].append(f"复用既有 PR/MR：{result['pr_url']}")
        _write_delivery_receipt(project_root, plan_dir, plan_key, result, artifacts_dir)
        return result

    push = subprocess.run(
        ["git", "-C", str(project_root), "push", "-u", remote, branch],
        capture_output=True,
        text=True,
        shell=False,
    )
    if push.returncode != 0:
        result["errors"].append(
            f"git push 失败（退出码 {push.returncode}）：{(push.stderr or push.stdout or '').strip()}"
        )
        return result

    if resolved_platform == "github":
        argv = [
            "gh",
            "pr",
            "create",
            "--base",
            base_ref,
            "--head",
            branch,
            "--title",
            pr_title,
            "--body",
            body,
        ]
    else:
        argv = [
            "glab",
            "mr",
            "create",
            "--source-branch",
            branch,
            "--target-branch",
            base_ref,
            "--title",
            pr_title,
            "--description",
            body,
        ]

    proc = _run(argv, project_root)
    if proc.returncode != 0:
        result["errors"].append(
            f"创建 PR/MR 失败（退出码 {proc.returncode}）：{(proc.stderr or proc.stdout or '').strip()}"
        )
        return result

    output = f"{proc.stdout or ''}\n{proc.stderr or ''}"
    match = URL_RE.search(output)
    result["status"] = "pr_opened"
    result["pr_url"] = match.group(0).rstrip(".,)") if match else ""
    result["reused"] = False
    if not result["pr_url"]:
        result["warnings"].append("PR/MR 已创建但未解析到 URL")
    _write_delivery_receipt(project_root, plan_dir, plan_key, result, artifacts_dir)
    return result


def _load_justification(plan_dir: Path) -> dict[str, Any] | None:
    json_path = plan_dir / "test-diff-justification.json"
    payload = _read_json(json_path)
    if isinstance(payload, dict):
        return payload

    markdown_path = plan_dir / "test-diff-justification.md"
    if not markdown_path.is_file():
        return None
    text = markdown_path.read_text(encoding="utf-8")
    match = re.search(
        r"<!--\s*test-diff-justification\s*-->(.*?)<!--\s*/test-diff-justification\s*-->",
        text,
        flags=re.DOTALL,
    )
    if not match:
        return None
    lines = [line.strip() for line in match.group(1).splitlines() if line.strip().startswith("|")]
    if len(lines) < 3:
        return None
    headers = [cell.strip() for cell in lines[0].strip("|").split("|")]
    rows: list[dict[str, str]] = []
    for line in lines[2:]:
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) != len(headers):
            continue
        rows.append(dict(zip(headers, cells)))
    return {"rows": rows} if rows else None


def _write_delivery_receipt(
    project_root: Path,
    plan_dir: Path,
    plan_key: str,
    result: dict[str, Any],
    artifacts_dir: Path,
) -> None:
    """落盘 delivery receipt（符合 delivery-receipt.schema.json）。"""
    slot_id = int(result.get("slot_id") or 0)
    worktree_status = "not_created"
    registry_root = _resolve_registry_root(project_root)
    registry = _read_json(registry_root / ".issue-delivery" / "slots.json")
    if isinstance(registry, dict):
        lease = (registry.get("slots") or {}).get(plan_key)
        if isinstance(lease, dict):
            try:
                slot_id = int(lease.get("slot_id", slot_id))
            except (TypeError, ValueError):
                pass
            worktree = Path(str(lease.get("worktree_path") or ""))
            if str(lease.get("worktree_path") or "") and worktree.exists():
                worktree_status = "preserved"

    receipt = {
        "status": result.get("status", "pr_opened"),
        "plan_key": plan_key,
        "issue_ref": result.get("issue_ref", ""),
        "claim_ref": result.get("claim_ref", ""),
        "branch": result.get("branch", ""),
        "slot_id": slot_id,
        "artifacts_dir": str(plan_dir),
        "pr_url": result.get("pr_url", ""),
        "cleanup": {
            "runtime_released": False,
            "ports_released": False,
            "database_released": False,
            "worktree_status": worktree_status,
        },
    }
    schema = _read_json(DELIVERY_RECEIPT_SCHEMA) or {}
    errors = json_schema.validate_instance(receipt, schema)
    if errors:
        result.setdefault("warnings", []).append(
            "delivery receipt 未通过 Schema 校验：" + "; ".join(errors)
        )
        return
    _write_json_atomic(plan_dir / "delivery-receipt.json", receipt)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="WF-E1 PR/MR 推送器")
    parser.add_argument("--project-root", required=True, help="工作树根目录")
    parser.add_argument("--issue-envelope", required=True, help="issue envelope JSON 路径")
    parser.add_argument("--branch", required=True)
    parser.add_argument("--base-ref", default="main")
    parser.add_argument("--platform", default="auto", choices=["auto", "github", "gitlab", "mock"])
    parser.add_argument("--plan-key", default="")
    parser.add_argument("--artifacts-dir", required=True, help="产物根目录（内部按 <plan_key> 分层）")
    parser.add_argument("--remote", default="origin")
    parser.add_argument("--title", default="")
    parser.add_argument("--issue-ref", default="", help="Issue 引用（缺省从 <artifacts-dir>/<plan_key>/issue.json 读取）")
    parser.add_argument("--claim-ref", default="", help="领单回执引用（缺省从 issue.json 读取）")
    parser.add_argument("--smoke", action="store_true", help="冒烟模式：禁止 push 与远端写操作")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    project_root = Path(args.project_root).expanduser().resolve()
    envelope_path = Path(args.issue_envelope).expanduser().resolve()
    artifacts_dir = Path(args.artifacts_dir).expanduser().resolve()

    payload = publish_pr(
        project_root=project_root,
        issue_envelope_path=envelope_path,
        branch=args.branch,
        base_ref=args.base_ref,
        platform=args.platform,
        plan_key=args.plan_key,
        artifacts_dir=artifacts_dir,
        smoke=args.smoke,
        remote=args.remote,
        title=args.title,
        issue_ref_override=args.issue_ref,
        claim_ref_override=args.claim_ref,
    )

    if payload.get("status") in ("pr_opened",):
        code = 0
    elif payload.get("status") == "red_line":
        code = 2
    else:
        code = 1

    if args.json:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        sys.stdout.flush()
    else:
        for message in payload.get("errors", []):
            print(f"[ERROR] {message}")
        for message in payload.get("warnings", []):
            print(f"[WARN] {message}")
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
