#!/usr/bin/env python3
"""Write a blueprint-compliant WF-E2 DCR markdown file."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


SAFE_PLAN_KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def safe_relative_dir(value: str) -> Path:
    path = Path(value)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("target asset dir must be a safe workspace-relative path")
    return path


def write_dcr(
    target_asset_dir: str,
    plan_key: str,
    event_id: str,
    source_pr: int,
    source_branch: str,
    target: str,
    change_class: str,
    conflicting_anchors: list[str],
    factual_evidence: list[str],
    proposed_resolution: str,
    run_id: str,
    workflow_version: str,
) -> dict[str, Any]:
    if SAFE_PLAN_KEY.fullmatch(plan_key) is None:
        raise ValueError("invalid plan_key")
    if not event_id or "/" in event_id or "\\" in event_id:
        raise ValueError("invalid event_id")
    if target not in {"foundation", "ui-system"} and not target.startswith("subsystem:"):
        raise ValueError("invalid DCR target")
    if change_class not in {"Class B", "Class C"}:
        raise ValueError("invalid change_class")

    asset_dir = safe_relative_dir(target_asset_dir)
    dcr_dir = asset_dir / "dcr"
    dcr_dir.mkdir(parents=True, exist_ok=True)
    pattern = re.compile(rf"^DCR-{re.escape(plan_key)}-(\d+)\.md$")
    maximum = 0
    for path in dcr_dir.glob(f"DCR-{plan_key}-*.md"):
        match = pattern.match(path.name)
        if match is not None:
            maximum = max(maximum, int(match.group(1)))
    sequence = maximum + 1
    dcr_id = f"DCR-{plan_key}-{sequence:02d}"
    path = dcr_dir / f"{dcr_id}.md"

    lines = [
        f"# {dcr_id}",
        "",
        f"- `dcr_id`: {dcr_id}",
        f"- `source_plan_key`: {plan_key}",
        f"- `source_pr`: #{source_pr}",
        f"- `source_branch`: `{source_branch}`",
        f"- `target`: {target}",
        f"- `target_asset_dir`: {asset_dir.as_posix()}",
        f"- `change_class`: {change_class}",
        "- `status`: blocked::design",
        f"- `event_id`: {event_id}",
        f"- `run_id`: {run_id}",
        f"- `workflow_version`: {workflow_version}",
        "",
        "## Conflicting Anchors",
        "",
        *[f"- `{anchor}`" for anchor in conflicting_anchors],
        "",
        "## Factual Evidence",
        "",
        *[f"- `{item}`" for item in factual_evidence],
        "",
        "## Proposed Resolution",
        "",
        proposed_resolution,
        "",
        "## Preservation",
        "",
        "- 保留原 PR 分支、Worktree、已有提交和证据；不得删除或强推现场。",
        "- 设计层完成修订并由 delivery-planner 刷新 Issue 后，移除 `blocked::design` 再恢复原分支。",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")
    return {"id": dcr_id, "path": path.as_posix(), "sequence": sequence}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write a WF-E2 DCR markdown file.")
    parser.add_argument("--target-asset-dir", required=True)
    parser.add_argument("--plan-key", required=True)
    parser.add_argument("--event-id", required=True)
    parser.add_argument("--source-pr", required=True, type=int)
    parser.add_argument("--source-branch", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--change-class", required=True)
    parser.add_argument("--anchors", action="append", required=True)
    parser.add_argument("--evidence", action="append", required=True)
    parser.add_argument("--proposed-resolution", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--workflow-version", required=True)
    args = parser.parse_args(argv)

    try:
        receipt = write_dcr(
            target_asset_dir=args.target_asset_dir,
            plan_key=args.plan_key,
            event_id=args.event_id,
            source_pr=args.source_pr,
            source_branch=args.source_branch,
            target=args.target,
            change_class=args.change_class,
            conflicting_anchors=args.anchors,
            factual_evidence=args.evidence,
            proposed_resolution=args.proposed_resolution,
            run_id=args.run_id,
            workflow_version=args.workflow_version,
        )
    except (OSError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps({"ok": True, **receipt}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
