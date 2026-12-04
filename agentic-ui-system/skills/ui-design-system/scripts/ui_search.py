#!/usr/bin/env python3
"""ui_search — 1st order retrieval over the generated UI component registry.

Returns a Top-N compact digest so a consuming agent can pick a component
without loading the whole library. Deprecated and archived components are
never returned (blueprint 04: "立即对 Agent 检索隐身").

Usage:
    python3 scripts/ui_search.py --registry ui-system/components/registry.json --query "确认弹窗"
    python3 scripts/ui_search.py --registry ... --query button --surface workspace --limit 3
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ui_registry import load_registry, search

SURFACES = ("marketing", "portal", "workspace")


def _summary(component: dict) -> str:
    use_when = str(component.get("use_when", "")).strip()
    avoid_when = str(component.get("avoid_when", "")).strip()
    props = [str(item.get("name", "")) for item in component.get("props", [])]
    parts = [
        f"{component.get('name', '')} [{component.get('layer', '') or 'L?'}]",
        f"status={component.get('status', '')}",
    ]
    if use_when:
        parts.append(f"何时用: {use_when}")
    if avoid_when:
        parts.append(f"何时不用: {avoid_when}")
    if props:
        parts.append("props: " + ", ".join(props))
    return " | ".join(parts)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Search the UI component registry (1st order retrieval)."
    )
    parser.add_argument("--registry", required=True, help="registry.json 路径")
    parser.add_argument("--query", required=True, help="检索词")
    parser.add_argument(
        "--surface",
        choices=list(SURFACES),
        default=None,
        help="接触面过滤：marketing / portal / workspace",
    )
    parser.add_argument("--limit", type=int, default=3, help="返回条数上限，默认 3")
    args = parser.parse_args(argv)

    registry, errors = load_registry(Path(args.registry))
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1

    results = search(registry, args.query, args.surface, args.limit)
    if not results:
        print("NO MATCH（该组件可能尚未入库，请按 3 行例外探针登记 exceptions.md）")
        return 0

    for index, component in enumerate(results, start=1):
        print(f"{index}. {_summary(component)}")

    recipes = registry.get("recipes")
    if isinstance(recipes, list):
        needle = args.query.strip().lower()
        for recipe in recipes:
            if not isinstance(recipe, dict):
                continue
            haystack = " ".join(
                str(recipe.get(key, "")) for key in ("name", "title", "description")
            ).lower()
            if needle and needle not in haystack:
                continue
            print(f"R. 配方 {recipe.get('name', '')} — {recipe.get('title', '')} ({recipe.get('path', '')})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
