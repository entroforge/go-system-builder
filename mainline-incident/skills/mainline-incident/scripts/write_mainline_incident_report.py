#!/usr/bin/env python3
"""Deterministically persist WF-E4 incident report reconciled with state ledger."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from validate_mainline_incident import validate_schema, validate_semantic


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write WF-E4 incident report.")
    parser.add_argument("--facts-json", required=True)
    parser.add_argument("--narrative-text", default="")
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--schema", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)

    facts: dict[str, Any] = json.loads(args.facts_json)
    state: dict[str, Any] = json.loads(args.state.read_text(encoding="utf-8")) if args.state.exists() else {}
    schema: dict[str, Any] = json.loads(args.schema.read_text(encoding="utf-8"))

    if args.narrative_text.strip():
        facts["narrative"] = args.narrative_text.strip()

    slot_state = state.get("slot", {})
    if isinstance(slot_state, dict) and "released" in slot_state and not facts["slot"].get("released"):
        facts["slot"]["released"] = bool(slot_state["released"])

    errors = validate_schema(facts, schema) + validate_semantic(facts, "report", require_released=True)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.output.with_suffix(".tmp")
    tmp.write_text(json.dumps(facts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
