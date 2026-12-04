#!/usr/bin/env python3
"""Deterministic W3C DTCG token compiler for agentic-ui-system.

Reads the single source of truth (``<spec-dir>/tokens/**``) and compiles three
artefacts into ``<spec-dir>/dist/tokens/``:

* ``tokens.css``          runtime multi-dimension CSS variables
* ``tailwind-theme.css``  Tailwind v4 ``@theme inline`` mapping
* ``tokens.ts``           TypeScript constants and union types

The compiler is deterministic: the same inputs always produce byte-identical
outputs, so ``--check`` can prove zero drift in CI.

Usage:
    python3 scripts/token_compiler.py --spec-dir ui-system/spec --tier standard
    python3 scripts/token_compiler.py --spec-dir ui-system/spec --tier standard --check

Zero external dependencies (Python 3.9+ stdlib only).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

TIERS = ("mvb", "standard", "scale")

DTCG_TYPES = {
    "color",
    "dimension",
    "fontFamily",
    "fontWeight",
    "duration",
    "cubicBezier",
    "number",
    "strokeStyle",
    "border",
    "transition",
    "shadow",
    "gradient",
    "typography",
    "fontDimensionality",
    "other",
}

ALIAS_CURLY = re.compile(r"^\{([^{}]+)\}$")
HEX_COLOR = re.compile(r"^#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
RGB_FUNC = re.compile(r"^rgba?\(([^)]*)\)$")
HSL_FUNC = re.compile(r"^hsla?\(([^)]*)\)$")

#: Primitive values are resolved into Semantic outputs and never emitted as
#: public CSS variables, keeping the runtime surface limited to decisions.
PRIMITIVE_VAR_PREFIX = "--ui-primitive-"
SEMANTIC_VAR_PREFIX = "--ui-"

#: Tailwind theme prefix mapping (token path prefix -> tailwind variable prefix).
TAILWIND_PREFIX_MAP: dict[str, str] = {
    "radius": "--radius-",
    "space": "--spacing-",
    "control": "--control-",
    "shadow": "--shadow-",
    "duration": "--duration-",
    "easing": "--ease-",
    "zIndex": "--z-index-",
    "font.size": "--text-",
    "font.family": "--font-",
    "font.weight": "--font-weight-",
    "font.lineHeight": "--leading-",
}

#: Lossless-short Tailwind aliases for the canonical semantic colour paths.
TAILWIND_COLOR_ALIAS_RULES: tuple[tuple[str, str], ...] = (
    ("bg.", ""),
    ("status.", ""),
    ("accent.primary.", "accent-"),
)


class TokenCompileError(Exception):
    """Raised for unrecoverable compiler problems."""


@dataclass(frozen=True)
class TokenDef:
    """One flattened DTCG token.

    ``path`` is the CSS naming path (without the density / intensity variant),
    ``variant`` carries the variant axis value for those two dimensions.
    """

    path: str
    type: str | None
    value: Any
    description: str
    source: str
    variant: str = ""


@dataclass
class TokenFile:
    """One token source file plus its classification."""

    rel: str
    kind: str
    dimension: str
    defs: dict[str, TokenDef] = field(default_factory=dict)
    resolved: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# colour maths (WCAG 2.1)
# ---------------------------------------------------------------------------


def _clamp01(value: float) -> float:
    return 0.0 if value < 0.0 else 1.0 if value > 1.0 else value


def _parse_component(token: str) -> float:
    token = token.strip()
    if token.endswith("%"):
        return _clamp01(float(token[:-1]) / 100.0)
    return _clamp01(float(token) / 255.0)


def _hue_to_rgb(p: float, q: float, t: float) -> float:
    if t < 0:
        t += 1
    if t > 1:
        t -= 1
    if t < 1 / 6:
        return p + (q - p) * 6 * t
    if t < 1 / 2:
        return q
    if t < 2 / 3:
        return p + (q - p) * (2 / 3 - t) * 6
    return p


def parse_color(value: Any) -> tuple[float, float, float] | None:
    """Parse a CSS colour literal into sRGB components in ``0..1``.

    Returns ``None`` when the value is not a colour literal (aliases are
    resolved before this function is called).
    """
    if not isinstance(value, str):
        return None
    text = value.strip()
    if HEX_COLOR.match(text):
        hexpart = text[1:]
        if len(hexpart) in (3, 4):
            hexpart = "".join(ch * 2 for ch in hexpart)
        r = int(hexpart[0:2], 16)
        g = int(hexpart[2:4], 16)
        b = int(hexpart[4:6], 16)
        return (r / 255.0, g / 255.0, b / 255.0)
    rgb_match = RGB_FUNC.match(text)
    if rgb_match:
        body = rgb_match.group(1).replace("/", " ").replace(",", " ")
        parts = body.split()
        if len(parts) >= 3:
            try:
                return (
                    _parse_component(parts[0]),
                    _parse_component(parts[1]),
                    _parse_component(parts[2]),
                )
            except ValueError:
                return None
        return None
    hsl_match = HSL_FUNC.match(text)
    if hsl_match:
        body = hsl_match.group(1).replace("/", " ").replace(",", " ")
        parts = body.split()
        if len(parts) >= 3:
            try:
                hue = (float(parts[0].rstrip("deg")) % 360.0) / 360.0
                sat = _clamp01(float(parts[1].rstrip("%")) / 100.0)
                light = _clamp01(float(parts[2].rstrip("%")) / 100.0)
            except ValueError:
                return None
            if sat == 0:
                return (light, light, light)
            q = light * (1 + sat) if light < 0.5 else light + sat - light * sat
            p = 2 * light - q
            return (
                _hue_to_rgb(p, q, hue + 1 / 3),
                _hue_to_rgb(p, q, hue),
                _hue_to_rgb(p, q, hue - 1 / 3),
            )
    return None


def relative_luminance(rgb: tuple[float, float, float]) -> float:
    """WCAG 2.1 relative luminance."""

    def channel(value: float) -> float:
        if value <= 0.04045:
            return value / 12.92
        return ((value + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(component) for component in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(
    foreground: tuple[float, float, float], background: tuple[float, float, float]
) -> float:
    """WCAG 2.1 contrast ratio between two sRGB colours."""
    lum_fg = relative_luminance(foreground)
    lum_bg = relative_luminance(background)
    lighter = max(lum_fg, lum_bg)
    darker = min(lum_fg, lum_bg)
    return (lighter + 0.05) / (darker + 0.05)


# ---------------------------------------------------------------------------
# DTCG loading and reference resolution
# ---------------------------------------------------------------------------


def _flatten_document(
    document: Any, rel: str, variant_axis: bool = False
) -> tuple[dict[str, TokenDef], list[str]]:
    """Flatten one DTCG document into ``lookup path -> TokenDef``.

    ``variant_axis`` documents (``semantic.density`` / ``semantic.intensity``)
    use their **top level keys as the variant axis**::

        { "compact": { "control": { "height": { "$value": "28px" } } } }

    The lookup path then carries the variant (``compact.control.height``) while
    the CSS naming path stays variant free (``control.height``).
    """
    errors: list[str] = []
    found: dict[str, TokenDef] = {}

    def walk(node: Any, path: str, group_type: str | None, variant: str) -> None:
        if not isinstance(node, dict):
            errors.append(f"[{rel}] token 节点必须是对象：{path or '<root>'}")
            return
        if "$value" in node:
            node_type = node.get("$type") or group_type
            lookup = f"{variant}.{path}" if variant and path else (variant or path)
            found[lookup] = TokenDef(
                path=path or variant,
                type=node_type if isinstance(node_type, str) else None,
                value=node["$value"],
                description=str(node.get("$description", "") or ""),
                source=rel,
                variant=variant,
            )
            return
        next_type = node.get("$type") if isinstance(node.get("$type"), str) else group_type
        for key, child in node.items():
            if key.startswith("$"):
                continue
            child_path = f"{path}.{key}" if path else key
            walk(child, child_path, next_type, variant)

    if variant_axis:
        for key, child in document.items():
            if key.startswith("$"):
                continue
            walk(child, "", None, key)
    else:
        walk(document, "", None, "")
    return found, errors


def _classify(rel: str) -> tuple[str, str]:
    """Return ``(kind, dimension)`` for a token file path."""
    name = Path(rel).name
    stem = name
    if stem.endswith(".tokens.json"):
        stem = stem[: -len(".tokens.json")]
    elif stem.endswith(".json"):
        stem = stem[: -len(".json")]
    if stem.startswith("semantic."):
        dim = stem[len("semantic.") :]
        if dim in ("intensity", "density"):
            return dim, dim
        return "mode", dim
    if stem.startswith("primitive"):
        return "primitive", "primitive"
    if stem.startswith("component"):
        return "component", "component"
    if "brands" in Path(rel).parts:
        return "brand", stem
    return "unknown", stem


def _parse_ref(ref: str) -> tuple[str | None, str]:
    """Split a DTCG reference into ``(file or None, dotted path)``."""
    text = ref.strip()
    if "#" in text:
        file_part, _, pointer = text.partition("#")
    else:
        file_part, pointer = "", text
    pointer = pointer.lstrip("/")
    path = pointer.replace("/", ".") if pointer else ""
    return (file_part or None), path


class TokenUniverse:
    """All token files of one spec directory plus the reference resolver."""

    def __init__(self, files: list[TokenFile], errors: list[str] | None = None) -> None:
        self.files = files
        self.errors: list[str] = list(errors or [])
        self.by_key: dict[tuple[str, str], TokenDef] = {}
        self.by_path: dict[str, list[TokenDef]] = {}
        for token_file in self.files:
            for path, definition in token_file.defs.items():
                self.by_key[(token_file.rel, path)] = definition
                self.by_path.setdefault(path, []).append(definition)

    # -- lookup helpers -------------------------------------------------
    def _match_file(self, rel_hint: str | None) -> str | None:
        if not rel_hint:
            return None
        hint = rel_hint.replace("\\", "/").lstrip("./")
        candidates = [token_file.rel for token_file in self.files]
        for candidate in candidates:
            if candidate == hint:
                return candidate
        for candidate in candidates:
            if candidate.endswith("/" + hint) or Path(candidate).name == hint:
                return candidate
        return None

    def _lookup(self, rel: str, path: str) -> TokenDef | None:
        return self.by_key.get((rel, path))

    def _global_lookup(self, path: str, prefer_rel: str) -> TokenDef | None:
        """Find a token by path when the alias is not defined in the same file."""
        same_file = self.by_key.get((prefer_rel, path))
        if same_file is not None:
            return same_file
        candidates = self.by_path.get(path) or []
        if not candidates:
            return None
        order = {"primitive": 0, "component": 1, "mode": 2}
        ranked = sorted(
            candidates,
            key=lambda item: (order.get(self._kind_of(item.source), 9), item.source),
        )
        return ranked[0]

    def _kind_of(self, rel: str) -> str:
        for token_file in self.files:
            if token_file.rel == rel:
                return token_file.kind
        return "unknown"

    # -- resolution -----------------------------------------------------
    def resolve(self, rel: str, path: str, stack: list[tuple[str, str]] | None = None):
        """Resolve one token to its literal value.

        Returns ``(value, errors)``. A reference cycle yields ``(None, errors)``.
        """
        stack = stack or []
        key = (rel, path)
        if key in stack:
            cycle = " -> ".join(f"{item[0]}#{item[1]}" for item in stack + [key])
            return None, [f"[TOKENS] 检测到引用环：{cycle}"]
        definition = self._lookup(rel, path)
        if definition is None:
            definition = self._global_lookup(path, rel)
            if definition is None:
                return None, [f"[TOKENS] 未登记的 token 引用：{rel}#{path}"]
            rel = definition.source
        return self._resolve_value(definition, stack + [key])

    def _resolve_value(self, definition: TokenDef, stack: list[tuple[str, str]]):
        value = definition.value
        if isinstance(value, dict):
            ref = value.get("$ref") if "$ref" in value else value.get("ref")
            if isinstance(ref, str):
                target_file, target_path = _parse_ref(ref)
                target_rel = self._match_file(target_file) or definition.source
                if not target_path:
                    return value, []
                return self.resolve(target_rel, target_path, stack)
        if isinstance(value, str):
            alias = ALIAS_CURLY.match(value.strip())
            if alias:
                return self.resolve(definition.source, alias.group(1).strip(), stack)
        return value, []

    def resolve_all(self) -> list[str]:
        """Resolve every token of every file. Returns the error list."""
        errors: list[str] = []
        for token_file in self.files:
            token_file.resolved = {}
            for path in sorted(token_file.defs):
                value, current = self.resolve(token_file.rel, path)
                token_file.resolved[path] = value
                errors.extend(current)
        # de-duplicate while preserving order
        seen: set[str] = set()
        unique: list[str] = []
        for message in errors:
            if message not in seen:
                seen.add(message)
                unique.append(message)
        return unique

    # -- grouped views --------------------------------------------------
    def by_kind(self) -> dict[str, dict[str, dict[str, Any]]]:
        """Return ``kind -> dimension -> css path -> value``.

        ``density`` and ``intensity`` files are grouped by their variant axis
        instead of by file, every other kind by file dimension.
        """
        grouped: dict[str, dict[str, dict[str, Any]]] = {}
        for token_file in self.files:
            bucket = grouped.setdefault(token_file.kind, {})
            if token_file.kind in ("density", "intensity"):
                for lookup_key, definition in token_file.defs.items():
                    bucket.setdefault(definition.variant, {})[definition.path] = token_file.resolved.get(
                        lookup_key
                    )
            else:
                bucket[token_file.dimension] = {
                    definition.path: token_file.resolved.get(lookup_key)
                    for lookup_key, definition in token_file.defs.items()
                }
        return grouped

    def primitive_values(self) -> dict[str, Any]:
        for token_file in self.files:
            if token_file.kind == "primitive":
                return dict(token_file.resolved)
        return {}

    def mode_names(self) -> list[str]:
        names: list[str] = []
        for token_file in self.files:
            if token_file.kind == "mode" and token_file.dimension not in names:
                names.append(token_file.dimension)
        return sorted(names)

    def dimension_values(self, kind: str) -> dict[str, dict[str, Any]]:
        result: dict[str, dict[str, Any]] = {}
        for token_file in self.files:
            if token_file.kind == kind:
                result[token_file.dimension] = dict(token_file.resolved)
        return result


def load_universe(spec_dir: Path) -> TokenUniverse:
    """Load every token file below ``<spec_dir>/tokens``."""
    tokens_dir = Path(spec_dir) / "tokens"
    errors: list[str] = []
    files: list[TokenFile] = []
    if not tokens_dir.is_dir():
        return TokenUniverse([], [f"[TOKENS] 缺少 Token 源目录：{tokens_dir}"])
    candidates = sorted(
        path
        for path in tokens_dir.rglob("*.json")
        if path.is_file() and not path.name.endswith(".schema.json")
    )
    for path in candidates:
        rel = path.relative_to(spec_dir).as_posix()
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"[{rel}] JSON 解析失败：{exc}")
            continue
        if not isinstance(document, dict):
            errors.append(f"[{rel}] Token 文档根节点必须是对象")
            continue
        kind, dimension = _classify(rel)
        defs, flatten_errors = _flatten_document(document, rel, kind in ("density", "intensity"))
        errors.extend(flatten_errors)
        files.append(TokenFile(rel=rel, kind=kind, dimension=dimension, defs=defs))
    universe = TokenUniverse(files, errors)
    errors.extend(universe.resolve_all())
    universe.errors = list(dict.fromkeys(errors))
    return universe


def _is_alias(value: Any) -> bool:
    """True when the value is a reference to another token instead of a literal."""
    if isinstance(value, dict):
        return "$ref" in value or "ref" in value
    if isinstance(value, str):
        return bool(ALIAS_CURLY.match(value.strip()))
    return False


def validate_dtcg_structure(universe: TokenUniverse) -> list[str]:
    """Structural DTCG validation: known ``$type`` and typed ``$value``."""
    errors: list[str] = []
    for token_file in universe.files:
        for path, definition in sorted(token_file.defs.items()):
            if definition.type and definition.type not in DTCG_TYPES:
                errors.append(
                    f"[{token_file.rel}] {path}: 未知 $type {definition.type!r}"
                )
                continue
            if definition.value is None:
                errors.append(f"[{token_file.rel}] {path}: $value 不能为空")
                continue
            if (
                definition.type == "color"
                and not _is_alias(definition.value)
                and parse_color(definition.value) is None
            ):
                errors.append(
                    f"[{token_file.rel}] {path}: color 类型要求 #hex / rgb() / hsl() 字面量，当前为 {definition.value!r}"
                )
            elif definition.type == "dimension":
                if not isinstance(definition.value, (str, int, float)):
                    errors.append(f"[{token_file.rel}] {path}: dimension 类型要求长度字面量")
            elif definition.type == "duration":
                if not isinstance(definition.value, str) or not re.search(r"(ms|s)$", definition.value.strip()):
                    errors.append(f"[{token_file.rel}] {path}: duration 类型要求 ms/s 字面量")
            elif definition.type == "number":
                if not isinstance(definition.value, (int, float)) or isinstance(definition.value, bool):
                    errors.append(f"[{token_file.rel}] {path}: number 类型要求数值")
            elif definition.type == "fontWeight":
                if isinstance(definition.value, bool) or not (
                    isinstance(definition.value, (int, float))
                    or (isinstance(definition.value, str) and definition.value.strip() in {"normal", "bold"})
                ):
                    errors.append(f"[{token_file.rel}] {path}: fontWeight 类型要求 100-900 或 normal/bold")
    return errors


def find_unregistered_literal_colors(universe: TokenUniverse) -> list[str]:
    """Semantic / component layers must not hard-code unregistered colours.

    A literal colour is allowed only when the very same literal is registered
    as a primitive token value.
    """
    primitive_colors: set[str] = set()
    for token_file in universe.files:
        if token_file.kind != "primitive":
            continue
        for value in token_file.resolved.values():
            if isinstance(value, str):
                primitive_colors.add(value.strip().lower())
    errors: list[str] = []
    for token_file in universe.files:
        if token_file.kind not in ("mode", "density", "intensity", "component", "brand"):
            continue
        for path, value in sorted(token_file.resolved.items()):
            if not isinstance(value, str):
                continue
            if parse_color(value) is None:
                continue
            if value.strip().lower() in primitive_colors:
                continue
            errors.append(
                f"[{token_file.rel}] {path}: Semantic 层禁裸写未登记色值 {value!r}（请引用 Primitive token）"
            )
    return errors


# ---------------------------------------------------------------------------
# compilation
# ---------------------------------------------------------------------------


def css_var_name(path: str, kind: str) -> str:
    prefix = PRIMITIVE_VAR_PREFIX if kind == "primitive" else SEMANTIC_VAR_PREFIX
    return prefix + path.replace(".", "-")


def css_value(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return str(value)
    if isinstance(value, list):
        return ", ".join(css_value(item) for item in value)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


def _ts_literal(value: Any) -> str:
    if isinstance(value, str):
        escaped = value.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n")
        return f"'{escaped}'"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _tailwind_variable(path: str, is_color: bool) -> str | None:
    if is_color:
        return "--color-" + path.replace(".", "-")
    for prefix, tailwind_prefix in TAILWIND_PREFIX_MAP.items():
        if path == prefix or path.startswith(prefix + "."):
            return tailwind_prefix + path[len(prefix) :].replace(".", "-")
    return None


def _tailwind_alias(path: str) -> str | None:
    for prefix, replacement in TAILWIND_COLOR_ALIAS_RULES:
        if path.startswith(prefix) and path.count(".") == prefix.count("."):
            return "--color-" + replacement + path[len(prefix) :].replace(".", "-")
    return None


def _default_dimension(values: dict[str, dict[str, Any]], preferred: str) -> str | None:
    if preferred in values:
        return preferred
    for name in sorted(values):
        return name
    return None


def _render_block(
    lines: list[str], selector: str, comment: str, variables: dict[str, Any]
) -> None:
    lines.append(f"{selector} {{")
    lines.append(f"  /* {comment} */")
    for name in sorted(variables):
        lines.append(f"  {name}: {css_value(variables[name])};")
    lines.append("}")


def build_tokens_css(universe: TokenUniverse, tier: str) -> str:
    """Render ``dist/tokens/tokens.css``."""
    modes = universe.by_kind().get("mode", {})
    densities = universe.by_kind().get("density", {})
    intensities = universe.by_kind().get("intensity", {})
    brands = universe.by_kind().get("brand", {})
    components = universe.by_kind().get("component", {})

    default_mode = _default_dimension(modes, "light")
    default_density = _default_dimension(densities, "comfortable")
    default_intensity = _default_dimension(intensities, "productive")

    lines: list[str] = []
    lines.append("/* Generated by token_compiler.py — DO NOT EDIT. */")
    lines.append(f"/* source: tokens/ | tier: {tier} | default mode: {default_mode or '-'} */")
    lines.append("")

    base: dict[str, Any] = {}
    if default_mode:
        for path, value in modes[default_mode].items():
            base[css_var_name(path, "mode")] = value
    if default_density:
        for path, value in densities[default_density].items():
            base[css_var_name(path, "density")] = value
    if default_intensity:
        for path, value in intensities[default_intensity].items():
            base[css_var_name(path, "intensity")] = value
    for path, value in (components.get("component") or {}).items():
        base[css_var_name(path, "component")] = value

    _render_block(
        lines,
        ":root",
        f"mode={default_mode or '-'} density={default_density or '-'} intensity={default_intensity or '-'}",
        base,
    )

    for mode in sorted(modes):
        if mode == default_mode:
            continue
        variables = {
            css_var_name(path, "mode"): value for path, value in modes[mode].items()
        }
        _render_block(lines, f'[data-theme="{mode}"]', f"mode={mode}", variables)

    for density in sorted(densities):
        if density == default_density:
            continue
        variables = {
            css_var_name(path, "density"): value for path, value in densities[density].items()
        }
        _render_block(lines, f'[data-density="{density}"]', f"density={density}", variables)

    for intensity in sorted(intensities):
        if intensity == default_intensity:
            continue
        variables = {
            css_var_name(path, "intensity"): value for path, value in intensities[intensity].items()
        }
        _render_block(lines, f'[data-intensity="{intensity}"]', f"intensity={intensity}", variables)

    for brand in sorted(brands):
        variables = {
            css_var_name(path, "brand"): value for path, value in brands[brand].items()
        }
        _render_block(lines, f'[data-brand="{brand}"]', f"brand={brand}", variables)

    lines.append("")
    return "\n".join(lines)


def build_tailwind_theme_css(universe: TokenUniverse, tier: str) -> str:
    """Render ``dist/tokens/tailwind-theme.css``."""
    modes = universe.by_kind().get("mode", {})
    default_mode = _default_dimension(modes, "light")
    semantic = modes.get(default_mode, {}) if default_mode else {}

    color_paths = []
    other_paths = []
    for path, value in sorted(semantic.items()):
        definition = None
        for token_file in universe.files:
            if token_file.kind == "mode" and token_file.dimension == default_mode:
                definition = token_file.defs.get(path)
                break
        is_color = (definition.type == "color") if definition else parse_color(value) is not None
        (color_paths if is_color else other_paths).append(path)

    variables: dict[str, str] = {}
    for path in color_paths:
        variable = _tailwind_variable(path, True)
        if not variable:
            continue
        variables[variable] = f"var({css_var_name(path, 'mode')})"
        alias = _tailwind_alias(path)
        if alias and alias != variable:
            variables[alias] = f"var({css_var_name(path, 'mode')})"
    for path in other_paths:
        variable = _tailwind_variable(path, False)
        if not variable:
            continue
        variables[variable] = f"var({css_var_name(path, 'mode')})"

    lines: list[str] = []
    lines.append("/* Generated by token_compiler.py — DO NOT EDIT. */")
    lines.append(f"/* tier: {tier} */")
    lines.append("@theme inline {")
    if tier in ("standard", "scale"):
        lines.append("  /* default palette cleared: forbid bg-blue-500 style drift */")
        lines.append("  --color-*: initial;")
        lines.append("")
    for name in sorted(variables):
        lines.append(f"  {name}: {variables[name]};")
    lines.append("}")
    lines.append("")
    return "\n".join(lines)


def build_tokens_ts(universe: TokenUniverse, tier: str) -> str:
    """Render ``dist/tokens/tokens.ts``."""
    modes = universe.by_kind().get("mode", {})
    densities = universe.by_kind().get("density", {})
    intensities = universe.by_kind().get("intensity", {})
    brands = universe.by_kind().get("brand", {})

    default_mode = _default_dimension(modes, "light")
    default_density = _default_dimension(densities, "comfortable")
    default_intensity = _default_dimension(intensities, "productive")

    variable_names: set[str] = set()
    for kind, groups in (
        ("mode", modes),
        ("density", densities),
        ("intensity", intensities),
        ("brand", brands),
        ("component", universe.by_kind().get("component", {})),
        ("primitive", universe.by_kind().get("primitive", {})),
    ):
        for values in groups.values():
            for path in values:
                variable_names.add(css_var_name(path, kind))

    def union_type(name: str, values: list[str]) -> list[str]:
        lines = [f"export type {name} ="]
        for index, value in enumerate(values):
            suffix = ";" if index == len(values) - 1 else ""
            lines.append(f"  | {_ts_literal(value)}{suffix}")
        if not values:
            lines.append("  | never;")
        lines.append("")
        return lines

    lines: list[str] = []
    lines.append("/* Generated by token_compiler.py — DO NOT EDIT. */")
    lines.append(f"/* tier: {tier} */")
    lines.append("")
    lines.extend(union_type("UiTheme", sorted(modes)))
    lines.extend(union_type("UiDensity", sorted(densities)))
    lines.extend(union_type("UiIntensity", sorted(intensities)))
    lines.extend(union_type("UiBrand", sorted(brands)))
    lines.extend(union_type("UiTokenName", sorted(variable_names)))

    lines.append("export const uiTokenNames: readonly UiTokenName[] = [")
    for name in sorted(variable_names):
        lines.append(f"  {_ts_literal(name)},")
    lines.append("] as const;")
    lines.append("")
    lines.append(f"export const uiThemes = [{', '.join(_ts_literal(name) for name in sorted(modes))}] as const;")
    lines.append(
        f"export const uiDensities = [{', '.join(_ts_literal(name) for name in sorted(densities))}] as const;"
    )
    lines.append(
        f"export const uiIntensities = [{', '.join(_ts_literal(name) for name in sorted(intensities))}] as const;"
    )
    lines.append(
        f"export const uiBrands = [{', '.join(_ts_literal(name) for name in sorted(brands))}] as const;"
    )
    lines.append("")

    lines.append("export const uiTokens = {")
    for mode in sorted(modes):
        lines.append(f"  {_ts_literal(mode)}: {{")
        for path in sorted(modes[mode]):
            lines.append(
                f"    {_ts_literal(css_var_name(path, 'mode'))}: {_ts_literal(modes[mode][path])},"
            )
        lines.append("  },")
    lines.append("} as const;")
    lines.append("")

    lines.append("export const uiBrandTokens = {")
    for brand in sorted(brands):
        lines.append(f"  {_ts_literal(brand)}: {{")
        for path in sorted(brands[brand]):
            lines.append(
                f"    {_ts_literal(css_var_name(path, 'brand'))}: {_ts_literal(brands[brand][path])},"
            )
        lines.append("  },")
    lines.append("} as const;")
    lines.append("")
    lines.append("export type UiTokenMap = typeof uiTokens;")
    lines.append("")
    return "\n".join(lines)


def build_outputs(spec_dir: Path, tier: str) -> tuple[dict[str, str], list[str]]:
    """Compile every artefact. Returns ``({filename: content}, errors)``."""
    universe = load_universe(spec_dir)
    errors = list(universe.errors)
    outputs = {
        "tokens.css": build_tokens_css(universe, tier),
        "tailwind-theme.css": build_tailwind_theme_css(universe, tier),
        "tokens.ts": build_tokens_ts(universe, tier),
    }
    return outputs, errors


def output_dir(spec_dir: Path) -> Path:
    return Path(spec_dir) / "dist" / "tokens"


def check_outputs(spec_dir: Path, tier: str) -> tuple[list[str], list[str]]:
    """Compare the compiled artefacts with the files on disk.

    Returns ``(errors, warnings)``.
    """
    outputs, errors = build_outputs(spec_dir, tier)
    target = output_dir(spec_dir)
    for name, content in outputs.items():
        path = target / name
        if not path.is_file():
            errors.append(f"[TOKENS] 缺少编译产物：{path}（请运行 token_compiler.py）")
            continue
        current = path.read_text(encoding="utf-8")
        if current != content:
            errors.append(
                f"[TOKENS] 编译漂移：{path} 与源文件不一致（请重新运行 token_compiler.py）"
            )
    return errors, []


def write_outputs(spec_dir: Path, tier: str) -> tuple[list[str], list[str]]:
    """Compile and write the artefacts. Returns ``(errors, warnings)``."""
    outputs, errors = build_outputs(spec_dir, tier)
    target = output_dir(spec_dir)
    if errors:
        return errors, []
    target.mkdir(parents=True, exist_ok=True)
    for name, content in outputs.items():
        (target / name).write_text(content, encoding="utf-8")
    return [], []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compile DTCG design tokens into CSS variables, Tailwind theme and TS constants."
    )
    parser.add_argument("--spec-dir", required=True, help="规范目录 ui-system/spec")
    parser.add_argument("--tier", choices=list(TIERS), default="standard", help="三阶分级切片")
    parser.add_argument(
        "--check",
        action="store_true",
        help="只校验编译产物零漂移，不写文件",
    )
    args = parser.parse_args(argv)

    spec_dir = Path(args.spec_dir)
    if not spec_dir.is_dir():
        print(f"[TOKENS] 规范目录不存在：{spec_dir}", file=sys.stderr)
        return 1

    if args.check:
        errors, warnings = check_outputs(spec_dir, args.tier)
    else:
        errors, warnings = write_outputs(spec_dir, args.tier)

    for warning in warnings:
        print(f"[TOKENS][warn] {warning}", file=sys.stderr)
    if errors:
        for error in errors:
            print(error if error.startswith("[") else f"[TOKENS] {error}", file=sys.stderr)
        print(f"TOKEN-COMPILE FAIL ({len(errors)} 个问题)", file=sys.stderr)
        return 1
    verb = "CHECK" if args.check else "COMPILE"
    print(f"TOKEN-COMPILE {verb} OK tier={args.tier} spec={spec_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
