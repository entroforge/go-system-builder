/* zcode-workflow
description: WF-E2 PR 原地自愈工作流。显式执行 Phase 0–3，复用 WF-E1 槽位与检查脚本，在同分支完成分诊、修复、Rebase、复验和重推；默认 Dry-Run，外部副作用需显式审批。
whenToUse: 当 CI-1 持续 failed、Merge Queue/Rebase 冲突、人类或 T4 Request Changes 需要原地修复时运行。Flaky/Infra 被拒绝；锁定规格冲突写 DCR 并保留 Worktree；人工红线立即 wait_human。
args:
  eventPath:
    type: string
    description: 符合 pr-remediation-event.schema.json 的事件文件
    required: true
  projectRoot:
    type: string
    description: 目标项目根目录
    default: .
  skillRoot:
    type: string
    description: 已安装的 WF-E2 Skill 根目录
    default: .agents/skills/pr-remediation
  issueDeliveryRoot:
    type: string
    description: WF-E1 owner 资源根目录
    default: .agents/skills/issue-delivery
  issueDeliveryConfig:
    type: string
    description: WF-E1 slot_manager/run_checks 共用 argv 配置
    default: .agents/skills/issue-delivery/.issue-delivery.example.json
  platform:
    type: string
    description: PR 托管平台：github 或 gitlab
    default: github
  applySideEffects:
    type: boolean
    description: 是否允许 push、PR 评论和标签写入
    default: false
  applyApproved:
    type: boolean
    description: 是否已获得外部副作用审批
    default: false
*/

// === BODY START ===

interface RuntimeResult {
  exitCode: number;
  stdout: string;
  stderr: string;
  data?: unknown;
}

interface PlatformSnapshot {
  pr: PrMetadata;
  labels: string[];
  comments: ReviewComment[];
}

function stringArg(name: string, fallback: string): string {
  const value = args[name];
  return typeof value === "string" && value.trim().length > 0 ? value.trim() : fallback;
}

function boolArg(name: string): boolean {
  return args[name] === true;
}

function projectPath(...parts: string[]): string {
  const root = stringArg("projectRoot", ".").replace(/\/+$/, "");
  return parts.length === 0 ? root : `${root}/${parts.join("/")}`;
}

function skillPath(...parts: string[]): string {
  const root = stringArg("skillRoot", ".agents/skills/pr-remediation").replace(/\/+$/, "");
  return parts.length === 0 ? root : `${root}/${parts.join("/")}`;
}

function stripFrontmatter(markdown: string): string {
  const normalized = markdown.replace(/\r\n/g, "\n");
  if (!normalized.startsWith("---\n")) return normalized.trim();
  const end = normalized.indexOf("\n---\n", 4);
  return end === -1 ? normalized.trim() : normalized.slice(end + 5).trim();
}

function parseJson<T>(text: string): T {
  return JSON.parse(text) as T;
}

async function runtime(subcommand: string, commandArgs: string[]): Promise<RuntimeResult> {
  const result = await world.run(
    "python3",
    ["-S", skillPath("scripts", "pr_remediation_runtime.py"), subcommand, ...commandArgs],
    { timeoutMs: 600000, output: { tail: 65536 } },
  );
  if (result.exitCode !== 0) {
    return { exitCode: result.exitCode, stdout: result.stdout, stderr: result.stderr };
  }
  try {
    return parseJson<RuntimeResult>(result.stdout);
  } catch {
    return { exitCode: 0, stdout: result.stdout, stderr: result.stderr };
  }
}

function command(result: RuntimeResult): CommandResult {
  return { exitCode: result.exitCode, stdout: result.stdout, stderr: result.stderr };
}

function eventArtifactPath(event: RemediationEvent): string {
  return projectPath(".artifacts", event.issue.plan_key, "pr-remediation", event.event_id);
}

async function platformSnapshot(prNumber: number): Promise<PlatformSnapshot> {
  const result = await runtime("platform-snapshot", [
    "--platform", stringArg("platform", "github"),
    "--pr", String(prNumber),
    "--project-root", stringArg("projectRoot", "."),
  ]);
  if (result.exitCode !== 0 || result.data === undefined) {
    throw new Error(commandFailure("platform snapshot", result));
  }
  return result.data as PlatformSnapshot;
}

async function readJson<T>(path: string): Promise<T | null> {
  const result = await runtime("read-json", ["--path", path]);
  if (result.exitCode !== 0) return null;
  return result.data as T | null;
}

async function writeJson(path: string, value: unknown): Promise<CommandResult> {
  return command(await runtime("write-json", ["--path", path, "--json", JSON.stringify(value)]));
}

const adapter: RemediationAdapter = {
  validateEvent(eventPath) {
    return runtime("validate-event", [
      "--event", eventPath,
      "--schema-dir", skillPath("schemas"),
      "--project-root", stringArg("projectRoot", "."),
    ]).then(command);
  },
  readResult(eventId) {
    return readJson<RemediationResult>(`${eventArtifactPath(currentEvent)}/result.json`);
  },
  readState(eventId) {
    return readJson<RemediationState>(`${eventArtifactPath(currentEvent)}/state.json`).then(
      (state) => state ?? { same_failure_rounds: 0, cumulative_rounds: 0 },
    );
  },
  writeState(eventId, state) {
    return writeJson(`${eventArtifactPath(currentEvent)}/state.json`, state);
  },
  async getPr(prNumber) {
    const snapshot = await platformSnapshot(prNumber);
    return { ...snapshot.pr, issue_number: currentEvent.issue.issue_number };
  },
  async getReviewComments(prNumber) {
    return (await platformSnapshot(prNumber)).comments;
  },
  async getCumulativeRounds(prNumber) {
    const labels = (await platformSnapshot(prNumber)).labels;
    let maximum = 0;
    for (const label of labels) {
      const match = /^wf-e2-r(\d+)$/.exec(label);
      if (match !== null) maximum = Math.max(maximum, Number(match[1]));
    }
    return maximum;
  },
  setCumulativeRounds(prNumber, round) {
    return runtime("set-round", [
      "--event", currentEventPath,
      "--platform", stringArg("platform", "github"),
      "--pr", String(prNumber),
      "--round", String(round),
      "--project-root", stringArg("projectRoot", "."),
    ]).then(command);
  },
  async acquireSlot(event, pr) {
    const result = await runtime("slot-acquire", [
      "--event", currentEventPath,
      "--pr-branch", pr.branch,
      "--pr-base", pr.base_branch,
      "--project-root", stringArg("projectRoot", "."),
      "--issue-delivery-root", stringArg("issueDeliveryRoot", ".agents/skills/issue-delivery"),
      "--config", stringArg("issueDeliveryConfig", ".agents/skills/issue-delivery/.issue-delivery.example.json"),
    ]);
    if (result.exitCode !== 0 || result.data === undefined) {
      throw new Error(commandFailure("slot acquire", result));
    }
    return result.data as SlotHandle;
  },
  async releaseSlot(slot, preserveWorktree) {
    const result = await runtime("slot-release", [
      "--event", currentEventPath,
      "--project-root", stringArg("projectRoot", "."),
      "--issue-delivery-root", stringArg("issueDeliveryRoot", ".agents/skills/issue-delivery"),
      "--config", stringArg("issueDeliveryConfig", ".agents/skills/issue-delivery/.issue-delivery.example.json"),
      ...(preserveWorktree ? ["--preserve"] : []),
    ]);
    return {
      result: command(result),
      worktree_preserved: (result.data as { worktree_preserved?: boolean } | undefined)?.worktree_preserved ?? preserveWorktree,
    };
  },
  async fetchPrBranch(branch, worktreePath) {
    const fetched = await runtime("fetch-branch", ["--worktree", worktreePath, "--branch", branch]);
    if (fetched.exitCode !== 0) return command(fetched);
    return command(await runtime("checkout-branch", ["--worktree", worktreePath, "--branch", branch]));
  },
  revParse(worktreePath, ref) {
    return runtime("rev-parse", ["--worktree", worktreePath, "--ref", ref]).then(command);
  },
  gitStatus(worktreePath) {
    return runtime("git-status", ["--worktree", worktreePath]).then(command);
  },
  async listChangedFiles(worktreePath, baseRef) {
    const result = await runtime("changed-files", ["--worktree", worktreePath, "--base-ref", baseRef]);
    if (result.exitCode !== 0) throw new Error(commandFailure("changed files", result));
    return (result.data ?? []) as string[];
  },
  validateWriteScope(worktreePath, event, role, baseRef) {
    return runtime("validate-write-scope", [
      "--worktree", worktreePath,
      "--event", currentEventPath,
      "--role", role,
      "--base-ref", baseRef,
      "--project-root", stringArg("projectRoot", "."),
      "--issue-delivery-root", stringArg("issueDeliveryRoot", ".agents/skills/issue-delivery"),
    ]).then(command);
  },
  checkpoint(worktreePath, message) {
    return runtime("checkpoint", ["--worktree", worktreePath, "--message", message]).then(command);
  },
  rebase(worktreePath, baseBranch) {
    return runtime("rebase", ["--worktree", worktreePath, "--base-branch", baseBranch]).then(command);
  },
  continueRebase(worktreePath) {
    return runtime("continue-rebase", ["--worktree", worktreePath]).then(command);
  },
  async hasChanges(worktreePath) {
    const result = await runtime("has-changes", ["--worktree", worktreePath]);
    return result.data === true;
  },
  runStaticGate(worktreePath) {
    return runtime("run-static", [
      "--worktree", worktreePath,
      "--event", currentEventPath,
      "--project-root", stringArg("projectRoot", "."),
      "--issue-delivery-root", stringArg("issueDeliveryRoot", ".agents/skills/issue-delivery"),
      "--config", stringArg("issueDeliveryConfig", ".agents/skills/issue-delivery/.issue-delivery.example.json"),
    ]).then(command);
  },
  runFailedFlow(worktreePath, _argv) {
    return runtime("run-failed-flow", [
      "--worktree", worktreePath,
      "--event", currentEventPath,
      "--project-root", stringArg("projectRoot", "."),
      "--issue-delivery-root", stringArg("issueDeliveryRoot", ".agents/skills/issue-delivery"),
    ]).then(command);
  },
  runTestSuiteGovernance(worktreePath, _planKey, _requiredAcs) {
    return runtime("run-test-suite", [
      "--worktree", worktreePath,
      "--event", currentEventPath,
      "--project-root", stringArg("projectRoot", "."),
    ]).then(command);
  },
  push(worktreePath, branch, forceWithLease) {
    return runtime("push", [
      "--event", currentEventPath,
      "--worktree", worktreePath,
      "--branch", branch,
      ...(forceWithLease ? ["--force-with-lease"] : []),
      "--project-root", stringArg("projectRoot", "."),
    ]).then(command);
  },
  postPrComment(prNumber, body) {
    return runtime("comment", [
      "--event", currentEventPath,
      "--platform", stringArg("platform", "github"),
      "--pr", String(prNumber),
      "--body", body,
      "--project-root", stringArg("projectRoot", "."),
    ]).then(command);
  },
  async writeDcr(input) {
    const result = await runtime("write-dcr", [
      "--input-json", JSON.stringify(input),
      "--skill-root", stringArg("skillRoot", ".agents/skills/pr-remediation"),
      "--project-root", stringArg("projectRoot", "."),
      "--run-id", run.id,
      "--workflow-version", WORKFLOW_VERSION,
    ]);
    const data = result.data as { id?: string; path?: string } | undefined;
    return { id: data?.id ?? "", path: data?.path ?? "", result: command(result) };
  },
  writeResult(result) {
    return writeJson(`${eventArtifactPath(currentEvent)}/result.json`, result);
  },
};

phase("Phase 0：校验、轮次检查与槽位拉起");
const currentEventPath = stringArg("eventPath", "");
if (currentEventPath.length === 0) throw new Error("eventPath is required");
const currentEvent = parseJson<RemediationEvent>(await files.read(currentEventPath));
const preflight = await runtime("validate-event", [
  "--event", currentEventPath,
  "--schema-dir", skillPath("schemas"),
  "--project-root", stringArg("projectRoot", "."),
]);
if (preflight.exitCode !== 0 && preflight.exitCode !== 3) {
  throw new Error(commandFailure("WF-E2 event preflight", preflight));
}

// Package assets loaded explicitly (no implicit AGENTS.md injection):
// references/agents-md.md
// references/personas/e2-pr-remediator.md
// references/personas/e2-readonly-investigator.md
const commonRules = stripFrontmatter(await files.read(skillPath("references", "agents-md.md")));
const remediatorPersona = stripFrontmatter(
  await files.read(skillPath("references", "personas", "e2-pr-remediator.md")),
);
const investigatorPersona = stripFrontmatter(
  await files.read(skillPath("references", "personas", "e2-readonly-investigator.md")),
);
const remediator = agent("E2 修复员", { system: `${commonRules}\n\n${remediatorPersona}` });
const tester = agent("E2 测试员", {
  system: `${commonRules}\n\n${remediatorPersona}\n\n本轮角色强制为 E2E Tester：只写 tests/fixtures/，业务代码只读。`,
});
let investigatorSequence = 0;

const agents: RemediationAgentPorts = {
  triage(event, pr, comments, worktreePath) {
    return remediator.ask<TriageDecision>([
      `WF-E2 Phase 1 分诊。事件文件：${currentEventPath}`,
      `PR Worktree：${worktreePath}`,
      `PR：${pr.number}，分支：${pr.branch}，平台基线：${pr.base_branch}`,
      `触发：${event.trigger}`,
      `事件评论 ID → 平台评论 ID 映射：${JSON.stringify(event.review?.comments ?? [])}`,
      `平台评论：${JSON.stringify(comments)}`,
      "判定四类根因：rebase_conflict / implementation_defect / fixture_compatibility / design_conflict。",
      "Request Changes 必须使用平台 canonical comment_id 分类：implementation_issue / locked_spec_change / non_blocking。",
      "只读分诊，不修改文件；所有结论必须给 evidence_paths。",
    ].join("\n"));
  },
  investigate(event, triage, failures, worktreePath) {
    investigatorSequence += 1;
    const investigator = agent(`E2 只读调查员 ${investigatorSequence}`, {
      system: `${commonRules}\n\n${investigatorPersona}`,
    });
    return investigator.ask<InvestigationDecision>([
      `WF-E2 熔断调查。事件文件：${currentEventPath}`,
      `PR Worktree：${worktreePath}`,
      `当前分诊：${JSON.stringify(triage)}`,
      `失败反馈：${JSON.stringify(failures)}`,
      `Repair Contract Schema：${stringArg("issueDeliveryRoot", ".agents/skills/issue-delivery")}/schemas/repair-contract.schema.json`,
      // Owner schema path: .agents/skills/issue-delivery/schemas/repair-contract.schema.json
      "repair_contract 必须遵循该 Schema；WF-E2 只透传，不复制或修改 schema。",
      "若确认锁定规格矛盾，classification 必须为 design_conflict。",
      "严禁修改任何文件；工作流会对比调查前后 git status --porcelain。",
    ].join("\n"));
  },
  repair(request) {
    const repairAgent = request.role === "tester" ? tester : remediator;
    return repairAgent.ask<RepairOutcome>([
      `WF-E2 Phase 2 原地修复，角色：${request.role}`,
      `Worktree：${request.worktree_path}`,
      `根因：${request.root_cause}`,
      `允许写路径：${request.role === "tester" ? "tests/fixtures/" : request.write_paths.join(", ")}`,
      `Repair Contract：${JSON.stringify(request.repair_contract ?? null)}`,
      `失败反馈：${JSON.stringify(request.feedback)}`,
      "只做最小修复，不新建分支，不修改 docs/ 锁定规格，不删除测试或新增 .skip。",
      "不要自行宣称测试通过；工作流会执行静态底线、失败动线与 tools/validate_test_suite.py。",
    ].join("\n"));
  },
};

const context: RemediationContext = {
  run_id: run.id,
  workflow_version: WORKFLOW_VERSION,
  apply_side_effects: boolArg("applySideEffects"),
  apply_approved: boolArg("applyApproved"),
  report,
};
let prepared: PreparedRemediation | null = null;
let cleanupSlot: { slot: SlotHandle; adapter: RemediationAdapter } | undefined;
let result: RemediationResult | null = null;

try {
  const p0 = await prepareRemediation(currentEventPath, currentEvent, adapter, agents, context);
  if (p0.done) {
    result = p0.result;
    cleanupSlot = p0.cleanupSlot;
  } else {
    prepared = p0.state;

    phase("Phase 1：根因与 Review 语义分诊");
    const triageStatus = await runtime("git-status", ["--worktree", prepared.slot.worktree_path]);
    if (triageStatus.exitCode !== 0) throw new Error(commandFailure("Phase 1 worktree status", triageStatus));
    const p1 = await triageRemediation(prepared);
    if (p1.done) {
      result = p1.result;
    } else {
      phase("Phase 2：原地修复、确定性复验与 Rebase");
      const repairDiff = await runtime("changed-files", [
        "--worktree", prepared.slot.worktree_path,
        "--base-ref", prepared.repairBaseRef,
      ]);
      if (repairDiff.exitCode !== 0) throw new Error(commandFailure("Phase 2 repair diff", repairDiff));
      const p2 = await repairRemediation(p1.state);
      if (p2.done) {
        result = p2.result;
      } else {
        phase("Phase 3：重推同一 PR 分支");
        const head = await runtime("rev-parse", ["--worktree", p2.state.slot.worktree_path, "--ref", "HEAD"]);
        if (head.exitCode !== 0) throw new Error(commandFailure("Phase 3 HEAD check", head));
        result = await finalizeRemediation(p2.state);
      }
    }
  }
} catch (error) {
  const message = error instanceof Error ? error.message : String(error);
  result = blockedResult(
    currentEvent,
    context,
    message,
    prepared?.consumedRounds ?? 0,
    prepared?.sameFailureRounds ?? currentEvent.same_failure_rounds,
    prepared?.actions ?? [],
    prepared === null
      ? { id: "", acquired: false, released: true }
      : { id: prepared.slot.id, acquired: true, released: false },
  );
} finally {
  if (result !== null) result = await cleanupRemediation(prepared, result, cleanupSlot, adapter);
}

if (result === null) throw new Error("WF-E2 did not produce a result");
report(result);

phase("校验并发布 WF-E2 结果");
const outputPath = `${eventArtifactPath(currentEvent)}/result.json`;
const resultValidation = await runtime("validate-result", [
  "--result", outputPath,
  "--schema-dir", skillPath("schemas"),
  "--project-root", stringArg("projectRoot", "."),
]);
if (resultValidation.exitCode !== 0) {
  throw new Error(commandFailure("WF-E2 result validation", resultValidation));
}
await artifact.file("pr-remediation-result", outputPath, {
  title: "WF-E2 PR 自愈结果",
  description: `${result.status} · PR #${result.pr_number} · ${result.branch}`,
  primary: true,
});

return result;
