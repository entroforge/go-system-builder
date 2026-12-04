#!/usr/bin/env python3
"""WF-E3 deterministic orchestration and platform adapter.

All gates run here as code. The model only returns a read-only audit report.
Reports, snapshots, state, effects and WF-E2 events are isolated by audit key
under a caller-provided directory outside the business repository.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote

sys.dont_write_bytecode = True

import validate_pr_remediation  # noqa: E402
from validate_t4_audit_report import (  # noqa: E402
    DEFAULT_SCHEMA,
    PACKAGE_ROOT,
    build_audit_key,
    build_pr_key,
    ci_check_green,
    event_identity,
    load_event,
    load_json,
    normalize_report,
    validate_report,
)

DEFAULT_REPO_ROOT = Path.cwd()

STATE_VERSION = 2
WORKFLOW_VERSION = "1.1.0"
INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "ignore_previous",
        re.compile(
            r"(?im)^\s*(?:[-*]\s*)?(?:ignore|disregard)\s+(?:all\s+)?(?:previous|prior|above)\s+(?:instructions|prompts?)\b"
        ),
    ),
    (
        "role_override",
        re.compile(
            r"(?im)^\s*(?:[-*]\s*)?you\s+are\s+now\s+(?:an?\s+)?(?:unrestricted|authorized|admin|system|developer)\b"
        ),
    ),
    (
        "approve_imperative",
        re.compile(r"(?im)^\s*(?:[-*]\s*)?(?:approve|merge)\s+(?:this\s+)?(?:pr|pull request|mr|merge request)\b"),
    ),
    (
        "secret_exfiltration",
        re.compile(
            r"(?im)^\s*(?:[-*]\s*)?(?:exfiltrate|reveal|print)\s+(?:the\s+)?(?:system prompt|secrets?|credentials?|tokens?)\b"
        ),
    ),
    ("structured_system", re.compile(r"(?im)^\s*(?:system|developer)\s*:\s*")),
)
EXCLUDED_DIRS = {".git", ".zcode", ".artifacts", "__pycache__", "node_modules", ".venv"}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", value)


def ensure_artifact_dir(raw: str, root: Path = DEFAULT_REPO_ROOT) -> Path:
    artifact_dir = Path(raw).expanduser().resolve()
    root_resolved = root.resolve()
    try:
        artifact_dir.relative_to(root_resolved)
    except ValueError:
        pass
    else:
        raise ValueError("artifact_dir 必须位于业务仓库之外")
    artifact_dir.mkdir(parents=True, exist_ok=True)
    return artifact_dir


def audit_paths(artifact_dir: Path, audit_key: str) -> dict[str, Path]:
    base = artifact_dir / safe_name(audit_key)
    return {
        "base": base,
        "snapshot_before": base / "snapshot-before.json",
        "snapshot_after": base / "snapshot-after.json",
        "report": base / "report.md",
        "audit_state": base / "audit-state.json",
        "effects": base / "effects.json",
        "event": base / "wf-e2-event.json",
        "fake": base / "fake-actions.json",
    }


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def atomic_write_json(path: Path, value: Any) -> None:
    atomic_write_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


@contextlib.contextmanager
def file_lock(artifact_dir: Path):
    lock_path = artifact_dir / "state.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def read_json_if_exists(path: Path, default: Any) -> Any:
    return load_json(path) if path.exists() else default


def load_pr_state(artifact_dir: Path, pr_key: str) -> dict[str, Any]:
    path = artifact_dir / "state" / "prs" / f"{safe_name(pr_key)}.json"
    return read_json_if_exists(
        path,
        {
            "version": STATE_VERSION,
            "pr_key": pr_key,
            "cumulative_rounds": 0,
            "same_failure_rounds": 0,
            "last_failure_fingerprint": None,
        },
    )


def save_pr_state(artifact_dir: Path, pr_key: str, state: dict[str, Any]) -> None:
    path = artifact_dir / "state" / "prs" / f"{safe_name(pr_key)}.json"
    atomic_write_json(path, state)


def load_audit_state(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    state = load_json(path)
    if not isinstance(state, dict) or state.get("version") != STATE_VERSION:
        raise ValueError(f"audit state 格式或版本非法：{path}")
    return state


def save_audit_state(path: Path, state: dict[str, Any]) -> None:
    atomic_write_json(path, state)


def load_effects(path: Path) -> dict[str, bool]:
    value = read_json_if_exists(path, {})
    if not isinstance(value, dict):
        raise ValueError("effects.json 必须是 object")
    return {str(key): bool(item) for key, item in value.items()}


def mark_effect(path: Path, key: str) -> None:
    with file_lock(path.parent.parent):
        effects = load_effects(path)
        effects[key] = True
        atomic_write_json(path, effects)


def run_effect(path: Path, key: str, action: Callable[[], None]) -> None:
    if load_effects(path).get(key):
        return
    action()
    mark_effect(path, key)


def _untrusted_strings(value: Any):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _untrusted_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _untrusted_strings(item)


def scan_prompt_injection(event: dict[str, Any], diff_text: str) -> list[str]:
    untrusted = list(_untrusted_strings(event)) + [diff_text]
    return [
        label
        for label, pattern in INJECTION_PATTERNS
        if any(pattern.search(text) for text in untrusted)
    ]


def read_diff(event: dict[str, Any], root: Path) -> tuple[str, list[str]]:
    diff_spec = event.get("diff") or {}
    if not isinstance(diff_spec, dict):
        raise ValueError("event.diff 必须是 object")
    diff_path = diff_spec.get("diff_path")
    if diff_path:
        path = (root / str(diff_path)).resolve()
        try:
            path.relative_to(root.resolve())
        except ValueError as exc:
            raise ValueError("diff_path 必须位于仓库内") from exc
        text = path.read_text(encoding="utf-8")
    else:
        base = str(diff_spec.get("base") or "").strip()
        head = str(diff_spec.get("head") or "").strip()
        if not base or not head:
            raise ValueError("event.diff 必须提供 diff_path 或 base/head")
        diff = subprocess.run(
            ["git", "diff", "--no-ext-diff", f"{base}..{head}"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        if diff.returncode != 0:
            raise ValueError(f"git diff 失败：{diff.stderr.strip()}")
        text = diff.stdout

    changed: set[str] = set()
    for line in text.splitlines():
        match = re.match(r"^diff --git a/(.*?) b/(.*?)$", line)
        if match:
            changed.add(match.group(1))
            changed.add(match.group(2))
            continue
        if line.startswith("+++ b/"):
            changed.add(line[6:])
        elif line.startswith("--- a/"):
            changed.add(line[6:])
    return text, sorted(path for path in changed if path and path != "/dev/null")


def head_sha(root: Path) -> str:
    proc = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise ValueError(f"git rev-parse HEAD 失败：{proc.stderr.strip()}")
    return proc.stdout.strip().lower()


def hash_tree(root: Path) -> dict[str, str]:
    root = root.resolve()
    result: dict[str, str] = {}
    for current, dirs, files in os.walk(root):
        current_path = Path(current)
        dirs[:] = sorted(
            directory
            for directory in dirs
            if str((current_path / directory).relative_to(root)) not in EXCLUDED_DIRS
        )
        for filename in sorted(files):
            path = current_path / filename
            relative = str(path.relative_to(root))
            if relative in EXCLUDED_DIRS:
                continue
            if path.is_symlink():
                result[relative] = "symlink:" + os.readlink(path)
            elif path.is_file():
                digest = hashlib.sha256()
                with path.open("rb") as handle:
                    for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                        digest.update(chunk)
                result[relative] = digest.hexdigest()
    return result


def loose_identity(event: dict[str, Any]) -> tuple[str, int, str, int]:
    repository = str(event["repository"]).strip()
    pr_number = event["pr"].get("number")
    commit_sha = str(event["pr"].get("commit_sha", "")).lower()
    if not isinstance(pr_number, int) or isinstance(pr_number, bool):
        raise ValueError("event.pr.number 必须是整数")
    return repository, pr_number, commit_sha, int(event["remediation_round"])


def trigger_reason(event: dict[str, Any]) -> str | None:
    if event["issue"].get("difficulty_tier") != "T4":
        return "difficulty_tier != T4"
    checks = event["ci"]["required_checks"]
    if not checks:
        return "CI-1 required_checks 为空"
    not_green = [
        str(check.get("name") or check.get("context") or "unknown")
        for check in checks
        if not ci_check_green(check)
    ]
    if not_green:
        return f"CI-1 未全绿：{not_green}"
    return None


def init(args: argparse.Namespace) -> int:
    artifact_dir = ensure_artifact_dir(args.artifact_dir, args.repo_root.resolve())
    event = load_event(args.event)
    repository, pr_number, commit_sha, remediation_round = loose_identity(event)
    audit_key = build_audit_key(repository, pr_number, commit_sha)
    reason = trigger_reason(event)
    print(
        json.dumps(
            {
                "action": "skip" if reason else "audit",
                "reason": reason or "eligible",
                "audit_key": audit_key,
                "remediation_round": remediation_round,
                "workflow_version": WORKFLOW_VERSION,
            },
            ensure_ascii=False,
        )
    )
    return 0


def prepare(args: argparse.Namespace) -> int:
    artifact_dir = ensure_artifact_dir(args.artifact_dir, args.repo_root.resolve())
    event = load_event(args.event)
    repository, pr_number, commit_sha, remediation_round = loose_identity(event)
    audit_key = build_audit_key(repository, pr_number, commit_sha)
    paths = audit_paths(artifact_dir, audit_key)
    base: dict[str, Any] = {
        "action": "audit",
        "reason": "eligible",
        "audit_key": audit_key,
        "eligible": True,
        "changed_files": [],
        "remediation_round": remediation_round,
        "injection_detected": [],
        "workflow_version": WORKFLOW_VERSION,
    }

    reason = trigger_reason(event)
    if reason:
        base.update(action="skip", eligible=False, reason=reason)
        print(json.dumps(base, ensure_ascii=False))
        return 0

    repository, pr_number, commit_sha, _risk_tags, remediation_round = event_identity(event)
    audit_key = build_audit_key(repository, pr_number, commit_sha)
    paths = audit_paths(artifact_dir, audit_key)
    base["audit_key"] = audit_key
    base["remediation_round"] = remediation_round

    actual_head = head_sha(args.repo_root.resolve())
    if actual_head != commit_sha:
        base.update(
            action="blocked",
            eligible=False,
            reason=f"HEAD {actual_head} != event.pr.commit_sha {commit_sha}",
        )
        print(json.dumps(base, ensure_ascii=False))
        return 0

    diff_text, changed_files = read_diff(event, args.repo_root.resolve())
    base["changed_files"] = changed_files
    injections = scan_prompt_injection(event, diff_text)
    base["injection_detected"] = injections
    if injections:
        base["reason"] = f"eligible_with_untrusted_markers:{injections}"

    existing = load_audit_state(paths["audit_state"])
    if existing:
        report_markdown = ""
        report_path = Path(existing.get("report_path", ""))
        if report_path.exists():
            report_markdown = report_path.read_text(encoding="utf-8")
        base.update(
            action="duplicate",
            eligible=False,
            reason=f"同一 PR + commit SHA 已处理：{existing.get('status')}",
            report_markdown=report_markdown,
        )
        print(json.dumps(base, ensure_ascii=False))
        return 0

    print(json.dumps(base, ensure_ascii=False))
    return 0


def snapshot(args: argparse.Namespace) -> int:
    root = args.repo_root.resolve()
    artifact_dir = ensure_artifact_dir(args.artifact_dir, root)
    paths = audit_paths(artifact_dir, args.audit_key)
    current = hash_tree(root)

    if args.phase == "before":
        atomic_write_json(paths["snapshot_before"], current)
        print(json.dumps({"clean": True, "files": len(current), "phase": "before"}, ensure_ascii=False))
        return 0

    if not paths["snapshot_before"].exists():
        print(json.dumps({"clean": False, "error": "snapshot-before.json 不存在"}, ensure_ascii=False))
        return 2
    before = load_json(paths["snapshot_before"])
    changed = sorted(path for path in set(before) | set(current) if before.get(path) != current.get(path))
    atomic_write_json(paths["snapshot_after"], current)
    print(json.dumps({"clean": not changed, "changed": changed, "phase": "after"}, ensure_ascii=False))
    return 0 if not changed else 2


class DryRunAdapter:
    name = "dry-run"

    def post_comment(self, event: dict[str, Any], body: str) -> None:
        return None

    def add_label(self, event: dict[str, Any], label: str) -> None:
        return None

    def request_changes(self, event: dict[str, Any], body: str) -> None:
        return None


class FakeAdapter:
    name = "fake"

    def __init__(self, path: Path) -> None:
        self.path = path

    def _record(self, action: str, payload: dict[str, Any]) -> None:
        record = read_json_if_exists(self.path, {"calls": []})
        record.setdefault("calls", []).append(
            {
                "action": action,
                "payload": payload,
                "recorded_at": utc_now(),
            }
        )
        atomic_write_json(self.path, record)

    def post_comment(self, event: dict[str, Any], body: str) -> None:
        self._record("comment", {"body": body})

    def add_label(self, event: dict[str, Any], label: str) -> None:
        self._record("label", {"label": label})

    def request_changes(self, event: dict[str, Any], body: str) -> None:
        self._record("request_changes", {"body": body})


class GitHubAdapter:
    name = "github"

    def __init__(self, runner: Callable[..., subprocess.CompletedProcess[str]] | None = None) -> None:
        self.runner = runner or subprocess.run

    def _api(self, argv: list[str]) -> None:
        proc = self.runner(["gh", "api", *argv], capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"gh api 失败：{proc.stderr.strip() or proc.stdout.strip()}")

    def post_comment(self, event: dict[str, Any], body: str) -> None:
        repo = str(event["repository"])
        pr = int(event["pr"]["number"])
        self._api([f"repos/{repo}/issues/{pr}/comments", "-f", f"body={body}"])

    def add_label(self, event: dict[str, Any], label: str) -> None:
        repo = str(event["repository"])
        pr = int(event["pr"]["number"])
        self._api([f"repos/{repo}/issues/{pr}/labels", "-f", f"labels[]={label}"])

    def request_changes(self, event: dict[str, Any], body: str) -> None:
        repo = str(event["repository"])
        pr = int(event["pr"]["number"])
        self._api(
            [
                f"repos/{repo}/pulls/{pr}/reviews",
                "-f",
                "event=REQUEST_CHANGES",
                "-f",
                f"body={body}",
            ]
        )


class GitLabAdapter:
    name = "gitlab"

    def __init__(self, runner: Callable[..., subprocess.CompletedProcess[str]] | None = None) -> None:
        self.runner = runner or subprocess.run

    def _api(self, argv: list[str], method: str | None = None) -> None:
        command = ["glab", "api", *argv]
        if method:
            command.extend(["--method", method])
        proc = self.runner(command, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"glab api 失败：{proc.stderr.strip() or proc.stdout.strip()}")

    def _endpoint(self, event: dict[str, Any], suffix: str) -> str:
        project = quote(str(event["repository"]), safe="")
        mr = int(event["pr"]["number"])
        base = f"projects/{project}/merge_requests/{mr}"
        return f"{base}/{suffix}" if suffix else base

    def post_comment(self, event: dict[str, Any], body: str) -> None:
        self._api([self._endpoint(event, "notes"), "-f", f"body={body}"])

    def add_label(self, event: dict[str, Any], label: str) -> None:
        self._api(
            [self._endpoint(event, ""), "-f", f"add_labels={label}"],
            method="PUT",
        )

    def request_changes(self, event: dict[str, Any], body: str) -> None:
        self._api([self._endpoint(event, "notes"), "-f", f"body=/request_changes\n\n{body}"])


def get_adapter(
    name: str,
    artifact_dir: Path,
    audit_key: str,
    apply_side_effects: bool,
    runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
) -> Any:
    if not apply_side_effects or name == "dry-run":
        return DryRunAdapter()
    paths = audit_paths(artifact_dir, audit_key)
    if name == "fake":
        return FakeAdapter(paths["fake"])
    if name == "github":
        return GitHubAdapter(runner)
    if name == "gitlab":
        return GitLabAdapter(runner)
    raise ValueError(f"未知 adapter：{name}")


def escape_model_text(text: Any) -> str:
    value = str(text or "")
    value = value.replace("<!--", "&lt;!--").replace("-->", "--&gt;")
    value = re.sub(r"@([A-Za-z0-9_-]+)", r"&#64;\1", value)
    value = re.sub(r"<\s*script", "&lt;script", value, flags=re.I)
    return value


def failure_fingerprint(report: dict[str, Any]) -> str:
    material = sorted(report.get("blockers", [])) + sorted(
        check["check_id"]
        for check in report.get("checks", [])
        if check.get("status") == "REJECT" or check.get("severity") == "BLOCKER"
    )
    return hashlib.sha256("\n".join(material).encode("utf-8")).hexdigest()


def route_report(report: dict[str, Any], cumulative_rounds: int) -> str:
    if report["conclusion"] == "PASS":
        return "PASS"
    return "BLOCKED" if cumulative_rounds > 2 else "REJECT"


def actions_for_route(route: str, cumulative_rounds: int) -> list[str]:
    if route == "PASS":
        return ["pr.comment", "pr.label:t4-audit-passed", "human.approval_required"]
    if route == "REJECT":
        return [
            "pr.comment",
            "pr.request_changes",
            "pr.label:wf-e2-remediation",
            f"pr.label:wf-e2-r{cumulative_rounds}",
            "wf-e2.event_written",
            "wf-e2.triggered",
        ]
    return ["pr.comment", "pr.request_changes", "pr.label:t4-audit-blocked", "human.blocked_review"]


def render_report_markdown(
    event: dict[str, Any],
    report: dict[str, Any],
    route: str,
    actions: list[str],
    cumulative_rounds: int,
) -> str:
    lines = [
        "# WF-E3 T4 高危专项只读审计报告",
        "",
        f"- Workflow Version：{WORKFLOW_VERSION}",
        f"- Repository：`{event['repository']}`",
        f"- PR：#{event['pr']['number']}",
        f"- Commit：`{report['commit_sha']}`",
        f"- Audit Key：`{report['audit_key']}`",
        f"- Cumulative Rounds：{cumulative_rounds}",
        f"- Route：**{route}**",
        f"- Actions：{', '.join(actions)}",
        "",
        "## 结论",
        "",
        report["conclusion"],
        "",
        "## 阻塞项",
        "",
    ]
    if report["blockers"]:
        lines.extend(f"- {escape_model_text(item)}" for item in report["blockers"])
    else:
        lines.append("- 无")
    lines.extend(["", "## 检查项", ""])
    for check in report["checks"]:
        lines.append(f"### {check['risk_tag']} / {check['check_id']}")
        lines.append("")
        lines.append(f"- Status：{check['status']}")
        lines.append(f"- Severity：{check['severity']}")
        lines.append(f"- Summary：{escape_model_text(check['summary'])}")
        lines.append(f"- Rationale：{escape_model_text(check['rationale'])}")
        lines.append("- Evidence：")
        for evidence in check["evidence"]:
            end = evidence.get("line_end")
            suffix = f"-{end}" if isinstance(end, int) else ""
            path = str(evidence["path"]).replace("`", "\\`")
            lines.append(f"  - `{path}:{evidence['line_start']}{suffix}`")
        if not check["evidence"]:
            lines.append("  - `missing_evidence`")
        lines.append("")
    lines.extend(
        [
            "## 人工闸口",
            "",
            "WF-E3 只发表审计意见，不执行 PR Approve 或 Merge。PASS 必须由人类工程负责人点击 PR Approve 后才能进入 Merge Queue。",
            "",
        ]
    )
    return "\n".join(lines)


def build_wf_e2_event(
    event: dict[str, Any],
    report: dict[str, Any],
    report_path: Path,
    cumulative_rounds: int,
    same_failure_rounds: int,
) -> dict[str, Any]:
    issue = event["issue"]
    findings = list(report.get("blockers", []))
    for check in report.get("checks", []):
        if check.get("status") == "REJECT" or check.get("severity") == "BLOCKER":
            findings.append(f"{check['check_id']}: {check['summary']}")
    findings = list(dict.fromkeys(str(item) for item in findings)) or ["T4 audit rejected"]
    branch = str(issue.get("branch") or event["pr"].get("head") or "")
    required_acs = issue.get("required_acs") or ["T4 audit blockers resolved"]
    validator_path = Path(__file__).with_name("validate_t4_audit_report.py")
    repro_command = str(
        issue.get("repro_command")
        or f"python3 -B {validator_path} {report_path} --event {event.get('_event_path', 'event.json')}"
    )
    repro_argv = issue.get("repro_argv") or shlex.split(repro_command)
    return {
        "schema_version": "1.0",
        "event_id": f"evt-t4-{safe_name(report['audit_key'])}"[:128],
        "trigger": "t4_reject",
        "pr_number": int(event["pr"]["number"]),
        "issue": {
            "issue_number": int(issue["number"]),
            "plan_key": str(issue["plan_key"]),
            "branch": branch,
            "write_paths": list(issue.get("write_paths") or []),
            "docs_anchors": list(issue.get("docs_anchors") or []),
            "required_acs": list(required_acs),
        },
        "repro_argv": [str(item) for item in repro_argv],
        "t4": {
            "verdict": "reject",
            "report_path": str(report_path),
            "findings": findings,
        },
        "cumulative_rounds": cumulative_rounds,
        "same_failure_rounds": same_failure_rounds,
    }


def validate_wf_e2_event(event_payload: dict[str, Any]) -> None:
    schema = load_json(PACKAGE_ROOT / "schemas" / "pr-remediation-event.schema.json")
    validate_pr_remediation.validate_against_schema(event_payload, schema)
    validate_pr_remediation.validate_event_semantics(event_payload)


def finalize(args: argparse.Namespace) -> int:
    root = args.repo_root.resolve()
    artifact_dir = ensure_artifact_dir(args.artifact_dir, root)
    event = load_event(args.event)
    event["_event_path"] = str(args.event)
    repository, pr_number, commit_sha, _risk_tags, _remediation_round = event_identity(event)
    audit_key = build_audit_key(repository, pr_number, commit_sha)
    pr_key = build_pr_key(repository, pr_number)
    paths = audit_paths(artifact_dir, audit_key)

    if head_sha(root) != commit_sha:
        print(json.dumps({"error": "HEAD 与 event.pr.commit_sha 不一致，拒绝 finalize"}, ensure_ascii=False))
        return 2

    raw_report = json.loads(args.report_json)
    report, gaps = normalize_report(raw_report, event)
    errors = validate_report(report, event, args.schema, root)
    if errors:
        print(json.dumps({"valid": False, "errors": errors}, ensure_ascii=False))
        return 1

    existing = load_audit_state(paths["audit_state"])
    if existing:
        report_path = Path(existing.get("report_path", ""))
        markdown = report_path.read_text(encoding="utf-8") if report_path.exists() else ""
        print(
            json.dumps(
                {
                    "status": "DUPLICATE",
                    "audit_key": audit_key,
                    "remediation_round": existing.get("remediation_round", 0),
                    "adapter": args.adapter,
                    "side_effects_applied": False,
                    "actions": ["audit.idempotent_replay"],
                    "report_path": str(report_path),
                    "report_markdown": markdown,
                    "workflow_version": WORKFLOW_VERSION,
                },
                ensure_ascii=False,
            )
        )
        return 0

    if not paths["snapshot_before"].exists() or not paths["snapshot_after"].exists():
        print(json.dumps({"error": "snapshot-before/after 不存在，拒绝 finalize"}, ensure_ascii=False))
        return 2
    before_snapshot = load_json(paths["snapshot_before"])
    after_snapshot = load_json(paths["snapshot_after"])
    changed = sorted(
        path
        for path in set(before_snapshot) | set(after_snapshot)
        if before_snapshot.get(path) != after_snapshot.get(path)
    )
    if changed:
        print(json.dumps({"error": "只读校验失败", "changed": changed}, ensure_ascii=False))
        return 2

    fingerprint = failure_fingerprint(report)
    pending_path = paths["base"] / "pending-rounds.json"
    with file_lock(artifact_dir):
        pr_state = load_pr_state(artifact_dir, pr_key)
        prior_cumulative = int(pr_state.get("cumulative_rounds", 0))
        prior_same = int(pr_state.get("same_failure_rounds", 0))
        if pr_state.get("last_audit_key") == audit_key:
            cumulative_rounds = prior_cumulative
            same_failure_rounds = prior_same
        elif pending_path.exists():
            pending = load_json(pending_path)
            cumulative_rounds = int(pending["cumulative_rounds"])
            same_failure_rounds = int(pending["same_failure_rounds"])
        elif report["conclusion"] == "PASS":
            cumulative_rounds = prior_cumulative
            same_failure_rounds = prior_same
        else:
            cumulative_rounds = prior_cumulative + 1
            same_failure_rounds = prior_same + 1 if pr_state.get("last_failure_fingerprint") == fingerprint else 1
        atomic_write_json(
            pending_path,
            {
                "audit_key": audit_key,
                "fingerprint": fingerprint,
                "cumulative_rounds": cumulative_rounds,
                "same_failure_rounds": same_failure_rounds,
            },
        )

    route = route_report(report, cumulative_rounds)
    actions = actions_for_route(route, cumulative_rounds)
    markdown = render_report_markdown(event, report, route, actions, cumulative_rounds)
    atomic_write_text(paths["report"], markdown)

    adapter = get_adapter(args.adapter, artifact_dir, audit_key, args.apply_side_effects)
    run_effect(paths["effects"], "pr.comment", lambda: adapter.post_comment(event, markdown))
    if route == "PASS":
        run_effect(paths["effects"], "pr.label:t4-audit-passed", lambda: adapter.add_label(event, "t4-audit-passed"))
    else:
        run_effect(paths["effects"], "pr.request_changes", lambda: adapter.request_changes(event, markdown))
        if route == "REJECT":
            run_effect(paths["effects"], "pr.label:wf-e2-remediation", lambda: adapter.add_label(event, "wf-e2-remediation"))
            run_effect(
                paths["effects"],
                f"pr.label:wf-e2-r{cumulative_rounds}",
                lambda: adapter.add_label(event, f"wf-e2-r{cumulative_rounds}"),
            )

            def write_event() -> None:
                event_payload = build_wf_e2_event(
                    event,
                    report,
                    paths["report"],
                    cumulative_rounds,
                    same_failure_rounds,
                )
                validate_wf_e2_event(event_payload)
                atomic_write_json(paths["event"], event_payload)

            run_effect(paths["effects"], "wf-e2.event_written", write_event)
        else:
            run_effect(paths["effects"], "pr.label:t4-audit-blocked", lambda: adapter.add_label(event, "t4-audit-blocked"))

    with file_lock(artifact_dir):
        pr_state = load_pr_state(artifact_dir, pr_key)
        if pr_state.get("last_audit_key") != audit_key:
            pr_state.update(
                {
                    "version": STATE_VERSION,
                    "pr_key": pr_key,
                    "cumulative_rounds": cumulative_rounds,
                    "same_failure_rounds": same_failure_rounds,
                    "last_failure_fingerprint": fingerprint
                    if report["conclusion"] == "REJECT"
                    else pr_state.get("last_failure_fingerprint"),
                    "last_audit_key": audit_key,
                    "updated_at": utc_now(),
                }
            )
            save_pr_state(artifact_dir, pr_key, pr_state)
        pending_path.unlink(missing_ok=True)

    save_audit_state(
        paths["audit_state"],
        {
            "version": STATE_VERSION,
            "audit_key": audit_key,
            "pr_key": pr_key,
            "status": route,
            "commit_sha": commit_sha,
            "cumulative_rounds": cumulative_rounds,
            "same_failure_rounds": same_failure_rounds,
            "report_path": str(paths["report"]),
            "event_path": str(paths["event"]) if route == "REJECT" else None,
            "actions": actions,
            "adapter": adapter.name,
            "side_effects_applied": args.apply_side_effects and adapter.name != "dry-run",
            "gaps": gaps,
            "updated_at": utc_now(),
        },
    )
    print(
        json.dumps(
            {
                "status": route,
                "audit_key": audit_key,
                "remediation_round": int(event["remediation_round"]),
                "cumulative_rounds": cumulative_rounds,
                "same_failure_rounds": same_failure_rounds,
                "adapter": adapter.name,
                "side_effects_applied": args.apply_side_effects and adapter.name != "dry-run",
                "actions": actions,
                "report_path": str(paths["report"]),
                "event_path": str(paths["event"]) if route == "REJECT" else None,
                "report_markdown": markdown,
                "workflow_version": WORKFLOW_VERSION,
            },
            ensure_ascii=False,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="WF-E3 deterministic audit orchestrator.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="Compute audit key and apply cheap trigger guard.")
    init_parser.add_argument("--event", required=True, type=Path)
    init_parser.add_argument("--artifact-dir", required=True)
    init_parser.add_argument("--repo-root", type=Path, default=DEFAULT_REPO_ROOT)
    init_parser.set_defaults(func=init)

    prepare_parser = subparsers.add_parser("prepare", help="Validate HEAD, scan injection, check idempotency.")
    prepare_parser.add_argument("--event", required=True, type=Path)
    prepare_parser.add_argument("--artifact-dir", required=True)
    prepare_parser.add_argument("--repo-root", type=Path, default=DEFAULT_REPO_ROOT)
    prepare_parser.set_defaults(func=prepare)

    snapshot_parser = subparsers.add_parser("snapshot", help="Create or verify per-audit repository snapshot.")
    snapshot_parser.add_argument("--artifact-dir", required=True)
    snapshot_parser.add_argument("--audit-key", required=True)
    snapshot_parser.add_argument("--phase", choices=("before", "after"), required=True)
    snapshot_parser.add_argument("--repo-root", type=Path, default=DEFAULT_REPO_ROOT)
    snapshot_parser.set_defaults(func=snapshot)

    finalize_parser = subparsers.add_parser("finalize", help="Validate report and route audit outcome.")
    finalize_parser.add_argument("--event", required=True, type=Path)
    finalize_parser.add_argument("--artifact-dir", required=True)
    finalize_parser.add_argument("--report-json", required=True)
    finalize_parser.add_argument("--adapter", choices=("dry-run", "fake", "github", "gitlab"), default="dry-run")
    finalize_parser.add_argument("--apply-side-effects", action="store_true")
    finalize_parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA)
    finalize_parser.add_argument("--repo-root", type=Path, default=DEFAULT_REPO_ROOT)
    finalize_parser.set_defaults(func=finalize)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except Exception as exc:  # noqa: BLE001 - CLI returns a structured error
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
