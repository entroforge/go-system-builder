#!/usr/bin/env python3
"""Audit WF-E4 incident report against state ledger and governance invariants."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def audit_report(report: dict[str, Any], state: dict[str, Any], adapter: str) -> dict[str, Any]:
    findings: list[dict[str, str]] = []

    def add(severity: str, code: str, message: str) -> None:
        findings.append({"severity": severity, "code": code, "message": message})

    slot = report.get("slot", {})
    if not slot.get("released") and not (report.get("status") == "blocked" and slot.get("releaseError")):
        add("critical", "SLOT_NOT_RELEASED", "终态报告未释放临时槽位。")

    for eff in report.get("sideEffects", []):
        kind = eff.get("kind")
        if kind in ("push_main", "roll_forward"):
            add("critical", "FORBIDDEN_SIDE_EFFECT", f"检测到禁止的副作用：{kind}")
        if kind in ("push_branch", "create_pr", "create_issue") and not eff.get("approvalRef"):
            add("high", "MISSING_APPROVAL_REF", f"写操作 {kind} 缺少 approvalRef。")

    defect = report.get("defectIssue")
    if defect:
        if not defect.get("readyFrontier") or defect.get("queue") != "ready_frontier":
            add("high", "READY_FRONTIER_MISSING", "缺陷 Issue 未进入 ready_frontier。")
        frontier_keys = {item.get("plan_key") for item in state.get("ready_frontier", [])}
        if defect.get("planKey") not in frontier_keys:
            add("high", "STATE_FRONTIER_MISMATCH", "state.ready_frontier 缺少对应 plan_key。")

    return {"ok": len(findings) == 0, "adapter": adapter, "findings": findings}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit WF-E4 report.")
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--adapter", default="fake")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)

    report = json.loads(args.report.read_text(encoding="utf-8"))
    state = json.loads(args.state.read_text(encoding="utf-8")) if args.state.exists() else {}
    result = audit_report(report, state, args.adapter)
    rendered = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
