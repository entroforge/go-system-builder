#!/usr/bin/env python3
"""Static auditor for the ui-design-system skill and generated workflow.

Supported layouts:

    Source layout:
        <module>/skills/ui-design-system/**                 <- audited skill assets
        <module>/workflows/ui-design-system.dwf.ts           <- generated workflow
        <module>/blueprint/**                               <- authoritative methodology

    Installed layout:
        <target>/.agents/skills/ui-design-system/**          <- audited skill assets
        <target>/.agents/skills/ui-design-system/references/blueprint/**
        <target>/.zcode/workflows/ui-design-system.dwf.ts    <- generated workflow

Rules:
    R1  UI concept purity and the three-point native Escalation whitelist.
    R2  ZCode runtime contract, report shape and build drift.
    R3  Persona integrity and explicit shared-rule injection.
    R4  Gate, schema, script, persona and blueprint referential integrity.
    R5  Blueprint phase registry synchronization.
    R6  Dependency boundary: skill-local scripts only, including asset_board.py.
    R7  Safety invariants: three Escalations, bounded rework, read-only roles,
        no git push/merge/PR, and target-project artifact path boundaries.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_FILENAME = "ui-design-system.dwf.ts"
WORKFLOW_RELPATH = Path(".zcode") / "workflows" / WORKFLOW_FILENAME
SOURCE_WORKFLOW_RELPATH = Path("workflows") / WORKFLOW_FILENAME

PERSONAS_RELPATH = Path("references") / "personas"
AGENTS_MD_RELPATH = Path("references") / "agents-md.md"
BLUEPRINT_RELPATH = Path("references") / "blueprint"
REPO_BLUEPRINT_RELPATH = Path("blueprint")
SCHEMAS_RELPATH = Path("schemas")
SCRIPTS_RELPATH = Path("scripts")
KIT_RELPATH = Path("tools") / "workflow-kit"
BLUEPRINT_05_NAME = "05-ZCode动态工作流与门禁规范.md"

EXPECTED_ROLES: tuple[str, ...] = (
    "design-constitution-strategist",
    "token-architect",
    "ui-system-architect",
    "component-builder",
    "test-builder",
    "blind-design-reviewer",
    "confirmer",
    "adoption-verifier",
    "ui-librarian",
)
READ_ONLY_ROLES: tuple[str, ...] = ("blind-design-reviewer", "confirmer", "adoption-verifier")

SUPPORTED_GATES: frozenset[str] = frozenset({"0", "1", "2", "2-diff", "3", "4", "5"})
ALLOWED_ESCALATION_MARKERS: frozenset[str] = frozenset(
    {
        "ESC0-CONSTITUTION-DUAL-PROPOSAL",
        "ESC2-STYLE-SHOWCASE-CONFIRMATION",
        "ESCI0-BREAKING-CHANGE-APPROVAL",
    }
)
ALLOWED_COMMANDS: frozenset[str] = frozenset({"python3", "pnpm", "npx", "git"})

FORBIDDEN_LEGACY_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bREQ\b", "REQ 概念"),
    (r"reqId|req_id", "需求标识符"),
    (r"issueId|issue_id", "Issue 标识符"),
    (r"storyPoint|story_point", "故事点"),
    (r"sprintBacklog|sprint_velocity", "迭代度量"),
    (r"敏捷迭代|敏捷看板", "敏捷流程术语"),
    (r"需求编号|工单编号", "业务单据编号"),
)
FORBIDDEN_UI_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"data-surface", "已改名的 data-intensity 旧写法"),
    (r"semantic\.surface\.tokens", "已改名的 semantic.intensity.tokens 旧写法"),
    (r"surfaceIntensity|surface-intensity", "表达强度误用 surface 命名"),
    (r"modeIntensity|mode-intensity", "表达强度误用 mode 命名"),
)
FORBIDDEN_APPROVAL_SUBSTITUTES: tuple[tuple[str, str], ...] = (
    (r"\bhole\s*(?:<[^>]*>)?\s*\(", "hole() 代替人工审批"),
    (r"\bResolveWorkflowQuestion\b", "外部问题通道代替人工审批"),
    (r"\brequireQuestionsClosed\b|\brequire-questions-closed\b", "外部问题通道代替人工审批"),
)
FORBIDDEN_GIT_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bgit\s+(?:push|merge|rebase|reset|clean)\b", "自动 Git 写操作"),
    (r"\b(?:gh|glab)\s+(?:pr|mr)\b", "自动 PR/MR 操作"),
)

_PATH_EXTENSIONS = (".py", ".json", ".md", ".ts", ".css", ".html", ".vue")
_PATH_PREFIXES = (
    "{skillRoot}/",
    "references/",
    "schemas/",
    "scripts/",
    "tools/workflow-kit/",
    "blueprint/",
    "ui-system/",
)
_ESC_MARKER = re.compile(r"\bESC[A-Z0-9]*-[A-Z][A-Z0-9-]*\b")
_PHASE_TOKEN = re.compile(r"\b(?:Phase\s+(?:\d+|I0)|Preflight)\b")
_REGISTRY_HEADING = re.compile(
    r"^#{2,6}\s*.*(?:phase\s*注册表|阶段注册表|Phase\s+Registry).*$",
    re.IGNORECASE | re.MULTILINE,
)

warnings: list[str] = []


# --------------------------------------------------------------------------- #
# Layout and text helpers
# --------------------------------------------------------------------------- #


def _coerce_skill_root(root: Path) -> Path:
    candidate = root / "skills" / "ui-design-system"
    return candidate if candidate.is_dir() else root


def _repo_root_for(skill_root: Path) -> Path:
    resolved = skill_root.resolve()
    parents = resolved.parents
    if len(parents) >= 2 and parents[0].name == "skills":
        if parents[1].name in {".agents", ".zcode"}:
            return parents[2] if len(parents) >= 3 else resolved
        return parents[1]
    return resolved.parent


def _resolve_blueprint_root(skill_root: Path, blueprint: str | Path | None = None) -> Path:
    if blueprint:
        candidate = Path(blueprint).expanduser()
        return (candidate if candidate.is_absolute() else Path.cwd() / candidate).resolve()
    in_skill = skill_root / BLUEPRINT_RELPATH
    if in_skill.is_dir():
        return in_skill.resolve()
    return (_repo_root_for(skill_root) / REPO_BLUEPRINT_RELPATH).resolve()


def _resolve_workflow(skill_root: Path, workflow: str | Path | None = None) -> Path:
    if workflow:
        candidate = Path(workflow).expanduser()
        return (candidate if candidate.is_absolute() else Path.cwd() / candidate).resolve()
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
    resolved = path.resolve()
    for base in (skill_root, _repo_root_for(skill_root), blueprint_root):
        if base is None:
            continue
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


def scan_literals(text: str) -> list[str]:
    """Return string/template literals with comments excluded."""
    values: list[str] = []
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char == "/" and index + 1 < length and text[index + 1] == "/":
            while index < length and text[index] != "\n":
                index += 1
            continue
        if char == "/" and index + 1 < length and text[index + 1] == "*":
            index += 2
            while index + 1 < length and not (text[index] == "*" and text[index + 1] == "/"):
                index += 1
            index += 2
            continue
        if char in "\"'`":
            quote = char
            index += 1
            buf: list[str] = []
            while index < length:
                if text[index] == "\\":
                    buf.append(text[index : index + 2])
                    index += 2
                    continue
                if text[index] == quote:
                    index += 1
                    break
                buf.append(text[index])
                index += 1
            values.append("".join(buf))
            continue
        index += 1
    return values


def mask_non_code(text: str) -> str:
    """Blank comments and string contents while preserving offsets."""
    out = list(text)
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char == "/" and index + 1 < length and text[index + 1] == "/":
            while index < length and text[index] != "\n":
                out[index] = " "
                index += 1
            continue
        if char == "/" and index + 1 < length and text[index + 1] == "*":
            index += 2
            while index + 1 < length and not (text[index] == "*" and text[index + 1] == "/"):
                if text[index] != "\n":
                    out[index] = " "
                index += 1
            index += 2
            continue
        if char in "\"'`":
            quote = char
            index += 1
            while index < length:
                if text[index] == "\\":
                    out[index] = " "
                    if index + 1 < length:
                        out[index + 1] = " "
                    index += 2
                    continue
                if text[index] == quote:
                    index += 1
                    break
                if text[index] != "\n":
                    out[index] = " "
                index += 1
            continue
        index += 1
    return "".join(out)


def _excluded_ranges(masked: str) -> list[tuple[int, int]]:
    ranges: list[tuple[int, int]] = []
    pattern = re.compile(r"(?:=>|\b(?:async\s+)?function\s+\w+\s*\([^)]*\)\s*(?::[^{}]+)?)\s*\{")
    for match in pattern.finditer(masked):
        start = match.end() - 1
        depth = 0
        index = start
        while index < len(masked):
            if masked[index] == "{":
                depth += 1
            elif masked[index] == "}":
                depth -= 1
                if depth == 0:
                    break
            index += 1
        ranges.append((start, index))
    return ranges


def workflow_level_returns(text: str) -> list[str]:
    masked = mask_non_code(text)
    excluded = _excluded_ranges(masked)
    statements: list[str] = []
    for match in re.finditer(r"\breturn\b", masked):
        position = match.start()
        if any(start <= position <= end for start, end in excluded):
            continue
        statements.append(text[position + len("return") : position + len("return") + 60].strip())
    return statements


def body_section(workflow_src: str) -> str:
    marker = "// --- END INLINED CORE ---"
    return workflow_src.split(marker, 1)[1] if marker in workflow_src else workflow_src


def is_path_like(token: str) -> bool:
    if not token or any(char.isspace() for char in token) or "/" not in token:
        return False
    return token.endswith(_PATH_EXTENSIONS) or any(token.startswith(prefix) for prefix in _PATH_PREFIXES)


def normalize_path_token(token: str) -> str:
    normalized = token
    for placeholder in (
        "${options.skillRoot}",
        "${skillRoot}",
        "${ZCODE_SKILL_DIR}",
        "${SKILL_DIR}",
        "${root}",
    ):
        normalized = normalized.replace(placeholder, "{skillRoot}")
    return normalized


def _normalize_reference(reference: str) -> str:
    normalized = reference.strip()
    if normalized.startswith("{skillRoot}/"):
        normalized = normalized[len("{skillRoot}/") :]
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized


def _reference_kind(normalized: str) -> str | None:
    for prefix, kind in (
        ("references/blueprint/", "blueprint"),
        ("references/personas/", "persona"),
        ("schemas/", "schema"),
        ("scripts/", "script"),
        ("tools/workflow-kit/", "kit"),
        ("references/", "reference"),
        ("blueprint/", "legacy-blueprint"),
        ("tools/", "legacy-tool"),
    ):
        if normalized.startswith(prefix):
            return kind
    return None


def _referenced_paths(text: str) -> set[str]:
    references: set[str] = set()
    for token in scan_literals(text):
        if not is_path_like(token):
            continue
        if _reference_kind(_normalize_reference(normalize_path_token(token))) is not None:
            references.add(token)
    return references


def _resolve_reference(skill_root: Path, reference: str, blueprint_root: Path | None) -> Path:
    normalized = _normalize_reference(normalize_path_token(reference))
    candidate = skill_root / normalized
    if candidate.exists():
        return candidate
    if normalized.startswith("references/blueprint/") and blueprint_root is not None:
        fallback = blueprint_root / normalized[len("references/blueprint/") :]
        if fallback.exists():
            return fallback
    return candidate


def _check_referenced_paths(
    skill_root: Path,
    source: Path,
    text: str,
    label: str,
    blueprint_root: Path | None,
) -> list[str]:
    errors: list[str] = []
    for reference in sorted(_referenced_paths(text)):
        normalized = _normalize_reference(normalize_path_token(reference))
        if "${" in normalized:
            prefix = normalized[: normalized.index("${")]
            if prefix.endswith("/") and not _resolve_reference(skill_root, prefix, blueprint_root).is_dir():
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


def argparse_options(script_path: Path) -> set[str]:
    if not script_path.is_file():
        return set()
    try:
        tree = ast.parse(_read_text(script_path))
    except SyntaxError:
        return set()
    options: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr != "add_argument":
            continue
        for arg in node.args:
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value.startswith("--"):
                options.add(arg.value)
    return options


def argparse_choices(script_path: Path, option: str) -> set[str]:
    if not script_path.is_file():
        return set()
    try:
        tree = ast.parse(_read_text(script_path))
    except SyntaxError:
        return set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        if not isinstance(node.args[0], ast.Constant) or node.args[0].value != option:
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


def builder_flags(core_src: str, function_name: str) -> list[str]:
    start = core_src.find(f"function {function_name}")
    if start == -1:
        return []
    end = core_src.find("\nexport function ", start + 1)
    if end == -1:
        end = len(core_src)
    return re.findall(r'"(--[a-z0-9-]+)"', core_src[start:end])


def blueprint_report_shape(blueprint_root: Path) -> list[str]:
    candidates = [blueprint_root / BLUEPRINT_05_NAME, *sorted(blueprint_root.glob("05-*.md"))]
    blueprint = next((path for path in candidates if path.is_file()), None)
    if blueprint is None:
        return []
    match = re.search(r"```ts\s*\nreturn \{(.*?)\n\};", _read_text(blueprint), re.DOTALL)
    if not match:
        return []
    fields: list[str] = []
    for line in match.group(1).split("\n"):
        field = re.match(r"^  ([a-z_]+):", line)
        if field:
            fields.append(field.group(1))
    return fields


def phase_tokens(text: str) -> set[str]:
    return {re.sub(r"\s+", " ", token).strip() for token in _PHASE_TOKEN.findall(text)}


# --------------------------------------------------------------------------- #
# R1 - UI purity and Escalation whitelist
# --------------------------------------------------------------------------- #


def check_r1_ui_purity(skill_root: Path, workflow_src: str) -> list[str]:
    errors: list[str] = []
    targets: list[Path] = [skill_root / "SKILL.md", skill_root / AGENTS_MD_RELPATH]
    for directory in (
        skill_root / PERSONAS_RELPATH,
        skill_root / SCHEMAS_RELPATH,
        skill_root / SCRIPTS_RELPATH,
        skill_root / KIT_RELPATH,
    ):
        if directory.is_dir():
            targets.extend(path for path in directory.rglob("*") if path.is_file())

    for path in sorted(set(targets)):
        if "__pycache__" in path.parts or path.name == "audit_workflow_design.py":
            continue
        rel = _display(path, skill_root)
        legacy_scope = not path.is_relative_to(skill_root / SCRIPTS_RELPATH)
        for index, line in enumerate(_read_text(path).splitlines(), 1):
            if legacy_scope:
                for pattern, label in FORBIDDEN_LEGACY_PATTERNS:
                    if re.search(pattern, line, re.IGNORECASE):
                        errors.append(
                            f"[R1 概念纯洁性] {rel}:{index} 发现业务研发管线残留（{label}）: {line.strip()[:100]}"
                        )
            for pattern, label in FORBIDDEN_UI_PATTERNS:
                if re.search(pattern, line):
                    errors.append(
                        f"[R1 概念纯洁性] {rel}:{index} 发现 UI 词义冲突（{label}）: {line.strip()[:100]}"
                    )

    markers = set(_ESC_MARKER.findall(workflow_src))
    unknown = sorted(markers - ALLOWED_ESCALATION_MARKERS)
    missing = sorted(ALLOWED_ESCALATION_MARKERS - markers)
    if unknown:
        errors.append(f"[R1 Escalation 白名单] 工作流出现白名单之外的人工拍板点: {unknown}")
    if missing:
        errors.append(f"[R1 Escalation 白名单] 工作流缺少必须的人工拍板点: {missing}")
    for pattern, label in FORBIDDEN_APPROVAL_SUBSTITUTES:
        if re.search(pattern, mask_non_code(workflow_src)):
            errors.append(f"[R1 Escalation 白名单] 工作流使用了被禁的审批替代手段（{label}）")

    personas_dir = skill_root / PERSONAS_RELPATH
    if personas_dir.is_dir():
        for path in sorted(personas_dir.glob("*.md")):
            text = _read_text(path)
            if "escalation" not in text.lower():
                continue
            persona_markers = set(_ESC_MARKER.findall(text))
            illegal = sorted(persona_markers - ALLOWED_ESCALATION_MARKERS)
            if illegal:
                errors.append(
                    f"[R1 Escalation 白名单] {_display(path, skill_root)} 提到非法人工拍板点: {illegal}"
                )
            if not persona_markers:
                errors.append(
                    f"[R1 Escalation 白名单] {_display(path, skill_root)} 提到人工拍板但未绑定任何白名单拍板点"
                )
    return errors


# --------------------------------------------------------------------------- #
# R2 - Runtime contract and build drift
# --------------------------------------------------------------------------- #


def check_r2_runtime_contract(
    skill_root: Path,
    workflow_path: Path,
    workflow_src: str,
    blueprint_root: Path,
    run_build_check: bool,
) -> list[str]:
    errors: list[str] = []
    rel = _display(workflow_path, skill_root, blueprint_root)
    if not workflow_src.startswith("/* zcode-workflow"):
        errors.append(f"[R2 运行时契约] {rel} 必须以 `/* zcode-workflow` Frontmatter 开头")
    else:
        header_end = workflow_src.find("*/")
        header = workflow_src[:header_end] if header_end != -1 else ""
        for required in ("description:", "whenToUse:", "args:"):
            if required not in header:
                errors.append(f"[R2 运行时契约] {rel} Frontmatter 缺少必填字段 `{required}`")
        for arg_name in ("mode", "tier", "requestPath", "targetDir", "components", "skillRoot", "baselineRef"):
            if f"{arg_name}:" not in header:
                errors.append(f"[R2 运行时契约] {rel} Frontmatter 缺少参数 `{arg_name}`")
        if "uiSystemRoot" in header:
            errors.append(f"[R2 运行时契约] {rel} 仍使用旧参数名 `uiSystemRoot`")
        if ".agents/skills/ui-design-system" not in header:
            errors.append(f"[R2 运行时契约] {rel} 的 skillRoot 默认值必须是 .agents/skills/ui-design-system")
        if "required: true" not in header:
            errors.append(f"[R2 运行时契约] {rel} 必须把 requestPath 声明为必填参数")

    if re.search(r"^(import|export)\s+", workflow_src, flags=re.MULTILINE):
        errors.append(f"[R2 运行时契约] {rel} 包含 ZCode 不支持的顶层 import/export 语句")
    if re.search(r"\bawait\s+report\s*\(", workflow_src):
        errors.append(f"[R2 运行时契约] {rel} 误用了 `await report(...)`（report 为同步调用）")
    if re.search(r"\bnew\s+Date\s*\(|\bDate\.now\s*\(|\bMath\.random\s*\(", workflow_src):
        errors.append(f"[R2 运行时契约] {rel} 包含非确定性 API（new Date/Date.now/Math.random）")
    if "joinPath(targetDir, requestPath)" not in workflow_src:
        errors.append(f"[R2 运行时契约] {rel} 必须按目标项目根解析 requestPath")

    register_pos = workflow_src.find("buildAssetBoardArgs(")
    gate5_pos = workflow_src.find('runGate("5")')
    if register_pos == -1 or gate5_pos == -1 or register_pos > gate5_pos:
        errors.append(f"[R2 运行时契约] {rel} 必须先登记 ASSETS 两行，再执行 Gate 5")

    for match in re.finditer(r"artifact\.file\s*\(([^)]+)\)", workflow_src, flags=re.DOTALL):
        if match.group(1).count(",") < 2:
            errors.append(f"[R2 运行时契约] {rel} 中 artifact.file(...) 必须使用三参数签名")
    primary_count = len(re.findall(r"primary\s*:\s*true", workflow_src))
    if primary_count != 1:
        errors.append(f"[R2 运行时契约] {rel} 必须且只能声明一个 `primary: true` 产物（当前 {primary_count} 个）")

    body = body_section(workflow_src)
    workflow_returns = workflow_level_returns(body)
    for snippet in workflow_returns:
        if not snippet.startswith(("buildWorkflowReport(", "buildReport(")):
            errors.append(
                f"[R2 运行时契约] {rel} 的工作流返回必须由 buildWorkflowReport(...) 构造: {snippet.strip()[:60]}"
            )
    if not workflow_returns:
        errors.append(f"[R2 运行时契约] {rel} 未找到工作流返回语句")
    if "function buildReport(" in body and "buildWorkflowReport(" not in body:
        errors.append(f"[R2 运行时契约] {rel} 的 buildReport 工厂必须返回 buildWorkflowReport(...)")

    shape = blueprint_report_shape(blueprint_root)
    core_src = _read_text(skill_root / KIT_RELPATH / "core.ts")
    if shape:
        start = core_src.find("export function buildWorkflowReport(")
        end = core_src.find("\n}", start)
        builder = core_src[start : end if end != -1 else len(core_src)]
        for field in shape:
            if not re.search(rf"\b{re.escape(field)}\s*:", builder):
                errors.append(
                    f"[R2 运行时契约] {rel} 的返回对象缺少 blueprint/05 §3.2 要求的字段 `{field}`"
                )

    if run_build_check:
        build_script = skill_root / KIT_RELPATH / "build.py"
        if not build_script.is_file():
            errors.append("[R2 构建防漂移] 缺少 tools/workflow-kit/build.py，无法执行 --check")
        else:
            proc = subprocess.run(
                [sys.executable, "-S", "-B", str(build_script), "--check", "--output", str(workflow_path)],
                cwd=str(_repo_root_for(skill_root)),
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
# R3 - Persona integrity
# --------------------------------------------------------------------------- #


def check_r3_persona_integrity(
    skill_root: Path,
    workflow_src: str,
    blueprint_root: Path,
) -> list[str]:
    errors: list[str] = []
    personas_dir = skill_root / PERSONAS_RELPATH
    if not personas_dir.is_dir():
        return [f"[R3 角色完整性] 缺少角色目录 {_display(personas_dir, skill_root)}"]

    referenced = set(re.findall(r'loadPersona\s*\(\s*"([a-z0-9-]+)"\s*\)', workflow_src))
    existing = {path.stem for path in personas_dir.glob("*.md")}
    if len(existing) != len(EXPECTED_ROLES):
        errors.append(f"[R3 角色完整性] 角色总数必须恒为 {len(EXPECTED_ROLES)}，当前为 {len(existing)}")
    for role in sorted(referenced - existing):
        errors.append(f"[R3 角色完整性] 工作流引用了角色 '{role}'，但缺少 references/personas/{role}.md")
    for role in sorted(set(EXPECTED_ROLES) - referenced):
        errors.append(f"[R3 孤儿角色检测] 角色 '{role}' 未被工作流引用")

    for path in sorted(personas_dir.glob("*.md")):
        rel = _display(path, skill_root, blueprint_root)
        content = _read_text(path)
        if not content.startswith("---\n") or "\n---\n" not in content[4:]:
            errors.append(f"[R3 角色完整性] {rel} 缺少合法的 YAML frontmatter")
            continue
        fm_end = content.index("\n---\n", 4)
        frontmatter = content[4:fm_end]
        body = content[fm_end + 5 :].strip()
        if "name:" not in frontmatter or "description:" not in frontmatter:
            errors.append(f"[R3 角色完整性] {rel} frontmatter 缺少 name 或 description")
        if not re.search(r"^injectAgentsMd:\s*false\s*$", frontmatter, flags=re.MULTILINE):
            errors.append(f"[R3 角色完整性] {rel} 必须设置 injectAgentsMd: false")
        declared = re.search(r"^name:\s*(\S+)\s*$", frontmatter, flags=re.MULTILINE)
        if declared and declared.group(1) != path.stem:
            errors.append(f"[R3 角色完整性] {rel} frontmatter name 与文件名不一致")
        if len(body) < 200:
            errors.append(f"[R3 角色完整性] {rel} Persona 正文过短或为空")
        for heading in ("# 角色定位", "## 禁止事项", "## 完成判据"):
            if heading not in body:
                errors.append(f"[R3 角色完整性] {rel} Persona 正文缺少必需章节 `{heading}`")
        errors.extend(_check_referenced_paths(skill_root, path, body, "R3 Persona", blueprint_root))

    agents_md = skill_root / AGENTS_MD_RELPATH
    agents_text = _read_text(agents_md)
    if len(agents_text.strip()) < 200:
        errors.append("[R3 公共铁律] references/agents-md.md 缺失或正文过短")
    if "agentsMdPath(skillRoot)" not in workflow_src or "stripFrontmatter(commonRules)" not in workflow_src:
        errors.append("[R3 公共铁律] 工作流必须显式读取 references/agents-md.md 并拼接注入每个角色")
    return errors


# --------------------------------------------------------------------------- #
# R4 - Gate, schema and path referential integrity
# --------------------------------------------------------------------------- #


def check_r4_gate_and_path_integrity(
    skill_root: Path,
    workflow_path: Path,
    workflow_src: str,
    blueprint_root: Path,
) -> list[str]:
    errors: list[str] = []
    rel = _display(workflow_path, skill_root, blueprint_root)
    validator = skill_root / SCRIPTS_RELPATH / "validate_ui_gates.py"
    compiler = skill_root / SCRIPTS_RELPATH / "token_compiler.py"
    supported_gates = argparse_choices(validator, "--gate") or set(SUPPORTED_GATES)

    for gate in re.findall(r'(?:runGate|runGateWithRepair|buildGateArgs)\s*\(\s*"([^"]+)"', workflow_src):
        if gate not in supported_gates:
            errors.append(f"[R4 门禁引用] {rel} 引用了未定义的门禁 '{gate}'")

    core_src = _read_text(skill_root / KIT_RELPATH / "core.ts")
    validator_options = argparse_options(validator)
    compiler_options = argparse_options(compiler)
    if validator_options:
        for flag in builder_flags(core_src, "buildGateArgs"):
            if flag not in validator_options:
                errors.append(f"[R4 命令行契约] buildGateArgs 传递了 validate_ui_gates.py 不支持的选项 '{flag}'")
    if compiler_options:
        for flag in builder_flags(core_src, "buildTokenCompilerArgs"):
            if flag not in compiler_options:
                errors.append(f"[R4 命令行契约] buildTokenCompilerArgs 传递了 token_compiler.py 不支持的选项 '{flag}'")
    tier_choices = argparse_choices(validator, "--tier")
    if tier_choices and not {"mvb", "standard", "scale"}.issubset(tier_choices):
        errors.append("[R4 命令行契约] validate_ui_gates.py 的 --tier 取值与工作流不一致")
    mode_choices = argparse_choices(validator, "--mode")
    if mode_choices and not {"bootstrap", "iterate"}.issubset(mode_choices):
        errors.append("[R4 命令行契约] validate_ui_gates.py 的 --mode 取值与工作流不一致")

    errors.extend(_check_referenced_paths(skill_root, workflow_path, workflow_src, "R4 工作流", blueprint_root))

    for name in sorted(set(re.findall(r'blueprint\s*\(\s*"([^"]+)"\s*\)', workflow_src))):
        if not (blueprint_root / name).is_file():
            errors.append(f"[R4 路径引用] {rel} 引用了不存在的蓝图文件: references/blueprint/{name}")

    for token in scan_literals(workflow_src):
        if "${" in token or not token.startswith("ui-system/"):
            continue
        inside = token.startswith("ui-system/spec/") or token.startswith("ui-system/components/")
        inside = inside or token in {"ui-system/spec", "ui-system/components"}
        if not inside:
            errors.append(f"[R4 资产路径] {rel} 使用了规范目录之外的资产路径: {token}")
        if token.startswith("ui-system/components/tokens/") or token.startswith("ui-system/components/dist/"):
            errors.append(f"[R4 资产路径] {rel} 在组件库目录保留了 Token 第二副本: {token}")

    board_refs = [
        _normalize_reference(normalize_path_token(token))
        for token in scan_literals(workflow_src)
        if token.endswith("asset_board.py")
    ]
    if not board_refs:
        errors.append(f"[R4 资产看板] {rel} 未引用资产看板工具")
    for ref in board_refs:
        if ref != "scripts/asset_board.py":
            errors.append(f"[R4 资产看板] {rel} 必须使用 skill 自包含 scripts/asset_board.py，实际为 '{ref}'")

    schemas_dir = skill_root / SCHEMAS_RELPATH
    if schemas_dir.is_dir():
        for schema in sorted(schemas_dir.glob("*.json")):
            try:
                json.loads(_read_text(schema))
            except json.JSONDecodeError as exc:
                errors.append(f"[R4 Schema 合法性] {_display(schema, skill_root)} JSON 语法错误: {exc}")

    review_schema = schemas_dir / "review-report.schema.json"
    if review_schema.is_file():
        try:
            schema = json.loads(_read_text(review_schema))
        except json.JSONDecodeError:
            schema = {}
        allowed = set(schema.get("properties", {}).get("evidence_level", {}).get("enum", []))
        if allowed:
            match = re.search(r"export type EvidenceLevel\s*=\s*([^;]+);", core_src)
            declared = set(re.findall(r'"([^"]+)"', match.group(1))) if match else set()
            illegal = sorted(declared - allowed)
            if illegal:
                errors.append(f"[R4 Schema 约束] EvidenceLevel 取值 {illegal} 不在 review-report Schema 枚举内")
        phase_enum = set(
            schema.get("properties", {})
            .get("blind_context", {})
            .get("properties", {})
            .get("phase", {})
            .get("enum", [])
        )
        if phase_enum:
            used_phases = set(re.findall(r'phase 填 "([a-z_]+)"', workflow_src))
            illegal_phases = sorted(used_phases - phase_enum)
            if illegal_phases:
                errors.append(f"[R4 Schema 约束] 工作流使用了不在 blind_context.phase 枚举内的阶段: {illegal_phases}")
            missing_phases = sorted({"first_take", "adoption", "fresh_final"} - used_phases)
            if missing_phases:
                errors.append(f"[R4 Schema 约束] 工作流未产出 Gate 4 要求的盲审阶段报告: {missing_phases}")
    return errors


# --------------------------------------------------------------------------- #
# R5 - Blueprint phase registry sync
# --------------------------------------------------------------------------- #


def check_r5_phase_registry_sync(
    skill_root: Path,
    workflow_src: str,
    blueprint_root: Path,
) -> list[str]:
    errors: list[str] = []
    candidates = [blueprint_root / BLUEPRINT_05_NAME, *sorted(blueprint_root.glob("05-*.md"))]
    blueprint_file = next((path for path in candidates if path.is_file()), None)
    if blueprint_file is None:
        return [f"[R5 蓝图同步] 缺少蓝图 05（{_display(blueprint_root, skill_root)}/05-*.md）"]
    blueprint_text = _read_text(blueprint_file)
    if not blueprint_text:
        return [f"[R5 蓝图同步] 无法读取蓝图 05: {_display(blueprint_file, skill_root, blueprint_root)}"]

    heading = _REGISTRY_HEADING.search(blueprint_text)
    if heading:
        section = blueprint_text[heading.start() :]
        next_heading = re.search(r"^#{1,6}\s", section[3:], flags=re.MULTILINE)
        if next_heading:
            section = section[: next_heading.start() + 3]
        registry_tokens = phase_tokens(section)
        if not registry_tokens:
            warnings.append("[R5 蓝图同步] 蓝图 05 的 phase 注册表章节为空或未列出阶段")
    else:
        registry_tokens = phase_tokens(blueprint_text)
        warnings.append("[R5 蓝图同步] 蓝图 05 尚未提供 phase 注册表章节，退化为全文 token 校验")

    missing = sorted(phase_tokens(workflow_src) - registry_tokens)
    if missing:
        errors.append(
            f"[R5 蓝图同步] 工作流中的阶段 {missing} 未在 "
            f"{_display(blueprint_file, skill_root, blueprint_root)} 的 phase 注册表中登记"
        )
    extra = sorted(registry_tokens - phase_tokens(workflow_src))
    if extra:
        warnings.append(f"[R5 蓝图同步] 蓝图注册表中存在工作流未使用的阶段: {extra}")
    phase_names = re.findall(r'phase\s*\(\s*"([^"]+)"\s*\)', workflow_src)
    if len(phase_names) < 8:
        errors.append(f"[R5 蓝图同步] 工作流只声明了 {len(phase_names)} 个 phase()，阶段编排不完整")
    return errors


# --------------------------------------------------------------------------- #
# R6 - Dependency boundary
# --------------------------------------------------------------------------- #


def check_r6_dependency_boundary(skill_root: Path, workflow_path: Path, workflow_src: str) -> list[str]:
    errors: list[str] = []
    rel = _display(workflow_path, skill_root)
    for token in sorted(set(scan_literals(workflow_src))):
        if not is_path_like(token):
            continue
        normalized = normalize_path_token(token)
        if ".." in token:
            errors.append(f"[R6 依赖边界] {rel} 引用了套件外的相对路径: '{token}'")
        if token.startswith("/"):
            errors.append(f"[R6 依赖边界] {rel} 引用了绝对路径: '{token}'")
        if normalized.endswith(".py") and not (
            normalized.startswith("{skillRoot}/scripts/") or normalized.startswith("scripts/")
        ):
            errors.append(
                f"[R6 依赖边界] {rel} 调用了允许范围之外的脚本: '{token}'"
                "（只允许 ${skillRoot}/scripts/）"
            )
    for command in re.findall(r'world\.run\s*\(\s*"([^"]+)"', workflow_src):
        if command not in ALLOWED_COMMANDS:
            errors.append(f"[R6 依赖边界] {rel} 使用了不允许的命令 '{command}'")
    if "scripts/asset_board.py" not in workflow_src:
        errors.append(f"[R6 依赖边界] {rel} 未通过 skill 自包含 scripts/asset_board.py 登记资产")
    return errors


# --------------------------------------------------------------------------- #
# R7 - Safety invariants
# --------------------------------------------------------------------------- #


def check_r7_safety_invariants(skill_root: Path, workflow_src: str, blueprint_root: Path) -> list[str]:
    errors: list[str] = []
    body = body_section(workflow_src)
    markers = set(_ESC_MARKER.findall(body))
    if markers != ALLOWED_ESCALATION_MARKERS:
        errors.append(f"[R7 人工升级] 必须恰好保留三类原生 Escalation，实际为 {sorted(markers)}")
    for marker in sorted(ALLOWED_ESCALATION_MARKERS):
        if body.count(f'recordEscalation("{marker}")') != 1:
            errors.append(f"[R7 人工升级] {marker} 必须且只能记录一次")
    for pattern, label in FORBIDDEN_APPROVAL_SUBSTITUTES:
        if re.search(pattern, mask_non_code(body)):
            errors.append(f"[R7 人工升级] 使用了被禁的审批替代手段（{label}）")

    expected_limits = {
        "MAX_GATE3_REWORK": 3,
        "MAX_BLIND_REWORK": 2,
        "MAX_GATE_REPAIR": 0,
    }
    for name, expected in expected_limits.items():
        match = re.search(rf"const\s+{name}\s*=\s*(\d+)\s*;", body)
        if not match or int(match.group(1)) != expected:
            errors.append(f"[R7 返工上限] {name} 必须为 {expected}")
    for snippet in (
        "round < MAX_GATE3_REWORK",
        "blindRounds <= MAX_BLIND_REWORK",
        "limit: MAX_GATE3_REWORK + 1",
        "limit: MAX_BLIND_REWORK + 1",
    ):
        if snippet not in body:
            errors.append(f"[R7 返工上限] 缺少有界返工约束: {snippet}")

    personas_dir = skill_root / PERSONAS_RELPATH
    readonly_phrases = {
        "blind-design-reviewer": ("严格只读被审对象", "不得修改组件源码"),
        "confirmer": ("严格只读", "禁止修改任何"),
        "adoption-verifier": ("禁止阅读组件内部实现源码", "禁止修改组件"),
    }
    for role in READ_ONLY_ROLES:
        text = _read_text(personas_dir / f"{role}.md")
        for phrase in readonly_phrases[role]:
            if phrase not in text:
                errors.append(f"[R7 只读角色] {role} 缺少只读约束: {phrase}")

    scan_sources = [workflow_src, _read_text(skill_root / KIT_RELPATH / "core.ts")]
    scan_sources.extend(_read_text(personas_dir / f"{role}.md") for role in EXPECTED_ROLES)
    for source in scan_sources:
        for pattern, label in FORBIDDEN_GIT_PATTERNS:
            if re.search(pattern, source, flags=re.IGNORECASE):
                errors.append(f"[R7 外部副作用] 工作流或角色包含被禁的自动 Git/PR 操作（{label}）")

    if body.count("assertRelativePath(") < 3:
        errors.append("[R7 产物边界] targetDir、requestPath 与 baselineRef 必须经过相对路径边界校验")
    for snippet in (
        'const specDir = joinPath(targetDir, "ui-system/spec")',
        'const componentsDir = joinPath(targetDir, "ui-system/components")',
        'const assetBoardPath = joinPath(targetDir, "ASSETS.md")',
    ):
        if snippet not in body:
            errors.append(f"[R7 产物边界] 缺少目标项目产物根定义: {snippet}")
    for match in re.finditer(r'artifact\.file\s*\(\s*"[^"]+"\s*,\s*([^,]+),', body):
        expression = match.group(1).strip()
        if "skillRoot" in expression:
            errors.append(f"[R7 产物边界] artifact.file 不得把 skill 包当作业务产物路径: {expression}")
        if expression.startswith(('"', "'")):
            literal = expression.strip('"\'')
            if literal.startswith("/") or ".." in literal.split("/"):
                errors.append(f"[R7 产物边界] artifact.file 使用了越界字面量路径: {literal}")
            if not (
                literal.startswith("ui-system/spec/")
                or literal.startswith("ui-system/components/")
                or literal == "ASSETS.md"
            ):
                errors.append(f"[R7 产物边界] artifact.file 字面量不在目标项目资产目录内: {literal}")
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
    warnings.clear()
    skill_root = _coerce_skill_root(root.resolve())
    workflow_path = _resolve_workflow(skill_root, workflow)
    blueprint_root = _resolve_blueprint_root(skill_root, blueprint)
    if not workflow_path.is_file():
        return [f"[R2 运行时契约] 未找到工作流文件: {workflow_path}"]
    workflow_src = _read_text(workflow_path)

    errors: list[str] = []
    errors.extend(check_r1_ui_purity(skill_root, workflow_src))
    errors.extend(
        check_r2_runtime_contract(
            skill_root, workflow_path, workflow_src, blueprint_root, run_build_check
        )
    )
    errors.extend(check_r3_persona_integrity(skill_root, workflow_src, blueprint_root))
    errors.extend(
        check_r4_gate_and_path_integrity(skill_root, workflow_path, workflow_src, blueprint_root)
    )
    errors.extend(check_r5_phase_registry_sync(skill_root, workflow_src, blueprint_root))
    errors.extend(check_r6_dependency_boundary(skill_root, workflow_path, workflow_src))
    errors.extend(check_r7_safety_invariants(skill_root, workflow_src, blueprint_root))
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Static auditor for the ui-design-system skill and workflow.")
    parser.add_argument(
        "--root",
        default=str(SKILL_ROOT),
        help="skill 根目录或 agentic-ui-system 模块根目录（默认：脚本所在 skill 包根）",
    )
    parser.add_argument("--workflow", default=None, help="待审计的 .dwf.ts 工作流路径")
    parser.add_argument(
        "--blueprint",
        default=None,
        help="蓝图根目录（默认：<skill-root>/references/blueprint，不存在时回退到 <module>/blueprint）",
    )
    parser.add_argument("--skip-build-check", action="store_true", help="跳过 build.py --check")
    args = parser.parse_args()

    skill_root = _coerce_skill_root(Path(args.root).resolve())
    workflow_path = _resolve_workflow(skill_root, args.workflow)
    blueprint_root = _resolve_blueprint_root(skill_root, args.blueprint)
    errors = run_all_audits(
        skill_root,
        workflow=workflow_path,
        run_build_check=not args.skip_build_check,
        blueprint=blueprint_root,
    )
    for warning in warnings:
        print(f"  ! {warning}")
    if errors:
        print(f"WORKFLOW DESIGN AUDIT FAILED ({len(errors)} issues):")
        for error in errors:
            print(f"  - {error}")
        return 1
    print(
        "WORKFLOW DESIGN AUDIT PASSED (R1~R7 all green): "
        f"root={skill_root} workflow={workflow_path} blueprint={blueprint_root}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
