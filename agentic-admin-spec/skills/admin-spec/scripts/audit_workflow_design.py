#!/usr/bin/env python3
"""Static linter & architecture auditor for the admin-spec skill package.

Layout contract (two supported layouts, audited with the very same rules):

    Source layout (this repository):
        <repo>/skills/admin-spec/                             <- skill root (audited assets)
            SKILL.md
            references/personas/*.md                         <- 11 personas
            schemas/*.json
            scripts/*.py
            tools/workflow-kit/**
        <repo>/workflows/admin-module-design.dwf.ts          <- generated thin workflow
        <repo>/blueprint/**                                  <- 00 ~ 03C authoritative methodology

    Installed layout (target project; the installer merges the blueprint into the skill):
        <target>/.agents/skills/admin-spec/                   <- skill root (audited assets)
            SKILL.md
            references/blueprint/**                           <- 00 ~ 03C authoritative methodology
            references/personas/*.md
            schemas/*.json
            scripts/*.py
            tools/workflow-kit/**
        <target>/.zcode/workflows/admin-module-design.dwf.ts  <- generated thin workflow

Path resolution rules (layout aware):
    * repo / target root : <root>/skills/admin-spec                -> parents[1]
                           <root>/{.agents,.zcode}/skills/admin-spec -> parents[2]
    * blueprint root     : explicit --blueprint, else <skill-root>/references/blueprint,
                           else <repo-root>/blueprint
    * workflow file      : explicit --workflow, else <skill-root>/.zcode/workflows,
                           else <repo-root>/workflows, else <repo-root>/.zcode/workflows

Verifies 5 deterministic rules before any workflow change is accepted:

  R1. Domain Purity: zero REQ/reqId residue & zero human-confirmation/Escalation
      blocking flows *inside the skill package only* (SKILL.md, references/personas,
      schemas, scripts, tools/workflow-kit) plus the real blueprint 03-* chapters.
      The auditor itself, its test-suite and blueprint 03C are excluded because they
      document the forbidden patterns.  The target project's AGENTS.md / README is
      never scanned.
  R2. ZCode Runtime Contract & Build Drift: /* zcode-workflow */, no import/export,
      sync report(), 3-arg artifact.file(), plus `build.py --check --output <workflow>`.
  R3. Persona Integrity: every loadPersona(role) maps to references/personas/<role>.md
      with valid frontmatter + body; no orphan personas.
  R4. Gate & Schema Referential Integrity: every referenced gate exists in
      scripts/validate_gates.py; every schemas/*.json exists and parses; every
      blueprint / schema / script / kit reference resolves (both `${ZCODE_SKILL_DIR}/...`
      and plain relative forms are recognised).  `references/blueprint/...` references
      fall back to the real blueprint root when the skill no longer ships the blueprint.
  R5. Blueprint-to-Code Topology Sync: every phase() stage in the workflow is
      reflected in <blueprint-root>/03*/03A*.

Usage:
    python3 skills/admin-spec/scripts/audit_workflow_design.py
    python3 skills/admin-spec/scripts/audit_workflow_design.py --root <skill-root>
    python3 skills/admin-spec/scripts/audit_workflow_design.py --workflow <x.dwf.ts>
    python3 skills/admin-spec/scripts/audit_workflow_design.py --blueprint <blueprint-dir>
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
from pathlib import Path


# --------------------------------------------------------------------------- #
# Canonical locations
# --------------------------------------------------------------------------- #

SKILL_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_FILENAME = "admin-module-design.dwf.ts"
WORKFLOW_RELPATH = Path(".zcode") / "workflows" / WORKFLOW_FILENAME
SOURCE_WORKFLOW_RELPATH = Path("workflows") / WORKFLOW_FILENAME

PERSONAS_RELPATH = Path("references") / "personas"
BLUEPRINT_RELPATH = Path("references") / "blueprint"
REPO_BLUEPRINT_RELPATH = Path("blueprint")
SKILL_BLUEPRINT_PREFIX = "references/blueprint/"
SCHEMAS_RELPATH = Path("schemas")
SCRIPTS_RELPATH = Path("scripts")
KIT_RELPATH = Path("tools") / "workflow-kit"

SKILL_DIR_PREFIXES = ("${ZCODE_SKILL_DIR}/", "${skillRoot}/", "${SKILL_DIR}/")

FORBIDDEN_REQ_PATTERN = re.compile(
    r"(reqId|req_|\bREQ\b|impacted_req|referenced_req|Requirement Design)",
    re.IGNORECASE,
)

FORBIDDEN_HUMAN_GATE_PATTERN = re.compile(
    r"(escalat(?:e|ion)|waiting_human|human_decisions|ResolveWorkflowQuestion|require-questions-closed|requireQuestionsClosed|人工确认|人工拍板|人工锁定)",
    re.IGNORECASE,
)

# Path-like tokens: everything that is not whitespace / quote / bracket noise.
# Curly braces stay inside tokens so `${ZCODE_SKILL_DIR}/...` placeholders survive.
_PATH_TOKEN_PATTERN = re.compile(r"[^\s`'\"()\[\]<>|]+")
_TRAILING_NOISE = "，。；、！？：,.;!?)]}>》」』…"
_ASSET_EXTENSIONS = (".md", ".json", ".py", ".ts")


# --------------------------------------------------------------------------- #
# Path helpers
# --------------------------------------------------------------------------- #


def _repo_root_for(skill_root: Path) -> Path:
    """Repository / target root that owns the skill package (layout aware).

    source layout    <root>/skills/admin-spec              -> parents[1]
    installed layout <root>/.agents/skills/admin-spec      -> parents[2]
                     <root>/.zcode/skills/admin-spec       -> parents[2]
    """
    resolved = skill_root.resolve()
    parents = resolved.parents
    if len(parents) >= 2 and parents[0].name == "skills":
        if parents[1].name in {".agents", ".zcode"}:
            if len(parents) >= 3:
                return parents[2]
        else:
            return parents[1]
    if len(parents) >= 3:
        return parents[2]
    return resolved


def _resolve_blueprint_root(skill_root: Path, blueprint: str | Path | None = None) -> Path:
    """Resolve the real blueprint root (00 ~ 03C).

    Explicit --blueprint wins.  Otherwise prefer the blueprint merged into the skill
    (<skill-root>/references/blueprint) and fall back to <repo-root>/blueprint, so the
    auditor keeps working after the blueprint is moved out of the skill package.
    """
    if blueprint:
        candidate = Path(blueprint).expanduser()
        if not candidate.is_absolute():
            candidate = Path.cwd() / candidate
        return candidate.resolve()

    in_skill = skill_root / BLUEPRINT_RELPATH
    if in_skill.is_dir():
        return in_skill.resolve()
    repo_blueprint = _repo_root_for(skill_root) / REPO_BLUEPRINT_RELPATH
    if repo_blueprint.is_dir():
        return repo_blueprint.resolve()
    return in_skill.resolve()


def _resolve_workflow(skill_root: Path, workflow: str | Path | None = None) -> Path:
    """Resolve the audited .dwf.ts.

    Explicit --workflow wins.  Otherwise: <skill-root>/.zcode/workflows ->
    <repo-root>/workflows (source layout) -> <repo-root>/.zcode/workflows (installed).
    """
    if workflow:
        candidate = Path(workflow).expanduser()
        if not candidate.is_absolute():
            candidate = Path.cwd() / candidate
        return candidate.resolve()

    repo_root = _repo_root_for(skill_root)
    for candidate in (
        skill_root / WORKFLOW_RELPATH,
        repo_root / SOURCE_WORKFLOW_RELPATH,
        repo_root / WORKFLOW_RELPATH,
    ):
        if candidate.is_file():
            return candidate.resolve()

    default = repo_root / SOURCE_WORKFLOW_RELPATH
    if not default.parent.is_dir():
        default = repo_root / WORKFLOW_RELPATH
    return default.resolve()


def _display(path: Path, skill_root: Path, blueprint_root: Path | None = None) -> str:
    """Human readable path: relative to skill root, else repo root, else blueprint root."""
    resolved = path.resolve()
    bases = [skill_root, _repo_root_for(skill_root)]
    if blueprint_root is not None:
        bases.append(blueprint_root)
    for base in bases:
        try:
            return str(resolved.relative_to(base.resolve()))
        except ValueError:
            continue
    return str(resolved)


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


# --------------------------------------------------------------------------- #
# Reference extraction / resolution
# --------------------------------------------------------------------------- #


def _normalize_reference(reference: str) -> str:
    """Strip the skill-root placeholder and relative prefixes, keep the asset path."""
    normalized = reference.strip()
    for prefix in SKILL_DIR_PREFIXES:
        if normalized.startswith(prefix):
            normalized = normalized[len(prefix) :]
            break
    while normalized.startswith("./"):
        normalized = normalized[2:]
    while normalized.startswith("../"):
        normalized = normalized[3:]
    return normalized


def _reference_kind(normalized: str) -> str | None:
    """Classify a normalized reference; None => not a skill asset (project output)."""
    if normalized.startswith("references/blueprint/"):
        return "blueprint"
    if normalized.startswith("references/personas/"):
        return "persona"
    if normalized.startswith("schemas/"):
        return "schema"
    if normalized.startswith("scripts/"):
        return "script"
    if normalized.startswith("tools/workflow-kit/"):
        return "kit"
    if normalized.startswith("references/"):
        return "reference"
    if normalized.startswith("blueprint/"):
        return "legacy-blueprint"
    if normalized.startswith("tools/"):
        return "legacy-tool"
    return None


def _referenced_paths(text: str) -> set[str]:
    """Collect every skill-asset reference (raw form, placeholder prefix kept)."""
    references: set[str] = set()
    for token in _PATH_TOKEN_PATTERN.findall(text):
        candidate = token.rstrip(_TRAILING_NOISE)
        if not candidate.endswith(_ASSET_EXTENSIONS):
            continue
        if "/" not in candidate:
            continue
        if _reference_kind(_normalize_reference(candidate)) is None:
            continue
        references.add(candidate)
    return references


def _blueprint_fallback(blueprint_root: Path | None, normalized: str) -> Path | None:
    """Map a `references/blueprint/...` reference onto the real blueprint root."""
    if blueprint_root is None:
        return None
    if normalized == SKILL_BLUEPRINT_PREFIX.rstrip("/"):
        return blueprint_root
    if not normalized.startswith(SKILL_BLUEPRINT_PREFIX):
        return None
    rel = normalized[len(SKILL_BLUEPRINT_PREFIX) :]
    return blueprint_root / rel


def _resolve_reference(
    skill_root: Path,
    reference: str,
    blueprint_root: Path | None = None,
) -> Path:
    """Resolve a skill-relative asset reference.

    `references/blueprint/...` assets may live outside the skill package (source
    layout): the real blueprint root is used as fallback in that case.
    """
    normalized = _normalize_reference(reference)
    candidate = skill_root / normalized
    if candidate.exists():
        return candidate
    fallback = _blueprint_fallback(blueprint_root, normalized)
    if fallback is not None and fallback.exists():
        return fallback
    return candidate


def _check_referenced_paths(
    skill_root: Path,
    source: Path,
    text: str,
    label: str,
    references: set[str] | None = None,
    blueprint_root: Path | None = None,
) -> list[str]:
    """Every referenced skill asset must exist inside the skill package.

    Runtime-composed paths (``references/personas/${role}.md``) cannot be resolved
    to a single file; only their literal directory prefix is verified.
    """
    errors: list[str] = []
    for reference in sorted(_referenced_paths(text) if references is None else references):
        normalized = _normalize_reference(reference)
        if "${" in normalized:
            prefix = normalized[: normalized.index("${")]
            if prefix.endswith("/") and not _resolve_reference(
                skill_root, prefix, blueprint_root
            ).is_dir():
                errors.append(
                    f"[{label} 引用完整性] {_display(source, skill_root, blueprint_root)} "
                    f"引用了不存在的目录: {reference}"
                )
            continue
        if not _resolve_reference(skill_root, reference, blueprint_root).is_file():
            errors.append(
                f"[{label} 引用完整性] {_display(source, skill_root, blueprint_root)} "
                f"引用了不存在的文件: {reference}"
            )
    return errors


# --------------------------------------------------------------------------- #
# R1 — Domain purity
# --------------------------------------------------------------------------- #


def _iter_purity_targets(root: Path, blueprint_root: Path | None = None) -> list[Path]:
    """Return every file subject to the domain purity rules.

    Scope is the skill package only (never the target project's AGENTS.md/README):
      * SKILL.md
      * references/personas/**
      * schemas/**
      * scripts/**                     (minus the auditor and its test-suite)
      * tools/workflow-kit/**
      * <blueprint-root>/03-*/**       (minus 03C)

    The blueprint root is the *real* one (inside the skill after installation,
    <repo-root>/blueprint in the source layout), so relocating the blueprint
    never leaves a hole in the scan.
    """
    excluded_names = {
        "audit_workflow_design.py",
        "test_workflow_audit.py",
    }
    targets: list[Path] = []

    skill_md = root / "SKILL.md"
    if skill_md.is_file():
        targets.append(skill_md)

    scan_dirs: list[Path] = [
        root / PERSONAS_RELPATH,
        root / SCHEMAS_RELPATH,
        root / SCRIPTS_RELPATH,
        root / KIT_RELPATH,
    ]

    if blueprint_root is not None and blueprint_root.is_dir():
        for d in sorted(blueprint_root.glob("03*")):
            if d.is_dir():
                scan_dirs.append(d)

    for d in scan_dirs:
        if not d.exists():
            continue
        for p in sorted(d.rglob("*")):
            if not p.is_file():
                continue
            if "__pycache__" in p.parts:
                continue
            if p.name in excluded_names:
                continue
            if p.name.startswith("03C"):
                # 03C documents the forbidden patterns verbatim -> never scanned.
                continue
            targets.append(p)

    return targets


def check_r1_domain_purity(root: Path, blueprint_root: Path | None = None) -> list[str]:
    if blueprint_root is None:
        blueprint_root = _resolve_blueprint_root(root)
    errors: list[str] = []
    for p in _iter_purity_targets(root, blueprint_root):
        rel = _display(p, root, blueprint_root)
        text = _read_text(p)
        for idx, line in enumerate(text.splitlines(), 1):
            if FORBIDDEN_REQ_PATTERN.search(line):
                errors.append(f"[R1 概念纯洁性] {rel}:{idx} 发现禁用 REQ 概念残留: {line.strip()[:100]}")
            if FORBIDDEN_HUMAN_GATE_PATTERN.search(line):
                errors.append(f"[R1 全自动禁令] {rel}:{idx} 发现禁用人工确认/Escalation 流程: {line.strip()[:100]}")
    return errors


# --------------------------------------------------------------------------- #
# R2 — Runtime contract & build drift
# --------------------------------------------------------------------------- #


def check_r2_runtime_contract(
    root: Path,
    workflow: str | Path | None = None,
    run_build_check: bool = True,
) -> list[str]:
    errors: list[str] = []
    wf_path = _resolve_workflow(root, workflow)
    if not wf_path.is_file():
        return [f"[R2 运行时契约] 未找到工作流文件: {wf_path}"]

    rel = _display(wf_path, root)
    src = _read_text(wf_path)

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
        build_script = root / KIT_RELPATH / "build.py"
        if not build_script.is_file():
            errors.append("[R2 构建防漂移] 缺少 tools/workflow-kit/build.py，无法执行 --check")
        else:
            proc = subprocess.run(
                [sys.executable, str(build_script), "--check", "--output", str(wf_path)],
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


# --------------------------------------------------------------------------- #
# R3 — Persona integrity
# --------------------------------------------------------------------------- #


def _referenced_roles(src: str) -> set[str]:
    roles: set[str] = set()
    for role in re.findall(r'loadPersona\s*\(\s*["\']([a-z0-9-]+)["\']\s*\)', src):
        roles.add(role)
    # Dynamic target.agent roles from the ReworkTarget union type.
    for union_role in re.findall(
        r'["\'](scope-router|ooux-architect|flow-modeler|ux-designer|spec-integrator)["\']', src
    ):
        roles.add(union_role)
    # Direct persona file references (e.g. `${ZCODE_SKILL_DIR}/references/personas/<role>.md`).
    for ref in re.findall(r"references/personas/([A-Za-z0-9._-]+)\.md", src):
        roles.add(ref)
    return roles


def check_r3_persona_integrity(
    root: Path,
    workflow: str | Path | None = None,
    blueprint_root: Path | None = None,
) -> list[str]:
    if blueprint_root is None:
        blueprint_root = _resolve_blueprint_root(root)
    errors: list[str] = []
    wf_path = _resolve_workflow(root, workflow)
    if not wf_path.is_file():
        return [f"[R3 角色完整性] 未找到工作流文件，无法解析角色引用: {wf_path}"]

    personas_dir = root / PERSONAS_RELPATH
    src = _read_text(wf_path)
    referenced_roles = _referenced_roles(src)

    for role in sorted(referenced_roles):
        persona_file = personas_dir / f"{role}.md"
        if not persona_file.exists():
            errors.append(
                f"[R3 角色完整性] 工作流引用了角色 '{role}'，但缺少 "
                f"{_display(persona_file, root, blueprint_root)}"
            )
            continue
        content = _read_text(persona_file)
        if not content.startswith("---\n") or "\n---\n" not in content[4:]:
            errors.append(f"[R3 角色完整性] {_display(persona_file, root, blueprint_root)} 缺少合法的 YAML frontmatter")
        else:
            fm_end = content.index("\n---\n", 4)
            fm = content[4:fm_end]
            body = content[fm_end + 5 :].strip()
            if "name:" not in fm or "description:" not in fm:
                errors.append(
                    f"[R3 角色完整性] {_display(persona_file, root, blueprint_root)} frontmatter 缺少 name 或 description"
                )
            if len(body) < 40:
                errors.append(
                    f"[R3 角色完整性] {_display(persona_file, root, blueprint_root)} Persona 正文过短或为空"
                )
            errors.extend(
                _check_referenced_paths(
                    root, persona_file, body, "R3 Persona", blueprint_root=blueprint_root
                )
            )

    existing_personas = {p.stem for p in personas_dir.glob("*.md")} if personas_dir.is_dir() else set()
    orphans = sorted(existing_personas - referenced_roles)
    if orphans:
        errors.append(
            f"[R3 孤儿角色检测] references/personas/ 中存在未被任何工作流引用的孤儿角色: {orphans}"
        )

    return errors


# --------------------------------------------------------------------------- #
# R4 — Gate & schema referential integrity
# --------------------------------------------------------------------------- #


def _supported_gates(root: Path) -> set[str]:
    """从 scripts/validate_gates.py 的 argparse choices 派生真实门禁集合，避免双份清单漂移。"""
    validator = root / SCRIPTS_RELPATH / "validate_gates.py"
    if not validator.is_file():
        return set()
    try:
        tree = ast.parse(_read_text(validator))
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


def check_r4_gate_and_schema_integrity(
    root: Path,
    workflow: str | Path | None = None,
    blueprint_root: Path | None = None,
) -> list[str]:
    if blueprint_root is None:
        blueprint_root = _resolve_blueprint_root(root)
    errors: list[str] = []
    wf_path = _resolve_workflow(root, workflow)
    schemas_dir = root / SCHEMAS_RELPATH
    supported_gates = _supported_gates(root)
    if not supported_gates:
        errors.append("[R4 门禁引用] 无法从 scripts/validate_gates.py 解析 --gate choices")

    # Validate all schemas are valid JSON.
    if schemas_dir.is_dir():
        for sp in sorted(schemas_dir.glob("*.json")):
            try:
                json.loads(_read_text(sp))
            except json.JSONDecodeError as exc:
                errors.append(f"[R4 Schema 合法性] {sp.relative_to(root)} JSON 语法错误: {exc}")

    if not wf_path.is_file():
        return errors + [f"[R4 工作流引用] 未找到工作流文件: {wf_path}"]

    rel = _display(wf_path, root)
    src = _read_text(wf_path)

    for gate in re.findall(r'(?:buildGateArgs|runGateWithRepair)\s*\(\s*["\']([^"\']+)["\']', src):
        if gate not in supported_gates:
            errors.append(f"[R4 门禁引用] {rel} 引用了未在 validate_gates.py 定义的门禁 '{gate}'")

    references = _referenced_paths(src)
    schema_refs = {
        ref for ref in references if _reference_kind(_normalize_reference(ref)) == "schema"
    }
    for schema_ref in sorted(schema_refs):
        if "${" in _normalize_reference(schema_ref):
            # Runtime-composed schema path -> only the literal prefix is checkable.
            continue
        if not _resolve_reference(root, schema_ref, blueprint_root).is_file():
            errors.append(f"[R4 Schema 引用] {rel} 引用了不存在的 Schema 文件 '{schema_ref}'")

    # Non-schema asset references (blueprint / script / kit / persona) must resolve too.
    other_refs = references - schema_refs
    if other_refs:
        errors.extend(
            _check_referenced_paths(
                root, wf_path, src, "R4 工作流", references=other_refs, blueprint_root=blueprint_root
            )
        )

    return errors


# --------------------------------------------------------------------------- #
# R5 — Blueprint topology sync
# --------------------------------------------------------------------------- #


def _find_blueprint_03a(blueprint_root: Path | None) -> Path | None:
    """Locate <blueprint-root>/03*/03A*.md (blueprint root may live outside the skill)."""
    if blueprint_root is None or not blueprint_root.is_dir():
        return None
    for d in sorted(blueprint_root.glob("03*")):
        if not d.is_dir():
            continue
        for f in sorted(d.glob("03A*.md")):
            return f
    return None


def check_r5_blueprint_sync(
    root: Path,
    workflow: str | Path | None = None,
    blueprint_root: Path | None = None,
) -> list[str]:
    if blueprint_root is None:
        blueprint_root = _resolve_blueprint_root(root)
    errors: list[str] = []
    bp_03a = _find_blueprint_03a(blueprint_root)
    if bp_03a is None:
        shown = _display(blueprint_root, root, blueprint_root) if blueprint_root else "blueprint"
        return [f"[R5 蓝图同步] 缺少蓝图 03A 规范文档: {shown}/03*/03A*.md"]

    bp_text = _read_text(bp_03a)
    wf_path = _resolve_workflow(root, workflow)
    if not wf_path.is_file():
        return errors + [f"[R5 蓝图同步] 未找到工作流文件: {wf_path}"]

    src = _read_text(wf_path)
    for phase_name in re.findall(r'phase\s*\(\s*["\']([^"\']+)["\']\s*\)', src):
        if phase_name not in bp_text:
            errors.append(
                f"[R5 蓝图同步] {wf_path.name} 中的阶段 '{phase_name}' 未在 "
                f"{_display(bp_03a, root, blueprint_root)} 的 phase 注册表中精确记录"
            )
    return errors


# --------------------------------------------------------------------------- #
# Entry points
# --------------------------------------------------------------------------- #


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
    errors.extend(
        check_r3_persona_integrity(root, workflow=workflow, blueprint_root=blueprint_root)
    )
    errors.extend(
        check_r4_gate_and_schema_integrity(
            root, workflow=workflow, blueprint_root=blueprint_root
        )
    )
    errors.extend(check_r5_blueprint_sync(root, workflow=workflow, blueprint_root=blueprint_root))
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Static linter & architecture auditor for ZCode workflow design.")
    parser.add_argument(
        "--root",
        default=str(SKILL_ROOT),
        help="admin-spec skill 根目录（默认：脚本所在 skill 包根）",
    )
    parser.add_argument(
        "--workflow",
        default=None,
        help="待审计的 .dwf.ts 工作流路径（默认依次探测：<skill-root>/.zcode/workflows/%s、"
        "<repo-root>/workflows/%s、<repo-root>/.zcode/workflows/%s）"
        % (WORKFLOW_FILENAME, WORKFLOW_FILENAME, WORKFLOW_FILENAME),
    )
    parser.add_argument(
        "--blueprint",
        default=None,
        help="蓝图根目录（默认：<skill-root>/references/blueprint，不存在时回退到 <repo-root>/blueprint）",
    )
    parser.add_argument("--skip-build-check", action="store_true", help="跳过 build.py --check")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    wf_path = _resolve_workflow(root, args.workflow)
    blueprint_root = _resolve_blueprint_root(root, args.blueprint)
    errors = run_all_audits(
        root,
        workflow=wf_path,
        run_build_check=not args.skip_build_check,
        blueprint=blueprint_root,
    )
    if errors:
        print(f"WORKFLOW DESIGN AUDIT FAILED ({len(errors)} issues):")
        for e in errors:
            print(f"  - {e}")
        return 1

    print(
        f"WORKFLOW DESIGN AUDIT PASSED (R1~R5 all green): "
        f"root={root} workflow={wf_path} blueprint={blueprint_root}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
