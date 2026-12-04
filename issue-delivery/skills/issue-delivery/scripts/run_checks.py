#!/usr/bin/env python3
"""WF-E1 局部检查执行器（run_checks.py）。

职责：
  1. 零配置约定优于配置：无需任何 ``.issue-delivery.json`` 即可运行；
     * ``static``：自动探测项目技术栈（根目录或 ``server/`` 的 ``go.mod`` 执行
       ``go build ./...`` + ``go vet ./...``；根目录或 ``web/`` 的 ``tsconfig.json``
       执行 ``npx tsc --noEmit``）；
     * ``acceptance``：自动回退到 Issue Envelope 的 ``acceptance_criteria[].command``；
     * ``migrate`` / ``health``：未显式配置时视为空检查通过。
     （仍兼容可选 ``--config`` 覆盖，但绝不强制要求配置文件存在。）
  2. 命令一律是 **argv 数组**，以 ``shell=False`` 执行：禁止任何 shell 拼接与元字符解释。
  3. **Fail-Fast**：首个失败命令即停止后续命令，并结构化报告失败位置。
  4. 适配器：
     * ``command``（默认）：真实执行 argv 数组；
     * ``mock``（通过 ``--adapter mock`` 或可选配置开启）：不执行外部进程，仅登记命令。

用法：
    python3 scripts/run_checks.py --project-root <worktree> --issue-envelope <path> \
        --mode <static|migrate|health|acceptance> --plan-key <key> \
        [--adapter <auto|command|mock>] [--config <path>] [--json]

退出码：0 全部通过；1 普通失败（命令失败 / envelope 不符）；2 人工红线。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
PACKAGE_ROOT = SCRIPT_DIR.parent
SKILL_ROOT = PACKAGE_ROOT
SKILLS_ROOT = PACKAGE_ROOT.parent
RESOURCE_ROOT = None if SKILLS_ROOT.parent.name == ".agents" else PACKAGE_ROOT.parents[2]

_JSON_SCHEMA_DIR = SKILL_ROOT / "tools"
if not (_JSON_SCHEMA_DIR / "json_schema.py").is_file() and RESOURCE_ROOT is not None:
    _JSON_SCHEMA_DIR = RESOURCE_ROOT / "tools"
if str(_JSON_SCHEMA_DIR) not in sys.path:
    sys.path.insert(0, str(_JSON_SCHEMA_DIR))

import json_schema  # noqa: E402

SCHEMA_DIR = SKILL_ROOT / "schemas"
ISSUE_ENVELOPE_SCHEMA = SCHEMA_DIR / "issue-envelope.schema.json"
DEFAULT_CONFIG_FILENAME = ".issue-delivery.json"
MODES = ("static", "migrate", "health", "acceptance")

DEFAULT_CONFIG: dict[str, Any] = {
    "schema_version": "1.0",
    "adapter": "command",
    "timeout_seconds": 600,
    "commands": {mode: [] for mode in MODES},
    "env": {},
    "mock": {"fail_patterns": [], "fail_returncode": 1},
    "slot": {"api_port_base": 18000, "web_port_base": 15000, "database_template": "app_slot_{slot_id}"},
}


# --------------------------------------------------------------------------- #
# 通用工具
# --------------------------------------------------------------------------- #
def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _expand(template: str, mapping: dict[str, Any]) -> str:
    def _replace(match: re.Match[str]) -> str:
        return str(mapping.get(match.group(1), match.group(0)))

    return re.sub(r"\{([a-zA-Z0-9_]+)\}", _replace, template)


def normalize_config_aliases(config: dict[str, Any]) -> dict[str, Any]:
    """兼容两种配置命名：``commands``/``checks``、``slot.min``/``min_id`` 等。"""
    slot = config.setdefault("slot", {})
    slot.setdefault("min_id", slot.get("min", 1))
    slot.setdefault("max_id", slot.get("max", 8))
    slot.setdefault("api_port_base", slot.get("apiBasePort", 18000))
    slot.setdefault("web_port_base", slot.get("webBasePort", 15000))
    slot.setdefault("database_template", slot.get("databaseTemplate", "app_slot_{slot_id}"))
    checks = config.get("checks")
    if isinstance(checks, dict):
        commands = dict(config.get("commands") or {})
        for mode, mode_commands in checks.items():
            if not commands.get(mode):
                commands[mode] = mode_commands
        config["commands"] = commands
    if "adapter" not in config and isinstance(config.get("runtime"), dict):
        config["adapter"] = config["runtime"].get("adapter", "command")
    return config


def load_config(project_root: Path, config_path: str | None) -> tuple[dict[str, Any], str]:
    """加载可选配置；未提供或文件不存在时直接返回零配置约定默认值。"""
    candidates: list[Path] = []
    if config_path:
        candidates.append(Path(config_path).expanduser())
    else:
        candidates.append(project_root / DEFAULT_CONFIG_FILENAME)
        candidates.append(project_root.parent / DEFAULT_CONFIG_FILENAME)

    config = dict(DEFAULT_CONFIG)
    used = ""
    for candidate in candidates:
        if candidate.is_file():
            data = _read_json(candidate)
            if isinstance(data, dict):
                config = _deep_merge(config, data)
                if "adapter" not in data and isinstance(data.get("runtime"), dict) and data["runtime"].get("adapter"):
                    config["adapter"] = data["runtime"]["adapter"]
            used = str(candidate)
            break
    return normalize_config_aliases(config), used


# --------------------------------------------------------------------------- #
# 适配器
# --------------------------------------------------------------------------- #
class MockAdapter:
    """干跑适配器：不启动任何外部进程。"""

    name = "mock"

    def __init__(self, fail_patterns: list[str] | None = None, fail_returncode: int = 1) -> None:
        self.fail_patterns = [str(item) for item in (fail_patterns or [])]
        self.fail_returncode = int(fail_returncode)
        self.calls: list[list[str]] = []

    def run(self, argv: list[str], cwd: Path, env: dict[str, str], timeout: int) -> dict[str, Any]:
        self.calls.append(list(argv))
        for pattern in self.fail_patterns:
            if pattern and any(pattern in part for part in argv):
                return {
                    "argv": list(argv),
                    "returncode": self.fail_returncode,
                    "stdout": "",
                    "stderr": f"mock 适配器按 fail_patterns={pattern!r} 模拟失败",
                    "duration_ms": 0,
                }
        return {"argv": list(argv), "returncode": 0, "stdout": "", "stderr": "", "duration_ms": 0}


class CommandAdapter:
    """真实进程适配器：argv 数组 + shell=False。"""

    name = "command"

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def run(self, argv: list[str], cwd: Path, env: dict[str, str], timeout: int) -> dict[str, Any]:
        self.calls.append(list(argv))
        started = time.monotonic()
        try:
            proc = subprocess.run(
                argv,
                cwd=str(cwd),
                env=env,
                capture_output=True,
                text=True,
                shell=False,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return {
                "argv": list(argv),
                "returncode": 124,
                "stdout": "",
                "stderr": f"命令超时（>{timeout}s）",
                "duration_ms": int((time.monotonic() - started) * 1000),
            }
        except OSError as exc:
            return {
                "argv": list(argv),
                "returncode": 127,
                "stdout": "",
                "stderr": f"无法启动命令: {exc}",
                "duration_ms": int((time.monotonic() - started) * 1000),
            }
        return {
            "argv": list(argv),
            "returncode": proc.returncode,
            "stdout": proc.stdout or "",
            "stderr": proc.stderr or "",
            "duration_ms": int((time.monotonic() - started) * 1000),
        }


# --------------------------------------------------------------------------- #
# 命令解析与零配置自动探测
# --------------------------------------------------------------------------- #
def _normalize_commands(raw: Any) -> list[list[str]]:
    """把配置里的命令统一成 argv 数组；字符串命令用 shlex 拆分（不做 shell 解释）。"""
    commands: list[list[str]] = []
    for item in raw or []:
        if isinstance(item, str):
            argv = shlex.split(item)
        elif isinstance(item, (list, tuple)):
            argv = [str(part) for part in item]
        else:
            continue
        if argv:
            commands.append(argv)
    return commands


def auto_detect_static_commands(project_root: Path) -> list[list[str]]:
    """按仓库常见目录约定自动探测静态检查命令（零配置开箱即用）。"""
    detected: list[list[str]] = []
    if (project_root / "go.mod").is_file():
        detected.append(["go", "build", "./..."])
        detected.append(["go", "vet", "./..."])
    elif (project_root / "server" / "go.mod").is_file():
        detected.append(["go", "-C", "server", "build", "./..."])
        detected.append(["go", "-C", "server", "vet", "./..."])

    if (project_root / "tsconfig.json").is_file() and (project_root / "package.json").is_file():
        detected.append(["npx", "tsc", "--noEmit"])
    elif (project_root / "web" / "tsconfig.json").is_file() and (project_root / "web" / "package.json").is_file():
        detected.append(["npx", "tsc", "-p", "web/tsconfig.json", "--noEmit"])
    return detected


def collect_commands(
    mode: str,
    config: dict[str, Any],
    envelope: dict[str, Any],
    mapping: dict[str, Any],
    project_root: Path | None = None,
) -> list[list[str]]:
    """按 mode 汇总待执行命令；static 自动探测，acceptance 回退到 envelope 验收命令。"""
    raw = (config.get("commands") or {}).get(mode)
    commands = _normalize_commands(raw)
    if not commands and mode == "static" and project_root is not None:
        commands = auto_detect_static_commands(project_root)
    if not commands and mode == "acceptance":
        for ac in envelope.get("acceptance_criteria") or []:
            if not isinstance(ac, dict):
                continue
            command = str(ac.get("command") or "").strip()
            if not command:
                continue
            argv = shlex.split(command)
            if argv:
                commands.append(argv)
    expanded: list[list[str]] = []
    for argv in commands:
        expanded.append([_expand(part, mapping) for part in argv])
    return expanded


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #
def run_checks(
    project_root: Path,
    issue_envelope_path: Path,
    mode: str,
    plan_key: str,
    config: dict[str, Any],
    config_used: str,
    slot_id: int = 0,
    adapter_override: str = "",
) -> dict[str, Any]:
    adapter_name = (adapter_override or str(config.get("adapter", "command"))).lower()
    result: dict[str, Any] = {
        "status": "failed",
        "script": "run_checks",
        "mode": mode,
        "plan_key": plan_key,
        "adapter": adapter_name,
        "config": config_used or "auto-detected",
        "commands": [],
        "failed_command": None,
        "errors": [],
        "warnings": [],
    }

    if mode not in MODES:
        result["errors"].append(f"未知 mode: {mode}")
        return result

    envelope = _read_json(issue_envelope_path)
    if not isinstance(envelope, dict):
        result["errors"].append(f"无法读取 issue envelope: {issue_envelope_path}")
        return result

    schema = _read_json(ISSUE_ENVELOPE_SCHEMA) or {}
    schema_errors = json_schema.validate_instance(envelope, schema)
    if schema_errors:
        result["errors"].extend(f"issue envelope: {msg}" for msg in schema_errors)
        return result

    envelope_plan_key = str(envelope.get("plan_key") or "")
    if plan_key and envelope_plan_key and envelope_plan_key != plan_key:
        result["errors"].append(
            f"issue envelope plan_key={envelope_plan_key!r} 与 --plan-key {plan_key!r} 不一致"
        )
        return result

    slot_cfg = config.get("slot") or {}
    api_base = int(slot_cfg.get("api_port_base", 18000))
    web_base = int(slot_cfg.get("web_port_base", 15000))
    db_template = str(slot_cfg.get("database_template", "app_slot_{slot_id}"))
    mapping = {
        "slot_id": slot_id,
        "plan_key": plan_key or envelope_plan_key,
        "api_port": api_base + int(slot_id),
        "web_port": web_base + int(slot_id),
        "database": _expand(db_template, {"slot_id": slot_id}),
        "project_root": str(project_root),
    }

    env = dict(os.environ)
    env.update(
        {
            "SLOT_ID": str(slot_id),
            "API_PORT": str(mapping["api_port"]),
            "WEB_PORT": str(mapping["web_port"]),
            "DATABASE_NAME": str(mapping["database"]),
            "DATABASE": str(mapping["database"]),
            "PLAN_KEY": str(mapping["plan_key"]),
        }
    )
    for key, value in (config.get("env") or {}).items():
        env[str(key)] = _expand(str(value), mapping)

    commands = collect_commands(mode, config, envelope, mapping, project_root=project_root)
    if not commands:
        result["warnings"].append(f"mode={mode} 未探测到待执行命令，视为空检查通过")
        result["status"] = "ok"
        return result

    if adapter_name == "mock":
        mock_cfg = config.get("mock") or {}
        adapter: Any = MockAdapter(
            fail_patterns=mock_cfg.get("fail_patterns") or [],
            fail_returncode=int(mock_cfg.get("fail_returncode", 1)),
        )
    elif adapter_name == "command":
        adapter = CommandAdapter()
    else:
        result["errors"].append(f"未知适配器: {adapter_name}（仅支持 mock / command）")
        return result
    result["adapter"] = adapter_name

    timeout = int(config.get("timeout_seconds", 600))
    for argv in commands:
        outcome = adapter.run(argv, project_root, env, timeout)
        result["commands"].append(outcome)
        if outcome["returncode"] != 0:
            result["failed_command"] = outcome
            result["errors"].append(
                f"检查失败（Fail-Fast 停止）：`{' '.join(argv)}` 退出码 {outcome['returncode']}"
            )
            break

    if result["failed_command"] is None:
        result["status"] = "ok"
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="WF-E1 局部检查执行器（零配置开箱即用）")
    parser.add_argument("--project-root", required=True, help="工作树根目录")
    parser.add_argument("--issue-envelope", required=True, help="issue envelope JSON 路径")
    parser.add_argument("--mode", required=True, choices=list(MODES))
    parser.add_argument("--plan-key", default="")
    parser.add_argument("--config", default="", help="可选配置文件覆盖路径（无需提供）")
    parser.add_argument("--adapter", default="auto", choices=["auto", "command", "mock"], help="执行适配器（默认 auto，零配置时为 command）")
    parser.add_argument("--slot-id", type=int, default=0)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    project_root = Path(args.project_root).expanduser().resolve()
    envelope_path = Path(args.issue_envelope).expanduser().resolve()

    config, config_used = load_config(project_root, args.config or None)
    adapter_override = "" if args.adapter == "auto" else args.adapter
    payload = run_checks(
        project_root=project_root,
        issue_envelope_path=envelope_path,
        mode=args.mode,
        plan_key=args.plan_key,
        config=config,
        config_used=config_used,
        slot_id=args.slot_id,
        adapter_override=adapter_override,
    )

    code = 0 if payload.get("status") == "ok" else 1
    if args.json:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        sys.stdout.flush()
    else:
        for message in payload.get("errors", []):
            print(f"[ERROR] {message}")
        for message in payload.get("warnings", []):
            print(f"[WARN] {message}")
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
