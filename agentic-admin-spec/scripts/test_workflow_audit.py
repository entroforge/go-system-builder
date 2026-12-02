#!/usr/bin/env python3
"""Unit tests for scripts/audit_workflow_design.py (verifies R1 ~ R5 catch injected design defects)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from audit_workflow_design import (
    check_r1_domain_purity,
    check_r2_runtime_contract,
    check_r3_persona_integrity,
    check_r4_gate_and_schema_integrity,
    check_r5_blueprint_sync,
    run_all_audits,
)


def _create_minimal_valid_repo(root: Path) -> None:
    (root / ".zcode" / "workflows").mkdir(parents=True)
    (root / ".zcode" / "agents").mkdir(parents=True)
    (root / "schemas").mkdir(parents=True)
    bp_dir = root / "blueprint" / "03-动态工作流架构：ZCode 编排蓝图与落地计划"
    bp_dir.mkdir(parents=True)

    (root / "schemas" / "00-scope.schema.json").write_text(json.dumps({"type": "object"}), encoding="utf-8")
    (root / "scripts").mkdir(parents=True)
    (root / "scripts" / "validate_gates.py").write_text(
        'parser.add_argument("--gate", choices=["0", "1A", "1B", "1C", "3", "4", "manifest", "dcr", "readiness", "all"])\n',
        encoding="utf-8",
    )
    (root / ".zcode" / "agents" / "scope-router.md").write_text(
        "---\nname: scope-router\ndescription: stage 0\n---\n\n# Mission\nPerform Stage 0 scoping and produce 00-scope.json cleanly.\n",
        encoding="utf-8",
    )
    (bp_dir / "03A-ZCode 动态工作流总体架构与阶段编排规范.md").write_text(
        "# 03A\n```mermaid\nflowchart TD\n  S0[Stage 0: 定界]\n```\n",
        encoding="utf-8",
    )
    (root / ".zcode" / "workflows" / "sample.dwf.ts").write_text(
        '/* zcode-workflow\ndescription: sample\nwhenToUse: test\nargs:\n  moduleId:\n    type: string\n*/\n'
        'phase("Stage 0: 定界");\n'
        'const p = await loadPersona("scope-router");\n'
        'const r = await world.run("python3", buildGateArgs("0", "modules/x"));\n'
        'const s = "schemas/00-scope.schema.json";\n'
        'report({ ok: true });\n'
        'await artifact.file("spec", "modules/x/SPEC.md", { title: "Spec", primary: true });\n'
        'return { ok: true };\n',
        encoding="utf-8",
    )


class WorkflowDesignAuditTests(unittest.TestCase):
    def test_valid_minimal_repo_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_minimal_valid_repo(root)
            self.assertEqual(run_all_audits(root, run_build_check=False), [])

    def test_r1_catches_req_and_human_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_minimal_valid_repo(root)
            wf = root / ".zcode" / "workflows" / "sample.dwf.ts"
            wf.write_text(wf.read_text(encoding="utf-8") + '\n// reqId = "REQ-1"; escalate; waiting_human\n', encoding="utf-8")
            errs = check_r1_domain_purity(root)
            self.assertTrue(any("R1 概念纯洁性" in e for e in errs))
            self.assertTrue(any("R1 全自动禁令" in e for e in errs))

    def test_r2_catches_bad_runtime_syntax(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_minimal_valid_repo(root)
            wf = root / ".zcode" / "workflows" / "sample.dwf.ts"
            wf.write_text(
                'import x from "y";\nawait report({ ok: true });\nawait artifact.file("a", "b");\n',
                encoding="utf-8",
            )
            errs = check_r2_runtime_contract(root, run_build_check=False)
            self.assertTrue(any("Frontmatter" in e for e in errs))
            self.assertTrue(any("import/export" in e for e in errs))
            self.assertTrue(any("await report" in e for e in errs))
            self.assertTrue(any("三参数" in e for e in errs))

    def test_r3_catches_missing_and_orphan_agents(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_minimal_valid_repo(root)
            (root / ".zcode" / "agents" / "orphan-agent.md").write_text("---\nname: orphan\ndescription: x\n---\nbody\n", encoding="utf-8")
            wf = root / ".zcode" / "workflows" / "sample.dwf.ts"
            wf.write_text(wf.read_text(encoding="utf-8") + '\nawait loadPersona("ghost-role");\n', encoding="utf-8")
            errs = check_r3_persona_integrity(root)
            self.assertTrue(any("ghost-role" in e for e in errs))
            self.assertTrue(any("orphan-agent" in e for e in errs))

    def test_r4_catches_unknown_gate_and_missing_schema(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_minimal_valid_repo(root)
            wf = root / ".zcode" / "workflows" / "sample.dwf.ts"
            wf.write_text(
                wf.read_text(encoding="utf-8") + '\nbuildGateArgs("99", "m");\nconst z = "schemas/missing.schema.json";\n',
                encoding="utf-8",
            )
            errs = check_r4_gate_and_schema_integrity(root)
            self.assertTrue(any("99" in e for e in errs))
            self.assertTrue(any("missing.schema.json" in e for e in errs))

    def test_r4_derives_gate_choices_from_validator(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_minimal_valid_repo(root)
            validator = root / "scripts" / "validate_gates.py"
            validator.parent.mkdir(parents=True, exist_ok=True)
            validator.write_text(
                'parser.add_argument("--gate", choices=["0", "new-gate"])\n',
                encoding="utf-8",
            )
            wf = root / ".zcode" / "workflows" / "sample.dwf.ts"
            wf.write_text(
                wf.read_text(encoding="utf-8") + '\nbuildGateArgs("new-gate", "m");\n',
                encoding="utf-8",
            )
            self.assertEqual(check_r4_gate_and_schema_integrity(root), [])

    def test_r3_catches_broken_persona_reference(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_minimal_valid_repo(root)
            persona = root / ".zcode" / "agents" / "scope-router.md"
            persona.write_text(
                persona.read_text(encoding="utf-8") + "\nRead `blueprint/missing.md`.\n",
                encoding="utf-8",
            )
            errs = check_r3_persona_integrity(root)
            self.assertTrue(any("blueprint/missing.md" in error for error in errs))

    def test_r2_missing_builder_is_an_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_minimal_valid_repo(root)
            errs = check_r2_runtime_contract(root, run_build_check=True)
            self.assertTrue(any("缺少 tools/workflow-kit/build.py" in error for error in errs))

    def test_r5_uses_exact_phase_registry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_minimal_valid_repo(root)
            wf = root / ".zcode" / "workflows" / "sample.dwf.ts"
            wf.write_text(
                wf.read_text(encoding="utf-8") + '\nphase("Stage 0: 另一个阶段");\n',
                encoding="utf-8",
            )
            errs = check_r5_blueprint_sync(root)
            self.assertTrue(any("Stage 0: 另一个阶段" in error for error in errs))

    def test_r5_catches_blueprint_phase_drift(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_minimal_valid_repo(root)
            wf = root / ".zcode" / "workflows" / "sample.dwf.ts"
            wf.write_text(wf.read_text(encoding="utf-8") + '\nphase("Stage 9: Undocumented");\n', encoding="utf-8")
            errs = check_r5_blueprint_sync(root)
            self.assertTrue(any("Stage 9" in e for e in errs))


if __name__ == "__main__":
    unittest.main()
