#!/usr/bin/env python3
"""AST based UI usage census (blueprint 04 §七).

Scans a consuming project and reports which UI library components are really
referenced, which props / variants are actually used, which files are still
staging pieces (``@ui-staging``) and which local "wild alternatives" are
poking holes into the library.

The scan is AST based: Vue SFCs are parsed into a template tag tree and the
script block is tokenised for real ``import`` statements — text that only
looks like usage (comments, strings, story files) never counts.

Usage:
    python3 scripts/scan_ui_usage.py \\
        --components-dir ui-system/components \\
        --consumer-root . \\
        --out ui-system/components/reports/usage-snapshot.json

Zero external dependencies (Python 3.9+ stdlib only).
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SNAPSHOT_SCHEMA_VERSION = "1.0"

#: Files that never count as a real business reference.
EXCLUDED_SUFFIXES = (".stories.ts", ".stories.js", ".test.ts", ".test.js", ".spec.ts", ".spec.js")
EXCLUDED_DIR_NAMES = {
    "node_modules",
    "dist",
    "build",
    "coverage",
    "__tests__",
    "__snapshots__",
    "stories",
    "showcase",
    "style-showcase",
    "showcases",
    ".git",
    ".next",
    ".output",
}
STAGING_MARKER = "@ui-staging"
LEGACY_MARKER = "@ui-legacy"

#: Suffixes that mark a consumer-local component as a wild alternative.
WILD_SUFFIXES = (
    "Button",
    "Card",
    "Modal",
    "Drawer",
    "Dialog",
    "Picker",
    "Table",
    "Input",
    "Select",
    "Checkbox",
    "Switch",
    "Badge",
    "Tag",
    "Alert",
    "Toast",
    "Tooltip",
    "Dropdown",
    "Tabs",
    "Panel",
    "Field",
    "Empty",
    "Icon",
    "Spinner",
    "Skeleton",
    "Header",
    "Sidebar",
    "List",
    "Filter",
    "Toolbar",
)

VOID_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}

TEMPLATE_BLOCK_RE = re.compile(r"<template\b[^>]*>([\s\S]*?)</template>", re.IGNORECASE)
SCRIPT_BLOCK_RE = re.compile(r"<script\b[^>]*>([\s\S]*?)</script>", re.IGNORECASE)
COMMENT_RE = re.compile(r"<!--[\s\S]*?-->")
TAG_RE = re.compile(r"<(/?)([A-Za-z][\w:.-]*)((?:\"[^\"]*\"|'[^']*'|[^>])*?)(/?)>", re.DOTALL)
ATTRIBUTE_RE = re.compile(
    r"([:@#v\-A-Za-z_][\w:.@-]*)(?:\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s\"'>]+))?"
)
IMPORT_RE = re.compile(
    r"(?m)^\s*import\s+(?:type\s+)?(?P<clause>[^;'\"`]*?)\s*from\s*['\"](?P<module>[^'\"]+)['\"]"
)
SIDE_EFFECT_IMPORT_RE = re.compile(r"(?m)^\s*import\s*['\"](?P<module>[^'\"]+)['\"]")
DYNAMIC_IMPORT_RE = re.compile(r"\bimport\s*\(\s*['\"](?P<module>[^'\"]+)['\"]\s*\)")


@dataclass
class TagNode:
    """One element of the parsed template tree."""

    name: str
    attributes: dict[str, str] = field(default_factory=dict)
    children: list["TagNode"] = field(default_factory=list)


@dataclass
class FileFacts:
    """Everything the census needs to know about one consumer file."""

    path: str
    imports: dict[str, str] = field(default_factory=dict)
    dynamic_modules: set[str] = field(default_factory=set)
    tags: list[TagNode] = field(default_factory=list)
    staging: bool = False
    legacy: bool = False
    local_component: str | None = None


# ---------------------------------------------------------------------------
# parsing
# ---------------------------------------------------------------------------


def _parse_attributes(raw: str) -> dict[str, str]:
    attributes: dict[str, str] = {}
    for match in ATTRIBUTE_RE.finditer(raw):
        name = match.group(1)
        value = match.group(2) or ""
        if value[:1] in ("\"", "'") and len(value) >= 2:
            value = value[1:-1]
        attributes[name] = value
    return attributes


def parse_template(template: str) -> list[TagNode]:
    """Parse a Vue template into a tag tree (AST, not text matching)."""
    template = COMMENT_RE.sub(" ", template)
    roots: list[TagNode] = []
    stack: list[TagNode] = []
    for match in TAG_RE.finditer(template):
        closing, name, raw, self_closing = match.groups()
        lowered = name.lower()
        if closing:
            for index in range(len(stack) - 1, -1, -1):
                if stack[index].name.lower() == lowered:
                    del stack[index:]
                    break
            continue
        node = TagNode(name=name, attributes=_parse_attributes(raw))
        if stack:
            stack[-1].children.append(node)
        else:
            roots.append(node)
        if not self_closing and lowered not in VOID_TAGS:
            stack.append(node)
    return roots


def _strip_js_comments(script: str) -> str:
    script = re.sub(r"/\*[\s\S]*?\*/", " ", script)
    script = re.sub(r"(?m)^\s*//.*$", " ", script)
    script = re.sub(r"(?<![:'\"])//[^\n]*$", " ", script, flags=re.MULTILINE)
    return script


def parse_imports(script: str) -> tuple[dict[str, str], set[str]]:
    """Extract ``{local name: module specifier}`` plus dynamic imports."""
    script = _strip_js_comments(script)
    imports: dict[str, str] = {}
    for match in IMPORT_RE.finditer(script):
        module = match.group("module")
        clause = (match.group("clause") or "").strip()
        if not clause:
            continue
        default_match = re.match(r"^([A-Za-z_$][\w$]*)", clause)
        if default_match:
            imports[default_match.group(1)] = module
        braces = re.search(r"\{([^}]*)\}", clause)
        if braces:
            for item in braces.group(1).split(","):
                name = item.split(" as ")[-1].strip()
                name = name.replace("type ", "").strip()
                if name:
                    imports[name] = module
    for match in SIDE_EFFECT_IMPORT_RE.finditer(script):
        imports.setdefault("*side-effect*", match.group("module"))
    dynamic = {match.group("module") for match in DYNAMIC_IMPORT_RE.finditer(script)}
    return imports, dynamic


def parse_vue_file(path: Path, relative: str) -> FileFacts:
    """Parse one Vue SFC into structured facts."""
    text = path.read_text(encoding="utf-8", errors="ignore")
    facts = FileFacts(path=relative)
    facts.staging = STAGING_MARKER in text
    facts.legacy = LEGACY_MARKER in text
    script_match = SCRIPT_BLOCK_RE.search(text)
    if script_match:
        imports, dynamic = parse_imports(script_match.group(1))
        facts.imports = imports
        facts.dynamic_modules = dynamic
    template_match = TEMPLATE_BLOCK_RE.search(text)
    if template_match:
        facts.tags = parse_template(template_match.group(1))
    return facts


def parse_script_file(path: Path, relative: str) -> FileFacts:
    """Parse a plain script file into structured facts."""
    text = path.read_text(encoding="utf-8", errors="ignore")
    facts = FileFacts(path=relative)
    facts.staging = STAGING_MARKER in text
    facts.legacy = LEGACY_MARKER in text
    imports, dynamic = parse_imports(text)
    facts.imports = imports
    facts.dynamic_modules = dynamic
    return facts


def _is_excluded(path: Path, root: Path) -> bool:
    relative = path.relative_to(root)
    if any(part in EXCLUDED_DIR_NAMES for part in relative.parts[:-1]):
        return True
    name = path.name
    if any(name.endswith(suffix) for suffix in EXCLUDED_SUFFIXES):
        return True
    if ".stories." in name or ".test." in name or ".spec." in name:
        return True
    if "showcase" in relative.parts:
        return True
    return False


def _iter_consumer_files(consumer_root: Path) -> list[Path]:
    files: list[Path] = []
    for path in sorted(consumer_root.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix not in (".vue", ".ts", ".tsx", ".js", ".jsx", ".mts", ".mjs"):
            continue
        if _is_excluded(path, consumer_root):
            continue
        files.append(path)
    return files


# ---------------------------------------------------------------------------
# census
# ---------------------------------------------------------------------------


def _library_component_names(components_dir: Path) -> set[str]:
    names: set[str] = set()
    root = Path(components_dir) / "src" / "components"
    if not root.is_dir():
        return names
    for directory in root.iterdir():
        if directory.is_dir():
            names.add(directory.name)
    return names


def _walk_tags(nodes: list[TagNode]) -> list[TagNode]:
    flat: list[TagNode] = []
    for node in nodes:
        flat.append(node)
        flat.extend(_walk_tags(node.children))
    return flat


def _git_first_commit_date(root: Path, relative: str) -> str | None:
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "log", "--diff-filter=A", "--format=%as", "--", relative],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    dates = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    return dates[-1] if dates else None


def _load_history(
    consumer_root: Path, components_dir: Path, today: str, exclude: Path | None = None
) -> list[dict[str, Any]]:
    """Load previous snapshots for the 60-90 day series.

    The snapshot produced by the current run is never part of its own history.
    """
    history: list[dict[str, Any]] = []
    excluded = exclude.resolve() if exclude else None
    for root in (consumer_root / "reports", components_dir / "reports"):
        if not root.is_dir():
            continue
        for path in sorted(root.glob("usage-snapshot*.json")):
            if excluded is not None and path.resolve() == excluded:
                continue
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(payload, dict) or not payload.get("components"):
                continue
            if str(payload.get("generated_at", ""))[:10] == today:
                continue
            payload["_path"] = str(path)
            history.append(payload)
    history.sort(key=lambda item: str(item.get("generated_at", "")))
    return history


def build_snapshot(
    components_dir: Path,
    consumer_root: Path,
    window_days: int = 60,
    exclude_paths: list[Path] | None = None,
) -> dict[str, Any]:
    """Build the usage snapshot payload."""
    components_dir = Path(components_dir)
    consumer_root = Path(consumer_root)
    library_names = _library_component_names(components_dir)

    references: dict[str, dict[str, Any]] = {
        name: {"name": name, "references": 0, "files": [], "prop_variants": {}, "staging": 0}
        for name in sorted(library_names)
    }
    staging_entries: list[dict[str, Any]] = []
    wild: dict[str, dict[str, Any]] = {}
    consumer_files = 0

    for path in _iter_consumer_files(consumer_root):
        relative = path.relative_to(consumer_root).as_posix()
        consumer_files += 1
        if path.suffix == ".vue":
            facts = parse_vue_file(path, relative)
            local_name = path.stem
            if local_name and local_name[0].isupper() and _is_wild_name(local_name, library_names):
                wild.setdefault(
                    local_name,
                    {"name": local_name, "files": [], "usages": 0, "library_alternative": _suggest_library_name(local_name, library_names)},
                )
        else:
            facts = parse_script_file(path, relative)
            local_name = None

        imported_names = set(facts.imports)
        for tag in _walk_tags(facts.tags):
            if not tag.name or not tag.name[0].isupper():
                continue
            if tag.name in library_names:
                entry = references[tag.name]
                entry["references"] += 1
                if relative not in entry["files"]:
                    entry["files"].append(relative)
                if facts.staging:
                    entry["staging"] += 1
                for attribute, value in sorted(tag.attributes.items()):
                    if attribute.startswith((":", "@", "v-")):
                        continue
                    key = f"{attribute}={value}" if value else attribute
                    entry["prop_variants"][key] = entry["prop_variants"].get(key, 0) + 1
            elif local_name and tag.name == local_name:
                record = wild.get(local_name)
                if record is not None:
                    record["usages"] += 1
                    if relative not in record["files"]:
                        record["files"].append(relative)
            elif tag.name in imported_names and tag.name[0].isupper():
                entry = references.setdefault(
                    tag.name,
                    {"name": tag.name, "references": 0, "files": [], "prop_variants": {}, "staging": 0},
                )
                entry["references"] += 1
                if relative not in entry["files"]:
                    entry["files"].append(relative)

        for name, module in facts.imports.items():
            if name == "*side-effect*":
                continue
            if name in library_names:
                entry = references[name]
                if relative not in entry["files"]:
                    entry["files"].append(relative)
                    entry["references"] += 1
                    if facts.staging:
                        entry["staging"] += 1
                elif not any(
                    tag.name == name for tag in _walk_tags(facts.tags)
                ):
                    entry["references"] += 1
                    if facts.staging:
                        entry["staging"] += 1

        if facts.staging:
            staging_entries.append(
                {
                    "file": relative,
                    "legacy": facts.legacy,
                    "components": sorted(
                        {
                            tag.name
                            for tag in _walk_tags(facts.tags)
                            if tag.name in library_names
                        }
                    ),
                }
            )

    today = _dt.date.today()
    history = _load_history(
        consumer_root,
        components_dir,
        today.isoformat(),
        exclude_paths[0] if exclude_paths else None,
    )
    for entry in references.values():
        dates = []
        for relative in entry["files"]:
            first = _git_first_commit_date(consumer_root, relative)
            if first:
                dates.append(first)
        entry["first_seen"] = min(dates) if dates else None
        zero_days = None
        for snapshot in history:
            counts = {
                str(item.get("name", "")): int(item.get("references", 0))
                for item in snapshot.get("components", [])
                if isinstance(item, dict)
            }
            if counts.get(entry["name"], 0) == 0:
                generated = str(snapshot.get("generated_at", ""))[:10]
                try:
                    age = (today - _dt.date.fromisoformat(generated)).days
                except ValueError:
                    continue
                zero_days = age if zero_days is None else max(zero_days, age)
            else:
                zero_days = 0
        entry["zero_days"] = zero_days
        age = None
        if entry["first_seen"]:
            try:
                age = (today - _dt.date.fromisoformat(entry["first_seen"])).days
            except ValueError:
                age = None
        entry["age_days"] = age
        entry["retire_candidate"] = bool(
            entry["references"] == 0
            and entry["staging"] == 0
            and (zero_days is not None and zero_days >= window_days)
            and (age is None or age >= window_days)
        )
        alternatives = [
            item
            for item in wild.values()
            if item.get("library_alternative") == entry["name"]
        ]
        if entry["references"] == 0 and alternatives:
            entry["verdict"] = "api-hard-to-use" if alternatives else "zombie"
        elif entry["references"] == 0:
            entry["verdict"] = "zombie"
        elif entry["retire_candidate"]:
            entry["verdict"] = "zombie"
        else:
            entry["verdict"] = "in-use"
        entry["files"] = sorted(entry["files"])
        entry["prop_variants"] = dict(sorted(entry["prop_variants"].items()))

    for name, record in wild.items():
        record["files"] = sorted(record["files"])

    return {
        "schema_version": SNAPSHOT_SCHEMA_VERSION,
        "generated_at": today.isoformat(),
        "components_dir": str(components_dir),
        "consumer_root": str(consumer_root),
        "window_days": window_days,
        "scanned_files": consumer_files,
        "history_snapshots": [str(item.get("_path", "")) for item in history],
        "components": [references[name] for name in sorted(references)],
        "staging": staging_entries,
        "wild_alternatives": [wild[name] for name in sorted(wild)],
    }


def _is_wild_name(name: str, library_names: set[str]) -> bool:
    if name in library_names:
        return False
    if name.startswith("Local"):
        return True
    return any(name.endswith(suffix) for suffix in WILD_SUFFIXES)


def _suggest_library_name(name: str, library_names: set[str]) -> str | None:
    for suffix in WILD_SUFFIXES:
        if name.endswith(suffix):
            candidate = "Ui" + suffix
            if candidate in library_names:
                return candidate
    for candidate in sorted(library_names):
        if candidate.lower() == ("ui" + name.lower()):
            return candidate
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="AST based UI usage census (zombie component detection)."
    )
    parser.add_argument("--components-dir", required=True, help="组件库目录")
    parser.add_argument("--consumer-root", required=True, help="消费方项目根目录")
    parser.add_argument("--out", required=True, help="快照输出路径")
    parser.add_argument("--window-days", type=int, default=60, help="零引用观察窗口（天），默认 60")
    args = parser.parse_args(argv)

    snapshot = build_snapshot(
        Path(args.components_dir),
        Path(args.consumer_root),
        args.window_days,
        exclude_paths=[Path(args.out)],
    )
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    staging = len(snapshot["staging"])
    wild = len(snapshot["wild_alternatives"])
    print(
        f"USAGE-SNAPSHOT OK components={len(snapshot['components'])} "
        f"staging={staging} wild={wild} out={out_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
