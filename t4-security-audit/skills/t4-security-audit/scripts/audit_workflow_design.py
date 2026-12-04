#!/usr/bin/env python3
"""Static architecture audit for the WF-E3 skill package."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
RESOURCE_ROOT = PACKAGE_ROOT.parents[1]
DEFAULT_WORKFLOW = RESOURCE_ROOT / "workflows" / "t4-security-audit.dwf.ts"


def audit(skill_root: Path, workflow: Path) -> list[str]:
    errors: list[str] = []
    required = [
        skill_root / "SKILL.md",
        skill_root / "references" / "agents-md.md",
        skill_root / "references" / "personas" / "e3-t4-security-auditor.md",
        skill_root / "schemas" / "t4-audit-report.schema.json",
        skill_root / "schemas" / "pr-remediation-event.schema.json",
        skill_root / "scripts" / "install.py",
        skill_root / "scripts" / "t4_audit.py",
        skill_root / "scripts" / "validate_t4_audit_report.py",
        skill_root / "tools" / "workflow-kit" / "core.ts",
        skill_root / "tools" / "workflow-kit" / "body.ts",
        skill_root / "tools" / "workflow-kit" / "build.py",
        skill_root / "tools" / "workflow-kit" / "verify.sh",
    ]
    for path in required:
        if not path.is_file() or path.stat().st_size == 0:
            errors.append(f"missing or empty asset: {path}")
    if not workflow.is_file() or workflow.stat().st_size == 0:
        errors.append(f"missing or empty workflow: {workflow}")

    body_path = skill_root / "tools" / "workflow-kit" / "body.ts"
    body = body_path.read_text(encoding="utf-8") if body_path.exists() else ""
    if not body.startswith("/* zcode-workflow"):
        errors.append("body.ts missing zcode-workflow frontmatter")
    if "// === BODY START ===" not in body:
        errors.append("body.ts missing BODY START marker")
    if re.search(r"^\s*(import|export)\s+", body, flags=re.MULTILINE):
        errors.append("body.ts contains top-level import/export")
    for needle in (
        "skillRoot",
        "references/agents-md.md",
        "references/personas/e3-t4-security-auditor.md",
        "ask<AuditReport>",
        'phase("初始化审计标识与触发守卫")',
        'phase("建立审计前只读基线")',
        'phase("校验 HEAD、不可信输入与幂等状态")',
        'phase("校验审计报告与只读零写入")',
        'phase("发布审计结论并交接 WF-E2")',
    ):
        if needle not in body:
            errors.append(f"body.ts missing contract: {needle}")
    if ".zcode/agents/" in body:
        errors.append("body.ts must not load personas from hidden .zcode/agents")
    if body.index("buildSnapshotArgs") > body.index("buildPrepareArgs"):
        errors.append("snapshot baseline must precede prepare")

    persona_path = skill_root / "references" / "personas" / "e3-t4-security-auditor.md"
    persona = persona_path.read_text(encoding="utf-8") if persona_path.exists() else ""
    if "injectAgentsMd: false" not in persona:
        errors.append("persona must set injectAgentsMd: false")
    if len(persona.split("---", 2)) < 3 or not persona.split("---", 2)[2].strip():
        errors.append("persona frontmatter/body invalid")

    schema_path = skill_root / "schemas" / "t4-audit-report.schema.json"
    if schema_path.exists():
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        evidence = schema.get("$defs", {}).get("check", {}).get("properties", {}).get("evidence", {})
        if "minItems" in evidence:
            errors.append("evidence schema must allow evidence: []")

    for script in (skill_root / "scripts").glob("*.py"):
        text = script.read_text(encoding="utf-8")
        if re.search(r"^\s*(?:from|import)\s+jsonschema\b", text, flags=re.MULTILINE):
            errors.append(f"third-party jsonschema import forbidden: {script.name}")
        if script.name != "audit_workflow_design.py" and "shell=True" in text:
            errors.append(f"shell=True forbidden: {script.name}")

    if workflow.exists():
        text = workflow.read_text(encoding="utf-8")
        if re.search(r"^\s*(import|export)\s+", text, flags=re.MULTILINE):
            errors.append("generated workflow contains top-level import/export")
        if len(re.findall(r"primary\s*:\s*true", text)) != 1:
            errors.append("generated workflow must contain exactly one primary artifact")
        if "event=APPROVE" in text or "pr.approve" in text or "pr.merge" in text:
            errors.append("generated workflow must not approve or merge")

    builder = skill_root / "tools" / "workflow-kit" / "build.py"
    proc = subprocess.run(
        [sys.executable, "-B", str(builder), "--check", "--output", str(workflow)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        errors.append(f"build drift check failed: {proc.stdout.strip()} {proc.stderr.strip()}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit WF-E3 package layout and workflow contracts.")
    parser.add_argument("--skill-root", type=Path, default=PACKAGE_ROOT)
    parser.add_argument("--workflow", type=Path, default=DEFAULT_WORKFLOW)
    args = parser.parse_args()
    errors = audit(args.skill_root.resolve(), args.workflow.resolve())
    if errors:
        print(json.dumps({"ok": False, "errors": errors}, ensure_ascii=False, indent=2))
        return 1
    print("WF-E3 STATIC AUDIT PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
