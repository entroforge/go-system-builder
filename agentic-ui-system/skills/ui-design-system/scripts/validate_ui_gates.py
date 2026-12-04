#!/usr/bin/env python3
"""Deterministic Gate 0 ~ Gate 5 validators for agentic-ui-system.

Every gate is a hard interceptor: the exit code is non-zero when a rule is
broken. Sub-agents' self-reports are never trusted.

Usage:
    python3 scripts/validate_ui_gates.py --gate 0 --spec-dir ui-system/spec
    python3 scripts/validate_ui_gates.py --gate 1 --spec-dir ui-system/spec --tier standard
    python3 scripts/validate_ui_gates.py --gate 2 --spec-dir ui-system/spec \\
        --components-dir ui-system/components
    python3 scripts/validate_ui_gates.py --gate 2-diff --project-root . --spec-dir ui-system/spec \\
        --components-dir ui-system/components --mode iterate --baseline-ref HEAD
    python3 scripts/validate_ui_gates.py --gate 3 --project-root . --spec-dir ui-system/spec \\
        --components-dir ui-system/components --out reports/gate3.json
    python3 scripts/validate_ui_gates.py --gate 4 --spec-dir ui-system/spec \\
        --components-dir ui-system/components
    python3 scripts/validate_ui_gates.py --gate 5 --project-root . --spec-dir ui-system/spec \\
        --components-dir ui-system/components

The JSON field contracts are owned by ``${skillRoot}/schemas/*.schema.json``
(constitution / verbal glossary / component spec / review report / component
meta); this module only adds the judgement rules the schema cannot express.

Zero external dependencies (Python 3.9+ stdlib only).
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from json_schema import validate_instance
from token_compiler import (
    _classify,
    check_outputs as check_token_outputs,
    contrast_ratio,
    find_unregistered_literal_colors,
    load_universe,
    parse_color,
    relative_luminance,
    validate_dtcg_structure,
)
from ui_registry import (
    HIDDEN_STATES,
    check_library,
    extract_library,
    get_component,
    load_registry,
    search,
)

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent
SCHEMA_DIR = PROJECT_DIR / "schemas"

SURFACES = ("marketing", "portal", "workspace")
INTENSITIES = ("expressive", "transitional", "productive")
LAYERS = ("L0", "L1", "L2", "L3", "L4")
TIERS = ("mvb", "standard", "scale")
MODES = ("bootstrap", "iterate")

#: Tier 1 keeps only the six survival-baseline core components in scope.
MVB_CORE_COMPONENTS = (
    "UiButton",
    "UiInput",
    "UiCard",
    "UiBadge",
    "UiAlert",
    "UiEmptyState",
)

#: Vague style adjectives — a negative rule that only says "modern and tidy"
#: is not an auditable trade-off (blueprint 01 §二).
VAGUE_STYLE_WORDS = (
    "现代化",
    "现代",
    "简约",
    "科技感",
    "高级感",
    "高级",
    "大气",
    "简洁",
    "美观",
    "优雅",
    "精致",
    "时尚",
    "极简",
    "奢华",
    "灵动",
    "沉浸",
    "质感",
    "炫酷",
    "酷炫",
    "领先",
    "卓越",
    "无缝",
    "丝滑",
    "好看",
    "clean",
    "modern",
    "elegant",
    "sleek",
    "minimal",
    "beautiful",
    "premium",
    "sophisticated",
    "innovative",
    "seamless",
    "polished",
)

#: The 11 mandatory states of the full state matrix (blueprint 03 §四).
REQUIRED_STATES: tuple[str, ...] = (
    "default",
    "hover",
    "focus-visible",
    "active",
    "disabled",
    "loading",
    "error",
    "empty",
    "unknown",
    "rejection",
    "overflow",
)

#: The four voice roles of the voice slider (blueprint 03 §二.2).
VOICE_ROLES = ("identity", "personality", "reading", "action")

#: Props budget soft caps (blueprint 03 §三.2).
PROPS_BUDGET = {"L1": 8, "L3": 12}
PROPS_BUDGET_OTHER = 12

#: Forbidden prop names — the naming vocabulary is unique across the library.
FORBIDDEN_PROP_NAMES = {
    "theme": "外观统一用 variant",
    "kind": "外观统一用 variant",
    "surface": "接触面是页面级属性，组件用 intensity",
    "mode": "mode 只属于 Token 明暗维度",
    "visible": "浮层显隐统一用 v-model:open",
    "show": "浮层显隐统一用 v-model:open",
}
PROP_NAME_WARNINGS = {
    "type": "外观/语义枚举优先用 variant 或具名联合类型",
}

#: Gate 3 static cleanliness patterns.
HEX_COLOR_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b")
RGB_FUNC_RE = re.compile(r"\brgba?\s*\(")
HSL_FUNC_RE = re.compile(r"\bhsla?\s*\(")
ARBITRARY_VALUE_RE = re.compile(r"(?<![\w-])-\[[^\]\s]+\]")
IMPORTANT_RE = re.compile(r"!\s*important", re.IGNORECASE)
DEEP_RE = re.compile(r":deep\s*\(")
PRIMITIVE_VAR_RE = re.compile(r"--ui-primitive-[\w-]+")
RAW_SCALE_CLASS_RE = re.compile(
    r"\b(?:bg|text|border|ring|fill|stroke|from|via|to|outline|decoration|divide|shadow|accent|caret|placeholder)-"
    r"(?:slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose)-"
    r"[0-9]{2,3}\b"
)
NETWORK_RE = re.compile(r"\b(?:fetch|axios|got|superagent|XMLHttpRequest)\b")
BUSINESS_STORE_RE = re.compile(r"\bdefineStore\s*\(|\buse[A-Z]\w*Store\s*\(|\bfrom\s+['\"]pinia['\"]")
STACKED_PROP_RE = re.compile(r"^(?:show[A-Z]|custom[A-Z].*Class)$")
INLINE_STYLE_RE = re.compile(r"\bstyle\s*=\s*([\"'])(.*?)\1", re.DOTALL)
INLINE_STYLE_ALLOWED = {
    "width",
    "height",
    "min-width",
    "min-height",
    "max-width",
    "max-height",
    "top",
    "left",
    "right",
    "bottom",
    "transform",
    "translate",
    "rotate",
    "scale",
    "visibility",
    "z-index",
    "pointer-events",
    "cursor",
    "overflow",
    "will-change",
}
STYLE_BLOCK_RE = re.compile(r"<style\b[^>]*>([\s\S]*?)</style>", re.IGNORECASE)
SCRIPT_BLOCK_RE = re.compile(r"<script\b[^>]*>([\s\S]*?)</script>", re.IGNORECASE)
TEMPLATE_BLOCK_RE = re.compile(r"<template\b[^>]*>([\s\S]*?)</template>", re.IGNORECASE)
COMMENT_BLOCK_RE = re.compile(r"/\*[\s\S]*?\*/")
LINE_COMMENT_RE = re.compile(r"(?m)^\s*//.*$")
HTML_COMMENT_RE = re.compile(r"<!--[\s\S]*?-->")

#: The three destructive stress materials (blueprint 03 §五).
STRESS_MATERIALS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("超长多条件冲击", ("long", "超长", "stress-long")),
    ("极短/无图空旷冲击", ("short", "极短", "stress-short")),
    ("320px 窄屏 + 双主题", ("320", "窄屏", "narrow")),
)

#: Finding statuses that close a blocking finding (review-report schema).
TERMINAL_FINDING_STATUS = ("fixed", "waived", "unconfirmed")


@dataclass
class Finding:
    """One gate finding."""

    code: str
    message: str
    path: str = ""

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message, "path": self.path}


@dataclass
class GateResult:
    """Collected findings of one gate."""

    gate: str
    errors: list[Finding] = field(default_factory=list)
    warnings: list[Finding] = field(default_factory=list)

    def error(self, code: str, message: str, path: str = "") -> None:
        self.errors.append(Finding(code, message, path))

    def warn(self, code: str, message: str, path: str = "") -> None:
        self.warnings.append(Finding(code, message, path))

    @property
    def failed(self) -> bool:
        return bool(self.errors)


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------


def _read_json(path: Path) -> tuple[Any, list[str]]:
    if not path.is_file():
        return None, [f"缺少必需文件: {path}"]
    try:
        return json.loads(path.read_text(encoding="utf-8")), []
    except json.JSONDecodeError as exc:
        return None, [f"JSON 解析失败 ({path}): {exc}"]


def _non_empty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _strip_comments(text: str) -> str:
    text = HTML_COMMENT_RE.sub(" ", text)
    text = COMMENT_BLOCK_RE.sub(" ", text)
    return LINE_COMMENT_RE.sub(" ", text)


def _script_of(text: str) -> str:
    match = SCRIPT_BLOCK_RE.search(text)
    return match.group(1) if match else ""


def _style_of(text: str) -> str:
    match = STYLE_BLOCK_RE.search(text)
    return match.group(1) if match else ""


def _template_of(text: str) -> str:
    match = TEMPLATE_BLOCK_RE.search(text)
    return match.group(1) if match else ""


def _find_schema(spec_dir: Path, keyword: str) -> Path | None:
    """Locate a JSON schema by keyword in the known schema directories."""
    candidates: list[Path] = []
    for directory in (Path(spec_dir) / "schemas", SCHEMA_DIR):
        if directory.is_dir():
            candidates.extend(sorted(directory.glob("*.schema.json")))
    for path in candidates:
        if keyword in path.name.lower():
            return path
    return None


def _validate_against_schema(
    result: GateResult,
    data: Any,
    schema_path: Path | None,
    code: str,
    missing_warning: str,
) -> None:
    """Validate ``data`` against a schema file, reporting findings."""
    if schema_path is None:
        result.warn(code, missing_warning, str(schema_path or SCHEMA_DIR))
        return
    schema, load_errors = _read_json(schema_path)
    if load_errors:
        for error in load_errors:
            result.error(code, error, str(schema_path))
        return
    for message in validate_instance(data, schema):
        result.error(code, message, str(schema_path))


def _git(root: Path, *args: str) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            timeout=120,
        )
    except (OSError, subprocess.SubprocessError):
        return 1, ""
    return proc.returncode, proc.stdout


def _git_toplevel(root: Path) -> Path | None:
    code, out = _git(root, "rev-parse", "--show-toplevel")
    if code != 0:
        return None
    text = out.strip()
    return Path(text) if text else None


def _git_show(root: Path, ref: str, relative_path: str) -> str | None:
    code, out = _git(root, "show", f"{ref}:{relative_path}")
    if code != 0:
        return None
    return out


# ---------------------------------------------------------------------------
# Gate 0 — design constitution
# ---------------------------------------------------------------------------


def validate_gate_0(spec_dir: Path) -> GateResult:
    """Gate 0: constitution schema, one-core-three-projections, negative rules."""
    result = GateResult("0")
    path = Path(spec_dir) / "00-design-constitution.json"
    data, errors = _read_json(path)
    if errors:
        for error in errors:
            result.error("G0-MISSING", error, str(path))
        return result
    if not isinstance(data, dict):
        result.error("G0-SHAPE", "设计宪法根节点必须是对象", str(path))
        return result

    _validate_against_schema(
        result,
        data,
        _find_schema(Path(spec_dir), "constitution"),
        "G0-SCHEMA",
        "未找到 00-design-constitution.schema.json，跳过 Schema 校验",
    )

    positioning = data.get("positioning")
    if not isinstance(positioning, dict):
        result.error("G0-POSITIONING", "缺少 positioning 段落", str(path))
    else:
        alternatives = positioning.get("alternatives")
        if not isinstance(alternatives, list) or not alternatives:
            result.error("G0-ALTERNATIVES", "positioning.alternatives 必须非空（真实替代参照）", str(path))
        elif len([item for item in alternatives if _non_empty(item)]) < 2:
            result.error(
                "G0-ALTERNATIVES",
                "positioning.alternatives 至少 2 条才构成可比对象",
                str(path),
            )

    stance = data.get("stance")
    if not isinstance(stance, dict):
        result.error("G0-STANCE", "缺少 stance 段落", str(path))
    elif not _non_empty(stance.get("conflict_yield_rule")):
        result.error(
            "G0-CONFLICT-RULE",
            "stance.conflict_yield_rule 必须写明冲突时的无条件退让规则",
            str(path),
        )

    mechanism = data.get("core_mechanism")
    if not isinstance(mechanism, dict):
        result.error("G0-MECHANISM", "缺少 core_mechanism 段落（一核三投射）", str(path))
    else:
        for label in ("verbal_projection", "visual_projection", "ritual_projection"):
            if not _non_empty(mechanism.get(label)):
                result.error(
                    "G0-PROJECTION",
                    f"core_mechanism 缺少 {label}（一核三投射必须三项齐全）",
                    str(path),
                )

    surfaces = data.get("surfaces")
    if not isinstance(surfaces, list) or not surfaces:
        result.error("G0-SURFACES", "surfaces 必须非空（接触面清单）", str(path))
    else:
        for index, surface in enumerate(surfaces):
            if not isinstance(surface, dict):
                result.error("G0-SURFACE", f"surfaces[{index}] 必须是对象", str(path))
                continue
            if surface.get("id") not in SURFACES:
                result.error(
                    "G0-SURFACE-ID",
                    f"surfaces[{index}].id 必须是 {SURFACES} 之一，当前为 {surface.get('id')!r}",
                    str(path),
                )
            if surface.get("intensity") not in INTENSITIES:
                result.error(
                    "G0-SURFACE-INTENSITY",
                    f"surfaces[{index}].intensity 必须是 {INTENSITIES} 之一，当前为 {surface.get('intensity')!r}",
                    str(path),
                )

    rules = data.get("negative_rules")
    if not isinstance(rules, list) or len(rules) < 3:
        result.error(
            "G0-NEGATIVE-RULES",
            f"negative_rules 至少 3 条，当前为 {len(rules) if isinstance(rules, list) else 0} 条",
            str(path),
        )
    else:
        for index, rule in enumerate(rules):
            if not _non_empty(rule):
                result.error("G0-NEGATIVE-RULE-EMPTY", f"negative_rules[{index}] 为空", str(path))
                continue
            lowered = rule.lower()
            hit = [word for word in VAGUE_STYLE_WORDS if word.lower() in lowered]
            if hit:
                result.error(
                    "G0-VAGUE-RULE",
                    f"negative_rules[{index}] 命中空泛词黑名单 {hit}：{rule!r}（伪取舍不可审计）",
                    str(path),
                )

    themes = data.get("themes")
    default_theme = data.get("default_theme")
    if isinstance(themes, list) and themes and default_theme not in themes:
        result.error(
            "G0-DEFAULT-THEME",
            f"default_theme {default_theme!r} 必须属于已声明的 themes {themes}",
            str(path),
        )
    if data.get("status") not in ("frozen", "exception"):
        result.warn(
            "G0-NOT-FROZEN",
            f"设计宪法状态为 {data.get('status')!r}，仅 frozen 可供下游消费",
            str(path),
        )
    return result


# ---------------------------------------------------------------------------
# Gate 1 — glossary, tokens, contrast and deterministic compilation
# ---------------------------------------------------------------------------

CONTRAST_TEXT_PAIRS: tuple[tuple[str, str, float], ...] = (
    ("fg.primary", "bg.canvas", 4.5),
    ("fg.primary", "bg.surface", 4.5),
    ("fg.primary", "bg.subtle", 4.5),
    ("fg.secondary", "bg.canvas", 4.5),
    ("fg.secondary", "bg.surface", 4.5),
    ("fg.secondary", "bg.subtle", 4.5),
    ("accent.primary.fg", "accent.primary.bg", 4.5),
    ("accent.primary.fg", "accent.primary.hover", 4.5),
)

CONTRAST_UI_PAIRS: tuple[tuple[str, str, float], ...] = (
    ("border.default", "bg.surface", 3.0),
    ("border.focus", "bg.surface", 3.0),
    ("fg.muted", "bg.surface", 3.0),
)

STATUS_TOKENS = ("success", "warning", "danger", "info", "unknown")

REQUIRED_SEMANTIC_TOKENS = (
    "bg.canvas",
    "bg.surface",
    "fg.primary",
    "accent.primary.bg",
    "accent.primary.fg",
    "status.success.bg",
    "status.success.fg",
    "status.warning.bg",
    "status.warning.fg",
    "status.danger.bg",
    "status.danger.fg",
    "status.info.bg",
    "status.info.fg",
    "status.unknown.bg",
    "status.unknown.fg",
)


def _semantic_combinations(universe) -> list[tuple[str, dict[str, Any]]]:
    """Return every ``(label, semantic values)`` combination of mode × brand."""
    grouped = universe.by_kind()
    modes = grouped.get("mode", {})
    brands = grouped.get("brand", {})
    combinations: list[tuple[str, dict[str, Any]]] = []
    for mode in sorted(modes):
        combinations.append((f"mode={mode} brand=-", dict(modes[mode])))
        for brand in sorted(brands):
            merged = dict(modes[mode])
            merged.update(brands[brand])
            combinations.append((f"mode={mode} brand={brand}", merged))
    if not combinations:
        combinations.append(("mode=- brand=-", {}))
    return combinations


def _validate_glossary(
    result: GateResult, spec_dir: Path, universe
) -> None:
    """Validate the verbal glossary and cross-check it with the tokens."""
    path = Path(spec_dir) / "01-verbal-glossary.json"
    data, errors = _read_json(path)
    if errors:
        for error in errors:
            result.error("G1-MISSING", error, str(path))
        return
    if not isinstance(data, dict):
        result.error("G1-GLOSSARY-SHAPE", "状态词典根节点必须是对象", str(path))
        return

    _validate_against_schema(
        result,
        data,
        _find_schema(Path(spec_dir), "glossary"),
        "G1-GLOSSARY-SCHEMA",
        "未找到 01-verbal-glossary.schema.json，跳过状态词典 Schema 校验",
    )

    known_tokens: set[str] = set()
    for token_file in universe.files:
        if token_file.kind in ("mode", "density", "intensity", "brand"):
            known_tokens.update(token_file.defs.keys())

    forbidden_words: set[str] = set()
    status_terms = data.get("status_terms")
    if isinstance(status_terms, list):
        for index, term in enumerate(status_terms):
            if not isinstance(term, dict):
                continue
            ref = str(term.get("color_token_ref", ""))
            if ref and ref not in known_tokens:
                result.error(
                    "G1-STATUS-TOKEN-REF",
                    f"status_terms[{index}].color_token_ref {ref!r} 未登记于 tokens/semantic.*.tokens.json",
                    str(path),
                )
            for word in term.get("forbidden_synonyms", []) or []:
                if _non_empty(word):
                    forbidden_words.add(str(word).strip())

    action_labels = data.get("action_labels")
    if isinstance(action_labels, list):
        for index, label in enumerate(action_labels):
            if not isinstance(label, dict):
                continue
            for word in label.get("forbidden", []) or []:
                if _non_empty(word):
                    forbidden_words.add(str(word).strip())
            for field in ("verb", "object"):
                value = str(label.get(field, "")).strip()
                if value and value in forbidden_words:
                    result.error(
                        "G1-VAGUE-ACTION-LABEL",
                        f"action_labels[{index}].{field} 使用了被禁止的零信息文案 {value!r}",
                        str(path),
                    )

    decisions = data.get("global_decisions")
    if isinstance(decisions, list) and len(decisions) > 10:
        result.error(
            "G1-GLOBAL-DECISIONS",
            f"global_decisions 不得超过 10 条，当前为 {len(decisions)} 条",
            str(path),
        )


def validate_gate_1(spec_dir: Path, tier: str) -> GateResult:
    """Gate 1: glossary, DTCG structure, contrast matrix, compile drift."""
    result = GateResult("1")
    universe = load_universe(Path(spec_dir))
    for error in universe.errors:
        result.error("G1-TOKENS", error, str(Path(spec_dir) / "tokens"))
    for error in validate_dtcg_structure(universe):
        result.error("G1-DTCG", error, str(Path(spec_dir) / "tokens"))
    for error in find_unregistered_literal_colors(universe):
        result.error("G1-UNREGISTERED-COLOR", error, str(Path(spec_dir) / "tokens"))

    constitution, constitution_errors = _read_json(Path(spec_dir) / "00-design-constitution.json")
    for error in constitution_errors:
        result.error("G1-CONSTITUTION", error, str(Path(spec_dir) / "00-design-constitution.json"))
    declared_themes = {
        str(item) for item in (constitution.get("themes") or []) if isinstance(item, str)
    } if isinstance(constitution, dict) else set()
    available_themes = set(universe.by_kind().get("mode", {}))
    required_themes = set(declared_themes)
    if tier in ("standard", "scale"):
        required_themes.update({"light", "dark"})
    for theme in sorted(required_themes - available_themes):
        result.error(
            "G1-MISSING-THEME",
            f"已声明或 tier 要求主题 {theme!r}，但缺少对应 semantic.{theme}.tokens.json",
            str(Path(spec_dir) / "tokens"),
        )

    _validate_glossary(result, Path(spec_dir), universe)

    for label, values in _semantic_combinations(universe):
        for name in REQUIRED_SEMANTIC_TOKENS:
            if name not in values:
                result.error(
                    "G1-MISSING-TOKEN",
                    f"{label}: 缺少必需 Semantic Token {name}",
                    str(Path(spec_dir) / "tokens"),
                )
        pairs = list(CONTRAST_TEXT_PAIRS)
        pairs.extend((f"status.{status}.fg", f"status.{status}.bg", 4.5) for status in STATUS_TOKENS)
        pairs.extend(CONTRAST_UI_PAIRS)
        for foreground, background, minimum in pairs:
            fg_value = values.get(foreground)
            bg_value = values.get(background)
            if fg_value is None or bg_value is None:
                continue
            fg_rgb = parse_color(fg_value)
            bg_rgb = parse_color(bg_value)
            if fg_rgb is None or bg_rgb is None:
                result.error(
                    "G1-NOT-A-COLOR",
                    f"{label}: {foreground}/{background} 不是可解析的颜色字面量",
                    str(Path(spec_dir) / "tokens"),
                )
                continue
            ratio = contrast_ratio(fg_rgb, bg_rgb)
            if ratio + 1e-9 < minimum:
                result.error(
                    "G1-CONTRAST",
                    f"{label}: {foreground} on {background} 对比度 {ratio:.2f}:1 低于 {minimum}:1",
                    str(Path(spec_dir) / "tokens"),
                )
        # de-graded lightness layering: adjacent surfaces must separate.
        for upper, lower in (("bg.canvas", "bg.surface"), ("bg.surface", "bg.subtle")):
            upper_rgb = parse_color(values.get(upper)) if values.get(upper) else None
            lower_rgb = parse_color(values.get(lower)) if values.get(lower) else None
            if upper_rgb is None or lower_rgb is None:
                continue
            difference = abs(relative_luminance(upper_rgb) - relative_luminance(lower_rgb))
            if difference < 0.02:
                border_value = values.get("border.default")
                border_rgb = parse_color(border_value) if border_value else None
                ok = False
                if border_rgb is not None:
                    ok = all(
                        contrast_ratio(border_rgb, candidate) >= 3.0
                        for candidate in (upper_rgb, lower_rgb)
                    )
                if not ok:
                    result.error(
                        "G1-LIGHTNESS",
                        f"{label}: {upper} 与 {lower} 去色后明度差 {difference:.4f} 过小，且 border.default 未达 3:1",
                        str(Path(spec_dir) / "tokens"),
                    )

    errors, warnings = check_token_outputs(Path(spec_dir), tier)
    for error in errors:
        result.error("G1-COMPILE", error, str(Path(spec_dir) / "dist" / "tokens"))
    for warning in warnings:
        result.warn("G1-COMPILE", warning, str(Path(spec_dir) / "dist" / "tokens"))
    return result


# ---------------------------------------------------------------------------
# Gate 2 — component contracts
# ---------------------------------------------------------------------------


def _spec_props(component: dict[str, Any]) -> list[dict[str, Any]]:
    props = component.get("props")
    return [item for item in props if isinstance(item, dict)] if isinstance(props, list) else []


def _spec_events(component: dict[str, Any]) -> list[str]:
    events = component.get("events")
    if not isinstance(events, list):
        return []
    return [
        str(item.get("name", ""))
        for item in events
        if isinstance(item, dict) and item.get("name")
    ]


def _spec_slots(component: dict[str, Any]) -> list[str]:
    slots = component.get("slots")
    if not isinstance(slots, list):
        return []
    return [
        str(item.get("name", ""))
        for item in slots
        if isinstance(item, dict) and item.get("name")
    ]


def _check_prop_names(result: GateResult, props: list[dict[str, Any]], where: str) -> None:
    for prop in props:
        name = str(prop.get("name", "") or "")
        if not name:
            continue
        if name in FORBIDDEN_PROP_NAMES:
            result.error(
                "G2-PROP-VOCAB",
                f"{where}: 属性 {name} 违反全库统一命名词表（{FORBIDDEN_PROP_NAMES[name]}）",
                where,
            )
        elif name in PROP_NAME_WARNINGS:
            result.warn("G2-PROP-VOCAB", f"{where}: 属性 {name} — {PROP_NAME_WARNINGS[name]}", where)
        elif STACKED_PROP_RE.match(name):
            result.error(
                "G2-PROP-STACK",
                f"{where}: 属性 {name} 属于 showXxx / customXxxClass 堆叠，违反防 Props 爆炸铁律",
                where,
            )


def validate_gate_2(spec_dir: Path, components_dir: Path, tier: str) -> GateResult:
    """Gate 2: component contracts, state matrix, voice roles, props budget."""
    result = GateResult("2")
    spec_path = Path(spec_dir) / "02-component-spec.json"
    data, errors = _read_json(spec_path)
    if errors:
        for error in errors:
            result.error("G2-MISSING", error, str(spec_path))
        return result
    if not isinstance(data, dict):
        result.error("G2-SHAPE", "组件契约根节点必须是对象", str(spec_path))
        return result

    _validate_against_schema(
        result,
        data,
        _find_schema(Path(spec_dir), "component"),
        "G2-SCHEMA",
        "未找到 02-component-spec.schema.json，跳过组件契约 Schema 校验",
    )

    components = data.get("components")
    if not isinstance(components, list) or not components:
        result.error("G2-NO-COMPONENTS", "组件契约必须声明 components 数组", str(spec_path))
        return result

    library = extract_library(Path(components_dir))
    for error in library.errors:
        result.error("G2-LIBRARY", error, str(components_dir))
    source_by_name = {item["name"]: item for item in library.components}

    names = {str(item.get("name", "")) for item in components if isinstance(item, dict)}
    if tier == "mvb":
        scope = names & set(MVB_CORE_COMPONENTS)
        for name in sorted(names - scope):
            result.warn(
                "G2-MVB-SCOPE",
                f"{name} 在 mvb 分级下不在 Gate 2 检查范围内（仅覆盖 6 个核心组件）",
                str(spec_path),
            )
    else:
        scope = names

    for component in components:
        if not isinstance(component, dict):
            result.error("G2-ENTRY", "components 数组元素必须是对象", str(spec_path))
            continue
        name = str(component.get("name", "") or "")
        where = f"组件 {name or '<未命名>'}"
        if name not in scope:
            continue
        if not name:
            result.error("G2-NAME", "组件缺少 name", str(spec_path))
            continue

        layer = str(component.get("layer", "") or "")
        if layer not in LAYERS:
            result.error("G2-LAYER", f"{where}: layer 必须是 {LAYERS} 之一", str(spec_path))

        props = _spec_props(component)
        if not props:
            result.error("G2-PROPS", f"{where}: 必须声明 Props", str(spec_path))
        _check_prop_names(result, props, where)

        if not isinstance(component.get("events"), list):
            result.error("G2-EVENTS", f"{where}: 必须声明 Events", str(spec_path))
        if not isinstance(component.get("slots"), list):
            result.error("G2-SLOTS", f"{where}: 必须声明 Slots", str(spec_path))
        aria = component.get("aria")
        if not isinstance(aria, dict) or not aria:
            result.error("G2-ARIA", f"{where}: 必须声明 ARIA 契约", str(spec_path))
        else:
            if aria.get("focus_visible_ring") is False and str(aria.get("role", "")) not in (
                "",
                "presentation",
                "none",
            ):
                result.error(
                    "G2-FOCUS-RING",
                    f"{where}: 可聚焦组件严禁 outline: none 且无替代焦点态（focus_visible_ring 必须为 true）",
                    str(spec_path),
                )

        states = component.get("states")
        if not isinstance(states, list):
            result.error(
                "G2-STATES",
                f"{where}: 必须声明完整状态矩阵（11 态），缺失即为暗产风险",
                str(spec_path),
            )
        else:
            seen: set[str] = set()
            for state in states:
                if not isinstance(state, dict):
                    result.error("G2-STATE-ENTRY", f"{where}: 状态项必须是对象", str(spec_path))
                    continue
                state_name = str(state.get("name", ""))
                seen.add(state_name)
                if state.get("applicable") is False and not _non_empty(
                    state.get("not_applicable_reason")
                ):
                    result.error(
                        "G2-STATE-INCOMPLETE",
                        f"{where}: 状态 {state_name} 标记为不适用但未写明理由",
                        str(spec_path),
                    )
                if state.get("applicable") is True and not _non_empty(state.get("behavior")):
                    result.error(
                        "G2-STATE-INCOMPLETE",
                        f"{where}: 状态 {state_name} 适用但未写明强制行为",
                        str(spec_path),
                    )
            for required in REQUIRED_STATES:
                if required not in seen:
                    result.error(
                        "G2-STATE-MISSING",
                        f"{where}: 状态矩阵缺少 {required}（不适用也必须写明 not_applicable 理由）",
                        str(spec_path),
                    )
            if len(states) != len(REQUIRED_STATES):
                result.error(
                    "G2-STATE-COUNT",
                    f"{where}: 状态矩阵必须恰好 11 项，当前为 {len(states)} 项",
                    str(spec_path),
                )

        role_volume = component.get("role_volume")
        if not isinstance(role_volume, list) or not role_volume:
            result.error(
                "G2-VOICE",
                f"{where}: 必须给出四角色声量说明（归属/性格/阅读/行动）",
                str(spec_path),
            )
        else:
            roles: dict[str, int] = {}
            for entry in role_volume:
                if not isinstance(entry, dict):
                    continue
                role = str(entry.get("role", ""))
                score = entry.get("score")
                if role in roles:
                    result.error(
                        "G2-VOICE-ROLE",
                        f"{where}: 四角色声量重复声明 {role}",
                        str(spec_path),
                    )
                if not isinstance(score, int) or isinstance(score, bool) or not 1 <= score <= 5:
                    result.error(
                        "G2-VOICE-SCORE",
                        f"{where}: 四角色声量 {role} 必须是 1-5 分",
                        str(spec_path),
                    )
                    continue
                roles[role] = score
            for role in VOICE_ROLES:
                if role not in roles:
                    result.error(
                        "G2-VOICE-ROLE", f"{where}: 四角色声量缺少 {role}", str(spec_path)
                    )
            if sum(1 for score in roles.values() if score == 5) > 1:
                result.error(
                    "G2-VOICE-SINGLE-PROTAGONIST",
                    f"{where}: 同一组件至多允许 1 个角色占据 5 分（单主角铁律）",
                    str(spec_path),
                )

        budget = component.get("props_budget")
        if not isinstance(budget, dict):
            result.error("G2-PROPS-BUDGET", f"{where}: 必须声明 props_budget", str(spec_path))
        else:
            limit = budget.get("limit")
            current = budget.get("current")
            over_limit = budget.get("over_limit")
            cap = PROPS_BUDGET.get(layer, PROPS_BUDGET_OTHER)
            if isinstance(limit, int) and limit > cap:
                result.error(
                    "G2-PROPS-BUDGET-LIMIT",
                    f"{where}: props_budget.limit {limit} 超过 {layer} 软上限 {cap}",
                    str(spec_path),
                )
            if isinstance(current, int) and current != len(props):
                result.error(
                    "G2-PROPS-BUDGET-COUNT",
                    f"{where}: props_budget.current {current} 与实际 Props 数 {len(props)} 不一致",
                    str(spec_path),
                )
            if isinstance(over_limit, bool):
                expected_over = isinstance(current, int) and isinstance(limit, int) and current > limit
                if over_limit != expected_over:
                    result.error(
                        "G2-PROPS-BUDGET-FLAG",
                        f"{where}: props_budget.over_limit 与实际预算状态不一致",
                        str(spec_path),
                    )
            if over_limit is True:
                rules = component.get("rules")
                rules_text = " ".join(str(item) for item in rules) if isinstance(rules, list) else ""
                if not re.search(r"拆分|计划|理由", rules_text):
                    result.error(
                        "G2-PROPS-BUDGET",
                        f"{where}: Props 超软上限但 rules 未写明超限理由与拆分计划（硬违规）",
                        str(spec_path),
                    )
                source = source_by_name.get(name)
                if source is None:
                    result.warn(
                        "G2-PROPS-BUDGET",
                        f"{where}: 对外 Props {len(props)} 个超过 {layer} 软上限 {cap}（源码尚未落盘，待 Phase 4 补齐 @rules JSDoc）",
                        str(spec_path),
                    )
                elif source.get("rules"):
                    result.warn(
                        "G2-PROPS-BUDGET",
                        f"{where}: 对外 Props {len(props)} 个超过 {layer} 软上限 {cap}",
                        source["path"],
                    )
                else:
                    result.error(
                        "G2-PROPS-BUDGET",
                        f"{where}: 对外 Props {len(props)} 个超过 {layer} 软上限 {cap} 且缺少 @rules JSDoc 说明",
                        source["path"],
                    )

        write_path = str(component.get("write_path", "") or "")
        if write_path:
            normalized_wp = write_path.replace("\\", "/").strip()
            if ".." in normalized_wp or normalized_wp.startswith("/") or not normalized_wp.startswith("src/components/"):
                result.error(
                    "G2-WRITE-PATH",
                    f"{where}: write_path 必须位于 src/components/<Name> 下且不得包含路径逃逸：{write_path}",
                    str(spec_path),
                )
            elif name in source_by_name and not (Path(components_dir) / write_path).is_dir():
                result.error(
                    "G2-WRITE-PATH",
                    f"{where}: write_path 指向的目录不存在：{write_path}",
                    str(Path(components_dir) / write_path),
                )

        source = source_by_name.get(name)
        if source:
            source_props = {str(prop.get("name", "")) for prop in source.get("props", [])}
            spec_props = {str(prop.get("name", "")) for prop in props}
            missing = sorted(source_props - spec_props)
            extra = sorted(spec_props - source_props)
            if missing:
                result.error(
                    "G2-SOURCE-DRIFT",
                    f"{where}: 源码中的 Props {missing} 未登记进组件契约",
                    source["path"],
                )
            if extra:
                result.error(
                    "G2-SOURCE-DRIFT",
                    f"{where}: 契约中的 Props {extra} 在源码中不存在",
                    source["path"],
                )
    return result


# ---------------------------------------------------------------------------
# Gate 2-Diff — iterate mode compatibility classification
# ---------------------------------------------------------------------------


def _component_signature(component: dict[str, Any]) -> tuple:
    props = tuple(
        sorted(
            (
                str(prop.get("name", "")),
                bool(prop.get("required", False)),
                re.sub(r"\s+", " ", str(prop.get("ts_type", ""))),
            )
            for prop in _spec_props(component)
        )
    )
    return (props, tuple(sorted(_spec_events(component))), tuple(sorted(_spec_slots(component))))


def _union_members(type_text: str) -> set[str]:
    text = str(type_text or "")
    if "|" not in text:
        return set()
    members = {part.strip() for part in text.split("|")}
    return {member for member in members if member}


def _classify_component_diff(
    baseline: dict[str, Any] | None, current: dict[str, Any] | None
) -> tuple[str, list[str]]:
    """Classify one component change as patch / minor / major."""
    reasons: list[str] = []
    level = "patch"
    if baseline is None and current is None:
        return level, reasons
    if baseline is None:
        return "minor", ["新增组件"]
    if current is None:
        return "major", ["删除组件"]

    old_props = {str(prop.get("name", "")): prop for prop in _spec_props(baseline)}
    new_props = {str(prop.get("name", "")): prop for prop in _spec_props(current)}
    for name in sorted(set(old_props) - set(new_props)):
        level = "major"
        reasons.append(f"删除 Props {name}")
    for name in sorted(set(new_props) - set(old_props)):
        prop = new_props[name]
        if prop.get("required") is False:
            level = "minor" if level == "patch" else level
            reasons.append(f"新增可选 Props {name}")
        else:
            level = "major"
            reasons.append(f"新增必填 Props {name}")
    for name in sorted(set(old_props) & set(new_props)):
        old_prop = old_props[name]
        new_prop = new_props[name]
        old_required = bool(old_prop.get("required", False))
        new_required = bool(new_prop.get("required", False))
        if new_required and not old_required:
            level = "major"
            reasons.append(f"Props {name} 由可选变必填")
        old_type = re.sub(r"\s+", " ", str(old_prop.get("ts_type", "")))
        new_type = re.sub(r"\s+", " ", str(new_prop.get("ts_type", "")))
        if old_type != new_type:
            old_members = _union_members(old_type)
            new_members = _union_members(new_type)
            if old_members and new_members and new_members < old_members:
                level = "major"
                reasons.append(f"Props {name} 联合类型被收窄")
            else:
                level = "minor" if level == "patch" else level
                reasons.append(f"Props {name} 类型变化")

    for key, label in (("events", "Events"), ("slots", "Slots")):
        old_set = set(_spec_events(baseline) if key == "events" else _spec_slots(baseline))
        new_set = set(_spec_events(current) if key == "events" else _spec_slots(current))
        for name in sorted(old_set - new_set):
            level = "major"
            reasons.append(f"删除 {label} {name}")
        for name in sorted(new_set - old_set):
            level = "minor" if level == "patch" else level
            reasons.append(f"新增 {label} {name}")

    if _component_signature(baseline) == _component_signature(current):
        reasons.append("对外 Props/Events/Slots 未变")
    return level, reasons


def _resolve_baseline_dir(project_root: Path, baseline_ref: str) -> Path | None:
    """Resolve an optional snapshot directory used as a non-Git baseline."""
    candidate = Path(baseline_ref)
    candidates = [candidate] if candidate.is_absolute() else [Path(project_root) / candidate, Path.cwd() / candidate]
    for item in candidates:
        if item.is_dir():
            return item.resolve()
    return None


def _read_baseline_text(
    project_root: Path,
    toplevel: Path,
    baseline_ref: str,
    relative_path: str,
) -> str | None:
    baseline_dir = _resolve_baseline_dir(project_root, baseline_ref)
    if baseline_dir is not None:
        project_prefix = os.path.relpath(Path(project_root).resolve(), toplevel.resolve()).replace(os.sep, "/")
        snapshot_path = relative_path
        if project_prefix not in ("", ".") and snapshot_path.startswith(project_prefix + "/"):
            snapshot_path = snapshot_path[len(project_prefix) + 1 :]
        path = baseline_dir / snapshot_path
        try:
            return path.read_text(encoding="utf-8")
        except OSError:
            return None
    return _git_show(toplevel, baseline_ref, relative_path)


def validate_gate_2_diff(
    project_root: Path,
    spec_dir: Path,
    components_dir: Path,
    baseline_ref: str,
    mode: str,
    allow_major: bool = False,
) -> GateResult:
    """Gate 2-Diff: classify component and token changes as patch/minor/major."""
    result = GateResult("2-diff")

    def record_major(message: str, path: str) -> None:
        if allow_major:
            result.warn("G2D-MAJOR-APPROVED", f"[已获人工批准放行] {message}", path)
        else:
            result.error("G2D-MAJOR", message, path)

    baseline_dir = _resolve_baseline_dir(Path(project_root), baseline_ref)
    toplevel = _git_toplevel(Path(project_root))
    if toplevel is None and baseline_dir is None:
        result.error(
            "G2D-NO-GIT",
            f"不是 Git 仓库且 baselineRef 不是快照目录，无法执行 Gate 2-Diff：{project_root}",
            str(project_root),
        )
        return result
    if toplevel is None:
        toplevel = Path(project_root)

    def relative_to_repo(path: Path) -> str:
        try:
            return os.path.relpath(str(path.resolve()), str(toplevel)).replace(os.sep, "/")
        except ValueError:
            return str(path)

    spec_path = Path(spec_dir) / "02-component-spec.json"
    baseline_spec_text = _read_baseline_text(
        Path(project_root), toplevel, baseline_ref, relative_to_repo(spec_path)
    )
    baseline_spec: dict[str, Any] = {}
    if baseline_spec_text is not None:
        try:
            parsed = json.loads(baseline_spec_text)
            if isinstance(parsed, dict):
                baseline_spec = parsed
        except json.JSONDecodeError:
            baseline_spec = {}

    current_spec, errors = _read_json(spec_path)
    if errors:
        for error in errors:
            result.error("G2D-MISSING", error, str(spec_path))
        return result
    current_components = {
        str(item.get("name", "")): item
        for item in (current_spec.get("components") or [])
        if isinstance(item, dict)
    }
    baseline_components = {
        str(item.get("name", "")): item
        for item in (baseline_spec.get("components") or [])
        if isinstance(item, dict)
    }

    removed = sorted(set(baseline_components) - set(current_components))
    added = sorted(set(current_components) - set(baseline_components))
    for name in removed:
        record_major(
            f"组件 {name} 相对 {baseline_ref} 被删除 —— 破坏性变更，必须走原生 Escalation 人工批准",
            str(spec_path),
        )
    for name in added:
        result.warn("G2D-MINOR", f"新增组件 {name} —— minor 变更", str(spec_path))

    for name in sorted(set(baseline_components) & set(current_components)):
        level, reasons = _classify_component_diff(baseline_components[name], current_components[name])
        if level == "major":
            record_major(
                f"组件 {name} 属破坏性变更（{'; '.join(reasons)}）—— 必须走原生 Escalation 人工批准",
                str(spec_path),
            )
        elif level == "minor":
            result.warn("G2D-MINOR", f"组件 {name} 属向后兼容扩展（{'; '.join(reasons)}）", str(spec_path))
        else:
            result.warn("G2D-PATCH", f"组件 {name} 属修补级变更（{'; '.join(reasons)}）", str(spec_path))

    baseline_tokens = _baseline_token_values(
        Path(project_root), toplevel, baseline_ref, Path(spec_dir), relative_to_repo
    )
    current_tokens = _current_token_values(Path(spec_dir))
    for name in sorted(set(baseline_tokens) - set(current_tokens)):
        record_major(
            f"Semantic Token {name} 相对 {baseline_ref} 被删除 —— 修改既有 Token 语义属 R3 不可逆变更",
            str(spec_path),
        )
    for name in sorted(set(current_tokens) - set(baseline_tokens)):
        result.warn("G2D-MINOR", f"新增 Semantic Token {name}", str(spec_path))
    for name in sorted(set(baseline_tokens) & set(current_tokens)):
        if baseline_tokens[name] != current_tokens[name]:
            record_major(
                f"Semantic Token {name} 的取值被修改（{baseline_tokens[name]} -> {current_tokens[name]}）—— 属 R3 不可逆变更",
                str(spec_path),
            )

    if mode != "iterate":
        result.warn(
            "G2D-MODE",
            "Gate 2-Diff 通常只在 iterate 模式执行，当前 mode=bootstrap",
            str(spec_path),
        )
    return result


def _token_raw_values(documents: dict[str, dict[str, Any]]) -> dict[str, str]:
    """Map every semantic token to its raw ``$value`` for API diffing."""
    values: dict[str, str] = {}
    for rel, document in documents.items():
        kind, dimension = _classify(rel)
        if kind not in ("mode", "density", "intensity", "brand"):
            continue
        variant_axis = kind in ("density", "intensity")
        flat: dict[str, Any] = {}

        def walk(node: Any, prefix: str, variant: str) -> None:
            if not isinstance(node, dict):
                return
            if "$value" in node:
                key = f"{variant}.{prefix}" if variant and prefix else (variant or prefix)
                flat[key] = node["$value"]
                return
            for key, child in node.items():
                if key.startswith("$"):
                    continue
                walk(child, f"{prefix}.{key}" if prefix else key, variant)

        if variant_axis:
            for key, child in document.items():
                if key.startswith("$"):
                    continue
                walk(child, "", key)
        else:
            walk(document, "", "")
        for name, value in flat.items():
            values[f"{kind}:{dimension}:{name}"] = str(value)
    return values


def _current_token_values(spec_dir: Path) -> dict[str, str]:
    tokens_dir = Path(spec_dir) / "tokens"
    documents: dict[str, dict[str, Any]] = {}
    if not tokens_dir.is_dir():
        return {}
    for path in sorted(tokens_dir.rglob("*.json")):
        if path.name.endswith(".schema.json"):
            continue
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(document, dict):
            documents[path.relative_to(spec_dir).as_posix()] = document
    return _token_raw_values(documents)


def _baseline_token_values(
    project_root: Path,
    toplevel: Path,
    baseline_ref: str,
    spec_dir: Path,
    relative_to_repo,
) -> dict[str, str]:
    tokens_dir = Path(spec_dir) / "tokens"
    if not tokens_dir.is_dir():
        return {}
    documents: dict[str, dict[str, Any]] = {}
    for path in sorted(tokens_dir.rglob("*.json")):
        if path.name.endswith(".schema.json"):
            continue
        text = _read_baseline_text(project_root, toplevel, baseline_ref, relative_to_repo(path))
        if text is None:
            continue
        try:
            document = json.loads(text)
        except json.JSONDecodeError:
            continue
        if isinstance(document, dict):
            documents[path.relative_to(spec_dir).as_posix()] = document
    return _token_raw_values(documents)


# ---------------------------------------------------------------------------
# Gate 3 — cleanliness, layout, unit tests, stress matrix and a11y
# ---------------------------------------------------------------------------


def _component_sources(
    components_dir: Path, tier: str, component_filter: set[str] | None = None
) -> list[Path]:
    root = Path(components_dir) / "src" / "components"
    if not root.is_dir():
        return []
    sources: list[Path] = []
    for directory in sorted(root.iterdir(), key=lambda item: item.name):
        if not directory.is_dir():
            continue
        if component_filter and directory.name not in component_filter:
            continue
        if tier == "mvb" and directory.name not in MVB_CORE_COMPONENTS:
            continue
        source = directory / f"{directory.name}.vue"
        if source.is_file():
            sources.append(source)
    return sources


def _check_static_cleanliness(result: GateResult, path: Path, text: str) -> None:
    script = _script_of(text)
    style = _style_of(text)
    template = _template_of(text)
    clean_script = _strip_comments(script)
    clean_style = _strip_comments(style)
    clean_template = _strip_comments(template)

    for label, chunk in (("script", clean_script), ("style", clean_style)):
        for match in HEX_COLOR_RE.finditer(chunk):
            result.error("G3-HEX", f"{path.name} {label}: 禁裸 #hex 色值 {match.group(0)}", str(path))
        for match in RGB_FUNC_RE.finditer(chunk):
            result.error("G3-RGB", f"{path.name} {label}: 禁裸 rgb()/rgba() 色值 {match.group(0)}", str(path))
        for match in HSL_FUNC_RE.finditer(chunk):
            result.error("G3-HSL", f"{path.name} {label}: 禁裸 hsl()/hsla() 色值 {match.group(0)}", str(path))
    for match in PRIMITIVE_VAR_RE.finditer(clean_script + clean_style):
        result.error(
            "G3-PRIMITIVE",
            f"{path.name}: 禁直接消费 Primitive Token {match.group(0)}",
            str(path),
        )
    for match in RAW_SCALE_CLASS_RE.finditer(clean_template + clean_script):
        result.error(
            "G3-RAW-SCALE",
            f"{path.name}: 禁直接使用原始色阶类名 {match.group(0)}",
            str(path),
        )
    for match in ARBITRARY_VALUE_RE.finditer(clean_template):
        result.error(
            "G3-ARBITRARY",
            f"{path.name}: 禁 Tailwind 任意值逃逸 {match.group(0)}（确需特例请先登记 Component Token）",
            str(path),
        )
    for match in IMPORTANT_RE.finditer(clean_style):
        result.error("G3-IMPORTANT", f"{path.name}: 禁 !important", str(path))
    for match in DEEP_RE.finditer(clean_style):
        result.error("G3-DEEP", f"{path.name}: 禁 :deep() 穿透组件内部 DOM", str(path))
    for match in NETWORK_RE.finditer(clean_script):
        result.error(
            "G3-NETWORK",
            f"{path.name}: 组件内禁发起网络请求（{match.group(0)}），异步状态必须由外部 Props/Events 驱动",
            str(path),
        )
    for match in BUSINESS_STORE_RE.finditer(clean_script):
        result.error(
            "G3-BUSINESS-STORE",
            f"{path.name}: 组件内禁读写业务 Store（{match.group(0)}）",
            str(path),
        )
    for match in INLINE_STYLE_RE.finditer(clean_template):
        declaration = match.group(2)
        for piece in declaration.split(";"):
            if ":" not in piece:
                continue
            prop = piece.split(":", 1)[0].strip().lower()
            if prop and prop not in INLINE_STYLE_ALLOWED:
                result.error(
                    "G3-INLINE-SKIN",
                    f"{path.name}: 禁皮肤类内联 style（{prop}），仅豁免纯动态几何坐标",
                    str(path),
                )
    for match in re.finditer(r"\bcn\s*\(", clean_script):
        call = clean_script[match.start() :]
        depth = 0
        bracket_depth = 0
        brace_depth = 0
        quote: str | None = None
        args: list[str] = []
        current = ""
        index = 0
        while index < len(call):
            char = call[index]
            if quote is not None:
                if char == "\\" and index + 1 < len(call):
                    if depth >= 1:
                        current += call[index : index + 2]
                    index += 2
                    continue
                if char == quote:
                    quote = None
                if depth >= 1:
                    current += char
                index += 1
                continue
            if char in ("'", '"', "`"):
                quote = char
                if depth >= 1:
                    current += char
                index += 1
                continue
            if char == "(":
                depth += 1
                if depth == 1:
                    index += 1
                    continue
            elif char == ")":
                depth -= 1
                if depth == 0:
                    args.append(current)
                    break
            elif char == "[":
                bracket_depth += 1
            elif char == "]":
                bracket_depth = max(0, bracket_depth - 1)
            elif char == "{":
                brace_depth += 1
            elif char == "}":
                brace_depth = max(0, brace_depth - 1)
            if depth == 1 and bracket_depth == 0 and brace_depth == 0 and char == ",":
                args.append(current)
                current = ""
                index += 1
                continue
            if depth >= 1:
                current += char
            index += 1
        significant = [item for item in args if item.strip()]
        if len(significant) < 3:
            result.error(
                "G3-CN-SEGMENTS",
                f"{path.name}: cn() 必须三段式拼接（baseAndVariant, externalClass, protectedStates），当前 {len(significant)} 段",
                str(path),
            )
        else:
            tail = significant[2]
            if not re.search(r"focus-visible|disabled|invalid|aria-|protected", tail, re.IGNORECASE):
                result.warn(
                    "G3-CN-PROTECTED",
                    f"{path.name}: cn() 第三段未包含受保护状态类（focus-visible / disabled / invalid / aria-*）",
                    str(path),
                )


def _check_playwright_evidence(result: GateResult, components_dir: Path, project_root: Path) -> None:
    components_dir = Path(components_dir)
    report_roots = [components_dir / "reports", Path(project_root) / "reports"]
    axe_files: list[Path] = []
    visual_files: list[Path] = []
    for root in report_roots:
        if not root.is_dir():
            continue
        if (root / "axe").is_dir():
            axe_files.extend(sorted((root / "axe").glob("*.json")))
        if (root / "visual").is_dir():
            visual_files.extend(
                sorted(path for path in (root / "visual").rglob("*") if path.is_file())
            )
    if not visual_files:
        result.error(
            "G3-VISUAL-EVIDENCE",
            "缺少三料破坏性灌测截图（reports/visual/ 为空或不存在）",
            str(components_dir / "reports" / "visual"),
        )
    violations: list[str] = []
    for path in axe_files:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for violation in payload.get("violations", []) or []:
            impact = str(violation.get("impact", "")).lower()
            if impact in ("critical", "serious"):
                violations.append(f"{path.name}: {violation.get('id')} ({impact})")
    if not axe_files:
        result.error(
            "G3-AXE-EVIDENCE",
            "缺少 axe-core 扫描报告（reports/axe/*.json）",
            str(components_dir / "reports" / "axe"),
        )
    elif violations:
        result.error(
            "G3-AXE-VIOLATION",
            f"axe-core 存在 critical/serious 违规：{'; '.join(sorted(set(violations)))}",
            str(components_dir / "reports" / "axe"),
        )

    spec_files: list[Path] = []
    for root in (components_dir, Path(project_root)):
        for directory in ("tests", "e2e", "playwright"):
            candidate = root / directory
            if candidate.is_dir():
                spec_files.extend(sorted(candidate.rglob("*.spec.ts")))
                spec_files.extend(sorted(candidate.rglob("*.spec.js")))
        spec_files.extend(sorted(root.glob("playwright.config.*")))
    corpus = "\n".join(
        path.read_text(encoding="utf-8", errors="ignore")
        for path in dict.fromkeys(spec_files)
        if path.is_file()
    ).lower()
    if not spec_files:
        result.error(
            "G3-PLAYWRIGHT-MISSING",
            "未找到 Playwright 配置或 *.spec.ts 用例（三料破坏性灌测无法验收）",
            str(components_dir),
        )
    else:
        for label, markers in STRESS_MATERIALS:
            if not any(marker.lower() in corpus for marker in markers):
                result.error(
                    "G3-STRESS-MATERIAL",
                    f"Playwright 用例未覆盖破坏性测试料：{label}",
                    str(components_dir),
                )


def validate_gate_3(
    spec_dir: Path,
    components_dir: Path,
    project_root: Path,
    tier: str,
    run_commands: bool = True,
    component_filter: set[str] | None = None,
) -> GateResult:
    """Gate 3: flat layout, style cleanliness, registry drift, unit tests, a11y."""
    result = GateResult("3")
    components_dir = Path(components_dir)
    project_root = Path(project_root)
    components_root = components_dir / "src" / "components"

    if not components_root.is_dir():
        result.error("G3-LAYOUT", f"缺少组件目录：{components_root}", str(components_root))
        return result

    for directory in sorted(components_root.iterdir(), key=lambda item: item.name):
        if not directory.is_dir():
            result.error(
                "G3-LAYOUT",
                f"{components_root.name} 下只允许组件目录，发现散落文件 {directory.name}",
                str(components_root),
            )
            continue
        if component_filter and directory.name not in component_filter:
            continue
        for child in sorted(directory.iterdir(), key=lambda item: item.name):
            if child.is_dir():
                result.error(
                    "G3-LAYOUT",
                    f"{directory.name} 下禁嵌套子目录（组件资产必须同置，最多 2 层）：{child.name}",
                    str(directory),
                )
        source = directory / f"{directory.name}.vue"
        if not source.is_file():
            result.error(
                "G3-LAYOUT",
                f"组件目录 {directory.name} 缺少同名源码 {directory.name}.vue",
                str(directory),
            )

    cn_file = components_dir / "src" / "lib" / "cn.ts"
    if not cn_file.is_file():
        result.error("G3-CN-MISSING", "缺少 cn() 唯一实现 src/lib/cn.ts", str(cn_file))
    for path in sorted(components_dir.rglob("*.ts")):
        if "node_modules" in path.parts or path.resolve() == cn_file.resolve():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if re.search(r"(?:function\s+cn\s*\(|const\s+cn\s*=\s*(?:\(|function))", text):
            result.error(
                "G3-CN-DUPLICATE",
                f"cn() 只允许 src/lib/cn.ts 一份实现：{path}",
                str(path),
            )

    library = extract_library(components_dir)
    for error in library.errors:
        result.error("G3-LIBRARY", error, str(components_dir))

    meta_schema = _find_schema(Path(spec_dir), "component-meta")
    for component in library.components:
        if component_filter and component["name"] not in component_filter:
            continue
        if tier == "mvb" and component["name"] not in MVB_CORE_COMPONENTS:
            continue
        missing = []
        if not component.get("use_when"):
            missing.append("@useWhen")
        if not component.get("avoid_when"):
            missing.append("@avoidWhen")
        if not component.get("rules"):
            missing.append("@rules")
        if not component.get("do") or not component.get("dont"):
            missing.append("Do/Don't 样例")
        if missing:
            result.error(
                "G3-JSDOC",
                f"{component['name']} 缺少 {'、'.join(missing)}",
                component["path"],
            )
        meta_path = components_dir / "src" / "components" / component["name"] / f"{component['name']}.meta.json"
        if meta_path.is_file():
            meta, load_errors = _read_json(meta_path)
            if load_errors:
                for error in load_errors:
                    result.error("G3-META", error, str(meta_path))
            else:
                _validate_against_schema(
                    result,
                    meta,
                    meta_schema,
                    "G3-META-SCHEMA",
                    "未找到 component-meta.schema.json，跳过组件元数据 Schema 校验",
                )

    errors, warnings = check_library(components_dir)
    for error in errors:
        result.error("G3-REGISTRY", error, str(components_dir))
    for warning in warnings:
        result.warn("G3-REGISTRY", warning, str(components_dir))

    for source in _component_sources(components_dir, tier, component_filter):
        text = source.read_text(encoding="utf-8", errors="ignore")
        _check_static_cleanliness(result, source, text)
    for path in sorted(components_dir.rglob("*.css")):
        if "node_modules" in path.parts:
            continue
        clean = _strip_comments(path.read_text(encoding="utf-8", errors="ignore"))
        for match in HEX_COLOR_RE.finditer(clean):
            result.error("G3-HEX", f"{path.name}: 禁裸 #hex 色值 {match.group(0)}", str(path))
        for match in RGB_FUNC_RE.finditer(clean):
            result.error("G3-RGB", f"{path.name}: 禁裸 rgb() 色值 {match.group(0)}", str(path))
        for match in HSL_FUNC_RE.finditer(clean):
            result.error("G3-HSL", f"{path.name}: 禁裸 hsl() 色值 {match.group(0)}", str(path))
        for match in IMPORTANT_RE.finditer(clean):
            result.error("G3-IMPORTANT", f"{path.name}: 禁 !important", str(path))

    _check_playwright_evidence(result, components_dir, project_root)

    if run_commands:
        for script in ("typecheck", "test:unit"):
            try:
                proc = subprocess.run(
                    ["pnpm", script],
                    cwd=str(project_root),
                    capture_output=True,
                    text=True,
                    timeout=1800,
                )
            except OSError as exc:
                result.error("G3-PNPM", f"无法执行 pnpm {script}：{exc}", str(project_root))
                continue
            except subprocess.SubprocessError as exc:
                result.error("G3-PNPM", f"pnpm {script} 执行异常：{exc}", str(project_root))
                continue
            if proc.returncode != 0:
                result.error(
                    "G3-PNPM",
                    f"pnpm {script} 未通过（退出码 {proc.returncode}）",
                    str(project_root),
                )
    return result


# ---------------------------------------------------------------------------
# Gate 4 — lifecycle, exceptions, retirement and blind review evidence
# ---------------------------------------------------------------------------

DATE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
OCCURRENCE_RE = re.compile(
    r"(?:≥|>=|>|至少)\s*2\s*次|复现\s*(?:≥|>=|>|至少)\s*2|2\s*次\s*以上"
)


def _read_text(path: Path) -> str:
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="ignore")


def _exception_blocks(text: str) -> list[list[str]]:
    blocks: list[list[str]] = []
    current: list[str] = []
    for line in text.splitlines():
        if line.strip():
            current.append(line.strip())
        else:
            if current:
                blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    return blocks


def _review_reports(notes_dir: Path) -> tuple[list[tuple[Path, dict]], list[str]]:
    """Load the structured review reports (JSON files and JSON blocks in markdown)."""
    reports: list[tuple[Path, dict]] = []
    errors: list[str] = []
    if not notes_dir.is_dir():
        return reports, errors
    for path in sorted(notes_dir.iterdir(), key=lambda item: item.name):
        if not path.is_file():
            continue
        payloads: list[Any] = []
        if path.suffix == ".json":
            payload, load_errors = _read_json(path)
            if load_errors:
                errors.extend(load_errors)
                continue
            payloads.append(payload)
        else:
            text = path.read_text(encoding="utf-8", errors="ignore")
            for block in re.findall(r"```json\s*([\s\S]*?)```", text):
                try:
                    payloads.append(json.loads(block))
                except json.JSONDecodeError as exc:
                    errors.append(f"{path}: 内嵌 JSON 解析失败：{exc}")
        for payload in payloads:
            if isinstance(payload, dict):
                reports.append((path, payload))
    return reports, errors


def validate_gate_4(
    spec_dir: Path, components_dir: Path, mode: str = "bootstrap"
) -> GateResult:
    """Gate 4: draft hiding, deprecated invisibility, exception settlement, blind review."""
    result = GateResult("4")
    spec_dir = Path(spec_dir)
    components_dir = Path(components_dir)

    registry_path = components_dir / "registry.json"
    registry, registry_errors = load_registry(registry_path)
    for error in registry_errors:
        result.error("G4-REGISTRY", error, str(registry_path))

    components = registry.get("components") or []
    by_name = {
        str(item.get("name", "")): item
        for item in components
        if isinstance(item, dict)
    }
    index_text = _read_text(components_dir / "ui-index.md")
    index_source = components_dir / "ui-index.md"
    export_text = _read_text(components_dir / "src" / "index.ts")

    for name, component in sorted(by_name.items()):
        status = str(component.get("status", "")).lower()
        if status in ("draft", "candidate"):
            result.error(
                "G4-DRAFT-EXPORTED",
                f"未批准草稿 {name}（status={status}）混入可消费导出",
                str(registry_path),
            )
            if name in export_text:
                result.error(
                    "G4-DRAFT-EXPORTED",
                    f"未批准草稿 {name} 被 src/index.ts 导出",
                    str(components_dir / "src" / "index.ts"),
                )
        if status == "deprecated":
            if name in index_text:
                result.error(
                    "G4-DEPRECATED-VISIBLE",
                    f"deprecated 组件 {name} 仍出现在 ui-index.md，检索必须隐身",
                    str(index_source),
                )
            hits = search(registry, name, None, 50)
            if any(str(item.get("name", "")) == name for item in hits):
                result.error(
                    "G4-DEPRECATED-VISIBLE",
                    f"deprecated 组件 {name} 仍会被 ui_search 命中",
                    str(registry_path),
                )
            component_found, _message = get_component(registry, name)
            if component_found is not None:
                result.error(
                    "G4-DEPRECATED-VISIBLE",
                    f"deprecated 组件 {name} 仍可被 ui_get 取回",
                    str(registry_path),
                )
        if status == "archived":
            result.error(
                "G4-ARCHIVED-REGISTERED",
                f"archived 组件 {name} 必须从 registry.json 正式移除（仅保留墓碑）",
                str(registry_path),
            )

    exceptions_path = components_dir / "exceptions.md"
    exceptions_text = _read_text(exceptions_path)
    if not exceptions_text.strip():
        result.error("G4-EXCEPTIONS-MISSING", "缺少 3 行例外探针文件 exceptions.md", str(exceptions_path))
    else:
        review_text = "\n".join(
            _read_text(path) for path in sorted((spec_dir / "review-notes").glob("*"))
            if path.is_file()
        )
        ledger_text = _read_text(components_dir / "retired-ledger.md")
        today = _dt.date.today()
        for block in _exception_blocks(exceptions_text):
            joined = " ".join(block)
            if not any(
                keyword in joined for keyword in ("缺口", "不变量", "突破", "转正", "有效期")
            ):
                continue
            missing_parts = []
            if "缺口" not in joined:
                missing_parts.append("触发缺口")
            if "不变量" not in joined and "突破" not in joined:
                missing_parts.append("临时突破与死守不变量")
            if "范围" not in joined and "转正" not in joined and "到期" not in joined:
                missing_parts.append("适用范围与转正阈值")
            if missing_parts:
                result.error(
                    "G4-EXCEPTION-FORMAT",
                    f"例外探针记录缺少 {('、'.join(missing_parts))}：{joined[:60]}",
                    str(exceptions_path),
                )
            dates = [match.group(0) for match in DATE_RE.finditer(joined)]
            if not dates:
                result.error(
                    "G4-EXCEPTION-EXPIRY",
                    f"例外探针记录缺少有效期日期：{joined[:60]}",
                    str(exceptions_path),
                )
                continue
            first_date = _dt.date.fromisoformat(dates[0])
            last_date = _dt.date.fromisoformat(dates[-1])
            settled = any(
                marker in joined
                for marker in ("已转正", "已归档", "已结算", "完成转正", "转正完成")
            )
            promoted = settled or _promoted(joined, ledger_text, review_text)
            if OCCURRENCE_RE.search(joined) and (today - first_date).days >= 30 and not promoted:
                result.error(
                    "G4-EXCEPTION-PROMOTION",
                    f"例外 30 天内复现 ≥ 2 次但未转正/归档：{joined[:60]}",
                    str(exceptions_path),
                )
            if last_date < today and not promoted:
                result.error(
                    "G4-EXCEPTION-OVERDUE",
                    f"例外已超期（{last_date.isoformat()}）但未转正/归档：{joined[:60]}",
                    str(exceptions_path),
                )

    ledger_path = components_dir / "retired-ledger.md"
    ledger_text = _read_text(ledger_path)
    if not ledger_text.strip():
        result.error("G4-LEDGER-MISSING", "缺少退役墓碑文件 retired-ledger.md", str(ledger_path))
    else:
        for line in ledger_text.splitlines():
            stripped = line.strip()
            if not stripped.startswith("|"):
                continue
            cells = [cell.strip() for cell in stripped.strip("|").split("|")]
            if len(cells) != 4:
                continue
            if set(cells[0]) <= set("-: "):
                continue
            name = cells[0].replace("`", "").strip()
            if not name or name in ("组件名", "component", "name"):
                continue
            if not cells[1] or not cells[2]:
                result.error(
                    "G4-LEDGER-ROW",
                    f"退役墓碑 {name} 缺少原因或替代方案",
                    str(ledger_path),
                )
            if name in by_name:
                result.error(
                    "G4-LEDGER-STALE",
                    f"已归档组件 {name} 仍在 registry.json 中",
                    str(ledger_path),
                )

    notes_dir = spec_dir / "review-notes"
    reports, report_errors = _review_reports(notes_dir)
    for error in report_errors:
        result.error("G4-REVIEW-PARSE", error, str(notes_dir))

    review_schema = _find_schema(spec_dir, "review-report")
    phases: list[str] = []
    if not reports:
        result.error(
            "G4-REVIEW-MISSING",
            "缺少结构化盲审报告（spec/review-notes/ 下无 .json 报告或内嵌 JSON 报告）",
            str(notes_dir),
        )
    for path, payload in reports:
        _validate_against_schema(
            result,
            payload,
            review_schema,
            "G4-REVIEW-SCHEMA",
            "未找到 review-report.schema.json，跳过盲审报告 Schema 校验",
        )
        blind_context = payload.get("blind_context")
        phase = str(blind_context.get("phase", "")) if isinstance(blind_context, dict) else ""
        phases.append(phase)
        blocking = payload.get("blocking")
        if isinstance(blocking, int) and blocking > 0:
            result.error(
                "G4-CONFIRMER-OPEN",
                f"报告 {path.name} 仍有 {blocking} 个未关闭阻塞项（必须经 confirmer 复现并清零）",
                str(path),
            )
        for index, finding in enumerate(payload.get("findings", []) or []):
            if not isinstance(finding, dict):
                continue
            if finding.get("severity") != "blocking":
                continue
            status = str(finding.get("status", ""))
            if status not in TERMINAL_FINDING_STATUS:
                result.error(
                    "G4-CONFIRMER-OPEN",
                    f"报告 {path.name} 的阻塞级 Finding[{index}] 状态为 {status!r}，必须 verified 后修复或经批准豁免",
                    str(path),
                )
        if phase == "first_take":
            if isinstance(blind_context, dict) and (
                blind_context.get("read_author_explanation") is not False
                or blind_context.get("read_source_code") is not False
            ):
                result.error(
                    "G4-BLIND-FIRST-TAKE",
                    f"报告 {path.name} 声明为第一阶段无题解盲审，但已读取作者解释或源码",
                    str(path),
                )

    if "first_take" not in phases:
        result.error(
            "G4-BLIND-FIRST-TAKE",
            "审查记录缺少第一阶段无题解独立感知（blind_context.phase = first_take）",
            str(notes_dir),
        )
    if "adoption" not in phases:
        result.error(
            "G4-ADOPTION",
            "审查记录缺少非原作者消费盲测（blind_context.phase = adoption）",
            str(notes_dir),
        )
    if "fresh_final" not in phases:
        replaced = False
        for path, payload in reports:
            for replacement in payload.get("gate_replacements", []) or []:
                if isinstance(replacement, dict) and str(replacement.get("gate")) == "4":
                    replaced = True
        if mode == "iterate" and replaced:
            result.warn(
                "G4-ALTERNATIVE-ACCEPTANCE",
                "iterate 快车道以替代验收承担 Gate 4，须在审查短说明中如实标注",
                str(notes_dir),
            )
        else:
            result.error(
                "G4-FRESH-FINAL",
                "缺少盲审终审签收（blind_context.phase = fresh_final，由未看过旧稿的新实例执行）",
                str(notes_dir),
            )
    return result


def _promoted(block_text: str, ledger_text: str, review_text: str) -> bool:
    """Heuristic: the exception has been promoted or archived somewhere."""
    for token in re.findall(r"\bUi[A-Za-z0-9]+\b", block_text):
        if token in ledger_text:
            return True
        if token in review_text and "转正" in review_text:
            return True
    return False


# ---------------------------------------------------------------------------
# Gate 5 — publication consistency
# ---------------------------------------------------------------------------

ASSET_ROWS = ("ui-spec", "component-library")
EVIDENCE_EXTENSIONS = (
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".svg",
    ".json",
    ".md",
    ".ts",
    ".tsx",
    ".vue",
    ".css",
    ".html",
    ".txt",
    ".csv",
    ".pdf",
)


def _parse_asset_board(text: str) -> tuple[dict[str, str], list[str]]:
    rows: dict[str, str] = {}
    errors: list[str] = []
    seen: set[str] = set()
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if len(cells) < 3:
            continue
        if cells[0] in ("asset", "---", "---:") or set(cells[0]) <= set("-: "):
            continue
        name = cells[0]
        path = cells[2].strip().strip("`").rstrip("/")
        if name in seen:
            errors.append(f"[ASSETS] 重复登记的资产行：{name}")
            continue
        seen.add(name)
        rows[name] = path
    return rows, errors


def _evidence_exists(candidate: str, bases: tuple[Path, ...]) -> bool:
    for base in bases:
        if (base / candidate).exists():
            return True
        if (base / Path(candidate).name).exists():
            return True
    return False


def validate_gate_5(
    project_root: Path, spec_dir: Path, components_dir: Path
) -> GateResult:
    """Gate 5: board rows, asset directories and named evidence files."""
    result = GateResult("5")
    project_root = Path(project_root)
    spec_dir = Path(spec_dir)
    components_dir = Path(components_dir)
    board_path = project_root / "ASSETS.md"
    if not board_path.is_file():
        result.error("G5-BOARD-MISSING", f"缺少资产看板 {board_path}", str(board_path))
        return result
    rows, errors = _parse_asset_board(board_path.read_text(encoding="utf-8"))
    for error in errors:
        result.error("G5-BOARD", error, str(board_path))
    for name in ASSET_ROWS:
        if name not in rows:
            result.error(
                "G5-BOARD-ROW",
                f"资产看板缺少 {name} 行（两行必须始终登记）",
                str(board_path),
            )
            continue
        relative = rows[name]
        directory = project_root / relative
        if not directory.is_dir():
            result.error(
                "G5-ASSET-DIR",
                f"{name} 指向的目录不存在：{relative}",
                str(directory),
            )
        elif not any(path.is_file() for path in directory.rglob("*")):
            result.error(
                "G5-ASSET-EMPTY",
                f"{name} 指向的目录为空：{relative}",
                str(directory),
            )

    for name in ("registry.json", "ui-index.md"):
        path = components_dir / name
        if not path.is_file():
            result.error("G5-ARTEFACT", f"缺少 {name}", str(path))
        elif path.stat().st_size == 0:
            result.error("G5-ARTEFACT", f"{name} 为空文件", str(path))

    bases = (project_root, spec_dir, components_dir)
    notes_dir = spec_dir / "review-notes"
    if notes_dir.is_dir():
        for note in sorted(notes_dir.iterdir(), key=lambda item: item.name):
            if not note.is_file():
                continue
            text = note.read_text(encoding="utf-8", errors="ignore")
            candidates = re.findall(r"`([^`\n]+)`", text)
            try:
                payload = json.loads(text)
            except json.JSONDecodeError:
                payload = None
            if isinstance(payload, dict):
                candidates.extend(
                    str(item) for item in payload.get("artifacts", []) or []
                )
            for candidate in candidates:
                token = candidate.strip()
                if "/" not in token or not token.endswith(EVIDENCE_EXTENSIONS):
                    continue
                if token.startswith("http"):
                    continue
                if not _evidence_exists(token, bases):
                    result.error(
                        "G5-EVIDENCE-MISSING",
                        f"审查短说明点名的证据文件不存在：{token}",
                        str(note),
                    )
    return result


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

GATES = {
    "0": lambda args: validate_gate_0(Path(args.spec_dir)),
    "1": lambda args: validate_gate_1(Path(args.spec_dir), args.tier),
    "2": lambda args: validate_gate_2(Path(args.spec_dir), Path(args.components_dir), args.tier),
    "2-diff": lambda args: validate_gate_2_diff(
        Path(args.project_root),
        Path(args.spec_dir),
        Path(args.components_dir),
        args.baseline_ref,
        args.mode,
        allow_major=args.allow_major,
    ),
    "3": lambda args: validate_gate_3(
        Path(args.spec_dir),
        Path(args.components_dir),
        Path(args.project_root),
        args.tier,
        run_commands=not args.skip_commands,
        component_filter=set(filter(None, args.components.split(","))) if args.components else None,
    ),
    "4": lambda args: validate_gate_4(
        Path(args.spec_dir), Path(args.components_dir), args.mode
    ),
    "5": lambda args: validate_gate_5(
        Path(args.project_root), Path(args.spec_dir), Path(args.components_dir)
    ),
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Deterministic Gate 0 ~ Gate 5 validator for agentic-ui-system."
    )
    parser.add_argument(
        "--gate",
        required=True,
        choices=["0", "1", "2", "2-diff", "3", "4", "5"],
        help="要执行的门禁",
    )
    parser.add_argument("--project-root", default=".", help="目标项目根目录")
    parser.add_argument("--spec-dir", default="ui-system/spec", help="规范目录")
    parser.add_argument("--components-dir", default="ui-system/components", help="组件库目录")
    parser.add_argument("--tier", choices=list(TIERS), default="standard", help="三阶分级切片")
    parser.add_argument("--mode", choices=list(MODES), default="bootstrap", help="运行模式")
    parser.add_argument(
        "--baseline-ref",
        default="HEAD",
        help="Gate 2-Diff 的 Git ref 或快照目录（相对项目根，包含 ui-system/spec/）",
    )
    parser.add_argument(
        "--allow-major",
        action="store_true",
        help="Gate 2-Diff 在已获 ESCI0 人工批准后放行 R3 破坏性变更",
    )
    parser.add_argument(
        "--components",
        default="",
        help="Gate 3 限定检查的组件名（逗号分隔）；留空检查 tier 全量范围",
    )
    parser.add_argument("--out", default=None, help="把报告写入指定 JSON 文件")
    parser.add_argument(
        "--skip-commands",
        action="store_true",
        help="Gate 3 跳过 pnpm typecheck / test:unit（用于无运行时环境的校验）",
    )
    args = parser.parse_args(argv)

    result = GATES[args.gate](args)

    for finding in result.errors:
        location = f" ({finding.path})" if finding.path else ""
        print(f"[GATE {result.gate}][ERROR] {finding.code}: {finding.message}{location}", file=sys.stderr)
    for finding in result.warnings:
        location = f" ({finding.path})" if finding.path else ""
        print(f"[GATE {result.gate}][WARN] {finding.code}: {finding.message}{location}")

    report = {
        "gate": result.gate,
        "mode": args.mode,
        "tier": args.tier,
        "project_root": str(Path(args.project_root).resolve()),
        "spec_dir": str(Path(args.spec_dir).resolve()),
        "components_dir": str(Path(args.components_dir).resolve()),
        "status": "fail" if result.failed else "pass",
        "errors": [finding.as_dict() for finding in result.errors],
        "warnings": [finding.as_dict() for finding in result.warnings],
    }
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    if result.failed:
        print(f"GATE {result.gate} FAIL — {len(result.errors)} 个硬违规", file=sys.stderr)
        return 1
    print(f"GATE {result.gate} PASS — {len(result.warnings)} 条告警")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
