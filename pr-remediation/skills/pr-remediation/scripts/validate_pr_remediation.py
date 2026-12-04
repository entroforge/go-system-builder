#!/usr/bin/env python3
"""Deterministic validation for WF-E2 events and results.

Exit codes:
  0  valid and actionable (or valid result)
  2  invalid payload or broken invariant
  3  valid event but intentionally non-actionable (flaky/infra/non-blocking)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


class ValidationError(ValueError):
    """A JSON Schema or WF-E2 semantic validation error."""


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValidationError(f"cannot read {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValidationError(f"invalid JSON in {path}: {exc}") from exc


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
    raise ValidationError(f"unsupported schema type: {expected}")


def _resolve_ref(root: dict[str, Any], ref: str) -> dict[str, Any]:
    if not ref.startswith("#/"):
        raise ValidationError(f"only local $ref is supported: {ref}")
    current: Any = root
    for part in ref[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if not isinstance(current, dict) or part not in current:
            raise ValidationError(f"unresolvable $ref: {ref}")
        current = current[part]
    if not isinstance(current, dict):
        raise ValidationError(f"$ref does not point to a schema: {ref}")
    return current


def validate_schema(instance: Any, schema: dict[str, Any], root: dict[str, Any], path: str = "$") -> None:
    if "$ref" in schema:
        validate_schema(instance, _resolve_ref(root, schema["$ref"]), root, path)
        return

    if "const" in schema and instance != schema["const"]:
        raise ValidationError(f"{path}: expected const {schema['const']!r}, got {instance!r}")
    if "enum" in schema and instance not in schema["enum"]:
        raise ValidationError(f"{path}: value {instance!r} is not one of {schema['enum']!r}")

    expected_type = schema.get("type")
    if expected_type is not None:
        candidates = expected_type if isinstance(expected_type, list) else [expected_type]
        if not any(_type_matches(instance, candidate) for candidate in candidates):
            raise ValidationError(f"{path}: expected type {expected_type}, got {type(instance).__name__}")

    if "allOf" in schema:
        for item in schema["allOf"]:
            validate_schema(instance, item, root, path)
    if "anyOf" in schema:
        errors: list[str] = []
        for item in schema["anyOf"]:
            try:
                validate_schema(instance, item, root, path)
                break
            except ValidationError as exc:
                errors.append(str(exc))
        else:
            raise ValidationError(f"{path}: no anyOf branch matched: {'; '.join(errors)}")
    if "oneOf" in schema:
        matches = 0
        errors = []
        for item in schema["oneOf"]:
            try:
                validate_schema(instance, item, root, path)
                matches += 1
            except ValidationError as exc:
                errors.append(str(exc))
        if matches != 1:
            raise ValidationError(f"{path}: expected exactly one oneOf match, got {matches}: {'; '.join(errors)}")

    if isinstance(instance, dict):
        for required in schema.get("required", []):
            if required not in instance:
                raise ValidationError(f"{path}: missing required property {required!r}")
        properties = schema.get("properties", {})
        for key, value in instance.items():
            if key in properties:
                validate_schema(value, properties[key], root, f"{path}.{key}")
            elif schema.get("additionalProperties") is False:
                raise ValidationError(f"{path}: unexpected property {key!r}")
            elif isinstance(schema.get("additionalProperties"), dict):
                validate_schema(value, schema["additionalProperties"], root, f"{path}.{key}")

    if isinstance(instance, list):
        if len(instance) < schema.get("minItems", 0):
            raise ValidationError(f"{path}: expected at least {schema['minItems']} items")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            raise ValidationError(f"{path}: expected at most {schema['maxItems']} items")
        if schema.get("uniqueItems"):
            serialized = [json.dumps(item, sort_keys=True) for item in instance]
            if len(set(serialized)) != len(serialized):
                raise ValidationError(f"{path}: array items must be unique")
        if "items" in schema:
            for index, item in enumerate(instance):
                validate_schema(item, schema["items"], root, f"{path}[{index}]")

    if isinstance(instance, str):
        if len(instance) < schema.get("minLength", 0):
            raise ValidationError(f"{path}: string is shorter than {schema['minLength']}")
        if "pattern" in schema and re.search(schema["pattern"], instance) is None:
            raise ValidationError(f"{path}: string does not match pattern {schema['pattern']!r}")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            raise ValidationError(f"{path}: expected value >= {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            raise ValidationError(f"{path}: expected value <= {schema['maximum']}")


def validate_against_schema(instance: Any, schema: dict[str, Any]) -> None:
    validate_schema(instance, schema, schema)


def validate_event_semantics(event: dict[str, Any]) -> tuple[bool, str, str]:
    """Return (actionable, status, reason)."""
    trigger = event["trigger"]
    issue = event["issue"]
    if issue["plan_key"] not in issue["branch"]:
        raise ValidationError("$.issue.branch must contain plan_key")

    repro_argv = event.get("repro_argv")
    if not isinstance(repro_argv, list) or not repro_argv:
        raise ValidationError("$.repro_argv must be a non-empty argv array")
    allowed_executables = {
        "python3",
        "python",
        "go",
        "node",
        "npm",
        "npx",
        "pnpm",
        "yarn",
        "make",
        "pytest",
        "cargo",
        "uv",
    }
    executable = Path(str(repro_argv[0])).name
    if executable not in allowed_executables:
        raise ValidationError(f"$.repro_argv[0] is not allowed: {executable}")
    if any(not isinstance(item, str) or not item for item in repro_argv):
        raise ValidationError("$.repro_argv must contain only non-empty strings")

    design_target = event.get("design_target")
    if design_target is not None:
        asset_dir = Path(design_target["asset_dir"])
        if asset_dir.is_absolute() or ".." in asset_dir.parts:
            raise ValidationError("$.design_target.asset_dir must be a safe relative path")

    if trigger == "ci_failed":
        ci = event.get("ci")
        if ci is None:
            raise ValidationError("$.ci is required for ci_failed")
        if ci["status"] == "flaky":
            return False, "ignored_flaky", "CI-1 classified the failure as flaky"
        if ci["status"] == "infra_failure":
            return False, "ignored_infra", "CI-1 classified the failure as infrastructure noise"
        if ci["status"] == "passed":
            raise ValidationError("$.ci.status cannot be passed for ci_failed")
        if ci["attempt"] < ci["max_attempts"]:
            raise ValidationError("$.ci.attempt must equal max_attempts before WF-E2 is awakened")
        return True, "", "CI-1 confirmed persistent failure"

    if trigger == "merge_conflict":
        if event.get("merge") is None:
            raise ValidationError("$.merge is required for merge_conflict")
        return True, "", "Merge Queue/Rebase conflict requires in-place repair"

    if trigger == "review_request_changes":
        review = event.get("review")
        if review is None:
            raise ValidationError("$.review is required for review_request_changes")
        if review["state"] != "request_changes":
            raise ValidationError("$.review.state must be request_changes")
        return True, "", "Request Changes requires semantic triage"

    if trigger == "t4_reject":
        t4 = event.get("t4")
        if t4 is None:
            raise ValidationError("$.t4 is required for t4_reject")
        if t4["verdict"] != "reject":
            raise ValidationError("$.t4.verdict must be reject")
        return True, "", "T4 rejection requires in-place repair"

    raise ValidationError(f"unsupported trigger: {trigger}")


def validate_result_semantics(result: dict[str, Any]) -> None:
    status = result["status"]
    slot = result["slot"]
    cleanup = result["cleanup"]
    push = result.get("push")

    if push is not None and push["branch"] != result["branch"]:
        raise ValidationError("$.push.branch must equal $.branch; 1 Issue = 1 Branch = 1 PR")
    if cleanup["released"] != slot["released"]:
        raise ValidationError("$.cleanup.released must equal $.slot.released")
    if slot["acquired"] and not slot["released"] and not cleanup["errors"]:
        raise ValidationError("an acquired but unreleased slot requires cleanup errors")

    if status == "pr_repushed":
        if push is None:
            raise ValidationError("pr_repushed requires $.push")
        if not slot["acquired"] or not slot["released"]:
            raise ValidationError("pr_repushed requires an acquired and released slot")
        if cleanup["worktree_preserved"]:
            raise ValidationError("pr_repushed cannot preserve the worktree")
        if result["round"] < 1 or result["round"] > 3:
            raise ValidationError("pr_repushed round must be between 1 and 3")
        if any(result["gates"][gate] != "passed" for gate in ("static", "failed_flow", "test_suite")):
            raise ValidationError("pr_repushed requires all deterministic gates to pass")

    if status == "blocked::design":
        if result.get("dcr") is None:
            raise ValidationError("blocked::design requires $.dcr")
        if push is not None:
            raise ValidationError("blocked::design cannot contain a push")
        if slot["acquired"] and not cleanup["worktree_preserved"]:
            raise ValidationError("blocked::design must preserve the acquired worktree")

    if status == "wait_human":
        if push is not None:
            raise ValidationError("wait_human cannot contain a push")
        if slot["acquired"] and not cleanup["worktree_preserved"]:
            raise ValidationError("wait_human must preserve the acquired worktree")

    if status.startswith("ignored_"):
        if push is not None:
            raise ValidationError("ignored results cannot contain a push")

    if status == "blocked" and slot["acquired"] and not slot["released"]:
        if not cleanup["errors"]:
            raise ValidationError("blocked with an unreleased slot must explain cleanup failure")

    if status == "wait_human":
        if push is not None:
            raise ValidationError("wait_human cannot contain a push")
        if slot["acquired"] and not cleanup["worktree_preserved"]:
            raise ValidationError("wait_human must preserve an acquired worktree")


def validate_event(path: Path, schema_path: Path) -> dict[str, Any]:
    event = load_json(path)
    schema = load_json(schema_path)
    validate_against_schema(event, schema)
    actionable, status, reason = validate_event_semantics(event)
    return {
        "valid": True,
        "actionable": actionable,
        "status": status or None,
        "reason": reason,
        "event_id": event["event_id"],
    }


def validate_result(path: Path, schema_path: Path) -> dict[str, Any]:
    result = load_json(path)
    schema = load_json(schema_path)
    validate_against_schema(result, schema)
    validate_result_semantics(result)
    return {
        "valid": True,
        "status": result["status"],
        "event_id": result["event_id"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate WF-E2 event/result JSON.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--event", type=Path, help="Event JSON path.")
    source.add_argument("--result", type=Path, help="Result JSON path.")
    parser.add_argument("--project-root", type=Path, default=Path("."))
    parser.add_argument(
        "--schema-dir",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "schemas",
        help="Directory containing pr-remediation-*.schema.json",
    )
    args = parser.parse_args(argv)

    schema_dir = args.schema_dir
    try:
        if args.event is not None:
            report = validate_event(args.event, schema_dir / "pr-remediation-event.schema.json")
        else:
            report = validate_result(args.result, schema_dir / "pr-remediation-result.schema.json")
    except ValidationError as exc:
        print(json.dumps({"valid": False, "error": str(exc)}, ensure_ascii=False))
        return 2

    print(json.dumps(report, ensure_ascii=False))
    if args.event is not None and not report["actionable"]:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
