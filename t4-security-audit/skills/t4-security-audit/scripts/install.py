#!/usr/bin/env python3
"""Install the self-contained WF-E3 skill and generate its thin workflow."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SKILL_NAME = "t4-security-audit"
WORKFLOW_NAME = "t4-security-audit.dwf.ts"
IGNORE_PATTERNS = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache", ".ruff_cache")


def resource_root() -> Path | None:
    if SKILL_ROOT.parent.name == "skills" and SKILL_ROOT.parents[1].name not in {".agents", ".zcode"}:
        return SKILL_ROOT.parents[1]
    return None


def install_skill(target: Path, force: bool) -> Path:
    source_root = resource_root()
    if source_root is not None and target in {source_root, source_root.parent}:
        raise ValueError("资源目录不能安装到自身；请选择真实目标项目根目录")
    destination = target / ".agents" / "skills" / SKILL_NAME
    if destination.resolve() == SKILL_ROOT.resolve():
        return destination
    if destination.exists():
        if not force:
            raise ValueError(f"skill already exists: {destination} (use --force to replace)")
        shutil.rmtree(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(SKILL_ROOT, destination, ignore=IGNORE_PATTERNS)
    return destination


def ensure_zcode_ignored(target: Path) -> bool:
    gitignore = target / ".gitignore"
    lines = gitignore.read_text(encoding="utf-8").splitlines() if gitignore.exists() else []
    if "/.zcode/" in lines:
        return False
    if lines and lines[-1].strip():
        lines.append("")
    lines.extend(["# Local ZCode workflows, drafts, runs, and agent state.", "/.zcode/", ""])
    gitignore.write_text("\n".join(lines), encoding="utf-8")
    return True


def build_workflow(skill_dir: Path, target: Path) -> Path:
    workflow = target / ".zcode" / "workflows" / WORKFLOW_NAME
    builder = skill_dir / "tools" / "workflow-kit" / "build.py"
    proc = subprocess.run(
        [sys.executable, "-B", str(builder), "--output", str(workflow)],
        cwd=str(target),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise ValueError(f"workflow build failed:\n{proc.stdout}\n{proc.stderr}")
    if not workflow.is_file() or workflow.stat().st_size == 0:
        raise ValueError(f"workflow was not generated: {workflow}")
    return workflow


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Install WF-E3 into a target project.")
    parser.add_argument("--target", required=True, type=Path, help="Target project root")
    parser.add_argument("--force", action="store_true", help="Replace an existing installed skill")
    parser.add_argument("--ignore-zcode", action="store_true", help="Add /.zcode/ to the target .gitignore")
    args = parser.parse_args(argv)

    target = args.target.expanduser().resolve()
    try:
        target.mkdir(parents=True, exist_ok=True)
        skill_dir = install_skill(target, args.force)
        workflow = build_workflow(skill_dir, target)
        ignored = ensure_zcode_ignored(target) if args.ignore_zcode else False
    except (OSError, ValueError) as exc:
        print(f"[INSTALL] {exc}", file=sys.stderr)
        return 1

    print(f"INSTALLED {skill_dir}")
    print(f"GENERATED {workflow}")
    if args.ignore_zcode:
        print(f"GITIGNORE {'updated' if ignored else 'already contains /.zcode/'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
