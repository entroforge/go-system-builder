#!/usr/bin/env python3
"""ui_get — 1st order retrieval of one component contract.

Returns the strongly typed props / events / slots plus the three decision
JSDoc lines and the Do/Don't sample of a single component.

Deprecated and archived components are hidden, exactly like in ``ui_search``.

Usage:
    python3 scripts/ui_get.py --registry ui-system/components/registry.json --name UiButton
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ui_registry import get_component, load_registry


def render(component: dict) -> str:
    lines: list[str] = []
    lines.append(f"# {component.get('name', '')} ({component.get('layer', '') or 'L?'}, {component.get('status', '')})")
    lines.append(f"path: {component.get('path', '')}")
    surfaces = component.get("surfaces") or []
    if surfaces:
        lines.append(f"surfaces: {', '.join(str(item) for item in surfaces)}")
    if component.get("intensity"):
        lines.append(f"intensity: {component.get('intensity')}")
    lines.append("")
    lines.append(f"@useWhen: {component.get('use_when', '') or '(未登记)'}")
    lines.append(f"@avoidWhen: {component.get('avoid_when', '') or '(未登记)'}")
    rules = component.get("rules") or []
    if rules:
        lines.append("@rules:")
        for rule in rules:
            lines.append(f"  - {rule}")
    else:
        lines.append("@rules: (未登记)")
    lines.append("")
    lines.append("## Props")
    props = component.get("props") or []
    if not props:
        lines.append("(无对外 Props)")
    for prop in props:
        optional = "可选" if prop.get("optional") else "必填"
        default = prop.get("default")
        suffix = f" 默认={default}" if default else ""
        description = prop.get("description") or ""
        lines.append(
            f"- {prop.get('name', '')}: {prop.get('type', '')} ({optional}){suffix}"
            + (f" — {description}" if description else "")
        )
    lines.append("")
    lines.append("## Events")
    emits = component.get("emits") or []
    lines.append(", ".join(str(item) for item in emits) if emits else "(无)")
    lines.append("")
    lines.append("## Slots")
    slots = component.get("slots") or []
    lines.append(", ".join(str(item) for item in slots) if slots else "(无)")
    aliases = component.get("aliases") or []
    if aliases:
        lines.append("")
        lines.append("## Aliases")
        lines.append(", ".join(str(item) for item in aliases))
    data_attributes = component.get("data_attributes") or []
    if data_attributes:
        lines.append("")
        lines.append("## data-* 状态属性")
        lines.append(", ".join(str(item) for item in data_attributes))
    lines.append("")
    lines.append("## Do")
    lines.append(component.get("do", "") or "(未登记)")
    lines.append("")
    lines.append("## Don't")
    lines.append(component.get("dont", "") or "(未登记)")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fetch one component contract from the UI registry."
    )
    parser.add_argument("--registry", required=True, help="registry.json 路径")
    parser.add_argument("--name", required=True, help="组件名，例如 UiButton")
    args = parser.parse_args(argv)

    registry, errors = load_registry(Path(args.registry))
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1

    component, error = get_component(registry, args.name)
    if component is None:
        print(error, file=sys.stderr)
        return 1
    print(render(component))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
