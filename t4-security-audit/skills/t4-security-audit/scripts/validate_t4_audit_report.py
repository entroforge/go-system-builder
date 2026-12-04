#!/usr/bin/env python3
"""Zero-dependency deterministic validator for WF-E3 T4 audit reports.

The package-local minimal validator in ``scripts/json_schema.py`` is the single
Schema engine. This module only resolves local $refs, normalizes missing
evidence/required checks into BLOCKER findings, and applies WF-E3 semantics.
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from pathlib import Path
from typing import Any

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPO_ROOT = Path.cwd()
sys.path.insert(0, str(Path(__file__).resolve().parent))

from json_schema import validate_instance  # noqa: E402

DEFAULT_SCHEMA = PACKAGE_ROOT / "schemas" / "t4-audit-report.schema.json"
RISK_TAGS = ("security_auth", "payment_money", "data_migration", "breaking_api")
REQUIRED_CHECKS: dict[str, tuple[str, ...]] = {
    "security_auth": (
        "auth.route_guard",
        "auth.object_authz",
        "auth.secrets",
        "auth.denial_tests",
    ),
    "payment_money": ("money.precision", "money.idempotency", "money.atomicity"),
    "data_migration": (
        "migration.timestamp",
        "migration.expand_contract",
        "migration.lock_rollback",
    ),
    "breaking_api": ("api.compatibility", "api.versioning", "api.consumer_impact"),
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def normalize_ci_status(value: Any) -> str:
    return str(value or "").strip().lower()


def ci_check_green(check: dict[str, Any]) -> bool:
    status = normalize_ci_status(check.get("status"))
    conclusion = normalize_ci_status(check.get("conclusion"))
    green = {"success", "succeeded", "passed", "green"}
    if status == "completed":
        return conclusion in green
    return status in green


def load_event(path: Path) -> dict[str, Any]:
    event = load_json(path)
    if not isinstance(event, dict):
        raise ValueError("event 必须是 JSON object")
    required = ("repository", "pr", "issue", "ci", "remediation_round")
    missing = [key for key in required if key not in event]
    if missing:
        raise ValueError(f"event 缺少字段：{missing}")
    if not isinstance(event.get("pr"), dict) or not isinstance(event.get("issue"), dict):
        raise ValueError("event.pr 与 event.issue 必须是 object")
    if not isinstance(event.get("ci"), dict) or not isinstance(event.get("ci", {}).get("required_checks"), list):
        raise ValueError("event.ci.required_checks 必须是数组")
    round_value = event.get("remediation_round")
    if not isinstance(round_value, int) or isinstance(round_value, bool) or not 0 <= round_value <= 2:
        raise ValueError("event.remediation_round 必须是 0..2 的整数")
    return event


def event_identity(event: dict[str, Any]) -> tuple[str, int, str, list[str], int]:
    repository = str(event["repository"]).strip()
    pr = event["pr"]
    issue = event["issue"]
    pr_number = pr.get("number")
    commit_sha = str(pr.get("commit_sha", "")).lower()
    risk_tags = issue.get("risk_tags")
    if not repository:
        raise ValueError("event.repository 不能为空")
    if not isinstance(pr_number, int) or isinstance(pr_number, bool) or pr_number <= 0:
        raise ValueError("event.pr.number 必须是正整数")
    if not re.fullmatch(r"[0-9a-f]{7,40}", commit_sha):
        raise ValueError("event.pr.commit_sha 格式非法")
    if not isinstance(risk_tags, list) or not risk_tags:
        raise ValueError("event.issue.risk_tags 必须是非空数组")
    unknown = [tag for tag in risk_tags if tag not in RISK_TAGS]
    if unknown:
        raise ValueError(f"event.issue.risk_tags 包含未知值：{unknown}")
    ordered_tags = [tag for tag in RISK_TAGS if tag in risk_tags]
    return repository, pr_number, commit_sha, ordered_tags, int(event["remediation_round"])


def build_audit_key(repository: str, pr_number: int, commit_sha: str) -> str:
    return f"{repository}#{pr_number}@{commit_sha.lower()}"


def build_pr_key(repository: str, pr_number: int) -> str:
    return f"{repository}#{pr_number}"


def _resolve_ref(root: dict[str, Any], ref: str) -> dict[str, Any]:
    if not ref.startswith("#/"):
        raise ValueError(f"only local $ref is supported: {ref}")
    current: Any = root
    for part in ref[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if not isinstance(current, dict) or part not in current:
            raise ValueError(f"unresolvable $ref: {ref}")
        current = current[part]
    if not isinstance(current, dict):
        raise ValueError(f"$ref does not point to a schema: {ref}")
    return current


def resolve_schema_refs(schema: dict[str, Any], root: dict[str, Any] | None = None) -> dict[str, Any]:
    """Expand local refs so the repository's minimal validator can consume them."""
    root = root or schema

    def expand(node: Any) -> Any:
        if isinstance(node, list):
            return [expand(item) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            return expand(_resolve_ref(root, node["$ref"]))
        return {key: expand(value) for key, value in node.items() if key != "$defs"}

    return expand(schema)


def normalize_report(report: dict[str, Any], event: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Missing evidence/checks become explicit BLOCKER findings, never silent block."""
    normalized = copy.deepcopy(report)
    _repository, _pr_number, _sha, risk_tags, _round = event_identity(event)
    checks = normalized.setdefault("checks", [])
    if not isinstance(checks, list):
        checks = []
        normalized["checks"] = checks
    blockers = normalized.setdefault("blockers", [])
    if not isinstance(blockers, list):
        blockers = []
        normalized["blockers"] = blockers
    gaps: list[str] = []

    seen = {(check.get("risk_tag"), check.get("check_id")) for check in checks if isinstance(check, dict)}
    for tag in risk_tags:
        for required in REQUIRED_CHECKS[tag]:
            if (tag, required) in seen:
                continue
            checks.append(
                {
                    "risk_tag": tag,
                    "check_id": required,
                    "status": "REJECT",
                    "severity": "BLOCKER",
                    "summary": f"缺少必查项 {required}",
                    "evidence": [],
                    "rationale": "missing_evidence: required check missing",
                }
            )
            gaps.append(f"{tag}/{required}:missing_required_check")
            blockers.append(f"{required}: missing_evidence (required check missing)")

    for check in checks:
        if not isinstance(check, dict):
            continue
        if not check.get("evidence"):
            check["status"] = "REJECT"
            check["severity"] = "BLOCKER"
            rationale = str(check.get("rationale") or "")
            if "missing_evidence" not in rationale:
                check["rationale"] = f"missing_evidence: {rationale}".strip()
            marker = f"{check.get('check_id', 'unknown')}: missing_evidence"
            if marker not in blockers:
                blockers.append(marker)
            gaps.append(marker)

    has_reject = any(
        isinstance(check, dict)
        and (check.get("status") == "REJECT" or check.get("severity") == "BLOCKER")
        for check in checks
    )
    if has_reject or blockers:
        normalized["conclusion"] = "REJECT"
    elif normalized.get("conclusion") == "REJECT":
        blockers.append("audit conclusion is REJECT without a concrete finding")
        gaps.append("audit:reject_without_finding")

    # De-duplicate while preserving order.
    normalized["blockers"] = list(dict.fromkeys(str(item) for item in blockers))
    return normalized, list(dict.fromkeys(gaps))


def _evidence_errors(check: dict[str, Any], repo_root: Path) -> list[str]:
    errors: list[str] = []
    for index, evidence in enumerate(check.get("evidence", [])):
        path_text = str(evidence.get("path", ""))
        path = (repo_root / path_text).resolve()
        try:
            path.relative_to(repo_root.resolve())
        except ValueError:
            errors.append(f"{check.get('check_id')} evidence[{index}] 路径越出仓库")
            continue
        if not path.is_file():
            errors.append(f"{check.get('check_id')} evidence[{index}] 文件不存在：{path_text}")
            continue
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        start = evidence.get("line_start")
        end = evidence.get("line_end", start)
        if not isinstance(start, int) or isinstance(start, bool) or start < 1 or start > len(lines):
            errors.append(f"{check.get('check_id')} evidence[{index}] line_start 越界：{path_text}:{start}")
            continue
        if not isinstance(end, int) or isinstance(end, bool) or end < start or end > len(lines):
            errors.append(f"{check.get('check_id')} evidence[{index}] line_end 越界：{path_text}:{end}")
            continue
        excerpt = evidence.get("excerpt")
        if isinstance(excerpt, str) and excerpt.strip():
            source = "\n".join(lines[start - 1 : end])
            if " ".join(excerpt.split()) not in " ".join(source.split()):
                errors.append(f"{check.get('check_id')} evidence[{index}] excerpt 与原文不匹配")
    return errors


def validate_report(
    report: Any,
    event: dict[str, Any],
    schema_path: Path = DEFAULT_SCHEMA,
    repo_root: Path = DEFAULT_REPO_ROOT,
) -> list[str]:
    if not isinstance(report, dict):
        return ["report 必须是 JSON object"]
    normalized, _gaps = normalize_report(report, event)
    schema = load_json(schema_path)
    errors = validate_instance(normalized, resolve_schema_refs(schema))
    if errors:
        return errors

    repository, pr_number, commit_sha, risk_tags, remediation_round = event_identity(event)
    expected_key = build_audit_key(repository, pr_number, commit_sha)
    if normalized["audit_key"] != expected_key:
        errors.append(f"audit_key 必须为 {expected_key}")
    if normalized["pr_number"] != pr_number:
        errors.append("pr_number 与 event.pr.number 不一致")
    if normalized["commit_sha"].lower() != commit_sha:
        errors.append("commit_sha 与 event.pr.commit_sha 不一致")
    if normalized["risk_tags"] != risk_tags:
        errors.append(f"risk_tags 必须与 event.issue.risk_tags 一致：{risk_tags}")
    if normalized["remediation_round"] != remediation_round:
        errors.append("remediation_round 与 event.remediation_round 不一致")

    seen: set[tuple[str, str]] = set()
    for check in normalized["checks"]:
        key = (check["risk_tag"], check["check_id"])
        if key in seen:
            errors.append(f"重复检查项：{key[0]}/{key[1]}")
        seen.add(key)
        errors.extend(_evidence_errors(check, repo_root))

    has_reject = any(
        check["status"] == "REJECT" or check["severity"] == "BLOCKER"
        for check in normalized["checks"]
    )
    if normalized["conclusion"] == "PASS" and (has_reject or normalized["blockers"]):
        errors.append("存在 REJECT/BLOCKER/blocker 时 conclusion 不能为 PASS")
    if normalized["conclusion"] == "REJECT" and not has_reject and not normalized["blockers"]:
        errors.append("REJECT 必须至少包含一个失败检查、BLOCKER 或 blocker")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate a WF-E3 T4 audit report.")
    parser.add_argument("report", nargs="?", type=Path, help="Report JSON path.")
    parser.add_argument("--report-json", help="Inline report JSON string.")
    parser.add_argument("--event", required=True, type=Path, help="Event JSON path.")
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA, help="Schema path.")
    parser.add_argument("--repo-root", type=Path, default=DEFAULT_REPO_ROOT, help="Repository root for evidence checks.")
    args = parser.parse_args(argv)

    if bool(args.report) == bool(args.report_json):
        parser.error("必须且只能提供 report 或 --report-json 之一")

    try:
        event = load_event(args.event)
        report = load_json(args.report) if args.report else json.loads(args.report_json or "")
        normalized, gaps = normalize_report(report, event)
        errors = validate_report(report, event, args.schema, args.repo_root)
    except Exception as exc:  # noqa: BLE001 - CLI must return a structured receipt
        print(json.dumps({"valid": False, "errors": [str(exc)]}, ensure_ascii=False))
        return 1

    print(
        json.dumps(
            {"valid": not errors, "errors": errors, "gaps": gaps, "normalized_report": normalized},
            ensure_ascii=False,
        )
    )
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
