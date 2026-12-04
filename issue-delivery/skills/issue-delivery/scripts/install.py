#!/usr/bin/env python3
"""Install the self-contained WF-E1 skill and generate its ZCode workflow.

The installer supports both the resource-repository layout and an already
installed skill layout.  All copies are staged before the destination skill is
replaced; if building or committing any component fails, the previous install
is restored and newly created paths are removed.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SKILL_NAME = "issue-delivery"
WORKFLOW_NAME = "issue-delivery.dwf.ts"
SHARED_TOOLS = ("json_schema.py", "validate_test_suite.py")
WORKFLOW_SKILLS = (
    "issue-delivery-git-collaboration",
)
SIBLING_SKILLS = (
    "blackbox-test-governance",
    "slice-implementation",
    "readonly-root-cause-investigation",
    "git-branch-governance",
    "issue-forge-cli",
)
IGNORE_PATTERNS = shutil.ignore_patterns(
    "__pycache__",
    "*.pyc",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
)
STAGING_PREFIX = ".issue-delivery-install-"
GITIGNORE_COMMENT = b"# Local ZCode workflows, drafts, runs, and agent state."


class InstallError(RuntimeError):
    """Base class for expected installation failures."""

    exit_code = 1


class InstallConflict(InstallError):
    """The requested installation would overwrite or target itself."""

    exit_code = 2


@dataclass(frozen=True)
class InstallResult:
    skill_dir: Path
    workflow: Path
    installed_workflow_skills: tuple[Path, ...]
    installed_siblings: tuple[Path, ...]
    gitignore_updated: bool


def _module_root() -> Path | None:
    """Return the workflow module root, or None for an installed skill."""

    if SKILL_ROOT.parent.name == "skills" and SKILL_ROOT.parents[1].name not in {".agents", ".zcode"}:
        return SKILL_ROOT.parents[1]
    return None


def _resource_root() -> Path | None:
    """Return the resource repository root containing shared tools/ and skills/."""

    module_root = _module_root()
    if module_root is None:
        return None
    repo_root = module_root.parent
    if (repo_root / "tools" / "json_schema.py").is_file() and (repo_root / "skills").is_dir():
        return repo_root
    return module_root


def _is_within(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
    except ValueError:
        return False
    return True


def _check_self_install(target: Path, destination: Path) -> None:
    module_root = _module_root()
    resource_root = _resource_root()
    if module_root is not None and target == module_root.resolve():
        raise InstallConflict("资源目录不能安装到自身；请选择真实目标项目根目录")
    if resource_root is not None and target == resource_root.resolve():
        raise InstallConflict("资源目录不能安装到自身；请选择真实目标项目根目录")
    if _is_within(target, SKILL_ROOT.resolve()):
        raise InstallConflict(f"目标目录不能位于 Skill 包内部：{target}")
    if destination.resolve() == SKILL_ROOT.resolve():
        raise InstallConflict(f"目标 Skill 就是当前安装包自身：{destination}")


def _shared_tool_source(name: str) -> Path:
    resource_root = _resource_root()
    source = resource_root / "tools" / name if resource_root is not None else SKILL_ROOT / "tools" / name
    if not source.is_file():
        raise InstallError(f"缺少共享工具：{source}")
    return source


def _workflow_skill_source(name: str) -> Path:
    source = SKILL_ROOT.parent / name
    if not source.is_dir():
        raise InstallError(f"缺少工作流专属 Skill：{source}")
    return source


def _sibling_source(name: str) -> Path:
    resource_root = _resource_root()
    source = resource_root / "skills" / name if resource_root is not None else SKILL_ROOT.parent / name
    if not source.is_dir():
        raise InstallError(f"缺少 sibling 治理 Skill：{source}")
    return source


def _gitignore_content(target: Path) -> bytes | None:
    gitignore = target / ".gitignore"
    if gitignore.exists() or gitignore.is_symlink():
        existing = gitignore.read_bytes()
    else:
        existing = b""
    if any(line.strip() == b"/.zcode/" for line in existing.splitlines()):
        return None
    if existing and not existing.endswith(b"\n"):
        existing += b"\n"
    if existing and not existing.endswith(b"\n\n"):
        existing += b"\n"
    return existing + GITIGNORE_COMMENT + b"\n/.zcode/\n"


def ensure_zcode_ignored(target: Path) -> bool:
    """Add ``/.zcode/`` once, preserving all existing .gitignore bytes."""

    target = Path(target).expanduser().resolve()
    content = _gitignore_content(target)
    if content is None:
        return False

    gitignore = target / ".gitignore"
    gitignore.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix=".gitignore.issue-delivery-", dir=str(gitignore.parent))
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
        os.replace(temporary, gitignore)
    finally:
        if temporary.exists() or temporary.is_symlink():
            temporary.unlink()
    return True


def _remove_path(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def _runtime_directories(target: Path) -> tuple[Path, ...]:
    return (
        target / ".agents" / "skills",
        target / ".agents",
        target / ".zcode" / "workflows",
        target / ".zcode",
    )


def _prune_empty_runtime_directories(
    target: Path,
    preexisting_directories: set[Path],
    target_existed: bool,
) -> None:
    directories = sorted(_runtime_directories(target), key=lambda path: len(path.parts), reverse=True)
    for directory in directories:
        if directory in preexisting_directories:
            continue
        try:
            directory.rmdir()
        except OSError:
            pass
    if not target_existed:
        try:
            target.rmdir()
        except OSError:
            pass


def _build_workflow(builder: Path, target: Path, workflow: Path) -> None:
    process = subprocess.run(
        [sys.executable, "-B", str(builder), "--output", str(workflow)],
        cwd=str(target),
        capture_output=True,
        text=True,
        check=False,
    )
    if process.returncode != 0:
        details = "\n".join(part for part in (process.stdout.strip(), process.stderr.strip()) if part)
        raise InstallError(f"workflow build failed (exit {process.returncode}):\n{details}")
    if not workflow.is_file() or workflow.stat().st_size == 0:
        raise InstallError(f"workflow was not generated: {workflow}")


def install(target: Path, force: bool = False, ignore_zcode: bool = False) -> InstallResult:
    """Install WF-E1 atomically and return the installed paths."""

    target = Path(target).expanduser().resolve()
    destination = target / ".agents" / "skills" / SKILL_NAME
    workflow = target / ".zcode" / "workflows" / WORKFLOW_NAME
    _check_self_install(target, destination)

    destination_exists = destination.exists() or destination.is_symlink()
    if destination_exists and not force:
        raise InstallConflict(f"skill already exists: {destination} (use --force to replace)")

    if not (SKILL_ROOT / "SKILL.md").is_file():
        raise InstallError(f"缺少 Skill 入口：{SKILL_ROOT / 'SKILL.md'}")
    builder = SKILL_ROOT / "tools" / "workflow-kit" / "build.py"
    if not builder.is_file():
        raise InstallError(f"缺少 workflow 构建器：{builder}")

    shared_tools = {name: _shared_tool_source(name) for name in SHARED_TOOLS}
    workflow_skill_sources = {name: _workflow_skill_source(name) for name in WORKFLOW_SKILLS}
    sibling_sources: dict[str, Path] = {}
    for name in SIBLING_SKILLS:
        sibling_destination = target / ".agents" / "skills" / name
        if sibling_destination.exists() or sibling_destination.is_symlink():
            continue
        sibling_sources[name] = _sibling_source(name)

    target_existed = target.exists()
    preexisting_directories = {path for path in _runtime_directories(target) if path.exists()}
    staging: Path | None = None
    skill_backup: Path | None = None
    workflow_backup: Path | None = None
    gitignore_backup: Path | None = None
    skill_installed = False
    skill_backed_up = False
    workflow_backed_up = False
    builder_started = False
    gitignore_write_attempted = False
    gitignore_updated = False
    installed_workflow_skills: list[tuple[Path, Path | None]] = []
    installed_siblings: list[Path] = []
    succeeded = False

    try:
        target.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=STAGING_PREFIX, dir=str(target)))
        backups = staging / "backups"
        backups.mkdir()

        staged_skill = staging / "skill"
        shutil.copytree(SKILL_ROOT, staged_skill, ignore=IGNORE_PATTERNS)
        staged_tools = staged_skill / "tools"
        staged_tools.mkdir(parents=True, exist_ok=True)
        for name, source in shared_tools.items():
            shutil.copy2(source, staged_tools / name)

        staged_workflow_skills: dict[str, Path] = {}
        for name, source in workflow_skill_sources.items():
            staged_wf_skill = staging / "workflow_skills" / name
            staged_wf_skill.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(source, staged_wf_skill, ignore=IGNORE_PATTERNS)
            staged_workflow_skills[name] = staged_wf_skill

        staged_siblings: dict[str, Path] = {}
        for name, source in sibling_sources.items():
            staged_sibling = staging / "siblings" / name
            staged_sibling.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(source, staged_sibling, ignore=IGNORE_PATTERNS)
            staged_siblings[name] = staged_sibling

        workflow.parent.mkdir(parents=True, exist_ok=True)
        workflow_backup = backups / "workflow"
        if workflow.exists() or workflow.is_symlink():
            os.replace(workflow, workflow_backup)
            workflow_backed_up = True

        builder_started = True
        _build_workflow(staged_skill / "tools" / "workflow-kit" / "build.py", target, workflow)

        destination.parent.mkdir(parents=True, exist_ok=True)
        skill_backup = backups / "skill"
        if destination_exists:
            os.replace(destination, skill_backup)
            skill_backed_up = True
        os.replace(staged_skill, destination)
        skill_installed = True

        for name, staged_wf_skill in staged_workflow_skills.items():
            wf_destination = target / ".agents" / "skills" / name
            wf_backup: Path | None = None
            if wf_destination.exists() or wf_destination.is_symlink():
                wf_backup = backups / "workflow_skills" / name
                wf_backup.parent.mkdir(parents=True, exist_ok=True)
                os.replace(wf_destination, wf_backup)
            os.replace(staged_wf_skill, wf_destination)
            installed_workflow_skills.append((wf_destination, wf_backup))

        for name, staged_sibling in staged_siblings.items():
            sibling_destination = target / ".agents" / "skills" / name
            if sibling_destination.exists() or sibling_destination.is_symlink():
                continue
            os.replace(staged_sibling, sibling_destination)
            installed_siblings.append(sibling_destination)

        if ignore_zcode:
            gitignore = target / ".gitignore"
            gitignore_backup = backups / "gitignore"
            if gitignore.exists() or gitignore.is_symlink():
                shutil.copy2(gitignore, gitignore_backup, follow_symlinks=False)
            gitignore_write_attempted = True
            gitignore_updated = ensure_zcode_ignored(target)

        succeeded = True
    except Exception:
        if gitignore_write_attempted:
            gitignore = target / ".gitignore"
            if gitignore_backup is not None and (gitignore_backup.exists() or gitignore_backup.is_symlink()):
                os.replace(gitignore_backup, gitignore)
            elif gitignore.exists() or gitignore.is_symlink():
                gitignore.unlink()

        for sibling_destination in reversed(installed_siblings):
            _remove_path(sibling_destination)

        for wf_destination, wf_backup in reversed(installed_workflow_skills):
            _remove_path(wf_destination)
            if wf_backup is not None and (wf_backup.exists() or wf_backup.is_symlink()):
                os.replace(wf_backup, wf_destination)

        if skill_installed:
            _remove_path(destination)
        if skill_backed_up and skill_backup is not None and skill_backup.exists():
            os.replace(skill_backup, destination)

        if builder_started:
            _remove_path(workflow)
        if workflow_backed_up and workflow_backup is not None and workflow_backup.exists():
            os.replace(workflow_backup, workflow)
        raise
    finally:
        if staging is not None:
            shutil.rmtree(staging, ignore_errors=True)
        if not succeeded:
            _prune_empty_runtime_directories(target, preexisting_directories, target_existed)

    return InstallResult(
        skill_dir=destination,
        workflow=workflow,
        installed_workflow_skills=tuple(dest for dest, _ in installed_workflow_skills),
        installed_siblings=tuple(installed_siblings),
        gitignore_updated=gitignore_updated,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Install issue-delivery into a target project.")
    parser.add_argument("--target", required=True, type=Path, help="Target project root")
    parser.add_argument("--force", action="store_true", help="Replace an existing installed issue-delivery skill")
    parser.add_argument("--ignore-zcode", action="store_true", help="Add /.zcode/ to the target .gitignore")
    args = parser.parse_args(argv)

    try:
        result = install(args.target, force=args.force, ignore_zcode=args.ignore_zcode)
    except InstallConflict as exc:
        print(f"[INSTALL] {exc}", file=sys.stderr)
        return exc.exit_code
    except (InstallError, OSError) as exc:
        print(f"[INSTALL] {exc}", file=sys.stderr)
        return 1

    print(f"INSTALLED {result.skill_dir}")
    for wf_skill in result.installed_workflow_skills:
        print(f"INSTALLED {wf_skill}")
    print(f"GENERATED {result.workflow}")
    if result.installed_siblings:
        print("ENSURED " + ", ".join(str(path) for path in result.installed_siblings))
    if args.ignore_zcode:
        print(f"GITIGNORE {'updated' if result.gitignore_updated else 'already contains /.zcode/'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
