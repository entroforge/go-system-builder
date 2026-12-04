#!/usr/bin/env python3
"""WF-E1 机读交接载荷门禁（validate_artifacts.py）。

职责：按 ``--kind`` 校验 5 类载荷，全部对照**权威 Schema**：
  * ``claim``        → ``SKILL_ROOT/schemas/claim-receipt.schema.json``
  * ``evidence``     → ``SKILLS_ROOT/blackbox-test-governance/references/evidence-pack-schema.json``
                       （canonical Evidence Pack，成功时额外输出稳定 ``fingerprint``）
  * ``repair``       → ``SKILL_ROOT/schemas/repair-contract.schema.json``
  * ``justification``→ ``SKILL_ROOT/schemas/test-diff-justification.schema.json``
  * ``receipt``      → ``SKILL_ROOT/schemas/delivery-receipt.schema.json``

用法：
    python3 scripts/validate_artifacts.py --project-root <worktree> \
        --kind <claim|evidence|repair|justification|receipt> --path <path> \
        --plan-key <key> [--json]

退出码：0 通过；1 载荷不合规；2 人工红线（Evidence Pack 关键现场缺失）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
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
EVIDENCE_PACK_SCHEMA = (SKILLS_ROOT if RESOURCE_ROOT is None else RESOURCE_ROOT / "skills") / "blackbox-test-governance" / "references" / "evidence-pack-schema.json"

KIND_SCHEMAS: dict[str, Path] = {
    "claim": SCHEMA_DIR / "claim-receipt.schema.json",
    "evidence": EVIDENCE_PACK_SCHEMA,
    "repair": SCHEMA_DIR / "repair-contract.schema.json",
    "justification": SCHEMA_DIR / "test-diff-justification.schema.json",
    "receipt": SCHEMA_DIR / "delivery-receipt.schema.json",
}

WHITESPACE_RE = re.compile(r"\s+")
PATH_LIKE_RE = re.compile(r"^[\w\-./\\]+\.(?:zip|png|jpg|jpeg|gif|log|txt|json|har)$", re.IGNORECASE)


def _normalize_text(value: Any) -> str:
    """折叠连续空白并去除首尾空白（用于 fingerprint 归一化）。"""
    return WHITESPACE_RE.sub(" ", str(value if value is not None else "")).strip()


def _load_json(path: Path) -> tuple[Any | None, list[str]]:
    try:
        return json.loads(path.read_text(encoding="utf-8")), []
    except OSError as exc:
        return None, [f"无法读取载荷 {path}: {exc}"]
    except json.JSONDecodeError as exc:
        return None, [f"载荷不是合法 JSON {path}: {exc}"]


def _resolve_artifact(project_root: Path, artifact_path: Path, reference: str) -> Path | None:
    """把 Evidence Pack 中的相对引用解析为仓库内绝对路径（找不到返回 None）。"""
    candidate = Path(reference)
    options = [
        candidate if candidate.is_absolute() else project_root / candidate,
        artifact_path.parent / candidate,
    ]
    for option in options:
        if option.exists():
            return option
    return None


def _validate_evidence_semantics(
    payload: dict[str, Any],
    project_root: Path,
    artifact_path: Path,
    errors: list[str],
    warnings: list[str],
) -> None:
    artifacts = payload.get("artifacts") or {}
    for key in ("playwright_trace", "screenshot"):
        reference = str(artifacts.get(key) or "").strip()
        if not reference:
            continue
        if _resolve_artifact(project_root, artifact_path, reference) is None:
            errors.append(f"Evidence Pack 现场文件缺失：artifacts.{key}={reference}")

    server_log = str(artifacts.get("server_log_window") or "").strip()
    # 仅当形如路径（含分隔符）时才当作文件引用，否则视为内联日志文本。
    if server_log and ("/" in server_log or "\\" in server_log) and PATH_LIKE_RE.match(server_log):
        if _resolve_artifact(project_root, artifact_path, server_log) is None:
            errors.append(f"Evidence Pack 现场文件缺失：artifacts.server_log_window={server_log}")

    test_file = str(payload.get("test_file") or "")
    if test_file and not test_file.startswith(("tests/e2e/", "tests/api/")):
        warnings.append(f"Evidence Pack test_file={test_file} 不在 tests/e2e/ 或 tests/api/ 下")


def _validate_justification_semantics(payload: dict[str, Any], errors: list[str]) -> None:
    for index, row in enumerate(payload.get("rows") or []):
        if not isinstance(row, dict):
            continue
        test_file = str(row.get("test_file") or "")
        if test_file and not test_file.startswith("tests/"):
            errors.append(f"test-diff-justification rows[{index}].test_file={test_file} 必须位于 tests/ 下")


def _validate_repair_semantics(payload: dict[str, Any], warnings: list[str]) -> None:
    scope = payload.get("minimal_fix_scope") or {}
    allowed = scope.get("allowed_files") or []
    if not allowed:
        warnings.append("Repair Contract 的 minimal_fix_scope.allowed_files 为空，无法约束最小修复范围")


def compute_fingerprint(payload: dict[str, Any]) -> str:
    """fingerprint = sha256(ac_id|test_file|test_name|归一化 expected|归一化 actual)。"""
    source = "|".join(
        [
            str(payload.get("ac_id") or ""),
            str(payload.get("test_file") or ""),
            str(payload.get("test_name") or ""),
            _normalize_text(payload.get("expected")),
            _normalize_text(payload.get("actual")),
        ]
    )
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def validate_artifact(
    project_root: Path,
    kind: str,
    artifact_path: Path,
    plan_key: str,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "status": "invalid",
        "script": "validate_artifacts",
        "kind": kind,
        "plan_key": plan_key,
        "path": str(artifact_path),
        "errors": [],
        "warnings": [],
    }

    if kind not in KIND_SCHEMAS:
        result["errors"].append(f"未知 kind: {kind}")
        return result

    payload, load_errors = _load_json(artifact_path)
    if load_errors:
        result["errors"].extend(load_errors)
        return result
    if not isinstance(payload, dict):
        result["errors"].append("载荷必须是 JSON 对象")
        return result

    schema_path = KIND_SCHEMAS[kind]
    try:
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        result["errors"].append(f"无法读取 Schema {schema_path}: {exc}")
        return result

    schema_errors = json_schema.validate_instance(payload, schema)
    if schema_errors:
        result["errors"].extend(schema_errors)
        return result

    payload_plan_key = str(payload.get("plan_key") or "")
    if plan_key and payload_plan_key and payload_plan_key != plan_key:
        result["errors"].append(f"载荷 plan_key={payload_plan_key!r} 与 --plan-key {plan_key!r} 不匹配")

    if kind == "evidence":
        _validate_evidence_semantics(payload, project_root, artifact_path, result["errors"], result["warnings"])
    elif kind == "justification":
        _validate_justification_semantics(payload, result["errors"])
    elif kind == "repair":
        _validate_repair_semantics(payload, result["warnings"])
    elif kind == "claim":
        if payload.get("status") != "claimed":
            result["errors"].append(f"claim receipt status 必须为 'claimed'，当前为 {payload.get('status')!r}")

    if result["errors"]:
        return result

    result["status"] = "valid"
    if kind == "evidence":
        result["fingerprint"] = compute_fingerprint(payload)
        result["fingerprint_source"] = "ac_id|test_file|test_name|normalized_expected|normalized_actual"
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="WF-E1 机读交接载荷门禁")
    parser.add_argument("--project-root", required=True, help="工作树根目录")
    parser.add_argument("--kind", required=True, choices=sorted(KIND_SCHEMAS))
    parser.add_argument("--path", required=True, help="载荷文件路径")
    parser.add_argument("--plan-key", default="")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    project_root = Path(args.project_root).expanduser().resolve()
    artifact_path = Path(args.path).expanduser().resolve()

    payload = validate_artifact(project_root, args.kind, artifact_path, args.plan_key)

    if payload.get("status") == "valid":
        code = 0
    elif any("现场文件缺失" in message for message in payload.get("errors", [])):
        code = 2
    else:
        code = 1

    if args.json:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        sys.stdout.flush()
    else:
        for message in payload.get("errors", []):
            print(f"[ERROR] {message}")
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
