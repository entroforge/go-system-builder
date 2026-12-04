// Pure TypeScript core for the WF-E4 mainline-incident dynamic workflow.
//
// No I/O and no ZCode facade access: every export is deterministic and unit-testable.
// build.py strips `export` and inlines this module into the generated .dwf.ts.

export type ReproClassification =
  | "stable_failure"
  | "new_flake"
  | "known_flake"
  | "infra_flake"
  | "blocked";

export type DdlClassification = "none" | "safe_expand" | "irreversible" | "unknown";

export type IncidentStatus =
  | "completed"
  | "wait_human"
  | "blocked"
  | "flake_governance"
  | "revert_pr_opened"
  | "defect_issue_opened";

export interface ReproRun {
  signature: string;
  passed: boolean;
  environmentHealthy: boolean;
  knownFlake: boolean;
}

export interface ReproDecision {
  classification: ReproClassification;
  stableSignatures: string[];
  reason: string;
}

export interface MigrationSample {
  path: string;
  content: string;
  format?: string;
  declaredPhase?: "expand" | "contract" | "unknown";
  parseError?: string;
}

export interface DdlDecision {
  classification: DdlClassification;
  files: string[];
  reasons: string[];
}

export interface CommitCandidate {
  sha: string;
  paths: string[];
  prNumber?: number;
  planKey?: string;
}

export interface RankedCommit extends CommitCandidate {
  score: number;
  matchedPaths: string[];
}

export interface BisectObservation {
  sha: string;
  result: "pass" | "fail" | "flaky";
  signature?: string;
}

export interface CulpritDecision {
  culpritSha: string | null;
  confidence: "confirmed" | "inconclusive";
  reasons: string[];
}

export interface CulpritReport {
  incidentId: string;
  repo: string;
  failedMainSha: string;
  lastGreenSha: string;
  culpritSha: string | null;
  confidence: "confirmed" | "inconclusive";
  affectedFlows: string[];
  pathPrior: RankedCommit[];
  bisect: {
    orderedShas: string[];
    maxSteps: number;
    observations: BisectObservation[];
    noisePolicy: string;
  };
  ddl: DdlDecision;
  evidenceRefs: string[];
}

export interface RevertPlan {
  incidentId: string;
  culpritSha: string;
  baseSha: string;
  branch: string;
  mode: "revert";
  allowed: boolean;
  requiresHumanApproval: true;
  ddlClassification: DdlClassification;
  reason: string;
  forbidden: ["push_main", "roll_forward"];
}

export interface SideEffectRecord {
  kind: "allocate_slot" | "release_slot" | "push_branch" | "create_pr" | "create_issue" | "push_main" | "roll_forward";
  idempotencyKey: string;
  status: "planned" | "applied" | "failed" | "already_applied";
  approvalRef?: string;
  externalRef?: string;
}

export interface IncidentReport {
  incidentId: string;
  status: IncidentStatus;
  phase: string;
  slot: {
    id: string;
    released: boolean;
    releaseError?: string;
  };
  reproduction: {
    classification: ReproClassification;
    evidenceRefs: string[];
  };
  culpritReportPath?: string;
  revertPlan?: RevertPlan;
  revertPr?: {
    number: number;
    url: string;
    branch: string;
    state: "open" | "merged" | "closed";
    ciStatus: "green" | "red" | "pending" | "unknown";
    origin: "platform_event" | "workflow";
  };
  defectIssue?: {
    number: number;
    url: string;
    state: "open" | "closed";
    planKey: string;
    labels: string[];
    queue: string;
    readyFrontier: boolean;
  };
  governanceIssue?: {
    number: number;
    url: string;
    state: "open" | "closed";
  };
  approvals: {
    ref: string;
    scope: string;
    approvedBy: string;
  }[];
  sideEffects: SideEffectRecord[];
  artifacts: string[];
  summary: string;
}

export interface Assignment {
  id: string;
  role: string;
  responsibility: string;
  inputs: string[];
  outputs: string[];
  forbidden: string[];
  doneWhen: string[];
}

export function stripFrontmatter(markdown: string): string {
  const normalized = markdown.replace(/\r\n/g, "\n");
  if (!normalized.startsWith("---\n")) {
    return normalized.trim();
  }
  const endIdx = normalized.indexOf("\n---\n", 4);
  if (endIdx === -1) {
    return normalized.trim();
  }
  return normalized.slice(endIdx + 5).trim();
}

export function formatAssignment(a: Assignment): string {
  return [
    `# Assignment: ${a.id}`,
    `- Role: ${a.role}`,
    `- Responsibility: ${a.responsibility}`,
    "",
    "## Inputs (请使用你的文件工具自行读取)",
    ...a.inputs.filter((path) => path.trim().length > 0).map((path) => `- ${path}`),
    "",
    "## Expected Outputs",
    ...a.outputs.map((path) => `- ${path}`),
    "",
    "## Forbidden Actions",
    ...a.forbidden.map((item) => `- ${item}`),
    "",
    "## Done When",
    ...a.doneWhen.map((item) => `- ${item}`),
  ].join("\n");
}

export function fnv1a(value: string): string {
  let hash = 0x811c9dc5;
  for (let i = 0; i < value.length; i += 1) {
    hash ^= value.charCodeAt(i);
    hash = Math.imul(hash, 0x01000193);
  }
  return (hash >>> 0).toString(16).padStart(8, "0");
}

export function deriveIncidentId(repo: string, failedMainSha: string, failureFingerprint: string): string {
  const identity = `${repo.trim()}|${failedMainSha.trim()}|${failureFingerprint.trim()}`;
  return `e4-${fnv1a(identity)}-${fnv1a(identity.split("").reverse().join(""))}`;
}

export function classifyReproduction(runs: ReproRun[], minConsecutiveFailures = 2): ReproDecision {
  if (runs.length === 0) {
    return { classification: "blocked", stableSignatures: [], reason: "没有可用的复现运行记录。" };
  }
  if (runs.some((run) => !run.environmentHealthy)) {
    return { classification: "infra_flake", stableSignatures: [], reason: "至少一次运行的环境健康探针失败。" };
  }

  const knownFlakeFailure = runs.some((run) => run.knownFlake && !run.passed);
  if (knownFlakeFailure) {
    return { classification: "known_flake", stableSignatures: [], reason: "失败签名命中已知 Flake 隔离表。" };
  }

  const required = Math.max(2, minConsecutiveFailures);
  const stableSignatures: string[] = [];
  for (let i = 0; i <= runs.length - required; i += 1) {
    const window = runs.slice(i, i + required);
    const first = window[0];
    if (!first || first.passed) continue;
    if (window.every((run) => !run.passed && run.signature === first.signature)) {
      stableSignatures.push(first.signature);
    }
  }

  if (stableSignatures.length > 0) {
    return {
      classification: "stable_failure",
      stableSignatures: Array.from(new Set(stableSignatures)),
      reason: `连续 ${required} 次在健康环境中以相同签名失败。`,
    };
  }

  if (runs.every((run) => run.passed)) {
    return { classification: "new_flake", stableSignatures: [], reason: "当前 main 无法稳定复现失败。" };
  }

  return {
    classification: "new_flake",
    stableSignatures: [],
    reason: "失败签名不稳定或 pass/fail 混合，不能据此回滚。",
  };
}

export const DESTRUCTIVE_SQL = [
  /\bDROP\s+(TABLE|COLUMN|SCHEMA|DATABASE)\b/i,
  /\bTRUNCATE\s+(TABLE\s+)?[A-Z0-9_"`.]+/i,
  /\bDELETE\s+FROM\b/i,
  /\bALTER\s+TABLE\b[\s\S]*\bDROP\b/i,
];

export const EXPAND_SQL = [
  /\bADD\s+COLUMN\b/i,
  /\bCREATE\s+(TABLE|INDEX|UNIQUE\s+INDEX)\b/i,
  /\bALTER\s+TABLE\b[\s\S]*\bADD\b/i,
];

export const MIGRATION_PATH = [
  /(^|\/)(migrations?|db\/migrate|db\/migration|database\/migrations?|prisma\/migrations)(\/|$)/i,
  /(^|\/)db\/changelog(\/|$)/i,
  /(^|\/)src\/main\/resources\/db\/(migration|changelog)(\/|$)/i,
];

export function isMigrationPath(path: string): boolean {
  return MIGRATION_PATH.some((pattern) => pattern.test(path)) || /\.sql$/i.test(path);
}

export function classifyDdl(samples: MigrationSample[], changedFiles: string[] = []): DdlDecision {
  const candidatePaths = new Set(changedFiles.filter((path) => isMigrationPath(path)));
  for (const sample of samples) {
    if (isMigrationPath(sample.path) || sample.declaredPhase || sample.parseError || sample.format) {
      candidatePaths.add(sample.path);
    }
  }
  const byPath = new Map(samples.map((sample) => [sample.path, sample]));
  const migrationSamples: MigrationSample[] = Array.from(candidatePaths).map((path) => {
    const sample = byPath.get(path);
    if (sample) return sample;
    return { path, content: "", declaredPhase: "unknown", parseError: "迁移文件存在但适配器未提供可解析内容。" };
  });

  if (migrationSamples.length === 0) {
    return { classification: "none", files: [], reasons: ["变更窗口没有迁移文件。"] };
  }

  const files: string[] = [];
  const reasons: string[] = [];
  let sawExpand = false;
  let sawUnknown = false;

  for (const sample of migrationSamples) {
    files.push(sample.path);
    if (sample.parseError) {
      sawUnknown = true;
      reasons.push(`${sample.path}: 迁移解析失败（${sample.parseError}）。`);
      continue;
    }
    if (sample.declaredPhase === "contract") {
      reasons.push(`${sample.path}: 声明为 Contraction 阶段。`);
      return { classification: "irreversible", files, reasons };
    }
    if (DESTRUCTIVE_SQL.some((pattern) => pattern.test(sample.content))) {
      reasons.push(`${sample.path}: 命中删列、删表、清空或删除数据模式。`);
      return { classification: "irreversible", files, reasons };
    }
    if (sample.declaredPhase === "unknown") {
      sawUnknown = true;
      reasons.push(`${sample.path}: 迁移阶段未知。`);
      continue;
    }
    if (EXPAND_SQL.some((pattern) => pattern.test(sample.content))) {
      sawExpand = true;
      continue;
    }
    sawUnknown = true;
    reasons.push(`${sample.path}: 无法识别为向后兼容的 Expand 迁移。`);
  }

  if (sawUnknown) {
    return { classification: "unknown", files, reasons };
  }
  if (sawExpand) {
    return { classification: "safe_expand", files, reasons: ["全部识别为向后兼容的 Expand 迁移。"] };
  }
  return { classification: "unknown", files, reasons: ["没有可判定阶段的迁移。"] };
}

export function rankCommitsByPathPrior(commits: CommitCandidate[], affectedPaths: string[]): RankedCommit[] {
  const normalized = affectedPaths.map((path) => path.replace(/^\.\//, "").toLowerCase());
  // Path prior is a score only. It must never reorder the topological commit window.
  return commits.map((commit) => {
    const matchedPaths = commit.paths.filter((path) => {
      const candidate = path.replace(/^\.\//, "").toLowerCase();
      return normalized.some((affected) => candidate === affected || candidate.startsWith(`${affected}/`) || affected.startsWith(`${candidate}/`));
    });
    const migrationRisk = commit.paths.some((path) => isMigrationPath(path)) ? 3 : 0;
    return { ...commit, matchedPaths, score: matchedPaths.length * 5 + migrationRisk };
  });
}

export function planBisect(
  commits: CommitCandidate[],
  affectedPaths: string[],
  maxSteps = 8,
  lastGreenSha?: string,
  failedMainSha?: string,
): {
  orderedShas: string[];
  maxSteps: number;
  noisePolicy: string;
  requireBoundaryConfirmation: boolean;
} {
  const ranked = rankCommitsByPathPrior(commits, affectedPaths);
  const orderedShas = ranked.map((commit) => commit.sha);
  if (lastGreenSha && !orderedShas.includes(lastGreenSha)) orderedShas.unshift(lastGreenSha);
  if (failedMainSha && !orderedShas.includes(failedMainSha)) orderedShas.push(failedMainSha);
  const safeMax = Math.max(1, Math.min(maxSteps, Math.max(1, orderedShas.length)));
  return {
    orderedShas,
    maxSteps: safeMax,
    noisePolicy: "任何 pass/fail 混合或无法确认的边界均判定 inconclusive，禁止 Revert。",
    requireBoundaryConfirmation: true,
  };
}

export function mergeBisectEvidence(
  orderedShas: string[],
  observations: BisectObservation[],
  lastGreenSha: string,
  failedMainSha: string,
): CulpritDecision {
  const bySha = new Map<string, BisectObservation[]>();
  for (const observation of observations) {
    const bucket = bySha.get(observation.sha) ?? [];
    bucket.push(observation);
    bySha.set(observation.sha, bucket);
  }

  for (const [sha, bucket] of bySha.entries()) {
    const hasPass = bucket.some((item) => item.result === "pass");
    const hasFail = bucket.some((item) => item.result === "fail");
    if (hasPass && hasFail || bucket.some((item) => item.result === "flaky")) {
      return {
        culpritSha: null,
        confidence: "inconclusive",
        reasons: [`${sha} 的 bisect 结果含噪声或 pass/fail 混合。`],
      };
    }
  }

  const lastGreenObservation = bySha.get(lastGreenSha)?.find((item) => item.result === "pass");
  const failedObservation = bySha.get(failedMainSha)?.find((item) => item.result === "fail");
  if (!lastGreenObservation || !failedObservation) {
    return {
      culpritSha: null,
      confidence: "inconclusive",
      reasons: ["缺少上次绿灯或当前失败 SHA 的确定性边界证据。"],
    };
  }

  const greenIndex = orderedShas.indexOf(lastGreenSha);
  const failedIndex = orderedShas.indexOf(failedMainSha);
  if (greenIndex < 0 || failedIndex < 0 || greenIndex >= failedIndex) {
    return {
      culpritSha: null,
      confidence: "inconclusive",
      reasons: ["变更窗口顺序与 last_green/failed_main 边界不一致。"],
    };
  }

  const failing = orderedShas
    .slice(greenIndex + 1, failedIndex + 1)
    .filter((sha) => bySha.get(sha)?.some((item) => item.result === "fail"));
  if (failing.length === 0) {
    return { culpritSha: null, confidence: "inconclusive", reasons: ["窗口内没有确定性失败提交。"] };
  }

  const culpritSha = failing[0] ?? null;
  return {
    culpritSha,
    confidence: culpritSha === null ? "inconclusive" : "confirmed",
    reasons: culpritSha === null ? [] : ["最后一次绿灯之后的首个确定性失败提交。"],
  };
}

export function buildRevertPlan(incidentId: string, culpritSha: string, baseSha: string, ddl: DdlDecision): RevertPlan {
  const allowed = ddl.classification === "none" || ddl.classification === "safe_expand";
  return {
    incidentId,
    culpritSha,
    baseSha,
    branch: `revert/${culpritSha}`,
    mode: "revert",
    allowed,
    requiresHumanApproval: true,
    ddlClassification: ddl.classification,
    reason: allowed ? "肇事提交仅含业务代码或向后兼容 Expand 迁移。" : "肇事提交包含不可逆或未知 DDL，必须由人类裁决。",
    forbidden: ["push_main", "roll_forward"],
  };
}

export function validateCulpritReport(report: CulpritReport, windowShas: string[]): string[] {
  const errors: string[] = [];
  if (!report.incidentId.trim()) errors.push("incidentId 不能为空。");
  if (!report.repo.trim()) errors.push("repo 不能为空。");
  if (!report.lastGreenSha.trim() || !report.failedMainSha.trim()) errors.push("主干边界 SHA 不能为空。");
  if (report.confidence === "confirmed" && (!report.culpritSha || !windowShas.includes(report.culpritSha))) {
    errors.push("confirmed 报告的 culpritSha 必须位于变更窗口内。");
  }
  if (report.confidence === "inconclusive" && report.culpritSha !== null) {
    errors.push("inconclusive 报告不得指定 culpritSha。");
  }
  if (report.ddl.classification === "irreversible" && report.confidence === "confirmed" && !report.culpritSha) {
    errors.push("不可逆 DDL 报告必须保留肇事 SHA。");
  }
  if (report.bisect.observations.length === 0) errors.push("bisect observations 不能为空。");
  if (report.evidenceRefs.length === 0) errors.push("evidenceRefs 不能为空。");
  return errors;
}

export function validateIncidentReport(report: IncidentReport): string[] {
  const errors: string[] = [];
  if (!report.incidentId.trim()) errors.push("incidentId 不能为空。");
  if (!report.slot.id.trim()) errors.push("slot.id 不能为空。");
  if (!report.slot.released && !(report.status === "blocked" && report.slot.releaseError?.trim())) {
    errors.push("终态报告必须确认 slot.released=true；失败释放时必须 status=blocked 且记录 releaseError。");
  }
  if (report.sideEffects.some((effect) => effect.kind === "push_main")) errors.push("严禁直推 main。");
  if (report.sideEffects.some((effect) => effect.kind === "roll_forward")) errors.push("严禁 roll-forward 修改业务代码。");

  const approvalRefs = new Set(report.approvals.map((approval) => approval.ref));
  for (const approval of report.approvals) {
    if (approval.scope !== report.incidentId && approval.scope !== "*") {
      errors.push(`批准记录 ${approval.ref} 的 scope 不匹配。`);
    }
  }
  for (const effect of report.sideEffects) {
    if (["push_branch", "create_pr", "create_issue"].includes(effect.kind) && !effect.approvalRef?.trim()) {
      errors.push(`${effect.kind} 缺少 approvalRef。`);
    } else if (["push_branch", "create_pr", "create_issue"].includes(effect.kind) && !approvalRefs.has(effect.approvalRef ?? "")) {
      errors.push(`${effect.kind} 的 approvalRef 不在审批台账中。`);
    }
  }

  if (report.revertPr && report.revertPr.origin !== "platform_event" && report.revertPr.origin !== "workflow") {
    errors.push("revertPr.origin 必须明确为 platform_event 或 workflow。");
  }
  if (report.status === "wait_human" && report.revertPr) {
    if (report.revertPr.origin !== "platform_event" || report.revertPr.state !== "merged") {
      errors.push("wait_human 只能保留平台事件确认已合并的 Revert PR，不能掩盖工作流越权创建 PR。");
    }
  }
  if (report.status === "revert_pr_opened" && !report.revertPr) {
    errors.push("revert_pr_opened 状态必须包含 revertPr。");
  }
  if (report.status === "defect_issue_opened" && !report.defectIssue) {
    errors.push("defect_issue_opened 状态必须包含 defectIssue。");
  }
  if (report.defectIssue && report.revertPr?.state !== "merged") {
    errors.push("缺陷 Issue 只能在 Revert PR 合并后创建。");
  }
  if (report.defectIssue) {
    if (!report.defectIssue.planKey.trim()) errors.push("缺陷 Issue 必须包含 planKey。");
    if (!report.defectIssue.labels.includes("wf-e4")) errors.push("缺陷 Issue 必须包含 wf-e4 label。");
    if (report.defectIssue.queue !== "ready_frontier" || !report.defectIssue.readyFrontier) {
      errors.push("缺陷 Issue 必须真实进入 ready_frontier。");
    }
  }
  if (report.status === "flake_governance" && !["new_flake", "known_flake", "infra_flake"].includes(report.reproduction.classification)) {
    errors.push("flake_governance 状态的 reproduction 必须是 Flake 分类。");
  }
  return errors;
}

export function parseJsonObject<T>(text: string): T {
  const value: unknown = JSON.parse(text);
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    throw new Error("期望 JSON object。");
  }
  return value as T;
}

export function renderIncidentSummary(report: IncidentReport): string {
  return [
    `# WF-E4 ${report.incidentId}`,
    "",
    `- 状态：${report.status}`,
    `- 阶段：${report.phase}`,
    `- 槽位：${report.slot.id}（released=${report.slot.released}）`,
    `- 复现分类：${report.reproduction.classification}`,
    `- Revert PR：${report.revertPr?.url ?? "无"}`,
    `- 缺陷 Issue：${report.defectIssue?.url ?? "无"}`,
    "",
    report.summary,
  ].join("\n");
}
