#!/usr/bin/env python3
"""Unit and CLI tests for tools/validate_test_suite.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import validate_test_suite as vts  # noqa: E402


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=str(root), capture_output=True, text=True)


def _build_fixture(root: Path) -> Path:
    _git(root, "init", "-b", "main")
    _git(root, "config", "user.email", "test@example.com")
    _git(root, "config", "user.name", "Test")
    _git(root, "config", "commit.gpgsign", "false")
    _git(root, "config", "tag.gpgsign", "false")
    _write(
        root / "tests/FLOWS.md",
        "# Flows\n\n| flow | subsystem | covers | file |\n| --- | --- | --- | --- |\n"
        "| product-publish | catalog | AC-1 | tests/e2e/catalog/product-publish.spec.ts |\n",
    )
    _write(
        root / "tests/TAGS.md",
        "# Tags\n\n| tag | subsystem |\n| --- | --- |\n| `@sub:catalog` | catalog |\n",
    )
    _write(
        root / "tests/e2e/catalog/product-publish.spec.ts",
        "// @sub:catalog @flow:product-publish @ac:CAT-01:AC-1\n"
        "test('publishes product', async () => { expect(1).toBe(1); });\n",
    )
    _write(root / "internal/catalog/publish.go", "package catalog\n")
    envelope = root / ".artifacts/CAT-01/issue-envelope.json"
    _write(
        envelope,
        json.dumps(
            {
                "plan_key": "CAT-01",
                "write_paths": ["internal/catalog/"],
                "docs_anchors": ["docs/SPEC.md#publish"],
                "acceptance_criteria": [{"id": "AC-1"}],
            },
            ensure_ascii=False,
        ),
    )
    _git(root, "add", ".")
    _git(root, "commit", "-m", "fixture")
    return envelope


def _args(root: Path, envelope: Path, **overrides: str) -> dict[str, str]:
    values = {
        "project_root": str(root),
        "role": "tester",
        "plan_key": "CAT-01",
        "required_acs": "AC-1",
        "issue_envelope": str(envelope),
        "base_ref": "main",
        "role_base_ref": "",
        "justification_path": str(root / ".artifacts/CAT-01/test-diff-justification.md"),
        "justification_schema": "",
    }
    values.update(overrides)
    return values


def _run(root: Path, envelope: Path, **overrides: str):
    return vts.run_all_gates(vts.argparse.Namespace(**_args(root, envelope, **overrides)))


class ValidateTestSuiteTest(unittest.TestCase):
    def test_valid_fixture_passes_all_gates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope = _build_fixture(root)
            gates = _run(root, envelope)
            self.assertTrue(all(gate.passed for gate in gates), [gate.errors for gate in gates if gate.errors])

    def test_gate_1_rejects_ticket_prefix(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope = _build_fixture(root)
            _write(root / "tests/e2e/catalog/issue-101.spec.ts", "// @sub:catalog @flow:product-publish @ac:CAT-01:AC-1\n")
            gates = _run(root, envelope)
            self.assertFalse(gates[0].passed)
            self.assertIn("禁用前缀", "\n".join(gates[0].errors))

    def test_gate_2_rejects_orphan_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope = _build_fixture(root)
            _write(root / "tests/api/catalog/extra_test.go", "// @sub:catalog @flow:product-publish @ac:CAT-01:AC-1\n")
            gates = _run(root, envelope)
            self.assertFalse(gates[1].passed)
            self.assertIn("未在 tests/FLOWS.md 登记", "\n".join(gates[1].errors))

    def test_gate_3_rejects_invalid_flow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope = _build_fixture(root)
            path = root / "tests/e2e/catalog/product-publish.spec.ts"
            path.write_text(path.read_text(encoding="utf-8").replace("@flow:product-publish", "@flow:unknown"), encoding="utf-8")
            gates = _run(root, envelope)
            self.assertFalse(gates[2].passed)
            self.assertIn("未在 FLOWS.md 登记", "\n".join(gates[2].errors))

    def test_gate_4_builder_cannot_write_tests(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope = _build_fixture(root)
            path = root / "tests/e2e/catalog/product-publish.spec.ts"
            path.write_text(path.read_text(encoding="utf-8") + "// builder changed\n", encoding="utf-8")
            gates = _run(root, envelope, role="builder")
            self.assertFalse(gates[3].passed)
            self.assertIn("超出 role=builder", "\n".join(gates[3].errors))

    def test_gate_4_tester_cannot_write_business_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope = _build_fixture(root)
            _write(root / "internal/catalog/publish.go", "package catalog\n// changed\n")
            gates = _run(root, envelope, role="tester")
            self.assertFalse(gates[3].passed)
            self.assertIn("超出 role=tester", "\n".join(gates[3].errors))

    def test_gate_4_role_base_ref_excludes_builder_changes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope = _build_fixture(root)
            _write(root / "internal/catalog/publish.go", "package catalog\n// builder change\n")
            _git(root, "add", "internal/catalog/publish.go")
            _git(root, "commit", "-m", "builder checkpoint")
            path = root / "tests/e2e/catalog/product-publish.spec.ts"
            path.write_text(path.read_text(encoding="utf-8") + "// tester change\n", encoding="utf-8")
            gates = _run(root, envelope, role="tester", role_base_ref="HEAD")
            self.assertTrue(gates[3].passed, gates[3].errors)

    def test_gate_5_deleted_test_is_human_redline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope = _build_fixture(root)
            (root / "tests/e2e/catalog/product-publish.spec.ts").unlink()
            gates = _run(root, envelope)
            self.assertTrue(gates[4].redline)
            self.assertIn("删除既有测试文件", "\n".join(gates[4].errors))

    def test_gate_5_skip_is_human_redline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope = _build_fixture(root)
            path = root / "tests/e2e/catalog/product-publish.spec.ts"
            path.write_text(path.read_text(encoding="utf-8").replace("test(", "test.skip("), encoding="utf-8")
            gates = _run(root, envelope)
            self.assertTrue(gates[4].redline)
            self.assertIn(".skip/.only/fail", "\n".join(gates[4].errors))

    def test_gate_5_pure_append_passes_without_justification(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope = _build_fixture(root)
            path = root / "tests/e2e/catalog/product-publish.spec.ts"
            path.write_text(
                path.read_text(encoding="utf-8")
                + "test('rejects zero stock', async () => { expect(422).toBe(422); });\n",
                encoding="utf-8",
            )
            gates = _run(root, envelope)
            self.assertTrue(gates[4].passed, gates[4].errors)
            self.assertFalse(gates[4].redline)

    def test_gate_5_modified_test_requires_justification(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope = _build_fixture(root)
            path = root / "tests/e2e/catalog/product-publish.spec.ts"
            path.write_text(
                path.read_text(encoding="utf-8").replace("expect(1).toBe(1)", "expect(1).toBe(2)"),
                encoding="utf-8",
            )
            gates = _run(root, envelope)
            self.assertTrue(gates[4].redline)
            self.assertIn("缺少 Test Diff Justification", "\n".join(gates[4].errors))

    def test_gate_5_justified_modification_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope = _build_fixture(root)
            path = root / "tests/e2e/catalog/product-publish.spec.ts"
            path.write_text(
                path.read_text(encoding="utf-8").replace("expect(1).toBe(1)", "expect(1).toBe(2)"),
                encoding="utf-8",
            )
            _write(
                root / ".artifacts/CAT-01/test-diff-justification.md",
                "<!-- test-diff-justification -->\n"
                "| test_file | modified_test | docs_anchor | reason_type | justification |\n"
                "| --- | --- | --- | --- | --- |\n"
                "| tests/e2e/catalog/product-publish.spec.ts | publishes product | docs/SPEC.md#publish | spec_change | 规格更新为库存校验 |\n"
                "<!-- /test-diff-justification -->\n",
            )
            gates = _run(root, envelope)
            self.assertTrue(gates[4].passed, gates[4].errors)

    def test_gate_6_requires_every_ac(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope = _build_fixture(root)
            gates = _run(root, envelope, required_acs="AC-1,AC-2")
            self.assertFalse(gates[5].passed)
            self.assertIn("CAT-01:AC-2", "\n".join(gates[5].errors))

    def test_cli_json_redline_exit_2_without_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope = _build_fixture(root)
            (root / "tests/e2e/catalog/product-publish.spec.ts").unlink()
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_DIR / "validate_test_suite.py"),
                    "--project-root", str(root),
                    "--role", "tester",
                    "--plan-key", "CAT-01",
                    "--required-acs", "AC-1",
                    "--issue-envelope", str(envelope),
                    "--base-ref", "main",
                    "--json",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            self.assertNotIn("Traceback", proc.stdout + proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["status"], "human_approval_required")


if __name__ == "__main__":
    unittest.main()
