#!/usr/bin/env python3
"""WF-E1 临时隔离槽位（SLOT_ID）管理器（slot_manager.py）。

职责：
  1. ``allocate``：为单个 Issue 分配唯一空闲 ``SLOT_ID``，创建独立 Worktree
     （分支 ``feat/<plan_key>-<slug>``），并派生端口与数据库名：
     ``API_PORT = 18000 + SLOT_ID``、``WEB_PORT = 15000 + SLOT_ID``、``DB = app_slot_<SLOT_ID>``。
  2. ``release``：停服 + 释放端口 + 归还数据库 + 回收 Worktree；
     **幂等**（重复释放不报错），**脏 Worktree 一律保留**（对齐
     ``internal/integration`` 的 "no force-delete of dirty worktree" 语义）。
  3. ``status``：列出全部租约。
  4. ``sweep``：清理租约已过期（或 Worktree 已消失）的僵尸槽位。

通用 command / mock adapter：
  * ``service`` 与 ``database`` 两类副作用命令由配置指定，命令一律是 argv 数组，
    以 ``shell=False`` 执行，禁止任何 shell 拼接；
  * ``adapter=mock`` 时不执行任何外部进程，只登记意图（供 CI / 干跑使用）；
  * ``adapter=command`` 时真实执行 argv 数组。

用法：
    python3 scripts/slot_manager.py allocate --project-root <root> --plan-key <key> \
        --branch <branch> --base-ref <ref> [--config <path>] [--artifacts-dir <dir>] [--json]
    python3 scripts/slot_manager.py release --project-root <root> --plan-key <key> \
        [--preserve-worktree] [--artifacts-dir <dir>] [--json]
    python3 scripts/slot_manager.py status --project-root <root> [--json]
    python3 scripts/slot_manager.py sweep --project-root <root> [--json]

退出码：0 成功；1 普通失败；2 人工红线。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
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

REGISTRY_RELATIVE = Path(".issue-delivery") / "slots.json"
DEFAULT_CONFIG_FILENAME = ".issue-delivery.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "schema_version": "1.0",
    "slot": {
        "min_id": 1,
        "max_id": 8,
        "lease_ttl_seconds": 1800,
        "worktree_root": "../.worktrees",
        "worktree_dir_template": "{plan_key}",
        "api_port_base": 18000,
        "web_port_base": 15000,
        "database_template": "app_slot_{slot_id}",
    },
    "worktree": {"adapter": "command"},
    "service": {"adapter": "mock", "start_command": [], "stop_command": []},
    "database": {"adapter": "mock", "create_command": [], "drop_command": []},
}


# --------------------------------------------------------------------------- #
# 通用工具
# --------------------------------------------------------------------------- #
def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _iso(moment: datetime) -> str:
    return moment.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse_iso(value: str) -> datetime | None:
    if not value:
        return None
    text = value.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _write_json_atomic(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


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


@dataclass
class CommandResult:
    argv: list[str]
    returncode: int
    stdout: str = ""
    stderr: str = ""

    @property
    def ok(self) -> bool:
        return self.returncode == 0


class MockAdapter:
    """不触碰任何外部进程的适配器：只登记被调用的命令。"""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def run(self, argv: list[str], cwd: Path | None = None, env: dict[str, str] | None = None) -> CommandResult:
        self.calls.append(list(argv))
        return CommandResult(argv=list(argv), returncode=0, stdout="", stderr="")


class CommandAdapter:
    """真实执行 argv 数组（shell=False）。"""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def run(self, argv: list[str], cwd: Path | None = None, env: dict[str, str] | None = None) -> CommandResult:
        self.calls.append(list(argv))
        try:
            proc = subprocess.run(
                argv,
                cwd=str(cwd) if cwd else None,
                env=env,
                capture_output=True,
                text=True,
                shell=False,
            )
        except OSError as exc:
            return CommandResult(argv=list(argv), returncode=127, stdout="", stderr=str(exc))
        return CommandResult(argv=list(argv), returncode=proc.returncode, stdout=proc.stdout or "", stderr=proc.stderr or "")


def _make_adapter(name: str) -> MockAdapter | CommandAdapter:
    return MockAdapter() if name == "mock" else CommandAdapter()


# --------------------------------------------------------------------------- #
# 配置与注册表
# --------------------------------------------------------------------------- #
def normalize_config_aliases(config: dict[str, Any]) -> dict[str, Any]:
    """兼容两种配置命名：``commands``/``checks``、``slot.min``/``min_id`` 等。"""
    slot = config.setdefault("slot", {})
    slot.setdefault("min_id", slot.get("min", 1))
    slot.setdefault("max_id", slot.get("max", 8))
    slot.setdefault("api_port_base", slot.get("apiBasePort", 18000))
    slot.setdefault("web_port_base", slot.get("webBasePort", 15000))
    slot.setdefault("database_template", slot.get("databaseTemplate", "app_slot_{slot_id}"))
    slot.setdefault("lease_ttl_seconds", slot.get("leaseTtlSeconds", 1800))
    slot.setdefault(
        "worktree_root",
        slot.get("worktreeRoot") or config.get("worktreeRoot") or DEFAULT_CONFIG["slot"]["worktree_root"],
    )
    checks = config.get("checks")
    if isinstance(checks, dict):
        commands = dict(config.get("commands") or {})
        for mode, mode_commands in checks.items():
            if not commands.get(mode):
                commands[mode] = mode_commands
        config["commands"] = commands
    if "adapter" not in config and isinstance(config.get("runtime"), dict):
        config["adapter"] = config["runtime"].get("adapter", "mock")
    if isinstance(config.get("runtime"), dict) and "service" not in config:
        config["service"] = {
            "adapter": config["runtime"].get("adapter", "mock"),
            "start_command": config["runtime"].get("start_command") or [],
            "stop_command": config["runtime"].get("stop_command") or [],
        }
    return config


def load_config(project_root: Path, config_path: str | None) -> dict[str, Any]:
    candidates: list[Path] = []
    if config_path:
        candidates.append(Path(config_path).expanduser())
    else:
        candidates.append(project_root / DEFAULT_CONFIG_FILENAME)
        candidates.append(project_root.parent / DEFAULT_CONFIG_FILENAME)

    config = dict(DEFAULT_CONFIG)
    for candidate in candidates:
        if candidate.is_file():
            data = _read_json(candidate)
            if isinstance(data, dict):
                config = _deep_merge(config, data)
            break
    return normalize_config_aliases(config)


def registry_path(project_root: Path) -> Path:
    return project_root / REGISTRY_RELATIVE


def load_registry(project_root: Path) -> dict[str, Any]:
    data = _read_json(registry_path(project_root))
    if not isinstance(data, dict) or not isinstance(data.get("slots"), dict):
        return {"schema_version": "1.0", "slots": {}}
    return data


def save_registry(project_root: Path, registry: dict[str, Any]) -> None:
    _write_json_atomic(registry_path(project_root), registry)


# --------------------------------------------------------------------------- #
# Git 辅助
# --------------------------------------------------------------------------- #
def _git(project_root: Path, argv: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        ["git", "-C", str(project_root), *argv],
        capture_output=True,
        text=True,
        shell=False,
    )
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(argv)} 失败（退出码 {proc.returncode}）：{(proc.stderr or proc.stdout or '').strip()}"
        )
    return proc


def _worktree_is_dirty(worktree: Path) -> bool:
    """脏判定：``git status --porcelain`` 非空即视为脏；命令失败按"脏"处理（保守保留）。"""
    try:
        proc = subprocess.run(
            ["git", "-C", str(worktree), "status", "--porcelain"],
            capture_output=True,
            text=True,
            shell=False,
        )
    except OSError:
        return True
    if proc.returncode != 0:
        return True
    return bool((proc.stdout or "").strip())


# --------------------------------------------------------------------------- #
# allocate
# --------------------------------------------------------------------------- #
def allocate(
    project_root: Path,
    plan_key: str,
    branch: str,
    base_ref: str,
    config: dict[str, Any],
    artifacts_dir: Path | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "status": "failed",
        "script": "slot_manager",
        "action": "allocate",
        "plan_key": plan_key,
        "branch": branch,
        "base_ref": base_ref,
        "slot_id": None,
        "api_port": None,
        "web_port": None,
        "database": None,
        "worktree_path": "",
        "worktree_status": "not_created",
        "lease_expires_at": "",
        "reused": False,
        "errors": [],
        "warnings": [],
    }
    if not plan_key:
        result["errors"].append("--plan-key 不能为空")
        return result
    if not branch:
        result["errors"].append("--branch 不能为空")
        return result
    if plan_key.lower() not in branch.lower():
        result["errors"].append(f"分支 {branch!r} 必须包含 plan_key {plan_key!r}（1 Issue = 1 Branch）")
        return result

    slot_cfg = config.get("slot") or {}
    min_id = int(slot_cfg.get("min_id", 1))
    max_id = int(slot_cfg.get("max_id", 8))
    ttl = int(slot_cfg.get("lease_ttl_seconds", 1800))
    api_base = int(slot_cfg.get("api_port_base", 18000))
    web_base = int(slot_cfg.get("web_port_base", 15000))
    db_template = str(slot_cfg.get("database_template", "app_slot_{slot_id}"))

    registry = load_registry(project_root)
    slots: dict[str, Any] = registry.setdefault("slots", {})
    now = _now()

    existing = slots.get(plan_key)
    if existing:
        expires = _parse_iso(str(existing.get("lease_expires_at") or ""))
        if expires is None or expires > now:
            result.update(
                {
                    "status": "allocated",
                    "slot_id": existing.get("slot_id"),
                    "api_port": existing.get("api_port"),
                    "web_port": existing.get("web_port"),
                    "database": existing.get("database"),
                    "worktree_path": existing.get("worktree_path", ""),
                    "worktree_status": existing.get("worktree_status", "not_created"),
                    "lease_expires_at": existing.get("lease_expires_at", ""),
                    "reused": True,
                }
            )
            result["warnings"].append(f"plan_key {plan_key} 已有活跃租约，复用槽位 {existing.get('slot_id')}")
            return result
        slots.pop(plan_key, None)

    used = {int(entry.get("slot_id", -1)) for entry in slots.values()}
    chosen: int | None = None
    for candidate in range(min_id, max_id + 1):
        if candidate not in used:
            chosen = candidate
            break
    if chosen is None:
        result["errors"].append(f"槽位耗尽：{min_id}-{max_id} 全部被占用")
        return result

    worktree_root = Path(str(slot_cfg.get("worktree_root", ".worktrees"))).expanduser()
    if not worktree_root.is_absolute():
        worktree_root = project_root / worktree_root
    dir_template = str(slot_cfg.get("worktree_dir_template", "{plan_key}"))
    worktree_path = worktree_root / _expand(dir_template, {"plan_key": plan_key, "slot_id": chosen})

    api_port = api_base + chosen
    web_port = web_base + chosen
    database = _expand(db_template, {"slot_id": chosen, "plan_key": plan_key})

    worktree_adapter = _make_adapter(str((config.get("worktree") or {}).get("adapter", "command")))
    worktree_status = "not_created"
    try:
        worktree_path.parent.mkdir(parents=True, exist_ok=True)
        if worktree_path.exists():
            worktree_status = "preserved"
            result["warnings"].append(f"Worktree 目录已存在，复用: {worktree_path}")
        else:
            if isinstance(worktree_adapter, MockAdapter):
                worktree_adapter.run(
                    ["git", "worktree", "add", "-b", branch, str(worktree_path), base_ref],
                    cwd=project_root,
                )
                worktree_status = "not_created"
                result["warnings"].append("mock 适配器：未真实创建 Worktree")
            else:
                try:
                    _git(project_root, ["worktree", "add", "-b", branch, str(worktree_path), base_ref])
                except RuntimeError as exc:
                    proc = _git(
                        project_root,
                        ["worktree", "add", str(worktree_path), branch],
                        check=False,
                    )
                    if proc.returncode != 0:
                        raise RuntimeError(f"{exc}；复用既有分支亦失败：{(proc.stderr or '').strip()}") from exc
                worktree_status = "created"
    except RuntimeError as exc:
        result["errors"].append(f"Worktree 创建失败: {exc}")
        return result

    env = {
        "SLOT_ID": str(chosen),
        "API_PORT": str(api_port),
        "WEB_PORT": str(web_port),
        "DATABASE_NAME": database,
        "DATABASE": database,
        "WORKTREE_PATH": str(worktree_path),
    }
    mapping = {
        "slot_id": chosen,
        "plan_key": plan_key,
        "api_port": api_port,
        "web_port": web_port,
        "database": database,
        "worktree_path": str(worktree_path),
        "project_root": str(project_root),
    }

    service_cfg = config.get("service") or {}
    service_adapter = _make_adapter(str(service_cfg.get("adapter", "mock")))
    for key, cmd_key in (("start_command", "start"), ("create_command", "create")):
        raw = service_cfg.get(key) if cmd_key == "start" else (config.get("database") or {}).get(key)
        argv = [str(_expand(part, mapping)) for part in (raw or [])]
        if not argv:
            continue
        adapter = service_adapter if cmd_key == "start" else _make_adapter(str((config.get("database") or {}).get("adapter", "mock")))
        outcome = adapter.run(argv, cwd=project_root, env={**os.environ, **env})
        if not outcome.ok:
            result["errors"].append(f"{cmd_key} 命令失败（退出码 {outcome.returncode}）：{' '.join(argv)}")
            return result

    expires = now + timedelta(seconds=ttl)
    slots[plan_key] = {
        "slot_id": chosen,
        "plan_key": plan_key,
        "branch": branch,
        "base_ref": base_ref,
        "worktree_path": str(worktree_path),
        "worktree_status": "created" if worktree_status == "created" else worktree_status,
        "api_port": api_port,
        "web_port": web_port,
        "database": database,
        "state": "allocated",
        "allocated_at": _iso(now),
        "lease_expires_at": _iso(expires),
        "artifacts_dir": str(artifacts_dir) if artifacts_dir else "",
    }
    save_registry(project_root, registry)

    result.update(
        {
            "status": "allocated",
            "slot_id": chosen,
            "api_port": api_port,
            "web_port": web_port,
            "database": database,
            "worktree_path": str(worktree_path),
            "worktree_status": "created" if worktree_status == "created" else worktree_status,
            "lease_expires_at": _iso(expires),
            "reused": False,
        }
    )
    return result


# --------------------------------------------------------------------------- #
# release
# --------------------------------------------------------------------------- #
def release(
    project_root: Path,
    plan_key: str,
    config: dict[str, Any],
    preserve_worktree: bool = False,
    artifacts_dir: Path | None = None,
    receipt_status: str = "",
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "status": "failed",
        "script": "slot_manager",
        "action": "release",
        "plan_key": plan_key,
        "slot_id": None,
        "api_port": None,
        "web_port": None,
        "database": None,
        "branch": "",
        "worktree_path": "",
        "worktree_status": "not_created",
        "already_released": False,
        "cleanup": {
            "runtime_released": False,
            "ports_released": False,
            "database_released": False,
            "worktree_status": "not_created",
        },
        "errors": [],
        "warnings": [],
    }

    registry = load_registry(project_root)
    slots: dict[str, Any] = registry.setdefault("slots", {})
    lease = slots.pop(plan_key, None)
    if not lease:
        result["status"] = "released"
        result["already_released"] = True
        result["warnings"].append(f"plan_key {plan_key} 无活跃租约（幂等释放）")
        result["cleanup"]["worktree_status"] = "not_created"
        return result

    slot_id = lease.get("slot_id")
    worktree_path = Path(str(lease.get("worktree_path") or ""))
    result.update(
        {
            "slot_id": slot_id,
            "api_port": lease.get("api_port"),
            "web_port": lease.get("web_port"),
            "database": lease.get("database"),
            "branch": lease.get("branch", ""),
            "worktree_path": str(worktree_path),
        }
    )

    mapping = {
        "slot_id": slot_id,
        "plan_key": plan_key,
        "api_port": lease.get("api_port"),
        "web_port": lease.get("web_port"),
        "database": lease.get("database"),
        "worktree_path": str(worktree_path),
        "project_root": str(project_root),
    }

    runtime_released = True
    ports_released = True
    database_released = True

    service_cfg = config.get("service") or {}
    stop_argv = [str(_expand(part, mapping)) for part in (service_cfg.get("stop_command") or [])]
    if stop_argv:
        adapter = _make_adapter(str(service_cfg.get("adapter", "mock")))
        outcome = adapter.run(stop_argv, cwd=project_root)
        runtime_released = outcome.ok
        if not outcome.ok:
            result["errors"].append(f"停服命令失败（退出码 {outcome.returncode}）：{' '.join(stop_argv)}")

    database_cfg = config.get("database") or {}
    drop_argv = [str(_expand(part, mapping)) for part in (database_cfg.get("drop_command") or [])]
    if drop_argv:
        adapter = _make_adapter(str(database_cfg.get("adapter", "mock")))
        outcome = adapter.run(drop_argv, cwd=project_root)
        database_released = outcome.ok
        if not outcome.ok:
            result["errors"].append(f"数据库回收命令失败（退出码 {outcome.returncode}）：{' '.join(drop_argv)}")

    worktree_status = "not_created"
    if worktree_path and worktree_path.exists():
        if preserve_worktree:
            worktree_status = "preserved"
            result["warnings"].append("--preserve-worktree：保留 Worktree 现场")
        elif _worktree_is_dirty(worktree_path):
            worktree_status = "preserved"
            result["warnings"].append(
                "Worktree 存在未提交改动，按 [no force-delete of dirty worktree] 语义保留"
            )
        else:
            proc = _git(project_root, ["worktree", "remove", str(worktree_path)], check=False)
            if proc.returncode == 0:
                worktree_status = "removed"
            else:
                worktree_status = "preserved"
                result["errors"].append(
                    f"Worktree 回收失败（退出码 {proc.returncode}）：{(proc.stderr or '').strip()}"
                )

    save_registry(project_root, registry)

    result["worktree_status"] = worktree_status
    result["cleanup"] = {
        "runtime_released": runtime_released,
        "ports_released": ports_released,
        "database_released": database_released,
        "worktree_status": worktree_status,
    }
    result["status"] = "released" if not result["errors"] else "failed"

    _update_delivery_receipt(lease, result, artifacts_dir, receipt_status)
    return result


def _update_delivery_receipt(
    lease: dict[str, Any],
    result: dict[str, Any],
    artifacts_dir: Path | None,
    receipt_status: str = "",
) -> None:
    """回填 cleanup；若指定终态且回执不存在，则创建最小 delivery receipt。"""
    base = artifacts_dir
    if base is None:
        stored = str(lease.get("artifacts_dir") or "")
        base = Path(stored) if stored else None
    if base is None:
        return
    plan_key = str(lease.get("plan_key") or "")
    plan_dir = base / plan_key
    receipt_path = plan_dir / "delivery-receipt.json"
    payload = _read_json(receipt_path)
    if not isinstance(payload, dict):
        if not receipt_status:
            return
        issue_payload = _read_json(plan_dir / "issue.json")
        issue_info = issue_payload if isinstance(issue_payload, dict) else {}
        claim = issue_info.get("claim_receipt") if isinstance(issue_info.get("claim_receipt"), dict) else {}
        payload = {
            "status": receipt_status,
            "plan_key": plan_key,
            "issue_ref": str(issue_info.get("issue_ref") or "unknown"),
            "claim_ref": str(claim.get("claim_ref") or "unknown"),
            "branch": str(lease.get("branch") or ""),
            "slot_id": int(lease.get("slot_id") or 0),
            "artifacts_dir": str(plan_dir),
            "cleanup": dict(result.get("cleanup") or {}),
        }
    else:
        payload["cleanup"] = dict(result.get("cleanup") or {})
        if receipt_status:
            payload["status"] = receipt_status
        if result.get("slot_id") is not None:
            payload["slot_id"] = result["slot_id"]
    schema_path = SKILL_ROOT / "schemas" / "delivery-receipt.schema.json"
    schema = _read_json(schema_path)
    if isinstance(schema, dict):
        schema_errors = json_schema.validate_instance(payload, schema)
        if schema_errors:
            result.setdefault("warnings", []).append(
                "delivery receipt 未通过 Schema 校验：" + "; ".join(schema_errors)
            )
            return
    _write_json_atomic(receipt_path, payload)


# --------------------------------------------------------------------------- #
# status / sweep
# --------------------------------------------------------------------------- #
def status(project_root: Path) -> dict[str, Any]:
    registry = load_registry(project_root)
    now = _now()
    leases: list[dict[str, Any]] = []
    for plan_key, lease in sorted(registry.get("slots", {}).items()):
        expires = _parse_iso(str(lease.get("lease_expires_at") or ""))
        expired = expires is not None and expires <= now
        entry = dict(lease)
        entry["plan_key"] = plan_key
        entry["expired"] = expired
        entry["state"] = "expired" if expired else "allocated"
        leases.append(entry)
    return {
        "status": "ok",
        "script": "slot_manager",
        "action": "status",
        "registry": str(registry_path(project_root)),
        "leases": leases,
        "active": sum(1 for item in leases if not item["expired"]),
        "errors": [],
        "warnings": [],
    }


def sweep(project_root: Path, config: dict[str, Any]) -> dict[str, Any]:
    registry = load_registry(project_root)
    now = _now()
    slots: dict[str, Any] = registry.setdefault("slots", {})
    swept: list[dict[str, Any]] = []

    for plan_key in list(slots.keys()):
        lease = slots[plan_key]
        expires = _parse_iso(str(lease.get("lease_expires_at") or ""))
        expired = expires is not None and expires <= now
        worktree = Path(str(lease.get("worktree_path") or ""))
        missing_worktree = bool(str(lease.get("worktree_path"))) and not worktree.exists()
        if not expired and not missing_worktree:
            continue
        # release() 自行持久化注册表，这里不得回写过期快照。
        outcome = release(
            project_root=project_root,
            plan_key=plan_key,
            config=config,
            preserve_worktree=False,
            artifacts_dir=None,
        )
        swept.append(
            {
                "plan_key": plan_key,
                "slot_id": outcome.get("slot_id"),
                "reason": "lease_expired" if expired else "worktree_missing",
                "worktree_status": outcome.get("worktree_status"),
            }
        )

    return {
        "status": "ok",
        "script": "slot_manager",
        "action": "sweep",
        "swept": swept,
        "swept_count": len(swept),
        "errors": [],
        "warnings": [],
    }


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="WF-E1 临时隔离槽位管理器")
    sub = parser.add_subparsers(dest="command", required=True)

    alloc = sub.add_parser("allocate", help="分配 SLOT_ID 并创建 Worktree")
    alloc.add_argument("--project-root", required=True)
    alloc.add_argument("--plan-key", required=True)
    alloc.add_argument("--branch", required=True)
    alloc.add_argument("--base-ref", default="main")
    alloc.add_argument("--config", default="")
    alloc.add_argument("--artifacts-dir", default="")
    alloc.add_argument("--json", action="store_true")

    rel = sub.add_parser("release", help="释放槽位（幂等，脏 Worktree 保留）")
    rel.add_argument("--project-root", required=True)
    rel.add_argument("--plan-key", required=True)
    rel.add_argument("--config", default="")
    rel.add_argument("--artifacts-dir", default="")
    rel.add_argument("--receipt-status", default="", help="终态状态；指定时在 release 阶段创建或更新 delivery receipt")
    rel.add_argument("--preserve-worktree", action="store_true")
    rel.add_argument("--json", action="store_true")

    sta = sub.add_parser("status", help="查看全部槽位租约")
    sta.add_argument("--project-root", required=True)
    sta.add_argument("--json", action="store_true")

    swp = sub.add_parser("sweep", help="清理过期僵尸租约")
    swp.add_argument("--project-root", required=True)
    swp.add_argument("--config", default="")
    swp.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    project_root = Path(args.project_root).expanduser().resolve()
    config = load_config(project_root, getattr(args, "config", "") or None)

    if args.command == "allocate":
        artifacts = Path(args.artifacts_dir).expanduser().resolve() if args.artifacts_dir else None
        payload = allocate(
            project_root=project_root,
            plan_key=args.plan_key,
            branch=args.branch,
            base_ref=args.base_ref,
            config=config,
            artifacts_dir=artifacts,
        )
    elif args.command == "release":
        artifacts = Path(args.artifacts_dir).expanduser().resolve() if args.artifacts_dir else None
        payload = release(
            project_root=project_root,
            plan_key=args.plan_key,
            config=config,
            preserve_worktree=args.preserve_worktree,
            artifacts_dir=artifacts,
            receipt_status=args.receipt_status,
        )
    elif args.command == "status":
        payload = status(project_root)
    else:
        payload = sweep(project_root, config)

    code = 0 if payload.get("status") in ("ok", "allocated", "released") else 1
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
