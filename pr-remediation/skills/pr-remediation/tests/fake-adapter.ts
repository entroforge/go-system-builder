import {
  buildPushArgs,
  type CommandResult,
  type DcrInput,
  type DcrWriteReceipt,
  type PrMetadata,
  type RemediationAdapter,
  type RemediationEvent,
  type RemediationResult,
  type RemediationState,
  type ReviewComment,
  type SlotHandle,
  type SlotReleaseResult,
} from "../tools/workflow-kit/core.ts";

export function ok(stdout = ""): CommandResult {
  return { exitCode: 0, stdout, stderr: "" };
}

export function fail(exitCode: number, stderr: string): CommandResult {
  return { exitCode, stdout: "", stderr };
}

export interface FakeAdapterOptions {
  validationExitCode?: number;
  fetchExit?: number;
  pr?: PrMetadata;
  comments?: ReviewComment[];
  cumulativeRounds?: number;
  state?: RemediationState;
  staticExit?: number;
  failedFlowExit?: number;
  testSuiteExit?: number;
  scopeExit?: number;
  changedFiles?: string[];
  checkpointExit?: number;
  rebaseExit?: number;
  continueRebaseExit?: number;
  pushExit?: number;
  commentExit?: number;
  releaseExit?: number;
  hasChanges?: boolean;
  existingResult?: RemediationResult | null;
  investigatorStatusBefore?: string;
  investigatorStatusAfter?: string;
}

export class FakeRemediationAdapter implements RemediationAdapter {
  readonly calls: Array<{ method: string; args: unknown[] }> = [];
  readonly pushCalls: Array<{ branch: string; forceWithLease: boolean; args: string[] }> = [];
  readonly dcrWrites: DcrInput[] = [];
  readonly roundUpdates: number[] = [];
  readonly stateWrites: RemediationState[] = [];
  readonly checkpointCalls: string[] = [];
  readonly rebaseCalls: string[] = [];
  readonly continueRebaseCalls: number[] = [];
  readonly releasePreserveFlags: boolean[] = [];
  result: RemediationResult | null;
  cumulativeRounds: number;
  state: RemediationState;
  slotAcquireCount = 0;
  slotReleaseCount = 0;
  prCommentCount = 0;
  statusReadCount = 0;

  private readonly options: FakeAdapterOptions;
  private readonly event: RemediationEvent;
  private readonly slot: SlotHandle;

  constructor(event: RemediationEvent, options: FakeAdapterOptions = {}) {
    this.options = options;
    this.event = event;
    this.result = options.existingResult ?? null;
    this.cumulativeRounds = options.cumulativeRounds ?? event.cumulative_rounds;
    this.state = options.state ?? {
      same_failure_rounds: event.same_failure_rounds,
      cumulative_rounds: event.cumulative_rounds,
    };
    this.slot = {
      id: `slot-${event.event_id}`,
      worktree_path: `.artifacts/pr-remediation/worktrees/${event.event_id}`,
      port_group: [18001, 15001],
      database_schema: `app_slot_1`,
      acquired: false,
    };
  }

  private record(method: string, ...args: unknown[]): void {
    this.calls.push({ method, args });
  }

  async validateEvent(_eventPath: string): Promise<CommandResult> {
    this.record("validateEvent", _eventPath);
    return this.options.validationExitCode === undefined
      ? ok()
      : fail(this.options.validationExitCode, "fake event validation rejected the payload");
  }

  async readResult(_eventId: string): Promise<RemediationResult | null> {
    this.record("readResult", _eventId);
    return this.result;
  }

  async readState(_eventId: string): Promise<RemediationState> {
    this.record("readState", _eventId);
    return { ...this.state };
  }

  async writeState(_eventId: string, state: RemediationState): Promise<CommandResult> {
    this.record("writeState", _eventId, state);
    this.stateWrites.push({ ...state });
    this.state = { ...state };
    return ok();
  }

  async getPr(prNumber: number): Promise<PrMetadata> {
    this.record("getPr", prNumber);
    return (
      this.options.pr ?? {
        number: prNumber,
        branch: this.event.issue.branch,
        issue_number: this.event.issue.issue_number,
        state: "open",
        base_branch: this.event.merge?.base_branch ?? "main",
        head_sha: this.event.merge?.head_sha ?? "before-sha",
      }
    );
  }

  async getReviewComments(prNumber: number): Promise<ReviewComment[]> {
    this.record("getReviewComments", prNumber);
    return this.options.comments ?? [];
  }

  async getCumulativeRounds(prNumber: number): Promise<number> {
    this.record("getCumulativeRounds", prNumber);
    return this.cumulativeRounds;
  }

  async setCumulativeRounds(_prNumber: number, round: number): Promise<CommandResult> {
    this.record("setCumulativeRounds", _prNumber, round);
    this.roundUpdates.push(round);
    this.cumulativeRounds = round;
    return ok();
  }

  async acquireSlot(event: RemediationEvent, _pr: PrMetadata): Promise<SlotHandle> {
    this.record("acquireSlot", event.event_id, _pr.base_branch);
    this.slotAcquireCount += 1;
    return { ...this.slot, acquired: true };
  }

  async releaseSlot(
    slot: SlotHandle,
    preserveWorktree: boolean,
  ): Promise<SlotReleaseResult> {
    this.record("releaseSlot", slot.id, preserveWorktree);
    this.slotReleaseCount += 1;
    this.releasePreserveFlags.push(preserveWorktree);
    if (this.options.releaseExit !== undefined) {
      return {
        result: fail(this.options.releaseExit, "fake slot release failed"),
        worktree_preserved: preserveWorktree,
      };
    }
    return {
      result: ok("slot released"),
      worktree_preserved: preserveWorktree,
    };
  }

  async fetchPrBranch(branch: string, worktreePath: string): Promise<CommandResult> {
    this.record("fetchPrBranch", branch, worktreePath);
    return this.options.fetchExit === undefined
      ? ok()
      : fail(this.options.fetchExit, "fake fetch failed");
  }

  async revParse(worktreePath: string, ref: string): Promise<CommandResult> {
    this.record("revParse", worktreePath, ref);
    if (ref.startsWith("origin/")) return ok("original-head-sha");
    return ok("after-sha");
  }

  async gitStatus(worktreePath: string): Promise<CommandResult> {
    this.record("gitStatus", worktreePath);
    this.statusReadCount += 1;
    if (this.statusReadCount <= 1) {
      return ok(this.options.investigatorStatusBefore ?? "");
    }
    return ok(this.options.investigatorStatusAfter ?? "");
  }

  async listChangedFiles(worktreePath: string, baseRef: string): Promise<string[]> {
    this.record("listChangedFiles", worktreePath, baseRef);
    return [...(this.options.changedFiles ?? ["src/demo/fix.ts"])];
  }

  async validateWriteScope(
    worktreePath: string,
    event: RemediationEvent,
    role: string,
    baseRef: string,
  ): Promise<CommandResult> {
    this.record("validateWriteScope", worktreePath, event.event_id, role, baseRef);
    if (this.options.scopeExit === undefined) return ok();
    if (this.options.scopeExit === 2) {
      return {
        exitCode: 2,
        stdout: JSON.stringify({ status: "blocked", reason: "fake write scope violation" }),
        stderr: "",
      };
    }
    return fail(this.options.scopeExit, "fake write scope violation");
  }

  async checkpoint(worktreePath: string, message: string): Promise<CommandResult> {
    this.record("checkpoint", worktreePath, message);
    this.checkpointCalls.push(message);
    return this.options.checkpointExit === undefined
      ? ok()
      : fail(this.options.checkpointExit, "fake checkpoint failed");
  }

  async rebase(worktreePath: string, baseBranch: string): Promise<CommandResult> {
    this.record("rebase", worktreePath, baseBranch);
    this.rebaseCalls.push(baseBranch);
    return this.options.rebaseExit === undefined
      ? ok()
      : fail(this.options.rebaseExit, "fake rebase conflict");
  }

  async continueRebase(worktreePath: string): Promise<CommandResult> {
    this.record("continueRebase", worktreePath);
    this.continueRebaseCalls.push(1);
    return this.options.continueRebaseExit === undefined
      ? ok()
      : fail(this.options.continueRebaseExit, "fake rebase continue failed");
  }

  async hasChanges(worktreePath: string): Promise<boolean> {
    this.record("hasChanges", worktreePath);
    return this.options.hasChanges ?? true;
  }

  async runStaticGate(worktreePath: string): Promise<CommandResult> {
    this.record("runStaticGate", worktreePath);
    return this.options.staticExit === undefined
      ? ok()
      : fail(this.options.staticExit, "fake static gate failed");
  }

  async runFailedFlow(worktreePath: string, argv: string[]): Promise<CommandResult> {
    this.record("runFailedFlow", worktreePath, argv);
    return this.options.failedFlowExit === undefined
      ? ok()
      : fail(this.options.failedFlowExit, "fake failed flow still fails");
  }

  async runTestSuiteGovernance(
    worktreePath: string,
    planKey: string,
    requiredAcs: string[],
  ): Promise<CommandResult> {
    this.record("runTestSuiteGovernance", worktreePath, planKey, requiredAcs);
    if (this.options.testSuiteExit === undefined) return ok();
    if (this.options.testSuiteExit === 2) {
      return {
        exitCode: 2,
        stdout: JSON.stringify({ status: "blocked", reason: "fake test suite governance failed" }),
        stderr: "",
      };
    }
    return fail(this.options.testSuiteExit, "fake test suite governance failed");
  }

  async push(
    worktreePath: string,
    branch: string,
    forceWithLease: boolean,
  ): Promise<CommandResult> {
    this.record("push", worktreePath, branch, forceWithLease);
    this.pushCalls.push({ branch, forceWithLease, args: buildPushArgs(branch, forceWithLease) });
    return this.options.pushExit === undefined
      ? ok()
      : fail(this.options.pushExit, "fake push failed");
  }

  async postPrComment(prNumber: number, body: string): Promise<CommandResult> {
    this.record("postPrComment", prNumber, body);
    this.prCommentCount += 1;
    return this.options.commentExit === undefined
      ? ok()
      : fail(this.options.commentExit, "fake PR comment failed");
  }

  async writeDcr(input: DcrInput): Promise<DcrWriteReceipt> {
    this.record("writeDcr", input);
    this.dcrWrites.push(input);
    return {
      id: `DCR-${input.source_plan_key}-01`,
      path: `${input.target_asset_dir}/dcr/DCR-${input.source_plan_key}-01.md`,
      result: ok(),
    };
  }

  async writeResult(result: RemediationResult): Promise<CommandResult> {
    this.record("writeResult", result);
    this.result = JSON.parse(JSON.stringify(result)) as RemediationResult;
    return ok();
  }
}
