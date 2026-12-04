#!/usr/bin/env python3
"""Deterministic six-gate governance validator for WF-E1 black-box tests.

Exit codes:
  0  all gates passed
  1  one or more ordinary gates failed
  2  a human-redline gate fired (deleted/skipped tests or unjustified changes)
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


TOOLS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOLS_DIR.parent
sys.path.insert(0, str(TOOLS_DIR))

from json_schema import validate_instance  # noqa: E402

TEST_ROOTS = ("tests/e2e", "tests/api")
TEST_SUFFIXES = (".spec.ts", ".spec.js", ".test.ts", ".test.js", "_test.go")
FORBIDDEN_NAME_PREFIXES = ("issue-", "pr-", "bug-", "fix-", "bugfix-", "ticket-")
TAG_PATTERNS = {
    "sub": re.compile(r"@sub:([A-Za-z0-9_-]+)"),
    "flow": re.compile(r"@flow:([A-Za-z0-9_-]+)"),
    "ac": re.compile(r"@ac:([A-Za-z0-9_-]+):([A-Za-z0-9_-]+)"),
}
AC_TAG_PATTERN = re.compile(r"^@ac:[A-Z0-9]+-[A-Z0-9-]+:[A-Za-z0-9_-]+$")
SKIP_PATTERN = re.compile(
    r"(?:test|it|describe)\.(?:skip|only)\b|\bt\.Skip\b|\bt\.SkipNow\b|\b(?:test|it)\.fixme\b|\b(?:test|it)\.fail\b"
)
ASSERTION_PATTERN = re.compile(r"\b(?:expect|assert|require|assertThat)\s*\(")


@dataclass
class GateResult:
    gate_id: int
    name: str
    errors: list[str]
    redline: bool = False

    @property
    def passed(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.gate_id,
            "name": self.name,
            "status": "passed" if self.passed else "failed",
            "redline": self.redline,
            "errors": self.errors,
        }


def _run_git(project_root: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(project_root),
        capture_output=True,
        text=True,
    )


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _default_justification_schema() -> Path:
    candidates = [
        Path(__file__).resolve().parents[1] / "schemas" / "test-diff-justification.schema.json",
        REPO_ROOT / "skills" / "issue-delivery" / "schemas" / "test-diff-justification.schema.json",
    ]
    return next((path for path in candidates if path.is_file()), candidates[0])


def _parse_markdown_table(text: str) -> list[dict[str, str]]:
    lines = text.splitlines()
    rows: list[dict[str, str]] = []
    header: list[str] | None = None
    for line in lines:
        stripped = line.strip()
        if not stripped.startswith("|"):
            if header is not None:
                break
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if header is None:
            header = cells
            continue
        if all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
            continue
        if len(cells) != len(header):
            continue
        rows.append(dict(zip(header, cells)))
    return rows


def _parse_flows(project_root: Path) -> tuple[list[dict[str, str]], list[str]]:
    path = project_root / "tests" / "FLOWS.md"
    if not path.exists():
        return [], ["tests/FLOWS.md 不存在"]
    rows = _parse_markdown_table(path.read_text(encoding="utf-8"))
    if not rows:
        return [], ["tests/FLOWS.md 没有可解析的动线表"]
    required = {"flow", "subsystem", "covers", "file"}
    for row in rows:
        missing = required - set(row)
        if missing:
            return rows, [f"tests/FLOWS.md 缺少列: {sorted(missing)}"]
    return rows, []


def _parse_subsystems(project_root: Path) -> set[str]:
    path = project_root / "tests" / "TAGS.md"
    if not path.exists():
        return set()
    return set(TAG_PATTERNS["sub"].findall(path.read_text(encoding="utf-8")))


def _test_files(project_root: Path) -> list[Path]:
    files: list[Path] = []
    for root_name in TEST_ROOTS:
        root = project_root / root_name
        if not root.exists():
            continue
        for path in sorted(root.rglob("*")):
            if path.is_file() and path.name.endswith(TEST_SUFFIXES):
                files.append(path)
    return files


def _relative(path: Path, project_root: Path) -> str:
    return path.relative_to(project_root).as_posix()


def _changed_files(project_root: Path, base_ref: str) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    diff = _run_git(project_root, ["diff", "--name-only", base_ref, "--"])
    if diff.returncode != 0:
        errors.append(f"git diff {base_ref} 失败: {diff.stderr.strip()}")
        return [], errors
    changed = [line for line in diff.stdout.splitlines() if line.strip()]
    untracked = _run_git(project_root, ["ls-files", "--others", "--exclude-standard"])
    if untracked.returncode != 0:
        errors.append(f"git ls-files 失败: {untracked.stderr.strip()}")
    else:
        changed.extend(line for line in untracked.stdout.splitlines() if line.strip())
    return sorted(set(changed)), errors


def _path_matches(file_path: str, pattern: str) -> bool:
    normalized = pattern.replace("\\", "/").strip("/")
    if not normalized:
        return False
    if normalized.endswith("/"):
        return file_path.startswith(normalized)
    if fnmatch.fnmatchcase(file_path, normalized):
        return True
    if file_path.startswith(normalized + "/"):
        return True
    if "**/" in normalized:
        return fnmatch.fnmatchcase(file_path, normalized.replace("**/", ""))
    return False


def _role_allowed(path: str, role: str, write_paths: list[str]) -> bool:
    if path.startswith(".artifacts/"):
        return True
    if role == "tester":
        return path.startswith("tests/")
    if path.startswith("tests/") or path.startswith("docs/"):
        return False
    return any(_path_matches(path, pattern) for pattern in write_paths)


def _parse_justification(path: Path | None, schema_path: Path) -> tuple[list[dict[str, str]], list[str]]:
    if path is None or not path.exists():
        return [], []
    text = path.read_text(encoding="utf-8")
    match = re.search(
        r"<!--\s*test-diff-justification\s*-->(.*?)<!--\s*/test-diff-justification\s*-->",
        text,
        flags=re.DOTALL,
    )
    if not match:
        return [], ["Test Diff Justification 缺少标准注释块"]
    rows = _parse_markdown_table(match.group(1))
    if not rows:
        return [], ["Test Diff Justification 没有有效表格行"]
    payload = {"rows": rows}
    if schema_path.exists():
        errors = validate_instance(payload, _load_json(schema_path))
        if errors:
            return rows, errors
    return rows, []


def _assertion_count(content: str) -> int:
    return len(ASSERTION_PATTERN.findall(content))


def validate_gate_1(project_root: Path, plan_key: str) -> GateResult:
    errors: list[str] = []
    for path in _test_files(project_root):
        name = path.name
        lower = name.lower()
        if lower.startswith(FORBIDDEN_NAME_PREFIXES):
            errors.append(f"{_relative(path, project_root)}: 文件名使用禁用前缀")
        if re.match(r"^\d{8}-", name):
            errors.append(f"{_relative(path, project_root)}: 文件名使用日期前缀")
        if plan_key and name.startswith(plan_key):
            errors.append(f"{_relative(path, project_root)}: 文件名包含 plan_key")
        if re.match(r"^[A-Z]{2,8}-\d+-", name):
            errors.append(f"{_relative(path, project_root)}: 文件名包含工单号前缀")
    return GateResult(1, "语义命名", errors)


def validate_gate_2(project_root: Path, plan_key: str) -> GateResult:
    del plan_key
    rows, parse_errors = _parse_flows(project_root)
    errors = list(parse_errors)
    flow_names: set[str] = set()
    registered_files: set[str] = set()
    for row in rows:
        flow = row.get("flow", "")
        file_path = row.get("file", "")
        if flow in flow_names:
            errors.append(f"tests/FLOWS.md: 重复 flow '{flow}'")
        flow_names.add(flow)
        if file_path in registered_files:
            errors.append(f"tests/FLOWS.md: 同一文件被重复登记 '{file_path}'")
        registered_files.add(file_path)
        if not file_path or not (project_root / file_path).exists():
            errors.append(f"tests/FLOWS.md: 死链 '{file_path}'")
    for path in _test_files(project_root):
        rel = _relative(path, project_root)
        if rel not in registered_files:
            errors.append(f"{rel}: 未在 tests/FLOWS.md 登记")
    return GateResult(2, "FLOWS 双向对齐", errors)


def validate_gate_3(project_root: Path, plan_key: str) -> GateResult:
    del plan_key
    rows, _ = _parse_flows(project_root)
    valid_flows = {row.get("flow", "") for row in rows}
    valid_subsystems = _parse_subsystems(project_root)
    errors: list[str] = []
    if not valid_subsystems:
        errors.append("tests/TAGS.md 缺少合法 @sub 标签")
    for path in _test_files(project_root):
        rel = _relative(path, project_root)
        text = path.read_text(encoding="utf-8", errors="ignore")
        subs = set(TAG_PATTERNS["sub"].findall(text))
        flows = set(TAG_PATTERNS["flow"].findall(text))
        acs = TAG_PATTERNS["ac"].findall(text)
        if not subs:
            errors.append(f"{rel}: 缺少 @sub 标签")
        for sub in sorted(subs - valid_subsystems):
            errors.append(f"{rel}: 非法 @sub:{sub}")
        if not flows:
            errors.append(f"{rel}: 缺少 @flow 标签")
        for flow in sorted(flows - valid_flows):
            errors.append(f"{rel}: @flow:{flow} 未在 FLOWS.md 登记")
        if not acs:
            errors.append(f"{rel}: 缺少 @ac 标签")
        for match in re.finditer(r"@ac:[^\s`'\"]+", text):
            if not AC_TAG_PATTERN.fullmatch(match.group(0)):
                errors.append(f"{rel}: 非法 AC 标签 {match.group(0)}")
    return GateResult(3, "三维标签合法性", errors)


def validate_gate_4(
    project_root: Path,
    plan_key: str,
    role: str,
    base_ref: str,
    issue_envelope: Path | None,
    role_base_ref: str | None = None,
) -> GateResult:
    del plan_key
    errors: list[str] = []
    write_paths: list[str] = []
    if issue_envelope and issue_envelope.exists():
        try:
            write_paths = [str(item) for item in _load_json(issue_envelope).get("write_paths", [])]
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"issue envelope 读取失败: {exc}")
    if role == "builder" and not write_paths:
        errors.append("Builder 门禁需要 issue envelope 中的 write_paths")
    changed, git_errors = _changed_files(project_root, role_base_ref or base_ref)
    errors.extend(git_errors)
    for path in changed:
        if not _role_allowed(path, role, write_paths):
            errors.append(f"{path}: 超出 role={role} 写白名单")
    return GateResult(4, "角色写白名单", errors)


def _has_removed_lines(project_root: Path, base_ref: str, path: str) -> bool:
    """Return True if git diff against base_ref removes or alters any existing line."""
    diff = _run_git(project_root, ["diff", "-U0", "--no-color", base_ref, "--", path])
    if diff.returncode != 0:
        return True
    for line in diff.stdout.splitlines():
        if line.startswith("-") and not line.startswith("--- "):
            return True
    return False


def validate_gate_5(
    project_root: Path,
    plan_key: str,
    base_ref: str,
    justification_path: Path | None,
    justification_schema: Path | None = None,
) -> GateResult:
    del plan_key
    errors: list[str] = []
    redline = False
    schema_path = justification_schema or _default_justification_schema()
    justifications, justification_errors = _parse_justification(justification_path, schema_path)
    errors.extend(justification_errors)
    justified_files = {row.get("test_file", "") for row in justifications}

    status = _run_git(project_root, ["diff", "--name-status", base_ref, "--", "tests"])
    if status.returncode != 0:
        return GateResult(5, "存量测试红线", [f"git diff 失败: {status.stderr.strip()}"], True)

    for line in status.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        change_type, path = parts[0], parts[1]
        if change_type.startswith("D"):
            errors.append(f"{path}: 删除既有测试文件")
            redline = True
            continue
        if change_type.startswith("R"):
            errors.append(f"{path}: 测试文件重命名需人工确认")
            redline = True
            continue
        if not change_type.startswith("M"):
            continue
        file_path = project_root / path
        if not file_path.exists():
            errors.append(f"{path}: 修改后的测试文件不存在")
            redline = True
            continue
        current = file_path.read_text(encoding="utf-8", errors="ignore")
        base = _run_git(project_root, ["show", f"{base_ref}:{path}"])
        if base.returncode != 0:
            errors.append(f"{path}: 无法读取基线内容")
            redline = True
            continue
        if SKIP_PATTERN.search(current):
            errors.append(f"{path}: 新增 .skip/.only/fail 标记")
            redline = True
        before_count = _assertion_count(base.stdout)
        after_count = _assertion_count(current)
        if after_count < before_count and path not in justified_files:
            errors.append(f"{path}: 断言数由 {before_count} 缩水到 {after_count} 且无归因")
            redline = True
        if _has_removed_lines(project_root, base_ref, path) and path not in justified_files:
            errors.append(f"{path}: 修改既有测试缺少 Test Diff Justification")
            redline = True

    for path in _test_files(project_root):
        rel = _relative(path, project_root)
        text = path.read_text(encoding="utf-8", errors="ignore")
        if SKIP_PATTERN.search(text):
            errors.append(f"{rel}: 包含 .skip/.only/fail 标记")
            redline = True
    return GateResult(5, "存量测试红线", errors, redline)


def validate_gate_6(
    project_root: Path,
    plan_key: str,
    required_acs: list[str],
    issue_envelope: Path | None,
) -> GateResult:
    errors: list[str] = []
    if not required_acs and issue_envelope and issue_envelope.exists():
        try:
            envelope = _load_json(issue_envelope)
            required_acs = [str(ac.get("id", "")) for ac in envelope.get("acceptance_criteria", [])]
        except (OSError, json.JSONDecodeError) as exc:
            return GateResult(6, "AC 100% 覆盖", [f"issue envelope 读取失败: {exc}"])
    required_acs = [ac for ac in required_acs if ac]
    if not required_acs:
        return GateResult(6, "AC 100% 覆盖", ["没有可校验的 required AC 集合"])

    found: set[str] = set()
    for path in _test_files(project_root):
        text = path.read_text(encoding="utf-8", errors="ignore")
        for ac_plan_key, ac_id in TAG_PATTERNS["ac"].findall(text):
            if ac_plan_key == plan_key:
                found.add(ac_id)
    for ac_id in required_acs:
        if ac_id not in found:
            errors.append(f"{plan_key}:{ac_id}: 缺少对应 @ac 标签")
    return GateResult(6, "AC 100% 覆盖", errors)


def run_all_gates(args: argparse.Namespace) -> list[GateResult]:
    project_root = Path(args.project_root).resolve()
    plan_key = args.plan_key.strip()
    required_acs = [item.strip() for item in args.required_acs.split(",") if item.strip()]
    issue_envelope = Path(args.issue_envelope).resolve() if args.issue_envelope else None
    justification_path = Path(args.justification_path).resolve() if args.justification_path else None
    justification_schema = Path(args.justification_schema).resolve() if args.justification_schema else None

    return [
        validate_gate_1(project_root, plan_key),
        validate_gate_2(project_root, plan_key),
        validate_gate_3(project_root, plan_key),
        validate_gate_4(project_root, plan_key, args.role, args.base_ref, issue_envelope, args.role_base_ref),
        validate_gate_5(project_root, plan_key, args.base_ref, justification_path, justification_schema),
        validate_gate_6(project_root, plan_key, required_acs, issue_envelope),
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate WF-E1 black-box test governance gates.")
    parser.add_argument("--project-root", required=True)
    parser.add_argument("--role", required=True, choices=["builder", "tester"])
    parser.add_argument("--plan-key", required=True)
    parser.add_argument("--required-acs", default="")
    parser.add_argument("--issue-envelope")
    parser.add_argument("--base-ref", default="main")
    parser.add_argument("--role-base-ref", default="", help="角色会话基线；Tester 应传 Builder checkpoint 提交")
    parser.add_argument("--justification-path")
    parser.add_argument("--justification-schema", help="Test Diff Justification Schema 路径；默认自动探测 issue-delivery Skill")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    try:
        gates = run_all_gates(args)
    except Exception as exc:  # noqa: BLE001 - CLI must not emit a bare traceback
        payload = {
            "status": "failed",
            "exit_code": 1,
            "gates": [],
            "error": str(exc),
        }
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"VALIDATE TEST SUITE FAILED: {exc}", file=sys.stderr)
        return 1

    redline = any(gate.redline for gate in gates)
    failed = [gate for gate in gates if not gate.passed]
    exit_code = 2 if redline else (1 if failed else 0)
    status = "human_approval_required" if redline else ("failed" if failed else "passed")
    payload = {
        "status": status,
        "exit_code": exit_code,
        "gates": [gate.to_dict() for gate in gates],
    }

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for gate in gates:
            label = "PASSED" if gate.passed else ("FAILED (HUMAN REDLINE)" if gate.redline else "FAILED")
            print(f"GATE {gate.gate_id} {label}: {gate.name}")
            for error in gate.errors:
                print(f"  - {error}")
        print(f"VALIDATE TEST SUITE {status.upper()} (exit {exit_code})")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
