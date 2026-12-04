#!/usr/bin/env python3
"""Minimal zero-dependency JSON Schema validator for WF-E1 contracts.

Supports the Draft 2020-12 keywords used by this repository: ``type``,
``required``, ``properties``, ``additionalProperties``, ``items``, ``minItems``,
``maxItems``, ``minLength``, ``enum``, ``const``, ``pattern``, ``uniqueItems``,
``minimum``, ``maximum`` and ``oneOf``.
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


def validate_instance(value: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    """Return deterministic, human-readable validation errors for ``value``."""
    errors: list[str] = []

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

    if isinstance(value, list):
        min_items = schema.get("minItems")
        max_items = schema.get("maxItems")
        if min_items is not None and len(value) < min_items:
            errors.append(f"{path}: 数组元素数量不能少于 {min_items}")
        if max_items is not None and len(value) > max_items:
            errors.append(f"{path}: 数组元素数量不能超过 {max_items}")
        if schema.get("uniqueItems") is True:
            serialized = [repr(item) for item in value]
            if len(set(serialized)) != len(serialized):
                errors.append(f"{path}: 数组元素必须唯一")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(value):
                errors.extend(validate_instance(item, item_schema, f"{path}[{index}]"))

    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}: 缺少必填字段 {key}")
        properties = schema.get("properties") or {}
        for key, item_schema in properties.items():
            if key in value and isinstance(item_schema, dict):
                errors.extend(validate_instance(value[key], item_schema, f"{path}.{key}"))

        additional = schema.get("additionalProperties")
        if additional is False:
            for key in sorted(set(value) - set(properties)):
                errors.append(f"{path}: 包含未声明字段 {key}")
        elif isinstance(additional, dict):
            for key in sorted(set(value) - set(properties)):
                errors.extend(validate_instance(value[key], additional, f"{path}.{key}"))

    if "oneOf" in schema:
        matches = 0
        branch_errors: list[list[str]] = []
        for branch in schema["oneOf"]:
            current = validate_instance(value, branch, path)
            if not current:
                matches += 1
            else:
                branch_errors.append(current)
        if matches != 1:
            if matches == 0:
                errors.extend(branch_errors[0] if branch_errors else [f"{path}: oneOf 无匹配分支"])
            else:
                errors.append(f"{path}: oneOf 匹配到多个分支")

    return errors
