import { spawnSync } from "node:child_process";
import {
  existsSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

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

const PROJECT_ROOT = fileURLToPath(new URL("../../../", import.meta.url));

function run(command: string, args: string[], cwd?: string): CommandResult {
  const result = spawnSync(command, args, {
    cwd,
    encoding: "utf8",
    env: { ...process.env, GIT_TERMINAL_PROMPT: "0" },
  });
  return {
    exitCode: result.status ?? 127,
    stdout: result.stdout ?? "",
    stderr: result.stderr ?? "",
  };
}

function git(root: string, args: string[]): CommandResult {
  return run("git", ["-C", root, ...args]);
}

function mustGit(root: string, args: string[]): void {
  const result = git(root, args);
  if (result.exitCode !== 0) {
    throw new Error(`git ${args.join(" ")} failed: ${result.stderr || result.stdout}`);
  }
}

export interface RealGitRepo {
  root: string;
  repo: string;
  remote: string;
  worktree: string;
  event: RemediationEvent;
}

export function createRealGitRepo(): RealGitRepo {
  const root = mkdtempSync(join(tmpdir(), "wf-e2-git-"));
  const repo = join(root, "repo");
  const remote = join(root, "remote.git");
  const worktree = join(root, "worktree");
  mkdirSync(repo, { recursive: true });

  mustGit(root, ["init", "--bare", remote]);
  mustGit(repo, ["init", "-q", "-b", "main"]);
  mustGit(repo, ["config", "user.email", "wf-e2@example.com"]);
  mustGit(repo, ["config", "user.name", "WF-E2 Test"]);
  mustGit(repo, ["config", "commit.gpgsign", "false"]);
  mustGit(repo, ["config", "tag.gpgsign", "false"]);
  mkdirSync(join(repo, "src", "demo"), { recursive: true });
  mkdirSync(join(repo, "docs", "demo"), { recursive: true });
  writeFileSync(join(repo, "src", "demo", "file.txt"), "base\n", "utf8");
  writeFileSync(join(repo, "docs", "demo", "SPEC.md"), "# Demo SPEC\n", "utf8");
  mustGit(repo, ["add", "."]);
  mustGit(repo, ["commit", "-q", "-m", "base"]);
  mustGit(repo, ["remote", "add", "origin", remote]);
  mustGit(repo, ["push", "-q", "origin", "main"]);

  const event = JSON.parse(
    readFileSync(join(PROJECT_ROOT, "skills/pr-remediation/tests/fixtures/merge-conflict.json"), "utf8"),
  ) as RemediationEvent;
  event.repro_argv = ["python3", "-c", "print('ok')"];
  mustGit(repo, ["checkout", "-q", "-b", event.issue.branch]);
  writeFileSync(join(repo, "src", "demo", "feature.txt"), "feature\n", "utf8");
  mustGit(repo, ["add", "."]);
  mustGit(repo, ["commit", "-q", "-m", "feature"]);
  mustGit(repo, ["push", "-q", "origin", event.issue.branch]);
  mustGit(repo, ["checkout", "-q", "main"]);
  mustGit(repo, ["branch", "-D", event.issue.branch]);
  writeFileSync(join(repo, "src", "demo", "file.txt"), "main\n", "utf8");
  mustGit(repo, ["add", "."]);
  mustGit(repo, ["commit", "-q", "-m", "main advanced"]);
  mustGit(repo, ["push", "-q", "origin", "main"]);

  return { root, repo, remote, worktree, event };
}

export class RealGitRemediationAdapter implements RemediationAdapter {
  readonly calls: string[] = [];
  readonly pushCalls: Array<{ branch: string; forceWithLease: boolean }> = [];
  readonly comments: string[] = [];
  result: RemediationResult | null = null;
  private state: RemediationState;
  private cumulative = 0;
  private readonly repo: RealGitRepo;
  private readonly slot: SlotHandle;

  constructor(repo: RealGitRepo) {
    this.repo = repo;
    this.state = {
      same_failure_rounds: repo.event.same_failure_rounds,
      cumulative_rounds: repo.event.cumulative_rounds,
    };
    this.slot = {
      id: "1",
      worktree_path: repo.worktree,
      port_group: [18001, 15001],
      database_schema: "app_slot_1",
      acquired: false,
    };
  }

  private artifact(name: string): string {
    return join(this.repo.root, ".artifacts", this.repo.event.issue.plan_key, "pr-remediation", this.repo.event.event_id, name);
  }

  async validateEvent(): Promise<CommandResult> {
    return { exitCode: 0, stdout: "", stderr: "" };
  }

  async readResult(): Promise<RemediationResult | null> {
    const path = this.artifact("result.json");
    return existsSync(path) ? (JSON.parse(readFileSync(path, "utf8")) as RemediationResult) : null;
  }

  async readState(): Promise<RemediationState> {
    return { ...this.state };
  }

  async writeState(_eventId: string, state: RemediationState): Promise<CommandResult> {
    this.state = { ...state };
    return { exitCode: 0, stdout: "", stderr: "" };
  }

  async getPr(): Promise<PrMetadata> {
    return {
      number: this.repo.event.pr_number,
      branch: this.repo.event.issue.branch,
      issue_number: this.repo.event.issue.issue_number,
      state: "open",
      base_branch: "main",
      head_sha: "before-sha",
    };
  }

  async getReviewComments(): Promise<ReviewComment[]> {
    return [];
  }

  async getCumulativeRounds(): Promise<number> {
    return this.cumulative;
  }

  async setCumulativeRounds(_prNumber: number, round: number): Promise<CommandResult> {
    this.cumulative = round;
    return { exitCode: 0, stdout: "", stderr: "" };
  }

  async acquireSlot(): Promise<SlotHandle> {
    this.calls.push("acquireSlot");
    if (existsSync(this.repo.worktree)) {
      const top = git(this.repo.worktree, ["rev-parse", "--show-toplevel"]);
      if (top.exitCode !== 0 || top.stdout.trim() !== this.repo.worktree) {
        throw new Error("residual worktree directory is not the expected git worktree");
      }
      return { ...this.slot, acquired: true };
    }
    mustGit(this.repo.repo, ["fetch", "origin", this.repo.event.issue.branch]);
    mustGit(this.repo.repo, ["fetch", "origin", "main"]);
    mustGit(this.repo.repo, [
      "worktree",
      "add",
      "-b",
      this.repo.event.issue.branch,
      this.repo.worktree,
      `origin/${this.repo.event.issue.branch}`,
    ]);
    return { ...this.slot, acquired: true };
  }

  async releaseSlot(_slot: SlotHandle, preserveWorktree: boolean): Promise<SlotReleaseResult> {
    this.calls.push("releaseSlot");
    if (preserveWorktree) {
      return { result: { exitCode: 0, stdout: "", stderr: "" }, worktree_preserved: true };
    }
    const removed = git(this.repo.repo, ["worktree", "remove", "--force", this.repo.worktree]);
    return {
      result: removed,
      worktree_preserved: removed.exitCode !== 0,
    };
  }

  async fetchPrBranch(branch: string, worktreePath: string): Promise<CommandResult> {
    const fetch = git(worktreePath, ["fetch", "origin", branch]);
    return fetch.exitCode === 0 ? git(worktreePath, ["checkout", branch]) : fetch;
  }

  async revParse(worktreePath: string, ref: string): Promise<CommandResult> {
    return git(worktreePath, ["rev-parse", ref]);
  }

  async gitStatus(worktreePath: string): Promise<CommandResult> {
    return git(worktreePath, ["status", "--porcelain"]);
  }

  async listChangedFiles(worktreePath: string, baseRef: string): Promise<string[]> {
    const diff = git(worktreePath, ["diff", "--name-only", baseRef]);
    if (diff.exitCode !== 0) throw new Error(diff.stderr || diff.stdout);
    const untracked = git(worktreePath, ["ls-files", "--others", "--exclude-standard"]);
    if (untracked.exitCode !== 0) throw new Error(untracked.stderr || untracked.stdout);
    return [
      ...new Set(
        `${diff.stdout}\n${untracked.stdout}`
          .split("\n")
          .map((line) => line.trim())
          .filter((line) => line.length > 0),
      ),
    ];
  }

  async validateWriteScope(
    worktreePath: string,
    event: RemediationEvent,
    role: string,
    baseRef: string,
  ): Promise<CommandResult> {
    const envelopePath = this.artifact("issue-envelope.json");
    mkdirSync(dirname(envelopePath), { recursive: true });
    writeFileSync(
      envelopePath,
      JSON.stringify({
        plan_key: event.issue.plan_key,
        subsystem_id: "demo",
        difficulty_tier: "T2",
        risk_tags: ["cross_subsystem"],
        human_gates: [],
        write_paths: event.issue.write_paths,
        docs_anchors: event.issue.docs_anchors,
      }),
      "utf8",
    );
    return run("python3", [
      join(PROJECT_ROOT, "../issue-delivery/skills/issue-delivery/scripts/validate_write_scope.py"),
      "--project-root",
      worktreePath,
      "--issue-envelope",
      envelopePath,
      "--role",
      role === "tester" ? "tester" : "builder",
      "--base-ref",
      baseRef,
      "--json",
    ]);
  }

  async checkpoint(worktreePath: string, message: string): Promise<CommandResult> {
    this.calls.push("checkpoint");
    const add = git(worktreePath, ["add", "-A"]);
    return add.exitCode === 0 ? git(worktreePath, ["commit", "-m", message]) : add;
  }

  async rebase(worktreePath: string, baseBranch: string): Promise<CommandResult> {
    this.calls.push("rebase");
    const fetch = git(worktreePath, ["fetch", "origin", baseBranch]);
    return fetch.exitCode === 0 ? git(worktreePath, ["rebase", `origin/${baseBranch}`]) : fetch;
  }

  async continueRebase(worktreePath: string): Promise<CommandResult> {
    this.calls.push("continueRebase");
    const add = git(worktreePath, ["add", "-u"]);
    return add.exitCode === 0
      ? git(worktreePath, ["-c", "core.editor=true", "rebase", "--continue"])
      : add;
  }

  async hasChanges(worktreePath: string): Promise<boolean> {
    return (await this.gitStatus(worktreePath)).stdout.trim().length > 0;
  }

  async runStaticGate(): Promise<CommandResult> {
    return { exitCode: 0, stdout: "", stderr: "" };
  }

  async runFailedFlow(worktreePath: string, argv: string[]): Promise<CommandResult> {
    return run(argv[0]!, argv.slice(1), worktreePath);
  }

  async runTestSuiteGovernance(): Promise<CommandResult> {
    return { exitCode: 0, stdout: "", stderr: "" };
  }

  async push(worktreePath: string, branch: string, forceWithLease: boolean): Promise<CommandResult> {
    this.calls.push("push");
    this.pushCalls.push({ branch, forceWithLease });
    return git(worktreePath, buildPushArgs(branch, forceWithLease));
  }

  async postPrComment(_prNumber: number, body: string): Promise<CommandResult> {
    this.comments.push(body);
    return { exitCode: 0, stdout: "", stderr: "" };
  }

  async writeDcr(input: DcrInput): Promise<DcrWriteReceipt> {
    const path = join(this.repo.root, input.target_asset_dir, "dcr", `DCR-${input.source_plan_key}-01.md`);
    mkdirSync(dirname(path), { recursive: true });
    writeFileSync(path, `# ${input.source_plan_key}\n`, "utf8");
    return { id: `DCR-${input.source_plan_key}-01`, path, result: { exitCode: 0, stdout: "", stderr: "" } };
  }

  async writeResult(result: RemediationResult): Promise<CommandResult> {
    const path = this.artifact("result.json");
    mkdirSync(dirname(path), { recursive: true });
    writeFileSync(path, JSON.stringify(result, null, 2) + "\n", "utf8");
    this.result = result;
    return { exitCode: 0, stdout: "", stderr: "" };
  }
}
