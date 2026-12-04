#!/usr/bin/env python3
"""Zero-dependency JSON Schema validator for the agentic-ui-system contracts.

Extended from ``agentic-admin-spec/skills/admin-spec/scripts/json_schema.py`` with
the extra keywords the UI-system contracts need:

* ``additionalProperties`` / ``patternProperties`` / ``propertyNames``
* ``allOf`` / ``anyOf`` / ``oneOf`` / ``not``
* ``if`` / ``then`` / ``else``
* ``dependentRequired`` / ``dependentSchemas``
* ``prefixItems`` / ``minProperties`` / ``maxProperties`` / ``maxLength``
* ``exclusiveMinimum`` / ``exclusiveMaximum`` / ``multipleOf``
* local ``$ref`` resolution (``#/$defs/x``, ``#/definitions/x`` and JSON pointers)

Only the subset used by ``${skillRoot}/schemas/*.schema.json`` is supported.
Unknown keywords are ignored (JSON Schema default behaviour).
"""

from __future__ import annotations

import re
from typing import Any


def _matches_type(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "null":
        return value is None
    return True


def _resolve_ref(root: Any, ref: str) -> Any:
    """Resolve a local JSON pointer. Returns the root schema when unresolvable."""
    if not ref.startswith("#"):
        return root
    pointer = ref[1:]
    if pointer in ("", "/"):
        return root
    node = root
    for raw in pointer.split("/")[1:]:
        token = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(node, list):
            try:
                node = node[int(token)]
            except (ValueError, IndexError):
                return root
        elif isinstance(node, dict):
            if token not in node:
                return root
            node = node[token]
        else:
            return root
    return node


def validate_instance(
    value: Any,
    schema: dict[str, Any],
    path: str = "$",
    root: dict[str, Any] | None = None,
) -> list[str]:
    """Return deterministic, human-readable validation errors for ``value``."""
    errors: list[str] = []
    if root is None:
        root = schema if isinstance(schema, dict) else {}

    if "$ref" in schema and isinstance(schema["$ref"], str):
        target = _resolve_ref(root, schema["$ref"])
        if isinstance(target, dict):
            errors.extend(validate_instance(value, target, path, root))
        # sibling keywords of $ref are still applied (2020-12 semantics)

    expected_type = schema.get("type")
    if expected_type is not None:
        allowed = expected_type if isinstance(expected_type, list) else [expected_type]
        if not any(_matches_type(value, item) for item in allowed):
            return [f"{path}: 类型应为 {allowed}，当前为 {type(value).__name__}"]

    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: 必须等于 {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: 必须属于 {schema['enum']!r}，当前为 {value!r}")

    if isinstance(value, str):
        min_length = schema.get("minLength")
        if min_length is not None and len(value) < min_length:
            errors.append(f"{path}: 字符串长度不能小于 {min_length}")
        max_length = schema.get("maxLength")
        if max_length is not None and len(value) > max_length:
            errors.append(f"{path}: 字符串长度不能大于 {max_length}")
        pattern = schema.get("pattern")
        if pattern is not None and re.search(pattern, value) is None:
            errors.append(f"{path}: 字符串不匹配 pattern {pattern!r}")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        minimum = schema.get("minimum")
        maximum = schema.get("maximum")
        if minimum is not None and value < minimum:
            errors.append(f"{path}: 数值不能小于 {minimum}")
        if maximum is not None and value > maximum:
            errors.append(f"{path}: 数值不能大于 {maximum}")
        exclusive_min = schema.get("exclusiveMinimum")
        exclusive_max = schema.get("exclusiveMaximum")
        if exclusive_min is not None and value <= exclusive_min:
            errors.append(f"{path}: 数值必须大于 {exclusive_min}")
        if exclusive_max is not None and value >= exclusive_max:
            errors.append(f"{path}: 数值必须小于 {exclusive_max}")
        multiple_of = schema.get("multipleOf")
        if multiple_of:
            quotient = value / multiple_of
            if abs(quotient - round(quotient)) > 1e-9:
                errors.append(f"{path}: 数值必须是 {multiple_of} 的倍数")

    if isinstance(value, list):
        min_items = schema.get("minItems")
        max_items = schema.get("maxItems")
        if min_items is not None and len(value) < min_items:
            errors.append(f"{path}: 数组元素数量不能少于 {min_items}")
        if max_items is not None and len(value) > max_items:
            errors.append(f"{path}: 数组元素数量不能大于 {max_items}")
        if schema.get("uniqueItems") is True:
            serialized = [repr(item) for item in value]
            if len(set(serialized)) != len(serialized):
                errors.append(f"{path}: 数组元素必须唯一")
        prefix_items = schema.get("prefixItems")
        if isinstance(prefix_items, list):
            for index, item_schema in enumerate(prefix_items):
                if index < len(value) and isinstance(item_schema, dict):
                    errors.extend(validate_instance(value[index], item_schema, f"{path}[{index}]", root))
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            offset = len(prefix_items) if isinstance(prefix_items, list) else 0
            for index, item in enumerate(value[offset:], start=offset):
                errors.extend(validate_instance(item, item_schema, f"{path}[{index}]", root))

    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}: 缺少必填字段 {key}")
        min_properties = schema.get("minProperties")
        if min_properties is not None and len(value) < min_properties:
            errors.append(f"{path}: 字段数量不能少于 {min_properties}")
        max_properties = schema.get("maxProperties")
        if max_properties is not None and len(value) > max_properties:
            errors.append(f"{path}: 字段数量不能大于 {max_properties}")
        properties = schema.get("properties") or {}
        pattern_properties = schema.get("patternProperties") or {}
        additional = schema.get("additionalProperties")
        for key, item in value.items():
            handled = False
            if key in properties and isinstance(properties[key], dict):
                errors.extend(validate_instance(item, properties[key], f"{path}.{key}", root))
                handled = True
            for pattern, item_schema in pattern_properties.items():
                if isinstance(item_schema, dict) and re.search(pattern, key):
                    errors.extend(validate_instance(item, item_schema, f"{path}.{key}", root))
                    handled = True
            if not handled and additional is not None:
                if additional is False:
                    errors.append(f"{path}: 不允许的额外字段 {key}")
                elif isinstance(additional, dict):
                    errors.extend(validate_instance(item, additional, f"{path}.{key}", root))
            property_names = schema.get("propertyNames")
            if isinstance(property_names, dict):
                errors.extend(validate_instance(key, property_names, f"{path}.{key}(字段名)", root))
        for key, dependents in (schema.get("dependentRequired") or {}).items():
            if key in value:
                for dependent in dependents:
                    if dependent not in value:
                        errors.append(f"{path}: 字段 {key} 存在时必须同时提供 {dependent}")

    for branch in schema.get("allOf", []) or []:
        if isinstance(branch, dict):
            errors.extend(validate_instance(value, branch, path, root))

    if "anyOf" in schema:
        branch_errors: list[list[str]] = []
        matched = False
        for branch in schema["anyOf"]:
            current = validate_instance(value, branch, path, root)
            if current:
                branch_errors.append(current)
            else:
                matched = True
                break
        if not matched:
            errors.append(f"{path}: anyOf 无匹配分支" + (f"（首个分支错误：{branch_errors[0][0]}）" if branch_errors else ""))

    if "oneOf" in schema:
        matches = 0
        branch_errors = []
        for branch in schema["oneOf"]:
            current = validate_instance(value, branch, path, root)
            if current:
                branch_errors.append(current)
            else:
                matches += 1
        if matches != 1:
            if matches == 0:
                errors.extend(branch_errors[0] if branch_errors else [f"{path}: oneOf 无匹配分支"])
            else:
                errors.append(f"{path}: oneOf 匹配到多个分支")

    if "not" in schema and isinstance(schema["not"], dict):
        if not validate_instance(value, schema["not"], path, root):
            errors.append(f"{path}: 不应匹配 not 分支")

    if "if" in schema and isinstance(schema["if"], dict):
        condition_failed = validate_instance(value, schema["if"], path, root)
        branch_name = "else" if condition_failed else "then"
        branch = schema.get(branch_name)
        if isinstance(branch, dict):
            errors.extend(validate_instance(value, branch, path, root))

    for key, dependents in (schema.get("dependentSchemas") or {}).items():
        if isinstance(value, dict) and key in value and isinstance(dependents, dict):
            errors.extend(validate_instance(value, dependents, path, root))

    return errors


def load_schema(path: str) -> dict[str, Any]:
    """Load a schema file. Raises ``OSError`` / ``ValueError`` on failure."""
    import json
    from pathlib import Path

    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"schema root must be an object: {path}")
    return data
