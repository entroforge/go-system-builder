#!/usr/bin/env python3
"""WF-E1 Phase 0 只读领单装载器（load_issue.py）。

职责：
  1. 通过 ``gh`` / ``glab`` **只读** 拉取托管平台 Issue 正文。
     本脚本绝不领取（claim）、绝不打标签（label）、绝不执行 CAS 写入，
     只允许 ``issue view`` / ``issue list`` 这类读取型子命令。
  2. 校验外部领单回执（Claim Receipt）：``status=claimed``、``issue_ref`` 与
     ``plan_key`` 匹配、``expectedClaimant`` 与 ``claimed_by`` 匹配。
  3. 解析 Issue 正文中的新式 ``<!-- issue-envelope ... -->`` 载荷；
     若缺少 ``docs_anchors`` / ``acceptance_criteria``，先回退到
     ``docs/03-delivery-plan/issues-plan.json``，再回退到 5 区块 Markdown 正文解析。
  4. 落盘 ``<artifacts-dir>/<plan_key>/issue.json`` 与
     ``<artifacts-dir>/<plan_key>/issue-envelope.json``，并输出单一结构化回执。

用法：
    python3 scripts/load_issue.py --project-root <root> --issue <ref> \
        --platform <auto|github|gitlab> --claim-receipt <path> \
        --expected-claimant <name> --artifacts-dir <dir> [--json]

退出码：0 成功；1 普通失败（契约不符 / 领单校验失败）；2 人工红线。
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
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
CLAIM_RECEIPT_SCHEMA = SCHEMA_DIR / "claim-receipt.schema.json"
ISSUE_ENVELOPE_SCHEMA = SCHEMA_DIR / "issue-envelope.schema.json"

ISSUES_PLAN_RELATIVE = Path("docs") / "03-delivery-plan" / "issues-plan.json"

# 本脚本允许触达的托管平台只读子命令白名单：出现任何写操作立即拒绝执行。
READ_ONLY_REMOTE_COMMANDS: tuple[tuple[str, ...], ...] = (
    ("gh", "issue", "view"),
    ("gh", "issue", "list"),
    ("glab", "issue", "view"),
    ("glab", "issue", "list"),
)

ENVELOPE_BLOCK_RE = re.compile(
    r"<!--\s*issue-envelope\b(?P<payload>.*?)-->", re.IGNORECASE | re.DOTALL
)


def envelope_block(envelope: dict[str, Any]) -> str:
    """渲染新式 ``<!-- issue-envelope ... -->`` 隐藏载荷。"""
    return "<!-- issue-envelope\n" + json.dumps(envelope, ensure_ascii=False, indent=2) + "\n-->\n"

SECTION_RE = re.compile(r"^##\s+(\d+)\s*[.、]\s*(.*)$")
BACKTICK_RE = re.compile(r"`([^`]+)`")
AC_LINE_RE = re.compile(
    r"^[-*]\s*\[(?P<mark>[ xX])\]\s*`?\[(?P<verify>[^\]]+)\]`?\s*"
    r"(?P<id>[A-Za-z0-9][A-Za-z0-9_\-]*)\s*[：:]\s*(?P<desc>.+?)\s*$"
)
AC_COMMAND_RE = re.compile(r"^\s*[-*]\s*(?:验证命令|verify command|command)\s*[：:]\s*`(?P<cmd>[^`]+)`\s*$", re.IGNORECASE)


# --------------------------------------------------------------------------- #
# 通用工具
# --------------------------------------------------------------------------- #
def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _load_schema(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"无法读取 Schema {path}: {exc}") from exc


def _write_json_atomic(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _normalize_ref(ref: str) -> str:
    """把 ``#101`` / ``101`` / Issue URL 归一化为可比较的标识。"""
    value = (ref or "").strip()
    if not value:
        return ""
    if value.startswith("#"):
        return value[1:].strip()
    match = re.search(r"/(?:issues|mr|iid)/(\d+)", value)
    if match:
        return match.group(1)
    return value.rstrip("/").lower()


def _run(argv: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """执行只读子进程；shell=False，禁止任何 shell 拼接。"""
    if tuple(argv[:3]) not in READ_ONLY_REMOTE_COMMANDS:
        raise RuntimeError(f"load_issue 只允许只读子命令，收到: {' '.join(argv)}")
    try:
        return subprocess.run(argv, cwd=str(cwd), capture_output=True, text=True, shell=False)
    except OSError as exc:
        raise RuntimeError(f"无法执行 {' '.join(argv)}: {exc}") from exc


# --------------------------------------------------------------------------- #
# 平台探测与 Issue 拉取
# --------------------------------------------------------------------------- #
def detect_platform(project_root: Path, requested: str) -> str:
    """``auto`` 时依据 ``git remote -v`` 判定 github / gitlab；``mock`` 时完全离线。"""
    if requested and requested != "auto":
        if requested not in ("github", "gitlab", "mock"):
            raise RuntimeError(f"不支持的托管平台: {requested}")
        return requested
    try:
        proc = subprocess.run(
            ["git", "remote", "-v"],
            cwd=str(project_root),
            capture_output=True,
            text=True,
            shell=False,
        )
    except OSError as exc:  # pragma: no cover - 环境异常
        raise RuntimeError(f"无法执行 git remote: {exc}") from exc
    output = (proc.stdout or "").lower()
    if "github.com" in output or "github" in output:
        return "github"
    if "gitlab" in output:
        return "gitlab"
    raise RuntimeError("无法从 git remote -v 判定托管平台，请显式传入 --platform github|gitlab")


def fetch_issue(platform: str, issue_ref: str, project_root: Path) -> dict[str, Any]:
    """只读拉取 Issue 详情，统一成 ``{ref, number, title, body, url, state, labels}``。"""
    if platform == "github":
        argv = [
            "gh",
            "issue",
            "view",
            issue_ref,
            "--json",
            "number,title,body,state,url,labels",
        ]
    else:
        argv = ["glab", "issue", "view", issue_ref, "--output", "json"]

    proc = _run(argv, project_root)
    if proc.returncode != 0:
        raise RuntimeError(
            f"拉取 Issue 失败（{platform} {issue_ref}，退出码 {proc.returncode}）："
            f"{(proc.stderr or proc.stdout or '').strip()}"
        )
    try:
        raw = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Issue 响应不是合法 JSON: {exc}") from exc

    if platform == "github":
        labels = [str(item.get("name", "")) for item in (raw.get("labels") or []) if isinstance(item, dict)]
        return {
            "ref": f"#{raw.get('number')}" if raw.get("number") is not None else issue_ref,
            "number": raw.get("number"),
            "title": raw.get("title") or "",
            "body": raw.get("body") or "",
            "url": raw.get("url") or "",
            "state": raw.get("state") or "",
            "labels": labels,
        }

    labels = raw.get("labels") or []
    label_names = [str(item.get("name", "")) if isinstance(item, dict) else str(item) for item in labels]
    return {
        "ref": f"#{raw.get('iid')}" if raw.get("iid") is not None else issue_ref,
        "number": raw.get("iid"),
        "title": raw.get("title") or "",
        "body": raw.get("description") or "",
        "url": raw.get("web_url") or "",
        "state": raw.get("state") or "",
        "labels": label_names,
    }


def fetch_issue_mock(issue_ref: str) -> dict[str, Any]:
    """离线 mock：把 ``--issue`` 视作本地 Issue JSON 文件路径。

    支持三种文件形态：
      1. 含 ``envelope`` 字段：直接给出 envelope 对象（正文可另带 5 区块 Markdown）；
      2. 含 ``body`` 字段：视为托管平台返回的 Issue 载荷，正文内自带 envelope；
      3. 直接给出载荷字段（``plan_key`` / ``issue_ref`` / ``claim_ref`` /
         ``docs_anchors`` / ``acceptance_criteria`` / ``write_paths`` 等）：
         自动合成为新式 ``<!-- issue-envelope -->`` 正文。
    """
    path = Path(issue_ref).expanduser()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"mock Issue 文件不可读: {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError(f"mock Issue 文件必须是 JSON 对象: {path}")

    common = {
        "ref": str(
            data.get("ref")
            or data.get("issue_ref")
            or (f"#{data['number']}" if data.get("number") is not None else "")
        ),
        "number": data.get("number"),
        "title": data.get("title") or "",
        "body": data.get("body") or "",
        "url": data.get("url") or "",
        "state": data.get("state") or "",
        "labels": data.get("labels") or [],
    }

    explicit_envelope = data.get("envelope")
    if isinstance(explicit_envelope, dict) and explicit_envelope.get("plan_key"):
        payload = dict(common)
        payload["envelope"] = dict(explicit_envelope)
        return payload

    if "body" in data:
        return common

    reserved = {"issue_ref", "claim_ref", "title", "url", "state", "number", "labels", "ref", "envelope"}
    envelope = {key: value for key, value in data.items() if key not in reserved}
    payload = dict(common)
    payload["body"] = envelope_block(envelope)
    payload["envelope"] = envelope
    return payload


# --------------------------------------------------------------------------- #
# Envelope 解析与回退
# --------------------------------------------------------------------------- #
def parse_envelope_from_body(body: str) -> dict[str, Any] | None:
    """解析新式 ``<!-- issue-envelope {...} -->`` 隐藏载荷。"""
    for match in ENVELOPE_BLOCK_RE.finditer(body or ""):
        payload = match.group("payload").strip()
        if not payload:
            continue
        try:
            data = json.loads(payload)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and data.get("plan_key"):
            return data
    return None


def _looks_like_anchor(token: str) -> bool:
    if not token or " " in token:
        return False
    return token.startswith("docs/") or "/" in token or "#" in token


def _heading_slug(heading: str) -> str:
    value = re.sub(r"\s*\{#[^}]+\}\s*$", "", heading).strip().lower()
    value = re.sub(r"[^\w\s-]", "", value, flags=re.UNICODE)
    return re.sub(r"[\s]+", "-", value)


def validate_docs_anchors(project_root: Path, anchors: list[str]) -> list[str]:
    """校验 docs_anchors 文件存在，且 Markdown 标题锚点可解析。"""
    errors: list[str] = []
    for anchor in anchors:
        path_part, separator, fragment = str(anchor).partition("#")
        path = project_root / path_part
        if not path.is_file():
            errors.append(f"docs_anchor 文件不存在: {anchor}")
            continue
        if not separator or not fragment:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if re.search(r"\{#" + re.escape(fragment) + r"\}", text):
            continue
        headings = re.findall(r"^#{1,6}\s+(.+?)\s*$", text, flags=re.MULTILINE)
        if fragment not in {_heading_slug(heading) for heading in headings}:
            errors.append(f"docs_anchor 标题锚点不存在: {anchor}")
    return errors


def parse_legacy_sections(body: str) -> dict[str, Any]:
    """回退解析：旧式 5 区块 Markdown 正文。

    - 区块 2：权威设计锚点（docs_anchors）
    - 区块 3：允许写入（write_paths）
    - 区块 5：可机验验收标准（acceptance_criteria）
    """
    sections: dict[int, list[str]] = {}
    current: int | None = None
    for line in (body or "").splitlines():
        match = SECTION_RE.match(line.strip())
        if match:
            current = int(match.group(1))
            sections.setdefault(current, [])
            continue
        if current is not None:
            sections[current].append(line)

    docs_anchors: list[str] = []
    for line in sections.get(2, []):
        for token in BACKTICK_RE.findall(line):
            token = token.strip()
            if _looks_like_anchor(token) and token not in docs_anchors:
                docs_anchors.append(token)

    write_paths: list[str] = []
    for line in sections.get(3, []):
        if "允许写入" not in line and "write_paths" not in line:
            continue
        for token in BACKTICK_RE.findall(line):
            token = token.strip()
            if token and token not in write_paths:
                write_paths.append(token)

    acceptance: list[dict[str, Any]] = []
    pending: dict[str, Any] | None = None
    for line in sections.get(5, []):
        ac_match = AC_LINE_RE.match(line.strip())
        if ac_match:
            pending = {
                "id": ac_match.group("id"),
                "description": ac_match.group("desc").strip(),
                "verify_type": ac_match.group("verify").strip().lower(),
                "command": "",
            }
            acceptance.append(pending)
            continue
        cmd_match = AC_COMMAND_RE.match(line)
        if cmd_match and pending is not None:
            pending["command"] = cmd_match.group("cmd").strip()
            pending = None

    return {
        "docs_anchors": docs_anchors,
        "write_paths": write_paths,
        "acceptance_criteria": acceptance,
    }


def load_issues_plan_entry(project_root: Path, plan_key: str, issue_ref: str) -> dict[str, Any] | None:
    """从 ``docs/03-delivery-plan/issues-plan.json`` 回退补齐锚点与验收标准。"""
    plan_path = project_root / ISSUES_PLAN_RELATIVE
    if not plan_path.is_file():
        return None
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    issues = plan.get("issues") if isinstance(plan, dict) else None
    if not isinstance(issues, list):
        return None

    wanted = _normalize_ref(issue_ref)
    for issue in issues:
        if not isinstance(issue, dict):
            continue
        if str(issue.get("plan_key") or "") == plan_key:
            return issue
    for issue in issues:
        if not isinstance(issue, dict):
            continue
        if wanted and _normalize_ref(str(issue.get("external_issue_ref") or "")) == wanted:
            return issue
    return None


# --------------------------------------------------------------------------- #
# 领单回执校验
# --------------------------------------------------------------------------- #
def verify_claim_receipt(
    receipt: dict[str, Any],
    requested_issue: str,
    fetched: dict[str, Any] | None,
    expected_claimant: str,
) -> list[str]:
    """校验领单回执；返回错误列表（空列表表示通过）。"""
    errors: list[str] = []
    schema = _load_schema(CLAIM_RECEIPT_SCHEMA)
    errors.extend(f"claim receipt: {msg}" for msg in json_schema.validate_instance(receipt, schema))

    if receipt.get("status") != "claimed":
        errors.append(f"claim receipt: status 必须为 'claimed'，当前为 {receipt.get('status')!r}")

    wanted = _normalize_ref(requested_issue)
    candidates = {_normalize_ref(requested_issue)}
    if fetched:
        if fetched.get("number") is not None:
            candidates.add(_normalize_ref(str(fetched["number"])))
        candidates.add(_normalize_ref(str(fetched.get("ref") or "")))
        candidates.add(_normalize_ref(str(fetched.get("url") or "")))
    candidates.discard("")
    if wanted and _normalize_ref(str(receipt.get("issue_ref") or "")) not in candidates:
        errors.append(
            f"claim receipt: issue_ref={receipt.get('issue_ref')!r} 与目标 Issue {requested_issue!r} 不匹配"
        )

    if expected_claimant:
        if str(receipt.get("claimed_by") or "") != expected_claimant:
            errors.append(
                f"claim receipt: claimed_by={receipt.get('claimed_by')!r} 与 expectedClaimant "
                f"{expected_claimant!r} 不匹配"
            )
    return errors


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #
def load_issue(
    project_root: Path,
    issue_ref: str,
    platform: str,
    claim_receipt_path: Path,
    expected_claimant: str,
    artifacts_dir: Path,
) -> dict[str, Any]:
    """执行只读装载，返回结构化回执。"""
    receipt: dict[str, Any] = {
        "status": "failed",
        "script": "load_issue",
        "plan_key": "",
        "issue_ref": issue_ref,
        "claim_ref": "",
        "artifacts_dir": "",
        "issue_envelope": "",
        "issue_artifact": "",
        "required_acs": "",
        "platform": platform,
        "envelope_source": {},
        "errors": [],
        "warnings": [],
    }

    try:
        claim = json.loads(claim_receipt_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        receipt["errors"].append(f"无法读取 claim receipt {claim_receipt_path}: {exc}")
        receipt["status"] = "blocked"
        return receipt
    if not isinstance(claim, dict):
        receipt["errors"].append("claim receipt 必须是 JSON 对象")
        receipt["status"] = "blocked"
        return receipt

    plan_key = str(claim.get("plan_key") or "")
    receipt["plan_key"] = plan_key
    receipt["claim_ref"] = str(claim.get("claim_ref") or "")

    if not plan_key:
        receipt["errors"].append("claim receipt 缺少 plan_key")
        receipt["status"] = "blocked"
        return receipt

    plan_dir = artifacts_dir / plan_key
    receipt["artifacts_dir"] = str(plan_dir)
    receipt["issue_envelope"] = str(plan_dir / "issue-envelope.json")
    receipt["issue_artifact"] = str(plan_dir / "issue.json")

    # 只读拉取 Issue（失败不致命：领单回执本身仍需校验）。
    fetched: dict[str, Any] | None = None
    requested_ref = issue_ref
    try:
        if platform == "mock":
            fetched = fetch_issue_mock(issue_ref)
            requested_ref = ""
        else:
            fetched = fetch_issue(platform, issue_ref, project_root)
    except RuntimeError as exc:
        if platform == "mock":
            receipt["errors"].append(str(exc))
            receipt["status"] = "blocked"
            return receipt
        receipt["warnings"].append(f"Issue 拉取失败（继续使用本地回退）：{exc}")

    claim_errors = verify_claim_receipt(claim, requested_ref, fetched, expected_claimant)
    if claim_errors:
        receipt["errors"].extend(claim_errors)
        receipt["status"] = "blocked"
        return receipt

    if fetched:
        # 统一以平台侧 Issue 引用回写（mock 模式下 --issue 是本地文件路径）。
        receipt["issue_ref"] = str(fetched.get("ref") or issue_ref)

    body = fetched.get("body", "") if fetched else ""
    legacy = parse_legacy_sections(body)
    plan_entry = load_issues_plan_entry(project_root, plan_key, issue_ref)
    sources: dict[str, str] = {}

    envelope = None
    if fetched and isinstance(fetched.get("envelope"), dict):
        envelope = dict(fetched["envelope"])
        sources["envelope"] = "issue_envelope"
    if envelope is None:
        envelope = parse_envelope_from_body(body)
        if envelope is not None:
            sources["envelope"] = "issue_envelope"

    if envelope is None and isinstance(plan_entry, dict):
        envelope = {
            "plan_key": plan_key,
            "plan_version": plan_entry.get("plan_version") or "",
            "subsystem_id": plan_entry.get("subsystem_id") or "unknown",
            "slice_type": plan_entry.get("slice_type") or "vertical_slice",
            "difficulty_tier": plan_entry.get("difficulty_tier") or "T2",
            "estimated_scope": plan_entry.get("estimated_scope") or "M",
            "risk_tags": plan_entry.get("risk_tags") or [],
            "required_blocks": plan_entry.get("required_blocks") or [],
            "human_gates": plan_entry.get("human_gates") or [],
            "write_paths": plan_entry.get("write_paths") or [],
            "docs_anchors": plan_entry.get("docs_anchors") or [],
            "acceptance_criteria": plan_entry.get("acceptance_criteria") or [],
        }
        sources["envelope"] = "issues_plan"

    if envelope is None and legacy["write_paths"]:
        envelope = {
            "plan_key": plan_key,
            "subsystem_id": "unknown",
            "difficulty_tier": "T2",
            "risk_tags": [],
            "human_gates": [],
            "write_paths": legacy["write_paths"],
        }
        sources["envelope"] = "markdown_sections"

    if envelope is None:
        receipt["errors"].append("无法从 Issue envelope、issues-plan 或 5 区块正文解析 write_paths")
        receipt["status"] = "blocked"
        return receipt

    if str(envelope.get("plan_key") or "") != plan_key:
        receipt["errors"].append(
            f"envelope plan_key={envelope.get('plan_key')!r} 与 claim receipt plan_key={plan_key!r} 不匹配"
        )
        receipt["status"] = "blocked"
        return receipt

    if not envelope.get("docs_anchors"):
        if plan_entry and plan_entry.get("docs_anchors"):
            envelope["docs_anchors"] = list(plan_entry["docs_anchors"])
            sources["docs_anchors"] = "issues_plan"
        elif legacy["docs_anchors"]:
            envelope["docs_anchors"] = list(legacy["docs_anchors"])
            sources["docs_anchors"] = "markdown_sections"
        else:
            sources["docs_anchors"] = "missing"
            receipt["warnings"].append("无法回退补齐 docs_anchors")
    else:
        sources["docs_anchors"] = "issue_envelope"

    if not envelope.get("acceptance_criteria"):
        if plan_entry and plan_entry.get("acceptance_criteria"):
            envelope["acceptance_criteria"] = [dict(item) for item in plan_entry["acceptance_criteria"]]
            sources["acceptance_criteria"] = "issues_plan"
        elif legacy["acceptance_criteria"]:
            envelope["acceptance_criteria"] = list(legacy["acceptance_criteria"])
            sources["acceptance_criteria"] = "markdown_sections"
        else:
            sources["acceptance_criteria"] = "missing"
            receipt["warnings"].append("无法回退补齐 acceptance_criteria")
    else:
        sources["acceptance_criteria"] = "issue_envelope"

    if not envelope.get("write_paths") and legacy["write_paths"]:
        envelope["write_paths"] = list(legacy["write_paths"])
        sources["write_paths"] = "markdown_sections"

    receipt["envelope_source"] = sources

    envelope_schema = _load_schema(ISSUE_ENVELOPE_SCHEMA)
    envelope_errors = json_schema.validate_instance(envelope, envelope_schema)
    if envelope_errors:
        receipt["errors"].extend(f"issue envelope: {msg}" for msg in envelope_errors)
        receipt["status"] = "blocked"
        return receipt

    anchor_errors = validate_docs_anchors(project_root, envelope.get("docs_anchors") or [])
    if anchor_errors:
        receipt["errors"].extend(anchor_errors)
        receipt["status"] = "blocked"
        return receipt

    acs = envelope.get("acceptance_criteria") or []
    receipt["required_acs"] = ",".join(str(item.get("id")) for item in acs if isinstance(item, dict))

    issue_payload = {
        "plan_key": plan_key,
        "platform": platform,
        "issue_ref": receipt["issue_ref"],
        "requested_ref": issue_ref,
        "fetched_issue": fetched,
        "claim_receipt": claim,
        "expected_claimant": expected_claimant,
        "envelope_source": sources,
        "loaded_at": _now_iso(),
    }
    _write_json_atomic(plan_dir / "issue.json", issue_payload)
    _write_json_atomic(plan_dir / "issue-envelope.json", envelope)

    receipt["status"] = "ok"
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="WF-E1 只读领单装载器")
    parser.add_argument("--project-root", required=True, help="仓库根目录")
    parser.add_argument("--issue", required=True, help="Issue 引用（编号或 #编号）")
    parser.add_argument("--platform", default="auto", choices=["auto", "github", "gitlab", "mock"])
    parser.add_argument("--claim-receipt", required=True, help="Claim Receipt JSON 路径")
    parser.add_argument("--expected-claimant", default="", help="期望的领取者标识")
    parser.add_argument("--artifacts-dir", required=True, help="产物根目录（内部按 <plan_key> 分层）")
    parser.add_argument("--json", action="store_true", help="stdout 输出单一 JSON 对象")
    args = parser.parse_args(argv)

    project_root = Path(args.project_root).expanduser().resolve()
    artifacts_dir = Path(args.artifacts_dir).expanduser().resolve()
    claim_receipt_path = Path(args.claim_receipt).expanduser().resolve()

    receipt: dict[str, Any] = {
        "status": "failed",
        "script": "load_issue",
        "plan_key": "",
        "issue_ref": args.issue,
        "claim_ref": "",
        "artifacts_dir": "",
        "issue_envelope": "",
        "issue_artifact": "",
        "required_acs": "",
        "platform": args.platform,
        "envelope_source": {},
        "errors": [],
        "warnings": [],
    }

    try:
        platform = detect_platform(project_root, args.platform)
    except RuntimeError as exc:
        receipt["errors"].append(str(exc))
        receipt["status"] = "blocked"
        receipt["platform"] = args.platform
        _emit(args, receipt, 1)
        return 1

    receipt["platform"] = platform
    receipt = load_issue(
        project_root=project_root,
        issue_ref=args.issue,
        platform=platform,
        claim_receipt_path=claim_receipt_path,
        expected_claimant=args.expected_claimant,
        artifacts_dir=artifacts_dir,
    )

    exit_code = 0 if receipt.get("status") == "ok" else 1
    _emit(args, receipt, exit_code)
    return exit_code


def _emit(args: argparse.Namespace, payload: dict[str, Any], code: int) -> None:
    if getattr(args, "json", False):
        sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        sys.stdout.flush()
        return
    for message in payload.get("errors", []):
        print(f"[ERROR] {message}")
    for message in payload.get("warnings", []):
        print(f"[WARN] {message}")
    print(f"[{payload.get('status')}] plan_key={payload.get('plan_key')} artifacts={payload.get('artifacts_dir')}")


if __name__ == "__main__":
    raise SystemExit(main())
