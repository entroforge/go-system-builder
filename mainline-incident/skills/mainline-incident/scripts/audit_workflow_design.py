#!/usr/bin/env python3
"""Static design audit for the installable WF-E4 resource package."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any


EXPECTED_PHASES = [
    "校验 CI-2 事件并申请隔离槽位",
    "稳定复现并采集变更窗口",
    "定位肇事提交并识别 DDL 风险",
    "生成并应用 Revert 计划",
    "完成 Revert 合并后的缺陷闭环",
    "释放槽位并生成可审计报告",
]


def audit(module_root: Path) -> dict[str, Any]:
    findings: list[dict[str, str]] = []
    skill_root = module_root / "skills" / "mainline-incident"
    workflow = module_root / "workflows" / "mainline-incident.dwf.ts"
    body = skill_root / "tools" / "workflow-kit" / "body.ts"
    core = skill_root / "tools" / "workflow-kit" / "core.ts"
    build = skill_root / "tools" / "workflow-kit" / "build.py"

    def add(code: str, message: str) -> None:
        findings.append({"code": code, "message": message})

    if not workflow.exists():
        add("R1_WORKFLOW_MISSING", "可见 workflows/mainline-incident.dwf.ts 不存在")
    else:
        text = workflow.read_text(encoding="utf-8")
        if re.search(r"^(import|export)\s+", text, re.MULTILINE):
            add("R1_IMPORT_EXPORT", "生成物包含顶层 import/export")
        if "AUTO-GENERATED" not in text:
            add("R1_GENERATED_HEADER", "生成物缺少 AUTO-GENERATED 头")

    if not body.exists() or not core.exists() or not build.exists():
        add("R2_SOURCE_MISSING", "core/body/build 源文件不完整")
    else:
        body_text = body.read_text(encoding="utf-8")
        if "// === BODY START ===" not in body_text:
            add("R2_BODY_MARKER", "body 缺少 BODY START 标记")
        if re.search(r"^(import|export)\s+", body_text, re.MULTILINE):
            add("R2_BODY_IMPORT_EXPORT", "body 包含顶层 import/export")
        if ".zcode/agents" in body_text:
            add("R3_HIDDEN_PERSONA", "body 仍引用隐藏 .zcode/agents")
        if '"scripts/' in body_text or '"schemas/' in body_text:
            add("R6_HARDCODED_ROOT", "body 仍硬编码根目录 scripts/schemas")
        if "skillRoot" not in body_text or "projectRoot" not in body_text:
            add("R6_PATH_PARAMS", "body 缺少 skillRoot/projectRoot 全链路参数")
        for phase in EXPECTED_PHASES:
            if f'phase("{phase}")' not in body_text:
                add("R4_PHASE_MISSING", f"缺少阶段：{phase}")
        if "default: false" not in body_text.split("applyApproved:", 1)[-1][:400]:
            add("R7_DEFAULT_UNSAFE", "applyApproved 默认值不是 false")
        if "require_approval" not in (skill_root / "scripts" / "mainline_incident_adapter.py").read_text(encoding="utf-8"):
            add("R7_APPROVAL_GUARD", "适配器缺少审批台账校验")
        if "wait_human" not in body_text:
            add("R7_HUMAN_GATE", "body 缺少 wait_human 路由")
        if "releaseError" not in body_text:
            add("R7_RELEASE_SALVAGE", "body 缺少释放失败 salvage")
        if "culpritFinder.ask<CulpritReport>" not in body_text or "responder.ask<string>" not in body_text:
            add("R7_TYPED_ASKS", "两个 Agent ask 缺少类型参数")

    for persona in ["e4-culprit-finder.md", "e4-mainline-responder.md"]:
        path = skill_root / "references" / "personas" / persona
        if not path.exists() or len(path.read_text(encoding="utf-8").strip()) < 20:
            add("R3_PERSONA_MISSING", f"Persona 缺失或正文过短：{persona}")

    for required in [
        skill_root / "SKILL.md",
        skill_root / "references" / "agents-md.md",
        skill_root / "scripts" / "install.py",
        skill_root / "schemas" / "ci2-mainline-incident.schema.json",
        skill_root / "tools" / "workflow-kit" / "verify.sh",
    ]:
        if not required.exists():
            add("R8_PACKAGE_FILE_MISSING", f"包内文件缺失：{required.relative_to(module_root)}")

    result = subprocess.run(
        [sys.executable, str(build), "--check", "--output", str(workflow)],
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        add("R1_DRIFT", f"build --check 失败：{result.stdout.strip()} {result.stderr.strip()}")

    return {"ok": not findings, "findings": findings, "workflow": str(workflow)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit WF-E4 resource package design.")
    parser.add_argument("--module-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    result = audit(args.module_root.resolve())
    rendered = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
