#!/usr/bin/env python3
"""Locked atomic JSON/path helpers for WF-E2 runtime scripts."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import sys
from pathlib import Path
from typing import Any, Callable


def read_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def locked_update(path: Path, updater: Callable[[Any], Any], default: Any = None) -> Any:
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_name(path.name + ".lock")
    with lock_path.open("a+", encoding="utf-8") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        current = read_json(path, default)
        updated = updater(current)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, path)
        fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
    return updated


def write_json(path: Path, value: Any) -> None:
    locked_update(path, lambda _current: value)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Locked atomic artifact helpers.")
    sub = parser.add_subparsers(dest="command", required=True)
    read = sub.add_parser("read")
    read.add_argument("--path", required=True)
    write = sub.add_parser("write")
    write.add_argument("--path", required=True)
    write.add_argument("--json", required=True)
    resolve = sub.add_parser("resolve")
    resolve.add_argument("--path", required=True)
    args = parser.parse_args(argv)

    path = Path(args.path)
    if args.command == "read":
        print(json.dumps(read_json(path), ensure_ascii=False))
        return 0
    if args.command == "write":
        write_json(path, json.loads(args.json))
        print(json.dumps({"ok": True, "path": str(path)}, ensure_ascii=False))
        return 0
    print(json.dumps({"path": str(path.resolve())}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
