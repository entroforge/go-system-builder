#!/usr/bin/env python3
"""Unit tests for scripts/audit_workflow_design.py (verifies R1 ~ R5 catch injected design defects).

The fixture is parameterised over the two supported layouts:

    installed layout (target project)        source layout (this repository)
    <repo>/.agents/skills/admin-spec/        <repo>/skills/admin-spec/
        SKILL.md                                  SKILL.md
        references/blueprint/**                  references/personas/*.md
        references/personas/*.md                 schemas/*.json
        schemas/*.json                           scripts/*.py
        scripts/*.py                             tools/workflow-kit/**
        tools/workflow-kit/**                 <repo>/blueprint/**   (blueprint outside the skill)
    <repo>/.zcode/workflows/<name>.dwf.ts   <repo>/workflows/<name>.dwf.ts
"""

from __future__ import annotations

import contextlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from audit_workflow_design import (
    _repo_root_for,
    _resolve_blueprint_root,
    _resolve_workflow,
    check_r1_domain_purity,
    check_r2_runtime_contract,
    check_r3_persona_integrity,
    check_r4_gate_and_schema_integrity,
    check_r5_blueprint_sync,
    run_all_audits,
)


LAYOUT_INSTALLED = "installed"
LAYOUT_SOURCE = "source"
LAYOUTS = (LAYOUT_INSTALLED, LAYOUT_SOURCE)

BLUEPRINT_DIR_NAME = "03-动态工作流架构：ZCode 编排蓝图与落地计划"
BLUEPRINT_00_NAME = "00-总纲与决策路由：如何诊断业务形态并选择设计范式.md"
BLUEPRINT_03A_NAME = "03A-ZCode 动态工作流总体架构与阶段编排规范.md"
BLUEPRINT_03C_NAME = "03C-工作流设计静态验证与架构审查机制.md"

WORKFLOW_NAME = "admin-module-design.dwf.ts"

# Records argv so the test can assert the build drift check targets the audited workflow.
FAKE_BUILD_PY = (
    "#!/usr/bin/env python3\n"
    "import sys\n"
    "from pathlib import Path\n"
    "\n"
    "Path(__file__).with_name('build_args.txt').write_text('\\n'.join(sys.argv[1:]), encoding='utf-8')\n"
    "sys.exit(0)\n"
)

WORKFLOW_SOURCE = (
    "/* zcode-workflow\n"
    "description: sample\n"
    "whenToUse: test\n"
    "args:\n"
    "  moduleId:\n"
    "    type: string\n"
    "*/\n"
    'phase("Stage 0: 定界");\n'
    'const p = await loadPersona("scope-router");\n'
    'const r = await world.run("python3", buildGateArgs("0", "modules/x"));\n'
    'const s = "${ZCODE_SKILL_DIR}/schemas/00-scope.schema.json";\n'
    'report({ ok: true });\n'
    'await artifact.file("spec", "modules/x/SPEC.md", { title: "Spec", primary: true });\n'
    "return { ok: true };\n"
)

PERSONA_SOURCE = (
    "---\n"
    "name: scope-router\n"
    "description: Stage 0 scoping persona used by the audit fixture.\n"
    "---\n"
    "\n"
    "# Mission\n"
    "Read `${ZCODE_SKILL_DIR}/references/blueprint/" + BLUEPRINT_00_NAME + "`\n"
    "and `${ZCODE_SKILL_DIR}/schemas/00-scope.schema.json`, then run\n"
    "`python3 ${ZCODE_SKILL_DIR}/scripts/validate_gates.py --gate 0 --dir modules/<module-id>`.\n"
)

VALIDATOR_SOURCE = (
    'parser.add_argument("--gate", choices=["0", "1A", "1B", "1C", "3", "4", '
    '"manifest", "dcr", "readiness", "task-dag", "spec", "assets", "all"])\n'
)

BLUEPRINT_03A_SOURCE = (
    "# 03A\n"
    "```mermaid\n"
    "flowchart TD\n"
    "  S0[Stage 0: 定界]\n"
    "```\n"
    "\n"
    "| phase 字面量 | 触发条件 | 职责 |\n"
    "| :--- | :--- | :--- |\n"
    "| `Stage 0: 定界` | B/C 全量 | 定界、路由与 Gate 0 |\n"
)

# 03C documents the forbidden patterns verbatim -> must never be scanned by R1.
BLUEPRINT_03C_SOURCE = (
    "# 03C\n"
    "废弃概念 `REQ` / `reqId` 与人工确认 / `Escalation` / `waiting_human` 属于被拦截对象。\n"
)


def _layout_paths(repo_root: Path, layout: str) -> tuple[Path, Path, Path]:
    """Return (skill_root, blueprint_root, workflow_path) for the requested layout."""
    if layout == LAYOUT_SOURCE:
        skill_root = repo_root / "skills" / "admin-spec"
        blueprint_root = repo_root / "blueprint"
        workflow_path = repo_root / "workflows" / WORKFLOW_NAME
    elif layout == LAYOUT_INSTALLED:
        skill_root = repo_root / ".agents" / "skills" / "admin-spec"
        blueprint_root = skill_root / "references" / "blueprint"
        workflow_path = repo_root / ".zcode" / "workflows" / WORKFLOW_NAME
    else:  # pragma: no cover - guarded by the test matrix
        raise ValueError(f"unknown layout: {layout}")
    return skill_root, blueprint_root, workflow_path


def _create_minimal_valid_repo(repo_root: Path, layout: str = LAYOUT_INSTALLED) -> Path:
    """Create a valid skill + workflow fixture in the requested layout; returns the skill root."""
    skill_root, blueprint_root, workflow_path = _layout_paths(repo_root, layout)
    blueprint_03 = blueprint_root / BLUEPRINT_DIR_NAME

    (skill_root / "references" / "personas").mkdir(parents=True)
    blueprint_03.mkdir(parents=True)
    (skill_root / "schemas").mkdir(parents=True)
    (skill_root / "scripts").mkdir(parents=True)
    (skill_root / "tools" / "workflow-kit").mkdir(parents=True)
    workflow_path.parent.mkdir(parents=True)

    (skill_root / "SKILL.md").write_text(
        "# admin-spec\n\nSkill package entry point.\n", encoding="utf-8"
    )
    (blueprint_root / BLUEPRINT_00_NAME).write_text("# 00 总纲\n", encoding="utf-8")
    (blueprint_03 / BLUEPRINT_03A_NAME).write_text(BLUEPRINT_03A_SOURCE, encoding="utf-8")
    (blueprint_03 / BLUEPRINT_03C_NAME).write_text(BLUEPRINT_03C_SOURCE, encoding="utf-8")
    (skill_root / "schemas" / "00-scope.schema.json").write_text(
        json.dumps({"type": "object"}), encoding="utf-8"
    )
    (skill_root / "scripts" / "validate_gates.py").write_text(VALIDATOR_SOURCE, encoding="utf-8")
    (skill_root / "references" / "personas" / "scope-router.md").write_text(
        PERSONA_SOURCE, encoding="utf-8"
    )
    workflow_path.write_text(WORKFLOW_SOURCE, encoding="utf-8")
    return skill_root


def _workflow_path(repo_root: Path, layout: str = LAYOUT_INSTALLED) -> Path:
    return _layout_paths(repo_root, layout)[2]


@contextlib.contextmanager
def _fixture(layout: str):
    """Temp repo with the requested layout; yields (repo_root, skill_root)."""
    with tempfile.TemporaryDirectory() as tmp:
        repo_root = Path(tmp)
        skill_root = _create_minimal_valid_repo(repo_root, layout)
        yield repo_root, skill_root


class WorkflowDesignAuditTests(unittest.TestCase):
    # ------------------------------------------------------------------ #
    # Layout resolution
    # ------------------------------------------------------------------ #

    def test_repo_root_for_is_layout_aware(self) -> None:
        with _fixture(LAYOUT_INSTALLED) as (repo_root, skill_root):
            self.assertEqual(_repo_root_for(skill_root), repo_root.resolve())
        with _fixture(LAYOUT_SOURCE) as (repo_root, skill_root):
            self.assertEqual(_repo_root_for(skill_root), repo_root.resolve())

    def test_workflow_defaults_to_repo_root_fallback(self) -> None:
        """No --workflow given: <skill-root>/.zcode/workflows is absent -> repo-root copy wins."""
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root):
                self.assertFalse((skill_root / ".zcode" / "workflows").exists())
                # The fallback workflow is the one that gets audited (no missing-file errors).
                self.assertEqual(check_r2_runtime_contract(skill_root, run_build_check=False), [])
                self.assertEqual(check_r5_blueprint_sync(skill_root), [])

    def test_source_layout_resolves_repo_workflows_directory(self) -> None:
        """Source layout: <repo>/workflows wins over <repo>/.zcode/workflows."""
        with _fixture(LAYOUT_SOURCE) as (repo_root, skill_root):
            expected = (repo_root / "workflows" / WORKFLOW_NAME).resolve()
            self.assertEqual(_resolve_workflow(skill_root), expected)
            # A decoy installed-layout copy must not win.
            decoy = repo_root / ".zcode" / "workflows" / WORKFLOW_NAME
            decoy.parent.mkdir(parents=True)
            decoy.write_text("import x from 'y';\n", encoding="utf-8")
            self.assertEqual(_resolve_workflow(skill_root), expected)
            self.assertEqual(check_r2_runtime_contract(skill_root, run_build_check=False), [])

    def test_installed_layout_resolves_repo_zcode_workflows(self) -> None:
        with _fixture(LAYOUT_INSTALLED) as (repo_root, skill_root):
            expected = (repo_root / ".zcode" / "workflows" / WORKFLOW_NAME).resolve()
            self.assertEqual(_resolve_workflow(skill_root), expected)

    def test_blueprint_root_defaults_to_skill_then_repo(self) -> None:
        with _fixture(LAYOUT_INSTALLED) as (repo_root, skill_root):
            self.assertEqual(
                _resolve_blueprint_root(skill_root),
                (skill_root / "references" / "blueprint").resolve(),
            )
        with _fixture(LAYOUT_SOURCE) as (repo_root, skill_root):
            self.assertEqual(
                _resolve_blueprint_root(skill_root), (repo_root / "blueprint").resolve()
            )

    def test_explicit_blueprint_argument_wins(self) -> None:
        with _fixture(LAYOUT_SOURCE) as (repo_root, skill_root):
            alt_blueprint = repo_root / "alt-blueprint"
            alt_03 = alt_blueprint / BLUEPRINT_DIR_NAME
            alt_03.mkdir(parents=True)
            (alt_03 / BLUEPRINT_03A_NAME).write_text(BLUEPRINT_03A_SOURCE, encoding="utf-8")
            (alt_blueprint / BLUEPRINT_00_NAME).write_text("# 00 总纲\n", encoding="utf-8")
            self.assertEqual(
                _resolve_blueprint_root(skill_root, alt_blueprint), alt_blueprint.resolve()
            )
            self.assertEqual(
                run_all_audits(
                    skill_root, run_build_check=False, blueprint=alt_blueprint
                ),
                [],
            )

    # ------------------------------------------------------------------ #
    # R1 — domain purity
    # ------------------------------------------------------------------ #

    def test_r1_catches_req_and_human_gate_in_skill_package(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root):
                persona = skill_root / "references" / "personas" / "scope-router.md"
                persona.write_text(
                    persona.read_text(encoding="utf-8")
                    + '\n// reqId = "REQ-1"; escalate; waiting_human\n',
                    encoding="utf-8",
                )
                errs = check_r1_domain_purity(skill_root)
                self.assertTrue(any("R1 概念纯洁性" in e for e in errs))
                self.assertTrue(any("R1 全自动禁令" in e for e in errs))

    def test_r1_scans_blueprint_03_and_schemas_and_kit(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root):
                blueprint_root = _layout_paths(repo_root, layout)[1]
                blueprint_03a = blueprint_root / BLUEPRINT_DIR_NAME / BLUEPRINT_03A_NAME
                blueprint_03a.write_text(
                    blueprint_03a.read_text(encoding="utf-8") + "\nreq_id: REQ-9\n",
                    encoding="utf-8",
                )
                self.assertTrue(any("03A" in e for e in check_r1_domain_purity(skill_root)))

    def test_r1_excludes_auditor_testset_and_blueprint_03c(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root):
                scripts_dir = skill_root / "scripts"
                real_scripts = Path(__file__).resolve().parent
                for name in ("audit_workflow_design.py", "test_workflow_audit.py"):
                    shutil.copyfile(real_scripts / name, scripts_dir / name)
                # 03C keeps its forbidden-pattern documentation -> still no R1 hit.
                self.assertEqual(check_r1_domain_purity(skill_root), [])

    def test_r1_ignores_target_project_documents(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root):
                (repo_root / "AGENTS.md").write_text(
                    "# Target project\nreqId: REQ-1 escalate waiting_human\n", encoding="utf-8"
                )
                (repo_root / "README.md").write_text(
                    "# Readme\nREQ residue escalate\n", encoding="utf-8"
                )
                self.assertEqual(check_r1_domain_purity(skill_root), [])

    # ------------------------------------------------------------------ #
    # R2 — runtime contract
    # ------------------------------------------------------------------ #

    def test_r2_catches_bad_runtime_syntax(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root):
                workflow = _workflow_path(repo_root, layout)
                workflow.write_text(
                    'import x from "y";\nawait report({ ok: true });\nawait artifact.file("a", "b");\n',
                    encoding="utf-8",
                )
                errs = check_r2_runtime_contract(skill_root, workflow=workflow, run_build_check=False)
                self.assertTrue(any("Frontmatter" in e for e in errs))
                self.assertTrue(any("import/export" in e for e in errs))
                self.assertTrue(any("await report" in e for e in errs))
                self.assertTrue(any("三参数" in e for e in errs))

    def test_r2_missing_workflow_is_an_error(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root):
                _workflow_path(repo_root, layout).unlink()
                errs = check_r2_runtime_contract(skill_root, run_build_check=False)
                self.assertTrue(any("未找到工作流文件" in e for e in errs))

    def test_r2_missing_builder_is_an_error(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root):
                errs = check_r2_runtime_contract(skill_root, run_build_check=True)
                self.assertTrue(any("缺少 tools/workflow-kit/build.py" in e for e in errs))

    def test_r2_build_check_passes_workflow_as_output(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root):
                workflow = _workflow_path(repo_root, layout)
                builder = skill_root / "tools" / "workflow-kit" / "build.py"
                builder.write_text(FAKE_BUILD_PY, encoding="utf-8")
                errs = check_r2_runtime_contract(skill_root, workflow=workflow, run_build_check=True)
                self.assertEqual(errs, [])
                recorded = (builder.parent / "build_args.txt").read_text(encoding="utf-8").splitlines()
                self.assertIn("--check", recorded)
                self.assertIn("--output", recorded)
                self.assertIn(str(workflow.resolve()), recorded)

    # ------------------------------------------------------------------ #
    # R3 — persona integrity
    # ------------------------------------------------------------------ #

    def test_r3_catches_missing_and_orphan_personas(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root):
                personas = skill_root / "references" / "personas"
                (personas / "orphan-agent.md").write_text(
                    "---\nname: orphan\ndescription: x\n---\nbody\n", encoding="utf-8"
                )
                workflow = _workflow_path(repo_root, layout)
                workflow.write_text(
                    workflow.read_text(encoding="utf-8") + '\nawait loadPersona("ghost-role");\n',
                    encoding="utf-8",
                )
                errs = check_r3_persona_integrity(skill_root, workflow=workflow)
                self.assertTrue(any("ghost-role" in e for e in errs))
                self.assertTrue(any("orphan-agent" in e for e in errs))

    def test_r3_catches_broken_persona_reference(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root):
                persona = skill_root / "references" / "personas" / "scope-router.md"
                persona.write_text(
                    persona.read_text(encoding="utf-8")
                    + "\nRead `${ZCODE_SKILL_DIR}/references/blueprint/missing.md`.\n",
                    encoding="utf-8",
                )
                errs = check_r3_persona_integrity(skill_root, workflow=_workflow_path(repo_root, layout))
                self.assertTrue(any("blueprint/missing.md" in error for error in errs))

    # ------------------------------------------------------------------ #
    # R4 — gate & schema referential integrity
    # ------------------------------------------------------------------ #

    def test_r4_catches_unknown_gate_and_missing_schema(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root):
                workflow = _workflow_path(repo_root, layout)
                workflow.write_text(
                    workflow.read_text(encoding="utf-8")
                    + '\nbuildGateArgs("99", "m");\nconst z = "${ZCODE_SKILL_DIR}/schemas/missing.schema.json";\n',
                    encoding="utf-8",
                )
                errs = check_r4_gate_and_schema_integrity(skill_root, workflow=workflow)
                self.assertTrue(any("99" in e for e in errs))
                self.assertTrue(any("missing.schema.json" in e for e in errs))

    def test_r4_derives_gate_choices_from_validator(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root):
                validator = skill_root / "scripts" / "validate_gates.py"
                validator.write_text(
                    'parser.add_argument("--gate", choices=["0", "new-gate"])\n', encoding="utf-8"
                )
                workflow = _workflow_path(repo_root, layout)
                workflow.write_text(
                    workflow.read_text(encoding="utf-8") + '\nbuildGateArgs("new-gate", "m");\n',
                    encoding="utf-8",
                )
                self.assertEqual(check_r4_gate_and_schema_integrity(skill_root, workflow=workflow), [])

    def test_r4_flags_legacy_top_level_asset_paths(self) -> None:
        """blueprint/ & tools/ are no longer valid skill-relative asset roots."""
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root):
                workflow = _workflow_path(repo_root, layout)
                workflow.write_text(
                    workflow.read_text(encoding="utf-8")
                    + f'\nconst b = "blueprint/{BLUEPRINT_00_NAME}";\nconst t = "../tools/asset_board.py";\n',
                    encoding="utf-8",
                )
                errs = check_r4_gate_and_schema_integrity(skill_root, workflow=workflow)
                self.assertTrue(any("blueprint/" in e for e in errs))
                self.assertTrue(any("asset_board.py" in e for e in errs))

    def test_r4_accepts_placeholder_and_plain_relative_references(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root):
                workflow = _workflow_path(repo_root, layout)
                workflow.write_text(
                    workflow.read_text(encoding="utf-8")
                    + '\nconst a = "references/personas/scope-router.md";\n'
                    + '\nconst b = "scripts/validate_gates.py";\n'
                    + '\nconst c = "tools/workflow-kit/admin-route-core.ts";\n',
                    encoding="utf-8",
                )
                (skill_root / "tools" / "workflow-kit" / "admin-route-core.ts").write_text(
                    "export const x = 1;\n", encoding="utf-8"
                )
                self.assertEqual(check_r4_gate_and_schema_integrity(skill_root, workflow=workflow), [])

    def test_r4_reports_invalid_schema_json(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root):
                (skill_root / "schemas" / "broken.schema.json").write_text("{not json", encoding="utf-8")
                errs = check_r4_gate_and_schema_integrity(
                    skill_root, workflow=_workflow_path(repo_root, layout)
                )
                self.assertTrue(any("R4 Schema 合法性" in e for e in errs))

    def test_r4_accepts_runtime_composed_asset_paths(self) -> None:
        """`references/personas/${role}.md` is resolved at runtime: only its folder is checked."""
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root):
                workflow = _workflow_path(repo_root, layout)
                workflow.write_text(
                    workflow.read_text(encoding="utf-8")
                    + '\nconst p = files.read(skillPath(`references/personas/${role}.md`));\n'
                    + '\nconst s = "${ZCODE_SKILL_DIR}/schemas/${name}.schema.json";\n',
                    encoding="utf-8",
                )
                self.assertEqual(check_r4_gate_and_schema_integrity(skill_root, workflow=workflow), [])

    def test_r4_flags_missing_folder_of_runtime_composed_path(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root):
                workflow = _workflow_path(repo_root, layout)
                workflow.write_text(
                    workflow.read_text(encoding="utf-8")
                    + '\nconst p = files.read(skillPath(`references/roles/${role}.md`));\n',
                    encoding="utf-8",
                )
                errs = check_r4_gate_and_schema_integrity(skill_root, workflow=workflow)
                self.assertTrue(any("不存在的目录" in e for e in errs))

    # ------------------------------------------------------------------ #
    # R5 — blueprint topology sync
    # ------------------------------------------------------------------ #

    def test_r5_uses_exact_phase_registry(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root):
                workflow = _workflow_path(repo_root, layout)
                workflow.write_text(
                    workflow.read_text(encoding="utf-8") + '\nphase("Stage 0: 另一个阶段");\n',
                    encoding="utf-8",
                )
                errs = check_r5_blueprint_sync(skill_root, workflow=workflow)
                self.assertTrue(any("Stage 0: 另一个阶段" in error for error in errs))

    def test_r5_catches_blueprint_phase_drift(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root):
                workflow = _workflow_path(repo_root, layout)
                workflow.write_text(
                    workflow.read_text(encoding="utf-8") + '\nphase("Stage 9: Undocumented");\n',
                    encoding="utf-8",
                )
                errs = check_r5_blueprint_sync(skill_root, workflow=workflow)
                self.assertTrue(any("Stage 9" in e for e in errs))

    def test_r5_requires_blueprint_03a_document(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root):
                blueprint_root = _layout_paths(repo_root, layout)[1]
                (blueprint_root / BLUEPRINT_DIR_NAME / BLUEPRINT_03A_NAME).unlink()
                errs = check_r5_blueprint_sync(skill_root, workflow=_workflow_path(repo_root, layout))
                self.assertTrue(any("03A" in e for e in errs))
                if layout == LAYOUT_INSTALLED:
                    self.assertTrue(any("references/blueprint" in e for e in errs))

    # ------------------------------------------------------------------ #
    # Blueprint relocated outside the skill package
    # ------------------------------------------------------------------ #

    def test_source_layout_passes_full_audit(self) -> None:
        """Blueprint lives outside the skill package: every rule must still be satisfied."""
        with _fixture(LAYOUT_SOURCE) as (repo_root, skill_root):
            self.assertFalse((skill_root / "references" / "blueprint").exists())
            self.assertEqual(run_all_audits(skill_root, run_build_check=False), [])

    def test_r1_scans_blueprint_outside_skill_package(self) -> None:
        with _fixture(LAYOUT_SOURCE) as (repo_root, skill_root):
            blueprint_root = repo_root / "blueprint"
            blueprint_03a = blueprint_root / BLUEPRINT_DIR_NAME / BLUEPRINT_03A_NAME
            blueprint_03a.write_text(
                blueprint_03a.read_text(encoding="utf-8") + "\nreq_id: REQ-9\n", encoding="utf-8"
            )
            errs = check_r1_domain_purity(skill_root)
            self.assertTrue(any("R1 概念纯洁性" in e for e in errs))
            self.assertTrue(any("03A" in e for e in errs))

    def test_r3_r4_blueprint_references_fall_back_to_real_blueprint_root(self) -> None:
        with _fixture(LAYOUT_SOURCE) as (repo_root, skill_root):
            workflow = _workflow_path(repo_root, LAYOUT_SOURCE)
            # A reference to a blueprint file that only exists in <repo>/blueprint.
            workflow.write_text(
                workflow.read_text(encoding="utf-8")
                + '\nconst b = "${ZCODE_SKILL_DIR}/references/blueprint/'
                + BLUEPRINT_00_NAME
                + '";\n',
                encoding="utf-8",
            )
            self.assertEqual(check_r3_persona_integrity(skill_root, workflow=workflow), [])
            self.assertEqual(check_r4_gate_and_schema_integrity(skill_root, workflow=workflow), [])

    def test_r3_r4_still_report_missing_blueprint_files(self) -> None:
        with _fixture(LAYOUT_SOURCE) as (repo_root, skill_root):
            persona = skill_root / "references" / "personas" / "scope-router.md"
            persona.write_text(
                persona.read_text(encoding="utf-8")
                + "\nRead `${ZCODE_SKILL_DIR}/references/blueprint/missing.md`.\n",
                encoding="utf-8",
            )
            errs = check_r3_persona_integrity(skill_root, workflow=_workflow_path(repo_root, LAYOUT_SOURCE))
            self.assertTrue(any("blueprint/missing.md" in e for e in errs))

    def test_r5_finds_03a_in_blueprint_outside_skill_package(self) -> None:
        with _fixture(LAYOUT_SOURCE) as (repo_root, skill_root):
            self.assertEqual(
                check_r5_blueprint_sync(skill_root, workflow=_workflow_path(repo_root, LAYOUT_SOURCE)),
                [],
            )

    # ------------------------------------------------------------------ #
    # Whole-audit happy path
    # ------------------------------------------------------------------ #

    def test_valid_minimal_repo_passes(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root):
                self.assertEqual(run_all_audits(skill_root, run_build_check=False), [])


class WorkflowContractTests(unittest.TestCase):
    def test_class_a_registers_asset_before_readiness(self) -> None:
        body = Path(__file__).resolve().parents[1] / "tools" / "workflow-kit" / "admin-module-design.body.ts"
        source = body.read_text(encoding="utf-8")
        class_a = source.split('if (changeClass === "A") {', 1)[1].split("// 分支 2", 1)[0]
        register_at = class_a.index("await registerAsset")
        readiness_phase_at = class_a.index('phase("Class A: 两阶段 Readiness 签发")')
        readiness_gate_at = class_a.index('gateArgs("readiness"')
        self.assertLess(register_at, readiness_phase_at)
        self.assertLess(register_at, readiness_gate_at)

    def test_max_rework_rounds_uses_string_arg(self) -> None:
        body = Path(__file__).resolve().parents[1] / "tools" / "workflow-kit" / "admin-module-design.body.ts"
        source = body.read_text(encoding="utf-8")
        self.assertIn("maxReworkRounds:\n    type: string", source)

    def test_workflow_loads_skill_rules_not_project_agents_md(self) -> None:
        body = Path(__file__).resolve().parents[1] / "tools" / "workflow-kit" / "admin-module-design.body.ts"
        source = body.read_text(encoding="utf-8")
        self.assertIn('files.read(skillPath("references/agents-md.md"))', source)
        self.assertNotIn('files.read("AGENTS.md")', source)
        self.assertNotIn('files.read("./AGENTS.md")', source)

    def test_personas_do_not_inject_project_agents_md(self) -> None:
        personas_dir = Path(__file__).resolve().parents[1] / "references" / "personas"
        for persona in sorted(personas_dir.glob("*.md")):
            with self.subTest(persona=persona.name):
                source = persona.read_text(encoding="utf-8")
                self.assertIn("injectAgentsMd: false", source)
                self.assertNotIn("injectAgentsMd: true", source)

    def test_resource_repo_does_not_ship_agents_md(self) -> None:
        skill_root = Path(__file__).resolve().parents[1]
        if skill_root.parent.name == "skills" and skill_root.parents[1].name not in {".agents", ".zcode"}:
            repo_root = skill_root.parents[1]
            self.assertFalse((repo_root / "AGENTS.md").exists())


if __name__ == "__main__":
    unittest.main()
