#!/usr/bin/env python3
"""Install the WF-E4 skill and generate its target-project workflow."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
MODULE_ROOT = Path(__file__).resolve().parents[3]
REPO_ROOT = Path(__file__).resolve().parents[4]
BUILD = SKILL_ROOT / "tools" / "workflow-kit" / "build.py"
WORKFLOW_SKILLS = ("mainline-incident-git-collaboration",)
GLOBAL_SIBLING_SKILLS = ("git-branch-governance", "issue-forge-cli")
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Install WF-E4 into a target project.")
    parser.add_argument("--target", type=Path, required=True)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--ignore-zcode", action="store_true")
    args = parser.parse_args(argv)

    target = args.target.expanduser().resolve()
    if target in {SKILL_ROOT.resolve(), MODULE_ROOT.resolve(), REPO_ROOT.resolve()}:
        print("[ERROR] 禁止把 WF-E4 安装到资源仓库自身。", file=sys.stderr)
        return 2

    skill_dest = target / ".agents" / "skills" / "mainline-incident"
    if skill_dest.exists():
        if not args.force:
            print(f"[ERROR] 目标 Skill 已存在：{skill_dest}；使用 --force 覆盖。", file=sys.stderr)
            return 2
        shutil.rmtree(skill_dest)

    skill_dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(SKILL_ROOT, skill_dest, ignore=IGNORE)

    installed_workflow_skills: list[Path] = []
    for name in WORKFLOW_SKILLS:
        source = SKILL_ROOT.parent / name
        if not source.is_dir():
            print(f"[ERROR] 缺少工作流专属 Skill：{source}", file=sys.stderr)
            return 1
        dest = target / ".agents" / "skills" / name
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(source, dest, ignore=IGNORE)
        installed_workflow_skills.append(dest)

    for name in GLOBAL_SIBLING_SKILLS:
        dest = target / ".agents" / "skills" / name
        if dest.exists() or dest.is_symlink():
            continue
        source = REPO_ROOT / "skills" / name
        if not source.is_dir():
            source = SKILL_ROOT.parent / name
        if source.is_dir():
            shutil.copytree(source, dest, ignore=IGNORE)

    workflow_out = target / ".zcode" / "workflows" / "mainline-incident.dwf.ts"
    result = subprocess.run(
        [sys.executable, str(BUILD), "--output", str(workflow_out)],
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        print(result.stdout, end="")
        print(result.stderr, end="", file=sys.stderr)
        return result.returncode

    if args.ignore_zcode:
        gitignore = target / ".gitignore"
        existing = gitignore.read_text(encoding="utf-8") if gitignore.exists() else ""
        if "/.zcode/" not in existing.splitlines():
            with gitignore.open("a", encoding="utf-8") as handle:
                if existing and not existing.endswith("\n"):
                    handle.write("\n")
                handle.write("/.zcode/\n")

    print(f"Installed skill: {skill_dest}")
    for wf_skill in installed_workflow_skills:
        print(f"Installed workflow skill: {wf_skill}")
    print(f"Generated workflow: {workflow_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
