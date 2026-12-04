#!/usr/bin/env python3
"""Consumer side ratchet gate — only the .vue files touched by this change.

Blueprint 04 §八.1: "棘轮门禁（Diff-only Check）" — the consuming repository
runs this script on ``git diff --name-only`` so that newly added or modified
pages can never introduce raw colours, the default Tailwind palette, deep
selectors, ``!important`` or a copy of a legacy page.

Usage:
    python3 scripts/validate_consumer_diff.py --project-root . --base-ref HEAD

Zero external dependencies (Python 3.9+ stdlib only).
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

LEGACY_MARKER = "@ui-legacy"

DEFAULT_PALETTE_RE = re.compile(
    r"\b(?:bg|text|border|ring|fill|stroke|from|via|to|outline|decoration|divide|shadow|accent|caret|placeholder)-"
    r"(?:slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose)-"
    r"[0-9]{2,3}\b"
)
HEX_COLOR_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b")
RGB_FUNC_RE = re.compile(r"\brgba?\s*\(")
HSL_FUNC_RE = re.compile(r"\bhsla?\s*\(")
DEEP_RE = re.compile(r":deep\s*\(")
IMPORTANT_RE = re.compile(r"!\s*important", re.IGNORECASE)
HEADLESS_IMPORT_RE = re.compile(
    r"from\s+['\"](reka-ui|ark-ui|@ark-ui/[^'\"]+|@headlessui/[^'\"]+|headless-vue|radix-vue)['\"]"
)
IMPORT_RE = re.compile(r"(?m)^\s*import\s+[\s\S]*?from\s*['\"]([^'\"]+)['\"]")
COMMENT_RE = re.compile(r"<!--[\s\S]*?-->")
BLOCK_COMMENT_RE = re.compile(r"/\*[\s\S]*?\*/")
LINE_COMMENT_RE = re.compile(r"(?m)^\s*//.*$")

#: Similarity above which a new file is considered a copy of a legacy page.
LEGACY_SIMILARITY_THRESHOLD = 0.9


@dataclass
class Violation:
    """One consumer side violation."""

    code: str
    file: str
    message: str
    severity: str = "error"

    def as_dict(self) -> dict[str, str]:
        return {
            "code": self.code,
            "file": self.file,
            "message": self.message,
            "severity": self.severity,
        }


@dataclass
class DiffResult:
    """Outcome of one consumer diff run."""

    changed_files: list[str] = field(default_factory=list)
    violations: list[Violation] = field(default_factory=list)

    @property
    def failed(self) -> bool:
        return any(item.severity == "error" for item in self.violations)


def _git(root: Path, *args: str) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            timeout=120,
        )
    except (OSError, subprocess.SubprocessError):
        return 1, ""
    return proc.returncode, proc.stdout


def changed_vue_files(root: Path, base_ref: str) -> list[str]:
    """Return the .vue files added or modified since ``base_ref``."""
    files: set[str] = set()
    code, out = _git(root, "diff", "--name-only", f"{base_ref}...HEAD")
    if code == 0:
        for line in out.splitlines():
            path = line.strip()
            if path.endswith(".vue"):
                files.add(path)
    code, out = _git(root, "diff", "--name-only", base_ref)
    if code == 0:
        for line in out.splitlines():
            path = line.strip()
            if path.endswith(".vue"):
                files.add(path)
    code, out = _git(root, "ls-files", "--others", "--exclude-standard")
    if code == 0:
        for line in out.splitlines():
            path = line.strip()
            if path.endswith(".vue"):
                files.add(path)
    return sorted(files)


def _strip_comments(text: str) -> str:
    text = COMMENT_RE.sub(" ", text)
    text = BLOCK_COMMENT_RE.sub(" ", text)
    return LINE_COMMENT_RE.sub(" ", text)


def _normalised_lines(text: str) -> list[str]:
    clean = _strip_comments(text)
    return [line.strip() for line in clean.splitlines() if line.strip()]


def _legacy_files(root: Path) -> list[Path]:
    """Find the pages that are explicitly marked as legacy references."""
    legacy: list[Path] = []
    for path in sorted(root.rglob("*.vue")):
        parts = set(path.parts)
        if parts & {"node_modules", "dist", "build", ".git"}:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if LEGACY_MARKER in text:
            legacy.append(path)
    return legacy


def check_file(path: Path, relative: str, legacy_pages: list[Path]) -> list[Violation]:
    """Run every consumer side rule against one .vue file."""
    violations: list[Violation] = []
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError as exc:
        return [Violation("CD-READ", relative, f"无法读取文件：{exc}")]
    clean = _strip_comments(text)

    if LEGACY_MARKER in text:
        violations.append(
            Violation(
                "CD-LEGACY",
                relative,
                "新增/修改的页面仍带 @ui-legacy 标记（历史遗留页不得作为新页面参考范本）",
            )
        )

    for match in DEFAULT_PALETTE_RE.finditer(clean):
        violations.append(
            Violation(
                "CD-PALETTE",
                relative,
                f"禁 Tailwind 默认色板类 {match.group(0)}（必须消费组件库语义 Token）",
            )
        )
    for match in HEX_COLOR_RE.finditer(clean):
        violations.append(Violation("CD-HEX", relative, f"禁裸 #hex 色值 {match.group(0)}"))
    for match in RGB_FUNC_RE.finditer(clean):
        violations.append(Violation("CD-RGB", relative, f"禁裸 rgb() 色值 {match.group(0)}"))
    for match in HSL_FUNC_RE.finditer(clean):
        violations.append(Violation("CD-HSL", relative, f"禁裸 hsl() 色值 {match.group(0)}"))
    for match in DEEP_RE.finditer(clean):
        violations.append(
            Violation("CD-DEEP", relative, "禁 :deep() 穿透组件库内部 DOM")
        )
    for match in IMPORTANT_RE.finditer(clean):
        violations.append(Violation("CD-IMPORTANT", relative, "禁 !important"))
    for match in HEADLESS_IMPORT_RE.finditer(clean):
        violations.append(
            Violation(
                "CD-DEPENDENCY",
                relative,
                f"底层 Headless 原语 {match.group(1)} 只能被组件库封装，消费仓不得直接依赖",
                severity="warning",
            )
        )

    if legacy_pages:
        lines = _normalised_lines(text)
        if lines:
            for legacy in legacy_pages:
                if legacy == path:
                    continue
                legacy_lines = _normalised_lines(legacy.read_text(encoding="utf-8", errors="ignore"))
                if not legacy_lines:
                    continue
                ratio = difflib.SequenceMatcher(None, lines, legacy_lines).ratio()
                if ratio >= LEGACY_SIMILARITY_THRESHOLD:
                    violations.append(
                        Violation(
                            "CD-LEGACY-COPY",
                            relative,
                            f"疑似照抄历史遗留页面 {legacy.relative_to(path.parent.parent if path.parent.parent.exists() else path.parent)}（相似度 {ratio:.2f}）",
                        )
                    )
                    break
    return violations


def validate_consumer_diff(root: Path, base_ref: str) -> DiffResult:
    """Run the ratchet gate over the changed .vue files."""
    root = Path(root).resolve()
    result = DiffResult()
    code, _out = _git(root, "rev-parse", "--is-inside-work-tree")
    if code != 0:
        result.violations.append(
            Violation("CD-NO-GIT", str(root), "不是 Git 仓库，无法执行增量净度检查")
        )
        return result

    legacy_pages = _legacy_files(root)
    for relative in changed_vue_files(root, base_ref):
        result.changed_files.append(relative)
        path = root / relative
        if not path.is_file():
            continue
        result.violations.extend(check_file(path, relative, legacy_pages))
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Consumer side ratchet gate: only the .vue files changed in this diff."
    )
    parser.add_argument("--project-root", required=True, help="消费仓根目录")
    parser.add_argument("--base-ref", default="HEAD", help="比较基线引用")
    parser.add_argument("--out", default=None, help="把报告写入指定 JSON 文件")
    args = parser.parse_args(argv)

    result = validate_consumer_diff(Path(args.project_root), args.base_ref)
    for violation in result.violations:
        print(
            f"[CONSUMER-DIFF][{violation.severity.upper()}] {violation.code}: "
            f"{violation.file}: {violation.message}",
            file=sys.stderr if violation.severity == "error" else sys.stdout,
        )

    report: dict[str, Any] = {
        "project_root": str(Path(args.project_root).resolve()),
        "base_ref": args.base_ref,
        "changed_files": result.changed_files,
        "status": "fail" if result.failed else "pass",
        "violations": [item.as_dict() for item in result.violations],
    }
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    if result.failed:
        print(
            f"CONSUMER-DIFF FAIL — {len(result.violations)} 个问题", file=sys.stderr
        )
        return 1
    print(
        f"CONSUMER-DIFF PASS — 检查 {len(result.changed_files)} 个 .vue 文件，"
        f"{len(result.violations)} 条告警"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
