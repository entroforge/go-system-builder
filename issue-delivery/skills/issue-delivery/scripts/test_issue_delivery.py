#!/usr/bin/env python3
"""WF-E1 执行层脚本单元测试（test_issue_delivery.py）。

覆盖：
  * Schema 契约（5 类机读载荷 + canonical Evidence Pack）；
  * load_issue：claim 拒真、新式 envelope、旧式回退（issues-plan.json → 5 区块 Markdown）；
  * slot_manager：槽位冲突 / 幂等释放 / 脏 Worktree 保留 / sweep；
  * run_checks：mock 适配器、Fail-Fast、无害本地真实进程适配器、禁 shell；
  * validate_write_scope：Builder / Tester 角色白名单与红线；
  * validate_migrations：时间戳前缀、撞车、Expand-and-Contract 配套；
  * validate_artifacts：5 类载荷校验与 Evidence Pack fingerprint；
  * publish_pr：smoke 禁远端写、幂等复用、1:1:1 冲突；
  * 端到端 load → allocate → checks → validate → publish → release。

所有远端副作用均由 fake ``gh`` / ``glab`` 承接，不触达任何真实托管平台。
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
PACKAGE_ROOT = SCRIPT_DIR.parent
SKILL_ROOT = PACKAGE_ROOT
SKILLS_ROOT = PACKAGE_ROOT.parent
RESOURCE_ROOT = None if SKILLS_ROOT.parent.name == ".agents" else PACKAGE_ROOT.parents[2]
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import load_issue  # noqa: E402
import publish_pr  # noqa: E402
import run_checks  # noqa: E402
import slot_manager  # noqa: E402
import validate_artifacts  # noqa: E402
import validate_migrations  # noqa: E402
import validate_write_scope  # noqa: E402
import json_schema  # noqa: E402

SCHEMA_DIR = SKILL_ROOT / "schemas"
EVIDENCE_SCHEMA_PATH = (SKILLS_ROOT if RESOURCE_ROOT is None else RESOURCE_ROOT / "skills") / "blackbox-test-governance" / "references" / "evidence-pack-schema.json"


# --------------------------------------------------------------------------- #
# 通用辅助
# --------------------------------------------------------------------------- #
def write_json(path: Path, payload: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def run_cli(main_func: Any, argv: list[str]) -> tuple[int, str]:
    """执行脚本 main()，返回 (退出码, stdout 原文)。"""
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = main_func(argv)
    return code, buffer.getvalue()


def parse_single_json(text: str) -> dict[str, Any]:
    """断言 stdout 是**单一** JSON 对象（无日志混入）。"""
    stripped = text.strip()
    assert stripped.startswith("{"), f"stdout 不是 JSON 对象: {stripped[:200]!r}"
    assert stripped.endswith("}"), f"stdout 不是 JSON 对象: {stripped[-200:]!r}"
    return json.loads(stripped)


def git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        shell=False,
    )


def init_git_repo(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=str(root), capture_output=True, shell=False)
    git(root, "config", "user.email", "wf-e1@example.com")
    git(root, "config", "user.name", "WF-E1 Test")
    git(root, "config", "commit.gpgsign", "false")
    git(root, "config", "tag.gpgsign", "false")
    (root / "README.md").write_text("# wf-e1 test repo\n", encoding="utf-8")
    spec = root / "docs" / "02-subsystems" / "catalog" / "SPEC.md"
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text("# Catalog SPEC\n\n## DDL {#ddl}\n...\n\n## State Commands {#state-commands}\n...\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "init")


FAKE_CLI_TEMPLATE = """#!/usr/bin/env python3
import json
import os
import sys

calls_path = os.environ.get("FAKE_CLI_CALLS")
if calls_path:
    with open(calls_path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(sys.argv[1:]) + "\\n")

config_path = os.environ.get("FAKE_CLI_CONFIG")
config = {}
if config_path and os.path.exists(config_path):
    with open(config_path, encoding="utf-8") as handle:
        config = json.load(handle)

responses = config.get("responses", {})
key = " ".join(sys.argv[1:3])
entry = responses.get(key, responses.get(sys.argv[1]))
if isinstance(entry, dict):
    sys.stdout.write(entry.get("stdout", ""))
    sys.stderr.write(entry.get("stderr", ""))
    sys.exit(int(entry.get("returncode", 0)))
if isinstance(entry, str):
    sys.stdout.write(entry)
    sys.exit(0)
sys.exit(0)
"""


def write_fake_cli(directory: Path, name: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(FAKE_CLI_TEMPLATE, encoding="utf-8")
    path.chmod(0o755)
    return path


@contextlib.contextmanager
def fake_cli_env(bin_dir: Path, config: dict[str, Any], calls_path: Path):
    """把 fake gh/glab 挂到 PATH 上并注入响应配置。"""
    write_fake_cli(bin_dir, "gh")
    write_fake_cli(bin_dir, "glab")
    write_json(bin_dir / "config.json", config)
    env_backup = dict(os.environ)
    os.environ["PATH"] = f"{bin_dir}{os.pathsep}{env_backup.get('PATH', '')}"
    os.environ["FAKE_CLI_CONFIG"] = str(bin_dir / "config.json")
    os.environ["FAKE_CLI_CALLS"] = str(calls_path)
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(env_backup)


def read_calls(calls_path: Path) -> list[list[str]]:
    if not calls_path.is_file():
        return []
    return [json.loads(line) for line in calls_path.read_text(encoding="utf-8").splitlines() if line.strip()]


VALID_ENVELOPE: dict[str, Any] = {
    "plan_key": "CAT-01",
    "plan_version": "1.0.0",
    "subsystem_id": "catalog",
    "slice_type": "steel_thread",
    "difficulty_tier": "T2",
    "estimated_scope": "M",
    "risk_tags": ["state_machine"],
    "required_blocks": ["fast_check"],
    "human_gates": [],
    "write_paths": ["internal/catalog/core/"],
    "docs_anchors": ["docs/02-subsystems/catalog/SPEC.md#state-commands"],
    "acceptance_criteria": [
        {
            "id": "AC-1",
            "description": "创建并读取商品成功",
            "verify_type": "unit",
            "command": "go test ./internal/catalog/core/...",
        },
        {
            "id": "AC-2",
            "description": "拒绝非法上架",
            "verify_type": "contract",
            "command": "go test -race ./internal/catalog/command/...",
        },
    ],
}

LEGACY_MARKDOWN_BODY = """## 1. 任务目标与切片边界
- **子系统与里程碑**：`catalog` / `M1-L1a`
- **一句话目标**：打通商品核心表与最小 API

## 2. 权威设计锚点（单一事实源，禁止猜测）
- `docs/02-subsystems/catalog/SPEC.md#ddl`
- `docs/02-subsystems/catalog/SPEC.md#state-commands`

## 3. 代码边界（`write_paths` 与禁止区）
- **允许写入**：`internal/catalog/core/`、`internal/catalog/command/`
- **禁止修改**：`docs/` 锁定设计正文与其他子系统目录

## 4. 依赖与关联
- **前置阻塞（`depends_on`）**：无

## 5. 可机验验收标准与绑定验证命令
- [ ] `[unit]` AC-1：创建并读取商品成功
  - 验证命令：`go test ./internal/catalog/core/...`
- [ ] `[contract]` AC-2：拒绝非法上架
  - 验证命令：`go test -race ./internal/catalog/command/...`
"""


def envelope_block(envelope: dict[str, Any]) -> str:
    return "<!-- issue-envelope\n" + json.dumps(envelope, ensure_ascii=False, indent=2) + "\n-->\n"


def github_issue_payload(body: str, number: int = 101) -> str:
    return json.dumps(
        {
            "number": number,
            "title": "[catalog] 商品最小闭环",
            "body": body,
            "state": "OPEN",
            "url": f"https://github.com/example/repo/issues/{number}",
            "labels": [{"name": "subsystem::catalog"}],
        }
    )


def claim_receipt_payload(**overrides: Any) -> dict[str, Any]:
    payload = {
        "status": "claimed",
        "issue_ref": "#101",
        "plan_key": "CAT-01",
        "claim_ref": "claim-CAT-01-0001",
        "claimed_by": "wf-e1-builder",
        "claimed_at": "2026-12-03T10:00:00Z",
        "claim_token": "token-abc",
    }
    payload.update(overrides)
    return payload


class TempCaseMixin(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.mkdtemp(prefix="wf-e1-test-")
        self.tmp = Path(self._tmp)
        self.addCleanup(shutil.rmtree, self._tmp, True)


# --------------------------------------------------------------------------- #
# 1. Schema 契约
# --------------------------------------------------------------------------- #
class TestSchemas(TempCaseMixin):
    def _schema(self, name: str) -> dict[str, Any]:
        return json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8"))

    def test_claim_receipt_schema(self) -> None:
        schema = self._schema("claim-receipt.schema.json")
        self.assertEqual(json_schema.validate_instance(claim_receipt_payload(), schema), [])
        bad = claim_receipt_payload(status="open")
        self.assertTrue(json_schema.validate_instance(bad, schema))
        missing = claim_receipt_payload()
        missing.pop("claim_ref")
        self.assertTrue(json_schema.validate_instance(missing, schema))

    def test_issue_envelope_schema(self) -> None:
        schema = self._schema("issue-envelope.schema.json")
        self.assertEqual(json_schema.validate_instance(VALID_ENVELOPE, schema), [])
        broken = dict(VALID_ENVELOPE)
        broken.pop("write_paths")
        self.assertTrue(json_schema.validate_instance(broken, schema))
        broken_tier = dict(VALID_ENVELOPE)
        broken_tier["difficulty_tier"] = "T9"
        self.assertTrue(json_schema.validate_instance(broken_tier, schema))

    def test_repair_contract_schema(self) -> None:
        schema = self._schema("repair-contract.schema.json")
        payload = {
            "plan_key": "CAT-01",
            "investigation_round": 1,
            "verdict": "implementation_defect",
            "root_cause": "PublishCommandHandler skips stock validation.",
            "docs_anchor_refs": ["docs/02-subsystems/catalog/SPEC.md#state-commands"],
            "evidence_refs": ["internal/catalog/command/publish.go:74-92"],
            "minimal_fix_scope": {
                "allowed_files": ["internal/catalog/command/publish.go"],
                "required_behavior": "Enforce stock > 0 before transition.",
                "do_not_touch": ["tests/"],
            },
            "reverify_command": "go test ./internal/catalog/command/...",
        }
        self.assertEqual(json_schema.validate_instance(payload, schema), [])
        broken = dict(payload)
        broken["investigation_round"] = 3
        self.assertTrue(json_schema.validate_instance(broken, schema))

    def test_test_diff_justification_schema(self) -> None:
        schema = self._schema("test-diff-justification.schema.json")
        payload = {
            "rows": [
                {
                    "test_file": "tests/e2e/catalog/product-publish.spec.ts",
                    "modified_test": "publishes draft product",
                    "docs_anchor": "docs/02-subsystems/catalog/SPEC.md#state-commands",
                    "reason_type": "spec_change",
                    "justification": "规格更新为库存=0 禁止上架",
                }
            ]
        }
        self.assertEqual(json_schema.validate_instance(payload, schema), [])
        broken = json.loads(json.dumps(payload))
        broken["rows"][0]["reason_type"] = "because"
        self.assertTrue(json_schema.validate_instance(broken, schema))

    def test_delivery_receipt_schema(self) -> None:
        schema = self._schema("delivery-receipt.schema.json")
        payload = {
            "status": "pr_opened",
            "plan_key": "CAT-01",
            "issue_ref": "#101",
            "claim_ref": "claim-CAT-01-0001",
            "branch": "feat/CAT-01-minimal",
            "slot_id": 1,
            "artifacts_dir": "/tmp/.artifacts/CAT-01",
            "pr_url": "https://github.com/example/repo/pull/12",
            "cleanup": {
                "runtime_released": True,
                "ports_released": True,
                "database_released": True,
                "worktree_status": "removed",
            },
        }
        self.assertEqual(json_schema.validate_instance(payload, schema), [])
        broken = json.loads(json.dumps(payload))
        broken["cleanup"]["worktree_status"] = "deleted"
        self.assertTrue(json_schema.validate_instance(broken, schema))

    def test_delivery_receipt_schema_accepts_wait_human(self) -> None:
        schema = self._schema("delivery-receipt.schema.json")
        payload = {
            "status": "wait_human",
            "plan_key": "CAT-01",
            "issue_ref": "#101",
            "claim_ref": "claim-CAT-01-0001",
            "branch": "feat/cat-01-delivery",
            "slot_id": 1,
            "artifacts_dir": "/tmp/.artifacts/CAT-01",
            "reason": "删测人工红线",
            "cleanup": {
                "runtime_released": True,
                "ports_released": True,
                "database_released": True,
                "worktree_status": "preserved",
            },
        }
        self.assertEqual(json_schema.validate_instance(payload, schema), [])

    def test_canonical_evidence_pack_schema_is_authoritative(self) -> None:
        self.assertTrue(EVIDENCE_SCHEMA_PATH.is_file())
        schema = json.loads(EVIDENCE_SCHEMA_PATH.read_text(encoding="utf-8"))
        self.assertEqual(schema["title"], "Black-Box Test Failure Evidence Pack")
        self.assertEqual(validate_artifacts.KIND_SCHEMAS["evidence"], EVIDENCE_SCHEMA_PATH)


# --------------------------------------------------------------------------- #
# 2. load_issue
# --------------------------------------------------------------------------- #
class TestLoadIssue(TempCaseMixin):
    def setUp(self) -> None:
        super().setUp()
        self.root = self.tmp / "repo"
        init_git_repo(self.root)
        self.bin_dir = self.tmp / "bin"
        self.calls = self.tmp / "calls.log"
        self.artifacts = self.tmp / ".artifacts"
        self.claim_path = self.tmp / "claim.json"

    def _run_load(self, body: str, claim: dict[str, Any], platform: str = "github") -> tuple[int, dict[str, Any], str]:
        write_json(self.claim_path, claim)
        config = {
            "responses": {
                "issue view": {"stdout": github_issue_payload(body), "returncode": 0},
            }
        }
        with fake_cli_env(self.bin_dir, config, self.calls):
            code, text = run_cli(
                load_issue.main,
                [
                    "--project-root", str(self.root),
                    "--issue", "#101",
                    "--platform", platform,
                    "--claim-receipt", str(self.claim_path),
                    "--expected-claimant", "wf-e1-builder",
                    "--artifacts-dir", str(self.artifacts),
                    "--json",
                ],
            )
        return code, parse_single_json(text), text

    def test_new_envelope_is_parsed_and_artifacts_written(self) -> None:
        body = "## 1. 任务目标\n\n" + envelope_block(VALID_ENVELOPE)
        code, receipt, _ = self._run_load(body, claim_receipt_payload())
        self.assertEqual(code, 0)
        self.assertEqual(receipt["status"], "ok")
        self.assertEqual(receipt["plan_key"], "CAT-01")
        self.assertEqual(receipt["claim_ref"], "claim-CAT-01-0001")
        self.assertEqual(receipt["required_acs"], "AC-1,AC-2")
        self.assertTrue(receipt["issue_envelope"].endswith("CAT-01/issue-envelope.json"))
        self.assertTrue(receipt["artifacts_dir"].endswith("CAT-01"))
        self.assertTrue(Path(receipt["issue_envelope"]).is_file())
        self.assertTrue(Path(receipt["issue_artifact"]).is_file())
        envelope = json.loads(Path(receipt["issue_envelope"]).read_text(encoding="utf-8"))
        self.assertEqual(envelope["plan_key"], "CAT-01")
        self.assertEqual(receipt["envelope_source"]["docs_anchors"], "issue_envelope")

    def test_fallback_to_issues_plan_json(self) -> None:
        slim = {key: value for key, value in VALID_ENVELOPE.items() if key not in ("docs_anchors", "acceptance_criteria")}
        plan = {
            "schema_version": "2.0",
            "plan_version": "1.0.0",
            "milestones": [{"id": "M1", "title": "Wave 1", "wave": 1, "subsystems": ["catalog"]}],
            "issues": [
                {
                    "plan_key": "CAT-01",
                    "docs_anchors": ["docs/02-subsystems/catalog/SPEC.md#ddl"],
                    "acceptance_criteria": [
                        {"id": "AC-7", "description": "回退补齐", "verify_type": "unit", "command": "go test ./..."}
                    ],
                    "external_issue_ref": "#101",
                }
            ],
        }
        write_json(self.root / "docs" / "03-delivery-plan" / "issues-plan.json", plan)
        code, receipt, _ = self._run_load(envelope_block(slim), claim_receipt_payload())
        self.assertEqual(code, 0)
        self.assertEqual(receipt["envelope_source"]["docs_anchors"], "issues_plan")
        self.assertEqual(receipt["envelope_source"]["acceptance_criteria"], "issues_plan")
        envelope = json.loads(Path(receipt["issue_envelope"]).read_text(encoding="utf-8"))
        self.assertEqual(envelope["docs_anchors"], ["docs/02-subsystems/catalog/SPEC.md#ddl"])
        self.assertEqual(envelope["acceptance_criteria"][0]["id"], "AC-7")
        self.assertEqual(receipt["required_acs"], "AC-7")

    def test_fallback_to_legacy_markdown_sections(self) -> None:
        slim = {key: value for key, value in VALID_ENVELOPE.items() if key not in ("docs_anchors", "acceptance_criteria")}
        body = LEGACY_MARKDOWN_BODY + "\n" + envelope_block(slim)
        code, receipt, _ = self._run_load(body, claim_receipt_payload())
        self.assertEqual(code, 0)
        self.assertEqual(receipt["envelope_source"]["docs_anchors"], "markdown_sections")
        self.assertEqual(receipt["envelope_source"]["acceptance_criteria"], "markdown_sections")
        envelope = json.loads(Path(receipt["issue_envelope"]).read_text(encoding="utf-8"))
        self.assertIn("docs/02-subsystems/catalog/SPEC.md#ddl", envelope["docs_anchors"])
        self.assertEqual([item["id"] for item in envelope["acceptance_criteria"]], ["AC-1", "AC-2"])
        self.assertEqual(
            envelope["acceptance_criteria"][0]["command"],
            "go test ./internal/catalog/core/...",
        )

    def test_legacy_markdown_without_envelope_is_synthesized(self) -> None:
        code, receipt, _ = self._run_load(LEGACY_MARKDOWN_BODY, claim_receipt_payload())
        self.assertEqual(code, 0)
        self.assertEqual(receipt["envelope_source"]["envelope"], "markdown_sections")
        envelope = json.loads(Path(receipt["issue_envelope"]).read_text(encoding="utf-8"))
        self.assertEqual(envelope["write_paths"], ["internal/catalog/core/", "internal/catalog/command/"])
        self.assertEqual(receipt["required_acs"], "AC-1,AC-2")

    def test_missing_docs_anchor_blocks_loading(self) -> None:
        broken = dict(VALID_ENVELOPE)
        broken["docs_anchors"] = ["docs/02-subsystems/catalog/SPEC.md#missing-anchor"]
        code, receipt, _ = self._run_load(envelope_block(broken), claim_receipt_payload())
        self.assertEqual(code, 1)
        self.assertEqual(receipt["status"], "blocked")
        self.assertIn("标题锚点不存在", "\n".join(receipt["errors"]))

    def test_claim_rejection_blocks_loading(self) -> None:
        body = "## 1. 任务目标\n\n" + envelope_block(VALID_ENVELOPE)
        cases = {
            "status": claim_receipt_payload(status="open"),
            "issue_ref": claim_receipt_payload(issue_ref="#999"),
            "claimant": claim_receipt_payload(claimed_by="someone-else"),
            "plan_key": claim_receipt_payload(plan_key="CAT-99"),
        }
        for label, claim in cases.items():
            with self.subTest(label):
                code, receipt, _ = self._run_load(body, claim)
                self.assertEqual(code, 1)
                self.assertEqual(receipt["status"], "blocked")
                self.assertTrue(receipt["errors"])
                self.assertFalse((self.artifacts / "CAT-01" / "issue-envelope.json").exists())

    def test_envelope_plan_key_must_match_claim(self) -> None:
        other = dict(VALID_ENVELOPE)
        other["plan_key"] = "CAT-77"
        code, receipt, _ = self._run_load(envelope_block(other), claim_receipt_payload())
        self.assertEqual(code, 1)
        self.assertEqual(receipt["status"], "blocked")

    def test_only_read_only_remote_commands_are_used(self) -> None:
        body = "## 1. 任务目标\n\n" + envelope_block(VALID_ENVELOPE)
        self._run_load(body, claim_receipt_payload())
        calls = read_calls(self.calls)
        self.assertTrue(calls)
        for call in calls:
            self.assertEqual(call[0], "issue")
            self.assertEqual(call[1], "view")
            self.assertNotIn("label", call)
            self.assertNotIn("close", call)
            self.assertNotIn("edit", call)

    def test_mock_platform_reads_local_issue_file(self) -> None:
        issue_file = write_json(
            self.tmp / "local-issue.json",
            {"issue_ref": "#101", "body": envelope_block(VALID_ENVELOPE), "title": "[catalog] 商品最小闭环"},
        )
        write_json(self.claim_path, claim_receipt_payload())
        code, text = run_cli(
            load_issue.main,
            [
                "--project-root", str(self.root),
                "--issue", str(issue_file),
                "--platform", "mock",
                "--claim-receipt", str(self.claim_path),
                "--expected-claimant", "wf-e1-builder",
                "--artifacts-dir", str(self.artifacts),
                "--json",
            ],
        )
        receipt = parse_single_json(text)
        self.assertEqual(code, 0)
        self.assertEqual(receipt["status"], "ok")
        self.assertEqual(receipt["platform"], "mock")
        self.assertEqual(receipt["issue_ref"], "#101")
        self.assertEqual(receipt["required_acs"], "AC-1,AC-2")

    def test_mock_platform_accepts_direct_payload(self) -> None:
        direct = {key: value for key, value in VALID_ENVELOPE.items() if key not in ("docs_anchors", "acceptance_criteria")}
        issue_file = write_json(
            self.tmp / "local-issue-direct.json",
            {
                "plan_key": "CAT-01",
                "issue_ref": "#101",
                "claim_ref": "claim-CAT-01-0001",
                "docs_anchors": ["docs/02-subsystems/catalog/SPEC.md#ddl"],
                "acceptance_criteria": [
                    {"id": "AC-9", "description": "直接载荷", "verify_type": "unit", "command": "go test ./..."}
                ],
                "write_paths": ["internal/catalog/core/"],
                "subsystem_id": "catalog",
                "difficulty_tier": "T2",
                "risk_tags": [],
                "human_gates": [],
            },
        )
        write_json(self.claim_path, claim_receipt_payload())
        code, text = run_cli(
            load_issue.main,
            [
                "--project-root", str(self.root),
                "--issue", str(issue_file),
                "--platform", "mock",
                "--claim-receipt", str(self.claim_path),
                "--expected-claimant", "wf-e1-builder",
                "--artifacts-dir", str(self.artifacts),
                "--json",
            ],
        )
        receipt = parse_single_json(text)
        self.assertEqual(code, 0)
        self.assertEqual(receipt["required_acs"], "AC-9")
        envelope = json.loads(Path(receipt["issue_envelope"]).read_text(encoding="utf-8"))
        self.assertEqual(envelope["docs_anchors"], ["docs/02-subsystems/catalog/SPEC.md#ddl"])
        self.assertEqual(direct["plan_key"], envelope["plan_key"])

    def test_mock_platform_accepts_explicit_envelope_with_markdown_body(self) -> None:
        # mock 平台下 --issue 是本地文件路径，回执必须回写平台侧 Issue 引用。
        issue_file = write_json(
            self.tmp / "local-issue-envelope.json",
            {
                "number": 101,
                "issue_ref": "#101",
                "plan_key": "CAT-01",
                "claim_ref": "external-claim-001",
                "title": "商品上架库存校验",
                "body": LEGACY_MARKDOWN_BODY,
                "envelope": VALID_ENVELOPE,
            },
        )
        write_json(self.claim_path, claim_receipt_payload(claim_ref="external-claim-001"))
        code, text = run_cli(
            load_issue.main,
            [
                "--project-root", str(self.root),
                "--issue", str(issue_file),
                "--platform", "mock",
                "--claim-receipt", str(self.claim_path),
                "--expected-claimant", "wf-e1-builder",
                "--artifacts-dir", str(self.artifacts),
                "--json",
            ],
        )
        receipt = parse_single_json(text)
        self.assertEqual(code, 0)
        self.assertEqual(receipt["required_acs"], "AC-1,AC-2")
        envelope = json.loads(Path(receipt["issue_envelope"]).read_text(encoding="utf-8"))
        self.assertEqual(envelope["write_paths"], ["internal/catalog/core/"])

    def test_gitlab_issue_fetch(self) -> None:
        claim = claim_receipt_payload()
        write_json(self.claim_path, claim)
        config = {
            "responses": {
                "issue view": {
                    "stdout": json.dumps(
                        {
                            "iid": 101,
                            "title": "[catalog] 商品最小闭环",
                            "description": envelope_block(VALID_ENVELOPE),
                            "state": "opened",
                            "web_url": "https://gitlab.com/example/repo/-/issues/101",
                        }
                    ),
                    "returncode": 0,
                }
            }
        }
        with fake_cli_env(self.bin_dir, config, self.calls):
            code, text = run_cli(
                load_issue.main,
                [
                    "--project-root", str(self.root),
                    "--issue", "101",
                    "--platform", "gitlab",
                    "--claim-receipt", str(self.claim_path),
                    "--expected-claimant", "wf-e1-builder",
                    "--artifacts-dir", str(self.artifacts),
                    "--json",
                ],
            )
        receipt = parse_single_json(text)
        self.assertEqual(code, 0)
        self.assertEqual(receipt["platform"], "gitlab")
        self.assertEqual(receipt["required_acs"], "AC-1,AC-2")


# --------------------------------------------------------------------------- #
# 3. slot_manager
# --------------------------------------------------------------------------- #
class TestSlotManager(TempCaseMixin):
    def setUp(self) -> None:
        super().setUp()
        self.root = self.tmp / "repo"
        init_git_repo(self.root)
        self.config_path = write_json(
            self.tmp / "slot-config.json",
            {
                "slot": {
                    "min_id": 1,
                    "max_id": 2,
                    "lease_ttl_seconds": 1800,
                    "worktree_root": ".worktrees",
                    "api_port_base": 18000,
                    "web_port_base": 15000,
                    "database_template": "app_slot_{slot_id}",
                },
                "worktree": {"adapter": "command"},
                "service": {"adapter": "mock"},
                "database": {"adapter": "mock"},
            },
        )

    def _allocate(self, plan_key: str = "CAT-01", branch: str = "feat/CAT-01-minimal") -> tuple[int, dict[str, Any]]:
        code, text = run_cli(
            slot_manager.main,
            [
                "allocate",
                "--project-root", str(self.root),
                "--plan-key", plan_key,
                "--branch", branch,
                "--base-ref", "main",
                "--config", str(self.config_path),
                "--json",
            ],
        )
        return code, parse_single_json(text)

    def _release(self, plan_key: str = "CAT-01", preserve: bool = False) -> tuple[int, dict[str, Any]]:
        argv = [
            "release",
            "--project-root", str(self.root),
            "--plan-key", plan_key,
            "--config", str(self.config_path),
            "--json",
        ]
        if preserve:
            argv.append("--preserve-worktree")
        code, text = run_cli(slot_manager.main, argv)
        return code, parse_single_json(text)

    def test_allocate_derives_ports_and_database(self) -> None:
        code, payload = self._allocate()
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "allocated")
        self.assertEqual(payload["slot_id"], 1)
        self.assertEqual(payload["api_port"], 18001)
        self.assertEqual(payload["web_port"], 15001)
        self.assertEqual(payload["database"], "app_slot_1")
        self.assertTrue(Path(payload["worktree_path"]).is_dir())

    def test_allocate_is_idempotent_per_plan_key(self) -> None:
        _, first = self._allocate()
        _, second = self._allocate()
        self.assertEqual(first["slot_id"], second["slot_id"])
        self.assertTrue(second["reused"])

    def test_conflicting_plan_keys_get_distinct_slots(self) -> None:
        _, first = self._allocate("CAT-01", "feat/CAT-01-minimal")
        _, second = self._allocate("CAT-02", "feat/CAT-02-minimal")
        self.assertNotEqual(first["slot_id"], second["slot_id"])
        self.assertEqual(first["slot_id"], 1)
        self.assertEqual(second["slot_id"], 2)

    def test_slot_exhaustion_is_reported(self) -> None:
        self._allocate("CAT-01", "feat/CAT-01-minimal")
        self._allocate("CAT-02", "feat/CAT-02-minimal")
        code, payload = self._allocate("CAT-03", "feat/CAT-03-minimal")
        self.assertEqual(code, 1)
        self.assertEqual(payload["status"], "failed")
        self.assertTrue(any("槽位耗尽" in message for message in payload["errors"]))

    def test_branch_must_contain_plan_key(self) -> None:
        code, payload = self._allocate("CAT-01", "feat/unrelated")
        self.assertEqual(code, 1)
        self.assertTrue(any("plan_key" in message for message in payload["errors"]))

    def test_release_is_idempotent_and_removes_worktree(self) -> None:
        _, allocated = self._allocate()
        code, released = self._release()
        self.assertEqual(code, 0)
        self.assertEqual(released["status"], "released")
        self.assertEqual(released["cleanup"]["worktree_status"], "removed")
        self.assertFalse(Path(allocated["worktree_path"]).exists())

        code, again = self._release()
        self.assertEqual(code, 0)
        self.assertTrue(again["already_released"])
        self.assertEqual(again["cleanup"]["worktree_status"], "not_created")

    def test_dirty_worktree_is_preserved(self) -> None:
        _, allocated = self._allocate()
        worktree = Path(allocated["worktree_path"])
        (worktree / "dirty.txt").write_text("uncommitted\n", encoding="utf-8")
        code, released = self._release()
        self.assertEqual(code, 0)
        self.assertEqual(released["cleanup"]["worktree_status"], "preserved")
        self.assertTrue(worktree.is_dir())

    def test_preserve_worktree_flag_keeps_clean_worktree(self) -> None:
        _, allocated = self._allocate()
        code, released = self._release(preserve=True)
        self.assertEqual(code, 0)
        self.assertEqual(released["cleanup"]["worktree_status"], "preserved")
        self.assertTrue(Path(allocated["worktree_path"]).is_dir())

    def test_sweep_removes_expired_leases(self) -> None:
        _, allocated = self._allocate()
        registry_path = self.root / ".issue-delivery" / "slots.json"
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        registry["slots"]["CAT-01"]["lease_expires_at"] = "2020-01-01T00:00:00Z"
        write_json(registry_path, registry)

        code, text = run_cli(
            slot_manager.main,
            ["sweep", "--project-root", str(self.root), "--config", str(self.config_path), "--json"],
        )
        payload = parse_single_json(text)
        self.assertEqual(code, 0)
        self.assertEqual(payload["swept_count"], 1)
        self.assertEqual(payload["swept"][0]["plan_key"], "CAT-01")
        self.assertEqual(payload["swept"][0]["reason"], "lease_expired")
        registry_after = json.loads(registry_path.read_text(encoding="utf-8"))
        self.assertNotIn("CAT-01", registry_after["slots"])

    def test_invalid_receipt_is_not_written(self) -> None:
        lease = {
            "plan_key": "cat-01",
            "branch": "feat/cat-01-delivery",
            "slot_id": 1,
            "worktree_path": str(self.tmp / "missing-worktree"),
        }
        result = {
            "slot_id": 1,
            "cleanup": {
                "runtime_released": True,
                "ports_released": True,
                "database_released": True,
                "worktree_status": "not_created",
            },
            "warnings": [],
        }
        slot_manager._update_delivery_receipt(lease, result, self.tmp / ".artifacts", "wait_human")
        receipt = self.tmp / ".artifacts" / "cat-01" / "delivery-receipt.json"
        self.assertFalse(receipt.exists())
        self.assertTrue(any("Schema 校验" in warning for warning in result["warnings"]))

    def test_status_lists_leases(self) -> None:
        self._allocate()
        code, text = run_cli(
            slot_manager.main,
            ["status", "--project-root", str(self.root), "--json"],
        )
        payload = parse_single_json(text)
        self.assertEqual(code, 0)
        self.assertEqual(payload["active"], 1)
        self.assertEqual(payload["leases"][0]["plan_key"], "CAT-01")


# --------------------------------------------------------------------------- #
# 4. run_checks
# --------------------------------------------------------------------------- #
class TestRunChecks(TempCaseMixin):
    def setUp(self) -> None:
        super().setUp()
        self.root = self.tmp / "worktree"
        self.root.mkdir(parents=True, exist_ok=True)
        self.envelope_path = write_json(self.tmp / "issue-envelope.json", VALID_ENVELOPE)

    def _run(self, config: dict[str, Any], mode: str = "static", plan_key: str = "CAT-01", slot_id: int = 0) -> tuple[int, dict[str, Any]]:
        write_json(self.root / ".issue-delivery.json", config)
        code, text = run_cli(
            run_checks.main,
            [
                "--project-root", str(self.root),
                "--issue-envelope", str(self.envelope_path),
                "--mode", mode,
                "--plan-key", plan_key,
                "--slot-id", str(slot_id),
                "--json",
            ],
        )
        return code, parse_single_json(text)

    def test_mock_adapter_runs_configured_commands(self) -> None:
        code, payload = self._run(
            {
                "adapter": "mock",
                "commands": {"static": [["go", "build", "./..."], ["go", "vet", "./..."]]},
            }
        )
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(len(payload["commands"]), 2)
        self.assertEqual(payload["commands"][0]["argv"], ["go", "build", "./..."])

    def test_fail_fast_stops_after_first_failure(self) -> None:
        code, payload = self._run(
            {
                "adapter": "mock",
                "commands": {"static": [["echo", "ok"], ["boom"], ["echo", "never"]]},
                "mock": {"fail_patterns": ["boom"]},
            }
        )
        self.assertEqual(code, 1)
        self.assertEqual(payload["status"], "failed")
        self.assertEqual(len(payload["commands"]), 2)
        self.assertEqual(payload["failed_command"]["argv"], ["boom"])
        self.assertIsNone(payload["failed_command"] and None)

    def test_local_real_process_adapter(self) -> None:
        code, payload = self._run(
            {
                "adapter": "command",
                "commands": {
                    "static": [[sys.executable, "-c", "print('hello-wf-e1')"]],
                },
            }
        )
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "ok")
        self.assertIn("hello-wf-e1", payload["commands"][0]["stdout"])

    def test_local_real_process_failure_is_reported(self) -> None:
        code, payload = self._run(
            {
                "adapter": "command",
                "commands": {"static": [[sys.executable, "-c", "import sys; sys.exit(3)"]]},
            }
        )
        self.assertEqual(code, 1)
        self.assertEqual(payload["commands"][0]["returncode"], 3)

    def test_commands_are_never_executed_through_a_shell(self) -> None:
        code, payload = self._run(
            {
                "adapter": "command",
                "commands": {
                    "static": [[sys.executable, "-c", "import sys; print(sys.argv[1])", "$(echo pwned) && echo x"]],
                },
            }
        )
        self.assertEqual(code, 0)
        self.assertIn("$(echo pwned) && echo x", payload["commands"][0]["stdout"])
        self.assertNotIn("pwned\n", payload["commands"][0]["stdout"].replace("$(echo pwned) && echo x", ""))

    def test_acceptance_mode_falls_back_to_envelope_commands(self) -> None:
        code, payload = self._run(
            {"adapter": "mock", "commands": {}},
            mode="acceptance",
        )
        self.assertEqual(code, 0)
        self.assertEqual(len(payload["commands"]), 2)
        self.assertEqual(payload["commands"][0]["argv"][0], "go")

    def test_plan_key_mismatch_is_rejected(self) -> None:
        code, payload = self._run({"adapter": "mock", "commands": {}}, plan_key="CAT-99")
        self.assertEqual(code, 1)
        self.assertTrue(any("不一致" in message for message in payload["errors"]))

    def test_alternate_config_shape_is_normalized(self) -> None:
        """兼容 ``checks`` / ``runtime.adapter`` / ``slot.min`` 等另一种配置命名。"""
        code, payload = self._run(
            {
                "version": 1,
                "slot": {"min": 0, "max": 3, "apiBasePort": 18000, "webBasePort": 15000},
                "runtime": {"adapter": "mock"},
                "checks": {"static": [["python3", "-c", "print('static ok')"]]},
            }
        )
        self.assertEqual(code, 0)
        self.assertEqual(payload["adapter"], "mock")
        self.assertEqual(len(payload["commands"]), 1)
        self.assertEqual(payload["commands"][0]["argv"][0], "python3")

    def test_missing_config_is_reported(self) -> None:
        code, text = run_cli(
            run_checks.main,
            [
                "--project-root", str(self.root),
                "--issue-envelope", str(self.envelope_path),
                "--mode", "static",
                "--plan-key", "CAT-01",
                "--json",
            ],
        )
        payload = parse_single_json(text)
        self.assertEqual(code, 1)
        self.assertTrue(payload["errors"])

    def test_slot_id_is_forwarded_to_ports_and_database(self) -> None:
        code, payload = self._run(
            {
                "adapter": "command",
                "commands": {
                    "static": [[sys.executable, "-c", "import os; print(os.environ['SLOT_ID'], os.environ['API_PORT'], os.environ['WEB_PORT'], os.environ['DATABASE_NAME'])"]],
                },
            },
            slot_id=7,
        )
        self.assertEqual(code, 0)
        self.assertIn("7 18007 15007 app_slot_7", payload["commands"][0]["stdout"])

    def test_environment_placeholders_are_expanded(self) -> None:
        code, payload = self._run(
            {
                "adapter": "command",
                "commands": {
                    "static": [[sys.executable, "-c", "import os; print(os.environ['API_PORT'], os.environ['DATABASE_NAME'])"]],
                },
                "env": {"DATABASE_NAME": "{database}"},
            }
        )
        self.assertEqual(code, 0)
        self.assertIn("18000 app_slot_0", payload["commands"][0]["stdout"])


# --------------------------------------------------------------------------- #
# 5. validate_write_scope
# --------------------------------------------------------------------------- #
class TestValidateWriteScope(TempCaseMixin):
    def setUp(self) -> None:
        super().setUp()
        self.root = self.tmp / "repo"
        init_git_repo(self.root)
        self.envelope_path = write_json(self.tmp / "issue-envelope.json", VALID_ENVELOPE)

    def _run(self, role: str) -> tuple[int, dict[str, Any]]:
        code, text = run_cli(
            validate_write_scope.main,
            [
                "--project-root", str(self.root),
                "--issue-envelope", str(self.envelope_path),
                "--role", role,
                "--base-ref", "main",
                "--json",
            ],
        )
        return code, parse_single_json(text)

    def test_builder_inside_write_paths_is_allowed(self) -> None:
        target = self.root / "internal" / "catalog" / "core" / "entity.go"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("package core\n", encoding="utf-8")
        code, payload = self._run("builder")
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "ok")
        self.assertIn("internal/catalog/core/entity.go", payload["allowed_files"])

    def test_builder_outside_write_paths_fails(self) -> None:
        target = self.root / "internal" / "order" / "entity.go"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("package order\n", encoding="utf-8")
        code, payload = self._run("builder")
        self.assertEqual(code, 1)
        self.assertEqual(payload["status"], "failed")
        self.assertTrue(payload["violations"])

    def test_builder_touching_tests_is_a_red_line(self) -> None:
        target = self.root / "tests" / "api" / "catalog" / "product_test.go"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("package catalog\n", encoding="utf-8")
        code, payload = self._run("builder")
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "red_line")

    def test_builder_touching_docs_is_a_red_line(self) -> None:
        target = self.root / "docs" / "02-subsystems" / "catalog" / "SPEC.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("# spec\n", encoding="utf-8")
        code, payload = self._run("builder")
        self.assertEqual(code, 2)

    def test_tester_may_write_tests_only(self) -> None:
        target = self.root / "tests" / "e2e" / "catalog" / "product-publish.spec.ts"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("test('x', async () => {});\n", encoding="utf-8")
        code, payload = self._run("tester")
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "ok")

    def test_tester_touching_business_code_is_a_red_line(self) -> None:
        target = self.root / "internal" / "catalog" / "core" / "entity.go"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("package core\n", encoding="utf-8")
        code, payload = self._run("tester")
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "red_line")

    def test_artifacts_dir_is_always_allowed(self) -> None:
        target = self.root / ".artifacts" / "CAT-01" / "evidence-pack.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("{}\n", encoding="utf-8")
        code, payload = self._run("builder")
        self.assertEqual(code, 0)
        self.assertIn(".artifacts/CAT-01/evidence-pack.json", payload["allowed_files"])

    def test_glob_semantics_match_go_scope(self) -> None:
        self.assertTrue(validate_write_scope.path_matches_scope("internal/catalog/core/a.go", "internal/catalog/core/"))
        self.assertFalse(validate_write_scope.path_matches_scope("internal/catalog/core", "internal/catalog/core/"))
        self.assertFalse(validate_write_scope.path_matches_scope("internal/catalog/other/a.go", "internal/catalog/core/"))
        self.assertTrue(validate_write_scope.path_matches_scope("internal/catalog/core/a.go", "internal/catalog/**"))
        self.assertTrue(validate_write_scope.path_matches_scope("internal/catalog/core/a.go", "internal/*/core/a.go"))
        self.assertFalse(validate_write_scope.path_matches_scope("internal/catalog/core/a.go", "internal/*/other/a.go"))


# --------------------------------------------------------------------------- #
# 6. validate_migrations
# --------------------------------------------------------------------------- #
class TestValidateMigrations(TempCaseMixin):
    def setUp(self) -> None:
        super().setUp()
        self.root = self.tmp / "repo"
        init_git_repo(self.root)
        self.migrations = self.root / "migrations"

    def _write(self, name: str, content: str) -> None:
        self.migrations.mkdir(parents=True, exist_ok=True)
        (self.migrations / name).write_text(content, encoding="utf-8")

    def _run(self) -> tuple[int, dict[str, Any]]:
        code, text = run_cli(
            validate_migrations.main,
            ["--project-root", str(self.root), "--base-ref", "main", "--json"],
        )
        return code, parse_single_json(text)

    def test_timestamped_additive_migration_passes(self) -> None:
        self._write("20260101120000_add_order_note.sql", "ALTER TABLE orders ADD COLUMN note TEXT;\n")
        code, payload = self._run()
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["migrations"][0]["kind"], "expand")

    def test_missing_timestamp_prefix_fails(self) -> None:
        self._write("001_init.sql", "CREATE TABLE orders (id INT);\n")
        code, payload = self._run()
        self.assertEqual(code, 1)
        self.assertEqual(payload["status"], "failed")
        self.assertEqual(payload["violations"][0]["code"], "timestamp_prefix")

    def test_timestamp_collision_fails(self) -> None:
        self._write("20260101120000_a.sql", "CREATE TABLE a (id INT);\n")
        self._write("20260101120000_b.sql", "CREATE TABLE b (id INT);\n")
        code, payload = self._run()
        self.assertEqual(code, 1)
        self.assertTrue(any(item["code"] == "timestamp_collision" for item in payload["violations"]))

    def test_destructive_ddl_without_expand_is_a_red_line(self) -> None:
        self._write("20260102120000_drop_order_note.sql", "ALTER TABLE orders DROP COLUMN note;\n")
        code, payload = self._run()
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "red_line")
        self.assertEqual(payload["violations"][0]["code"], "destructive_without_expand")

    def test_expand_and_contract_pair_passes(self) -> None:
        self._write("20260101120000_add_order_note.sql", "ALTER TABLE orders ADD COLUMN note TEXT;\n")
        self._write("20260102120000_drop_order_note.sql", "ALTER TABLE orders DROP COLUMN note;\n")
        code, payload = self._run()
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "ok")

    def test_contract_without_matching_expand_object_is_a_red_line(self) -> None:
        self._write("20260101120000_add_other.sql", "ALTER TABLE invoices ADD COLUMN note TEXT;\n")
        self._write("20260102120000_drop_order_note.sql", "ALTER TABLE orders DROP COLUMN note;\n")
        code, payload = self._run()
        self.assertEqual(code, 2)

    def test_migrations_absent_is_ok(self) -> None:
        code, payload = self._run()
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "ok")


# --------------------------------------------------------------------------- #
# 7. validate_artifacts
# --------------------------------------------------------------------------- #
class TestValidateArtifacts(TempCaseMixin):
    def setUp(self) -> None:
        super().setUp()
        self.root = self.tmp / "worktree"
        self.root.mkdir(parents=True, exist_ok=True)
        self.trace = self.root / "trace.zip"
        self.trace.write_bytes(b"PK\x03\x04fake")
        self.screenshot = self.root / "failure.png"
        self.screenshot.write_bytes(b"\x89PNG fake")

    def _run(self, kind: str, path: Path, plan_key: str = "CAT-01") -> tuple[int, dict[str, Any]]:
        code, text = run_cli(
            validate_artifacts.main,
            [
                "--project-root", str(self.root),
                "--kind", kind,
                "--path", str(path),
                "--plan-key", plan_key,
                "--json",
            ],
        )
        return code, parse_single_json(text)

    def test_valid_claim_receipt(self) -> None:
        path = write_json(self.tmp / "claim.json", claim_receipt_payload())
        code, payload = self._run("claim", path)
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "valid")

    def test_invalid_claim_receipt(self) -> None:
        path = write_json(self.tmp / "claim.json", claim_receipt_payload(status="open"))
        code, payload = self._run("claim", path)
        self.assertEqual(code, 1)
        self.assertEqual(payload["status"], "invalid")

    def _evidence_payload(self) -> dict[str, Any]:
        return {
            "plan_key": "CAT-01",
            "round": 1,
            "ac_id": "AC-1",
            "test_file": "tests/e2e/catalog/product-publish.spec.ts",
            "test_name": "rejects publishing product when stock is zero",
            "repro_command": "npx playwright test --grep @ac:CAT-01:AC-1",
            "expected": "HTTP 422 with code STOCK_ZERO",
            "actual": "HTTP 200 and status changed to PUBLISHED",
            "artifacts": {
                "playwright_trace": str(self.trace),
                "screenshot": str(self.screenshot),
                "console_errors": ["boom"],
                "failed_http": [{"method": "POST", "url": "/api/v1/products/42/publish", "status": 200}],
                "server_log_window": "server-142010-142025.log",
            },
        }

    def test_valid_evidence_pack_with_fingerprint(self) -> None:
        path = write_json(self.tmp / "evidence-pack.json", self._evidence_payload())
        code, payload = self._run("evidence", path)
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "valid")
        self.assertTrue(payload["fingerprint"])
        self.assertEqual(len(payload["fingerprint"]), 64)

    def test_fingerprint_is_stable_and_whitespace_normalized(self) -> None:
        base = self._evidence_payload()
        first = write_json(self.tmp / "e1.json", base)
        second_payload = json.loads(json.dumps(base))
        second_payload["expected"] = "HTTP 422   with code\n  STOCK_ZERO"
        second = write_json(self.tmp / "e2.json", second_payload)
        _, first_payload = self._run("evidence", first)
        _, second_payload_out = self._run("evidence", second)
        self.assertEqual(first_payload["fingerprint"], second_payload_out["fingerprint"])

        changed = json.loads(json.dumps(base))
        changed["actual"] = "HTTP 500"
        third = write_json(self.tmp / "e3.json", changed)
        _, third_payload = self._run("evidence", third)
        self.assertNotEqual(first_payload["fingerprint"], third_payload["fingerprint"])

    def test_evidence_pack_missing_artifact_file_is_a_red_line(self) -> None:
        payload = self._evidence_payload()
        payload["artifacts"]["screenshot"] = str(self.root / "missing.png")
        path = write_json(self.tmp / "evidence-pack.json", payload)
        code, result = self._run("evidence", path)
        self.assertEqual(code, 2)
        self.assertEqual(result["status"], "invalid")

    def test_valid_repair_contract(self) -> None:
        payload = {
            "plan_key": "CAT-01",
            "investigation_round": 1,
            "verdict": "implementation_defect",
            "root_cause": "PublishCommandHandler skips stock validation.",
            "docs_anchor_refs": ["docs/02-subsystems/catalog/SPEC.md#state-commands"],
            "evidence_refs": ["internal/catalog/command/publish.go:74-92"],
            "minimal_fix_scope": {
                "allowed_files": ["internal/catalog/command/publish.go"],
                "required_behavior": "Enforce stock > 0 before transition.",
                "do_not_touch": ["tests/"],
            },
            "reverify_command": "go test ./internal/catalog/command/...",
        }
        path = write_json(self.tmp / "repair.json", payload)
        code, result = self._run("repair", path)
        self.assertEqual(code, 0)
        self.assertEqual(result["status"], "valid")

    def test_invalid_repair_contract_round(self) -> None:
        payload = {
            "plan_key": "CAT-01",
            "investigation_round": 3,
            "verdict": "implementation_defect",
            "root_cause": "x",
            "docs_anchor_refs": [],
            "evidence_refs": [],
            "minimal_fix_scope": {"allowed_files": [], "required_behavior": "y", "do_not_touch": []},
            "reverify_command": "go test ./...",
        }
        path = write_json(self.tmp / "repair.json", payload)
        code, result = self._run("repair", path)
        self.assertEqual(code, 1)

    def test_valid_test_diff_justification(self) -> None:
        payload = {
            "rows": [
                {
                    "test_file": "tests/e2e/catalog/product-publish.spec.ts",
                    "modified_test": "publishes draft product",
                    "docs_anchor": "docs/02-subsystems/catalog/SPEC.md#state-commands",
                    "reason_type": "spec_change",
                    "justification": "规格更新为库存=0 禁止上架",
                }
            ]
        }
        path = write_json(self.tmp / "justification.json", payload)
        code, result = self._run("justification", path)
        self.assertEqual(code, 0)
        self.assertEqual(result["status"], "valid")

    def test_justification_outside_tests_is_rejected(self) -> None:
        payload = {
            "rows": [
                {
                    "test_file": "internal/catalog/core/entity.go",
                    "modified_test": "x",
                    "docs_anchor": "docs/x.md#a",
                    "reason_type": "spec_change",
                    "justification": "y",
                }
            ]
        }
        path = write_json(self.tmp / "justification.json", payload)
        code, result = self._run("justification", path)
        self.assertEqual(code, 1)

    def test_valid_delivery_receipt(self) -> None:
        payload = {
            "status": "pr_opened",
            "plan_key": "CAT-01",
            "issue_ref": "#101",
            "claim_ref": "claim-CAT-01-0001",
            "branch": "feat/CAT-01-minimal",
            "slot_id": 1,
            "artifacts_dir": str(self.tmp / ".artifacts" / "CAT-01"),
            "pr_url": "https://github.com/example/repo/pull/12",
            "cleanup": {
                "runtime_released": True,
                "ports_released": True,
                "database_released": True,
                "worktree_status": "removed",
            },
        }
        path = write_json(self.tmp / "delivery-receipt.json", payload)
        code, result = self._run("receipt", path)
        self.assertEqual(code, 0)
        self.assertEqual(result["status"], "valid")

    def test_plan_key_mismatch_is_rejected(self) -> None:
        path = write_json(self.tmp / "claim.json", claim_receipt_payload())
        code, result = self._run("claim", path, plan_key="CAT-99")
        self.assertEqual(code, 1)
        self.assertTrue(result["errors"])


# --------------------------------------------------------------------------- #
# 8. publish_pr
# --------------------------------------------------------------------------- #
class TestPublishPr(TempCaseMixin):
    def setUp(self) -> None:
        super().setUp()
        self.root = self.tmp / "repo"
        init_git_repo(self.root)
        self.artifacts = self.tmp / ".artifacts"
        self.envelope_path = write_json(self.tmp / "issue-envelope.json", VALID_ENVELOPE)
        self.bin_dir = self.tmp / "bin"
        self.calls = self.tmp / "calls.log"

    def _publish(self, config: dict[str, Any], extra: list[str] | None = None) -> tuple[int, dict[str, Any]]:
        with fake_cli_env(self.bin_dir, config, self.calls):
            argv = [
                "--project-root", str(self.root),
                "--issue-envelope", str(self.envelope_path),
                "--branch", "feat/CAT-01-minimal",
                "--base-ref", "main",
                "--platform", "github",
                "--plan-key", "CAT-01",
                "--artifacts-dir", str(self.artifacts),
                "--json",
            ]
            argv.extend(extra or [])
            code, text = run_cli(publish_pr.main, argv)
        return code, parse_single_json(text)

    def test_smoke_mode_makes_no_remote_calls(self) -> None:
        code, payload = self._publish({"responses": {"pr create": {"stdout": "https://should-not-happen/pull/1"}}}, ["--smoke"])
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "pr_opened")
        self.assertTrue(payload["smoke"])
        self.assertEqual(payload["pr_url"], "https://smoke.invalid/pr/CAT-01")
        self.assertEqual(read_calls(self.calls), [])

    def test_smoke_mode_writes_delivery_receipt(self) -> None:
        self._publish({}, ["--smoke"])
        receipt_path = self.artifacts / "CAT-01" / "delivery-receipt.json"
        self.assertTrue(receipt_path.is_file())
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        self.assertEqual(receipt["status"], "pr_opened")
        self.assertEqual(receipt["plan_key"], "CAT-01")

    def test_markdown_justification_is_loaded(self) -> None:
        plan_dir = self.artifacts / "CAT-01"
        plan_dir.mkdir(parents=True, exist_ok=True)
        (plan_dir / "test-diff-justification.md").write_text(
            "<!-- test-diff-justification -->\n"
            "| test_file | modified_test | docs_anchor | reason_type | justification |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| tests/api/catalog/publish_test.go | publish | docs/SPEC.md#publish | spec_change | 新规格 |\n"
            "<!-- /test-diff-justification -->\n",
            encoding="utf-8",
        )
        payload = publish_pr._load_justification(plan_dir)
        self.assertIsInstance(payload, dict)
        self.assertEqual(payload["rows"][0]["test_file"], "tests/api/catalog/publish_test.go")

    def test_mock_platform_with_smoke_returns_fake_url(self) -> None:
        with fake_cli_env(self.bin_dir, {}, self.calls):
            code, text = run_cli(
                publish_pr.main,
                [
                    "--project-root", str(self.root),
                    "--issue-envelope", str(self.envelope_path),
                    "--branch", "feat/CAT-01-minimal",
                    "--base-ref", "main",
                    "--platform", "mock",
                    "--plan-key", "CAT-01",
                    "--artifacts-dir", str(self.artifacts),
                    "--smoke",
                    "--json",
                ],
            )
        payload = parse_single_json(text)
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "pr_opened")
        self.assertTrue(payload["pr_url"].startswith("https://"))
        self.assertEqual(read_calls(self.calls), [])

    def test_mock_platform_never_writes_to_remote(self) -> None:
        with fake_cli_env(self.bin_dir, {}, self.calls):
            code, text = run_cli(
                publish_pr.main,
                [
                    "--project-root", str(self.root),
                    "--issue-envelope", str(self.envelope_path),
                    "--branch", "feat/CAT-01-minimal",
                    "--base-ref", "main",
                    "--platform", "mock",
                    "--plan-key", "CAT-01",
                    "--artifacts-dir", str(self.artifacts),
                    "--json",
                ],
            )
        payload = parse_single_json(text)
        self.assertEqual(code, 0)
        self.assertEqual(payload["pr_url"], "https://mock.invalid/pr/CAT-01")
        self.assertEqual(read_calls(self.calls), [])

    def test_existing_pr_is_reused_idempotently(self) -> None:
        config = {
            "responses": {
                "pr list": {
                    "stdout": json.dumps(
                        [
                            {
                                "number": 12,
                                "url": "https://github.com/example/repo/pull/12",
                                "state": "OPEN",
                                "headRefName": "feat/CAT-01-minimal",
                                "title": "[catalog] 商品最小闭环",
                                "body": "Plan Key: CAT-01",
                            }
                        ]
                    )
                }
            }
        }
        code, payload = self._publish(config)
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "pr_opened")
        self.assertTrue(payload["reused"])
        self.assertEqual(payload["pr_url"], "https://github.com/example/repo/pull/12")
        calls = read_calls(self.calls)
        self.assertTrue(all(call[:2] != ["pr", "create"] for call in calls))

    def test_conflicting_pr_for_same_plan_key_is_a_red_line(self) -> None:
        config = {
            "responses": {
                "pr list": {
                    "stdout": json.dumps(
                        [
                            {
                                "number": 9,
                                "url": "https://github.com/example/repo/pull/9",
                                "state": "OPEN",
                                "headRefName": "feat/CAT-01-other",
                                "title": "[catalog] 商品最小闭环",
                                "body": "Plan Key: CAT-01",
                            }
                        ]
                    )
                }
            }
        }
        code, payload = self._publish(config)
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "red_line")

    def test_branch_without_plan_key_is_rejected(self) -> None:
        with fake_cli_env(self.bin_dir, {}, self.calls):
            code, text = run_cli(
                publish_pr.main,
                [
                    "--project-root", str(self.root),
                    "--issue-envelope", str(self.envelope_path),
                    "--branch", "feat/unrelated",
                    "--base-ref", "main",
                    "--platform", "github",
                    "--plan-key", "CAT-01",
                    "--artifacts-dir", str(self.artifacts),
                    "--json",
                ],
            )
        payload = parse_single_json(text)
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "red_line")

    def test_pr_creation_pushes_to_fake_remote(self) -> None:
        remote = self.tmp / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", str(remote)], capture_output=True, shell=False)
        git(self.root, "remote", "add", "origin", str(remote))
        git(self.root, "checkout", "-q", "-b", "feat/CAT-01-minimal")
        (self.root / "feature.txt").write_text("feature\n", encoding="utf-8")
        git(self.root, "add", ".")
        git(self.root, "commit", "-q", "-m", "feat")

        config = {
            "responses": {
                "pr list": {"stdout": "[]"},
                "pr create": {"stdout": "https://github.com/example/repo/pull/42\n"},
            }
        }
        code, payload = self._publish(config)
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "pr_opened")
        self.assertEqual(payload["pr_url"], "https://github.com/example/repo/pull/42")
        self.assertFalse(payload["reused"])
        calls = read_calls(self.calls)
        self.assertTrue(any(call[:2] == ["pr", "create"] for call in calls))
        # 绝不 merge
        self.assertFalse(any("merge" in part.lower() for call in calls for part in call))

    def test_gitlab_mr_creation(self) -> None:
        remote = self.tmp / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", str(remote)], capture_output=True, shell=False)
        git(self.root, "remote", "add", "origin", str(remote))
        git(self.root, "checkout", "-q", "-b", "feat/CAT-01-minimal")
        (self.root / "feature.txt").write_text("feature\n", encoding="utf-8")
        git(self.root, "add", ".")
        git(self.root, "commit", "-q", "-m", "feat")

        config = {
            "responses": {
                "mr list": {"stdout": "[]"},
                "mr create": {"stdout": "https://gitlab.com/example/repo/-/merge_requests/7\n"},
            }
        }
        with fake_cli_env(self.bin_dir, config, self.calls):
            code, text = run_cli(
                publish_pr.main,
                [
                    "--project-root", str(self.root),
                    "--issue-envelope", str(self.envelope_path),
                    "--branch", "feat/CAT-01-minimal",
                    "--base-ref", "main",
                    "--platform", "gitlab",
                    "--plan-key", "CAT-01",
                    "--artifacts-dir", str(self.artifacts),
                    "--json",
                ],
            )
        payload = parse_single_json(text)
        self.assertEqual(code, 0)
        self.assertEqual(payload["pr_url"], "https://gitlab.com/example/repo/-/merge_requests/7")


# --------------------------------------------------------------------------- #
# 9. 端到端
# --------------------------------------------------------------------------- #
class TestEndToEnd(TempCaseMixin):
    def setUp(self) -> None:
        super().setUp()
        self.root = self.tmp / "repo"
        init_git_repo(self.root)
        self.artifacts = self.tmp / ".artifacts"
        self.bin_dir = self.tmp / "bin"
        self.calls = self.tmp / "calls.log"
        self.claim_path = write_json(self.tmp / "claim.json", claim_receipt_payload())

    def test_wait_human_release_creates_receipt(self) -> None:
        config_path = write_json(
            self.root / ".issue-delivery.json",
            {
                "adapter": "mock",
                "commands": {"static": []},
                "slot": {"min_id": 1, "max_id": 2, "worktree_root": ".worktrees"},
                "worktree": {"adapter": "command"},
                "service": {"adapter": "mock"},
                "database": {"adapter": "mock"},
            },
        )
        code, text = run_cli(
            slot_manager.main,
            [
                "allocate",
                "--project-root", str(self.root),
                "--plan-key", "CAT-01",
                "--branch", "feat/cat-01-delivery",
                "--base-ref", "main",
                "--config", str(config_path),
                "--artifacts-dir", str(self.artifacts),
                "--json",
            ],
        )
        allocated = parse_single_json(text)
        self.assertEqual(code, 0, text)
        write_json(
            self.artifacts / "CAT-01" / "issue.json",
            {
                "issue_ref": "#101",
                "claim_receipt": {"claim_ref": "claim-CAT-01-0001"},
            },
        )

        code, text = run_cli(
            slot_manager.main,
            [
                "release",
                "--project-root", str(self.root),
                "--plan-key", "CAT-01",
                "--config", str(config_path),
                "--artifacts-dir", str(self.artifacts),
                "--receipt-status", "wait_human",
                "--preserve-worktree",
                "--json",
            ],
        )
        self.assertEqual(code, 0, text)
        receipt = json.loads((self.artifacts / "CAT-01" / "delivery-receipt.json").read_text(encoding="utf-8"))
        receipt_schema = json.loads((SCHEMA_DIR / "delivery-receipt.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(json_schema.validate_instance(receipt, receipt_schema), [])
        self.assertEqual(receipt["status"], "wait_human")
        self.assertEqual(receipt["slot_id"], allocated["slot_id"])
        self.assertEqual(receipt["cleanup"]["worktree_status"], "preserved")
        self.assertTrue(receipt["cleanup"]["runtime_released"])
        self.assertTrue(receipt["cleanup"]["ports_released"])
        self.assertTrue(receipt["cleanup"]["database_released"])

    def test_full_delivery_loop(self) -> None:
        body = "## 1. 任务目标\n\n" + envelope_block(VALID_ENVELOPE)
        fake_config = {
            "responses": {
                "issue view": {"stdout": github_issue_payload(body), "returncode": 0},
                "pr list": {"stdout": "[]"},
                "pr create": {"stdout": "https://github.com/example/repo/pull/77\n"},
            }
        }

        # --- Phase 0: 领单装载 ---
        with fake_cli_env(self.bin_dir, fake_config, self.calls):
            code, text = run_cli(
                load_issue.main,
                [
                    "--project-root", str(self.root),
                    "--issue", "#101",
                    "--platform", "github",
                    "--claim-receipt", str(self.claim_path),
                    "--expected-claimant", "wf-e1-builder",
                    "--artifacts-dir", str(self.artifacts),
                    "--json",
                ],
            )
        loaded = parse_single_json(text)
        self.assertEqual(code, 0)
        self.assertEqual(loaded["status"], "ok")
        envelope_path = Path(loaded["issue_envelope"])

        # --- Phase 0: 槽位分配 ---
        config_path = write_json(
            self.root / ".issue-delivery.json",
            {
                "adapter": "mock",
                "commands": {"static": [["go", "build", "./..."]]},
                "slot": {"min_id": 1, "max_id": 2, "worktree_root": ".worktrees"},
                "worktree": {"adapter": "command"},
                "service": {"adapter": "mock"},
                "database": {"adapter": "mock"},
            },
        )
        code, text = run_cli(
            slot_manager.main,
            [
                "allocate",
                "--project-root", str(self.root),
                "--plan-key", "CAT-01",
                "--branch", "feat/CAT-01-minimal",
                "--base-ref", "main",
                "--config", str(config_path),
                "--artifacts-dir", str(self.artifacts),
                "--json",
            ],
        )
        allocated = parse_single_json(text)
        self.assertEqual(code, 0, text)
        self.assertEqual(allocated["slot_id"], 1)
        self.assertEqual(allocated["api_port"], 18001)
        worktree = Path(allocated["worktree_path"])

        # --- Phase 1: 静态底线 ---
        code, text = run_cli(
            run_checks.main,
            [
                "--project-root", str(worktree),
                "--issue-envelope", str(envelope_path),
                "--mode", "static",
                "--plan-key", "CAT-01",
                "--slot-id", str(allocated["slot_id"]),
                "--config", str(config_path),
                "--json",
            ],
        )
        checks = parse_single_json(text)
        self.assertEqual(code, 0, text)
        self.assertEqual(checks["status"], "ok")

        # --- Phase 1: 写入范围 + 迁移门禁 ---
        target = worktree / "internal" / "catalog" / "core" / "entity.go"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("package core\n", encoding="utf-8")
        code, text = run_cli(
            validate_write_scope.main,
            [
                "--project-root", str(worktree),
                "--issue-envelope", str(envelope_path),
                "--role", "builder",
                "--base-ref", "main",
                "--json",
            ],
        )
        scope = parse_single_json(text)
        self.assertEqual(code, 0)
        self.assertEqual(scope["status"], "ok")

        code, text = run_cli(
            validate_migrations.main,
            ["--project-root", str(worktree), "--base-ref", "main", "--json"],
        )
        migrations = parse_single_json(text)
        self.assertEqual(code, 0)

        # --- Phase 2: 证据包校验 ---
        evidence_dir = self.artifacts / "CAT-01" / "r1"
        evidence_dir.mkdir(parents=True, exist_ok=True)
        trace = evidence_dir / "trace.zip"
        trace.write_bytes(b"PK\x03\x04fake")
        screenshot = evidence_dir / "failure.png"
        screenshot.write_bytes(b"\x89PNG fake")
        evidence_path = write_json(
            evidence_dir / "evidence-pack.json",
            {
                "plan_key": "CAT-01",
                "round": 1,
                "ac_id": "AC-1",
                "test_file": "tests/e2e/catalog/product-publish.spec.ts",
                "test_name": "rejects publishing product when stock is zero",
                "repro_command": "npx playwright test --grep @ac:CAT-01:AC-1",
                "expected": "HTTP 422 with code STOCK_ZERO",
                "actual": "HTTP 200 and status changed to PUBLISHED",
                "artifacts": {
                    "playwright_trace": str(trace),
                    "screenshot": str(screenshot),
                    "console_errors": ["boom"],
                    "failed_http": [{"method": "POST", "url": "/api/v1/products/42/publish", "status": 200}],
                    "server_log_window": "server.log",
                },
            },
        )
        code, text = run_cli(
            validate_artifacts.main,
            [
                "--project-root", str(worktree),
                "--kind", "evidence",
                "--path", str(evidence_path),
                "--plan-key", "CAT-01",
                "--json",
            ],
        )
        evidence = parse_single_json(text)
        self.assertEqual(code, 0)
        self.assertEqual(evidence["status"], "valid")
        self.assertTrue(evidence["fingerprint"])

        # --- Phase 4: 推送 PR（fake 远端） ---
        remote = self.tmp / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", str(remote)], capture_output=True, shell=False)
        git(worktree, "remote", "add", "origin", str(remote))
        git(worktree, "checkout", "-q", "feat/CAT-01-minimal")
        git(worktree, "add", ".")
        git(worktree, "commit", "-q", "-m", "feat")
        with fake_cli_env(self.bin_dir, fake_config, self.calls):
            code, text = run_cli(
                publish_pr.main,
                [
                    "--project-root", str(worktree),
                    "--issue-envelope", str(envelope_path),
                    "--branch", "feat/CAT-01-minimal",
                    "--base-ref", "main",
                    "--platform", "github",
                    "--plan-key", "CAT-01",
                    "--artifacts-dir", str(self.artifacts),
                    "--json",
                ],
            )
        published = parse_single_json(text)
        self.assertEqual(code, 0)
        self.assertEqual(published["status"], "pr_opened")
        self.assertEqual(published["pr_url"], "https://github.com/example/repo/pull/77")
        self.assertEqual(published["slot_id"], 1)

        # --- 交付回执校验 ---
        receipt_path = self.artifacts / "CAT-01" / "delivery-receipt.json"
        self.assertTrue(receipt_path.is_file())
        receipt_before_release = json.loads(receipt_path.read_text(encoding="utf-8"))
        self.assertEqual(receipt_before_release["slot_id"], 1)
        code, text = run_cli(
            validate_artifacts.main,
            [
                "--project-root", str(worktree),
                "--kind", "receipt",
                "--path", str(receipt_path),
                "--plan-key", "CAT-01",
                "--json",
            ],
        )
        self.assertEqual(code, 0)
        self.assertEqual(parse_single_json(text)["status"], "valid")

        # --- Phase 4: 释放槽位 ---
        code, text = run_cli(
            slot_manager.main,
            [
                "release",
                "--project-root", str(self.root),
                "--plan-key", "CAT-01",
                "--config", str(config_path),
                "--artifacts-dir", str(self.artifacts),
                "--json",
            ],
        )
        released = parse_single_json(text)
        self.assertEqual(code, 0)
        self.assertEqual(released["status"], "released")
        self.assertFalse(worktree.exists())

        # 释放后回执的 cleanup 被回填
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        self.assertEqual(receipt["slot_id"], 1)
        self.assertEqual(receipt["cleanup"]["worktree_status"], "removed")
        self.assertTrue(receipt["cleanup"]["runtime_released"])
        self.assertTrue(receipt["cleanup"]["ports_released"])
        self.assertTrue(receipt["cleanup"]["database_released"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
