#!/usr/bin/env python3
"""Static linter & architecture auditor for agentic-admin-spec ZCode workflow design.

Verifies 5 deterministic rules before any workflow change is accepted:
  R1. Domain Purity: zero REQ/reqId residue & zero human-confirmation/Escalation blocking flows
  R2. ZCode Runtime Contract & Build Drift: /* zcode-workflow */, no import/export, sync report(), 3-arg artifact.file(), build.py --check
  R3. Persona & Agent Integrity: every loadPersona(role) maps to .zcode/agents/<role>.md with valid frontmatter + body; no orphan agents
  R4. Gate & Schema Referential Integrity: every referenced gate exists in validate_gates.py; every schemas/*.json exists and parses
  R5. Blueprint-to-Code Topology Sync: every phase() stage in .dwf.ts is reflected in blueprint/03A

Usage:
    python3 scripts/audit_workflow_design.py
    python3 scripts/audit_workflow_design.py --root /path/to/agentic-admin-spec
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
from pathlib import Path


FORBIDDEN_REQ_PATTERN = re.compile(
    r"(reqId|req_|\bREQ\b|impacted_req|referenced_req|Requirement Design)",
    re.IGNORECASE,
)

FORBIDDEN_HUMAN_GATE_PATTERN = re.compile(
    r"(escalat(?:e|ion)|waiting_human|human_decisions|ResolveWorkflowQuestion|require-questions-closed|requireQuestionsClosed|人工确认|人工拍板|人工锁定)",
    re.IGNORECASE,
)

def _supported_gates(root: Path) -> set[str]:
    """从 validate_gates.py 的 argparse choices 派生真实门禁集合，避免双份清单漂移。"""
    validator = root / "scripts" / "validate_gates.py"
    if not validator.is_file():
        return set()
    try:
        tree = ast.parse(validator.read_text(encoding="utf-8"))
    except SyntaxError:
        return set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        if not isinstance(node.args[0], ast.Constant) or node.args[0].value != "--gate":
            continue
        for keyword in node.keywords:
            if keyword.arg != "choices" or not isinstance(keyword.value, (ast.List, ast.Tuple)):
                continue
            return {
                element.value
                for element in keyword.value.elts
                if isinstance(element, ast.Constant) and isinstance(element.value, str)
            }
    return set()


def _referenced_paths(text: str) -> set[str]:
    patterns = (
        r"blueprint/[^`\"'\s]+?\.md",
        r"schemas/[A-Za-z0-9._-]+\.json",
        r"scripts/[A-Za-z0-9._-]+\.py",
        r"(?<!\.\./)tools/[A-Za-z0-9_./-]+\.(?:py|ts)",
        r"\.\./tools/[A-Za-z0-9_./-]+\.(?:py|ts)",
    )
    paths: set[str] = set()
    for pattern in patterns:
        paths.update(re.findall(pattern, text))
    return paths


def _check_referenced_paths(root: Path, source: Path, text: str, label: str) -> list[str]:
    errors: list[str] = []
    for reference in sorted(_referenced_paths(text)):
        candidate = (root / reference).resolve()
        try:
            candidate.relative_to(root.resolve())
        except ValueError:
            # 允许显式引用 monorepo 共享工具，但必须真实存在。
            if not candidate.is_file():
                errors.append(f"[{label} 引用完整性] {source.relative_to(root)} 引用了不存在的文件: {reference}")
            continue
        if not candidate.is_file():
            errors.append(f"[{label} 引用完整性] {source.relative_to(root)} 引用了不存在的文件: {reference}")
    return errors


def _iter_purity_targets(root: Path) -> list[Path]:
    """Return workflow, agent, schema, script, and blueprint/03* files subject to domain purity rules.
    Excludes audit_workflow_design.py, test_workflow_audit.py, and 03C (which document the forbidden patterns themselves).
    """
    excluded_names = {
        "audit_workflow_design.py",
        "test_workflow_audit.py",
        "03C-工作流设计静态验证与架构审查机制.md",
    }
    targets: list[Path] = []
    scan_dirs = [
        root / ".zcode",
        root / "schemas",
        root / "scripts",
        root / "tools" / "workflow-kit",
        root / "blueprint" / "03-动态工作流架构：ZCode 编排蓝图与落地计划",
    ]
    for d in scan_dirs:
        if not d.exists():
            continue
        for p in sorted(d.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts and p.name not in excluded_names:
                targets.append(p)
    for top in (root / "AGENTS.md", root / "README.md", root / "blueprint" / "README.md"):
        if top.exists():
            targets.append(top)
    return targets


def check_r1_domain_purity(root: Path) -> list[str]:
    errors: list[str] = []
    for p in _iter_purity_targets(root):
        rel = p.relative_to(root)
        text = p.read_text(encoding="utf-8", errors="ignore")
        for idx, line in enumerate(text.splitlines(), 1):
            if FORBIDDEN_REQ_PATTERN.search(line):
                errors.append(f"[R1 概念纯洁性] {rel}:{idx} 发现禁用 REQ 概念残留: {line.strip()[:100]}")
            if FORBIDDEN_HUMAN_GATE_PATTERN.search(line):
                errors.append(f"[R1 全自动禁令] {rel}:{idx} 发现禁用人工确认/Escalation 流程: {line.strip()[:100]}")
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
            call_body = match.group(1)
            if call_body.count(",") < 2:
                errors.append(f"[R2 运行时契约] {rel} 中 artifact.file(...) 必须使用三参数签名 (id, path, opts)")

    if run_build_check:
        build_script = root / "tools" / "workflow-kit" / "build.py"
        if not build_script.is_file():
            errors.append("[R2 构建防漂移] 缺少 tools/workflow-kit/build.py，无法执行 --check")
        else:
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
        # Also detect dynamic target.agent roles from ReworkTarget union type
        for union_role in re.findall(r'["\'](scope-router|ooux-architect|flow-modeler|ux-designer|spec-integrator)["\']', src):
            referenced_roles.add(union_role)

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
            errors.extend(_check_referenced_paths(root, agent_file, body, "R3 Persona"))

    existing_agents = {p.stem for p in agents_dir.glob("*.md")} if agents_dir.exists() else set()
    orphans = sorted(existing_agents - referenced_roles)
    if orphans:
        errors.append(f"[R3 孤儿角色检测] .zcode/agents/ 中存在未被任何工作流引用的孤儿角色: {orphans}")

    return errors


def check_r4_gate_and_schema_integrity(root: Path) -> list[str]:
    errors: list[str] = []
    wf_dir = root / ".zcode" / "workflows"
    schemas_dir = root / "schemas"
    supported_gates = _supported_gates(root)
    if not supported_gates:
        errors.append("[R4 门禁引用] 无法从 scripts/validate_gates.py 解析 --gate choices")

    # Validate all schemas are valid JSON
    if schemas_dir.exists():
        for sp in sorted(schemas_dir.glob("*.json")):
            try:
                json.loads(sp.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                errors.append(f"[R4 Schema 合法性] {sp.relative_to(root)} JSON 语法错误: {exc}")

    for wf in sorted(wf_dir.glob("*.dwf.ts")) if wf_dir.exists() else []:
        rel = wf.relative_to(root)
        src = wf.read_text(encoding="utf-8")

        for gate in re.findall(r'(?:buildGateArgs|runGateWithRepair)\s*\(\s*["\']([^"\']+)["\']', src):
            if gate not in supported_gates:
                errors.append(f"[R4 门禁引用] {rel} 引用了未在 validate_gates.py 定义的门禁 '{gate}'")

        for schema_ref in set(re.findall(r'schemas/[a-zA-Z0-9._-]+\.json', src)):
            if not (root / schema_ref).exists():
                errors.append(f"[R4 Schema 引用] {rel} 引用了不存在的 Schema 文件 '{schema_ref}'")
        errors.extend(_check_referenced_paths(root, wf, src, "R4 工作流"))

    return errors


def check_r5_blueprint_sync(root: Path) -> list[str]:
    errors: list[str] = []
    bp_03a = root / "blueprint" / "03-动态工作流架构：ZCode 编排蓝图与落地计划" / "03A-ZCode 动态工作流总体架构与阶段编排规范.md"
    if not bp_03a.exists():
        return ["[R5 蓝图同步] 缺少 blueprint/03A 规范文档"]

    bp_text = bp_03a.read_text(encoding="utf-8")
    wf_dir = root / ".zcode" / "workflows"
    for wf in sorted(wf_dir.glob("*.dwf.ts")) if wf_dir.exists() else []:
        src = wf.read_text(encoding="utf-8")
        for phase_name in re.findall(r'phase\s*\(\s*["\']([^"\']+)["\']\s*\)', src):
            if phase_name not in bp_text:
                errors.append(
                    f"[R5 蓝图同步] {wf.name} 中的阶段 '{phase_name}' 未在 blueprint/03A 的 phase 注册表中精确记录"
                )
    return errors


def run_all_audits(root: Path, run_build_check: bool = True) -> list[str]:
    errors: list[str] = []
    errors.extend(check_r1_domain_purity(root))
    errors.extend(check_r2_runtime_contract(root, run_build_check=run_build_check))
    errors.extend(check_r3_persona_integrity(root))
    errors.extend(check_r4_gate_and_schema_integrity(root))
    errors.extend(check_r5_blueprint_sync(root))
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Static linter & architecture auditor for ZCode workflow design.")
    parser.add_argument(
        "--root",
        default=str(Path(__file__).resolve().parents[1]),
        help="agentic-admin-spec 根目录路径",
    )
    parser.add_argument("--skip-build-check", action="store_true", help="跳过 build.py --check")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    errors = run_all_audits(root, run_build_check=not args.skip_build_check)
    if errors:
        print(f"WORKFLOW DESIGN AUDIT FAILED ({len(errors)} issues):")
        for e in errors:
            print(f"  - {e}")
        return 1

    print(f"WORKFLOW DESIGN AUDIT PASSED (R1~R5 all green): root={root}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
