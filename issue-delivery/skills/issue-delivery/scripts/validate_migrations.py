#!/usr/bin/env python3
"""WF-E1 数据库迁移门禁（validate_migrations.py）。

职责：
  1. 时间戳前缀：迁移文件名必须以 ``YYYYMMDDHHMMSS`` 开头，杜绝并发 PR 连续编号撞车。
  2. 同批迁移的时间戳不得重复（撞车即失败）。
  3. 破坏性 DDL 识别（``DROP TABLE`` / ``DROP COLUMN`` / ``TRUNCATE`` / ``RENAME`` /
     无 ``WHERE`` 的 ``DELETE FROM`` / ``SET NOT NULL`` 等）。
  4. Expand-and-Contract 配套：破坏性迁移必须存在 **更早时间戳** 的扩展迁移
     （``CREATE TABLE`` / ``ADD COLUMN`` / ``ADD CONSTRAINT`` / ``CREATE INDEX``）
     且作用于同一对象，否则判为 **人工红线**（退出码 2）。

用法：
    python3 scripts/validate_migrations.py --project-root <worktree> --base-ref <ref> [--json]

退出码：0 通过；1 普通失败（时间戳命名 / 撞车）；2 人工红线（破坏性 DDL 缺少配套扩展）。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
PACKAGE_ROOT = SCRIPT_DIR.parent
SKILL_ROOT = PACKAGE_ROOT
SKILLS_ROOT = PACKAGE_ROOT.parent
RESOURCE_ROOT = None if SKILLS_ROOT.parent.name == ".agents" else PACKAGE_ROOT.parents[2]

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import validate_write_scope as vws  # noqa: E402

TIMESTAMP_RE = re.compile(r"^(\d{14})(?:[_\-.].*)?$")

MIGRATION_DIR_SEGMENTS = ("migrations", "migration")
MIGRATION_EXTENSIONS = {".sql", ".go", ".py", ".ts", ".js", ".java", ".rb", ".sh", ".ddl", ".psql"}

DESTRUCTIVE_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bDROP\s+TABLE\b", "DROP TABLE"),
    (r"\bDROP\s+COLUMN\b", "DROP COLUMN"),
    (r"\bALTER\s+TABLE\s+[^\s]+\s+DROP\s+(?:INDEX|CONSTRAINT|FOREIGN\s+KEY|PRIMARY\s+KEY)\b", "ALTER TABLE ... DROP"),
    (r"\bTRUNCATE\b", "TRUNCATE"),
    (r"\bRENAME\s+(?:TABLE|COLUMN|TO)\b", "RENAME"),
    (r"\bALTER\s+TABLE\s+[^\s]+\s+RENAME\b", "ALTER TABLE ... RENAME"),
    (r"\bALTER\s+COLUMN\s+[^\s]+\s+SET\s+NOT\s+NULL\b", "SET NOT NULL"),
)

EXPAND_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bCREATE\s+TABLE\b", "CREATE TABLE"),
    (r"\bADD\s+COLUMN\b", "ADD COLUMN"),
    (r"\bALTER\s+TABLE\s+[^\s]+\s+ADD\b", "ALTER TABLE ... ADD"),
    (r"\bADD\s+CONSTRAINT\b", "ADD CONSTRAINT"),
    (r"\bCREATE\s+(?:UNIQUE\s+)?INDEX\b", "CREATE INDEX"),
)

DELETE_FROM_RE = re.compile(r"\bDELETE\s+FROM\s+([`\"\[]?[\w\.]+[`\"\]]?)([^;]*)", re.IGNORECASE)

CREATE_TABLE_RE = re.compile(r"\bCREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([`\"\[]?[\w\.]+[`\"\]]?)", re.IGNORECASE)
DROP_TABLE_RE = re.compile(r"\bDROP\s+TABLE\s+(?:IF\s+EXISTS\s+)?([`\"\[]?[\w\.]+[`\"\]]?)", re.IGNORECASE)
ALTER_TABLE_RE = re.compile(r"\bALTER\s+TABLE\s+([`\"\[]?[\w\.]+[`\"\]]?)", re.IGNORECASE)
TRUNCATE_RE = re.compile(r"\bTRUNCATE\s+(?:TABLE\s+)?([`\"\[]?[\w\.]+[`\"\]]?)", re.IGNORECASE)
RENAME_RE = re.compile(r"\bRENAME\s+(?:TABLE\s+|COLUMN\s+|TO\s+)([`\"\[]?[\w\.]+[`\"\]]?)", re.IGNORECASE)
ADD_COLUMN_RE = re.compile(r"\bADD\s+COLUMN\s+(?:IF\s+NOT\s+EXISTS\s+)?([`\"\[]?[\w\.]+[`\"\]]?)", re.IGNORECASE)
DROP_COLUMN_RE = re.compile(r"\bDROP\s+COLUMN\s+(?:IF\s+EXISTS\s+)?([`\"\[]?[\w\.]+[`\"\]]?)", re.IGNORECASE)


def _clean_identifier(raw: str) -> str:
    return raw.strip().strip('`"[]').split(".")[-1].strip('`"[]').lower()


def _looks_like_migration(path: str) -> bool:
    parts = path.split("/")
    if not any(segment.lower() in MIGRATION_DIR_SEGMENTS for segment in parts[:-1]):
        return False
    return Path(path).suffix.lower() in MIGRATION_EXTENSIONS


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _classify(content: str) -> tuple[str, list[str], list[str]]:
    """返回 (kind, destructive_hits, expand_hits)。"""
    destructive: list[str] = []
    expand: list[str] = []
    for pattern, label in DESTRUCTIVE_PATTERNS:
        if re.search(pattern, content, re.IGNORECASE):
            destructive.append(label)
    for match in DELETE_FROM_RE.finditer(content):
        if "where" not in (match.group(2) or "").lower():
            destructive.append("DELETE FROM (no WHERE)")
            break
    for pattern, label in EXPAND_PATTERNS:
        if re.search(pattern, content, re.IGNORECASE):
            expand.append(label)
    if destructive:
        kind = "contract"
    elif expand:
        kind = "expand"
    else:
        kind = "neutral"
    return kind, destructive, expand


def _objects(content: str) -> dict[str, list[str]]:
    """抽取迁移作用的对象：表与列（分表/列两组，避免跨表同名列误判配套）。"""
    tables: list[str] = []
    columns: list[str] = []
    for regex in (CREATE_TABLE_RE, DROP_TABLE_RE, ALTER_TABLE_RE, TRUNCATE_RE, RENAME_RE):
        for match in regex.finditer(content):
            name = _clean_identifier(match.group(1))
            if name and name not in tables:
                tables.append(name)
    for regex in (ADD_COLUMN_RE, DROP_COLUMN_RE):
        for match in regex.finditer(content):
            name = _clean_identifier(match.group(1))
            if name and name not in columns:
                columns.append(name)
    return {"tables": tables, "columns": columns}


def validate_migrations(project_root: Path, base_ref: str) -> dict[str, Any]:
    result: dict[str, Any] = {
        "status": "failed",
        "script": "validate_migrations",
        "base_ref": base_ref,
        "migrations": [],
        "violations": [],
        "errors": [],
        "warnings": [],
    }

    files, errors = vws.changed_files(project_root, base_ref)
    if errors:
        result["errors"].extend(errors)
        return result

    migration_paths = sorted(path for path in files if _looks_like_migration(path))
    if not migration_paths:
        result["status"] = "ok"
        result["warnings"].append("本次变更未包含迁移文件")
        return result

    entries: list[dict[str, Any]] = []
    seen_timestamps: dict[str, str] = {}

    for rel in migration_paths:
        absolute = project_root / rel
        content = _read_text(absolute)
        basename = Path(rel).name
        match = TIMESTAMP_RE.match(basename)
        timestamp = ""
        timestamp_valid = False
        if not match:
            result["violations"].append(
                {
                    "file": rel,
                    "code": "timestamp_prefix",
                    "message": f"迁移文件名必须以 YYYYMMDDHHMMSS 时间戳前缀开头：{basename}",
                }
            )
        else:
            timestamp = match.group(1)
            try:
                datetime.strptime(timestamp, "%Y%m%d%H%M%S")
                timestamp_valid = True
            except ValueError:
                result["violations"].append(
                    {
                        "file": rel,
                        "code": "timestamp_invalid",
                        "message": f"迁移文件名前缀不是合法时间戳：{timestamp}",
                    }
                )
            if timestamp in seen_timestamps:
                result["violations"].append(
                    {
                        "file": rel,
                        "code": "timestamp_collision",
                        "message": (
                            f"迁移时间戳 {timestamp} 与 {seen_timestamps[timestamp]} 撞车"
                            "（并发 PR 迁移必须使用独立时间戳）"
                        ),
                    }
                )
            else:
                seen_timestamps[timestamp] = rel

        kind, destructive_hits, expand_hits = _classify(content)
        entries.append(
            {
                "path": rel,
                "timestamp": timestamp,
                "timestamp_valid": timestamp_valid,
                "kind": kind,
                "destructive_hits": destructive_hits,
                "expand_hits": expand_hits,
                "objects": _objects(content),
            }
        )

    result["migrations"] = entries

    # Expand-and-Contract 配套检查
    expand_entries = [item for item in entries if item["kind"] == "expand"]
    for contract in [item for item in entries if item["kind"] == "contract"]:
        companions = []
        contract_tables = set(contract["objects"]["tables"])
        contract_columns = set(contract["objects"]["columns"])
        for expand in expand_entries:
            if not expand["timestamp_valid"] or not contract["timestamp_valid"]:
                continue
            if expand["timestamp"] >= contract["timestamp"]:
                continue
            expand_tables = set(expand["objects"]["tables"])
            expand_columns = set(expand["objects"]["columns"])
            same_table = bool(contract_tables & expand_tables)
            # 未声明表时退化为同名列匹配
            same_column = not contract_tables and bool(contract_columns & expand_columns)
            if same_table or same_column:
                companions.append(expand["path"])
        if not companions:
            target = ", ".join(sorted(contract_tables) or sorted(contract_columns)) or "未知对象"
            result["violations"].append(
                {
                    "file": contract["path"],
                    "code": "destructive_without_expand",
                    "message": (
                        f"破坏性 DDL（{', '.join(contract['destructive_hits'])}）缺少 Expand-and-Contract 配套："
                        f"需存在更早时间戳且作用于同一对象（{target}）的扩展迁移"
                    ),
                }
            )
        else:
            result["warnings"].append(
                f"{contract['path']} 的 Expand-and-Contract 配套扩展迁移：{', '.join(companions)}"
            )

    red_lines = [item for item in result["violations"] if item["code"] == "destructive_without_expand"]
    if red_lines:
        result["status"] = "red_line"
    elif result["violations"]:
        result["status"] = "failed"
    else:
        result["status"] = "ok"

    result["errors"] = [f"[{item['code']}] {item['file']}: {item['message']}" for item in result["violations"]]
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="WF-E1 数据库迁移门禁")
    parser.add_argument("--project-root", required=True, help="工作树根目录")
    parser.add_argument("--base-ref", required=True, help="基线引用（如 main）")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    project_root = Path(args.project_root).expanduser().resolve()
    payload = validate_migrations(project_root, args.base_ref)

    if payload.get("status") == "red_line":
        code = 2
    elif payload.get("status") == "ok":
        code = 0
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
