#!/usr/bin/env python3
"""Static audit for the visible, installable WF-E2 resource package."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path


PACKAGE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PACKAGE_ROOT.parents[1]

REQUIRED_FILES = [
    "SKILL.md",
    "README.md",
    "references/agents-md.md",
    "references/personas/e2-pr-remediator.md",
    "references/personas/e2-readonly-investigator.md",
    "tools/workflow-kit/core.ts",
    "tools/workflow-kit/core.test.ts",
    "tools/workflow-kit/body.ts",
    "tools/workflow-kit/build.py",
    "tools/workflow-kit/facade.d.ts",
    "tools/workflow-kit/verify.sh",
    "schemas/pr-remediation-event.schema.json",
    "schemas/pr-remediation-result.schema.json",
    "scripts/install.py",
    "scripts/test_install.py",
    "scripts/artifact_io.py",
    "scripts/pr_remediation_runtime.py",
    "scripts/test_runtime.py",
    "scripts/validate_pr_remediation.py",
    "scripts/test_validate_pr_remediation.py",
    "scripts/pr_remediation_dcr.py",
    "scripts/test_pr_remediation_dcr.py",
    "scripts/audit_pr_remediation.py",
    "scripts/test_audit_pr_remediation.py",
    "tests/fake-adapter.ts",
    "tests/real-git-adapter.ts",
    "tests/real-git.test.ts",
    "tests/fixtures/ci-failed.json",
    "tests/fixtures/flaky.json",
    "tests/fixtures/infra-failure.json",
    "tests/fixtures/merge-conflict.json",
    "tests/fixtures/review-request-changes.json",
    "tests/fixtures/t4-reject.json",
]

CORE_MARKERS = [
    "MAX_CUMULATIVE_ROUNDS = 3",
    "MAX_LOCAL_VERIFICATION_ROUNDS = 2",
    "INVESTIGATOR_AFTER_SAME_FAILURE_ROUNDS = 2",
    '"ci_failed"',
    '"merge_conflict"',
    '"review_request_changes"',
    '"t4_reject"',
    '"rebase_conflict"',
    '"implementation_defect"',
    '"fixture_compatibility"',
    '"design_conflict"',
    '"implementation_issue"',
    '"locked_spec_change"',
    '"non_blocking"',
    '"blocked::design"',
    '"wait_human"',
    "apply_side_effects",
    "apply_approved",
    "isHumanRedlineResult",
    "sanitizeText",
    "buildPushArgs",
    "releaseSlot",
    "runPrRemediation",
]

BODY_MARKERS = [
    "world.run",
    "prepareRemediation",
    "triageRemediation",
    "repairRemediation",
    "finalizeRemediation",
    "cleanupRemediation",
    "pr_remediation_runtime.py",
    "references/agents-md.md",
    "references/personas/e2-pr-remediator.md",
    "references/personas/e2-readonly-investigator.md",
    ".agents/skills/issue-delivery/schemas/repair-contract.schema.json",
    "tools/validate_test_suite.py",
    "applySideEffects",
    "applyApproved",
    "Phase 0",
    "Phase 1",
    "Phase 2",
    "Phase 3",
    "--result",
]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def audit_tree(root: Path, run_build: bool = True) -> list[str]:
    errors: list[str] = []
    for relative in REQUIRED_FILES:
        if not (root / relative).is_file():
            errors.append(f"missing required file: {relative}")
    if errors:
        return errors

    for relative in ("tools/workflow-kit/body.ts",):
        text = _read(root / relative)
        if re.search(r"^\s*(import|export)\s+", text, flags=re.MULTILINE):
            errors.append(f"top-level import/export found: {relative}")

    workflow = REPO_ROOT / "workflows" / "pr-remediation.dwf.ts"
    if not workflow.is_file():
        errors.append("missing visible workflow: workflows/pr-remediation.dwf.ts")
    else:
        text = _read(workflow)
        if re.search(r"^\s*(import|export)\s+", text, flags=re.MULTILINE):
            errors.append("generated workflow contains top-level import/export")

    for hidden in (
        REPO_ROOT / ".zcode" / "workflows" / "pr-remediation.dwf.ts",
        REPO_ROOT / ".zcode" / "agents" / "e2-pr-remediator.md",
        REPO_ROOT / ".zcode" / "agents" / "e2-readonly-investigator.md",
    ):
        if hidden.exists():
            errors.append(f"hidden deliverable must be removed: {hidden.relative_to(REPO_ROOT)}")

    core = _read(root / "tools/workflow-kit/core.ts")
    for marker in CORE_MARKERS:
        if marker not in core:
            errors.append(f"core missing marker: {marker}")

    body = _read(root / "tools/workflow-kit/body.ts")
    for marker in BODY_MARKERS:
        if marker not in body:
            errors.append(f"body missing marker: {marker}")
    for forbidden in (
        "CreateWorkflow",
        "wf-e2-slot-up",
        "wf-e2-slot-down",
        "wf-e2-static-gate",
        '"sh", ["-c"',
        '"node", ["-e"',
        ".zcode/agents/",
        ".zcode/workflows/",
        "scripts/validate_test_suite.py",
    ):
        if forbidden in body:
            errors.append(f"body contains forbidden runtime dependency: {forbidden}")

    remediator = _read(root / "references/personas/e2-pr-remediator.md")
    investigator = _read(root / "references/personas/e2-readonly-investigator.md")
    for marker in ("skills/slice-implementation/SKILL.md", "skills/blackbox-test-governance/SKILL.md"):
        if marker not in remediator:
            errors.append(f"remediator persona missing skill reference: {marker}")
    if "skills/readonly-root-cause-investigation/SKILL.md" not in investigator:
        errors.append("investigator persona missing readonly skill reference")
    if ".agents/skills/issue-delivery/schemas/repair-contract.schema.json" not in investigator:
        errors.append("investigator persona missing Repair Contract Schema path")
    if "injectAgentsMd: false" not in remediator or "injectAgentsMd: false" not in investigator:
        errors.append("personas must disable implicit AGENTS.md injection")

    for relative in ("schemas/pr-remediation-event.schema.json", "schemas/pr-remediation-result.schema.json"):
        try:
            schema = json.loads(_read(root / relative))
        except json.JSONDecodeError as exc:
            errors.append(f"invalid schema JSON {relative}: {exc}")
            continue
        if schema.get("$schema") != "https://json-schema.org/draft/2020-12/schema":
            errors.append(f"schema is not draft 2020-12: {relative}")

    if run_build:
        completed = subprocess.run(
            [
                sys.executable,
                "-S",
                str(root / "tools/workflow-kit/build.py"),
                "--check",
                "--output",
                "workflows/pr-remediation.dwf.ts",
            ],
            cwd=REPO_ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        if completed.returncode != 0:
            errors.append("workflow build drift check failed: " + (completed.stderr or completed.stdout).strip())
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit the WF-E2 resource package.")
    parser.add_argument("--root", type=Path, default=PACKAGE_ROOT)
    parser.add_argument("--skip-build", action="store_true")
    args = parser.parse_args(argv)
    errors = audit_tree(args.root.resolve(), run_build=not args.skip_build)
    print(json.dumps({"ok": not errors, "errors": errors}, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
