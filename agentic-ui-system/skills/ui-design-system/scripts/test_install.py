#!/usr/bin/env python3
"""Tests for the ui-design-system skill installer."""

from __future__ import annotations

import contextlib
import io
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import install as installer  # noqa: E402


class InstallTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="ui-install-")
        self.root = Path(self.tmp.name)
        self.target = self.root / "target"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_main(self, *extra: str) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = installer.main(["--target", str(self.target), *extra])
        return code, stdout.getvalue(), stderr.getvalue()

    def test_install_into_temporary_project(self) -> None:
        agents = "# Target-owned instructions\n\nKeep this file unchanged.\n"
        self.target.mkdir()
        (self.target / "AGENTS.md").write_text(agents, encoding="utf-8")

        code, stdout, stderr = self.run_main()
        self.assertEqual(code, 0, stderr)
        self.assertIn("INSTALLED", stdout)
        self.assertIn("GENERATED", stdout)

        skill = self.target / ".agents" / "skills" / "ui-design-system"
        workflow = self.target / ".zcode" / "workflows" / "ui-design-system.dwf.ts"
        self.assertTrue((skill / "SKILL.md").is_file())
        self.assertTrue((skill / "references" / "agents-md.md").is_file())
        self.assertEqual(len(list((skill / "references" / "personas").glob("*.md"))), 9)
        self.assertTrue((skill / "schemas" / "review-report.schema.json").is_file())
        self.assertTrue((skill / "scripts" / "asset_board.py").is_file())
        self.assertTrue((skill / "tools" / "workflow-kit" / "core.ts").is_file())
        self.assertTrue(workflow.is_file())
        self.assertFalse((self.target / "blueprint").exists())
        self.assertFalse((self.target / "schemas").exists())
        self.assertFalse((self.target / "scripts").exists())
        self.assertFalse((self.target / ".zcode" / "agents").exists())
        self.assertEqual((self.target / "AGENTS.md").read_text(encoding="utf-8"), agents)

        checked = subprocess.run(
            [
                sys.executable,
                "-S",
                "-B",
                str(skill / "tools" / "workflow-kit" / "build.py"),
                "--check",
                "--output",
                str(workflow),
            ],
            cwd=str(self.target),
            capture_output=True,
            text=True,
        )
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)

    def test_repeat_install_requires_force_and_force_replaces(self) -> None:
        code, _stdout, stderr = self.run_main()
        self.assertEqual(code, 0, stderr)
        skill = self.target / ".agents" / "skills" / "ui-design-system"
        marker = skill / "stale-marker.txt"
        marker.write_text("stale", encoding="utf-8")

        code, _stdout, stderr = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("already exists", stderr)
        self.assertTrue(marker.is_file())

        code, _stdout, stderr = self.run_main("--force")
        self.assertEqual(code, 0, stderr)
        self.assertFalse(marker.exists())

    def test_ignore_zcode_is_idempotent(self) -> None:
        self.target.mkdir()
        gitignore = self.target / ".gitignore"
        gitignore.write_text("node_modules/\n", encoding="utf-8")

        code, _stdout, stderr = self.run_main("--ignore-zcode")
        self.assertEqual(code, 0, stderr)
        first = gitignore.read_text(encoding="utf-8")
        self.assertIn("node_modules/\n", first)
        self.assertEqual(first.count("/.zcode/"), 1)

        code, _stdout, stderr = self.run_main("--ignore-zcode", "--force")
        self.assertEqual(code, 0, stderr)
        second = gitignore.read_text(encoding="utf-8")
        self.assertEqual(second.count("/.zcode/"), 1)

    def test_top_level_blueprint_is_merged_into_references(self) -> None:
        resource = installer._resource_root()
        if resource is None:
            self.skipTest("top-level blueprint merge applies to source layout only")
        code, _stdout, stderr = self.run_main()
        self.assertEqual(code, 0, stderr)
        skill = self.target / ".agents" / "skills" / "ui-design-system"
        merged = skill / "references" / "blueprint"
        source = resource / "blueprint"
        self.assertEqual(
            (merged / "05-ZCode动态工作流与门禁规范.md").read_bytes(),
            (source / "05-ZCode动态工作流与门禁规范.md").read_bytes(),
        )
        self.assertEqual(len(list(merged.glob("*.md"))), len(list(source.glob("*.md"))))

    def test_blueprint_merge_preserves_existing_skill_references(self) -> None:
        resource = self.root / "resource"
        fake_skill = resource / "skills" / "ui-design-system"
        (fake_skill / "references" / "blueprint").mkdir(parents=True)
        (fake_skill / "references" / "blueprint" / "in-skill.md").write_text("skill", encoding="utf-8")
        (resource / "blueprint").mkdir()
        (resource / "blueprint" / "top-level.md").write_text("top", encoding="utf-8")

        with mock.patch.object(installer, "SKILL_ROOT", fake_skill):
            destination = installer.install_skill(self.target, force=False)

        self.assertEqual(
            (destination / "references" / "blueprint" / "in-skill.md").read_text(encoding="utf-8"),
            "skill",
        )
        self.assertEqual(
            (destination / "references" / "blueprint" / "top-level.md").read_text(encoding="utf-8"),
            "top",
        )

    def test_resource_root_self_install_is_rejected(self) -> None:
        resource = installer._resource_root()
        if resource is None:
            self.skipTest("resource-root self-install applies to source layout only")
        with self.assertRaisesRegex(ValueError, "不能安装到自身"):
            installer.install_skill(resource, force=False)

        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = installer.main(["--target", str(resource), "--force"])
        self.assertEqual(code, 1)
        self.assertIn("不能安装到自身", stderr.getvalue())
        self.assertFalse((resource / ".agents" / "skills" / "ui-design-system").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
