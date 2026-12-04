#!/usr/bin/env python3
"""WF-E1 写入范围白名单门禁（validate_write_scope.py）。

职责：
  1. 取当前工作树相对 ``--base-ref`` 的全部变更文件（含未跟踪文件）。
  2. 按 Issue Envelope 的 ``write_paths`` 校验 **Builder**：越界写入即失败。
  3. 校验 **Tester**：只允许写 ``tests/`` 子树（业务代码只读）。
  4. ``.artifacts/`` 始终允许（本地证据产物）。
  5. 角色越界（Builder 触碰 ``tests/``/``docs/``，Tester 触碰业务代码）为 **人工红线**，
     退出码 2；普通白名单越界退出码 1。

路径匹配语义对齐 ``internal/workspace/scope.go`` 的 ``PathMatchesScope``：
末段无 ``*`` 且无 ``.`` 视为目录前缀匹配；``**`` 跨段通配；``*`` 段内通配。

用法：
    python3 scripts/validate_write_scope.py --project-root <worktree> \
        --issue-envelope <path> --role <builder|tester> --base-ref <ref> [--json]

退出码：0 通过；1 普通失败；2 人工红线。
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
PACKAGE_ROOT = SCRIPT_DIR.parent
SKILL_ROOT = PACKAGE_ROOT
SKILLS_ROOT = PACKAGE_ROOT.parent
RESOURCE_ROOT = None if SKILLS_ROOT.parent.name == ".agents" else PACKAGE_ROOT.parents[1]

_JSON_SCHEMA_DIR = SKILL_ROOT / "tools"
if not (_JSON_SCHEMA_DIR / "json_schema.py").is_file() and RESOURCE_ROOT is not None:
    _JSON_SCHEMA_DIR = RESOURCE_ROOT / "tools"
if str(_JSON_SCHEMA_DIR) not in sys.path:
    sys.path.insert(0, str(_JSON_SCHEMA_DIR))

import json_schema  # noqa: E402

SCHEMA_DIR = SKILL_ROOT / "schemas"
ISSUE_ENVELOPE_SCHEMA = SCHEMA_DIR / "issue-envelope.schema.json"

ALWAYS_ALLOWED_PREFIXES = (".artifacts/",)
TESTER_ALLOWED_PREFIX = "tests/"
BUILDER_FORBIDDEN_PREFIXES = ("tests/", "docs/")


# --------------------------------------------------------------------------- #
# 路径 glob（对齐 internal/workspace/scope.go）
# --------------------------------------------------------------------------- #
def _segment_glob(pattern: str, segment: str) -> bool:
    if "*" not in pattern:
        return pattern == segment
    parts = pattern.split("*")
    if len(parts) == 1:
        return pattern == segment
    if not segment.startswith(parts[0]) or not segment.endswith(parts[-1]):
        return False
    rest = segment
    if parts[0]:
        rest = rest[len(parts[0]):]
    for part in parts[1:-1]:
        index = rest.find(part)
        if index < 0:
            return False
        rest = rest[index + len(part):]
    tail = parts[-1]
    if tail:
        return rest.endswith(tail) or tail in rest
    return True


def _path_under_directory(file_parts: list[str], dir_parts: list[str]) -> bool:
    if len(file_parts) <= len(dir_parts):
        return False
    for index, part in enumerate(dir_parts):
        if not _segment_glob(part, file_parts[index]):
            return False
    return True


def _segments_match(file_parts: list[str], fi: int, pattern_parts: list[str], pi: int) -> bool:
    if pi == len(pattern_parts):
        return fi == len(file_parts)
    if pattern_parts[pi] == "**":
        for skip in range(fi, len(file_parts) + 1):
            if _segments_match(file_parts, skip, pattern_parts, pi + 1):
                return True
        return False
    if fi == len(file_parts):
        return False
    if not _segment_glob(pattern_parts[pi], file_parts[fi]):
        return False
    return _segments_match(file_parts, fi + 1, pattern_parts, pi + 1)


def path_matches_scope(file_path: str, pattern: str) -> bool:
    """判断仓库相对路径是否命中一条 write_paths 模式。"""
    file_path = file_path.strip("/")
    pattern = pattern.strip("/")
    if not file_path or not pattern:
        return False
    if pattern == "**":
        return True
    file_parts = file_path.split("/")
    pattern_parts = pattern.split("/")
    last = pattern_parts[-1]
    if "*" not in last and "." not in last:
        return _path_under_directory(file_parts, pattern_parts)
    return _segments_match(file_parts, 0, pattern_parts, 0)


# --------------------------------------------------------------------------- #
# Git 变更集合
# --------------------------------------------------------------------------- #
def _git(root: Path, argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(root), *argv],
        capture_output=True,
        text=True,
        shell=False,
    )


def _resolve_base(root: Path, base_ref: str) -> str | None:
    proc = _git(root, ["rev-parse", "--verify", f"{base_ref}^{{commit}}"])
    if proc.returncode != 0:
        return None
    return (proc.stdout or "").strip() or None


def _parse_porcelain(text: str) -> set[str]:
    files: set[str] = set()
    for line in (text or "").splitlines():
        if len(line) < 4:
            continue
        entry = line[3:].strip()
        if " -> " in entry:
            entry = entry.split(" -> ")[-1]
        entry = entry.strip('"')
        if entry:
            files.add(entry)
    return files


def changed_files(root: Path, base_ref: str) -> tuple[set[str], list[str]]:
    """返回 (变更文件集合, 错误列表)。"""
    errors: list[str] = []
    base = _resolve_base(root, base_ref)
    if base is None:
        errors.append(f"无法解析 base-ref: {base_ref}")
        return set(), errors

    files: set[str] = set()
    diff = _git(root, ["diff", "--name-only", base])
    if diff.returncode == 0:
        files.update(line.strip() for line in (diff.stdout or "").splitlines() if line.strip())
    else:
        status = _git(root, ["status", "--porcelain"])
        if status.returncode == 0:
            files.update(_parse_porcelain(status.stdout or ""))
        else:
            errors.append(f"无法获取变更文件：{(diff.stderr or '').strip()}")
            return set(), errors

    untracked = _git(root, ["ls-files", "--others", "--exclude-standard"])
    if untracked.returncode == 0:
        files.update(line.strip() for line in (untracked.stdout or "").splitlines() if line.strip())
    return files, errors


# --------------------------------------------------------------------------- #
# 门禁主体
# --------------------------------------------------------------------------- #
def validate_write_scope(
    project_root: Path,
    issue_envelope_path: Path,
    role: str,
    base_ref: str,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "status": "failed",
        "script": "validate_write_scope",
        "role": role,
        "plan_key": "",
        "base_ref": base_ref,
        "changed_files": [],
        "allowed_files": [],
        "violations": [],
        "red_lines": [],
        "errors": [],
        "warnings": [],
    }

    try:
        envelope = json.loads(issue_envelope_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        result["errors"].append(f"无法读取 issue envelope {issue_envelope_path}: {exc}")
        return result
    if not isinstance(envelope, dict):
        result["errors"].append("issue envelope 必须是 JSON 对象")
        return result

    schema = json.loads(ISSUE_ENVELOPE_SCHEMA.read_text(encoding="utf-8"))
    envelope_errors = json_schema.validate_instance(envelope, schema)
    if envelope_errors:
        result["errors"].extend(f"issue envelope: {msg}" for msg in envelope_errors)
        return result

    result["plan_key"] = str(envelope.get("plan_key") or "")
    write_paths = [str(item) for item in (envelope.get("write_paths") or [])]

    files, errors = changed_files(project_root, base_ref)
    if errors:
        result["errors"].extend(errors)
        return result
    result["changed_files"] = sorted(files)

    for file_path in sorted(files):
        if file_path.startswith(ALWAYS_ALLOWED_PREFIXES):
            result["allowed_files"].append(file_path)
            continue

        if role == "tester":
            if file_path.startswith(TESTER_ALLOWED_PREFIX):
                result["allowed_files"].append(file_path)
            else:
                violation = {
                    "file": file_path,
                    "reason": f"Tester 仅允许写入 {TESTER_ALLOWED_PREFIX} 子树，业务代码只读",
                    "red_line": True,
                }
                result["violations"].append(violation)
                result["red_lines"].append(violation)
            continue

        # builder
        if file_path.startswith(BUILDER_FORBIDDEN_PREFIXES):
            violation = {
                "file": file_path,
                "reason": f"Builder 严禁修改 {file_path.split('/')[0]}/（测试与锁定设计正文只读）",
                "red_line": True,
            }
            result["violations"].append(violation)
            result["red_lines"].append(violation)
            continue

        if any(path_matches_scope(file_path, pattern) for pattern in write_paths):
            result["allowed_files"].append(file_path)
        else:
            violation = {
                "file": file_path,
                "reason": f"文件不在 write_paths 白名单内（{', '.join(write_paths) or '空'}）",
                "red_line": False,
            }
            result["violations"].append(violation)

    if result["red_lines"]:
        result["status"] = "red_line"
        result["errors"].extend(f"[红线] {item['file']}: {item['reason']}" for item in result["red_lines"])
    elif result["violations"]:
        result["status"] = "failed"
        result["errors"].extend(f"{item['file']}: {item['reason']}" for item in result["violations"])
    else:
        result["status"] = "ok"
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="WF-E1 写入范围白名单门禁")
    parser.add_argument("--project-root", required=True, help="工作树根目录")
    parser.add_argument("--issue-envelope", required=True, help="issue envelope JSON 路径")
    parser.add_argument("--role", required=True, choices=["builder", "tester"])
    parser.add_argument("--base-ref", required=True, help="基线引用（如 main）")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    project_root = Path(args.project_root).expanduser().resolve()
    envelope_path = Path(args.issue_envelope).expanduser().resolve()

    payload = validate_write_scope(project_root, envelope_path, args.role, args.base_ref)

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
