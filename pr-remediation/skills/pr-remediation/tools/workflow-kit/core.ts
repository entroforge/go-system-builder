export const WORKFLOW_VERSION = "1.2.0";
export const MAX_CUMULATIVE_ROUNDS = 3;
export const MAX_LOCAL_VERIFICATION_ROUNDS = 2;
export const INVESTIGATOR_AFTER_SAME_FAILURE_ROUNDS = 2;

export type TriggerKind =
  | "ci_failed"
  | "merge_conflict"
  | "review_request_changes"
  | "t4_reject";

export type CiStatus = "failed" | "flaky" | "infra_failure" | "passed";
export type RootCause =
  | "rebase_conflict"
  | "implementation_defect"
  | "fixture_compatibility"
  | "design_conflict";
export type ReviewClassification =
  | "implementation_issue"
  | "locked_spec_change"
  | "non_blocking";
export type RepairRole = "remediator" | "tester";
export type RemediationStatus =
  | "pr_repushed"
  | "blocked"
  | "blocked::design"
  | "ignored_flaky"
  | "ignored_infra"
  | "ignored_non_blocking"
  | "wait_human";

export interface DesignTarget {
  asset_dir: string;
  target: "foundation" | "ui-system" | `subsystem:${string}`;
  change_class: "Class B" | "Class C";
}

export interface IssueIdentity {
  issue_number: number;
  plan_key: string;
  branch: string;
  write_paths: string[];
  docs_anchors: string[];
  required_acs: string[];
}

export interface CiPayload {
  status: CiStatus;
  attempt: number;
  max_attempts: number;
  failed_tests: string[];
  logs_path: string;
  trace_paths: string[];
}

export interface MergePayload {
  base_branch: string;
  base_sha: string;
  head_sha: string;
  conflict_files: string[];
}

export interface ReviewCommentPayload {
  id: string;
  platform_id: string;
  path?: string;
  line?: number;
  body: string;
}

export interface ReviewPayload {
  state: "request_changes";
  comments: ReviewCommentPayload[];
}

export interface T4Payload {
  verdict: "reject";
  report_path: string;
  findings: string[];
}

export interface RemediationEvent {
  schema_version: "1.0";
  event_id: string;
  trigger: TriggerKind;
  pr_number: number;
  issue: IssueIdentity;
  repro_argv: string[];
  design_target?: DesignTarget;
  ci?: CiPayload;
  merge?: MergePayload;
  review?: ReviewPayload;
  t4?: T4Payload;
  cumulative_rounds: number;
  same_failure_rounds: number;
}

export interface CommandResult {
  exitCode: number;
  stdout: string;
  stderr: string;
}

export interface SlotHandle {
  id: string;
  worktree_path: string;
  port_group: number[];
  database_schema: string;
  acquired: boolean;
}

export interface SlotReleaseResult {
  result: CommandResult;
  worktree_preserved: boolean;
}

export interface PrMetadata {
  number: number;
  branch: string;
  issue_number: number;
  state: "open" | "closed" | "merged";
  base_branch: string;
  head_sha: string;
}

export interface ReviewComment {
  id: string;
  path?: string;
  line?: number;
  body: string;
}

export interface ReviewClassificationItem {
  comment_id: string;
  classification: ReviewClassification;
  rationale: string;
}

export interface TriageDecision {
  root_cause: RootCause;
  summary: string;
  evidence_paths: string[];
  recommended_role: RepairRole;
  review_classifications?: ReviewClassificationItem[];
}

export interface InvestigationDecision {
  classification: "implementation_defect" | "design_conflict";
  root_cause: RootCause;
  summary: string;
  evidence_paths: string[];
  /** WF-E1 owner 定义的完整 Repair Contract；WF-E2 只透传，不复制其 schema。 */
  repair_contract: Record<string, unknown>;
}

export interface RepairRequest {
  role: RepairRole;
  root_cause: RootCause;
  worktree_path: string;
  write_paths: string[];
  round: number;
  feedback: string[];
  repair_contract?: Record<string, unknown>;
}

export interface RepairOutcome {
  summary: string;
  evidence_paths: string[];
  test_diff_justification?: string;
}

export interface RemediationState {
  same_failure_rounds: number;
  cumulative_rounds: number;
}

export interface RemediationContext {
  run_id: string;
  workflow_version: string;
  apply_side_effects: boolean;
  apply_approved: boolean;
  report?: (item: unknown) => void;
}

export interface DcrInput {
  event_id: string;
  source_plan_key: string;
  source_pr: number;
  source_branch: string;
  target: DesignTarget["target"];
  target_asset_dir: string;
  change_class: DesignTarget["change_class"];
  conflicting_anchors: string[];
  factual_evidence: string[];
  proposed_resolution: string;
}

export interface DcrWriteReceipt {
  id: string;
  path: string;
  result: CommandResult;
}

export interface RemediationAdapter {
  validateEvent(eventPath: string): Promise<CommandResult>;
  readResult(eventId: string): Promise<RemediationResult | null>;
  readState(eventId: string): Promise<RemediationState>;
  writeState(eventId: string, state: RemediationState): Promise<CommandResult>;
  getPr(prNumber: number): Promise<PrMetadata>;
  getReviewComments(prNumber: number): Promise<ReviewComment[]>;
  getCumulativeRounds(prNumber: number): Promise<number>;
  setCumulativeRounds(prNumber: number, round: number): Promise<CommandResult>;
  acquireSlot(event: RemediationEvent, pr: PrMetadata): Promise<SlotHandle>;
  releaseSlot(slot: SlotHandle, preserveWorktree: boolean): Promise<SlotReleaseResult>;
  fetchPrBranch(branch: string, worktreePath: string): Promise<CommandResult>;
  revParse(worktreePath: string, ref: string): Promise<CommandResult>;
  gitStatus(worktreePath: string): Promise<CommandResult>;
  listChangedFiles(worktreePath: string, baseRef: string): Promise<string[]>;
  validateWriteScope(
    worktreePath: string,
    event: RemediationEvent,
    role: RepairRole,
    baseRef: string,
  ): Promise<CommandResult>;
  checkpoint(worktreePath: string, message: string): Promise<CommandResult>;
  rebase(worktreePath: string, baseBranch: string): Promise<CommandResult>;
  continueRebase(worktreePath: string): Promise<CommandResult>;
  hasChanges(worktreePath: string): Promise<boolean>;
  runStaticGate(worktreePath: string): Promise<CommandResult>;
  runFailedFlow(worktreePath: string, argv: string[]): Promise<CommandResult>;
  runTestSuiteGovernance(
    worktreePath: string,
    planKey: string,
    requiredAcs: string[],
  ): Promise<CommandResult>;
  push(
    worktreePath: string,
    branch: string,
    forceWithLease: boolean,
  ): Promise<CommandResult>;
  postPrComment(prNumber: number, body: string): Promise<CommandResult>;
  writeDcr(input: DcrInput): Promise<DcrWriteReceipt>;
  writeResult(result: RemediationResult): Promise<CommandResult>;
}

export interface RemediationAgentPorts {
  triage(
    event: RemediationEvent,
    pr: PrMetadata,
    comments: ReviewComment[],
    worktreePath: string,
  ): PromiseLike<TriageDecision>;
  investigate(
    event: RemediationEvent,
    triage: TriageDecision,
    failures: string[],
    worktreePath: string,
  ): PromiseLike<InvestigationDecision>;
  repair(request: RepairRequest): PromiseLike<RepairOutcome>;
}

export interface RemediationAction {
  phase: "P0" | "P1" | "P2" | "P3";
  actor: string;
  summary: string;
  evidence_paths: string[];
}

export interface PushRecord {
  branch: string;
  force_with_lease: boolean;
  before_sha: string;
  after_sha: string;
}

export interface SlotRecord {
  id: string;
  acquired: boolean;
  released: boolean;
}

export interface DcrRecord {
  id: string;
  path: string;
}

export interface InvestigatorRecord {
  invoked: boolean;
  contract_path?: string;
}

export interface GateRecord {
  static: "passed" | "failed" | "not_run";
  failed_flow: "passed" | "failed" | "not_run";
  test_suite: "passed" | "failed" | "not_run";
}

export interface CleanupRecord {
  released: boolean;
  worktree_preserved: boolean;
  errors: string[];
}

export interface RemediationResult {
  schema_version: "1.0";
  run_id: string;
  workflow_version: string;
  event_id: string;
  status: RemediationStatus;
  pr_number: number;
  issue_number: number;
  plan_key: string;
  branch: string;
  round: number;
  same_failure_rounds: number;
  root_cause?: RootCause;
  reason: string;
  actions: RemediationAction[];
  push?: PushRecord;
  slot: SlotRecord;
  dcr?: DcrRecord;
  investigator?: InvestigatorRecord;
  gates: GateRecord;
  cleanup: CleanupRecord;
  test_diff_justification?: string;
}

export interface PreparedRemediation {
  eventPath: string;
  event: RemediationEvent;
  adapter: RemediationAdapter;
  agents: RemediationAgentPorts;
  context: RemediationContext;
  actions: RemediationAction[];
  slot: SlotHandle;
  pr: PrMetadata;
  consumedRounds: number;
  sameFailureRounds: number;
  repairBaseRef: string;
}

export interface TriagedRemediation extends PreparedRemediation {
  triage: TriageDecision;
  investigated: boolean;
  investigationDecision?: InvestigationDecision;
}

export interface RepairedRemediation extends TriagedRemediation {
  round: number;
  gates: GateRecord;
  testDiffJustification?: string;
  rebased: boolean;
}

export type PhaseResult<T> =
  | {
      done: true;
      result: RemediationResult;
      cleanupSlot?: { slot: SlotHandle; adapter: RemediationAdapter };
    }
  | { done: false; state: T };

export interface TriggerDecision {
  actionable: boolean;
  status?: "ignored_flaky" | "ignored_infra" | "ignored_non_blocking";
  reason: string;
}

export interface TriageValidation {
  valid: boolean;
  reason: string;
  designConflict: boolean;
  nonBlockingReview: boolean;
}

export function stableHash(value: string): number {
  let hash = 2166136261;
  for (let index = 0; index < value.length; index += 1) {
    hash ^= value.charCodeAt(index);
    hash = Math.imul(hash, 16777619);
  }
  return hash >>> 0;
}

export function sanitizeSlotId(value: string): string {
  const sanitized = value.replace(/[^A-Za-z0-9_.-]+/g, "-").replace(/^-+|-+$/g, "");
  return sanitized.length > 0 ? sanitized : "wf-e2";
}

export function triggerDecision(event: RemediationEvent): TriggerDecision {
  if (event.trigger !== "ci_failed") {
    return { actionable: true, reason: "trigger is actionable" };
  }
  if (event.ci?.status === "flaky") {
    return {
      actionable: false,
      status: "ignored_flaky",
      reason: "CI-1 classified the failure as flaky; WF-E2 must not modify business code",
    };
  }
  if (event.ci?.status === "infra_failure") {
    return {
      actionable: false,
      status: "ignored_infra",
      reason: "CI-1 classified the failure as infrastructure noise; platform retry owns it",
    };
  }
  if (event.ci?.status !== "failed") {
    return {
      actionable: false,
      status: "ignored_non_blocking",
      reason: "CI-1 did not confirm a persistent failed state",
    };
  }
  return { actionable: true, reason: "CI-1 confirmed persistent failure" };
}

export function cumulativeRoundExhausted(consumedRounds: number): boolean {
  return consumedRounds >= MAX_CUMULATIVE_ROUNDS;
}

export function shouldInvokeInvestigator(
  sameFailureRounds: number,
  localFailuresSinceInvestigation: number,
  alreadyInvestigated: boolean,
): boolean {
  if (alreadyInvestigated) return false;
  return (
    sameFailureRounds >= INVESTIGATOR_AFTER_SAME_FAILURE_ROUNDS ||
    localFailuresSinceInvestigation >= MAX_LOCAL_VERIFICATION_ROUNDS
  );
}

export function aggregateReviewClassifications(
  items: ReviewClassificationItem[] | undefined,
): ReviewClassification {
  if (items === undefined || items.length === 0) return "implementation_issue";
  if (items.some((item) => item.classification === "locked_spec_change")) {
    return "locked_spec_change";
  }
  if (items.every((item) => item.classification === "non_blocking")) {
    return "non_blocking";
  }
  return "implementation_issue";
}

export function validateTriageDecision(
  event: RemediationEvent,
  triage: TriageDecision,
  platformComments: ReviewComment[] = [],
): TriageValidation {
  if (triage.evidence_paths.length === 0) {
    return {
      valid: false,
      reason: "triage must cite evidence paths",
      designConflict: false,
      nonBlockingReview: false,
    };
  }

  if (event.trigger === "merge_conflict") {
    if (triage.root_cause !== "rebase_conflict" && triage.root_cause !== "design_conflict") {
      return {
        valid: false,
        reason: "merge conflict triage must be rebase_conflict or design_conflict",
        designConflict: false,
        nonBlockingReview: false,
      };
    }
  }

  if (event.trigger === "review_request_changes") {
    const expectedIds =
      platformComments.length > 0
        ? platformComments.map((comment) => comment.id)
        : event.review?.comments.map((comment) => comment.platform_id) ?? [];
    const actualIds = triage.review_classifications?.map((item) => item.comment_id) ?? [];
    if (
      expectedIds.length === 0 ||
      actualIds.length !== expectedIds.length ||
      expectedIds.some((id) => !actualIds.includes(id))
    ) {
      return {
        valid: false,
        reason: "every platform Review comment ID must receive a semantic classification",
        designConflict: false,
        nonBlockingReview: false,
      };
    }
  }

  const reviewClass = aggregateReviewClassifications(triage.review_classifications);
  const designConflict =
    triage.root_cause === "design_conflict" || reviewClass === "locked_spec_change";
  const nonBlockingReview =
    event.trigger === "review_request_changes" && reviewClass === "non_blocking";

  return { valid: true, reason: "triage is coherent", designConflict, nonBlockingReview };
}

export function repairRoleFor(rootCause: RootCause): RepairRole {
  return rootCause === "fixture_compatibility" ? "tester" : "remediator";
}

export function pathMatchesRoot(path: string, root: string): boolean {
  const normalizedRoot = root.replace(/\/+$/, "");
  return path === normalizedRoot || path.startsWith(`${normalizedRoot}/`);
}

export function writePathViolations(
  changedFiles: string[],
  allowedRoots: string[],
  role: RepairRole,
): string[] {
  const roots = role === "tester" ? ["tests/fixtures/"] : allowedRoots;
  return changedFiles.filter(
    (path) => !roots.some((root) => root.trim().length > 0 && pathMatchesRoot(path, root)),
  );
}

export function buildPushArgs(branch: string, forceWithLease: boolean): string[] {
  return forceWithLease
    ? ["push", "--force-with-lease", "origin", branch]
    : ["push", "origin", branch];
}

export function assertSameBranch(expectedBranch: string, actualBranch: string): boolean {
  return expectedBranch === actualBranch;
}

export function deriveTargetAssetDir(docsAnchors: string[]): string {
  const first = docsAnchors[0] ?? "docs/SPEC.md";
  const path = first.split("#", 1)[0] ?? "docs/SPEC.md";
  const normalized = path.replace(/\\/g, "/").replace(/^\/+/, "");
  const segments = normalized.split("/");
  segments.pop();
  return segments.length > 0 ? segments.join("/") : "docs";
}

function baseResult(
  event: RemediationEvent,
  context: RemediationContext,
  status: RemediationStatus,
  reason: string,
  round: number,
  sameFailureRounds: number,
  actions: RemediationAction[],
  slot: SlotRecord,
): RemediationResult {
  return {
    schema_version: "1.0",
    run_id: context.run_id,
    workflow_version: context.workflow_version,
    event_id: event.event_id,
    status,
    pr_number: event.pr_number,
    issue_number: event.issue.issue_number,
    plan_key: event.issue.plan_key,
    branch: event.issue.branch,
    round,
    same_failure_rounds: sameFailureRounds,
    reason,
    actions,
    slot,
    gates: { static: "not_run", failed_flow: "not_run", test_suite: "not_run" },
    cleanup: { released: !slot.acquired || slot.released, worktree_preserved: false, errors: [] },
  };
}

export function blockedResult(
  event: RemediationEvent,
  context: RemediationContext,
  reason: string,
  round = 0,
  sameFailureRounds = event.same_failure_rounds,
  actions: RemediationAction[] = [],
  slot: SlotRecord = { id: "", acquired: false, released: true },
): RemediationResult {
  return baseResult(event, context, "blocked", reason, round, sameFailureRounds, actions, slot);
}

export function commandFailure(command: string, result: CommandResult): string {
  const detail = (result.stderr || result.stdout).trim();
  return `${command} failed with exit ${result.exitCode}${detail ? `: ${detail}` : ""}`;
}

export function sanitizeText(value: string): string {
  return value
    .replace(/@/g, "@\u200b")
    .replace(/<!--/g, "&lt;!--")
    .replace(/-->/g, "--&gt;")
    .replace(/<script/gi, "&lt;script");
}

export function waitHumanResult(
  event: RemediationEvent,
  context: RemediationContext,
  reason: string,
  round: number,
  sameFailureRounds: number,
  actions: RemediationAction[],
  slot: SlotRecord,
): RemediationResult {
  return baseResult(event, context, "wait_human", reason, round, sameFailureRounds, actions, slot);
}

function action(
  phase: RemediationAction["phase"],
  actor: string,
  summary: string,
  evidencePaths: string[] = [],
): RemediationAction {
  return { phase, actor, summary, evidence_paths: evidencePaths };
}

function reportAction(context: RemediationContext, item: RemediationAction): void {
  context.report?.(item);
}

async function writeDcrForConflict(
  state: PreparedRemediation,
  problem: string,
  evidencePaths: string[],
  classification: "design_conflict" | "locked_spec_change",
): Promise<RemediationResult> {
  const target = state.event.design_target;
  const input: DcrInput = {
    event_id: state.event.event_id,
    source_plan_key: state.event.issue.plan_key,
    source_pr: state.event.pr_number,
    source_branch: state.event.issue.branch,
    target: target?.target ?? "subsystem:derived-from-docs-anchor",
    target_asset_dir: target?.asset_dir ?? deriveTargetAssetDir(state.event.issue.docs_anchors),
    change_class: target?.change_class ?? "Class B",
    conflicting_anchors: state.event.issue.docs_anchors,
    factual_evidence: evidencePaths,
    proposed_resolution: sanitizeText(problem),
  };
  const receipt = await state.adapter.writeDcr(input);
  if (receipt.result.exitCode !== 0) {
    throw new Error(commandFailure("write DCR", receipt.result));
  }
  state.actions.push(action("P1", "workflow", "wrote DCR and routed back to design", [receipt.path]));
  reportAction(state.context, state.actions[state.actions.length - 1]!);
  const result = baseResult(
    state.event,
    state.context,
    "blocked::design",
    problem,
    state.consumedRounds,
    state.sameFailureRounds,
    state.actions,
    { id: state.slot.id, acquired: true, released: false },
  );
  result.dcr = { id: receipt.id, path: receipt.path };
  return result;
}

async function investigateReadOnly(
  state: PreparedRemediation,
  triage: TriageDecision,
  failures: string[],
): Promise<InvestigationDecision> {
  const before = await state.adapter.gitStatus(state.slot.worktree_path);
  if (before.exitCode !== 0) {
    throw new Error(commandFailure("git status before investigator", before));
  }
  const decision = await state.agents.investigate(
    state.event,
    triage,
    failures,
    state.slot.worktree_path,
  );
  const after = await state.adapter.gitStatus(state.slot.worktree_path);
  if (after.exitCode !== 0) {
    throw new Error(commandFailure("git status after investigator", after));
  }
  if (before.stdout !== after.stdout) {
    throw new Error("read-only investigator changed the worktree");
  }
  state.actions.push(
    action("P1", "investigator", decision.summary, decision.evidence_paths),
  );
  reportAction(state.context, state.actions[state.actions.length - 1]!);
  return decision;
}

export async function prepareRemediation(
  eventPath: string,
  event: RemediationEvent,
  adapter: RemediationAdapter,
  agents: RemediationAgentPorts,
  context: RemediationContext,
): Promise<PhaseResult<PreparedRemediation>> {
  const actions: RemediationAction[] = [];
  let acquiredSlot: SlotHandle | null = null;
  try {
    const existing = await adapter.readResult(event.event_id);
    if (existing !== null) return { done: true, result: existing };

    const validation = await adapter.validateEvent(eventPath);
    const trigger = triggerDecision(event);
    if (validation.exitCode === 3 || !trigger.actionable) {
      return {
        done: true,
        result: baseResult(
          event,
          context,
          trigger.status ?? "ignored_non_blocking",
          trigger.reason,
          0,
          event.same_failure_rounds,
          actions,
          { id: "", acquired: false, released: true },
        ),
      };
    }
    if (validation.exitCode !== 0) {
      return {
        done: true,
        result: baseResult(
          event,
          context,
          "blocked",
          commandFailure("event validation", validation),
          0,
          event.same_failure_rounds,
          actions,
          { id: "", acquired: false, released: true },
        ),
      };
    }

    const pr = await adapter.getPr(event.pr_number);
    if (
      pr.number !== event.pr_number ||
      !assertSameBranch(event.issue.branch, pr.branch) ||
      pr.issue_number !== event.issue.issue_number
    ) {
      return {
        done: true,
        result: baseResult(
          event,
          context,
          "blocked",
          "PR identity does not match Issue/branch contract",
          0,
          event.same_failure_rounds,
          actions,
          { id: "", acquired: false, released: true },
        ),
      };
    }

    const persisted = await adapter.readState(event.event_id);
    const consumedRounds = Math.max(
      event.cumulative_rounds,
      persisted.cumulative_rounds,
      await adapter.getCumulativeRounds(event.pr_number),
    );
    const sameFailureRounds = Math.max(
      event.same_failure_rounds,
      persisted.same_failure_rounds,
    );
    if (cumulativeRoundExhausted(consumedRounds)) {
      return {
        done: true,
        result: baseResult(
          event,
          context,
          "blocked",
          `WF-E2 cumulative repair limit reached (${MAX_CUMULATIVE_ROUNDS})`,
          consumedRounds,
          sameFailureRounds,
          actions,
          { id: "", acquired: false, released: true },
        ),
      };
    }

    const slot = await adapter.acquireSlot(event, pr);
    acquiredSlot = slot;
    const fetch = await adapter.fetchPrBranch(pr.branch, slot.worktree_path);
    if (fetch.exitCode !== 0) {
      const result = baseResult(
        event,
        context,
        "blocked",
        commandFailure("fetch PR branch", fetch),
        consumedRounds,
        sameFailureRounds,
        actions,
        { id: slot.id, acquired: true, released: false },
      );
      return { done: true, result, cleanupSlot: { slot, adapter } };
    }
    const repairBase = await adapter.revParse(slot.worktree_path, `origin/${pr.branch}`);
    if (repairBase.exitCode !== 0) {
      const result = baseResult(
        event,
        context,
        "blocked",
        commandFailure("resolve original PR head", repairBase),
        consumedRounds,
        sameFailureRounds,
        actions,
        { id: slot.id, acquired: true, released: false },
      );
      return { done: true, result, cleanupSlot: { slot, adapter } };
    }

    actions.push(
      action("P0", "workflow", "claimed slot and hydrated original PR branch", [eventPath]),
    );
    reportAction(context, actions[actions.length - 1]!);
    return {
      done: false,
      state: {
        eventPath,
        event,
        adapter,
        agents,
        context,
        actions,
        slot,
        pr,
        consumedRounds,
        sameFailureRounds,
        repairBaseRef: repairBase.stdout.trim(),
      },
    };
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    return {
      done: true,
      result: baseResult(
        event,
        context,
        "blocked",
        message,
        0,
        event.same_failure_rounds,
        actions,
        acquiredSlot === null
          ? { id: "", acquired: false, released: true }
          : { id: acquiredSlot.id, acquired: true, released: false },
      ),
      cleanupSlot: acquiredSlot === null ? undefined : { slot: acquiredSlot, adapter },
    };
  }
}

export async function triageRemediation(
  state: PreparedRemediation,
): Promise<PhaseResult<TriagedRemediation>> {
  try {
    const comments =
      state.event.trigger === "review_request_changes" || state.event.trigger === "t4_reject"
        ? await state.adapter.getReviewComments(state.event.pr_number)
        : [];
    let triage = await state.agents.triage(
      state.event,
      state.pr,
      comments,
      state.slot.worktree_path,
    );
    const triageCheck = validateTriageDecision(state.event, triage, comments);
    if (!triageCheck.valid) {
      return {
        done: true,
        result: baseResult(
          state.event,
          state.context,
          "blocked",
          triageCheck.reason,
          state.consumedRounds,
          state.sameFailureRounds,
          state.actions,
          { id: state.slot.id, acquired: true, released: false },
        ),
      };
    }
    state.actions.push(action("P1", "remediator", triage.summary, triage.evidence_paths));
    reportAction(state.context, state.actions[state.actions.length - 1]!);

    if (triageCheck.designConflict) {
      return {
        done: true,
        result: await writeDcrForConflict(
          state,
          triage.summary,
          triage.evidence_paths,
          state.event.trigger === "review_request_changes" ? "locked_spec_change" : "design_conflict",
        ),
      };
    }
    if (triageCheck.nonBlockingReview) {
      return {
        done: true,
        result: baseResult(
          state.event,
          state.context,
          "ignored_non_blocking",
          "all Request Changes comments are non-blocking discussion; no code change is authorized",
          state.consumedRounds,
          state.sameFailureRounds,
          state.actions,
          { id: state.slot.id, acquired: true, released: false },
        ),
      };
    }

    let investigated = false;
    let investigationDecision: InvestigationDecision | undefined;
    if (shouldInvokeInvestigator(state.sameFailureRounds, 0, false)) {
      investigationDecision = await investigateReadOnly(state, triage, []);
      investigated = true;
      if (investigationDecision.classification === "design_conflict") {
        return {
          done: true,
          result: await writeDcrForConflict(
            state,
            investigationDecision.summary,
            investigationDecision.evidence_paths,
            "design_conflict",
          ),
        };
      }
      triage = {
        ...triage,
        root_cause: investigationDecision.root_cause,
        summary: investigationDecision.summary,
        evidence_paths: investigationDecision.evidence_paths,
        recommended_role: repairRoleFor(investigationDecision.root_cause),
      };
    }

    return {
      done: false,
      state: { ...state, triage, investigated, investigationDecision },
    };
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    return {
      done: true,
      result: baseResult(
        state.event,
        state.context,
        "blocked",
        message,
        state.consumedRounds,
        state.sameFailureRounds,
        state.actions,
        { id: state.slot.id, acquired: true, released: false },
      ),
    };
  }
}

export function isHumanRedlineResult(result: CommandResult): boolean {
  return result.exitCode === 2 && result.stdout.trim().startsWith("{");
}

async function runGates(
  state: PreparedRemediation,
): Promise<{ gates: GateRecord; humanRedline?: string }> {
  const gates: GateRecord = { static: "not_run", failed_flow: "not_run", test_suite: "not_run" };
  const staticGate = await state.adapter.runStaticGate(state.slot.worktree_path);
  gates.static = staticGate.exitCode === 0 ? "passed" : "failed";
  if (gates.static !== "passed") {
    return isHumanRedlineResult(staticGate)
      ? { gates, humanRedline: commandFailure("static gate", staticGate) }
      : { gates };
  }
  const failedFlow = await state.adapter.runFailedFlow(
    state.slot.worktree_path,
    state.event.repro_argv,
  );
  gates.failed_flow = failedFlow.exitCode === 0 ? "passed" : "failed";
  if (gates.failed_flow !== "passed") {
    return isHumanRedlineResult(failedFlow)
      ? { gates, humanRedline: commandFailure("failed-flow reproduction", failedFlow) }
      : { gates };
  }
  const suite = await state.adapter.runTestSuiteGovernance(
    state.slot.worktree_path,
    state.event.issue.plan_key,
    state.event.issue.required_acs,
  );
  gates.test_suite = suite.exitCode === 0 ? "passed" : "failed";
  if (isHumanRedlineResult(suite)) {
    return { gates, humanRedline: commandFailure("validate_test_suite.py", suite) };
  }
  return { gates };
}

async function persistFailure(
  state: PreparedRemediation,
  sameFailureRounds: number,
  consumedRounds: number,
): Promise<void> {
  const write = await state.adapter.writeState(state.event.event_id, {
    same_failure_rounds: sameFailureRounds,
    cumulative_rounds: consumedRounds,
  });
  if (write.exitCode !== 0) {
    throw new Error(commandFailure("persist same_failure_rounds", write));
  }
}

export async function repairRemediation(
  state: TriagedRemediation,
): Promise<PhaseResult<RepairedRemediation>> {
  try {
    const round = state.consumedRounds + 1;
    const roundUpdate = await state.adapter.setCumulativeRounds(state.event.pr_number, round);
    if (roundUpdate.exitCode !== 0) {
      return {
        done: true,
        result: baseResult(
          state.event,
          state.context,
          "blocked",
          commandFailure("persist WF-E2 round", roundUpdate),
          state.consumedRounds,
          state.sameFailureRounds,
          state.actions,
          { id: state.slot.id, acquired: true, released: false },
        ),
      };
    }

    let attemptsBeforeInvestigation = 0;
    let attemptsAfterInvestigation = 0;
    let localFailuresSinceInvestigation = 0;
    let sameFailureRounds = state.sameFailureRounds;
    let investigated = state.investigated;
    let investigationDecision = state.investigationDecision;
    let triage = state.triage;
    let repaired = false;
    let lastFeedback: string[] = [];
    let testDiffJustification: string | undefined;
    let gates: GateRecord = { static: "not_run", failed_flow: "not_run", test_suite: "not_run" };

    while (true) {
      if (
        !investigated &&
        shouldInvokeInvestigator(
          sameFailureRounds,
          localFailuresSinceInvestigation,
          investigated,
        )
      ) {
        investigationDecision = await investigateReadOnly(state, triage, lastFeedback);
        investigated = true;
        localFailuresSinceInvestigation = 0;
        if (investigationDecision.classification === "design_conflict") {
          return {
            done: true,
            result: await writeDcrForConflict(
              state,
              investigationDecision.summary,
              investigationDecision.evidence_paths,
              "design_conflict",
            ),
          };
        }
        triage = {
          ...triage,
          root_cause: investigationDecision.root_cause,
          summary: investigationDecision.summary,
          evidence_paths: investigationDecision.evidence_paths,
          recommended_role: repairRoleFor(investigationDecision.root_cause),
        };
      }

      if (!investigated && attemptsBeforeInvestigation >= MAX_LOCAL_VERIFICATION_ROUNDS) break;
      if (investigated && attemptsAfterInvestigation >= MAX_LOCAL_VERIFICATION_ROUNDS) break;

      const role = repairRoleFor(triage.root_cause);
      const repair = await state.agents.repair({
        role,
        root_cause: triage.root_cause,
        worktree_path: state.slot.worktree_path,
        write_paths: state.event.issue.write_paths,
        round,
        feedback: lastFeedback,
        repair_contract: investigationDecision?.repair_contract,
      });
      testDiffJustification = repair.test_diff_justification ?? testDiffJustification;

      const scope = await state.adapter.validateWriteScope(
        state.slot.worktree_path,
        state.event,
        role,
        state.repairBaseRef,
      );
      if (isHumanRedlineResult(scope)) {
        const result = baseResult(
          state.event,
          state.context,
          "wait_human",
          commandFailure("validate_write_scope", scope),
          round,
          sameFailureRounds,
          state.actions,
          { id: state.slot.id, acquired: true, released: false },
        );
        result.root_cause = triage.root_cause;
        result.gates = { static: "not_run", failed_flow: "not_run", test_suite: "not_run" };
        result.investigator = { invoked: investigated };
        if (testDiffJustification !== undefined) result.test_diff_justification = testDiffJustification;
        return { done: true, result };
      }
      if (scope.exitCode !== 0) {
        lastFeedback = [commandFailure("validate_write_scope", scope)];
        gates = { static: "not_run", failed_flow: "not_run", test_suite: "not_run" };
      } else if (role === "tester") {
        const changed = await state.adapter.listChangedFiles(state.slot.worktree_path, state.repairBaseRef);
        const violations = changed.filter((path) => !pathMatchesRoot(path, "tests/fixtures/"));
        if (violations.length > 0) {
          const result = baseResult(
            state.event,
            state.context,
            "wait_human",
            `Tester wrote outside tests/fixtures/: ${violations.join(", ")}`,
            round,
            sameFailureRounds,
            state.actions,
            { id: state.slot.id, acquired: true, released: false },
          );
          result.root_cause = triage.root_cause;
          result.gates = { static: "not_run", failed_flow: "not_run", test_suite: "not_run" };
          result.investigator = { invoked: investigated };
          return { done: true, result };
        }
        const gateOutcome = await runGates(state);
        gates = gateOutcome.gates;
        if (gateOutcome.humanRedline !== undefined) {
          const result = baseResult(
            state.event,
            state.context,
            "wait_human",
            gateOutcome.humanRedline,
            round,
            sameFailureRounds,
            state.actions,
            { id: state.slot.id, acquired: true, released: false },
          );
          result.root_cause = triage.root_cause;
          result.gates = gates;
          result.investigator = { invoked: investigated };
          return { done: true, result };
        }
        if (
          gates.static === "passed" &&
          gates.failed_flow === "passed" &&
          gates.test_suite === "passed"
        ) {
          repaired = true;
          state.actions.push(action("P2", role, repair.summary, repair.evidence_paths));
          reportAction(state.context, state.actions[state.actions.length - 1]!);
          break;
        }
        lastFeedback = [
          gates.static === "failed" ? "static gate failed" : "",
          gates.failed_flow === "failed" ? "failed-flow reproduction still fails" : "",
          gates.test_suite === "failed" ? "validate_test_suite.py failed" : "",
        ].filter((item) => item.length > 0);
      } else {
        const gateOutcome = await runGates(state);
        gates = gateOutcome.gates;
        if (gateOutcome.humanRedline !== undefined) {
          const result = baseResult(
            state.event,
            state.context,
            "wait_human",
            gateOutcome.humanRedline,
            round,
            sameFailureRounds,
            state.actions,
            { id: state.slot.id, acquired: true, released: false },
          );
          result.root_cause = triage.root_cause;
          result.gates = gates;
          result.investigator = { invoked: investigated };
          if (testDiffJustification !== undefined) result.test_diff_justification = testDiffJustification;
          return { done: true, result };
        }
        if (
          gates.static === "passed" &&
          gates.failed_flow === "passed" &&
          gates.test_suite === "passed"
        ) {
          repaired = true;
          state.actions.push(action("P2", role, repair.summary, repair.evidence_paths));
          reportAction(state.context, state.actions[state.actions.length - 1]!);
          break;
        }
        lastFeedback = [
          gates.static === "failed" ? "static gate failed" : "",
          gates.failed_flow === "failed" ? "failed-flow reproduction still fails" : "",
          gates.test_suite === "failed" ? "validate_test_suite.py failed" : "",
        ].filter((item) => item.length > 0);
      }

      sameFailureRounds += 1;
      await persistFailure(state, sameFailureRounds, round);
      if (investigated) {
        attemptsAfterInvestigation += 1;
        localFailuresSinceInvestigation += 1;
      } else {
        attemptsBeforeInvestigation += 1;
        localFailuresSinceInvestigation += 1;
      }
      state.actions.push(
        action("P2", role, `local verification attempt failed: ${lastFeedback.join("; ")}`),
      );
      reportAction(state.context, state.actions[state.actions.length - 1]!);
    }

    if (!repaired) {
      const result = baseResult(
        state.event,
        state.context,
        "blocked",
        "local repair did not converge after bounded verification rounds",
        round,
        sameFailureRounds,
        state.actions,
        { id: state.slot.id, acquired: true, released: false },
      );
      result.root_cause = triage.root_cause;
      result.gates = gates;
      result.investigator = { invoked: investigated };
      if (testDiffJustification !== undefined) result.test_diff_justification = testDiffJustification;
      return { done: true, result };
    }

    let rebased = false;
    if (state.event.trigger === "merge_conflict" || triage.root_cause === "rebase_conflict") {
      if (await state.adapter.hasChanges(state.slot.worktree_path)) {
        const checkpoint = await state.adapter.checkpoint(
          state.slot.worktree_path,
          `fix(pr-${state.event.pr_number}): checkpoint before rebase`,
        );
        if (checkpoint.exitCode !== 0) {
          const result = baseResult(
            state.event,
            state.context,
            "blocked",
            commandFailure("checkpoint before rebase", checkpoint),
            round,
            sameFailureRounds,
            state.actions,
            { id: state.slot.id, acquired: true, released: false },
          );
          result.root_cause = triage.root_cause;
          result.gates = gates;
          return { done: true, result };
        }
      }

      const rebaseResult = await state.adapter.rebase(
        state.slot.worktree_path,
        state.pr.base_branch,
      );
      if (rebaseResult.exitCode !== 0) {
        const resolveFeedback = [commandFailure("rebase onto platform PR base", rebaseResult)];
        const resolution = await state.agents.repair({
          role: "remediator",
          root_cause: "rebase_conflict",
          worktree_path: state.slot.worktree_path,
          write_paths: state.event.issue.write_paths,
          round,
          feedback: resolveFeedback,
          repair_contract: investigationDecision?.repair_contract,
        });
        const scope = await state.adapter.validateWriteScope(
          state.slot.worktree_path,
          state.event,
          "remediator",
          state.repairBaseRef,
        );
        if (scope.exitCode !== 0) {
          const result = baseResult(
            state.event,
            state.context,
            isHumanRedlineResult(scope) ? "wait_human" : "blocked",
            commandFailure("validate_write_scope after conflict resolution", scope),
            round,
            sameFailureRounds,
            state.actions,
            { id: state.slot.id, acquired: true, released: false },
          );
          result.root_cause = "rebase_conflict";
          result.gates = gates;
          return { done: true, result };
        }
        const continued = await state.adapter.continueRebase(state.slot.worktree_path);
        if (continued.exitCode !== 0) {
          const result = baseResult(
            state.event,
            state.context,
            "blocked",
            commandFailure("git rebase --continue", continued),
            round,
            sameFailureRounds,
            state.actions,
            { id: state.slot.id, acquired: true, released: false },
          );
          result.root_cause = "rebase_conflict";
          result.gates = gates;
          return { done: true, result };
        }
        state.actions.push(
          action("P2", "remediator", resolution.summary, resolution.evidence_paths),
        );
        reportAction(state.context, state.actions[state.actions.length - 1]!);
        const postRebase = await runGates(state);
        gates = postRebase.gates;
        if (
          postRebase.humanRedline !== undefined ||
          gates.static !== "passed" ||
          gates.failed_flow !== "passed" ||
          gates.test_suite !== "passed"
        ) {
          const result = baseResult(
            state.event,
            state.context,
            postRebase.humanRedline !== undefined ? "wait_human" : "blocked",
            postRebase.humanRedline ?? "post-rebase verification failed",
            round,
            sameFailureRounds,
            state.actions,
            { id: state.slot.id, acquired: true, released: false },
          );
          result.root_cause = "rebase_conflict";
          result.gates = gates;
          return { done: true, result };
        }
      }
      rebased = true;
      state.actions.push(action("P3", "workflow", "rebased original PR branch onto platform base"));
      reportAction(state.context, state.actions[state.actions.length - 1]!);
    }

    if (await state.adapter.hasChanges(state.slot.worktree_path)) {
      const finalCheckpoint = await state.adapter.checkpoint(
        state.slot.worktree_path,
        `fix(pr-${state.event.pr_number}): ${triage.summary}`,
      );
      if (finalCheckpoint.exitCode !== 0) {
        const result = baseResult(
          state.event,
          state.context,
          "blocked",
          commandFailure("final checkpoint", finalCheckpoint),
          round,
          sameFailureRounds,
          state.actions,
          { id: state.slot.id, acquired: true, released: false },
        );
        result.root_cause = triage.root_cause;
        result.gates = gates;
        return { done: true, result };
      }
    }

    return {
      done: false,
      state: {
        ...state,
        triage,
        investigated,
        investigationDecision,
        round,
        gates,
        testDiffJustification,
        rebased,
        sameFailureRounds,
      },
    };
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    return {
      done: true,
      result: baseResult(
        state.event,
        state.context,
        "blocked",
        message,
        state.consumedRounds + 1,
        state.sameFailureRounds,
        state.actions,
        { id: state.slot.id, acquired: true, released: false },
      ),
    };
  }
}

export async function finalizeRemediation(
  state: RepairedRemediation,
): Promise<RemediationResult> {
  if (!state.context.apply_side_effects || !state.context.apply_approved) {
    state.actions.push(
      action("P3", "workflow", "dry-run: push and PR comment require explicit approval"),
    );
    reportAction(state.context, state.actions[state.actions.length - 1]!);
    const result = waitHumanResult(
      state.event,
      state.context,
      "dry-run: applySideEffects=true and applyApproved=true are required before push",
      state.round,
      state.sameFailureRounds,
      state.actions,
      { id: state.slot.id, acquired: true, released: false },
    );
    result.root_cause = state.triage.root_cause;
    result.gates = state.gates;
    result.investigator = { invoked: state.investigated };
    return result;
  }

  const beforeSha = await state.adapter.revParse(state.slot.worktree_path, "HEAD");
  if (beforeSha.exitCode !== 0) {
    const result = baseResult(
      state.event,
      state.context,
      "blocked",
      commandFailure("read HEAD before push", beforeSha),
      state.round,
      state.sameFailureRounds,
      state.actions,
      { id: state.slot.id, acquired: true, released: false },
    );
    result.root_cause = state.triage.root_cause;
    result.gates = state.gates;
    return result;
  }

  const push = await state.adapter.push(
    state.slot.worktree_path,
    state.event.issue.branch,
    state.rebased,
  );
  const pushRecord: PushRecord = {
    branch: state.event.issue.branch,
    force_with_lease: state.rebased,
    before_sha: beforeSha.stdout.trim(),
    after_sha: beforeSha.stdout.trim(),
  };
  if (push.exitCode !== 0) {
    const result = baseResult(
      state.event,
      state.context,
      "blocked",
      commandFailure("push original PR branch", push),
      state.round,
      state.sameFailureRounds,
      state.actions,
      { id: state.slot.id, acquired: true, released: false },
    );
    result.root_cause = state.triage.root_cause;
    result.gates = state.gates;
    return result;
  }

  const afterSha = await state.adapter.revParse(state.slot.worktree_path, "HEAD");
  if (afterSha.exitCode !== 0) {
    const result = baseResult(
      state.event,
      state.context,
      "blocked",
      commandFailure("read HEAD after push", afterSha),
      state.round,
      state.sameFailureRounds,
      state.actions,
      { id: state.slot.id, acquired: true, released: false },
    );
    result.root_cause = state.triage.root_cause;
    result.gates = state.gates;
    result.push = { ...pushRecord, after_sha: afterSha.stdout.trim() };
    return result;
  }
  pushRecord.after_sha = afterSha.stdout.trim();

  const comment = await state.adapter.postPrComment(
    state.event.pr_number,
    [
      "WF-E2 原地修复完成",
      `- 根因：${state.triage.root_cause}`,
      `- 修复：${sanitizeText(state.triage.summary)}`,
      `- 轮次：${state.round}/${MAX_CUMULATIVE_ROUNDS}`,
      `- 静态底线：${state.gates.static}`,
      `- 失败动线：${state.gates.failed_flow}`,
      `- 测试治理：${state.gates.test_suite}`,
      `- Rebase：${state.rebased ? "yes" : "no"}`,
    ].join("\n"),
  );

  state.actions.push(action("P3", "workflow", "pushed repair to the original PR branch", [state.eventPath]));
  reportAction(state.context, state.actions[state.actions.length - 1]!);
  const result = baseResult(
    state.event,
    state.context,
    comment.exitCode === 0 ? "pr_repushed" : "blocked",
    comment.exitCode === 0
      ? "repair verified and pushed to the original PR branch"
      : commandFailure("post PR repair comment", comment),
    state.round,
    state.sameFailureRounds,
    state.actions,
    { id: state.slot.id, acquired: true, released: false },
  );
  result.root_cause = state.triage.root_cause;
  result.gates = state.gates;
  result.investigator = { invoked: state.investigated };
  if (state.testDiffJustification !== undefined) {
    result.test_diff_justification = state.testDiffJustification;
  }
  result.push = pushRecord;
  return result;
}

export async function cleanupRemediation(
  prepared: PreparedRemediation | null,
  result: RemediationResult,
  cleanupSlot?: { slot: SlotHandle; adapter: RemediationAdapter },
  fallbackAdapter?: RemediationAdapter,
): Promise<RemediationResult> {
  const active = prepared ?? cleanupSlot ?? null;
  if (active !== null) {
    const preserve = result.status === "blocked::design" || result.status === "wait_human";
    const release = await active.adapter.releaseSlot(active.slot, preserve);
    result.slot = { id: active.slot.id, acquired: true, released: release.result.exitCode === 0 };
    result.cleanup = {
      released: release.result.exitCode === 0,
      worktree_preserved: release.worktree_preserved,
      errors:
        release.result.exitCode === 0
          ? []
          : [commandFailure("release slot", release.result)],
    };
    if (release.result.exitCode !== 0 && result.status !== "blocked") {
      const previousStatus = result.status;
      result.status = "blocked";
      result.reason = `workflow reached ${previousStatus} but slot cleanup failed: ${result.cleanup.errors[0]}`;
    }
  }

  const resultAdapter = active?.adapter ?? fallbackAdapter;
  if (resultAdapter !== undefined) {
    const write = await resultAdapter.writeResult(result);
    if (write.exitCode !== 0) {
      throw new Error(commandFailure("write remediation result", write));
    }
  }
  return result;
}

export async function runPrRemediation(
  eventPath: string,
  event: RemediationEvent,
  adapter: RemediationAdapter,
  agents: RemediationAgentPorts,
  context: RemediationContext,
): Promise<RemediationResult> {
  let prepared: PreparedRemediation | null = null;
  let cleanupSlot: { slot: SlotHandle; adapter: RemediationAdapter } | undefined;
  let result: RemediationResult | null = null;

  const p0 = await prepareRemediation(eventPath, event, adapter, agents, context);
  if (p0.done) {
    result = p0.result;
    cleanupSlot = p0.cleanupSlot;
  } else {
    prepared = p0.state;
    const p1 = await triageRemediation(prepared);
    if (p1.done) {
      result = p1.result;
    } else {
      const p2 = await repairRemediation(p1.state);
      if (p2.done) {
        result = p2.result;
      } else {
        try {
          result = await finalizeRemediation(p2.state);
        } catch (error) {
          const message = error instanceof Error ? error.message : String(error);
          result = baseResult(
            event,
            context,
            "blocked",
            message,
            p2.state.round,
            p2.state.sameFailureRounds,
            p2.state.actions,
            { id: p2.state.slot.id, acquired: true, released: false },
          );
        }
      }
    }
  }

  if (result === null) {
    result = baseResult(
      event,
      context,
      "blocked",
      "workflow did not reach a terminal state",
      0,
      event.same_failure_rounds,
      [],
      { id: "", acquired: false, released: true },
    );
  }
  return cleanupRemediation(prepared, result, cleanupSlot, adapter);
}
