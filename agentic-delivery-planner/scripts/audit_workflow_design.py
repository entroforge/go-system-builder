#!/usr/bin/env python3
"""Static linter & architecture auditor for agentic-delivery-planner ZCode workflow design.

Verifies 6 deterministic rules:
  R1. Domain Purity: zero legacy REQ / reqId residue
  R2. ZCode Runtime Contract & Build Drift: /* zcode-workflow */, no import/export, sync report(), 3-arg artifact.file(), build.py --check
  R3. Persona & Agent Integrity: every loadPersona(role) maps to .zcode/agents/<role>.md with valid frontmatter + body; no orphan agents
  R4. Gate & Schema Referential Integrity: every referenced gate exists in validate_delivery_plan.py; every schemas/*.json parses
  R5. Blueprint-to-Code Phase Sync: every phase() in .dwf.ts is reflected in blueprint/02
  R6. Dependency Boundary: workflows may only call scripts/ inside this toolkit; no "../" relative path escaping the toolkit

Usage:
    python3 scripts/audit_workflow_design.py
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path


FORBIDDEN_REQ_PATTERN = re.compile(
    r"(reqId|req_|\bREQ\b|impacted_req|referenced_req|Requirement Design)",
    re.IGNORECASE,
)

SUPPORTED_GATES = {"0", "1", "2", "3", "all"}


def check_r1_domain_purity(root: Path) -> list[str]:
    errors: list[str] = []
    scan_dirs = [root / ".zcode", root / "schemas", root / "scripts", root / "tools" / "workflow-kit"]
    excluded = {"audit_workflow_design.py"}
    for d in scan_dirs:
        if not d.exists():
            continue
        for p in sorted(d.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts and p.name not in excluded:
                text = p.read_text(encoding="utf-8", errors="ignore")
                for idx, line in enumerate(text.splitlines(), 1):
                    if FORBIDDEN_REQ_PATTERN.search(line):
                        errors.append(f"[R1 概念纯洁性] {p.relative_to(root)}:{idx} 发现禁用 REQ 概念残留: {line.strip()[:100]}")
    return errors


def check_r2_runtime_contract(root: Path, run_build_check: bool = True) -> list[str]:
    errors: list[str] = []
    wf_dir = root / ".zcode" / "workflows"
    dwf_files = sorted(wf_dir.glob("*.dwf.ts")) if wf_dir.exists() else []
    if not dwf_files:
        return [f"[R2 运行时契约] {wf_dir} 下未找到任何 .dwf.ts 工作流文件"]

    for wf in dwf_files:
        rel = wf.relative_to(root)
        src = wf.read_text(encoding="utf-8")
        if not src.startswith("/* zcode-workflow"):
            errors.append(f"[R2 运行时契约] {rel} 必须以 `/* zcode-workflow` Frontmatter 开头")
        else:
            header_end = src.find("*/")
            header = src[:header_end] if header_end != -1 else ""
            for req_field in ("description:", "whenToUse:", "args:"):
                if req_field not in header:
                    errors.append(f"[R2 运行时契约] {rel} Frontmatter 缺少必填字段 `{req_field}`")

        if re.search(r"^(import|export)\s+", src, flags=re.MULTILINE):
            errors.append(f"[R2 运行时契约] {rel} 包含 ZCode 不支持的顶层 import/export 语句")

        if re.search(r"\bawait\s+report\s*\(", src):
            errors.append(f"[R2 运行时契约] {rel} 误用了 `await report(...)`（report 为同步调用）")

        for match in re.finditer(r"artifact\.file\s*\(([^)]+)\)", src, flags=re.DOTALL):
            if match.group(1).count(",") < 2:
                errors.append(f"[R2 运行时契约] {rel} 中 artifact.file(...) 必须使用三参数签名 (id, path, opts)")

    if run_build_check:
        build_script = root / "tools" / "workflow-kit" / "build.py"
        if build_script.exists():
            proc = subprocess.run(
                [sys.executable, str(build_script), "--check"],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            if proc.returncode != 0:
                errors.append(f"[R2 构建防漂移] build.py --check 失败: {(proc.stdout + proc.stderr).strip()}")

    return errors


def check_r3_persona_integrity(root: Path) -> list[str]:
    errors: list[str] = []
    wf_dir = root / ".zcode" / "workflows"
    agents_dir = root / ".zcode" / "agents"

    referenced_roles: set[str] = set()
    for wf in sorted(wf_dir.glob("*.dwf.ts")) if wf_dir.exists() else []:
        src = wf.read_text(encoding="utf-8")
        for role in re.findall(r'loadPersona\s*\(\s*["\']([a-z0-9-]+)["\']\s*\)', src):
            referenced_roles.add(role)

    for role in sorted(referenced_roles):
        agent_file = agents_dir / f"{role}.md"
        if not agent_file.exists():
            errors.append(f"[R3 角色完整性] 工作流引用了角色 '{role}'，但缺少 {agent_file.relative_to(root)}")
            continue
        content = agent_file.read_text(encoding="utf-8")
        if not content.startswith("---\n") or "\n---\n" not in content[4:]:
            errors.append(f"[R3 角色完整性] {agent_file.relative_to(root)} 缺少合法的 YAML frontmatter")
        else:
            fm_end = content.index("\n---\n", 4)
            fm = content[4:fm_end]
            body = content[fm_end + 5 :].strip()
            if "name:" not in fm or "description:" not in fm:
                errors.append(f"[R3 角色完整性] {agent_file.relative_to(root)} frontmatter 缺少 name 或 description")
            if len(body) < 40:
                errors.append(f"[R3 角色完整性] {agent_file.relative_to(root)} Persona 正文过短或为空")

    existing_agents = {p.stem for p in agents_dir.glob("*.md")} if agents_dir.exists() else set()
    orphans = sorted(existing_agents - referenced_roles)
    if orphans:
        errors.append(f"[R3 孤儿角色检测] .zcode/agents/ 中存在未被工作流引用的孤儿角色: {orphans}")

    return errors


def check_r4_gate_and_schema_integrity(root: Path) -> list[str]:
    errors: list[str] = []
    wf_dir = root / ".zcode" / "workflows"
    schemas_dir = root / "schemas"

    if schemas_dir.exists():
        for sp in sorted(schemas_dir.glob("*.json")):
            try:
                json.loads(sp.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                errors.append(f"[R4 Schema 合法性] {sp.relative_to(root)} JSON 语法错误: {exc}")

    for wf in sorted(wf_dir.glob("*.dwf.ts")) if wf_dir.exists() else []:
        rel = wf.relative_to(root)
        src = wf.read_text(encoding="utf-8")
        for gate in re.findall(r'buildGateArgs\s*\(\s*["\']([^"\']+)["\']', src):
            if gate not in SUPPORTED_GATES:
                errors.append(f"[R4 门禁引用] {rel} 引用了未定义的门禁 '{gate}'")
        for schema_ref in set(re.findall(r'schemas/[a-zA-Z0-9._-]+\.json', src)):
            if not (root / schema_ref).exists():
                errors.append(f"[R4 Schema 引用] {rel} 引用了不存在的 Schema 文件 '{schema_ref}'")

    return errors


def check_r5_blueprint_sync(root: Path) -> list[str]:
    errors: list[str] = []
    bp_02 = root / "blueprint" / "02-平台无关幂等提单与ZCode工作流规范.md"
    if not bp_02.exists():
        return ["[R5 蓝图同步] 缺少 blueprint/02-平台无关幂等提单与ZCode工作流规范.md"]

    bp_text = bp_02.read_text(encoding="utf-8")
    wf_dir = root / ".zcode" / "workflows"
    for wf in sorted(wf_dir.glob("*.dwf.ts")) if wf_dir.exists() else []:
        src = wf.read_text(encoding="utf-8")
        for phase_name in re.findall(r'phase\s*\(\s*["\']([^"\']+)["\']\s*\)', src):
            # Support "Phase 2 & 3" -> check "Phase 2" and "Phase 3"
            m = re.match(r"^(Phase\s+\d+)(?:\s*&\s*(\d+))?", phase_name)
            if m:
                tokens = [m.group(1)]
                if m.group(2):
                    tokens.append(f"Phase {m.group(2)}")
                for tok in tokens:
                    if tok not in bp_text:
                        errors.append(f"[R5 蓝图同步] {wf.name} 中的阶段 '{phase_name}'（{tok}）未在 blueprint/02 中记录")
    return errors


def check_r6_dependency_boundary(root: Path) -> list[str]:
    """R6: workflows may only call scripts inside this toolkit.

    A "../" relative path means the workflow silently depends on the caller's CWD
    and on files outside this toolkit (e.g. a second asset-board entry point).
    """
    errors: list[str] = []
    wf_dir = root / ".zcode" / "workflows"
    for wf in sorted(wf_dir.glob("*.dwf.ts")) if wf_dir.exists() else []:
        rel = wf.relative_to(root)
        src = wf.read_text(encoding="utf-8")
        for match in re.finditer(r'"([^"\n]*\.\.[^"\n]*)"', src):
            errors.append(
                f"[R6 依赖边界] {rel} 引用了套件外的相对路径: '{match.group(1)}'"
                "（工作流只允许调用本套件 scripts/ 下的脚本）"
            )
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Static linter & architecture auditor for agentic-delivery-planner.")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--skip-build-check", action="store_true")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    errors: list[str] = []
    errors.extend(check_r1_domain_purity(root))
    errors.extend(check_r2_runtime_contract(root, run_build_check=not args.skip_build_check))
    errors.extend(check_r3_persona_integrity(root))
    errors.extend(check_r4_gate_and_schema_integrity(root))
    errors.extend(check_r5_blueprint_sync(root))
    errors.extend(check_r6_dependency_boundary(root))

    if errors:
        print(f"WORKFLOW DESIGN AUDIT FAILED ({len(errors)} issues):")
        for e in errors:
            print(f"  - {e}")
        return 1

    print(f"WORKFLOW DESIGN AUDIT PASSED (R1~R6 all green): root={root}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
