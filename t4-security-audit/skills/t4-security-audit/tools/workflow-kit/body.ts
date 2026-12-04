/* zcode-workflow
description: WF-E3 T4 高危专项只读审计。严格守卫 difficulty_tier=T4 且 CI-1 全绿，使用全新只读会话按四类 risk_tags 审计，确定性校验 HEAD、报告 Schema、证据、只读零写入、幂等与跨 SHA 轮次；PASS 打标并交人类 Approval，REJECT 生成 WF-E2 t4_reject 事件，绝不自动 Approve/Merge。
whenToUse: 当 PR 关联 Issue 的 difficulty_tier=T4 且 CI-1 全部必需检查绿灯时运行。事件文件包含 PR、Issue envelope、CI-1 状态与 diff 来源；报告、快照、状态与 WF-E2 事件只落仓库外 artifactDir。默认 dry-run，只有显式 applySideEffects=true 才调用真实平台 adapter。
args:
  eventPath:
    type: string
    description: 必填。工作区内的事件 JSON 路径，包含 repository、pr、issue、ci、diff 与 remediation_round。
    required: true
  artifactDir:
    type: string
    description: 必填。仓库外绝对目录，用于按 audit_key 隔离的快照、幂等状态、审计报告与 WF-E2 事件。
    required: true
  adapter:
    type: string
    description: 平台适配器：dry-run、github 或 gitlab。applySideEffects=false 时始终按 dry-run 处理。
    default: dry-run
  applySideEffects:
    type: boolean
    description: 是否允许真实 PR Comment、Label、Request Changes 与 WF-E2 标签副作用。默认 false；从不执行 Approve/Merge。
    default: false
  repoRoot:
    type: string
    description: 可选。目标业务仓库根目录；默认当前工作区 "."。
    default: "."
  skillRoot:
    type: string
    description: 可选。WF-E3 skill 资产根目录；默认目标项目 .agents/skills/t4-security-audit。
    default: .agents/skills/t4-security-audit
*/

// === BODY START ===

const eventPath = String(args.eventPath ?? "").trim();
const artifactDir = String(args.artifactDir ?? "").trim();
const requestedAdapter = normalizeAdapter(args.adapter);
const applySideEffects = args.applySideEffects === true;
const repoRoot = String(args.repoRoot ?? ".").trim() || ".";
const skillRoot = String(args.skillRoot ?? ".agents/skills/t4-security-audit").trim() || ".agents/skills/t4-security-audit";

if (eventPath.length === 0) throw new Error("eventPath 为必填参数。");
if (artifactDir.length === 0) throw new Error("artifactDir 为必填参数，且必须位于业务仓库之外。");

async function readGitStatus(root: string): Promise<GitStatusSnapshot> {
  const result = await world.run("git", buildGitStatusArgs(root), { timeoutMs: 30000 });
  if (result.exitCode !== 0) {
    throw new Error(`git status 失败：${result.stderr || result.stdout}`);
  }
  return parseGitStatusPorcelain(result.stdout);
}

let outcome: WorkflowOutcome = {
  status: "BLOCKED",
  reason: "workflow 未完成",
  audit_key: "",
  remediation_round: 0,
  cumulative_rounds: 0,
  same_failure_rounds: 0,
  changed_files: [],
  actions: [],
  workflow_version: WORKFLOW_VERSION,
};
let reportMarkdown = "";

phase("初始化审计标识与触发守卫");

const initRun = await world.run("python3", buildInitArgs(eventPath, artifactDir, skillRoot, repoRoot), {
  timeoutMs: 30000,
});
if (initRun.exitCode !== 0) {
  outcome = {
    status: "BLOCKED",
    reason: `init 失败：${initRun.stderr || initRun.stdout}`,
    audit_key: "",
    remediation_round: 0,
    cumulative_rounds: 0,
    same_failure_rounds: 0,
    changed_files: [],
    actions: [],
    workflow_version: WORKFLOW_VERSION,
  };
} else {
  const initialized = parseInitReceipt(initRun.stdout);
  report({ phase: "init", status: initialized.action, audit_key: initialized.audit_key, reason: initialized.reason });
  if (initialized.action === "skip") {
    outcome = outcomeFromInit(initialized);
  } else {
    phase("建立审计前只读基线");

    const snapshotBefore = await world.run(
      "python3",
      buildSnapshotArgs(artifactDir, initialized.audit_key, "before", skillRoot, repoRoot),
      { timeoutMs: 120000 },
    );
    if (snapshotBefore.exitCode !== 0) {
      outcome = {
        status: "BLOCKED",
        reason: `只读基线建立失败：${snapshotBefore.stderr || snapshotBefore.stdout}`,
        audit_key: initialized.audit_key,
        remediation_round: initialized.remediation_round,
        cumulative_rounds: 0,
        same_failure_rounds: 0,
        changed_files: [],
        actions: [],
        workflow_version: initialized.workflow_version || WORKFLOW_VERSION,
      };
    } else {
      phase("校验 HEAD、不可信输入与幂等状态");

      const prepareRun = await world.run("python3", buildPrepareArgs(eventPath, artifactDir, skillRoot, repoRoot), {
        timeoutMs: 30000,
      });
      if (prepareRun.exitCode !== 0) {
        outcome = {
          status: "BLOCKED",
          reason: `prepare 失败：${prepareRun.stderr || prepareRun.stdout}`,
          audit_key: initialized.audit_key,
          remediation_round: initialized.remediation_round,
          cumulative_rounds: 0,
          same_failure_rounds: 0,
          changed_files: [],
          actions: [],
          workflow_version: initialized.workflow_version || WORKFLOW_VERSION,
        };
      } else {
        const prepared = parsePrepareReceipt(prepareRun.stdout);
        report({
          phase: "prepare",
          status: prepared.action,
          audit_key: prepared.audit_key,
          injection_detected: prepared.injection_detected,
          changed_files: prepared.changed_files,
        });
        if (prepared.action !== "audit") {
          outcome = outcomeFromPrepare(prepared);
          reportMarkdown = prepared.report_markdown ?? renderOutcomeMarkdown(outcome, run.id);
        } else {
          phase("执行四维只读审计");

          const beforeStatus = await readGitStatus(repoRoot);
          const agentsMd = await files.read(skillPath(skillRoot, "references/agents-md.md"));
          const personaRaw = await files.read(skillPath(skillRoot, "references/personas/e3-t4-security-auditor.md"));
          const persona = `${agentsMd}\n\n${stripFrontmatter(personaRaw)}`;
          const auditor = agent(`T4 只读审计·${prepared.audit_key}`, { system: persona });
          const auditReport = await auditor.ask<AuditReport>(
            formatAuditorPrompt(
              eventPath,
              prepared.changed_files,
              prepared.remediation_round,
              prepared.injection_detected,
            ),
          );
          const reportJson = JSON.stringify(auditReport);
          report({
            phase: "audit",
            status: auditReport.conclusion,
            audit_key: prepared.audit_key,
            checks: auditReport.checks.length,
            blockers: auditReport.blockers.length,
          });

          phase("校验审计报告与只读零写入");

          const validation = await world.run("python3", buildValidateArgs(reportJson, eventPath, skillRoot, repoRoot), {
            timeoutMs: 30000,
          });
          const afterStatus = await readGitStatus(repoRoot);
          const workspaceWrites = detectWorkspaceWrites(beforeStatus, afterStatus);
          const snapshotAfter = await world.run(
            "python3",
            buildSnapshotArgs(artifactDir, prepared.audit_key, "after", skillRoot, repoRoot),
            { timeoutMs: 120000 },
          );
          report({
            phase: "validate",
            status: validation.exitCode === 0 && workspaceWrites.length === 0 && snapshotAfter.exitCode === 0 ? "PASS" : "BLOCKED",
            audit_key: prepared.audit_key,
            workspace_writes: workspaceWrites,
            snapshot_exit_code: snapshotAfter.exitCode,
          });

          if (validation.exitCode !== 0) {
            outcome = {
              status: "BLOCKED",
              reason: `审计报告 Schema/语义校验失败：${validation.stderr || validation.stdout}`,
              audit_key: prepared.audit_key,
              remediation_round: prepared.remediation_round,
              cumulative_rounds: 0,
              same_failure_rounds: 0,
              changed_files: prepared.changed_files,
              actions: ["report.validation_failed"],
              workflow_version: prepared.workflow_version || WORKFLOW_VERSION,
            };
          } else if (workspaceWrites.length > 0 || snapshotAfter.exitCode !== 0) {
            outcome = {
              status: "BLOCKED",
              reason: `只读校验失败：git 变化=${workspaceWrites.join(",") || "none"}; snapshot=${snapshotAfter.stderr || snapshotAfter.stdout || "ok"}`,
              audit_key: prepared.audit_key,
              remediation_round: prepared.remediation_round,
              cumulative_rounds: 0,
              same_failure_rounds: 0,
              changed_files: prepared.changed_files,
              actions: ["readonly.violation"],
              workflow_version: prepared.workflow_version || WORKFLOW_VERSION,
            };
          } else {
            phase("发布审计结论并交接 WF-E2");

            const effectiveAdapter = applySideEffects ? requestedAdapter : "dry-run";
            const finalizeRun = await world.run(
              "python3",
              buildFinalizeArgs(
                eventPath,
                artifactDir,
                reportJson,
                effectiveAdapter,
                applySideEffects,
                skillRoot,
                repoRoot,
              ),
              { timeoutMs: 120000 },
            );
            if (finalizeRun.exitCode !== 0) {
              outcome = {
                status: "BLOCKED",
                reason: `finalize 失败：${finalizeRun.stderr || finalizeRun.stdout}`,
                audit_key: prepared.audit_key,
                remediation_round: prepared.remediation_round,
                cumulative_rounds: 0,
                same_failure_rounds: 0,
                changed_files: prepared.changed_files,
                actions: ["finalize.failed"],
                workflow_version: prepared.workflow_version || WORKFLOW_VERSION,
              };
            } else {
              const finalized = parseFinalizeReceipt(finalizeRun.stdout);
              outcome = outcomeFromFinalize(finalized);
              reportMarkdown = finalized.report_markdown;
              report({
                phase: "finalize",
                status: finalized.status,
                audit_key: finalized.audit_key,
                cumulative_rounds: finalized.cumulative_rounds,
                same_failure_rounds: finalized.same_failure_rounds,
                actions: finalized.actions,
                event_path: finalized.event_path,
              });
            }
          }
        }
      }
    }
  }
}

if (reportMarkdown.length === 0) {
  reportMarkdown = renderOutcomeMarkdown(outcome, run.id);
} else {
  reportMarkdown = withRunMetadata(reportMarkdown, run.id, outcome.workflow_version);
}

await artifact.markdown("t4-audit-report", reportMarkdown, {
  title: "WF-E3 T4 专项审计报告",
  description: `${outcome.status} · ${outcome.audit_key || "未进入审计"} · cumulative_rounds=${outcome.cumulative_rounds} · workflow=${outcome.workflow_version}`,
  primary: true,
});

report({
  phase: "WF-E3",
  status: outcome.status,
  audit_key: outcome.audit_key,
  remediation_round: outcome.remediation_round,
  cumulative_rounds: outcome.cumulative_rounds,
  same_failure_rounds: outcome.same_failure_rounds,
  actions: outcome.actions,
  event_path: outcome.event_path ?? null,
  workflow_version: outcome.workflow_version,
  run_id: run.id,
  reason: outcome.reason,
});

return buildWorkflowReport(outcome, run.id);
