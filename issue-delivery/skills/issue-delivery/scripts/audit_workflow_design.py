#!/usr/bin/env python3
"""Static linter and architecture auditor for the WF-E1 workflow suite.

Two layouts are supported with the same rules:

    Source layout:
        <repo>/skills/issue-delivery/
        <repo>/workflows/issue-delivery.dwf.ts

    Installed layout:
        <target>/.agents/skills/issue-delivery/  (or .zcode/skills/...)
        <target>/.zcode/workflows/issue-delivery.dwf.ts

Only the explicitly named issue-delivery workflow is audited. Other workflows,
project-level agent directories, and personas belonging to other skills are not
scanned.

Verifies:
  R1. Domain purity: no legacy REQ / reqId residue.
  R2. ZCode runtime contract and generated-workflow drift.
  R3. Persona integrity and orphan detection in references/personas.
  R4. Skill script and Schema referential integrity.
  R5. Blueprint-to-code Phase 0–4 synchronization in references/blueprint.
  R6. Dependency boundary: only declared worktree and artifact paths may escape.
  R7. WF-E1 safety invariants: native Issue load, round caps, cleanup, no merge.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_FILENAME = "issue-delivery.dwf.ts"
PERSONAS_RELPATH = Path("references") / "personas"
BLUEPRINT_RELPATH = Path("references") / "blueprint"
SCHEMAS_RELPATH = Path("schemas")
SCRIPTS_RELPATH = Path("scripts")
KIT_RELPATH = Path("tools") / "workflow-kit"

FORBIDDEN_REQ_PATTERN = re.compile(
    r"(reqId|req_|\bREQ\b|impacted_req|referenced_req|Requirement Design)",
    re.IGNORECASE,
)

_SCRIPT_ARG_PATTERN = re.compile(r'scriptArgs\s*\(\s*["\']([^"\']+\.py)["\']')
_SCRIPT_PATH_PATTERN = re.compile(
    r"(?:\$\{skillRoot\}/scripts/|\$\{skillsRoot\}/issue-delivery/scripts/|(?<![\w./-])scripts/)([A-Za-z0-9._-]+\.py)"
)
_SCHEMA_PATH_PATTERN = re.compile(
    r"(?:\$\{skillRoot\}/schemas/|\$\{skillsRoot\}/issue-delivery/schemas/|(?<![\w./-])schemas/)([A-Za-z0-9._-]+\.json)"
)
_QUOTED_PARENT_PATH_PATTERN = re.compile(r'["\'`]([^"\'`\n]*\.\.[^"\'`\n]*)["\'`]')


def _is_source_layout(skill_root: Path) -> bool:
    return skill_root.parent.name == "skills" and skill_root.parents[1].name not in {".agents", ".zcode"}


def _repo_root_for(skill_root: Path) -> Path:
    """Return the repository/target root that owns the skill package."""
    resolved = skill_root.resolve()
    if resolved.parent.name == "skills":
        if resolved.parents[1].name in {".agents", ".zcode"}:
            return resolved.parents[2]
        return resolved.parents[1]
    return resolved.parents[2]


def _resolve_workflow(skill_root: Path, workflow: str | Path | None = None) -> Path:
    """Resolve only issue-delivery.dwf.ts for the detected layout."""
    if workflow:
        candidate = Path(workflow).expanduser()
        if not candidate.is_absolute():
            candidate = Path.cwd() / candidate
        return candidate.resolve()

    repo_root = _repo_root_for(skill_root)
    workflow_dir = repo_root / "workflows" if _is_source_layout(skill_root.resolve()) else repo_root / ".zcode" / "workflows"
    return (workflow_dir / WORKFLOW_FILENAME).resolve()


def _resolve_blueprint_root(skill_root: Path, blueprint: str | Path | None = None) -> Path:
    if blueprint:
        candidate = Path(blueprint).expanduser()
        if not candidate.is_absolute():
            candidate = Path.cwd() / candidate
        return candidate.resolve()
    return (skill_root / BLUEPRINT_RELPATH).resolve()


def _display(path: Path, root: Path) -> str:
    try:
        return str(path.resolve().relative_to(root.resolve()))
    except ValueError:
        return str(path)


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def check_r1_domain_purity(root: Path, blueprint_root: Path | None = None) -> list[str]:
    errors: list[str] = []
    if blueprint_root is None:
        blueprint_root = _resolve_blueprint_root(root)
    excluded = {"audit_workflow_design.py", "test_workflow_audit.py"}
    targets: list[Path] = []
    skill_md = root / "SKILL.md"
    if skill_md.is_file():
        targets.append(skill_md)

    for directory in (
        root / PERSONAS_RELPATH,
        blueprint_root,
        root / SCHEMAS_RELPATH,
        root / SCRIPTS_RELPATH,
        root / KIT_RELPATH,
    ):
        if not directory.exists():
            continue
        for path in sorted(directory.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts or path.name in excluded:
                continue
            targets.append(path)

    for path in targets:
        text = _read_text(path)
        for line_no, line in enumerate(text.splitlines(), 1):
            if FORBIDDEN_REQ_PATTERN.search(line):
                errors.append(
                    f"[R1 概念纯洁性] {_display(path, root)}:{line_no} 发现禁用 REQ 概念残留: {line.strip()[:100]}"
                )
    return errors


def check_r2_runtime_contract(
    root: Path,
    workflow: str | Path | None = None,
    run_build_check: bool = True,
) -> list[str]:
    errors: list[str] = []
    workflow_path = _resolve_workflow(root, workflow)
    if not workflow_path.is_file():
        return [f"[R2 运行时契约] 未找到工作流文件: {workflow_path}"]

    rel = _display(workflow_path, root)
    source = _read_text(workflow_path)
    if not source.startswith("/* zcode-workflow"):
        errors.append(f"[R2 运行时契约] {rel} 必须以 `/* zcode-workflow` Frontmatter 开头")
    else:
        header_end = source.find("*/")
        header = source[:header_end] if header_end != -1 else ""
        for field in ("description:", "whenToUse:", "args:"):
            if field not in header:
                errors.append(f"[R2 运行时契约] {rel} Frontmatter 缺少必填字段 `{field}`")

    if re.search(r"^(import|export)\s+", source, flags=re.MULTILINE):
        errors.append(f"[R2 运行时契约] {rel} 包含 ZCode 不支持的顶层 import/export 语句")
    if re.search(r"\bawait\s+report\s*\(", source):
        errors.append(f"[R2 运行时契约] {rel} 误用了 `await report(...)`（report 为同步调用）")

    if run_build_check:
        build_script = root / KIT_RELPATH / "build.py"
        if not build_script.is_file():
            errors.append("[R2 构建防漂移] 缺少 tools/workflow-kit/build.py，无法执行 --check")
        else:
            proc = subprocess.run(
                [sys.executable, str(build_script), "--check", "--output", str(workflow_path)],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            if proc.returncode != 0:
                errors.append(
                    f"[R2 构建防漂移] build.py --check --output {rel} 失败: "
                    f"{(proc.stdout + proc.stderr).strip()}"
                )
    return errors


def _referenced_roles(source: str) -> set[str]:
    roles = set(re.findall(r'loadPersona\s*\(\s*["\']([a-z0-9-]+)["\']\s*\)', source))
    roles.update(re.findall(r"references/personas/([A-Za-z0-9._-]+)\.md", source))
    return roles


def check_r3_persona_integrity(
    root: Path,
    workflow: str | Path | None = None,
    blueprint_root: Path | None = None,
) -> list[str]:
    del blueprint_root  # Kept for a stable rule signature across layouts.
    errors: list[str] = []
    workflow_path = _resolve_workflow(root, workflow)
    if not workflow_path.is_file():
        return [f"[R3 角色完整性] 未找到工作流文件，无法解析角色引用: {workflow_path}"]

    personas_dir = root / PERSONAS_RELPATH
    referenced_roles = _referenced_roles(_read_text(workflow_path))
    for role in sorted(referenced_roles):
        persona_file = personas_dir / f"{role}.md"
        if not persona_file.is_file():
            errors.append(
                f"[R3 角色完整性] 工作流引用了角色 '{role}'，但缺少 {_display(persona_file, root)}"
            )
            continue
        content = _read_text(persona_file)
        if not content.startswith("---\n") or "\n---\n" not in content[4:]:
            errors.append(f"[R3 角色完整性] {_display(persona_file, root)} 缺少合法的 YAML frontmatter")
            continue
        frontmatter_end = content.index("\n---\n", 4)
        frontmatter = content[4:frontmatter_end]
        body = content[frontmatter_end + 5 :].strip()
        if "name:" not in frontmatter or "description:" not in frontmatter:
            errors.append(f"[R3 角色完整性] {_display(persona_file, root)} frontmatter 缺少 name 或 description")
        if len(body) < 40:
            errors.append(f"[R3 角色完整性] {_display(persona_file, root)} Persona 正文过短或为空")

    existing = {path.stem for path in personas_dir.glob("*.md")} if personas_dir.is_dir() else set()
    orphans = sorted(existing - referenced_roles)
    if orphans:
        errors.append(f"[R3 孤儿角色检测] references/personas/ 中存在未被工作流引用的角色: {orphans}")
    return errors


def check_r4_gate_and_schema_integrity(
    root: Path,
    workflow: str | Path | None = None,
    blueprint_root: str | Path | None = None,
) -> list[str]:
    del blueprint_root  # R4 is intentionally limited to Skill scripts/schemas.
    errors: list[str] = []
    workflow_path = _resolve_workflow(root, workflow)
    schemas_dir = root / SCHEMAS_RELPATH

    for schema in sorted(schemas_dir.glob("*.json")):
        try:
            json.loads(_read_text(schema))
        except json.JSONDecodeError as exc:
            errors.append(f"[R4 Schema 合法性] {_display(schema, root)} JSON 语法错误: {exc}")

    if not workflow_path.is_file():
        return errors + [f"[R4 工作流引用] 未找到工作流文件: {workflow_path}"]

    source = _read_text(workflow_path)
    scripts = set(_SCRIPT_ARG_PATTERN.findall(source))
    scripts.update(_SCRIPT_PATH_PATTERN.findall(source))
    for script in sorted(scripts):
        script_path = root / SCRIPTS_RELPATH / script
        if not script_path.is_file():
            errors.append(
                f"[R4 脚本引用] {workflow_path.name} 引用了不存在的 Skill 脚本 scripts/{script}"
            )

    for schema in sorted(set(_SCHEMA_PATH_PATTERN.findall(source))):
        schema_path = schemas_dir / schema
        if not schema_path.is_file():
            errors.append(
                f"[R4 Schema 引用] {workflow_path.name} 引用了不存在的 Skill Schema schemas/{schema}"
            )
    return errors


def check_r5_blueprint_sync(
    root: Path,
    workflow: str | Path | None = None,
    blueprint_root: str | Path | None = None,
) -> list[str]:
    errors: list[str] = []
    resolved_blueprint = _resolve_blueprint_root(root, blueprint_root)
    blueprint_texts = [
        _read_text(path) for path in sorted(resolved_blueprint.rglob("*.md")) if path.is_file()
    ]
    combined = "\n".join(blueprint_texts)
    if not combined:
        return [f"[R5 蓝图同步] references/blueprint/ 下没有可核对的 Markdown 文档: {resolved_blueprint}"]

    workflow_path = _resolve_workflow(root, workflow)
    if not workflow_path.is_file():
        return errors + [f"[R5 蓝图同步] 未找到工作流文件: {workflow_path}"]

    source = _read_text(workflow_path)
    for phase_name in re.findall(r'phase\s*\(\s*["\']([^"\']+)["\']\s*\)', source):
        match = re.match(r"^(Phase\s+\d+)", phase_name)
        if match and match.group(1) not in combined:
            errors.append(f"[R5 蓝图同步] {workflow_path.name} 阶段 '{phase_name}' 未在 references/blueprint 中记录")
    return errors


def _allowed_external_path(value: str) -> bool:
    if value.startswith(("../.worktrees/", "${projectRoot}/../.worktrees/")):
        return True
    if value == "../.worktrees":
        return True
    for prefix in ("${skillRoot}/.artifacts", "${skillsRoot}/.artifacts"):
        if value == prefix or value.startswith(f"{prefix}/"):
            return True
    return False


def check_r6_dependency_boundary(root: Path, workflow: str | Path | None = None) -> list[str]:
    errors: list[str] = []
    workflow_path = _resolve_workflow(root, workflow)
    if not workflow_path.is_file():
        return [f"[R6 依赖边界] 未找到工作流文件: {workflow_path}"]

    source = _read_text(workflow_path)
    for match in _QUOTED_PARENT_PATH_PATTERN.finditer(source):
        value = match.group(1)
        if _allowed_external_path(value):
            continue
        errors.append(f"[R6 依赖边界] {workflow_path.name} 引用了未声明的套件外相对路径: '{value}'")
    return errors


def check_r7_safety_invariants(root: Path, workflow: str | Path | None = None) -> list[str]:
    errors: list[str] = []
    workflow_path = _resolve_workflow(root, workflow)
    if not workflow_path.is_file():
        return [f"[R7 安全不变量] 未找到工作流文件: {workflow_path}"]
    source = _read_text(workflow_path)

    required_markers = {
        "原生 Issue 装载": "load_issue.py",
        "expected claimant 校验": "expectedClaimant",
        "全局黑盒收敛上限": "MAX_BLACKBOX_ROUNDS",
        "Investigator 同根因修复上限": "MAX_POST_INVESTIGATOR_SAME_ROOT",
        "槽位释放": "slot_manager.py",
        "blocked 保留 worktree": "--preserve-worktree",
        "smoke 禁止远端写": "--smoke",
        "Investigator 只读约束": "业务代码、tests/、docs/ 零写入",
        "人工红线终态": "wait_human",
        "人工红线事件": "human_redline",
        "SLOT_ID 透传": "--slot-id",
        "artifacts 目录透传": "--artifacts-dir",
        "DCR artifact 路径": "dcrArtifactPath",
        "最终 artifact 发布": "artifact.markdown",
    }
    for label, marker in required_markers.items():
        if marker not in source:
            errors.append(f"[R7 安全不变量] 缺少 {label}: {marker}")
    if source.count("report(") < 4:
        errors.append("[R7 安全不变量] report(...) 调用少于 4 次，阶段进度未完整上报")

    for forbidden in ("gh pr merge", "glab mr merge", "git push", "gh pr create", "glab mr create"):
        if forbidden in source:
            errors.append(f"[R7 安全不变量] 工作流不得直接执行 `{forbidden}`，必须经 Python 脚本封装")
    direct_command_patterns = {
        "git push": r'world\.run\s*\(\s*["\']git["\']\s*,\s*\[\s*["\']push["\']',
        "gh pr create": r'world\.run\s*\(\s*["\']gh["\']\s*,\s*\[\s*["\']pr["\']\s*,\s*["\']create["\']',
        "glab mr create": r'world\.run\s*\(\s*["\']glab["\']\s*,\s*\[\s*["\']mr["\']\s*,\s*["\']create["\']',
        "gh pr merge": r'world\.run\s*\(\s*["\']gh["\']\s*,\s*\[\s*["\']pr["\']\s*,\s*["\']merge["\']',
        "glab mr merge": r'world\.run\s*\(\s*["\']glab["\']\s*,\s*\[\s*["\']mr["\']\s*,\s*["\']merge["\']',
    }
    for label, pattern in direct_command_patterns.items():
        if re.search(pattern, source):
            errors.append(f"[R7 安全不变量] 工作流不得直接执行 `{label}`，必须经 Python 脚本封装")
    return errors


def run_all_audits(
    root: Path,
    workflow: str | Path | None = None,
    run_build_check: bool = True,
    blueprint: str | Path | None = None,
) -> list[str]:
    blueprint_root = _resolve_blueprint_root(root, blueprint)
    errors: list[str] = []
    errors.extend(check_r1_domain_purity(root, blueprint_root=blueprint_root))
    errors.extend(check_r2_runtime_contract(root, workflow=workflow, run_build_check=run_build_check))
    errors.extend(check_r3_persona_integrity(root, workflow=workflow, blueprint_root=blueprint_root))
    errors.extend(check_r4_gate_and_schema_integrity(root, workflow=workflow, blueprint_root=blueprint_root))
    errors.extend(check_r5_blueprint_sync(root, workflow=workflow, blueprint_root=blueprint_root))
    errors.extend(check_r6_dependency_boundary(root, workflow=workflow))
    errors.extend(check_r7_safety_invariants(root, workflow=workflow))
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Static linter and architecture auditor for WF-E1.")
    parser.add_argument("--root", default=str(SKILL_ROOT), help="issue-delivery Skill 根目录")
    parser.add_argument("--workflow", default=None, help=f"待审计工作流（默认仅 {WORKFLOW_FILENAME}）")
    parser.add_argument("--blueprint", default=None, help="蓝图根目录（默认 <skill-root>/references/blueprint）")
    parser.add_argument("--skip-build-check", action="store_true", help="跳过 build.py --check")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    workflow_path = _resolve_workflow(root, args.workflow)
    blueprint_root = _resolve_blueprint_root(root, args.blueprint)
    errors = run_all_audits(
        root,
        workflow=workflow_path,
        run_build_check=not args.skip_build_check,
        blueprint=blueprint_root,
    )
    if errors:
        print(f"WORKFLOW DESIGN AUDIT FAILED ({len(errors)} issues):")
        for error in errors:
            print(f"  - {error}")
        return 1

    print(
        f"WORKFLOW DESIGN AUDIT PASSED (R1~R7 all green): "
        f"root={root} workflow={workflow_path} blueprint={blueprint_root}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
