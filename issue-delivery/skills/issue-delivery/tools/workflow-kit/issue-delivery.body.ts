/* zcode-workflow
description: WF-E1 单 Issue 切片交付：校验外部领取凭据、启动隔离热环境、Builder 实现、Tester 局部黑盒验收、8 轮零文件交接负反馈与停滞/震荡熔断调查、推送唯一 PR 并释放槽位。
whenToUse: 已由外部调度器或用户领取一条标准 Issue，并具备 claim receipt 时运行。工作流只负责本地 Phase 0–4 交付，不等待远端 CI、Merge Queue 或人工审批，也不合并 PR。
args:
  projectRoot:
    type: string
    description: 目标项目根目录
    default: .
  skillRoot:
    type: string
    description: 已安装的 issue-delivery Skill 根目录
    default: .agents/skills/issue-delivery
  skillsRoot:
    type: string
    description: 共享治理 Skill 根目录
    default: .agents/skills
  validateTestSuiteScript:
    type: string
    description: 六项黑盒测试治理门禁脚本路径
    default: .agents/skills/issue-delivery/tools/validate_test_suite.py
  issue:
    type: string
    description: 已领取的 Issue 编号或 URL
  platform:
    type: string
    description: github、gitlab 或 auto
    default: auto
  claimReceipt:
    type: string
    description: 外部领取凭据 JSON 路径
  expectedClaimant:
    type: string
    description: 当前操作者标识，必须与 claim receipt 的 claimed_by 一致
  baseRef:
    type: string
    description: 静态底线与测试 diff 比较基线
    default: main
  smokeMode:
    type: boolean
    description: 使用 mock/fake adapter，禁止真实 push 与远端 PR/MR 写操作
    default: false
*/

// === BODY START ===

interface LoadReceipt {
  status: string;
  plan_key: string;
  issue_ref: string;
  claim_ref: string;
  artifacts_dir: string;
  issue_envelope: string;
  required_acs: string;
}

interface SlotReceipt {
  status: string;
  slot_id: number;
  worktree_path: string;
  branch: string;
  api_port: number;
  web_port: number;
  database: string;
}

interface ReleaseReceipt {
  status: string;
  cleanup: {
    runtime_released: boolean;
    ports_released: boolean;
    database_released: boolean;
    worktree_status: "removed" | "preserved" | "not_created";
  };
}

interface PublishReceipt {
  status: string;
  plan_key: string;
  issue_ref: string;
  claim_ref: string;
  branch: string;
  slot_id: number;
  artifacts_dir: string;
  pr_url: string;
}

interface BuilderRepairReply {
  status: "fixed" | "need_clarification" | "design_conflict";
  question?: string;
  summary: string;
}

interface TargetedRetestReply {
  status: "PASS" | "FAIL";
  summary: string;
  relay?: TestFailureRelay;
}

class HumanRedlineError extends Error {}

interface WorkflowOutcome {
  status: "pr_opened" | "wait_human" | "blocked" | "blocked::design";
  plan_key: string;
  issue_ref: string;
  claim_ref: string;
  branch: string;
  slot_id: number | null;
  artifacts_dir: string;
  pr_url?: string;
  dcr_path?: string;
  reason?: string;
  blackbox_rounds: number;
  investigation_rounds: number;
  cleanup?: ReleaseReceipt["cleanup"];
  verification: {
    mode: "mock_fake" | "command_adapter";
    verified: string[];
    notCovered: string[];
  };
}

const projectRoot = String(args.projectRoot ?? ".").trim() || ".";
const skillRoot = String(args.skillRoot ?? ".agents/skills/issue-delivery").replace(/\/+$/, "");
const skillsRoot = String(args.skillsRoot ?? ".agents/skills").replace(/\/+$/, "");
const validateTestSuiteScript = String(
  args.validateTestSuiteScript ?? `${skillRoot}/tools/validate_test_suite.py`,
).trim();
const issueRef = String(args.issue ?? "").trim();
const platform = String(args.platform ?? "auto").trim() || "auto";
const claimReceipt = String(args.claimReceipt ?? "").trim();
const expectedClaimant = String(args.expectedClaimant ?? "").trim();
const baseRef = String(args.baseRef ?? "main").trim() || "main";
const smokeMode = args.smokeMode === true;

if (!issueRef || !claimReceipt || !expectedClaimant) {
  throw new Error("issue、claimReceipt 与 expectedClaimant 为必填参数");
}

const artifactsRoot = `${projectRoot}/.artifacts`;
const loadArgs = scriptArgs(skillRoot, "load_issue.py", [
  "--project-root", projectRoot,
  "--issue", issueRef,
  "--platform", platform,
  "--claim-receipt", claimReceipt,
  "--expected-claimant", expectedClaimant,
  "--artifacts-dir", artifactsRoot,
  "--json",
]);

const loadResult = await world.run("python3", loadArgs, { output: { tail: 16_384 } });
if (loadResult.exitCode != 0) {
  throw new Error(`Phase 0 Issue/领取凭据校验失败：\n${loadResult.stdout}\n${loadResult.stderr}`);
}
const loaded = parseJson<LoadReceipt>(loadResult.stdout);
const planKey = loaded.plan_key;
const artifactsDir = loaded.artifacts_dir;
const envelopePath = loaded.issue_envelope;
const branch = deliveryBranch(planKey, loaded.issue_ref);

async function loadPersona(role: string): Promise<string> {
  const [raw, rules] = await Promise.all([
    files.read(`${skillRoot}/references/personas/${role}.md`),
    files.read(`${skillRoot}/references/agents-md.md`),
  ]);
  const expand = (text: string) =>
    text
      .replaceAll("${ZCODE_SKILL_DIR}", skillRoot)
      .replaceAll("${ZCODE_SKILLS_ROOT}", skillsRoot);
  return `${expand(stripFrontmatter(rules))}\n\n${expand(stripFrontmatter(raw))}`;
}

async function runHealthProbe(worktree: string, slotId: number): Promise<{ ok: boolean; output: string }> {
  const health = await world.run(
    "python3",
    scriptArgs(skillRoot, "run_checks.py", [
      "--project-root", worktree,
      "--config", `${projectRoot}/.issue-delivery.json`,
      "--issue-envelope", envelopePath,
      "--mode", "health",
      "--plan-key", planKey,
      "--slot-id", String(slotId),
      "--json",
    ]),
    { output: { tail: 16_384 } },
  );
  return {
    ok: health.exitCode == 0,
    output: `${health.stdout}\n${health.stderr}`.trim(),
  };
}

async function runStaticGates(
  worktree: string,
  slotId: number,
): Promise<{ ok: boolean; output: string; redline: boolean }> {
  const scope = await world.run(
    "python3",
    scriptArgs(skillRoot, "validate_write_scope.py", [
      "--project-root", worktree,
      "--issue-envelope", envelopePath,
      "--role", "builder",
      "--base-ref", baseRef,
      "--json",
    ]),
    { output: { tail: 16_384 } },
  );
  if (scope.exitCode != 0) {
    return {
      ok: false,
      output: `${scope.stdout}\n${scope.stderr}`.trim(),
      redline: scope.exitCode == 2 && scope.stdout.trim().startsWith("{"),
    };
  }

  const migrations = await world.run(
    "python3",
    scriptArgs(skillRoot, "validate_migrations.py", [
      "--project-root", worktree,
      "--base-ref", baseRef,
      "--json",
    ]),
    { output: { tail: 16_384 } },
  );
  if (migrations.exitCode != 0) {
    return {
      ok: false,
      output: `${migrations.stdout}\n${migrations.stderr}`.trim(),
      redline: migrations.exitCode == 2 && migrations.stdout.trim().startsWith("{"),
    };
  }

  const staticCheck = await world.run(
    "python3",
    scriptArgs(skillRoot, "run_checks.py", [
      "--project-root", worktree,
      "--config", `${projectRoot}/.issue-delivery.json`,
      "--issue-envelope", envelopePath,
      "--mode", "static",
      "--plan-key", planKey,
      "--slot-id", String(slotId),
      "--json",
    ]),
    { output: { tail: 16_384 } },
  );
  return {
    ok: staticCheck.exitCode == 0,
    output: `${staticCheck.stdout}\n${staticCheck.stderr}`.trim(),
    redline: staticCheck.exitCode == 2 && staticCheck.stdout.trim().startsWith("{"),
  };
}

async function runAcceptance(
  worktree: string,
  slotId: number,
): Promise<{ exitCode: number; output: string }> {
  const result = await world.run(
    "python3",
    scriptArgs(skillRoot, "run_checks.py", [
      "--project-root", worktree,
      "--config", `${projectRoot}/.issue-delivery.json`,
      "--issue-envelope", envelopePath,
      "--mode", "acceptance",
      "--plan-key", planKey,
      "--slot-id", String(slotId),
      "--json",
    ]),
    { output: { tail: 16_384 } },
  );
  return { exitCode: result.exitCode, output: `${result.stdout}\n${result.stderr}`.trim() };
}

async function runTestGovernance(
  worktree: string,
  testerBaseRef: string,
): Promise<{ exitCode: number; output: string; redline: boolean }> {
  const governance = await world.run(
    "python3",
    [
      validateTestSuiteScript,
      "--project-root", worktree,
      "--role", "tester",
      "--plan-key", planKey,
      "--required-acs", loaded.required_acs,
      "--issue-envelope", envelopePath,
      "--base-ref", baseRef,
      "--role-base-ref", testerBaseRef,
      "--justification-path", `${artifactsDir}/test-diff-justification.md`,
      "--justification-schema", `${skillRoot}/schemas/test-diff-justification.schema.json`,
      "--json",
    ],
    { output: { tail: 16_384 } },
  );
  return {
    exitCode: governance.exitCode,
    output: `${governance.stdout}\n${governance.stderr}`.trim(),
    redline: governance.exitCode === 2 && governance.stdout.trim().startsWith("{"),
  };
}

async function checkpointBuilderChanges(worktree: string): Promise<string> {
  const status = await world.run("git", ["-C", worktree, "status", "--porcelain"], {
    output: { tail: 16_384 },
  });
  if (status.exitCode != 0) {
    throw new Error(`无法读取 Builder 工作树状态：\n${status.stdout}\n${status.stderr}`);
  }
  if (status.stdout.trim()) {
    const add = await world.run("git", ["-C", worktree, "add", "-A"], { output: { tail: 16_384 } });
    if (add.exitCode != 0) {
      throw new Error(`Builder checkpoint 暂存失败：\n${add.stdout}\n${add.stderr}`);
    }
    const commit = await world.run(
      "git",
      ["-C", worktree, "commit", "-m", `chore: checkpoint builder changes for ${planKey}`],
      { output: { tail: 16_384 } },
    );
    if (commit.exitCode != 0) {
      throw new Error(`Builder checkpoint 提交失败：\n${commit.stdout}\n${commit.stderr}`);
    }
  }
  const head = await world.run("git", ["-C", worktree, "rev-parse", "HEAD"], {
    output: { tail: 16_384 },
  });
  if (head.exitCode != 0) {
    throw new Error(`无法读取 Builder checkpoint：\n${head.stdout}\n${head.stderr}`);
  }
  return head.stdout.trim();
}

async function finalizeWorktree(worktree: string): Promise<void> {
  const status = await world.run("git", ["-C", worktree, "status", "--porcelain"], {
    output: { tail: 16_384 },
  });
  if (status.exitCode != 0) {
    throw new Error(`无法读取交付前工作树状态：\n${status.stdout}\n${status.stderr}`);
  }
  if (!status.stdout.trim()) return;
  const add = await world.run("git", ["-C", worktree, "add", "-A"], { output: { tail: 16_384 } });
  if (add.exitCode != 0) {
    throw new Error(`交付前暂存失败：\n${add.stdout}\n${add.stderr}`);
  }
  const commit = await world.run(
    "git",
    ["-C", worktree, "commit", "-m", `feat: complete ${planKey} delivery slice`],
    { output: { tail: 16_384 } },
  );
  if (commit.exitCode != 0) {
    throw new Error(`交付前提交失败：\n${commit.stdout}\n${commit.stderr}`);
  }
}

function normalizeFailureRelay(raw: Partial<TestFailureRelay>, round: number, rawOutput: string): TestFailureRelay {
  const acId = raw.ac_id?.trim() || loaded.required_acs.split(",")[0]?.trim() || "AC-1";
  const testFile = raw.test_file?.trim() || "tests/unknown";
  const testName = raw.test_name?.trim() || "acceptance_failure";
  const expected = raw.expected?.trim() || "acceptance command exit 0";
  const actual = raw.actual?.trim() || "acceptance command non-zero";
  return {
    round,
    fingerprint:
      raw.fingerprint?.trim() ||
      failureFingerprint({ ac_id: acId, test_file: testFile, test_name: testName, expected, actual }),
    ac_id: acId,
    test_file: testFile,
    test_name: testName,
    repro_command: raw.repro_command?.trim() || "acceptance",
    expected,
    actual,
    raw_output_tail: raw.raw_output_tail?.trim() || tailLines(rawOutput, 50),
    binary_artifacts: raw.binary_artifacts,
    testability_request: raw.testability_request,
  };
}

function verification(mode: "mock_fake" | "command_adapter"): WorkflowOutcome["verification"] {
  return {
    mode,
    verified:
      mode === "mock_fake"
        ? ["mock runtime 编排", "fake gh/glab 幂等", "8 轮状态机与门禁", "槽位释放"]
        : ["command adapter 命令链", "静态底线与局部黑盒 8 轮负反馈", "槽位释放"],
    notCovered:
      mode === "mock_fake"
        ? [
            "真实 Docker/PostgreSQL",
            "真实目标应用 HTTP+DB 黑盒",
            "真实远端 PR/push",
            "跨主机领单原子性",
          ]
        : ["跨主机领单原子性"],
  };
}

let state = initialDeliveryState();
const trajectory: TrajectoryEntry[] = [];
let slotAllocated = false;
let slot: SlotReceipt | null = null;
let preserveWorktree = false;
let detectedDcrPath = "";
let outcome: WorkflowOutcome = {
  status: "blocked",
  plan_key: planKey,
  issue_ref: loaded.issue_ref,
  claim_ref: loaded.claim_ref,
  branch,
  slot_id: null,
  artifacts_dir: artifactsDir,
  reason: "工作流未完成",
  blackbox_rounds: 0,
  investigation_rounds: 0,
  cleanup: undefined,
  verification: verification(smokeMode ? "mock_fake" : "command_adapter"),
};

try {
  // ===========================================================================
  // Phase 0: 领取凭据校验与隔离热环境启动
  // ===========================================================================
  phase("Phase 0: 领取凭据校验与隔离热环境启动");

  const allocate = await world.run(
    "python3",
    scriptArgs(skillRoot, "slot_manager.py", [
      "allocate",
      "--project-root", projectRoot,
      "--plan-key", planKey,
      "--branch", branch,
      "--base-ref", baseRef,
      "--config", `${projectRoot}/.issue-delivery.json`,
      "--artifacts-dir", artifactsRoot,
      "--json",
    ]),
    { output: { tail: 16_384 } },
  );
  if (allocate.exitCode != 0) {
    throw new Error(`临时槽位分配失败：\n${allocate.stdout}\n${allocate.stderr}`);
  }
  slot = parseJson<SlotReceipt>(allocate.stdout);
  slotAllocated = true;

  const migrate = await world.run(
    "python3",
    scriptArgs(skillRoot, "run_checks.py", [
      "--project-root", slot.worktree_path,
      "--config", `${projectRoot}/.issue-delivery.json`,
      "--issue-envelope", envelopePath,
      "--mode", "migrate",
      "--plan-key", planKey,
      "--slot-id", String(slot.slot_id),
      "--json",
    ]),
    { output: { tail: 16_384 } },
  );
  if (migrate.exitCode != 0) {
    throw new Error(`热环境迁移失败：\n${migrate.stdout}\n${migrate.stderr}`);
  }

  const bootHealth = await runHealthProbe(slot.worktree_path, slot.slot_id);
  if (!bootHealth.ok) {
    throw new Error(`热环境健康探针失败：\n${bootHealth.output}`);
  }

  state = transition(state, { type: "preflight_passed" });
  report({ phase: "Phase 0", status: "PASS", planKey, slotId: slot.slot_id, branch });

  // ===========================================================================
  // Phase 1: 切片实现与静态底线（常驻 Builder 会话）
  // ===========================================================================
  phase("Phase 1: 切片实现与静态底线");

  const builderPersona = await loadPersona("builder");
  const builder = agent(`Builder·${planKey}`, { system: builderPersona });

  async function runBuilderStaticLoop(worktree: string, slotId: number): Promise<boolean> {
    while (state.phase === "build" && state.status === "running") {
      const gates = await runStaticGates(worktree, slotId);
      if (gates.ok) {
        const postBuildHealth = await runHealthProbe(worktree, slotId);
        if (!postBuildHealth.ok) {
          state = transition(state, {
            type: "blocked",
            reason: `热重载后环境健康探针失败：\n${postBuildHealth.output}`,
          });
          return false;
        }
        state = transition(state, { type: "static_passed" });
        return true;
      }
      if (gates.redline) {
        state = transition(state, {
          type: "human_redline",
          reason: `静态底线触发人工红线：\n${gates.output}`,
        });
        return false;
      }
      state = transition(state, { type: "static_failed" });
      log(`静态底线第 ${state.staticRound}/${MAX_STATIC_ROUNDS} 轮未通过，原地回传 Builder（不计入 ${MAX_BLACKBOX_ROUNDS} 轮黑盒预算）`);
      if (state.status === "running") {
        await builder.ask(`静态底线失败，请原地最小修复后停止：\n${tailLines(gates.output, 60)}`);
      }
    }
    return false;
  }

  await builder.ask(
    formatAssignment({
      id: `BUILD-${planKey}-init`,
      role: "builder",
      responsibility: `在 ${slot.worktree_path} 中按 Issue envelope 与 docs_anchors 实现当前切片。`,
      inputs: [
        `${skillRoot}/references/blueprint/00-实现契约与阶段规范.md`,
        `${skillsRoot}/slice-implementation/SKILL.md`,
        `${skillsRoot}/git-branch-governance/SKILL.md`,
        `${skillsRoot}/issue-delivery-git-collaboration/SKILL.md`,
        envelopePath,
      ],
      outputs: [`${slot.worktree_path}/<write_paths 内业务代码>`],
      forbidden: ["严禁写 tests/、docs/ 或 write_paths 之外文件", "严禁放宽验收断言"],
      doneWhen: ["write_paths、迁移与静态底线门禁通过"],
    }),
  );
  await runBuilderStaticLoop(slot.worktree_path, slot.slot_id);
  report({ phase: "Phase 1", status: state.status === "running" ? "PASS" : state.status, planKey });

  // ===========================================================================
  // Phase 2 & Phase 3: 8 轮零文件交接负反馈与动态停滞/震荡根因调查
  // ===========================================================================
  let testerBaseRef = baseRef;
  if (state.status === "running") {
    testerBaseRef = await checkpointBuilderChanges(slot.worktree_path);
    phase("Phase 2: 局部黑盒验收与零文件直连");

    const testerPersona = await loadPersona("tester");
    const tester = agent(`Tester·${planKey}`, { system: testerPersona });

    let governancePassed = false;
    let lastGovernanceError = "";
    for (let round = 0; round < 2; round += 1) {
      await tester.ask(
        formatAssignment({
          id: `TEST-AUTHOR-${planKey}-${round + 1}`,
          role: "tester",
          responsibility: `按自描述目录树定位受影响能力文件并核对 tests/FLOWS.md，为当前 Issue 编写或追加正反向黑盒测试。只允许写 tests/。${lastGovernanceError ? `\n上一轮门禁错误：\n${lastGovernanceError}` : ""}`,
          inputs: [
            `${skillsRoot}/blackbox-test-governance/SKILL.md`,
            `${slot.worktree_path}/tests/FLOWS.md`,
            `${slot.worktree_path}/tests/TAGS.md`,
            envelopePath,
          ],
          outputs: [`${slot.worktree_path}/tests/<semantic-test-file>`],
          forbidden: ["严禁修改业务代码、migrations/ 或 docs/", "严禁删测、.skip、.only 或放宽断言"],
          doneWhen: ["六项测试治理门禁通过"],
        }),
      );

      const governance = await runTestGovernance(slot.worktree_path, testerBaseRef);
      if (governance.exitCode === 0) {
        governancePassed = true;
        break;
      }
      if (governance.redline) {
        state = transition(state, {
          type: "human_redline",
          reason: `测试治理人工红线：\n${governance.output}`,
        });
        break;
      }
      lastGovernanceError = governance.output;
    }

    if (!governancePassed && state.status === "running") {
      state = transition(state, {
        type: "blocked",
        reason: `测试治理门禁未通过：\n${lastGovernanceError}`,
      });
    }

    let lastFailureRelay: TestFailureRelay | null = null;
    let pendingInvestigation: InvestigationRelay | null = null;

    while (state.status === "running" && (state.phase === "test" || state.phase === "build" || state.phase === "investigate")) {
      if (state.phase === "test") {
        // L1 targeted retest if we are verifying a prior failure
        let l1FailedRelay: TestFailureRelay | null = null;
        if (lastFailureRelay && !state.authorizedTestFix) {
          const targeted = await tester.ask<TargetedRetestReply>(
            `[L1 定点复测] 请先仅复跑上一轮失败命令：${lastFailureRelay.repro_command}。\n` +
            `若通过返回 { "status": "PASS", "summary": "<text>" }；若仍失败直接内存返回 { "status": "FAIL", "summary": "<text>", "relay": TestFailureRelay }（附最后 40–60 行真实输出，无需写中间 JSON 文件）。`,
          );
          if (targeted.status === "FAIL") {
            l1FailedRelay = normalizeFailureRelay(
              targeted.relay ?? {
                ac_id: lastFailureRelay.ac_id,
                test_file: lastFailureRelay.test_file,
                test_name: lastFailureRelay.test_name,
                repro_command: lastFailureRelay.repro_command,
                expected: lastFailureRelay.expected,
                actual: targeted.summary,
              },
              state.blackboxRound + 1,
              targeted.summary,
            );
          }
        }

        if (!l1FailedRelay) {
          // L2 full impacted capability suite
          const acceptance = await runAcceptance(slot.worktree_path, slot.slot_id);
          if (acceptance.exitCode === 0) {
            // L3 exit governance & final static gate before publish
            const finalGov = await runTestGovernance(slot.worktree_path, testerBaseRef);
            if (finalGov.redline) {
              state = transition(state, {
                type: "human_redline",
                reason: `出口测试治理门禁触发人工红线：\n${finalGov.output}`,
              });
              break;
            }
            if (finalGov.exitCode !== 0) {
              state = transition(state, {
                type: "blocked",
                reason: `出口测试治理门禁未通过：\n${finalGov.output}`,
              });
              break;
            }
            state = transition(state, { type: "tests_passed" });
            trajectory.push({
              round: state.blackboxRound + 1,
              phase: "Phase 2",
              verdict: "PASS",
              summary: "L1/L2 局部黑盒与 L3 六项治理门禁全绿",
            });
            break;
          }

          // Fail-Fast: ask Tester for structured in-memory TestFailureRelay (zero intermediate JSON file)
          const rawRelay = await tester.ask<Partial<TestFailureRelay>>(
            `局部黑盒验收失败（第 ${state.blackboxRound + 1}/${MAX_BLACKBOX_ROUNDS} 轮）。请直接在内存中返回结构化 TestFailureRelay JSON` +
            `（包含 fingerprint、ac_id、test_file、test_name、repro_command、expected、actual、raw_output_tail、binary_artifacts、testability_request），无需写中间 JSON 文件。\n` +
            `真实输出尾部：\n${tailLines(acceptance.output, 60)}`,
          );
          l1FailedRelay = normalizeFailureRelay(rawRelay, state.blackboxRound + 1, acceptance.output);
        }

        lastFailureRelay = l1FailedRelay;
        const madeProgress =
          state.lastFailureFingerprint !== "" &&
          state.lastFailureFingerprint !== l1FailedRelay.fingerprint &&
          !state.seenFingerprints.includes(l1FailedRelay.fingerprint);

        state = transition(state, {
          type: "tests_failed",
          fingerprint: l1FailedRelay.fingerprint,
          madeProgress,
        });
        trajectory.push({
          round: state.blackboxRound,
          phase: "Phase 2",
          fingerprint: l1FailedRelay.fingerprint,
          summary: `${l1FailedRelay.ac_id} ${l1FailedRelay.test_name}: ${l1FailedRelay.actual}`,
        });

        if (state.status !== "running" || state.phase === "investigate") {
          continue;
        }

        // Direct in-memory relay to Builder with up to MAX_CLARIFY_TURNS inline clarifications
        state = transition(state, { type: "direct_repair_started" });
        let builderReply = await builder.ask<BuilderRepairReply>(
          `[内存直连修复 第 ${state.blackboxRound}/${MAX_BLACKBOX_ROUNDS} 轮] 请根据 Tester 回传的 TestFailureRelay 原地最小修复，严禁修改 tests/ 或放宽断言。\n` +
          `若需向 Tester 澄清复现细节、data-testid 或造数前提，返回 { "status": "need_clarification", "question": "<text>", "summary": "<text>" }（本轮最多 ${MAX_CLARIFY_TURNS} 次）。\n` +
          `TestFailureRelay：\n${JSON.stringify(l1FailedRelay, null, 2)}`,
        );

        let clarifyTurns = 0;
        while (
          builderReply.status === "need_clarification" &&
          builderReply.question &&
          clarifyTurns < MAX_CLARIFY_TURNS
        ) {
          clarifyTurns += 1;
          const testerAnswer = await tester.ask(
            `[内联澄清 ${clarifyTurns}/${MAX_CLARIFY_TURNS}] Builder 追问：${builderReply.question}\n` +
            `请仅就复现事实、data-testid 或 fixture 契约作答；严禁放宽任何业务断言。`,
          );
          builderReply = await builder.ask<BuilderRepairReply>(
            `Tester 澄清答复：${String(testerAnswer)}\n请继续完成最小修复并返回 { "status": "fixed" | "need_clarification" | "design_conflict", "summary": "<text>" }。`,
          );
        }

        if (builderReply.status === "design_conflict") {
          state = transition(state, { type: "design_conflict", reason: builderReply.summary });
          break;
        }

        await runBuilderStaticLoop(slot.worktree_path, slot.slot_id);
        if (state.status === "running") {
          testerBaseRef = await checkpointBuilderChanges(slot.worktree_path);
        }
        continue;
      }

      if (state.phase === "investigate") {
        // ===================================================================
        // Phase 3: 停滞/震荡触发全新只读根因调查
        // ===================================================================
        phase("Phase 3: 停滞/震荡触发只读根因调查");

        const preInvestigateHealth = await runHealthProbe(slot.worktree_path, slot.slot_id);
        if (!preInvestigateHealth.ok) {
          state = transition(state, {
            type: "blocked",
            reason: `进入根因调查前检测到热环境异常：\n${preInvestigateHealth.output}`,
          });
          break;
        }

        const before = await world.run("git", ["-C", slot.worktree_path, "status", "--porcelain"], {
          output: { tail: 16_384 },
        });
        const investigatorPersona = await loadPersona("investigator");
        const investigator = agent(`Investigator·${planKey}-r${state.investigationRound + 1}`, {
          system: investigatorPersona,
        });
        state = transition(state, { type: "investigation_started" });

        const invRelay = await investigator.ask<InvestigationRelay>(
          formatAssignment({
            id: `INVESTIGATE-${planKey}-r${state.investigationRound}`,
            role: "investigator",
            responsibility: `全新只读上下文，基于历史收敛轨迹、最新 TestFailureRelay、代码 diff 与 docs_anchors 三角比对，直接在内存中返回结构化 InvestigationRelay（verdict 为 code_defect / test_defect / design_conflict / environment_blocker）。仅在 design_conflict 时将 DCR 落盘至 ${dcrArtifactPath(artifactsDir)}。`,
            inputs: [
              `${skillsRoot}/readonly-root-cause-investigation/SKILL.md`,
              envelopePath,
              `历史轨迹：\n${renderTrajectoryLedger(trajectory)}`,
              `最新失败现场：\n${JSON.stringify(lastFailureRelay, null, 2)}`,
            ],
            outputs: [
              "内存返回 InvestigationRelay JSON（零中间 repair-contract.json 文件）",
              `仅 design_conflict 时输出 ${dcrArtifactPath(artifactsDir)}`,
            ],
            forbidden: ["业务代码、tests/、docs/ 零写入", "只允许在 design_conflict 时写 DCR 到 .artifacts/"],
            doneWhen: ["返回明确 verdict、root_cause_key、docs_anchor_refs、evidence_refs 与最小修复范围"],
          }),
        );

        const after = await world.run("git", ["-C", slot.worktree_path, "status", "--porcelain"], {
          output: { tail: 16_384 },
        });
        if (before.exitCode != 0 || after.exitCode != 0 || before.stdout !== after.stdout) {
          state = transition(state, {
            type: "blocked",
            reason: "Investigator 违反只读约束或 git status 校验失败",
          });
          break;
        }

        pendingInvestigation = invRelay;
        trajectory.push({
          round: state.blackboxRound,
          phase: `Phase 3 (r${state.investigationRound})`,
          verdict: invRelay.verdict,
          summary: `${invRelay.root_cause_key}: ${invRelay.root_cause}`,
        });

        if (invRelay.verdict === "design_conflict") {
          detectedDcrPath = invRelay.dcr_path || dcrArtifactPath(artifactsDir);
        }

        state = transition(state, {
          type: "investigation_verdict",
          verdict: invRelay.verdict,
          rootCauseKey: invRelay.root_cause_key || `root-${state.investigationRound}`,
          reason: invRelay.root_cause,
        });
        report({
          phase: "Phase 3",
          status: state.status,
          verdict: invRelay.verdict,
          investigationRound: state.investigationRound,
          planKey,
        });

        if (state.status !== "running") {
          break;
        }

        if (invRelay.verdict === "code_defect") {
          await builder.ask(
            `[Investigator 根因裁决 code_defect] 请严格按以下内存裁决做最小修复（同根因上限 ${MAX_POST_INVESTIGATOR_SAME_ROOT} 轮）：\n` +
            `${JSON.stringify(invRelay, null, 2)}`,
          );
          await runBuilderStaticLoop(slot.worktree_path, slot.slot_id);
          if (state.status === "running") {
            testerBaseRef = await checkpointBuilderChanges(slot.worktree_path);
          }
        } else if (invRelay.verdict === "test_defect") {
          await tester.ask(
            `[Investigator 授权 test_defect] 只读调查确认当前测试断言与 docs_anchors 存在偏差。现正式授权按以下裁决修正对应测试断言；若改动存量测试，必须同步更新 ${artifactsDir}/test-diff-justification.md：\n` +
            `${JSON.stringify(invRelay, null, 2)}`,
          );
          const postFixGov = await runTestGovernance(slot.worktree_path, testerBaseRef);
          if (postFixGov.redline) {
            state = transition(state, {
              type: "human_redline",
              reason: `test_defect 修正后触发测试治理人工红线：\n${postFixGov.output}`,
            });
            break;
          }
          if (postFixGov.exitCode !== 0) {
            state = transition(state, {
              type: "blocked",
              reason: `test_defect 修正后测试治理门禁未通过：\n${postFixGov.output}`,
            });
            break;
          }
        }
        continue;
      }

      if (state.phase === "build") {
        await runBuilderStaticLoop(slot.worktree_path, slot.slot_id);
        if (state.status === "running") {
          testerBaseRef = await checkpointBuilderChanges(slot.worktree_path);
        }
      }
    }

    report({
      phase: "Phase 2",
      status: state.status,
      nextPhase: state.phase,
      blackboxRounds: state.blackboxRound,
      investigationRounds: state.investigationRound,
      lastInvestigation: pendingInvestigation?.verdict ?? "none",
      planKey,
    });
  }

  if (state.phase === "publish" && state.status === "running") {
    // =======================================================================
    // Phase 4: 推送单一 PR 并释放本地槽位
    // =======================================================================
    phase("Phase 4: 推送单一 PR 并释放本地槽位");

    await finalizeWorktree(slot.worktree_path);
    const publishArgs = scriptArgs(skillRoot, "publish_pr.py", [
      "--project-root", slot.worktree_path,
      "--issue-envelope", envelopePath,
      "--branch", branch,
      "--base-ref", baseRef,
      "--platform", platform,
      "--plan-key", planKey,
      "--artifacts-dir", artifactsRoot,
      "--json",
    ]);
    if (smokeMode) publishArgs.push("--smoke");
    const published = await world.run("python3", publishArgs, { output: { tail: 16_384 } });
    if (published.exitCode === 2 && published.stdout.trim().startsWith("{")) {
      throw new HumanRedlineError(`PR/MR 交付人工红线：\n${published.stdout}\n${published.stderr}`);
    }
    if (published.exitCode != 0) {
      throw new Error(`PR 推送或创建失败：\n${published.stdout}\n${published.stderr}`);
    }
    const pr = parseJson<PublishReceipt>(published.stdout);
    state = transition(state, { type: "pr_opened" });
    report({ phase: "Phase 4", status: "PASS", planKey, prUrl: pr.pr_url, smokeMode });
    outcome = {
      status: "pr_opened",
      plan_key: planKey,
      issue_ref: loaded.issue_ref,
      claim_ref: loaded.claim_ref,
      branch,
      slot_id: slot.slot_id,
      artifacts_dir: artifactsDir,
      pr_url: pr.pr_url,
      blackbox_rounds: state.blackboxRound,
      investigation_rounds: state.investigationRound,
      cleanup: undefined,
      verification: verification(smokeMode ? "mock_fake" : "command_adapter"),
    };
  } else {
    preserveWorktree =
      state.status === "wait_human" || state.status === "blocked" || state.status === "blocked::design";
    outcome = {
      status:
        state.status === "wait_human"
          ? "wait_human"
          : state.status === "blocked::design"
            ? "blocked::design"
            : "blocked",
      plan_key: planKey,
      issue_ref: loaded.issue_ref,
      claim_ref: loaded.claim_ref,
      branch,
      slot_id: slot?.slot_id ?? null,
      artifacts_dir: artifactsDir,
      dcr_path: detectedDcrPath || undefined,
      reason: state.reason,
      blackbox_rounds: state.blackboxRound,
      investigation_rounds: state.investigationRound,
      cleanup: undefined,
      verification: verification(smokeMode ? "mock_fake" : "command_adapter"),
    };
  }
} catch (error) {
  preserveWorktree = true;
  const message = error instanceof Error ? error.message : String(error);
  outcome = {
    status: error instanceof HumanRedlineError ? "wait_human" : "blocked",
    plan_key: planKey,
    issue_ref: loaded.issue_ref,
    claim_ref: loaded.claim_ref,
    branch,
    slot_id: slot?.slot_id ?? null,
    artifacts_dir: artifactsDir,
    reason: message,
    blackbox_rounds: state.blackboxRound,
    investigation_rounds: state.investigationRound,
    cleanup: undefined,
    verification: verification(smokeMode ? "mock_fake" : "command_adapter"),
  };
} finally {
  if (slotAllocated) {
    const releaseArgs = scriptArgs(skillRoot, "slot_manager.py", [
      "release",
      "--project-root", projectRoot,
      "--plan-key", planKey,
      "--config", `${projectRoot}/.issue-delivery.json`,
      "--artifacts-dir", artifactsRoot,
      "--receipt-status", outcome.status,
      "--json",
    ]);
    if (preserveWorktree) releaseArgs.push("--preserve-worktree");
    const released = await world.run("python3", releaseArgs, { output: { tail: 16_384 } });
    if (released.exitCode != 0) {
      throw new Error(`槽位释放失败：\n${released.stdout}\n${released.stderr}`);
    }
    const releaseReceipt = parseJson<ReleaseReceipt>(released.stdout);
    outcome.cleanup = releaseReceipt.cleanup;
    state = transition(state, { type: "slot_released" });
  }
}

report(outcome);
const summary = [
  `# WF-E1 交付结果：${planKey}`,
  "",
  `- 状态：\`${outcome.status}\``,
  `- Issue：${outcome.issue_ref}`,
  `- Claim：${outcome.claim_ref}`,
  `- 分支：\`${outcome.branch}\``,
  `- Slot：${outcome.slot_id ?? "not_allocated"}`,
  `- 黑盒负反馈轮次：${outcome.blackbox_rounds} / ${MAX_BLACKBOX_ROUNDS}`,
  `- 根因调查次数：${outcome.investigation_rounds}`,
  `- PR/MR：${outcome.pr_url ?? "not_created"}`,
  `- DCR：${outcome.dcr_path ?? "none"}`,
  `- 原因：${outcome.reason ?? "无"}`,
  `- Cleanup：${JSON.stringify(outcome.cleanup ?? {})}`,
  "",
  "## 收敛轨迹（Trajectory Ledger）",
  "",
  renderTrajectoryLedger(trajectory),
  "",
  "## 验证边界",
  "",
  ...outcome.verification.verified.map((item) => `- verified: ${item}`),
  ...outcome.verification.notCovered.map((item) => `- notCovered: ${item}`),
].join("\n");
await artifact.markdown("delivery-summary", summary, {
  title: `WF-E1 交付结果 (${planKey})`,
  description: "单 Issue 切片交付状态、收敛轨迹、清理结果与验证边界",
  primary: true,
});

return outcome;
