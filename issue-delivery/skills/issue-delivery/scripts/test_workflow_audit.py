#!/usr/bin/env python3
"""Dual-layout regression tests for the WF-E1 builder and design auditor."""

from __future__ import annotations

import contextlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import audit_workflow_design as audit  # noqa: E402


LAYOUT_SOURCE = "source"
LAYOUT_INSTALLED = "installed"
LAYOUTS = (LAYOUT_SOURCE, LAYOUT_INSTALLED)
WORKFLOW_NAME = "issue-delivery.dwf.ts"
BUILD_SCRIPT = SCRIPT_DIR.parent / "tools" / "workflow-kit" / "build.py"

FAKE_BUILD_PY = (
    "#!/usr/bin/env python3\n"
    "import sys\n"
    "from pathlib import Path\n"
    "\n"
    "Path(__file__).with_name('build_args.txt').write_text(\n"
    "    '\\n'.join(sys.argv[1:]), encoding='utf-8'\n"
    ")\n"
    "sys.exit(0)\n"
)

VALID_WORKFLOW_SOURCE = """/* zcode-workflow
description: WF-E1 fixture
whenToUse: static audit tests
args:
  projectRoot:
    type: string
*/
const claimant = claimReceipt;
const expected = expectedClaimant;
const blackboxCap = MAX_BLACKBOX_ROUNDS;
const postInvestigatorCap = MAX_POST_INVESTIGATOR_SAME_ROOT;
const slotScript = "slot_manager.py";
const preserve = "--preserve-worktree";
const smoke = "--smoke";
const readonly = "业务代码、tests/、docs/ 零写入";
const redline = "human_redline";
const slotId = "--slot-id";
const artifactsDir = "--artifacts-dir";
const dcr = dcrArtifactPath;
const worktree = "../.worktrees/CAT-01";
const rootedWorktree = "${projectRoot}/../.worktrees/CAT-01";
const skillArtifacts = "${skillRoot}/.artifacts/CAT-01";
const sharedArtifacts = "${skillsRoot}/.artifacts/CAT-01";
const script = scriptArgs("load_issue.py", ["--issue", "CAT-01"]);
const sharedScript = "${skillsRoot}/issue-delivery/scripts/load_issue.py";
const schema = "${skillRoot}/schemas/issue-envelope.schema.json";
const sharedSchema = "${skillsRoot}/issue-delivery/schemas/issue-envelope.schema.json";
const persona = await loadPersona("builder");
phase("Phase 0: Preflight & Boot");
report({ phase: "Phase 0" });
report({ phase: "Phase 1" });
report({ phase: "Phase 2" });
report({ phase: "Phase 3" });
await artifact.markdown("delivery-summary", "summary", { title: "Summary" });
return { status: "wait_human" };
"""

PERSONA_SOURCE = """---
name: builder
description: WF-E1 fixture builder persona with enough body text for validation.
---

# Builder

Implement only the declared write paths and preserve the authoritative design.
"""

BLUEPRINT_SOURCE = """# WF-E1 blueprint

| Phase 0: Preflight & Boot |
| Phase 1: Build & Static |
| Phase 2: Local Black-Box |
| Phase 3: Circuit Breaker |
| Phase 4: Push PR & Release |
"""

BUILDER_CORE_SOURCE = "export interface Fixture { value: string; }\nexport const fixture = 1;\n"
BUILDER_BODY_SOURCE = """/* zcode-workflow
description: fixture
whenToUse: builder tests
args:
  issue:
    type: string
*/

// === BODY START ===
const fixtureValue = 1;
"""


def _layout_paths(repo_root: Path, layout: str) -> tuple[Path, Path, Path]:
    if layout == LAYOUT_SOURCE:
        skill_root = repo_root / "skills" / "issue-delivery"
        workflow_path = repo_root / "workflows" / WORKFLOW_NAME
    elif layout == LAYOUT_INSTALLED:
        skill_root = repo_root / ".agents" / "skills" / "issue-delivery"
        workflow_path = repo_root / ".zcode" / "workflows" / WORKFLOW_NAME
    else:  # pragma: no cover - guarded by the test matrix
        raise ValueError(f"unknown layout: {layout}")
    blueprint_root = skill_root / "references" / "blueprint"
    return skill_root, blueprint_root, workflow_path


def _write(root: Path, relative: str | Path, content: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _create_fixture(repo_root: Path, layout: str) -> tuple[Path, Path, Path]:
    skill_root, blueprint_root, workflow_path = _layout_paths(repo_root, layout)
    _write(skill_root, "SKILL.md", "# issue-delivery\n\nWF-E1 fixture skill.\n")
    _write(skill_root, "references/personas/builder.md", PERSONA_SOURCE)
    _write(skill_root, "references/blueprint/00-contract.md", BLUEPRINT_SOURCE)
    _write(skill_root, "schemas/issue-envelope.schema.json", json.dumps({"type": "object"}))
    _write(skill_root, "scripts/load_issue.py", "print('fixture')\n")
    _write(repo_root, workflow_path.relative_to(repo_root), VALID_WORKFLOW_SOURCE)
    return skill_root, blueprint_root, workflow_path


@contextlib.contextmanager
def _fixture(layout: str):
    with tempfile.TemporaryDirectory() as tmp:
        repo_root = Path(tmp)
        skill_root, blueprint_root, workflow_path = _create_fixture(repo_root, layout)
        yield repo_root, skill_root, blueprint_root, workflow_path


def _create_builder_fixture(repo_root: Path, layout: str) -> tuple[Path, Path]:
    skill_root, _, _ = _layout_paths(repo_root, layout)
    kit_dir = skill_root / "tools" / "workflow-kit"
    kit_dir.mkdir(parents=True)
    shutil.copyfile(BUILD_SCRIPT, kit_dir / "build.py")
    (kit_dir / "issue-delivery-core.ts").write_text(BUILDER_CORE_SOURCE, encoding="utf-8")
    (kit_dir / "issue-delivery.body.ts").write_text(BUILDER_BODY_SOURCE, encoding="utf-8")
    _, _, workflow_path = _layout_paths(repo_root, layout)
    return skill_root, workflow_path


class WorkflowLayoutAuditTests(unittest.TestCase):
    def test_layout_resolution_uses_only_the_canonical_workflow(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root, blueprint_root, workflow_path):
                self.assertEqual(audit._repo_root_for(skill_root), repo_root.resolve())
                self.assertEqual(audit._resolve_workflow(skill_root), workflow_path.resolve())
                self.assertEqual(audit._resolve_blueprint_root(skill_root), blueprint_root.resolve())

                alternate = (
                    repo_root / ".zcode" / "workflows" / WORKFLOW_NAME
                    if layout == LAYOUT_SOURCE
                    else repo_root / "workflows" / WORKFLOW_NAME
                )
                _write(repo_root, alternate.relative_to(repo_root), "import decoy from 'other';\n")
                self.assertEqual(audit._resolve_workflow(skill_root), workflow_path.resolve())
                self.assertEqual(audit.check_r2_runtime_contract(skill_root, run_build_check=False), [])

    def test_valid_fixture_passes_all_rules_in_both_layouts(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (_, skill_root, _, _):
                self.assertEqual(audit.run_all_audits(skill_root, run_build_check=False), [])

    def test_other_workflows_and_persona_directories_are_not_scanned(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root, _, workflow_path):
                _write(
                    repo_root,
                    workflow_path.parent / "other.dwf.ts",
                    'import x from "y";\nphase("Phase 9: decoy");\n'
                    'await loadPersona("ghost");\nworld.run("gh", ["pr", "merge"]);\n',
                )
                _write(repo_root, ".zcode/agents/ghost.md", "short")
                _write(repo_root, ".zcode/agents/builder.md", "short")
                _write(repo_root, "skills/other/references/personas/ghost.md", "short")
                _write(repo_root, "other-skill/references/personas/ghost.md", "short")
                self.assertEqual(audit.run_all_audits(skill_root, run_build_check=False), [])

    def test_r1_scans_skill_assets_but_not_other_workflows_or_personas(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root, _, workflow_path):
                _write(repo_root, workflow_path.parent / "other.dwf.ts", "reqId: REQ-1\n")
                _write(repo_root, ".zcode/agents/ghost.md", "reqId: REQ-1\n")
                _write(repo_root, "skills/other/references/personas/ghost.md", "reqId: REQ-1\n")
                self.assertEqual(audit.check_r1_domain_purity(skill_root), [])
                persona = skill_root / "references/personas/builder.md"
                persona.write_text(persona.read_text(encoding="utf-8") + "\nreqId: REQ-1\n", encoding="utf-8")
                self.assertTrue(any("R1 概念纯洁性" in error for error in audit.check_r1_domain_purity(skill_root)))


class WorkflowRuleAuditTests(unittest.TestCase):
    def test_r2_build_check_receives_the_explicit_workflow_output(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (_, skill_root, _, workflow_path):
                builder = _write(skill_root, "tools/workflow-kit/build.py", FAKE_BUILD_PY)
                self.assertEqual(audit.check_r2_runtime_contract(skill_root, run_build_check=True), [])
                recorded = (builder.parent / "build_args.txt").read_text(encoding="utf-8").splitlines()
                self.assertIn("--check", recorded)
                self.assertIn("--output", recorded)
                self.assertIn(str(workflow_path.resolve()), recorded)

    def test_r2_detects_runtime_contract_violations(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (_, skill_root, _, workflow_path):
                workflow_path.write_text(
                    'import x from "y";\nawait report({ ok: true });\n', encoding="utf-8"
                )
                errors = audit.check_r2_runtime_contract(skill_root, run_build_check=False)
                self.assertTrue(any("Frontmatter" in error for error in errors))
                self.assertTrue(any("import/export" in error for error in errors))
                self.assertTrue(any("await report" in error for error in errors))

    def test_r3_uses_references_personas_not_project_agents(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root, _, _):
                (skill_root / "references/personas/builder.md").unlink()
                _write(repo_root, ".zcode/agents/builder.md", PERSONA_SOURCE)
                errors = audit.check_r3_persona_integrity(skill_root)
                self.assertEqual(len(errors), 1)
                self.assertIn("references/personas/builder.md", errors[0])

    def test_r3_detects_orphans_only_inside_the_skill_persona_directory(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root, _, _):
                _write(repo_root, ".zcode/agents/ghost.md", "short")
                _write(repo_root, "skills/other/references/personas/ghost.md", "short")
                self.assertEqual(audit.check_r3_persona_integrity(skill_root), [])
                _write(skill_root, "references/personas/orphan.md", PERSONA_SOURCE.replace("builder", "orphan"))
                errors = audit.check_r3_persona_integrity(skill_root)
                self.assertEqual(len(errors), 1)
                self.assertIn("orphan", errors[0])

    def test_r4_checks_skill_scripts_and_schemas(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root, _, _):
                (skill_root / "scripts/load_issue.py").unlink()
                (skill_root / "schemas/issue-envelope.schema.json").unlink()
                _write(repo_root, "scripts/load_issue.py", "print('decoy')\n")
                _write(repo_root, "schemas/issue-envelope.schema.json", "{}")
                errors = audit.check_r4_gate_and_schema_integrity(skill_root)
                self.assertTrue(any("scripts/load_issue.py" in error for error in errors))
                self.assertTrue(any("schemas/issue-envelope.schema.json" in error for error in errors))

    def test_r4_accepts_plain_and_placeholder_skill_paths(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (_, skill_root, _, workflow_path):
                workflow_path.write_text(
                    workflow_path.read_text(encoding="utf-8")
                    + '\nconst plainScript = "scripts/load_issue.py";\n'
                    + 'const plainSchema = "schemas/issue-envelope.schema.json";\n',
                    encoding="utf-8",
                )
                self.assertEqual(audit.check_r4_gate_and_schema_integrity(skill_root), [])

    def test_r4_reports_invalid_schema_json(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (_, skill_root, _, _):
                _write(skill_root, "schemas/broken.schema.json", "{not json")
                errors = audit.check_r4_gate_and_schema_integrity(skill_root)
                self.assertTrue(any("R4 Schema 合法性" in error for error in errors))

    def test_r5_uses_references_blueprint_only(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (repo_root, skill_root, blueprint_root, _):
                blueprint = blueprint_root / "00-contract.md"
                blueprint.write_text("# Blueprint without a phase registry\n", encoding="utf-8")
                _write(repo_root, "blueprint/00-decoy.md", BLUEPRINT_SOURCE)
                errors = audit.check_r5_blueprint_sync(skill_root)
                self.assertTrue(any("Phase 0" in error for error in errors))

    def test_r6_allows_declared_worktree_and_artifact_paths_only(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (_, skill_root, _, workflow_path):
                self.assertEqual(audit.check_r6_dependency_boundary(skill_root), [])
                workflow_path.write_text(
                    workflow_path.read_text(encoding="utf-8")
                    + '\nconst bad = "../outside/secret";\n'
                    + 'const rootedBad = "${skillRoot}/../outside/secret";\n',
                    encoding="utf-8",
                )
                errors = audit.check_r6_dependency_boundary(skill_root)
                self.assertEqual(len(errors), 2)
                self.assertIn("../outside/secret", "\n".join(errors))

    def test_r7_keeps_safety_markers_and_merge_ban(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), _fixture(layout) as (_, skill_root, _, workflow_path):
                self.assertEqual(audit.check_r7_safety_invariants(skill_root), [])
                workflow_path.write_text(
                    'phase("Phase 0: x");\nworld.run("git", ["push"]);\n'
                    'world.run("gh", ["pr", "merge"]);\n',
                    encoding="utf-8",
                )
                joined = "\n".join(audit.check_r7_safety_invariants(skill_root))
                self.assertIn("claim receipt", joined)
                self.assertIn("git push", joined)
                self.assertIn("gh pr merge", joined)


class WorkflowBuilderTests(unittest.TestCase):
    def test_default_output_and_byte_check_are_layout_aware(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), tempfile.TemporaryDirectory() as tmp:
                repo_root = Path(tmp)
                _, expected_output = _create_builder_fixture(repo_root, layout)
                build_script = repo_root / (
                    "skills/issue-delivery/tools/workflow-kit/build.py"
                    if layout == LAYOUT_SOURCE
                    else ".agents/skills/issue-delivery/tools/workflow-kit/build.py"
                )

                built = subprocess.run(
                    [sys.executable, str(build_script)], cwd=repo_root, capture_output=True, text=True
                )
                self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                self.assertTrue(expected_output.is_file())
                generated = expected_output.read_bytes()
                self.assertTrue(generated.startswith(b"/* zcode-workflow"))
                self.assertNotIn(b"agentic-issue-delivery", generated)
                self.assertNotIn(b"export interface", generated)

                checked = subprocess.run(
                    [sys.executable, str(build_script), "--check"],
                    cwd=repo_root,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)

                drifted = generated + b"\r\n"
                expected_output.write_bytes(drifted)
                failed_check = subprocess.run(
                    [sys.executable, str(build_script), "--check"],
                    cwd=repo_root,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(failed_check.returncode, 1, failed_check.stdout + failed_check.stderr)
                self.assertIn("WORKFLOW DRIFT DETECTED", failed_check.stderr)
                self.assertEqual(expected_output.read_bytes(), drifted)

    def test_output_override_is_honored(self) -> None:
        for layout in LAYOUTS:
            with self.subTest(layout=layout), tempfile.TemporaryDirectory() as tmp:
                repo_root = Path(tmp)
                skill_root, _ = _create_builder_fixture(repo_root, layout)
                build_script = skill_root / "tools/workflow-kit/build.py"
                output = repo_root / "custom/nested/workflow.dwf.ts"
                built = subprocess.run(
                    [sys.executable, str(build_script), "--output", "custom/nested/workflow.dwf.ts"],
                    cwd=repo_root,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                self.assertTrue(output.is_file())


if __name__ == "__main__":
    unittest.main()
