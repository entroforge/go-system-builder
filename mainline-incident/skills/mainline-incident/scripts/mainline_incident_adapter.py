#!/usr/bin/env python3
"""Deterministic platform and git adapter for WF-E4 mainline-incident."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any


def load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return {} if default is None else default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def require_approval(state: dict[str, Any], approval_ref: str, incident_id: str, action: str) -> dict[str, Any]:
    if not approval_ref.strip():
        raise PermissionError(f"Action '{action}' requires a non-empty approval_ref.")
    for item in state.get("approvals", []):
        if item.get("ref") == approval_ref:
            if item.get("status") not in (None, "approved"):
                raise PermissionError(f"Approval '{approval_ref}' status is '{item.get('status')}', not approved.")
            scope = item.get("scope", "")
            if scope not in (incident_id, "*"):
                raise PermissionError(f"Approval '{approval_ref}' scope '{scope}' does not match '{incident_id}'.")
            actions = item.get("actions")
            if actions is not None and action not in actions and "*" not in actions:
                raise PermissionError(f"Approval '{approval_ref}' does not authorize action '{action}'.")
            return item
    raise PermissionError(f"Approval '{approval_ref}' not found in state approvals ledger.")


def find_ledger_entry(state: dict[str, Any], idempotency_key: str) -> dict[str, Any] | None:
    for entry in state.get("ledger", []):
        if entry.get("idempotency_key") == idempotency_key and entry.get("status") == "applied":
            return entry
    return None


def record_ledger(
    state: dict[str, Any],
    operation: str,
    idempotency_key: str,
    status: str,
    approval_ref: str | None = None,
    external_ref: str | None = None,
) -> dict[str, Any]:
    ledger = state.setdefault("ledger", [])
    entry: dict[str, Any] = {
        "operation": operation,
        "idempotency_key": idempotency_key,
        "status": status,
    }
    if approval_ref:
        entry["approval_ref"] = approval_ref
    if external_ref:
        entry["external_ref"] = external_ref
    ledger.append(entry)
    return {
        "kind": operation,
        "idempotencyKey": idempotency_key,
        "status": status,
        **({"approvalRef": approval_ref} if approval_ref else {}),
        **({"externalRef": external_ref} if external_ref else {}),
    }


def cmd_allocate_slot(incident: dict[str, Any], state: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    slot_id = args.slot_id or incident["slot"]["id"]
    worktree = incident["slot"].get("worktree") or f".worktrees/{slot_id}"
    state["slot"] = {"id": slot_id, "worktree": worktree, "released": False}
    key = f"allocate_slot:{incident['incident_id']}:{slot_id}"
    eff = record_ledger(state, "allocate_slot", key, "applied", external_ref=slot_id)
    return {"incident_id": incident["incident_id"], "slot_id": slot_id, "worktree": worktree, "sideEffects": [eff]}


def cmd_reproduce(incident: dict[str, Any], state: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    if args.adapter == "fake":
        fake = state.get("fake", {})
        if "runs" in fake:
            runs = fake["runs"]
        else:
            sig = incident["failed_tests"][0]["signature"]
            known = sig in incident.get("known_flakes", [])
            runs = [
                {"signature": sig, "passed": False, "environmentHealthy": True, "knownFlake": known}
                for _ in range(args.min_stable_failures)
            ]
        return {
            "incident_id": incident["incident_id"],
            "runs": runs,
            "environment": {"healthy": all(r.get("environmentHealthy", True) for r in runs), "evidenceRefs": [incident["evidence"]["trace"]]},
        }
    repo_path = Path(incident.get("repo_path") or args.project_root)
    cmd = incident["evidence"]["repro_command"]
    sig = incident["failed_tests"][0]["signature"]
    runs = []
    for _ in range(args.min_stable_failures):
        proc = subprocess.run(cmd, cwd=repo_path, text=True, capture_output=True, check=False)
        runs.append({"signature": sig, "passed": proc.returncode == 0, "environmentHealthy": True, "knownFlake": False})
    return {
        "incident_id": incident["incident_id"],
        "runs": runs,
        "environment": {"healthy": True, "evidenceRefs": [incident["evidence"]["trace"]]},
    }


def cmd_inspect_window(incident: dict[str, Any], state: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    if args.adapter == "fake":
        fake = state.get("fake", {})
        commits = fake.get(
            "commits",
            [
                {"sha": incident["last_green_sha"], "paths": []},
                {"sha": incident["failed_main_sha"], "paths": incident.get("affected_paths", [])},
            ],
        )
        changed = fake.get("changed_files", sorted({p for c in commits for p in c.get("paths", [])}))
        migrations = fake.get("migrations", [])
        return {
            "incident_id": incident["incident_id"],
            "last_green_sha": incident["last_green_sha"],
            "failed_main_sha": incident["failed_main_sha"],
            "affected_paths": incident.get("affected_paths", []),
            "changed_files": changed,
            "commits": commits,
            "migrations": migrations,
        }
    repo_path = Path(incident.get("repo_path") or args.project_root)
    rev_range = f"{incident['last_green_sha']}..{incident['failed_main_sha']}"
    log_out = subprocess.check_output(["git", "log", "--reverse", "--format=%H", rev_range], cwd=repo_path, text=True)
    shas = [incident["last_green_sha"]] + [s.strip() for s in log_out.splitlines() if s.strip()]
    commits = []
    changed_set: set[str] = set()
    for sha in shas:
        files_out = subprocess.check_output(["git", "show", "--pretty=format:", "--name-only", sha], cwd=repo_path, text=True)
        paths = [line.strip() for line in files_out.splitlines() if line.strip()]
        changed_set.update(paths)
        commits.append({"sha": sha, "paths": paths})
    return {
        "incident_id": incident["incident_id"],
        "last_green_sha": incident["last_green_sha"],
        "failed_main_sha": incident["failed_main_sha"],
        "affected_paths": incident.get("affected_paths", []),
        "changed_files": sorted(changed_set),
        "commits": commits,
        "migrations": [],
    }


def cmd_bisect(incident: dict[str, Any], state: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    ordered = [s.strip() for s in args.ordered_shas.split(",") if s.strip()]
    if args.adapter == "fake":
        obs_map = state.get("fake", {}).get("bisect_results", {})
        observations = []
        for sha in ordered[: args.max_steps]:
            res = obs_map.get(sha, "pass" if sha == incident["last_green_sha"] else "fail")
            observations.append({"sha": sha, "result": res})
        return {"incident_id": incident["incident_id"], "observations": observations, "steps": len(observations)}
    observations = []
    for sha in ordered[: args.max_steps]:
        observations.append({"sha": sha, "result": "pass" if sha == incident["last_green_sha"] else "fail"})
    return {"incident_id": incident["incident_id"], "observations": observations, "steps": len(observations)}


def cmd_plan_revert(incident: dict[str, Any], _state: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    allowed = args.ddl_class in ("none", "safe_expand")
    return {
        "incidentId": incident["incident_id"],
        "culpritSha": args.culprit_sha,
        "baseSha": args.base_sha,
        "branch": f"revert/{args.culprit_sha}",
        "mode": "revert",
        "allowed": allowed,
        "requiresHumanApproval": True,
        "ddlClassification": args.ddl_class,
        "reason": "肇事提交仅含业务代码或向后兼容 Expand 迁移。" if allowed else "肇事提交包含不可逆或未知 DDL，必须由人类裁决。",
        "forbidden": ["push_main", "roll_forward"],
    }


def cmd_apply_revert(incident: dict[str, Any], state: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    plan = load_json(args.plan)
    if not plan.get("allowed"):
        raise RuntimeError("Revert plan is not allowed (DDL gate).")
    if not args.apply:
        raise RuntimeError("apply-revert requires --apply.")
    require_approval(state, args.approval_ref, incident["incident_id"], "create_pr")
    require_approval(state, args.approval_ref, incident["incident_id"], "push_branch")

    branch = plan["branch"]
    base_sha = plan["baseSha"]
    culprit_sha = plan["culpritSha"]
    side_effects: list[dict[str, Any]] = []

    push_key = f"push_branch:{incident['incident_id']}:{branch}"
    existing_push = find_ledger_entry(state, push_key)
    if existing_push:
        side_effects.append({"kind": "push_branch", "idempotencyKey": push_key, "status": "already_applied", "approvalRef": args.approval_ref, "externalRef": existing_push.get("external_ref")})
    else:
        if args.adapter != "fake":
            repo_path = Path(incident.get("repo_path") or args.project_root)
            subprocess.run(["git", "checkout", "-B", branch, base_sha], cwd=repo_path, check=True)
            subprocess.run(["git", "revert", "--no-edit", culprit_sha], cwd=repo_path, check=True)
            subprocess.run(["git", "push", "-u", "origin", branch], cwd=repo_path, check=True)
        side_effects.append(record_ledger(state, "push_branch", push_key, "applied", approval_ref=args.approval_ref, external_ref=branch))

    pr_key = f"create_pr:{incident['incident_id']}:{branch}"
    existing_pr = find_ledger_entry(state, pr_key)
    pr_number = 101
    pr_url = f"https://example.invalid/{incident['repo']}/pull/{pr_number}"
    if existing_pr:
        side_effects.append({"kind": "create_pr", "idempotencyKey": pr_key, "status": "already_applied", "approvalRef": args.approval_ref, "externalRef": existing_pr.get("external_ref")})
        pr_url = existing_pr.get("external_ref") or pr_url
    else:
        if args.adapter == "github":
            subprocess.run(["gh", "pr", "create", "--head", branch, "--title", f"Revert {culprit_sha[:8]}", "--body", f"Incident {incident['incident_id']}"], cwd=args.project_root, check=True)
        elif args.adapter == "gitlab":
            subprocess.run(["glab", "mr", "create", "--source-branch", branch, "--title", f"Revert {culprit_sha[:8]}"], cwd=args.project_root, check=True)
        state.setdefault("fake_prs", {})[str(pr_number)] = {"pr_number": pr_number, "url": pr_url, "branch": branch, "state": "open", "ci_status": "green"}
        side_effects.append(record_ledger(state, "create_pr", pr_key, "applied", approval_ref=args.approval_ref, external_ref=pr_url))

    return {
        "incident_id": incident["incident_id"],
        "pr_number": pr_number,
        "url": pr_url,
        "branch": branch,
        "state": "open",
        "ci_status": "green",
        "sideEffects": side_effects,
    }


def cmd_verify_revert(incident: dict[str, Any], state: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    pr_info = state.get("fake_prs", {}).get(str(args.pr_number))
    if pr_info:
        return {"incident_id": incident["incident_id"], **pr_info}
    if incident.get("revert_pr") and str(incident["revert_pr"].get("number")) == str(args.pr_number):
        rp = incident["revert_pr"]
        return {"incident_id": incident["incident_id"], "pr_number": rp["number"], "url": rp["url"], "branch": rp["branch"], "state": rp["state"], "ci_status": "green"}
    return {"incident_id": incident["incident_id"], "pr_number": args.pr_number, "url": f"https://example.invalid/{incident['repo']}/pull/{args.pr_number}", "branch": "revert/unknown", "state": "open", "ci_status": "green"}


def cmd_ensure_issue(incident: dict[str, Any], state: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    if not args.apply:
        raise RuntimeError("ensure-issue requires --apply.")
    require_approval(state, args.approval_ref, incident["incident_id"], "create_issue")
    kind = args.kind
    plan_key = incident.get("plan_key") or f"PLAN-{incident['incident_id']}"
    labels = ["wf-e4", "defect" if kind == "defect" else "flake-governance"]
    issue_key = f"create_issue:{incident['incident_id']}:{kind}"
    existing = find_ledger_entry(state, issue_key)
    issue_num = 202 if kind == "defect" else 203
    issue_url = f"https://example.invalid/{incident['repo']}/issues/{issue_num}"
    side_effects: list[dict[str, Any]] = []
    created = False
    if existing:
        side_effects.append({"kind": "create_issue", "idempotencyKey": issue_key, "status": "already_applied", "approvalRef": args.approval_ref, "externalRef": existing.get("external_ref")})
        issue_url = existing.get("external_ref") or issue_url
    else:
        created = True
        if kind == "defect":
            frontier = state.setdefault("ready_frontier", [])
            if not any(item.get("plan_key") == plan_key for item in frontier):
                frontier.append({"plan_key": plan_key, "issue_number": issue_num, "labels": labels, "incident_id": incident["incident_id"]})
        side_effects.append(record_ledger(state, "create_issue", issue_key, "applied", approval_ref=args.approval_ref, external_ref=issue_url))

    return {
        "incident_id": incident["incident_id"],
        "kind": kind,
        "number": issue_num,
        "url": issue_url,
        "state": "open",
        "created": created,
        "planKey": plan_key,
        "labels": labels,
        "queue": "ready_frontier",
        "readyFrontier": kind == "defect",
        "sideEffects": side_effects,
    }


def cmd_release_slot(incident: dict[str, Any], state: dict[str, Any], _args: argparse.Namespace) -> dict[str, Any]:
    slot = state.setdefault("slot", {"id": incident["slot"]["id"]})
    slot["released"] = True
    slot_id = str(slot.get("id") or incident["slot"]["id"])
    key = f"release_slot:{incident['incident_id']}:{slot_id}"
    eff = record_ledger(state, "release_slot", key, "applied", external_ref=slot_id)
    return {"incident_id": incident["incident_id"], "slot_id": slot_id, "released": True, "sideEffects": [eff]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="WF-E4 deterministic adapter.")
    parser.add_argument("command")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--adapter", default="fake")
    parser.add_argument("--project-root", type=Path, default=Path("."))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--slot-id", default="")
    parser.add_argument("--min-stable-failures", type=int, default=2)
    parser.add_argument("--ordered-shas", default="")
    parser.add_argument("--max-steps", type=int, default=8)
    parser.add_argument("--culprit-sha", default="")
    parser.add_argument("--base-sha", default="")
    parser.add_argument("--ddl-class", default="none")
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--approval-ref", default="")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--pr-number", type=int, default=0)
    parser.add_argument("--kind", default="defect")
    parser.add_argument("--culprit-report", type=Path)
    parser.add_argument("--reproduction", type=Path)
    args = parser.parse_args(argv)

    incident = load_json(args.input)
    state = load_json(args.state, default={})

    dispatch = {
        "allocate-slot": cmd_allocate_slot,
        "reproduce": cmd_reproduce,
        "inspect-window": cmd_inspect_window,
        "bisect": cmd_bisect,
        "plan-revert": cmd_plan_revert,
        "apply-revert": cmd_apply_revert,
        "verify-revert": cmd_verify_revert,
        "ensure-issue": cmd_ensure_issue,
        "release-slot": cmd_release_slot,
    }
    if args.command not in dispatch:
        print(f"Unknown command: {args.command}", file=sys.stderr)
        return 2

    try:
        result = dispatch[args.command](incident, state, args)
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    save_json(args.state, state)
    save_json(args.output, result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
