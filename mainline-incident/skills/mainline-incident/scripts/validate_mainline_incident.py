#!/usr/bin/env python3
"""Zero-dependency validator for WF-E4 input, culprit report, and incident report."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def _type_matches(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    return True


def validate_schema(data: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    errors: list[str] = []
    expected_type = schema.get("type")
    if isinstance(expected_type, str):
        if not _type_matches(data, expected_type):
            return [f"{path}: expected {expected_type}, got {type(data).__name__}"]
    elif isinstance(expected_type, list):
        if not any(_type_matches(data, t) for t in expected_type):
            return [f"{path}: expected one of {expected_type}, got {type(data).__name__}"]

    if "enum" in schema and data not in schema["enum"]:
        errors.append(f"{path}: value {data!r} not in {schema['enum']}")

    if isinstance(data, str) and "minLength" in schema and len(data) < schema["minLength"]:
        errors.append(f"{path}: string length < {schema['minLength']}")

    if isinstance(data, (int, float)) and not isinstance(data, bool):
        if "minimum" in schema and data < schema["minimum"]:
            errors.append(f"{path}: value {data} < minimum {schema['minimum']}")

    if isinstance(data, list):
        if "minItems" in schema and len(data) < schema["minItems"]:
            errors.append(f"{path}: array length < {schema['minItems']}")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for idx, item in enumerate(data):
                errors.extend(validate_schema(item, item_schema, f"{path}[{idx}]"))

    if isinstance(data, dict):
        for req in schema.get("required", []):
            if req not in data:
                errors.append(f"{path}.{req}: missing required field")
        props = schema.get("properties", {})
        for key, prop_schema in props.items():
            if key in data and isinstance(prop_schema, dict):
                errors.extend(validate_schema(data[key], prop_schema, f"{path}.{key}"))

    return errors


def validate_semantic(
    data: dict[str, Any],
    kind: str,
    window_shas: list[str] | None = None,
    require_released: bool = False,
) -> list[str]:
    errors: list[str] = []
    if kind == "input":
        if data.get("event_type") == "revert_pr_merged":
            if not data.get("revert_pr"):
                errors.append("revert_pr_merged requires revert_pr")
            if not data.get("culprit_report_path"):
                errors.append("revert_pr_merged requires culprit_report_path")
    elif kind == "culprit":
        conf = data.get("confidence")
        culprit = data.get("culpritSha")
        shas = window_shas or []
        if conf == "confirmed":
            if not culprit:
                errors.append("confirmed culprit report requires culpritSha")
            elif shas and culprit not in shas:
                errors.append("culpritSha must be within bisect window")
        elif conf == "inconclusive" and culprit is not None:
            errors.append("inconclusive culprit report must have culpritSha=null")
    elif kind == "report":
        slot = data.get("slot", {})
        if require_released and not slot.get("released"):
            if not (data.get("status") == "blocked" and str(slot.get("releaseError", "")).strip()):
                errors.append("report requires slot.released=true unless blocked with releaseError")
        for eff in data.get("sideEffects", []):
            if eff.get("kind") in ("push_main", "roll_forward"):
                errors.append(f"forbidden side effect: {eff.get('kind')}")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate WF-E4 JSON payloads.")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--kind", choices=["input", "culprit", "report"], required=True)
    parser.add_argument("--schema", type=Path, required=True)
    parser.add_argument("--window-shas", default="")
    parser.add_argument("--require-released", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)

    data = json.loads(args.input.read_text(encoding="utf-8"))
    schema = json.loads(args.schema.read_text(encoding="utf-8"))
    window_shas = [s.strip() for s in args.window_shas.split(",") if s.strip()]

    errors = validate_schema(data, schema)
    if isinstance(data, dict):
        errors.extend(validate_semantic(data, args.kind, window_shas, args.require_released))

    result = {"ok": len(errors) == 0, "kind": args.kind, "errors": errors}
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
