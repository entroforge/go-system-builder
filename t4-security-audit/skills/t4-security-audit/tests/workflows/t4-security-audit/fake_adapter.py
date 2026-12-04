"""Fake PR/CI adapters for WF-E3 tests.

No network, subprocess, or real platform side effects are allowed here.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


FIXTURES = Path(__file__).resolve().parent / "fixtures"


class FakeCI:
    def __init__(self, checks: dict[str, str] | None = None) -> None:
        self.checks = checks or {"ci-1": "success"}

    def all_green(self) -> bool:
        return all(status.lower() in {"success", "succeeded", "passed", "green"} for status in self.checks.values())

    def required_checks(self) -> list[dict[str, str]]:
        return [{"name": name, "status": status} for name, status in self.checks.items()]


class FakePlatformAdapter:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def publish(self, event: dict[str, Any], markdown: str, route: str, actions: list[str]) -> bool:
        self.calls.append(
            {
                "repository": event["repository"],
                "pr_number": event["pr"]["number"],
                "commit_sha": event["pr"]["commit_sha"],
                "route": route,
                "actions": list(actions),
                "markdown": markdown,
            }
        )
        return True

    @property
    def action_names(self) -> list[str]:
        return [action for call in self.calls for action in call["actions"]]


def load_fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))
