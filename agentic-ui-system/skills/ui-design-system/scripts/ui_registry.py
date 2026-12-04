#!/usr/bin/env python3
"""UI component registry: extraction, rendering, search and lookup.

The registry is the single machine-readable entry point for the 0/1 order
retrieval ladder described in blueprint 04 (``ui_search`` / ``ui_get``).

This module is the canonical Python implementation of the extraction rules.
``scripts/generate_ui_registry.mjs`` mirrors it byte for byte so that the
Node generator and the Python gate always agree.

Zero external dependencies (Python 3.9+ stdlib only).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REGISTRY_SCHEMA_VERSION = "1.0"
REGISTRY_GENERATOR = "generate_ui_registry"

#: Lifecycle states that must never reach a consumer's default retrieval path.
HIDDEN_STATES = ("deprecated", "archived")

#: Ordered component keys — Python and Node must emit them in the same order.
COMPONENT_KEY_ORDER = (
    "name",
    "path",
    "layer",
    "status",
    "surfaces",
    "intensity",
    "props",
    "prop_count",
    "emits",
    "slots",
    "use_when",
    "avoid_when",
    "rules",
    "do",
    "dont",
    "aliases",
    "data_attributes",
    "replacement",
    "removal_release",
)

PROP_KEY_ORDER = ("name", "type", "optional", "default", "description")

SCRIPT_SETUP_RE = re.compile(r"<script\b[^>]*\bsetup\b[^>]*>([\s\S]*?)</script>", re.IGNORECASE)
SCRIPT_RE = re.compile(r"<script\b[^>]*>([\s\S]*?)</script>", re.IGNORECASE)
JSDOC_RE = re.compile(r"/\*\*([\s\S]*?)\*/")
DATA_ATTR_RE = re.compile(r"\bdata-[a-z0-9-]+")


@dataclass
class ExtractionResult:
    """Outcome of one component-library extraction."""

    components: list[dict[str, Any]] = field(default_factory=list)
    recipes: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# TypeScript type-literal parsing helpers
# ---------------------------------------------------------------------------


def _match_brace(text: str, start: int) -> int:
    """Return the index just after the ``{`` ... ``}`` block starting at ``start``."""
    depth = 0
    index = start
    while index < len(text):
        char = text[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return index + 1
        index += 1
    return -1


def _match_generic(text: str, start: int) -> str:
    """Return the text inside the ``<`` ... ``>`` starting at ``start``."""
    depth = 0
    index = start
    while index < len(text):
        char = text[index]
        if char == "<":
            depth += 1
        elif char == ">":
            depth -= 1
            if depth == 0:
                return text[start + 1 : index]
        index += 1
    return ""


def _split_members(body: str) -> list[str]:
    """Split a TypeScript object type body into member declarations."""
    members: list[str] = []
    current: list[str] = []
    depth = 0
    index = 0
    length = len(body)
    while index < length:
        char = body[index]
        if char in "{[(":
            depth += 1
        elif char in "}])":
            depth -= 1
        if depth == 0 and char == ";":
            members.append("".join(current))
            current = []
            index += 1
            continue
        if depth == 0 and char == "\n":
            text = "".join(current)
            stripped = text.rstrip()
            tail = stripped[-1] if stripped else ""
            head = stripped.lstrip()
            next_char = ""
            probe = index + 1
            while probe < length and body[probe] in " \t":
                probe += 1
            if probe < length:
                next_char = body[probe]
            incomplete = tail in ("|", "&", ":", "=", "(", "[", "<", "+") or head == ""
            continues = next_char in ("|", "&")
            if not incomplete and not continues and stripped:
                members.append(text)
                current = []
                index += 1
                continue
        current.append(char)
        index += 1
    if "".join(current).strip():
        members.append("".join(current))
    return [member for member in members if member.strip()]


def _clean_description(doc: str) -> str:
    lines = [line.strip().lstrip("*").strip() for line in doc.splitlines()]
    return " ".join(part for part in lines if part).strip()


def _parse_members(body: str) -> list[dict[str, Any]]:
    """Parse ``{ name?: 'a' | 'b' }`` into prop dictionaries."""
    props: list[dict[str, Any]] = []
    for member in _split_members(body):
        text = member.strip()
        description = ""
        doc_match = JSDOC_RE.search(text)
        if doc_match:
            description = _clean_description(doc_match.group(1))
            text = (text[: doc_match.start()] + text[doc_match.end() :]).strip()
        if not text:
            continue
        match = re.match(r"^([A-Za-z_$][\w$]*)\??\s*:\s*(.+)$", text, re.DOTALL)
        if not match:
            continue
        name = match.group(1)
        optional = "?" in text[: match.end(1) + 1] or bool(re.match(r"^" + re.escape(name) + r"\?", text))
        type_text = re.sub(r"\s+", " ", match.group(2)).strip().rstrip(",")
        props.append(
            {
                "name": name,
                "type": type_text,
                "optional": bool(optional),
                "default": None,
                "description": description,
            }
        )
    return props


def _object_literal_body(text: str) -> str:
    """Return the inner content of an object type literal (braces stripped)."""
    trimmed = text.strip()
    if trimmed.startswith("{"):
        end = _match_brace(trimmed, 0)
        if end > 0:
            return trimmed[1 : end - 1]
    return trimmed


def _extract_type_body(script: str, generic_name: str) -> str | None:
    """Find ``interface X {...}`` / ``type X = {...}`` and return its body."""
    interface = re.search(rf"\binterface\s+{re.escape(generic_name)}\b[^{{]*\{{", script)
    if interface:
        end = _match_brace(script, interface.end() - 1)
        if end > 0:
            return script[interface.end() : end - 1]
    alias = re.search(rf"\btype\s+{re.escape(generic_name)}\s*=\s*\{{", script)
    if alias:
        end = _match_brace(script, alias.end() - 1)
        if end > 0:
            return script[alias.end() : end - 1]
    return None


def _extract_call_argument(script: str, call: str) -> str | None:
    """Return the generic argument of ``call<...>()`` (or the array of ``call([...])``)."""
    generic = re.search(rf"\b{call}\s*<", script)
    if generic:
        return _match_generic(script, generic.end() - 1)
    array = re.search(rf"\b{call}\s*\(\s*\[([^\]]*)\]", script)
    if array:
        return "[" + array.group(1) + "]"
    return None


def _extract_defaults(script: str) -> dict[str, str]:
    """Parse ``withDefaults(defineProps<Props>(), { size: 'md' })``."""
    defaults: dict[str, str] = {}
    match = re.search(r"withDefaults\s*\(", script)
    if not match:
        return defaults
    depth = 0
    index = match.end() - 1
    args_start = index + 1
    while index < len(script):
        char = script[index]
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
            if depth == 0:
                break
        index += 1
    args = script[args_start:index]
    brace = args.find("{")
    if brace < 0:
        return defaults
    body = args[brace + 1 :]
    end = _match_brace(args, brace)
    if end > 0:
        body = args[brace + 1 : end - 1]
    for member in _split_members(body):
        entry = re.match(r"^([A-Za-z_$][\w$]*)\s*:\s*(.+)$", member.strip(), re.DOTALL)
        if entry:
            defaults[entry.group(1)] = re.sub(r"\s+", " ", entry.group(2)).strip().rstrip(",")
    return defaults


def _extract_keys(body: str) -> list[str]:
    """Extract the member names of an events / slots type literal."""
    keys: list[str] = []
    for member in _split_members(body):
        text = member.strip()
        doc_match = JSDOC_RE.search(text)
        if doc_match:
            text = (text[: doc_match.start()] + text[doc_match.end() :]).strip()
        if not text:
            continue
        match = re.match(r"^(?:'([^']+)'|\"([^\"]+)\"|([A-Za-z_$][\w$]*))\s*(?::|\(|\?)", text)
        if match:
            key = match.group(1) or match.group(2) or match.group(3)
            if key:
                keys.append(key)
    return sorted(set(keys))


def _extract_jsdoc_tags(text: str) -> dict[str, list[str]]:
    """Collect ``@tag`` values from every JSDoc block in ``text``."""
    tags: dict[str, list[str]] = {}
    for doc in JSDOC_RE.findall(text):
        lines = [line.strip() for line in doc.splitlines()]
        current: str | None = None
        for raw in lines:
            stripped = raw.lstrip("*").strip()
            if stripped.startswith("@"):
                head = stripped[1:].split(None, 1)
                current = head[0] if head else None
                if current:
                    tags.setdefault(current, [])
                    remainder = head[1] if len(head) > 1 else ""
                    tags[current].append("")
                    if remainder:
                        tags[current][-1] = remainder.strip()
            elif current and stripped:
                tags[current][-1] = (tags[current][-1] + " " + stripped).strip()
    return tags


def _tag_value(tags: dict[str, list[str]], *names: str) -> str:
    for name in names:
        values = tags.get(name)
        if values:
            joined = " ".join(part for part in values if part).strip()
            if joined:
                return joined
    return ""


def _tag_list(tags: dict[str, list[str]], *names: str) -> list[str]:
    for name in names:
        values = tags.get(name)
        if values:
            joined = " ".join(part for part in values if part).strip()
            if joined:
                return [part.strip() for part in re.split(r"[,;、]", joined) if part.strip()]
    return []


# ---------------------------------------------------------------------------
# Component extraction
# ---------------------------------------------------------------------------


def _component_dirs(components_dir: Path) -> list[Path]:
    root = components_dir / "src" / "components"
    if not root.is_dir():
        return []
    return sorted((path for path in root.iterdir() if path.is_dir()), key=lambda item: item.name)


def _load_meta(component_dir: Path, errors: list[str]) -> dict[str, Any]:
    meta_path = component_dir / f"{component_dir.name}.meta.json"
    if not meta_path.is_file():
        return {}
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        errors.append(f"[REGISTRY] {meta_path}: JSON 解析失败：{exc}")
        return {}
    if not isinstance(data, dict):
        errors.append(f"[REGISTRY] {meta_path}: 根节点必须是对象")
        return {}
    return data


def _meta_value(meta: dict[str, Any], *names: str) -> Any:
    for name in names:
        if name in meta and meta[name] not in (None, "", []):
            return meta[name]
    return None


def extract_component(component_dir: Path) -> tuple[dict[str, Any] | None, list[str]]:
    """Extract one component contract from its directory."""
    errors: list[str] = []
    source = component_dir / f"{component_dir.name}.vue"
    if not source.is_file():
        return None, [f"[REGISTRY] 缺少组件源码：{source}"]
    text = source.read_text(encoding="utf-8")
    meta = _load_meta(component_dir, errors)

    setup_match = SCRIPT_SETUP_RE.search(text)
    script = setup_match.group(1) if setup_match else ""
    if not script:
        fallback = SCRIPT_RE.search(text)
        script = fallback.group(1) if fallback else ""

    props: list[dict[str, Any]] = []
    props_arg = _extract_call_argument(script, "defineProps")
    if props_arg:
        body = None
        if props_arg.strip().startswith("{"):
            body = _object_literal_body(props_arg)
        else:
            body = _extract_type_body(script, props_arg.strip())
        if body is not None:
            props = _parse_members(body)
    defaults = _extract_defaults(script)
    for prop in props:
        if prop["name"] in defaults:
            prop["default"] = defaults[prop["name"]]

    emits: list[str] = []
    emits_arg = _extract_call_argument(script, "defineEmits")
    if emits_arg:
        if emits_arg.strip().startswith("["):
            emits = sorted({item.strip().strip("'\"") for item in emits_arg.strip()[1:-1].split(",") if item.strip()})
        else:
            body = emits_arg.strip()
            if body.startswith("{"):
                body = _object_literal_body(body)
            else:
                body = _extract_type_body(script, body) or ""
            emits = _extract_keys(body)

    slots: list[str] = []
    slots_arg = _extract_call_argument(script, "defineSlots")
    if slots_arg:
        body = slots_arg.strip()
        if body.startswith("{"):
            body = _object_literal_body(body)
        else:
            body = _extract_type_body(script, body) or ""
        slots = _extract_keys(body)

    tags = _extract_jsdoc_tags(text)
    use_when = str(_meta_value(meta, "useWhen", "use_when") or _tag_value(tags, "useWhen", "use-when") or "")
    avoid_when = str(_meta_value(meta, "avoidWhen", "avoid_when") or _tag_value(tags, "avoidWhen", "avoid-when") or "")
    rules = _meta_value(meta, "rules") or _tag_list(tags, "rules")
    if isinstance(rules, str):
        rules = [rules]
    rules = [str(item).strip() for item in rules if str(item).strip()]
    do_text = str(_meta_value(meta, "do") or _tag_value(tags, "do") or "")
    dont_text = str(_meta_value(meta, "dont") or _tag_value(tags, "dont") or "")
    aliases = _meta_value(meta, "aliases") or _tag_list(tags, "aliases")
    if isinstance(aliases, str):
        aliases = [aliases]
    aliases = sorted({str(item).strip() for item in aliases if str(item).strip()})

    layer = str(_meta_value(meta, "layer") or _tag_value(tags, "layer") or "")
    status = str(_meta_value(meta, "status") or _tag_value(tags, "status") or "frozen").strip() or "frozen"
    surfaces = _meta_value(meta, "surfaces", "surface") or _tag_list(tags, "surface", "surfaces")
    if isinstance(surfaces, str):
        surfaces = [surfaces]
    surfaces = sorted({str(item).strip() for item in surfaces if str(item).strip()})
    intensity = str(_meta_value(meta, "intensity") or _tag_value(tags, "intensity") or "")
    replacement = _meta_value(meta, "replacement", "replacedBy")
    removal_release = _meta_value(meta, "removalRelease", "removal_release")

    component: dict[str, Any] = {
        "name": component_dir.name,
        "path": f"src/components/{component_dir.name}/{component_dir.name}.vue",
        "layer": layer,
        "status": status,
        "surfaces": surfaces,
        "intensity": intensity,
        "props": [{key: prop[key] for key in PROP_KEY_ORDER} for prop in props],
        "prop_count": len(props),
        "emits": emits,
        "slots": slots,
        "use_when": use_when,
        "avoid_when": avoid_when,
        "rules": rules,
        "do": do_text,
        "dont": dont_text,
        "aliases": aliases,
        "data_attributes": sorted(set(DATA_ATTR_RE.findall(text))),
        "replacement": replacement if replacement is None else str(replacement),
        "removal_release": removal_release if removal_release is None else str(removal_release),
    }
    return component, errors


def extract_library(components_dir: Path) -> ExtractionResult:
    """Extract every component and recipe of a component library."""
    result = ExtractionResult()
    components_dir = Path(components_dir)
    for component_dir in _component_dirs(components_dir):
        component, errors = extract_component(component_dir)
        result.errors.extend(errors)
        if component is not None:
            result.components.append(component)

    recipes_dir = components_dir / "src" / "recipes"
    if recipes_dir.is_dir():
        for recipe in sorted(recipes_dir.glob("*.md"), key=lambda item: item.name):
            text = recipe.read_text(encoding="utf-8")
            title = ""
            description = ""
            for line in text.splitlines():
                stripped = line.strip()
                if stripped.startswith("# ") and not title:
                    title = stripped[2:].strip()
                elif stripped and not stripped.startswith("#") and not description:
                    description = stripped
            result.recipes.append(
                {
                    "name": recipe.stem,
                    "title": title or recipe.stem,
                    "path": f"src/recipes/{recipe.name}",
                    "description": description,
                }
            )
    return result


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def render_registry(components: list[dict[str, Any]], recipes: list[dict[str, Any]]) -> str:
    """Render ``registry.json``."""
    visible = [item for item in components if item.get("status") != "archived"]
    payload = {
        "schema_version": REGISTRY_SCHEMA_VERSION,
        "generated_by": REGISTRY_GENERATOR,
        "components": [
            {key: item[key] for key in COMPONENT_KEY_ORDER} for item in visible
        ],
        "recipes": recipes,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def _md_cell(value: str) -> str:
    return (value or "").replace("|", "\\|").replace("\n", " ").strip()


def render_index(components: list[dict[str, Any]], recipes: list[dict[str, Any]]) -> str:
    """Render ``ui-index.md`` (deprecated / archived components stay hidden)."""
    visible = [
        item
        for item in components
        if item.get("status") not in HIDDEN_STATES
    ]
    lines: list[str] = []
    lines.append(f"<!-- Generated by {REGISTRY_GENERATOR}.mjs — DO NOT EDIT. -->")
    lines.append("")
    lines.append("# UI 组件索引")
    lines.append("")
    lines.append("| component | layer | status | 何时用 | 何时不用 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for item in visible:
        lines.append(
            "| {name} | {layer} | {status} | {use_when} | {avoid_when} |".format(
                name=_md_cell(item.get("name", "")),
                layer=_md_cell(item.get("layer", "")),
                status=_md_cell(item.get("status", "")),
                use_when=_md_cell(item.get("use_when", "")),
                avoid_when=_md_cell(item.get("avoid_when", "")),
            )
        )
    lines.append("")
    lines.append("## 配方")
    lines.append("")
    lines.append("| recipe | title | path |")
    lines.append("| --- | --- | --- |")
    for recipe in recipes:
        lines.append(
            "| {name} | {title} | {path} |".format(
                name=_md_cell(recipe.get("name", "")),
                title=_md_cell(recipe.get("title", "")),
                path=_md_cell(recipe.get("path", "")),
            )
        )
    lines.append("")
    return "\n".join(lines)


def write_library(components_dir: Path) -> tuple[list[str], list[str]]:
    """Generate ``registry.json`` and ``ui-index.md`` in place."""
    result = extract_library(Path(components_dir))
    if result.errors:
        return result.errors, result.warnings
    target = Path(components_dir)
    target.mkdir(parents=True, exist_ok=True)
    (target / "registry.json").write_text(
        render_registry(result.components, result.recipes), encoding="utf-8"
    )
    (target / "ui-index.md").write_text(
        render_index(result.components, result.recipes), encoding="utf-8"
    )
    return [], result.warnings


def check_library(components_dir: Path) -> tuple[list[str], list[str]]:
    """Prove zero drift between the sources and the generated artefacts."""
    result = extract_library(Path(components_dir))
    errors = list(result.errors)
    if errors:
        return errors, result.warnings
    target = Path(components_dir)
    expected = {
        "registry.json": render_registry(result.components, result.recipes),
        "ui-index.md": render_index(result.components, result.recipes),
    }
    for name, content in expected.items():
        path = target / name
        if not path.is_file():
            errors.append(f"[REGISTRY] 缺少生成物：{path}（请运行 generate_ui_registry.mjs）")
            continue
        if path.read_text(encoding="utf-8") != content:
            errors.append(f"[REGISTRY] 生成物漂移：{path}（请重新运行 generate_ui_registry.mjs）")
    return errors, result.warnings


# ---------------------------------------------------------------------------
# Retrieval (0/1 order ladder)
# ---------------------------------------------------------------------------


def load_registry(path: Path) -> tuple[dict[str, Any], list[str]]:
    """Load a registry file."""
    path = Path(path)
    if not path.is_file():
        return {}, [f"[REGISTRY] 找不到注册表：{path}"]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return {}, [f"[REGISTRY] {path}: JSON 解析失败：{exc}"]
    if not isinstance(data, dict):
        return {}, [f"[REGISTRY] {path}: 根节点必须是对象"]
    return data, []


def visible_components(registry: dict[str, Any]) -> list[dict[str, Any]]:
    """Components that may reach a consumer (deprecated / archived excluded)."""
    components = registry.get("components")
    if not isinstance(components, list):
        return []
    return [
        item
        for item in components
        if isinstance(item, dict) and str(item.get("status", "")) not in HIDDEN_STATES
    ]


def _tokenize(text: str) -> list[str]:
    lowered = (text or "").lower()
    tokens = re.findall(r"[a-z0-9]+", lowered)
    cjk = re.findall(r"[一-鿿]+", lowered)
    for run in cjk:
        if len(run) == 1:
            tokens.append(run)
            continue
        for index in range(len(run) - 1):
            tokens.append(run[index : index + 2])
    return tokens


def _score(component: dict[str, Any], tokens: list[str]) -> int:
    if not tokens:
        return 0
    name = str(component.get("name", "")).lower()
    aliases = " ".join(str(item) for item in component.get("aliases", [])).lower()
    haystack = " ".join(
        [
            name,
            aliases,
            str(component.get("use_when", "")),
            str(component.get("avoid_when", "")),
            " ".join(str(item) for item in component.get("rules", [])),
            " ".join(str(item.get("name", "")) for item in component.get("props", [])),
        ]
    ).lower()
    score = 0
    for token in tokens:
        if token in name:
            score += 12
        if name.startswith(token):
            score += 6
        if token in aliases:
            score += 8
        if token in haystack:
            score += 2
    return score


def search(
    registry: dict[str, Any],
    query: str,
    surface: str | None = None,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Return the Top-N components matching ``query``.

    Deprecated and archived components are never returned.
    """
    tokens = _tokenize(query)
    scored: list[tuple[int, str, dict[str, Any]]] = []
    for component in visible_components(registry):
        if surface:
            surfaces = [str(item) for item in component.get("surfaces", [])]
            if surfaces and surface not in surfaces:
                continue
        score = _score(component, tokens)
        if tokens and score == 0:
            continue
        scored.append((score, str(component.get("name", "")), component))
    scored.sort(key=lambda item: (-item[0], item[1]))
    if limit is not None and limit >= 0:
        scored = scored[:limit]
    return [item[2] for item in scored]


def get_component(registry: dict[str, Any], name: str) -> tuple[dict[str, Any] | None, str]:
    """Return one component by exact name.

    Deprecated and archived components are hidden, exactly like in ``ui_search``.
    """
    components = registry.get("components")
    if not isinstance(components, list):
        return None, "[REGISTRY] 注册表缺少 components 数组"
    for component in components:
        if not isinstance(component, dict):
            continue
        if str(component.get("name", "")) == name:
            if str(component.get("status", "")) in HIDDEN_STATES:
                return None, f"[REGISTRY] 组件 {name} 已 {component.get('status')}，检索通道已隐身"
            return component, ""
    return None, f"[REGISTRY] 找不到组件 {name}"
