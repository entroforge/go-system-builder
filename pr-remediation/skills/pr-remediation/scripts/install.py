#!/usr/bin/env python3
"""Install the WF-E2 resource package into a target ZCode project."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


PACKAGE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PACKAGE_ROOT.parents[1]
WORKSPACE_ROOT = PACKAGE_ROOT.parents[2]
BUILDER = PACKAGE_ROOT / "tools" / "workflow-kit" / "build.py"
WORKFLOW_SKILLS = ("pr-remediation-git-collaboration",)
GLOBAL_SIBLING_SKILLS = ("git-branch-governance", "issue-forge-cli")
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache")


def install(target: Path, force: bool = False, ignore_zcode: bool = False) -> dict:
    target = target.expanduser().resolve()
    if target in {WORKSPACE_ROOT.resolve(), REPO_ROOT.resolve(), PACKAGE_ROOT.resolve()}:
        raise ValueError("refusing to install the resource package into itself")

    skill_target = target / ".agents" / "skills" / "pr-remediation"
    if skill_target.exists() and not force:
        raise ValueError(f"skill target exists: {skill_target} (use --force)")
    skill_target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        PACKAGE_ROOT,
        skill_target,
        dirs_exist_ok=force,
        ignore=IGNORE,
    )

    installed_workflow_skills: list[str] = []
    for name in WORKFLOW_SKILLS:
        source = PACKAGE_ROOT.parent / name
        if not source.is_dir():
            raise ValueError(f"missing workflow collaboration skill: {source}")
        dest = target / ".agents" / "skills" / name
        if dest.exists() and force:
            shutil.rmtree(dest)
        shutil.copytree(source, dest, dirs_exist_ok=force, ignore=IGNORE)
        installed_workflow_skills.append(str(dest))

    ensured_global_skills: list[str] = []
    for name in GLOBAL_SIBLING_SKILLS:
        dest = target / ".agents" / "skills" / name
        if dest.exists() or dest.is_symlink():
            continue
        source = WORKSPACE_ROOT / "skills" / name
        if not source.is_dir():
            source = PACKAGE_ROOT.parent / name
        if source.is_dir():
            shutil.copytree(source, dest, ignore=IGNORE)
            ensured_global_skills.append(str(dest))

    workflow_target = target / ".zcode" / "workflows" / "pr-remediation.dwf.ts"
    built = subprocess.run(
        [
            sys.executable,
            "-S",
            str(BUILDER),
            "--output",
            str(workflow_target),
        ],
        cwd=target,
        text=True,
        capture_output=True,
        check=False,
    )
    if built.returncode != 0:
        raise ValueError(f"workflow build failed: {built.stdout}{built.stderr}")

    if ignore_zcode:
        gitignore = target / ".gitignore"
        existing = gitignore.read_text(encoding="utf-8") if gitignore.exists() else ""
        if "/.zcode/" not in existing.splitlines():
            gitignore.write_text(existing + ("" if existing.endswith("\n") or not existing else "\n") + "/.zcode/\n", encoding="utf-8")

    return {
        "ok": True,
        "target": str(target),
        "skill_target": str(skill_target),
        "workflow_skills": installed_workflow_skills,
        "ensured_global_skills": ensured_global_skills,
        "workflow_target": str(workflow_target),
        "ignore_zcode": ignore_zcode,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Install WF-E2 into a target project.")
    parser.add_argument("--target", required=True, type=Path)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--ignore-zcode", action="store_true")
    args = parser.parse_args(argv)
    try:
        receipt = install(args.target, force=args.force, ignore_zcode=args.ignore_zcode)
    except (OSError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(receipt, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
