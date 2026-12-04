import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import {
  WORKFLOW_VERSION,
  runPrRemediation,
  type RemediationAgentPorts,
  type RemediationContext,
  type RemediationEvent,
} from "../tools/workflow-kit/core.ts";
import {
  RealGitRemediationAdapter,
  createRealGitRepo,
  type RealGitRepo,
} from "./real-git-adapter.ts";

const PROJECT_ROOT = fileURLToPath(new URL("../../../", import.meta.url));
const context: RemediationContext = {
  run_id: "run-real-git",
  workflow_version: WORKFLOW_VERSION,
  apply_side_effects: true,
  apply_approved: true,
};

function git(root: string, args: string[]): string {
  const result = spawnSync("git", ["-C", root, ...args], {
    encoding: "utf8",
    env: { ...process.env, GIT_TERMINAL_PROMPT: "0" },
  });
  assert.equal(result.status, 0, result.stderr || result.stdout);
  return (result.stdout ?? "").trim();
}

function withRepo(callback: (repo: RealGitRepo) => void): void {
  const repo = createRealGitRepo();
  try {
    callback(repo);
  } finally {
    rmSync(repo.root, { recursive: true, force: true });
  }
}

function rebaseAgents(): { agents: RemediationAgentPorts; repairCount: () => number } {
  let repairs = 0;
  const agents: RemediationAgentPorts = {
    async triage(event) {
      return {
        root_cause: event.trigger === "merge_conflict" ? "rebase_conflict" : "implementation_defect",
        summary: "real git triage",
        evidence_paths: [".artifacts/real-git/triage.json"],
        recommended_role: "remediator",
      };
    },
    async investigate() {
      return {
        classification: "implementation_defect",
        root_cause: "implementation_defect",
        summary: "real git investigation",
        evidence_paths: [".artifacts/real-git/investigation.json"],
        repair_contract: { owner_schema: "wf-e1-repair-contract" },
      };
    },
    async repair(request) {
      repairs += 1;
      const file = join(request.worktree_path, "src", "demo", "file.txt");
      writeFileSync(file, repairs === 1 ? "feature repair\n" : "resolved\n", "utf8");
      return {
        summary: repairs === 1 ? "uncommitted repair" : "resolved rebase conflict",
        evidence_paths: [file],
      };
    },
  };
  return { agents, repairCount: () => repairs };
}

function validateResult(repo: RealGitRepo): void {
  const resultPath = join(
    repo.root,
    ".artifacts",
    repo.event.issue.plan_key,
    "pr-remediation",
    repo.event.event_id,
    "result.json",
  );
  const result = spawnSync(
    "python3",
    [
      join(PROJECT_ROOT, "skills/pr-remediation/scripts/validate_pr_remediation.py"),
      "--result",
      resultPath,
      "--project-root",
      PROJECT_ROOT,
    ],
    { encoding: "utf8" },
  );
  assert.equal(result.status, 0, result.stdout + result.stderr);
}

test("real git: checkpoint → rebase conflict → resolve → continue → force-with-lease push", async () => {
  const repo = createRealGitRepo();
  try {
    const adapter = new RealGitRemediationAdapter(repo);
    const { agents, repairCount } = rebaseAgents();

    const result = await runPrRemediation("merge-conflict.json", repo.event, adapter, agents, context);

    assert.equal(result.status, "pr_repushed", result.reason);
    assert.equal(result.push?.force_with_lease, true);
    assert.equal(repairCount(), 2);
    assert.ok(adapter.calls.indexOf("checkpoint") < adapter.calls.indexOf("rebase"));
    assert.ok(adapter.calls.includes("continueRebase"));
    assert.equal(adapter.pushCalls.length, 1);
    assert.equal(
      git(repo.repo, ["--git-dir", repo.remote, "show", `${repo.event.issue.branch}:src/demo/file.txt`]),
      "resolved",
    );
    assert.equal(result.slot.released, true);
    validateResult(repo);
  } finally {
    rmSync(repo.root, { recursive: true, force: true });
  }
});

test("real git: staged out-of-scope file is visible to write_paths gate", async () => {
  const repo = createRealGitRepo();
  try {
    const adapter = new RealGitRemediationAdapter(repo);
    let repairs = 0;
    const agents: RemediationAgentPorts = {
      async triage(event) {
        return {
          root_cause: event.trigger === "merge_conflict" ? "rebase_conflict" : "implementation_defect",
          summary: "staged violation",
          evidence_paths: [".artifacts/real-git/triage.json"],
          recommended_role: "remediator",
        };
      },
      async investigate() {
        return {
          classification: "implementation_defect",
          root_cause: "implementation_defect",
          summary: "still violation",
          evidence_paths: [".artifacts/real-git/investigation.json"],
          repair_contract: { owner_schema: "wf-e1-repair-contract" },
        };
      },
      async repair(request) {
        repairs += 1;
        writeFileSync(join(request.worktree_path, "src", "demo", "file.txt"), "allowed\n", "utf8");
        writeFileSync(join(request.worktree_path, "docs", "demo", "SPEC.md"), "forbidden\n", "utf8");
        const staged = spawnSync("git", ["-C", request.worktree_path, "add", "docs/demo/SPEC.md"], {
          encoding: "utf8",
        });
        assert.equal(staged.status, 0, staged.stderr);
        return { summary: "staged forbidden file", evidence_paths: ["docs/demo/SPEC.md"] };
      },
    };

    const result = await runPrRemediation("merge-conflict.json", repo.event, adapter, agents, context);

    assert.equal(result.status, "wait_human");
    assert.ok(repairs >= 1);
    assert.equal(adapter.pushCalls.length, 0);
    assert.equal(result.slot.released, true);
    assert.equal(result.cleanup.worktree_preserved, true);
    validateResult(repo);
  } finally {
    rmSync(repo.root, { recursive: true, force: true });
  }
});

test("real git: branch occupied by another worktree blocks safely", async () => {
  const repo = createRealGitRepo();
  try {
    const occupied = join(repo.root, "occupied");
    git(repo.repo, ["worktree", "add", "-b", repo.event.issue.branch, occupied, `origin/${repo.event.issue.branch}`]);
    const adapter = new RealGitRemediationAdapter(repo);
    const { agents } = rebaseAgents();

    const result = await runPrRemediation("merge-conflict.json", repo.event, adapter, agents, context);

    assert.equal(result.status, "blocked");
    assert.equal(adapter.pushCalls.length, 0);
    assert.match(result.reason, /worktree|branch|already/i);
  } finally {
    rmSync(repo.root, { recursive: true, force: true });
  }
});

test("real git: residual non-worktree directory blocks instead of checking out main", async () => {
  const repo = createRealGitRepo();
  try {
    mkdirSync(repo.worktree, { recursive: true });
    writeFileSync(join(repo.worktree, "residual.txt"), "not a git worktree\n", "utf8");
    const adapter = new RealGitRemediationAdapter(repo);
    const { agents } = rebaseAgents();

    const result = await runPrRemediation("merge-conflict.json", repo.event, adapter, agents, context);

    assert.equal(result.status, "blocked");
    assert.equal(adapter.pushCalls.length, 0);
    assert.match(result.reason, /residual worktree/i);
  } finally {
    rmSync(repo.root, { recursive: true, force: true });
  }
});

test("real git: resume reuses result and does not repeat push", async () => {
  const repo = createRealGitRepo();
  try {
    const adapter = new RealGitRemediationAdapter(repo);
    const { agents } = rebaseAgents();

    const first = await runPrRemediation("merge-conflict.json", repo.event, adapter, agents, context);
    const second = await runPrRemediation("merge-conflict.json", repo.event, adapter, agents, context);

    assert.equal(first.status, "pr_repushed");
    assert.deepEqual(second, first);
    assert.equal(adapter.pushCalls.length, 1);
    assert.equal(adapter.calls.filter((call) => call === "acquireSlot").length, 1);
  } finally {
    rmSync(repo.root, { recursive: true, force: true });
  }
});
