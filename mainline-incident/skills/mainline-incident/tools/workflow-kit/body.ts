/* zcode-workflow
description: WF-E4 主干事件工作流：CI-2 持续失败分诊、稳定复现、Flake-aware 肇事定位、不可逆 DDL 人工闸口、Revert-First、新缺陷 Issue 闭环、幂等副作用与槽位释放。
whenToUse: 当 CI-2 排除已知 Flake/Runner 抖动并确认 main 持续 failed 时运行 ci2_failed；当 Revert PR 经 CI-1 验证并合并后运行 revert_pr_merged。默认只生成计划与报告，真实 push/PR/Issue 写操作必须显式提供 applyApproved 与 approvalRef。
args:
  projectRoot:
    type: string
    description: 目标运行项目根目录；所有相对路径均基于此目录解析。
    default: .
  skillRoot:
    type: string
    description: 已安装的 WF-E4 Skill 根目录；默认 .agents/skills/mainline-incident。
    default: .agents/skills/mainline-incident
  incidentPath:
    type: string
    description: CI-2 事件 JSON 路径；revert_pr_merged 事件还必须包含 revert_pr 与 culprit_report_path。
    required: true
  adapter:
    type: string
    description: 平台适配器：fake 仅用于测试；github 使用 git 与 gh；gitlab 使用 git 与 glab。
    default: github
  statePath:
    type: string
    description: 适配器 ledger、审批台账与槽位状态路径。
    default: ""
  artifactDir:
    type: string
    description: WF-E4 证据与报告目录。
    default: ""
  slotId:
    type: string
    description: 临时槽位标识；留空使用事件中的 slot.id。
    default: ""
  eventType:
    type: string
    description: ci2_failed 或 revert_pr_merged。
    default: ci2_failed
  applyApproved:
    type: boolean
    description: 是否已获得明确的人类批准执行外部写操作。默认 false。
    default: false
  approvalRef:
    type: string
    description: 审批台账中的批准记录引用；applyApproved=true 时必填。
    default: ""
  approvedBy:
    type: string
    description: 批准人标识，仅用于报告展示；实际以审批台账为准。
    default: human-operator
  maxBisectSteps:
    type: number
    description: Flake-aware bisect 的最大确定性步骤数。
    default: 8
  minStableFailures:
    type: number
    description: 判定稳定失败所需的最小连续同签名失败次数。
    default: 2
*/

// === BODY START ===

interface IncidentInput {
  incident_id: string;
  repo: string;
  repo_path?: string;
  failed_main_sha: string;
  last_green_sha: string;
  failure_fingerprint: string;
  event_type?: string;
  failed_tests: { name: string; signature: string; flow?: string }[];
  evidence: {
    trace: string;
    logs?: string[];
    repro_command: string[];
  };
  known_flakes?: string[];
  docs_anchors: string[];
  affected_paths?: string[];
  plan_key?: string;
  slot: { id: string; worktree?: string };
  culprit_report_path?: string;
  revert_pr?: {
    number: number;
    url: string;
    branch: string;
    state: "merged";
    culprit_sha: string;
  };
}

interface ReproResult {
  incident_id: string;
  runs: ReproRun[];
  environment: { healthy: boolean; evidenceRefs: string[] };
}

interface WindowResult {
  incident_id: string;
  last_green_sha: string;
  failed_main_sha: string;
  affected_paths: string[];
  changed_files: string[];
  commits: CommitCandidate[];
  migrations: MigrationSample[];
}

interface BisectResult {
  incident_id: string;
  observations: BisectObservation[];
  steps: number;
}

interface AllocationResult {
  incident_id: string;
  slot_id: string;
  worktree: string;
  sideEffects: SideEffectRecord[];
}

interface RevertPrResult {
  incident_id: string;
  pr_number: number;
  url: string;
  branch: string;
  state: "open" | "merged" | "closed";
  ci_status: "green" | "red" | "pending" | "unknown";
  sideEffects: SideEffectRecord[];
}

interface VerificationResult {
  incident_id: string;
  pr_number: number;
  url: string;
  branch: string;
  state: "open" | "merged" | "closed";
  ci_status: "green" | "red" | "pending" | "unknown";
}

interface IssueResult {
  incident_id: string;
  kind: "defect" | "flake";
  number: number;
  url: string;
  state: "open" | "closed";
  created: boolean;
  planKey: string;
  labels: string[];
  queue: string;
  readyFrontier: boolean;
  sideEffects: SideEffectRecord[];
}

interface ReleaseResult {
  incident_id: string;
  slot_id: string;
  released: boolean;
  sideEffects: SideEffectRecord[];
}

interface StateDocument {
  ledger?: {
    operation: string;
    idempotency_key: string;
    status: string;
    approval_ref?: string;
    external_ref?: string;
  }[];
  approvals?: {
    ref: string;
    scope: string;
    status: string;
    approved_by?: string;
    actions?: string[];
  }[];
  ready_frontier?: Record<string, unknown>[];
  slot?: Record<string, unknown>;
}

interface AuditResult {
  ok: boolean;
  findings: { severity: string; code: string; message: string }[];
}

interface Finding {
  where: string;
  what: string;
  evidence: string;
  status: "verified" | "unconfirmed";
  severity: "low" | "medium" | "high";
}

interface WorkflowReport {
  conclusion: string;
  findings: Finding[];
  verified: string[];
  notCovered: string[];
}

function joinPath(base: string, relative: string): string {
  if (/^([A-Za-z]:)?[\\/]/.test(relative)) return relative;
  const cleaned = base.trim().replace(/\/+$/, "") || ".";
  return cleaned === "." ? relative : `${cleaned}/${relative}`;
}

const projectRoot = String(args.projectRoot ?? ".").trim() || ".";
const skillRoot = joinPath(projectRoot, String(args.skillRoot ?? ".agents/skills/mainline-incident").trim() || ".agents/skills/mainline-incident");
const scriptsRoot = `${skillRoot}/scripts`;
const schemasRoot = `${skillRoot}/schemas`;
const incidentPathArg = String(args.incidentPath ?? "").trim();
if (incidentPathArg.length === 0) {
  throw new Error("incidentPath 为必填参数。");
}
const incidentPath = joinPath(projectRoot, incidentPathArg);

const adapter = String(args.adapter ?? "github").trim() || "github";
const eventType = String(args.eventType ?? "ci2_failed").trim() || "ci2_failed";
const applyApproved = args.applyApproved === true;
const approvalRef = String(args.approvalRef ?? "").trim();
const parsedMaxSteps = Number(args.maxBisectSteps ?? 8);
const parsedMinFailures = Number(args.minStableFailures ?? 2);
const maxBisectSteps = Number.isFinite(parsedMaxSteps) ? Math.max(1, Math.floor(parsedMaxSteps)) : 8;
const minStableFailures = Number.isFinite(parsedMinFailures) ? Math.max(2, Math.floor(parsedMinFailures)) : 2;

if (eventType !== "ci2_failed" && eventType !== "revert_pr_merged") {
  throw new Error(`不支持的 eventType：${eventType}`);
}
if (applyApproved && approvalRef.length === 0) {
  throw new Error("applyApproved=true 时必须提供 approvalRef。");
}

const incident = parseJsonObject<IncidentInput>(await files.read(incidentPath));
const expectedIncidentId = deriveIncidentId(incident.repo, incident.failed_main_sha, incident.failure_fingerprint);
if (incident.incident_id !== expectedIncidentId) {
  throw new Error(`incident_id 必须为确定性值 ${expectedIncidentId}，实际为 ${incident.incident_id}`);
}

const slotId = String(args.slotId ?? incident.slot.id).trim() || incident.slot.id;
const artifactDir = joinPath(projectRoot, String(args.artifactDir ?? "").trim() || `.artifacts/mainline-incident/${incident.incident_id}`);
const statePath = joinPath(projectRoot, String(args.statePath ?? "").trim() || `${artifactDir}/state.json`);
const inputValidationPath = `${artifactDir}/input-validation.json`;
const allocationPath = `${artifactDir}/allocation.json`;
const reproductionPath = `${artifactDir}/reproduction.json`;
const windowPath = `${artifactDir}/window.json`;
const bisectPath = `${artifactDir}/bisect.json`;
const culpritPath = `${artifactDir}/culprit-report.json`;
const culpritValidationPath = `${artifactDir}/culprit-validation.json`;
const planPath = `${artifactDir}/revert-plan.json`;
const revertPrPath = `${artifactDir}/revert-pr.json`;
const verificationPath = `${artifactDir}/revert-verification.json`;
const issuePath = `${artifactDir}/issue.json`;
const releasePath = `${artifactDir}/release.json`;
const narrativePath = `${artifactDir}/incident-narrative.md`;
const reportPath = `${artifactDir}/mainline-incident-report.json`;
const reportValidationPath = `${artifactDir}/report-validation.json`;
const auditPath = `${artifactDir}/audit.json`;

const agentsMd = await files.read(`${skillRoot}/references/agents-md.md`);
const culpritPersona = `${stripFrontmatter(await files.read(`${skillRoot}/references/personas/e4-culprit-finder.md`))}\n\n${agentsMd}`;
const responderPersona = `${stripFrontmatter(await files.read(`${skillRoot}/references/personas/e4-mainline-responder.md`))}\n\n${agentsMd}`;
const culpritFinder = agent("WF-E4 肇事定位员", { system: culpritPersona });
const responder = agent("WF-E4 主干响应员", { system: responderPersona });

async function runAdapter(command: string, outputPath: string, extraArgs: string[] = []): Promise<WorldRunResult> {
  return world.run("python3", [
    `${scriptsRoot}/mainline_incident_adapter.py`,
    command,
    "--input",
    incidentPath,
    "--state",
    statePath,
    "--adapter",
    adapter,
    "--project-root",
    projectRoot,
    "--output",
    outputPath,
    ...extraArgs,
  ]);
}

async function readJson<T>(path: string): Promise<T> {
  return parseJsonObject<T>(await files.read(path));
}

function requireSuccess(result: WorldRunResult, label: string): void {
  if (result.exitCode !== 0) {
    throw new Error(`${label}失败（exit=${result.exitCode}）：\n${result.stdout}\n${result.stderr}`);
  }
}

function sameJson(a: unknown, b: unknown): boolean {
  return JSON.stringify(a) === JSON.stringify(b);
}

let status: IncidentStatus = "blocked";
let phaseName = "P0";
let summary = "WF-E4 尚未完成。";
let reproduction: ReproDecision = { classification: "blocked", stableSignatures: [], reason: "尚未复现。" };
let culpritReport: CulpritReport | undefined;
let revertPlan: RevertPlan | undefined;
let revertPr: RevertPrResult | undefined;
let defectIssue: IssueResult | undefined;
let flakeIssue: IssueResult | undefined;
let sideEffects: SideEffectRecord[] = [];
let artifacts: string[] = [incidentPath];
let slotReleased = false;
let releaseError = "";
let auditFindings: AuditResult["findings"] = [];

try {
  phase("校验 CI-2 事件并申请隔离槽位");

  const inputValidation = await world.run("python3", [
    `${scriptsRoot}/validate_mainline_incident.py`,
    "--input",
    incidentPath,
    "--kind",
    "input",
    "--schema",
    `${schemasRoot}/ci2-mainline-incident.schema.json`,
    "--out",
    inputValidationPath,
  ]);
  requireSuccess(inputValidation, "CI-2 输入校验");
  artifacts.push(inputValidationPath);
  report({ workflow: "WF-E4", incident_id: incident.incident_id, phase: "P0", outcome: "input_validated" });

  const allocationRun = await runAdapter("allocate-slot", allocationPath, ["--slot-id", slotId]);
  requireSuccess(allocationRun, "槽位申请");
  const allocation = await readJson<AllocationResult>(allocationPath);
  sideEffects.push(...allocation.sideEffects);
  artifacts.push(allocationPath);
  report({ workflow: "WF-E4", incident_id: incident.incident_id, phase: "P0", outcome: "slot_allocated", slot_id: slotId });

  if (eventType === "revert_pr_merged") {
    phase("完成 Revert 合并后的缺陷闭环");
    phaseName = "P3";
    if (!incident.revert_pr || !incident.culprit_report_path) {
      throw new Error("revert_pr_merged 事件必须包含 revert_pr 与 culprit_report_path。");
    }
    culpritReport = await readJson<CulpritReport>(incident.culprit_report_path);
    const mergedCulpritValidation = await world.run("python3", [
      `${scriptsRoot}/validate_mainline_incident.py`,
      "--input",
      incident.culprit_report_path,
      "--kind",
      "culprit",
      "--schema",
      `${schemasRoot}/culprit-report.schema.json`,
      "--window-shas",
      culpritReport.bisect.orderedShas.join(","),
      "--out",
      culpritValidationPath,
    ]);
    requireSuccess(mergedCulpritValidation, "merged 事件 culprit-report 校验");
    if (culpritReport.incidentId !== incident.incident_id || culpritReport.culpritSha !== incident.revert_pr.culprit_sha) {
      throw new Error("merged 事件的 culprit_report_path 与事件肇事 SHA 不匹配。");
    }
    if (incident.revert_pr.branch !== `revert/${culpritReport.culpritSha ?? ""}`) {
      throw new Error("merged 事件的 branch 与 culprit report 不匹配。");
    }
    artifacts.push(incident.culprit_report_path, culpritValidationPath);

    const mergedVerificationRun = await runAdapter("verify-revert", verificationPath, [
      "--pr-number",
      String(incident.revert_pr.number),
    ]);
    requireSuccess(mergedVerificationRun, "merged 事件 Revert PR 核对");
    const mergedVerification = await readJson<VerificationResult>(verificationPath);
    if (
      mergedVerification.state !== "merged" ||
      mergedVerification.ci_status !== "green" ||
      mergedVerification.branch !== incident.revert_pr.branch ||
      mergedVerification.url !== incident.revert_pr.url
    ) {
      throw new Error("revert_pr_merged 事件的平台现实状态与事件载荷不匹配。");
    }
    revertPr = {
      incident_id: incident.incident_id,
      pr_number: incident.revert_pr.number,
      url: incident.revert_pr.url,
      branch: incident.revert_pr.branch,
      state: "merged",
      ci_status: "green",
      sideEffects: [],
    };
    artifacts.push(verificationPath);
    reproduction = {
      classification: "stable_failure",
      stableSignatures: [incident.failure_fingerprint],
      reason: "Revert PR 已合并，进入缺陷 Issue 闭环。",
    };
    report({ workflow: "WF-E4", incident_id: incident.incident_id, phase: "P3", outcome: "platform_merge_verified", revert_pr: revertPr.url });

    if (!applyApproved) {
      status = "wait_human";
      summary = "平台事件已确认 Revert PR 合并；创建缺陷 Issue 需要审批台账中的明确批准。";
      report({ workflow: "WF-E4", incident_id: incident.incident_id, phase: "P3", outcome: "waiting_human", reason: summary });
    } else {
      const issueRun = await runAdapter("ensure-issue", issuePath, [
        "--kind",
        "defect",
        "--culprit-report",
        incident.culprit_report_path,
        "--approval-ref",
        approvalRef,
        "--apply",
      ]);
      requireSuccess(issueRun, "缺陷 Issue 创建");
      defectIssue = await readJson<IssueResult>(issuePath);
      sideEffects.push(...defectIssue.sideEffects);
      artifacts.push(issuePath);
      status = "defect_issue_opened";
      summary = "Revert PR 已合并，缺陷 Issue 已幂等创建并真实进入 ready_frontier。";
      report({ workflow: "WF-E4", incident_id: incident.incident_id, phase: "P3", outcome: "defect_issue_opened", issue: defectIssue.url });
    }
  } else {
    phase("稳定复现并采集变更窗口");

    const reproductionRun = await runAdapter("reproduce", reproductionPath, [
      "--min-stable-failures",
      String(minStableFailures),
    ]);
    requireSuccess(reproductionRun, "失败复现");
    const reproductionResult = await readJson<ReproResult>(reproductionPath);
    reproduction = classifyReproduction(reproductionResult.runs, minStableFailures);
    artifacts.push(reproductionPath);
    report({ workflow: "WF-E4", incident_id: incident.incident_id, phase: "P0", outcome: "reproduction_classified", classification: reproduction.classification });

    if (reproduction.classification !== "stable_failure") {
      phaseName = "P0";
      status = reproduction.classification === "blocked" ? "blocked" : "flake_governance";
      summary = reproduction.reason;
      if (status === "flake_governance" && applyApproved) {
        const issueRun = await runAdapter("ensure-issue", issuePath, [
          "--kind",
          "flake",
          "--reproduction",
          reproductionPath,
          "--approval-ref",
          approvalRef,
          "--apply",
        ]);
        requireSuccess(issueRun, "Flake 治理 Issue 创建");
        flakeIssue = await readJson<IssueResult>(issuePath);
        sideEffects.push(...flakeIssue.sideEffects);
        artifacts.push(issuePath);
        summary = `${reproduction.reason} 已创建测试稳定化治理 Issue。`;
        report({ workflow: "WF-E4", incident_id: incident.incident_id, phase: "P0", outcome: "flake_issue_opened", issue: flakeIssue.url });
      } else if (status === "flake_governance") {
        status = "wait_human";
        summary = `${reproduction.reason} 外部 Flake 治理 Issue 创建等待人类批准。`;
        report({ workflow: "WF-E4", incident_id: incident.incident_id, phase: "P0", outcome: "waiting_human", reason: summary });
      }
    } else {
      phase("定位肇事提交并识别 DDL 风险");

      const windowRun = await runAdapter("inspect-window", windowPath);
      requireSuccess(windowRun, "变更窗口采集");
      const window = await readJson<WindowResult>(windowPath);
      artifacts.push(windowPath);

      const ranked = rankCommitsByPathPrior(window.commits, window.affected_paths);
      const bisectPlan = planBisect(
        window.commits,
        window.affected_paths,
        maxBisectSteps,
        window.last_green_sha,
        window.failed_main_sha,
      );
      const bisectRun = await runAdapter("bisect", bisectPath, [
        "--ordered-shas",
        bisectPlan.orderedShas.join(","),
        "--max-steps",
        String(bisectPlan.maxSteps),
      ]);
      requireSuccess(bisectRun, "Flake-aware bisect");
      const bisectResult = await readJson<BisectResult>(bisectPath);
      artifacts.push(bisectPath);

      const culpritDecision = mergeBisectEvidence(
        bisectPlan.orderedShas,
        bisectResult.observations,
        window.last_green_sha,
        window.failed_main_sha,
      );
      const ddl = classifyDdl(window.migrations, window.changed_files);
      report({
        workflow: "WF-E4",
        incident_id: incident.incident_id,
        phase: "P1",
        outcome: "culprit_located",
        culprit_sha: culpritDecision.culpritSha,
        confidence: culpritDecision.confidence,
        ddl_classification: ddl.classification,
      });

      await culpritFinder.ask<CulpritReport>(
        formatAssignment({
          id: `E4-CULPRIT-${incident.incident_id}`,
          role: "e4-culprit-finder",
          responsibility: "把工作流已经确定的 bisect 边界、路径先验和 DDL 分类整理成 culprit-report.json。不得自行改变 culpritSha、confidence、ddl 或 observations。",
          inputs: [incidentPath, reproductionPath, windowPath, bisectPath, `${schemasRoot}/culprit-report.schema.json`],
          outputs: [culpritPath],
          forbidden: ["不修改业务代码、测试、迁移或蓝图", "不执行 Git 或平台写操作", "不把 inconclusive 写成 confirmed"],
          doneWhen: ["culprit-report.json 符合 schema 且与确定性 bisect 结果一致"],
        }),
      );

      culpritReport = await readJson<CulpritReport>(culpritPath);
      const culpritErrors = validateCulpritReport(culpritReport, bisectPlan.orderedShas);
      if (culpritErrors.length > 0) {
        throw new Error(`culprit-report 语义校验失败：${culpritErrors.join("；")}`);
      }
      if (
        culpritReport.culpritSha !== culpritDecision.culpritSha ||
        culpritReport.confidence !== culpritDecision.confidence ||
        culpritReport.ddl.classification !== ddl.classification ||
        !sameJson(culpritReport.ddl.files, ddl.files) ||
        !sameJson(culpritReport.bisect.observations, bisectResult.observations) ||
        !sameJson(culpritReport.pathPrior, ranked)
      ) {
        throw new Error("LLM culprit-report 的确定性事实与 core/adapter 结果不一致。");
      }
      const culpritValidation = await world.run("python3", [
        `${scriptsRoot}/validate_mainline_incident.py`,
        "--input",
        culpritPath,
        "--kind",
        "culprit",
        "--schema",
        `${schemasRoot}/culprit-report.schema.json`,
        "--window-shas",
        bisectPlan.orderedShas.join(","),
        "--out",
        culpritValidationPath,
      ]);
      requireSuccess(culpritValidation, "culprit-report 校验");
      artifacts.push(culpritPath, culpritValidationPath);

      if (culpritDecision.culpritSha === null) {
        status = "blocked";
        phaseName = "P1";
        summary = `肇事定位未收敛：${culpritDecision.reasons.join("；")}`;
        report({ workflow: "WF-E4", incident_id: incident.incident_id, phase: "P1", outcome: "blocked", reason: summary });
      } else {
        phase("生成并应用 Revert 计划");
        phaseName = "P2";
        revertPlan = buildRevertPlan(incident.incident_id, culpritDecision.culpritSha, window.failed_main_sha, ddl);
        const planRun = await runAdapter("plan-revert", planPath, [
          "--culprit-sha",
          culpritDecision.culpritSha,
          "--base-sha",
          window.failed_main_sha,
          "--ddl-class",
          ddl.classification,
        ]);
        requireSuccess(planRun, "Revert 计划生成");
        const persistedPlan = await readJson<RevertPlan>(planPath);
        if (
          persistedPlan.allowed !== revertPlan.allowed ||
          persistedPlan.branch !== revertPlan.branch ||
          persistedPlan.baseSha !== revertPlan.baseSha ||
          persistedPlan.culpritSha !== revertPlan.culpritSha ||
          persistedPlan.ddlClassification !== revertPlan.ddlClassification
        ) {
          throw new Error("适配器 Revert 计划与确定性 core 不一致。");
        }
        artifacts.push(planPath);
        report({ workflow: "WF-E4", incident_id: incident.incident_id, phase: "P2", outcome: "revert_plan_ready", allowed: revertPlan.allowed, base_sha: revertPlan.baseSha });

        if (!revertPlan.allowed) {
          status = "wait_human";
          summary = `${revertPlan.reason} 已输出定位报告与回滚/前向热修预案。`;
          report({ workflow: "WF-E4", incident_id: incident.incident_id, phase: "P2", outcome: "waiting_human", reason: summary });
        } else if (!applyApproved) {
          status = "wait_human";
          summary = "Revert 计划已生成；push、PR 创建和合并等待审批台账中的明确批准。";
          report({ workflow: "WF-E4", incident_id: incident.incident_id, phase: "P2", outcome: "waiting_human", reason: summary });
        } else {
          const applyRun = await runAdapter("apply-revert", revertPrPath, [
            "--plan",
            planPath,
            "--approval-ref",
            approvalRef,
            "--apply",
          ]);
          requireSuccess(applyRun, "Revert PR 创建");
          revertPr = await readJson<RevertPrResult>(revertPrPath);
          sideEffects.push(...revertPr.sideEffects);
          artifacts.push(revertPrPath);

          const verifyRun = await runAdapter("verify-revert", verificationPath, [
            "--pr-number",
            String(revertPr.pr_number),
          ]);
          requireSuccess(verifyRun, "Revert PR CI-1 验证");
          const verification = await readJson<VerificationResult>(verificationPath);
          revertPr.state = verification.state;
          revertPr.ci_status = verification.ci_status;
          artifacts.push(verificationPath);

          status = "revert_pr_opened";
          summary = verification.ci_status === "green"
            ? "Revert PR 已创建并通过 CI-1；等待 Merge Queue 合并后触发缺陷 Issue 闭环。"
            : "Revert PR 已创建；CI-1 尚未全绿，由平台事件决定后续修复或重试。";
          report({ workflow: "WF-E4", incident_id: incident.incident_id, phase: "P2", outcome: "revert_pr_opened", revert_pr: revertPr.url, ci_status: revertPr.ci_status });
        }
      }
    }
  }
} catch (error) {
  status = "blocked";
  summary = `WF-E4 阻塞：${String(error)}`;
  report({ workflow: "WF-E4", incident_id: incident.incident_id, phase: phaseName, outcome: "blocked", reason: summary });
}

phase("释放槽位并生成可审计报告");

const releaseRun = await runAdapter("release-slot", releasePath);
if (releaseRun.exitCode === 0) {
  const release = await readJson<ReleaseResult>(releasePath);
  slotReleased = release.released;
  sideEffects.push(...release.sideEffects);
  artifacts.push(releasePath);
  report({ workflow: "WF-E4", incident_id: incident.incident_id, phase: "cleanup", outcome: "slot_released", slot_id: slotId });
} else {
  status = "blocked";
  releaseError = releaseRun.stderr || releaseRun.stdout || "slot release failed";
  summary = `${summary} 槽位释放失败：${releaseError}`;
  report({ workflow: "WF-E4", incident_id: incident.incident_id, phase: "cleanup", outcome: "slot_release_failed", error: releaseError });
}

let stateDocument: StateDocument = {};
try {
  stateDocument = await readJson<StateDocument>(statePath);
} catch {
  stateDocument = {};
}
const approvals = (stateDocument.approvals ?? [])
  .filter((approval) => approval.ref === approvalRef || sideEffects.some((effect) => effect.approvalRef === approval.ref))
  .map((approval) => ({
    ref: approval.ref,
    scope: approval.scope,
    approvedBy: approval.approved_by ?? "human-operator",
  }));

const reportDocument: IncidentReport = {
  incidentId: incident.incident_id,
  status,
  phase: phaseName,
  slot: { id: slotId, released: slotReleased, releaseError: releaseError || undefined },
  reproduction: {
    classification: reproduction.classification,
    evidenceRefs: [incident.evidence.trace, reproductionPath],
  },
  culpritReportPath: eventType === "revert_pr_merged" ? incident.culprit_report_path : culpritReport ? culpritPath : undefined,
  revertPlan: revertPlan,
  revertPr: revertPr
    ? {
        number: revertPr.pr_number,
        url: revertPr.url,
        branch: revertPr.branch,
        state: revertPr.state,
        ciStatus: revertPr.ci_status,
        origin: eventType === "revert_pr_merged" ? "platform_event" : "workflow",
      }
    : undefined,
  defectIssue: defectIssue
    ? {
        number: defectIssue.number,
        url: defectIssue.url,
        state: defectIssue.state,
        planKey: defectIssue.planKey,
        labels: defectIssue.labels,
        queue: "ready_frontier",
        readyFrontier: defectIssue.readyFrontier,
      }
    : undefined,
  governanceIssue: flakeIssue
    ? { number: flakeIssue.number, url: flakeIssue.url, state: flakeIssue.state }
    : undefined,
  approvals,
  sideEffects,
  artifacts,
  summary,
};

let narrative = summary;
try {
  narrative = await responder.ask<string>(
    formatAssignment({
      id: `E4-NARRATIVE-${incident.incident_id}`,
      role: "e4-mainline-responder",
      responsibility: "只写一段简体中文事故叙述，解释确定性结果、人工闸口或阻塞原因。不要修改任何 JSON 事实字段。",
      inputs: [incidentPath, reportDocument.culpritReportPath ?? "", reportDocument.revertPlan ? planPath : "", releasePath],
      outputs: [narrativePath],
      forbidden: ["不修改业务代码、测试、迁移或蓝图", "不执行 Git 或平台写操作", "不把 wait_human/blocked 写成完成"],
      doneWhen: ["incident-narrative.md 只包含叙述，不伪造确定性事实"],
    }),
  );
} catch (error) {
  narrative = summary;
}

const writeReport = await world.run("python3", [
  `${scriptsRoot}/write_mainline_incident_report.py`,
  "--facts-json",
  JSON.stringify(reportDocument),
  "--narrative-text",
  narrative,
  "--state",
  statePath,
  "--schema",
  `${schemasRoot}/mainline-incident-report.schema.json`,
  "--output",
  reportPath,
]);

if (writeReport.exitCode !== 0) {
  const fallback = `${summary}\n\n报告写入失败：${writeReport.stdout}\n${writeReport.stderr}`;
  await artifact.markdown("wf-e4-mainline-incident-fallback", fallback, {
    title: `WF-E4 失败现场 ${incident.incident_id}`,
    description: "确定性报告无法落盘时保留的失败摘要。",
  });
  return {
    conclusion: fallback,
    findings: [
      {
        where: reportPath,
        what: "确定性报告写入或校验失败",
        evidence: `${writeReport.stdout}\n${writeReport.stderr}`,
        status: "verified",
        severity: "high",
      },
    ],
    verified: ["已尝试释放槽位并保留失败摘要"],
    notCovered: ["正式 JSON report 未生成"],
  };
}

const persistedReport = await readJson<IncidentReport>(reportPath);
const persistedErrors = validateIncidentReport(persistedReport);
if (persistedErrors.length > 0) {
  throw new Error(`落盘 incident report 语义校验失败：${persistedErrors.join("；")}`);
}
if (
  persistedReport.status !== status ||
  persistedReport.slot.released !== slotReleased ||
  persistedReport.culpritReportPath !== reportDocument.culpritReportPath ||
  persistedReport.revertPr?.origin !== reportDocument.revertPr?.origin ||
  persistedReport.defectIssue?.number !== reportDocument.defectIssue?.number
) {
  throw new Error("落盘 incident report 与确定性事实不一致。");
}

const reportValidation = await world.run("python3", [
  `${scriptsRoot}/validate_mainline_incident.py`,
  "--input",
  reportPath,
  "--kind",
  "report",
  "--schema",
  `${schemasRoot}/mainline-incident-report.schema.json`,
  "--require-released",
  "--out",
  reportValidationPath,
]);
requireSuccess(reportValidation, "incident report 校验");
artifacts.push(reportValidationPath);

await artifact.file("wf-e4-mainline-incident-report", reportPath, {
  title: `WF-E4 主干事件报告 ${incident.incident_id}`,
  description: "包含复现分类、肇事定位、Revert/Issue 闭环、副作用批准、ready_frontier 与槽位释放审计。",
  primary: true,
});

const auditRun = await world.run("python3", [
  `${scriptsRoot}/audit_mainline_incident.py`,
  "--report",
  reportPath,
  "--state",
  statePath,
  "--adapter",
  adapter,
  "--out",
  auditPath,
]);
if (auditRun.exitCode === 0) {
  const auditResult = await readJson<AuditResult>(auditPath);
  auditFindings = auditResult.findings;
} else {
  const auditResult = await readJson<AuditResult>(auditPath);
  auditFindings = auditResult.findings;
  if (status !== "blocked") {
    throw new Error(`WF-E4 审计失败：${auditRun.stdout}\n${auditRun.stderr}`);
  }
}
artifacts.push(auditPath);

report({
  workflow: "WF-E4",
  incident_id: incident.incident_id,
  status,
  phase: phaseName,
  slot_released: slotReleased,
  revert_pr: revertPr?.url ?? null,
  defect_issue: defectIssue?.url ?? flakeIssue?.url ?? null,
  audit_findings: auditFindings,
});

const finalReport: WorkflowReport = {
  conclusion: `${status}：${summary}`,
  findings: auditFindings.map((finding) => ({
    where: reportPath,
    what: finding.message,
    evidence: finding.code,
    status: "verified",
    severity: finding.severity === "critical" ? "high" : finding.severity === "high" ? "high" : finding.severity === "medium" ? "medium" : "low",
  })),
  verified: [
    "CI-2 输入通过 ci2-mainline-incident.schema.json 与语义校验",
    "复现、窗口、bisect、Revert、Issue 与槽位操作均由 scripts/mainline_incident_adapter.py 执行",
    "culprit-report 的确定性事实与 core/adapter 结果逐项比对",
    "write_mainline_incident_report.py 将确定性事实与 ledger/审批台账对账后落盘",
    "validate_mainline_incident.py 与 audit_mainline_incident.py 校验报告、ready_frontier 和槽位释放",
  ],
  notCovered: [
    adapter === "fake"
      ? "本次使用 fake adapter，没有执行真实 Git、CI 或托管平台副作用"
      : "真实平台写操作仅在 applyApproved=true 且审批台账校验通过时执行；合并与 CI 后续由平台事件接管",
  ],
};

return finalReport;
