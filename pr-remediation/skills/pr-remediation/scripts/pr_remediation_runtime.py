#!/usr/bin/env python3
"""Deterministic Python runtime for the WF-E2 workflow body.

All subprocesses use argv arrays with shell=False. JSON results are emitted on
stdout as {exitCode, stdout, stderr, data?}; the workflow body never invokes a
shell or depends on Node being installed in the target project.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import artifact_io  # noqa: E402


def run(argv: list[str], cwd: Path | None = None, env: dict[str, str] | None = None) -> dict[str, Any]:
    try:
        proc = subprocess.run(
            argv,
            cwd=str(cwd) if cwd else None,
            env={**os.environ, **(env or {}), "GIT_TERMINAL_PROMPT": "0"},
            capture_output=True,
            text=True,
            shell=False,
        )
    except OSError as exc:
        return {"exitCode": 127, "stdout": "", "stderr": str(exc), "data": None}
    stdout = proc.stdout or ""
    stderr = proc.stderr or ""
    data: Any = None
    try:
        data = json.loads(stdout)
    except json.JSONDecodeError:
        data = None
    return {"exitCode": proc.returncode, "stdout": stdout, "stderr": stderr, "data": data}


def emit(result: dict[str, Any]) -> None:
    print(json.dumps(result, ensure_ascii=False))


def load_event(path: Path) -> dict[str, Any]:
    value = artifact_io.read_json(path)
    if not isinstance(value, dict):
        raise ValueError(f"invalid event: {path}")
    return value


def artifact_dir(event: dict[str, Any]) -> Path:
    return Path(".artifacts") / event["issue"]["plan_key"] / "pr-remediation" / event["event_id"]


def ensure_envelope(event: dict[str, Any]) -> Path:
    path = artifact_dir(event) / "issue-envelope.json"
    target = event.get("design_target") or {}
    subsystem = target.get("target", "subsystem:wf-e2")
    if subsystem.startswith("subsystem:"):
        subsystem = subsystem[len("subsystem:") :]
    envelope = {
        "plan_key": event["issue"]["plan_key"],
        "plan_version": "1.0.0",
        "subsystem_id": subsystem,
        "slice_type": "verification",
        "difficulty_tier": "T2",
        "estimated_scope": "M",
        "risk_tags": ["cross_subsystem"],
        "required_blocks": ["fast_check"],
        "human_gates": [],
        "write_paths": event["issue"]["write_paths"],
        "docs_anchors": event["issue"]["docs_anchors"],
        "acceptance_criteria": [
            {
                "id": ac_id,
                "description": ac_id,
                "verify_type": "ci_fitness",
                "command": " ".join(event["repro_argv"]),
            }
            for ac_id in event["issue"]["required_acs"]
        ],
    }
    artifact_io.write_json(path, envelope)
    return path


def resolve_path(project_root: Path, value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else project_root / path


def owner_script(project_root: Path, issue_delivery_root: str, name: str) -> Path:
    return resolve_path(project_root, issue_delivery_root) / "scripts" / name


def call_owner(project_root: Path, issue_delivery_root: str, name: str, args: list[str]) -> dict[str, Any]:
    return run([sys.executable, "-S", str(owner_script(project_root, issue_delivery_root, name)), *args])


def git(worktree: Path, args: list[str]) -> dict[str, Any]:
    return run(["git", "-C", str(worktree), *args])


def verify_worktree(worktree: Path, branch: str) -> dict[str, Any]:
    top = git(worktree, ["rev-parse", "--show-toplevel"])
    if top["exitCode"] != 0:
        return top
    if top["stdout"].strip() != str(worktree.resolve()):
        return {"exitCode": 1, "stdout": top["stdout"], "stderr": "worktree root mismatch", "data": None}
    current = git(worktree, ["branch", "--show-current"])
    if current["exitCode"] != 0:
        return current
    if current["stdout"].strip() != branch:
        return {"exitCode": 1, "stdout": current["stdout"], "stderr": "worktree branch mismatch", "data": None}
    return {"exitCode": 0, "stdout": "verified", "stderr": "", "data": {"worktree_path": str(worktree), "branch": branch}}


def slot_from_receipt(receipt: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(receipt["slot_id"]),
        "worktree_path": receipt["worktree_path"],
        "port_group": [receipt["api_port"], receipt["web_port"]],
        "database_schema": receipt["database"],
        "acquired": True,
    }


def slot_acquire(args: argparse.Namespace) -> dict[str, Any]:
    project_root = Path(args.project_root).resolve()
    event = load_event(Path(args.event))
    slot_path = artifact_dir(event) / "slot.json"
    existing = artifact_io.read_json(slot_path)
    if isinstance(existing, dict):
        verified = verify_worktree(Path(existing["worktree_path"]), event["issue"]["branch"])
        if verified["exitCode"] != 0:
            return verified
        return {"exitCode": 0, "stdout": json.dumps(existing), "stderr": "", "data": existing}

    status = call_owner(project_root, args.issue_delivery_root, "slot_manager.py", [
        "status", "--project-root", str(project_root), "--json",
    ])
    if status["exitCode"] != 0:
        return status
    leases = (status.get("data") or {}).get("leases", [])
    lease = next(
        (item for item in leases if item.get("plan_key") == event["issue"]["plan_key"] and item.get("state") != "expired"),
        None,
    )
    if lease is not None:
        slot = {
            "id": str(lease["slot_id"]),
            "worktree_path": lease["worktree_path"],
            "port_group": [lease["api_port"], lease["web_port"]],
            "database_schema": lease["database"],
            "acquired": True,
        }
        verified = verify_worktree(Path(slot["worktree_path"]), event["issue"]["branch"])
        if verified["exitCode"] != 0:
            return verified
        artifact_io.write_json(slot_path, slot)
        return {"exitCode": 0, "stdout": json.dumps(slot), "stderr": "", "data": slot}

    fetch_branch = git(project_root, ["fetch", "origin", args.pr_branch])
    if fetch_branch["exitCode"] != 0:
        return fetch_branch
    fetch_base = git(project_root, ["fetch", "origin", args.pr_base])
    if fetch_base["exitCode"] != 0:
        return fetch_base
    allocated = call_owner(project_root, args.issue_delivery_root, "slot_manager.py", [
        "allocate",
        "--project-root", str(project_root),
        "--plan-key", event["issue"]["plan_key"],
        "--branch", args.pr_branch,
        "--base-ref", f"origin/{args.pr_branch}",
        "--config", str(resolve_path(project_root, args.config)),
        "--artifacts-dir", str(artifact_dir(event).resolve()),
        "--json",
    ])
    if allocated["exitCode"] != 0:
        return allocated
    receipt = allocated.get("data") or {}
    if receipt.get("status") != "allocated":
        return {"exitCode": 1, "stdout": allocated["stdout"], "stderr": "slot allocate did not allocate", "data": receipt}
    slot = slot_from_receipt(receipt)
    verified = verify_worktree(Path(slot["worktree_path"]), event["issue"]["branch"])
    if verified["exitCode"] != 0:
        return verified
    artifact_io.write_json(slot_path, slot)
    return {"exitCode": 0, "stdout": json.dumps(slot), "stderr": "", "data": slot}


def slot_release(args: argparse.Namespace) -> dict[str, Any]:
    project_root = Path(args.project_root).resolve()
    event = load_event(Path(args.event))
    command = [
        "release",
        "--project-root", str(project_root),
        "--plan-key", event["issue"]["plan_key"],
        "--config", str(resolve_path(project_root, args.config)),
        "--json",
    ]
    if args.preserve:
        command.append("--preserve-worktree")
    released = call_owner(project_root, args.issue_delivery_root, "slot_manager.py", command)
    if released["exitCode"] != 0:
        return released
    receipt = released.get("data") or {}
    preserved = (receipt.get("cleanup") or {}).get("worktree_status") == "preserved"
    return {
        "exitCode": 0,
        "stdout": released["stdout"],
        "stderr": released["stderr"],
        "data": {"worktree_preserved": preserved},
    }


def effect_path(event: dict[str, Any]) -> Path:
    return artifact_dir(event) / "effects.json"


def effect_check(args: argparse.Namespace) -> dict[str, Any]:
    event = load_event(Path(args.event))
    ledger = artifact_io.read_json(effect_path(event), {"effects": {}}) or {"effects": {}}
    key = f"{args.effect}:{args.key}"
    applied = key in ledger.get("effects", {})
    return {"exitCode": 0, "stdout": json.dumps({"applied": applied}), "stderr": "", "data": {"applied": applied}}


def effect_record(args: argparse.Namespace) -> dict[str, Any]:
    event = load_event(Path(args.event))
    key = f"{args.effect}:{args.key}"

    def update(current: dict[str, Any] | None) -> dict[str, Any]:
        ledger = current or {"effects": {}}
        ledger.setdefault("effects", {}).setdefault(key, {"recorded": True})
        return ledger

    artifact_io.locked_update(effect_path(event), update, {"effects": {}})
    return {"exitCode": 0, "stdout": json.dumps({"recorded": True}), "stderr": "", "data": {"recorded": True}}


def platform_snapshot(args: argparse.Namespace) -> dict[str, Any]:
    if args.platform == "github":
        result = run([
            "gh", "pr", "view", str(args.pr), "--json",
            "number,headRefName,headRefOid,baseRefName,state,labels,comments,reviews",
        ], cwd=Path(args.project_root))
        if result["exitCode"] != 0:
            return result
        raw = result.get("data") or {}
        comments = [
            {"id": item["id"], "body": item.get("body", ""), "path": item.get("path"), "line": item.get("line")}
            for item in raw.get("comments", [])
        ]
        for review in raw.get("reviews", []):
            if review.get("state") == "CHANGES_REQUESTED" and str(review.get("body", "")).strip():
                comments.append({"id": f"review-{review['id']}", "body": review["body"]})
        snapshot = {
            "pr": {
                "number": raw.get("number"),
                "branch": raw.get("headRefName"),
                "issue_number": 0,
                "state": "merged" if raw.get("state") == "MERGED" else "closed" if raw.get("state") == "CLOSED" else "open",
                "base_branch": raw.get("baseRefName"),
                "head_sha": raw.get("headRefOid"),
            },
            "labels": [item["name"] for item in raw.get("labels", [])],
            "comments": comments,
        }
        return {"exitCode": 0, "stdout": json.dumps(snapshot), "stderr": "", "data": snapshot}

    if args.platform == "gitlab":
        result = run(["glab", "mr", "view", str(args.pr), "--output", "json"], cwd=Path(args.project_root))
        if result["exitCode"] != 0:
            return result
        raw = result.get("data") or {}
        labels = raw.get("labels", [])
        labels = [item if isinstance(item, str) else item.get("name") for item in labels]
        snapshot = {
            "pr": {
                "number": raw.get("iid"),
                "branch": raw.get("source_branch"),
                "issue_number": 0,
                "state": "merged" if raw.get("state") == "merged" else "closed" if raw.get("state") == "closed" else "open",
                "base_branch": raw.get("target_branch"),
                "head_sha": (raw.get("diff_refs") or {}).get("head_sha"),
            },
            "labels": labels,
            "comments": [{"id": str(item["id"]), "body": item.get("body", "")} for item in raw.get("notes", [])],
        }
        return {"exitCode": 0, "stdout": json.dumps(snapshot), "stderr": "", "data": snapshot}
    return {"exitCode": 2, "stdout": "", "stderr": f"unsupported platform: {args.platform}", "data": None}


def add_label(args: argparse.Namespace, label: str) -> dict[str, Any]:
    if args.platform == "gitlab":
        return run(["glab", "mr", "update", str(args.pr), "--label", label], cwd=Path(args.project_root))
    return run(["gh", "pr", "edit", str(args.pr), "--add-label", label], cwd=Path(args.project_root))


def set_round(args: argparse.Namespace) -> dict[str, Any]:
    event = load_event(Path(args.event))
    checked = effect_check(argparse.Namespace(event=args.event, effect="round", key=str(args.round)))
    if checked["data"]["applied"]:
        return {"exitCode": 0, "stdout": "already applied", "stderr": "", "data": {"applied": True}}
    request = add_label(args, "wf-e2-remediation")
    if request["exitCode"] != 0:
        return request
    rounded = add_label(args, f"wf-e2-r{args.round}")
    if rounded["exitCode"] != 0:
        return rounded
    effect_record(argparse.Namespace(event=args.event, effect="round", key=str(args.round)))
    return rounded


def push(args: argparse.Namespace) -> dict[str, Any]:
    event = load_event(Path(args.event))
    checked = effect_check(argparse.Namespace(event=args.event, effect="push", key=args.branch))
    if checked["data"]["applied"]:
        return {"exitCode": 0, "stdout": "already applied", "stderr": "", "data": {"applied": True}}
    command = ["push"]
    if args.force_with_lease:
        command.append("--force-with-lease")
    command.extend(["origin", args.branch])
    result = git(Path(args.worktree), command)
    if result["exitCode"] == 0:
        effect_record(argparse.Namespace(event=args.event, effect="push", key=args.branch))
    return result


def comment(args: argparse.Namespace) -> dict[str, Any]:
    event = load_event(Path(args.event))
    checked = effect_check(argparse.Namespace(event=args.event, effect="comment", key="repair-comment"))
    if checked["data"]["applied"]:
        return {"exitCode": 0, "stdout": "already applied", "stderr": "", "data": {"applied": True}}
    if args.platform == "gitlab":
        result = run(["glab", "mr", "note", str(args.pr), "--message", args.body], cwd=Path(args.project_root))
    else:
        result = run(["gh", "pr", "comment", str(args.pr), "--body", args.body], cwd=Path(args.project_root))
    if result["exitCode"] == 0:
        effect_record(argparse.Namespace(event=args.event, effect="comment", key="repair-comment"))
    return result


def changed_files(worktree: Path, base_ref: str) -> dict[str, Any]:
    diff = git(worktree, ["diff", "--name-only", base_ref])
    if diff["exitCode"] != 0:
        return diff
    untracked = git(worktree, ["ls-files", "--others", "--exclude-standard"])
    if untracked["exitCode"] != 0:
        return untracked
    files = sorted({line.strip() for line in f"{diff['stdout']}\n{untracked['stdout']}".splitlines() if line.strip()})
    return {"exitCode": 0, "stdout": json.dumps(files), "stderr": "", "data": files}


def validate_write_scope(args: argparse.Namespace) -> dict[str, Any]:
    event = load_event(Path(args.event))
    envelope = ensure_envelope(event)
    return call_owner(Path(args.project_root), args.issue_delivery_root, "validate_write_scope.py", [
        "--project-root", args.worktree,
        "--issue-envelope", str(envelope.resolve()),
        "--role", "tester" if args.role == "tester" else "builder",
        "--base-ref", args.base_ref,
        "--json",
    ])


def run_static(args: argparse.Namespace) -> dict[str, Any]:
    event = load_event(Path(args.event))
    envelope = ensure_envelope(event)
    return call_owner(Path(args.project_root), args.issue_delivery_root, "run_checks.py", [
        "--project-root", args.worktree,
        "--config", str(resolve_path(Path(args.project_root), args.config)),
        "--issue-envelope", str(envelope.resolve()),
        "--mode", "static",
        "--plan-key", event["issue"]["plan_key"],
        "--json",
    ])


def run_failed_flow(args: argparse.Namespace) -> dict[str, Any]:
    event = load_event(Path(args.event))
    envelope = ensure_envelope(event)
    config_path = artifact_dir(event) / "repro-checks.json"
    artifact_io.write_json(config_path, {
        "schema_version": "1.0",
        "adapter": "command",
        "timeout_seconds": 600,
        "commands": {"static": [], "migrate": [], "health": [], "acceptance": [event["repro_argv"]]},
        "env": {},
        "mock": {"fail_patterns": [], "fail_returncode": 1},
    })
    return call_owner(Path(args.project_root), args.issue_delivery_root, "run_checks.py", [
        "--project-root", args.worktree,
        "--config", str(config_path.resolve()),
        "--issue-envelope", str(envelope.resolve()),
        "--mode", "acceptance",
        "--plan-key", event["issue"]["plan_key"],
        "--json",
    ])


def run_test_suite(args: argparse.Namespace) -> dict[str, Any]:
    event = load_event(Path(args.event))
    return run([
        sys.executable, "-S", str(Path(args.project_root) / "tools" / "validate_test_suite.py"),
        "--project-root", args.worktree,
        "--role", "tester",
        "--plan-key", event["issue"]["plan_key"],
        "--required-acs", ",".join(event["issue"]["required_acs"]),
    ])


def write_dcr(args: argparse.Namespace) -> dict[str, Any]:
    payload = json.loads(args.input_json)
    command = [
        sys.executable, "-S", str(Path(args.skill_root) / "scripts" / "pr_remediation_dcr.py"),
        "--target-asset-dir", payload["target_asset_dir"],
        "--plan-key", payload["source_plan_key"],
        "--event-id", payload["event_id"],
        "--source-pr", str(payload["source_pr"]),
        "--source-branch", payload["source_branch"],
        "--target", payload["target"],
        "--change-class", payload["change_class"],
        "--proposed-resolution", payload["proposed_resolution"],
        "--run-id", args.run_id,
        "--workflow-version", args.workflow_version,
    ]
    for anchor in payload["conflicting_anchors"]:
        command.extend(["--anchors", anchor])
    for evidence in payload["factual_evidence"]:
        command.extend(["--evidence", evidence])
    result = run(command, cwd=Path(args.project_root))
    if result["exitCode"] != 0:
        return result
    receipt = result.get("data") or {}
    return {"exitCode": 0, "stdout": result["stdout"], "stderr": result["stderr"], "data": {"id": receipt.get("id"), "path": receipt.get("path")}}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="WF-E2 deterministic runtime.")
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name: str) -> argparse.ArgumentParser:
        return sub.add_parser(name)

    p = add("validate-event")
    p.add_argument("--event", required=True); p.add_argument("--schema-dir", required=True); p.add_argument("--project-root", required=True)
    p = add("validate-result")
    p.add_argument("--result", required=True); p.add_argument("--schema-dir", required=True); p.add_argument("--project-root", required=True)
    p = add("read-json"); p.add_argument("--path", required=True)
    p = add("write-json"); p.add_argument("--path", required=True); p.add_argument("--json", required=True)
    p = add("path-resolve"); p.add_argument("--path", required=True)
    p = add("platform-snapshot"); p.add_argument("--platform", required=True); p.add_argument("--pr", required=True, type=int); p.add_argument("--project-root", required=True)
    p = add("git-status"); p.add_argument("--worktree", required=True)
    p = add("rev-parse"); p.add_argument("--worktree", required=True); p.add_argument("--ref", required=True)
    p = add("fetch-branch"); p.add_argument("--worktree", required=True); p.add_argument("--branch", required=True)
    p = add("checkout-branch"); p.add_argument("--worktree", required=True); p.add_argument("--branch", required=True)
    p = add("verify-worktree"); p.add_argument("--worktree", required=True); p.add_argument("--branch", required=True)
    p = add("changed-files"); p.add_argument("--worktree", required=True); p.add_argument("--base-ref", required=True)
    p = add("has-changes"); p.add_argument("--worktree", required=True)
    p = add("checkpoint"); p.add_argument("--worktree", required=True); p.add_argument("--message", required=True)
    p = add("rebase"); p.add_argument("--worktree", required=True); p.add_argument("--base-branch", required=True)
    p = add("continue-rebase"); p.add_argument("--worktree", required=True)
    p = add("validate-write-scope")
    p.add_argument("--worktree", required=True); p.add_argument("--event", required=True); p.add_argument("--role", required=True); p.add_argument("--base-ref", required=True); p.add_argument("--project-root", required=True); p.add_argument("--issue-delivery-root", required=True)
    p = add("run-static")
    p.add_argument("--worktree", required=True); p.add_argument("--event", required=True); p.add_argument("--project-root", required=True); p.add_argument("--issue-delivery-root", required=True); p.add_argument("--config", required=True)
    p = add("run-failed-flow")
    p.add_argument("--worktree", required=True); p.add_argument("--event", required=True); p.add_argument("--project-root", required=True); p.add_argument("--issue-delivery-root", required=True)
    p = add("run-test-suite"); p.add_argument("--worktree", required=True); p.add_argument("--event", required=True); p.add_argument("--project-root", required=True)
    p = add("slot-acquire")
    p.add_argument("--event", required=True); p.add_argument("--pr-branch", required=True); p.add_argument("--pr-base", required=True); p.add_argument("--project-root", required=True); p.add_argument("--issue-delivery-root", required=True); p.add_argument("--config", required=True)
    p = add("slot-release")
    p.add_argument("--event", required=True); p.add_argument("--project-root", required=True); p.add_argument("--issue-delivery-root", required=True); p.add_argument("--config", required=True); p.add_argument("--preserve", action="store_true")
    p = add("set-round")
    p.add_argument("--event", required=True); p.add_argument("--platform", required=True); p.add_argument("--pr", required=True, type=int); p.add_argument("--round", required=True, type=int); p.add_argument("--project-root", required=True)
    p = add("push")
    p.add_argument("--event", required=True); p.add_argument("--worktree", required=True); p.add_argument("--branch", required=True); p.add_argument("--force-with-lease", action="store_true"); p.add_argument("--project-root", required=True)
    p = add("comment")
    p.add_argument("--event", required=True); p.add_argument("--platform", required=True); p.add_argument("--pr", required=True, type=int); p.add_argument("--body", required=True); p.add_argument("--project-root", required=True)
    p = add("write-dcr")
    p.add_argument("--input-json", required=True); p.add_argument("--skill-root", required=True); p.add_argument("--project-root", required=True); p.add_argument("--run-id", required=True); p.add_argument("--workflow-version", required=True)
    p = add("effect-check"); p.add_argument("--event", required=True); p.add_argument("--effect", required=True); p.add_argument("--key", required=True); p.add_argument("--project-root", required=True)
    p = add("effect-record"); p.add_argument("--event", required=True); p.add_argument("--effect", required=True); p.add_argument("--key", required=True); p.add_argument("--project-root", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    workspace_relative = {"validate-event", "validate-result", "read-json", "write-json", "path-resolve"}
    if args.command not in workspace_relative and hasattr(args, "project_root") and args.project_root:
        os.chdir(Path(args.project_root).resolve())
    try:
        if args.command == "validate-event":
            result = run([sys.executable, "-S", str(Path(args.schema_dir).parent / "scripts" / "validate_pr_remediation.py"), "--event", args.event, "--schema-dir", args.schema_dir, "--project-root", args.project_root])
        elif args.command == "validate-result":
            result = run([sys.executable, "-S", str(Path(args.schema_dir).parent / "scripts" / "validate_pr_remediation.py"), "--result", args.result, "--schema-dir", args.schema_dir, "--project-root", args.project_root])
        elif args.command == "read-json":
            data = artifact_io.read_json(Path(args.path))
            result = {"exitCode": 0, "stdout": json.dumps(data, ensure_ascii=False), "stderr": "", "data": data}
        elif args.command == "write-json":
            artifact_io.write_json(Path(args.path), json.loads(args.json))
            result = {"exitCode": 0, "stdout": json.dumps({"ok": True}), "stderr": "", "data": {"ok": True}}
        elif args.command == "path-resolve":
            data = {"path": str(Path(args.path).resolve())}
            result = {"exitCode": 0, "stdout": json.dumps(data), "stderr": "", "data": data}
        elif args.command == "platform-snapshot":
            result = platform_snapshot(args)
        elif args.command == "git-status":
            result = git(Path(args.worktree), ["status", "--porcelain"])
        elif args.command == "rev-parse":
            result = git(Path(args.worktree), ["rev-parse", args.ref])
        elif args.command == "fetch-branch":
            result = git(Path(args.worktree), ["fetch", "origin", args.branch])
        elif args.command == "checkout-branch":
            result = git(Path(args.worktree), ["checkout", args.branch])
        elif args.command == "verify-worktree":
            result = verify_worktree(Path(args.worktree), args.branch)
        elif args.command == "changed-files":
            result = changed_files(Path(args.worktree), args.base_ref)
        elif args.command == "has-changes":
            status = git(Path(args.worktree), ["status", "--porcelain"])
            result = {"exitCode": status["exitCode"], "stdout": status["stdout"], "stderr": status["stderr"], "data": bool(status["stdout"].strip())}
        elif args.command == "checkpoint":
            added = git(Path(args.worktree), ["add", "-A"])
            result = added if added["exitCode"] != 0 else git(Path(args.worktree), ["commit", "-m", args.message])
        elif args.command == "rebase":
            fetched = git(Path(args.worktree), ["fetch", "origin", args.base_branch])
            result = fetched if fetched["exitCode"] != 0 else git(Path(args.worktree), ["rebase", f"origin/{args.base_branch}"])
        elif args.command == "continue-rebase":
            added = git(Path(args.worktree), ["add", "-u"])
            result = added if added["exitCode"] != 0 else git(Path(args.worktree), ["-c", "core.editor=true", "rebase", "--continue"])
        elif args.command == "validate-write-scope":
            result = validate_write_scope(args)
        elif args.command == "run-static":
            result = run_static(args)
        elif args.command == "run-failed-flow":
            result = run_failed_flow(args)
        elif args.command == "run-test-suite":
            result = run_test_suite(args)
        elif args.command == "slot-acquire":
            result = slot_acquire(args)
        elif args.command == "slot-release":
            result = slot_release(args)
        elif args.command == "set-round":
            result = set_round(args)
        elif args.command == "push":
            result = push(args)
        elif args.command == "comment":
            result = comment(args)
        elif args.command == "write-dcr":
            result = write_dcr(args)
        elif args.command == "effect-check":
            result = effect_check(args)
        elif args.command == "effect-record":
            result = effect_record(args)
        else:
            result = {"exitCode": 2, "stdout": "", "stderr": "unknown command", "data": None}
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        result = {"exitCode": 2, "stdout": "", "stderr": str(exc), "data": None}
    emit(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
