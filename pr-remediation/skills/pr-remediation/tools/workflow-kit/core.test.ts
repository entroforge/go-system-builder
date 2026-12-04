import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import {
  MAX_CUMULATIVE_ROUNDS,
  WORKFLOW_VERSION,
  buildPushArgs,
  runPrRemediation,
  shouldInvokeInvestigator,
  triggerDecision,
  type RemediationAgentPorts,
  type RemediationContext,
  type RemediationEvent,
  type InvestigationDecision,
  type ReviewClassification,
  type TriageDecision,
} from "./core.ts";
import {
  FakeRemediationAdapter,
  fail,
  ok,
} from "../../tests/fake-adapter.ts";

const fixtureDir = new URL("../../tests/fixtures/", import.meta.url);
const context: RemediationContext = {
  run_id: "run-test",
  workflow_version: WORKFLOW_VERSION,
  apply_side_effects: true,
  apply_approved: true,
};

function loadFixture(name: string): RemediationEvent {
  return JSON.parse(readFileSync(new URL(name, fixtureDir), "utf8")) as RemediationEvent;
}

interface AgentOptions {
  rootCause?: TriageDecision["root_cause"];
  reviewClass?: ReviewClassification;
  useEventCommentIds?: boolean;
  investigate?: (event: RemediationEvent) => Promise<InvestigationDecision>;
}

function makeAgents(options: AgentOptions = {}): {
  agents: RemediationAgentPorts;
  counts: { triage: number; investigate: number; repair: number };
} {
  const counts = { triage: 0, investigate: 0, repair: 0 };
  const agents: RemediationAgentPorts = {
    async triage(event, _pr, comments, _worktreePath) {
      counts.triage += 1;
      const rootCause =
        options.rootCause ??
        (event.trigger === "merge_conflict" ? "rebase_conflict" : "implementation_defect");
      const ids = comments.length > 0 ? comments.map((comment) => comment.id) : event.review?.comments.map((comment) => comment.platform_id) ?? [];
      return {
        root_cause: rootCause,
        summary: `fake triage: ${rootCause}`,
        evidence_paths: [".artifacts/fake/triage.json"],
        recommended_role: rootCause === "fixture_compatibility" ? "tester" : "remediator",
        review_classifications:
          event.trigger === "review_request_changes"
            ? (options.useEventCommentIds === true
                ? event.review?.comments.map((comment) => comment.id) ?? []
                : ids
              ).map((commentId) => ({
                comment_id: commentId,
                classification: options.reviewClass ?? "implementation_issue",
                rationale: "fake semantic classification",
              }))
            : undefined,
      };
    },
    async investigate(event) {
      counts.investigate += 1;
      if (options.investigate !== undefined) return options.investigate(event);
      return {
        classification: "implementation_defect",
        root_cause: "implementation_defect",
        summary: "fake repair contract",
        evidence_paths: [".artifacts/fake/repair-contract.json"],
        repair_contract: {
          owner_schema: "wf-e1-repair-contract",
          repair_steps: ["apply the minimal fix"],
          prohibited_actions: ["do not change locked specs", "do not delete tests"],
        },
      };
    },
    async repair(request) {
      counts.repair += 1;
      return {
        summary: `fake repair by ${request.role}`,
        evidence_paths: [".artifacts/fake/repair.json"],
      };
    },
  };
  return { agents, counts };
}

test("ci_failed only proceeds for persistent failed status", () => {
  assert.equal(triggerDecision(loadFixture("ci-failed.json")).actionable, true);
  assert.deepEqual(triggerDecision(loadFixture("flaky.json")), {
    actionable: false,
    status: "ignored_flaky",
    reason: "CI-1 classified the failure as flaky; WF-E2 must not modify business code",
  });
  assert.equal(triggerDecision(loadFixture("infra-failure.json")).status, "ignored_infra");
});

test("cumulative WF-E2 limit is three consumed rounds", () => {
  assert.equal(MAX_CUMULATIVE_ROUNDS, 3);
  assert.equal(shouldInvokeInvestigator(2, 0, false), true);
  assert.equal(shouldInvokeInvestigator(1, 2, false), true);
  assert.equal(shouldInvokeInvestigator(1, 2, true), false);
});

test("three-round circuit blocks before acquiring a slot", async () => {
  const event = loadFixture("ci-failed.json");
  event.cumulative_rounds = 3;
  const adapter = new FakeRemediationAdapter(event);
  const { agents } = makeAgents();

  const result = await runPrRemediation("fixture.json", event, adapter, agents, context);

  assert.equal(result.status, "blocked");
  assert.match(result.reason, /cumulative repair limit/);
  assert.equal(adapter.slotAcquireCount, 0);
  assert.equal(adapter.pushCalls.length, 0);
  assert.equal(result.slot.acquired, false);
  assert.equal(result.slot.released, true);
});

test("flaky and infrastructure failures never enter WF-E2", async () => {
  for (const [fixture, status] of [
    ["flaky.json", "ignored_flaky"],
    ["infra-failure.json", "ignored_infra"],
  ] as const) {
    const event = loadFixture(fixture);
    const adapter = new FakeRemediationAdapter(event);
    const { agents, counts } = makeAgents();

    const result = await runPrRemediation(fixture, event, adapter, agents, context);

    assert.equal(result.status, status);
    assert.equal(adapter.slotAcquireCount, 0);
    assert.equal(counts.triage, 0);
    assert.equal(counts.repair, 0);
    assert.equal(adapter.pushCalls.length, 0);
  }
});

test("T4 rejection stays in WF-E2 and repairs the original PR", async () => {
  const event = loadFixture("t4-reject.json");
  const adapter = new FakeRemediationAdapter(event);
  const { agents } = makeAgents();

  const result = await runPrRemediation("t4-reject.json", event, adapter, agents, context);

  assert.equal(result.status, "pr_repushed");
  assert.equal(adapter.pushCalls.length, 1);
  assert.equal(result.push?.branch, event.issue.branch);
});

test("CI repair pushes only the original PR branch and releases the slot", async () => {
  const event = loadFixture("ci-failed.json");
  const adapter = new FakeRemediationAdapter(event);
  const { agents } = makeAgents();

  const result = await runPrRemediation("ci-failed.json", event, adapter, agents, context);

  assert.equal(result.status, "pr_repushed");
  assert.equal(result.run_id, "run-test");
  assert.equal(result.workflow_version, WORKFLOW_VERSION);
  assert.equal(result.branch, event.issue.branch);
  assert.equal(result.push?.branch, event.issue.branch);
  assert.equal(result.push?.force_with_lease, false);
  assert.deepEqual(adapter.pushCalls[0]?.args, ["push", "origin", event.issue.branch]);
  assert.equal(result.slot.released, true);
  assert.equal(result.cleanup.released, true);
  assert.equal(result.cleanup.worktree_preserved, false);
  assert.equal(adapter.slotReleaseCount, 1);
  assert.deepEqual(adapter.roundUpdates, [1]);
});

test("merge conflict checkpoints before rebase and pushes with --force-with-lease", async () => {
  const event = loadFixture("merge-conflict.json");
  const adapter = new FakeRemediationAdapter(event);
  const { agents } = makeAgents();

  const result = await runPrRemediation("merge-conflict.json", event, adapter, agents, context);

  assert.equal(result.status, "pr_repushed");
  assert.equal(result.push?.force_with_lease, true);
  assert.deepEqual(adapter.pushCalls[0]?.args, [
    "push",
    "--force-with-lease",
    "origin",
    event.issue.branch,
  ]);
  const checkpointIndex = adapter.calls.findIndex((call) => call.method === "checkpoint");
  const rebaseIndex = adapter.calls.findIndex((call) => call.method === "rebase");
  assert.ok(checkpointIndex >= 0 && rebaseIndex > checkpointIndex);
  assert.deepEqual(adapter.rebaseCalls, ["main"]);
});

test("rebase conflict is resolved and continued before push", async () => {
  const event = loadFixture("merge-conflict.json");
  const adapter = new FakeRemediationAdapter(event, { rebaseExit: 1 });
  const { agents, counts } = makeAgents();

  const result = await runPrRemediation("merge-conflict.json", event, adapter, agents, context);

  assert.equal(result.status, "pr_repushed");
  assert.equal(counts.repair, 2);
  assert.equal(adapter.continueRebaseCalls.length, 1);
  assert.equal(result.push?.force_with_lease, true);
});

test("checkpoint failure blocks before rebase and push", async () => {
  const event = loadFixture("merge-conflict.json");
  const adapter = new FakeRemediationAdapter(event, { checkpointExit: 1 });
  const { agents } = makeAgents();

  const result = await runPrRemediation("merge-conflict.json", event, adapter, agents, context);

  assert.equal(result.status, "blocked");
  assert.equal(adapter.rebaseCalls.length, 0);
  assert.equal(adapter.pushCalls.length, 0);
});

test("Request Changes implementation comment stays in WF-E2 using platform ID", async () => {
  const event = loadFixture("review-request-changes.json");
  const adapter = new FakeRemediationAdapter(event, {
    comments: [{ id: "platform-comment-9001", body: "fix concurrency" }],
  });
  const { agents } = makeAgents({ reviewClass: "implementation_issue" });

  const result = await runPrRemediation("review-request-changes.json", event, adapter, agents, context);

  assert.equal(result.status, "pr_repushed");
  assert.equal(adapter.pushCalls.length, 1);
});

test("event comment ID cannot replace canonical platform comment ID", async () => {
  const event = loadFixture("review-request-changes.json");
  const adapter = new FakeRemediationAdapter(event, {
    comments: [{ id: "platform-comment-9001", body: "fix concurrency" }],
  });
  const { agents } = makeAgents({ useEventCommentIds: true });

  const result = await runPrRemediation("review-request-changes.json", event, adapter, agents, context);

  assert.equal(result.status, "blocked");
  assert.match(result.reason, /platform Review comment ID/);
  assert.equal(adapter.pushCalls.length, 0);
});

test("Request Changes locked-spec comment writes DCR and preserves worktree", async () => {
  const event = loadFixture("review-request-changes.json");
  const adapter = new FakeRemediationAdapter(event, {
    comments: [{ id: "platform-comment-9001", body: "change locked contract" }],
  });
  const { agents, counts } = makeAgents({ reviewClass: "locked_spec_change" });

  const result = await runPrRemediation("review-request-changes.json", event, adapter, agents, context);

  assert.equal(result.status, "blocked::design");
  assert.equal(result.dcr?.path, "docs/demo/dcr/DCR-DEMO-01-01.md");
  assert.equal(adapter.dcrWrites.length, 1);
  assert.equal(adapter.dcrWrites[0]?.target_asset_dir, "docs/demo");
  assert.equal(counts.repair, 0);
  assert.equal(adapter.pushCalls.length, 0);
  assert.equal(result.slot.released, true);
  assert.equal(result.cleanup.worktree_preserved, true);
  assert.deepEqual(adapter.releasePreserveFlags, [true]);
});

test("non-blocking review discussion does not change code", async () => {
  const event = loadFixture("review-request-changes.json");
  const adapter = new FakeRemediationAdapter(event, {
    comments: [{ id: "platform-comment-9001", body: "question only" }],
  });
  const { agents, counts } = makeAgents({ reviewClass: "non_blocking" });

  const result = await runPrRemediation("review-request-changes.json", event, adapter, agents, context);

  assert.equal(result.status, "ignored_non_blocking");
  assert.equal(counts.repair, 0);
  assert.equal(adapter.pushCalls.length, 0);
  assert.equal(result.slot.released, true);
});

test("CI triage design conflict produces DCR without repair", async () => {
  const event = loadFixture("ci-failed.json");
  const adapter = new FakeRemediationAdapter(event);
  const { agents, counts } = makeAgents({ rootCause: "design_conflict" });

  const result = await runPrRemediation("ci-failed.json", event, adapter, agents, context);

  assert.equal(result.status, "blocked::design");
  assert.equal(adapter.dcrWrites.length, 1);
  assert.equal(counts.repair, 0);
  assert.equal(result.cleanup.worktree_preserved, true);
});

test("same failure for two rounds invokes a fresh read-only investigator before repair", async () => {
  const event = loadFixture("ci-failed.json");
  event.same_failure_rounds = 2;
  const adapter = new FakeRemediationAdapter(event);
  const { agents, counts } = makeAgents();

  const result = await runPrRemediation("ci-failed.json", event, adapter, agents, context);

  assert.equal(result.status, "pr_repushed");
  assert.equal(counts.investigate, 1);
  assert.equal(counts.repair, 1);
  assert.equal(result.investigator?.invoked, true);
});

test("investigator tracked write is blocked", async () => {
  const event = loadFixture("ci-failed.json");
  event.same_failure_rounds = 2;
  const adapter = new FakeRemediationAdapter(event, {
    investigatorStatusBefore: "",
    investigatorStatusAfter: "M src/demo/file.py\n",
  });
  const { agents } = makeAgents();

  const result = await runPrRemediation("ci-failed.json", event, adapter, agents, context);

  assert.equal(result.status, "blocked");
  assert.match(result.reason, /read-only investigator changed/);
  assert.equal(adapter.pushCalls.length, 0);
});

test("two local failures trigger investigator and persist same_failure_rounds", async () => {
  const event = loadFixture("ci-failed.json");
  event.same_failure_rounds = 0;
  const adapter = new FakeRemediationAdapter(event, { failedFlowExit: 1 });
  const { agents, counts } = makeAgents();

  const result = await runPrRemediation("ci-failed.json", event, adapter, agents, context);

  assert.equal(result.status, "blocked");
  assert.equal(counts.investigate, 1);
  assert.equal(counts.repair, 4);
  assert.equal(adapter.pushCalls.length, 0);
  assert.equal(result.slot.released, true);
  assert.equal(result.same_failure_rounds, 4);
  assert.equal(adapter.stateWrites.length, 4);
});

test("write_paths violation halts auto-retry and transitions to wait_human", async () => {
  const event = loadFixture("ci-failed.json");
  const adapter = new FakeRemediationAdapter(event, { scopeExit: 2 });
  const { agents, counts } = makeAgents();

  const result = await runPrRemediation("ci-failed.json", event, adapter, agents, context);

  assert.equal(result.status, "wait_human");
  assert.equal(counts.repair, 1);
  assert.equal(counts.investigate, 0);
  assert.equal(adapter.pushCalls.length, 0);
  assert.equal(result.slot.released, true);
  assert.equal(result.cleanup.worktree_preserved, true);
});

test("test suite governance failure halts auto-retry and transitions to wait_human", async () => {
  const event = loadFixture("ci-failed.json");
  const adapter = new FakeRemediationAdapter(event, { testSuiteExit: 2 });
  const { agents, counts } = makeAgents();

  const result = await runPrRemediation("ci-failed.json", event, adapter, agents, context);

  assert.equal(result.status, "wait_human");
  assert.equal(result.gates.test_suite, "failed");
  assert.equal(counts.repair, 1);
  assert.equal(counts.investigate, 0);
  assert.equal(adapter.pushCalls.length, 0);
  assert.equal(result.cleanup.worktree_preserved, true);
});

test("push failure is blocked and releases the slot", async () => {
  const event = loadFixture("ci-failed.json");
  const adapter = new FakeRemediationAdapter(event, { pushExit: 1 });
  const { agents } = makeAgents();

  const result = await runPrRemediation("ci-failed.json", event, adapter, agents, context);

  assert.equal(result.status, "blocked");
  assert.match(result.reason, /push original PR branch/);
  assert.equal(result.slot.released, true);
});

test("comment failure after push is blocked but keeps push evidence", async () => {
  const event = loadFixture("ci-failed.json");
  const adapter = new FakeRemediationAdapter(event, { commentExit: 1 });
  const { agents } = makeAgents();

  const result = await runPrRemediation("ci-failed.json", event, adapter, agents, context);

  assert.equal(result.status, "blocked");
  assert.equal(result.push?.branch, event.issue.branch);
  assert.equal(result.slot.released, true);
});

test("cleanup failure turns a successful push into a blocked result", async () => {
  const event = loadFixture("ci-failed.json");
  const adapter = new FakeRemediationAdapter(event, { releaseExit: 1 });
  const { agents } = makeAgents();

  const result = await runPrRemediation("ci-failed.json", event, adapter, agents, context);

  assert.equal(result.status, "blocked");
  assert.equal(result.slot.released, false);
  assert.equal(result.cleanup.released, false);
  assert.match(result.reason, /slot cleanup failed/);
});

test("fake platform side effects are idempotent for the same event", async () => {
  const event = loadFixture("ci-failed.json");
  const adapter = new FakeRemediationAdapter(event);
  const { agents } = makeAgents();

  const first = await runPrRemediation("ci-failed.json", event, adapter, agents, context);
  const second = await runPrRemediation("ci-failed.json", event, adapter, agents, context);

  assert.equal(first.status, "pr_repushed");
  assert.deepEqual(second, first);
  assert.equal(adapter.slotAcquireCount, 1);
  assert.equal(adapter.slotReleaseCount, 1);
  assert.equal(adapter.pushCalls.length, 1);
  assert.equal(adapter.prCommentCount, 1);
  assert.equal(adapter.roundUpdates.length, 1);
});

test("post-slot fetch failure still releases the acquired slot", async () => {
  const event = loadFixture("ci-failed.json");
  const adapter = new FakeRemediationAdapter(event, { fetchExit: 1 });
  const { agents } = makeAgents();

  const result = await runPrRemediation("ci-failed.json", event, adapter, agents, context);

  assert.equal(result.status, "blocked");
  assert.equal(adapter.slotAcquireCount, 1);
  assert.equal(adapter.slotReleaseCount, 1);
  assert.equal(result.slot.released, true);
});

test("event validation rejection is a blocked terminal result", async () => {
  const event = loadFixture("ci-failed.json");
  const adapter = new FakeRemediationAdapter(event, { validationExitCode: 2 });
  const { agents } = makeAgents();

  const result = await runPrRemediation("ci-failed.json", event, adapter, agents, context);

  assert.equal(result.status, "blocked");
  assert.match(result.reason, /event validation failed/);
  assert.equal(adapter.slotAcquireCount, 0);
});

test("push argument builder never introduces a new branch", () => {
  assert.deepEqual(buildPushArgs("feat/DEMO-01-pr-remediation", false), [
    "push",
    "origin",
    "feat/DEMO-01-pr-remediation",
  ]);
  assert.deepEqual(buildPushArgs("feat/DEMO-01-pr-remediation", true), [
    "push",
    "--force-with-lease",
    "origin",
    "feat/DEMO-01-pr-remediation",
  ]);
});

test("dry-run waits for approval and preserves the worktree", async () => {
  const event = loadFixture("ci-failed.json");
  const adapter = new FakeRemediationAdapter(event);
  const { agents } = makeAgents();
  const dryRunContext: RemediationContext = {
    ...context,
    apply_side_effects: false,
    apply_approved: false,
  };

  const result = await runPrRemediation("ci-failed.json", event, adapter, agents, dryRunContext);

  assert.equal(result.status, "wait_human");
  assert.equal(adapter.pushCalls.length, 0);
  assert.equal(result.cleanup.worktree_preserved, true);
});

test("JSON redline stops retries and waits for a human", async () => {
  const event = loadFixture("ci-failed.json");
  const adapter = new FakeRemediationAdapter(event, { scopeExit: 2 });
  const { agents, counts } = makeAgents();

  const result = await runPrRemediation("ci-failed.json", event, adapter, agents, context);

  assert.equal(result.status, "wait_human");
  assert.equal(counts.repair, 1);
  assert.equal(counts.investigate, 0);
  assert.equal(adapter.pushCalls.length, 0);
  assert.equal(result.cleanup.worktree_preserved, true);
});

test("tester cannot write outside tests/fixtures", async () => {
  const event = loadFixture("ci-failed.json");
  const adapter = new FakeRemediationAdapter(event, {
    changedFiles: ["tests/e2e/demo.spec.ts"],
  });
  const { agents, counts } = makeAgents({ rootCause: "fixture_compatibility" });

  const result = await runPrRemediation("ci-failed.json", event, adapter, agents, context);

  assert.equal(result.status, "wait_human");
  assert.equal(counts.repair, 1);
  assert.equal(adapter.pushCalls.length, 0);
  assert.match(result.reason, /tests\/fixtures/);
});

test("fake adapter exposes deterministic failure results", () => {
  assert.deepEqual(ok("ok"), { exitCode: 0, stdout: "ok", stderr: "" });
  assert.deepEqual(fail(2, "bad"), { exitCode: 2, stdout: "", stderr: "bad" });
});
