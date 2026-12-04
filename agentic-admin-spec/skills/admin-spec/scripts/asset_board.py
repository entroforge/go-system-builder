"""项目根目录资产看板的读写。

看板是给人和其他 Agent 读的索引，不是 JSON 契约。
空表只有三列：asset、summary、path。有哪些行由登记的工作流决定。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


BOARD_FILENAME = "ASSETS.md"

_HEADER = ("asset", "summary", "path")


@dataclass(frozen=True)
class AssetRow:
    name: str
    summary: str
    path: str


def normalize_rel_path(raw: str) -> str:
    text = raw.strip().strip("`").strip().replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    text = text.strip("/")
    if not text or text.startswith("/") or re.match(r"^[A-Za-z]:", text):
        raise ValueError(f"path must be a relative directory inside the project: {raw}")
    parts = [p for p in text.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise ValueError(f"path must not contain '..': {raw}")
    return "/".join(parts)


def _split_cells(line: str) -> list[str] | None:
    stripped = line.strip()
    if not stripped.startswith("|"):
        return None
    cells = [cell.strip() for cell in stripped.strip("|").split("|")]
    return cells


def _is_separator(cells: list[str]) -> bool:
    return all(re.fullmatch(r":?-{3,}:?", cell.replace(" ", "")) for cell in cells if cell)


def parse_asset_board(text: str) -> tuple[list[AssetRow], list[str]]:
    """解析看板表格。返回 (行, 错误)。有错误时行列表可能不完整。"""
    errors: list[str] = []
    rows: list[AssetRow] = []
    header_index: int | None = None
    lines = text.splitlines()

    for index, line in enumerate(lines):
        cells = _split_cells(line)
        if cells is None:
            continue
        if cells[:3] == list(_HEADER) and len(cells) == 3:
            header_index = index
            break
        if cells[:3] == list(_HEADER) and len(cells) != 3:
            errors.append("[ASSETS] table must have exactly three columns: asset, summary, path")
            return [], errors

    if header_index is None:
        errors.append("[ASSETS] missing header row: asset | summary | path")
        return [], errors

    seen_names: set[str] = set()
    seen_paths: set[str] = set()
    for line in lines[header_index + 1 :]:
        cells = _split_cells(line)
        if cells is None:
            if rows:
                break
            continue
        if _is_separator(cells):
            continue
        if len(cells) != 3:
            errors.append(f"[ASSETS] row is not three columns: {line.strip()}")
            continue
        name, summary, raw_path = cells
        if not name or not summary or not raw_path:
            errors.append(f"[ASSETS] asset, summary, and path are required: {line.strip()}")
            continue
        if not re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", name):
            errors.append(f"[ASSETS] asset id must be an english slug: {name}")
            continue
        try:
            path = normalize_rel_path(raw_path)
        except ValueError as exc:
            errors.append(f"[ASSETS] {exc}")
            continue
        if name in seen_names:
            errors.append(f"[ASSETS] duplicate asset id: {name}")
        if path in seen_paths:
            errors.append(f"[ASSETS] duplicate path: {path}")
        seen_names.add(name)
        seen_paths.add(path)
        rows.append(AssetRow(name=name, summary=summary, path=path))

    return rows, errors


def render_asset_board(rows: list[AssetRow]) -> str:
    body = [
        "# Assets",
        "",
        "Read this file first, then open the directory. One asset per row. The directory is the fact. This table does not copy versions, reviewers, or evidence levels.",
        "",
        "| asset | summary | path |",
        "| --- | --- | --- |",
    ]
    for row in rows:
        body.append(f"| {row.name} | {row.summary} | `{row.path}/` |")
    body.append("")
    return "\n".join(body)


def load_asset_board(project_root: Path) -> tuple[list[AssetRow], list[str]]:
    board = project_root / BOARD_FILENAME
    if not board.is_file():
        return [], [f"[ASSETS] missing {board.name}"]
    return parse_asset_board(board.read_text(encoding="utf-8"))


def upsert_asset(project_root: Path, name: str, summary: str, path: str) -> None:
    """按资产名称更新一行；同目录已有别的名称时改为这一行，避免同一目录登记两次。"""
    name = name.strip()
    summary = summary.strip()
    if not re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", name):
        raise ValueError(f"asset id must be an english slug: {name}")
    if not name or not summary:
        raise ValueError("asset id and summary are required")
    normalized = normalize_rel_path(path)
    project_root.mkdir(parents=True, exist_ok=True)
    board = project_root / BOARD_FILENAME
    rows: list[AssetRow] = []
    if board.is_file():
        parsed, errors = parse_asset_board(board.read_text(encoding="utf-8"))
        if errors and not parsed:
            raise ValueError("; ".join(errors))
        rows = [row for row in parsed if row.name != name and row.path != normalized]
    rows.append(AssetRow(name=name, summary=summary, path=normalized))
    rows.sort(key=lambda row: row.path)
    board.write_text(render_asset_board(rows), encoding="utf-8")


def find_board_root(start: Path) -> Path | None:
    """从某个资产目录向上找放着资产看板的项目根。"""
    current = start.resolve()
    if current.is_file():
        current = current.parent
    for candidate in [current, *current.parents]:
        if (candidate / BOARD_FILENAME).is_file():
            return candidate
    return None


def path_is_registered(rows: list[AssetRow], rel_path: str) -> bool:
    target = normalize_rel_path(rel_path)
    return any(row.path == target for row in rows)


def main(argv: list[str] | None = None) -> int:
    import argparse
    import sys

    parser = argparse.ArgumentParser(description="Register one asset directory on ASSETS.md.")
    sub = parser.add_subparsers(dest="command", required=True)
    register = sub.add_parser("register", help="Add or update one row. Same asset id or same path replaces the old row.")
    register.add_argument("--project-root", required=True, help="Target project root, where ASSETS.md lives")
    register.add_argument("--asset", required=True, help="English slug for this asset")
    register.add_argument("--summary", required=True, help="One sentence: what this directory is")
    register.add_argument("--path", required=True, help="Relative directory inside the project")
    args = parser.parse_args(argv)
    if args.command == "register":
        try:
            upsert_asset(Path(args.project_root), args.asset, args.summary, args.path)
        except ValueError as exc:
            print(f"[ASSETS] {exc}", file=sys.stderr)
            return 1
        print(f"REGISTERED {args.asset.strip()} -> {normalize_rel_path(args.path)}/")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
