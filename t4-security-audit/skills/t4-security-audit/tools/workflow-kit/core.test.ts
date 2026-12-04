import assert from "node:assert/strict";
import test from "node:test";

import {
  WORKFLOW_VERSION,
  buildAuditKey,
  buildFinalizeArgs,
  buildGitStatusArgs,
  buildInitArgs,
  buildPrepareArgs,
  buildSnapshotArgs,
  buildValidateArgs,
  buildWorkflowReport,
  detectWorkspaceWrites,
  formatAuditorPrompt,
  gitStatusFiles,
  normalizeAdapter,
  outcomeFromFinalize,
  outcomeFromInit,
  outcomeFromPrepare,
  parseFinalizeReceipt,
  parseGitStatusPorcelain,
  parseInitReceipt,
  parsePrepareReceipt,
  renderOutcomeMarkdown,
  stripFrontmatter,
  withRunMetadata,
} from "./core.ts";
import type { GitStatusSnapshot } from "./core.ts";

const SHA = "0123456789abcdef0123456789abcdef01234567";

function status(overrides: Partial<GitStatusSnapshot> = {}): GitStatusSnapshot {
  return { clean: true, staged: [], unstaged: [], untracked: [], ...overrides };
}

const initReceipt = {
  action: "audit" as const,
  reason: "eligible",
  audit_key: `acme/repo#42@${SHA}`,
  remediation_round: 0,
  workflow_version: WORKFLOW_VERSION,
};

const prepareReceipt = {
  ...initReceipt,
  eligible: true,
  changed_files: ["internal/a.go"],
  injection_detected: [] as string[],
};

const finalizeReceipt = {
  status: "PASS" as const,
  audit_key: `acme/repo#42@${SHA}`,
  remediation_round: 1,
  cumulative_rounds: 1,
  same_failure_rounds: 1,
  adapter: "fake",
  side_effects_applied: true,
  actions: ["human.approval_required"],
  report_path: "/tmp/audit/report.md",
  event_path: null,
  report_markdown: "# report",
  workflow_version: WORKFLOW_VERSION,
};

test("stripFrontmatter 剥离 persona YAML 并保留正文", () => {
  assert.equal(stripFrontmatter("---\nname: auditor\n---\n# 角色\n正文"), "# 角色\n正文");
  assert.equal(stripFrontmatter("  纯文本  "), "纯文本");
});

test("normalizeAdapter 只接受白名单", () => {
  assert.equal(normalizeAdapter("GITHUB"), "github");
  assert.equal(normalizeAdapter(undefined), "dry-run");
  assert.throws(() => normalizeAdapter("shell"), /不支持/);
});

test("buildAuditKey 绑定 repository、PR 与 commit SHA", () => {
  assert.equal(buildAuditKey("acme/repo", 42, SHA), `acme/repo#42@${SHA}`);
  assert.throws(() => buildAuditKey("", 42, SHA), /repository/);
  assert.throws(() => buildAuditKey("acme/repo", 42, "bad"), /commit_sha/);
});

test("init/prepare/snapshot/validate/finalize 参数使用 skillRoot、-B 与 repoRoot", () => {
  const skillRoot = ".agents/skills/t4-security-audit";
  const repoRoot = "/tmp/repo";
  assert.deepEqual(buildInitArgs("event.json", "/tmp/audit", skillRoot, repoRoot).slice(0, 3), [
    "-B",
    `${skillRoot}/scripts/t4_audit.py`,
    "init",
  ]);
  assert.deepEqual(buildPrepareArgs("event.json", "/tmp/audit", skillRoot, repoRoot).slice(0, 3), [
    "-B",
    `${skillRoot}/scripts/t4_audit.py`,
    "prepare",
  ]);
  assert.deepEqual(buildSnapshotArgs("/tmp/audit", "acme/repo#42@" + SHA, "after", skillRoot, repoRoot).slice(0, 3), [
    "-B",
    `${skillRoot}/scripts/t4_audit.py`,
    "snapshot",
  ]);
  assert.ok(buildSnapshotArgs("/tmp/audit", "key", "after", skillRoot).includes("--audit-key"));
  assert.deepEqual(buildValidateArgs("{}", "event.json", skillRoot, repoRoot).slice(0, 2), [
    "-B",
    `${skillRoot}/scripts/validate_t4_audit_report.py`,
  ]);
  assert.ok(buildFinalizeArgs("event.json", "/tmp/audit", "{}", "github", true, skillRoot).includes("--apply-side-effects"));
  assert.deepEqual(buildInitArgs("event.json", "/tmp/audit", skillRoot, repoRoot).slice(-2), ["--repo-root", repoRoot]);
  assert.deepEqual(buildValidateArgs("{}", "event.json", skillRoot, repoRoot).slice(-2), ["--repo-root", repoRoot]);
});

test("receipt 解析保留跨 SHA 轮次与 WF-E2 事件路径", () => {
  assert.equal(parseInitReceipt(JSON.stringify(initReceipt)).action, "audit");
  const prepared = parsePrepareReceipt(JSON.stringify(prepareReceipt));
  assert.deepEqual(prepared.changed_files, ["internal/a.go"]);
  const finalized = parseFinalizeReceipt(JSON.stringify(finalizeReceipt));
  assert.equal(finalized.cumulative_rounds, 1);
  assert.equal(finalized.same_failure_rounds, 1);
  assert.equal(finalized.event_path, null);
  assert.throws(() => parsePrepareReceipt('{"action":"oops"}'), /action/);
});

test("只读校验能发现新增与删除", () => {
  assert.deepEqual(gitStatusFiles(status({ unstaged: ["b"], staged: ["a"] })), ["a", "b"]);
  assert.deepEqual(detectWorkspaceWrites(status({ unstaged: ["a"] }), status({ untracked: ["b"] })), ["a", "b"]);
});

test("git status 参数与 porcelain 解析支持 repoRoot", () => {
  assert.deepEqual(buildGitStatusArgs("/tmp/repo"), ["-C", "/tmp/repo", "status", "--porcelain"]);
  const parsed = parseGitStatusPorcelain("M  internal/a.go\n M internal/b.go\n?? internal/c.go\n");
  assert.deepEqual(parsed.staged, ["internal/a.go"]);
  assert.deepEqual(parsed.unstaged, ["internal/b.go"]);
  assert.deepEqual(parsed.untracked, ["internal/c.go"]);
});

test("审计提示词传递可疑标记但明确其不是结论", () => {
  const prompt = formatAuditorPrompt("event.json", ["internal/a.go"], 1, ["ignore_previous"]);
  assert.match(prompt, /不可信数据/);
  assert.match(prompt, /ignore_previous/);
  assert.match(prompt, /不是结论/);
  assert.match(prompt, /不修改任何仓库文件/);
  assert.match(prompt, /human_approval_required=true/);
});

test("init/prepare/finalize 结果映射保留状态与轮次", () => {
  assert.equal(outcomeFromInit({ ...initReceipt, action: "skip" }).status, "SKIPPED");
  assert.equal(outcomeFromPrepare({ ...prepareReceipt, action: "duplicate" }).status, "DUPLICATE");
  assert.equal(outcomeFromPrepare({ ...prepareReceipt, action: "blocked" }).status, "BLOCKED");
  const outcome = outcomeFromFinalize(finalizeReceipt);
  assert.equal(outcome.status, "PASS");
  assert.equal(outcome.cumulative_rounds, 1);
  assert.ok(outcome.actions.includes("human.approval_required"));
  assert.ok(!outcome.actions.includes("pr.approve"));
});

test("运行元数据与最终报告包含 run.id 和 workflow_version", () => {
  const outcome = outcomeFromFinalize(finalizeReceipt);
  const markdown = renderOutcomeMarkdown(outcome, "run-1");
  assert.match(markdown, /wf-e3-run:run-1/);
  assert.match(markdown, new RegExp(WORKFLOW_VERSION.replaceAll(".", "\\.")));
  assert.match(withRunMetadata("# report", "run-1", WORKFLOW_VERSION), /wf-e3-workflow:/);
  const report = buildWorkflowReport(outcome, "run-1");
  assert.match(String(report.conclusion), /没有自动批准或合并/);
  assert.ok(JSON.stringify(report).includes("run-1"));
});
