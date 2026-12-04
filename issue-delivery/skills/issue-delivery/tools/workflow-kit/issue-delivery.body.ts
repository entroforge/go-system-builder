/* zcode-workflow
description: WF-E1 单 Issue 切片交付：校验外部领取凭据、启动隔离热环境、Builder 实现、Tester 局部黑盒验收、2 轮熔断调查、推送唯一 PR 并释放槽位。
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

interface ArtifactReceipt {
  status: string;
  fingerprint?: string;
  exitCode?: number;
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

interface TesterVerdict {
  status: "PASS" | "FAIL";
  summary: string;
}

interface InvestigationVerdict {
  verdict: "repair" | "design_conflict" | "blocked";
  summary: string;
  repair_contract_path?: string;
  dcr_path?: string;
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
const branch = deliveryBranch(planKey);

async function loadPersona(role: string): Promise<string> {
  const [raw, rules] = await Promise.all([
    files.read(`${skillRoot}/references/personas/${role}.md`),
    files.read(`${skillRoot}/references/agents-md.md`),
  ]);
  const expand = (text: string) => text
    .replaceAll("${ZCODE_SKILL_DIR}", skillRoot)
    .replaceAll("${ZCODE_SKILLS_ROOT}", skillsRoot);
  return `${expand(stripFrontmatter(rules))}\n\n${expand(stripFrontmatter(raw))}`;
}

async function runStaticGates(worktree: string, slotId: number): Promise<{ ok: boolean; output: string; redline: boolean }> {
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
  if (scope.exitCode != 0) return { ok: false, output: `${scope.stdout}\n${scope.stderr}`.trim(), redline: scope.exitCode == 2 && scope.stdout.trim().startsWith("{") };

  const migrations = await world.run(
    "python3",
    scriptArgs(skillRoot, "validate_migrations.py", [
      "--project-root", worktree,
      "--base-ref", baseRef,
      "--json",
    ]),
    { output: { tail: 16_384 } },
  );
  if (migrations.exitCode != 0) return { ok: false, output: `${migrations.stdout}\n${migrations.stderr}`.trim(), redline: migrations.exitCode == 2 && migrations.stdout.trim().startsWith("{") };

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

async function runAcceptance(worktree: string, slotId: number): Promise<{ exitCode: number; output: string }> {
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

async function validateArtifact(kind: string, path: string): Promise<ArtifactReceipt> {
  const result = await world.run(
    "python3",
    scriptArgs(skillRoot, "validate_artifacts.py", [
      "--project-root", projectRoot,
      "--kind", kind,
      "--path", path,
      "--plan-key", planKey,
      "--json",
    ]),
    { output: { tail: 16_384 } },
  );
  if (result.exitCode == 2 && result.stdout.trim().startsWith("{")) {
    return { status: "human_redline", exitCode: 2 };
  }
  if (result.exitCode != 0) {
    throw new Error(`${kind} 工件校验失败：\n${result.stdout}\n${result.stderr}`);
  }
  return { ...parseJson<ArtifactReceipt>(result.stdout), exitCode: 0 };
}

function verification(mode: "mock_fake" | "command_adapter"): WorkflowOutcome["verification"] {
  return {
    mode,
    verified: mode === "mock_fake"
      ? ["mock runtime 编排", "fake gh/glab 幂等", "状态机与门禁", "槽位释放"]
      : ["command adapter 命令链", "静态底线与局部验收", "槽位释放"],
    notCovered: mode === "mock_fake"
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

  const health = await world.run(
    "python3",
    scriptArgs(skillRoot, "run_checks.py", [
      "--project-root", slot.worktree_path,
      "--config", `${projectRoot}/.issue-delivery.json`,
      "--issue-envelope", envelopePath,
      "--mode", "health",
      "--plan-key", planKey,
      "--slot-id", String(slot.slot_id),
      "--json",
    ]),
    { output: { tail: 16_384 } },
  );
  if (health.exitCode != 0) {
    throw new Error(`热环境健康探针失败：\n${health.stdout}\n${health.stderr}`);
  }

  state = transition(state, { type: "preflight_passed" });
  report({ phase: "Phase 0", status: "PASS", planKey, slotId: slot.slot_id, branch });

  // ===========================================================================
  // Phase 1: 切片实现与静态底线
  // ===========================================================================
  phase("Phase 1: 切片实现与静态底线");

  const builderPersona = await loadPersona("builder");
  const builder = agent(`Builder·${planKey}`, { system: builderPersona });

  while (state.phase === "build" && state.status === "running") {
    await builder.ask(
      formatAssignment({
        id: `BUILD-${planKey}-s${state.staticRound + 1}`,
        role: "builder",
        responsibility: `在 ${slot.worktree_path} 中按 Issue envelope 与 docs_anchors 实现当前切片。若处于修复轮，只根据 Evidence Pack 或 Repair Contract 做最小修复。`,
        inputs: [
          `${skillRoot}/references/blueprint/00-实现契约与阶段规范.md`,
          `${skillsRoot}/slice-implementation/SKILL.md`,
          envelopePath,
        ],
        outputs: [`${slot.worktree_path}/<write_paths 内业务代码>`],
        forbidden: ["严禁写 tests/、docs/ 或 write_paths 之外文件", "严禁放宽验收断言"],
        doneWhen: ["write_paths、迁移与静态底线门禁通过"],
      }),
    );

    const gates = await runStaticGates(slot.worktree_path, slot.slot_id);
    if (gates.ok) {
      state = transition(state, { type: "static_passed" });
      break;
    }

    if (gates.redline) {
      state = transition(state, { type: "human_redline", reason: `静态底线触发人工红线：\n${gates.output}` });
      break;
    }

    state = transition(state, { type: "static_failed" });
    log(`静态底线第 ${state.staticRound} 轮未通过，回传 Builder 修复`);
    if (state.status === "running") {
      await builder.ask(`静态底线失败，请修复后停止：\n${gates.output}`);
    }
  }

  report({ phase: "Phase 1", status: state.status === "running" ? "PASS" : state.status, planKey });
  let testerBaseRef = baseRef;
  if (state.status === "running") {
    testerBaseRef = await checkpointBuilderChanges(slot.worktree_path);
    // =======================================================================
    // Phase 2: 局部黑盒验收与跨会话直连
    // =======================================================================
    phase("Phase 2: 局部黑盒验收与跨会话直连");

    const testerPersona = await loadPersona("tester");
    const tester = agent(`Tester·${planKey}`, { system: testerPersona });

    let governancePassed = false;
    let lastGovernanceError = "";
    for (let round = 0; round < 2; round += 1) {
      await tester.ask(
        formatAssignment({
          id: `TEST-AUTHOR-${planKey}-${round + 1}`,
          role: "tester",
          responsibility: `先查 tests/FLOWS.md，再为当前 Issue 编写或追加局部黑盒测试。只允许写 tests/ 与 .artifacts/。${lastGovernanceError ? `\n上一轮门禁错误：\n${lastGovernanceError}` : ""}`,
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

      const governance = await world.run(
        "python3",
        [
          validateTestSuiteScript,
          "--project-root", slot.worktree_path,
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
      if (governance.exitCode === 0) {
        governancePassed = true;
        break;
      }
      if (governance.exitCode === 2 && governance.stdout.trim().startsWith("{")) {
        state = transition(state, { type: "human_redline", reason: `测试治理人工红线：\n${governance.stdout}\n${governance.stderr}` });
        break;
      }
      lastGovernanceError = `${governance.stdout}\n${governance.stderr}`.trim();
    }

    if (governancePassed) {
      const acceptance = await runAcceptance(slot.worktree_path, slot.slot_id);
      if (acceptance.exitCode === 0) {
        state = transition(state, { type: "tests_passed" });
      } else {
        while (state.phase === "test" && state.status === "running") {
          const round = state.directRound + 1;
          const evidencePath = `${artifactsDir}/r${round}/evidence-pack.json`;
          await tester.ask(
            `局部黑盒失败，请 Fail-Fast 打包 Evidence Pack 到 ${evidencePath}。\n` +
            `必须包含 plan_key、round=${round}、ac_id、test_file、test_name、repro_command、expected、actual、artifacts。\n` +
            `失败输出：\n${acceptance.output}`,
          );
          const evidenceReceipt = await validateArtifact("evidence", evidencePath);
          if (evidenceReceipt.status === "human_redline") {
            state = transition(state, { type: "human_redline", reason: `Evidence Pack 人工红线：\n${acceptance.output}` });
            break;
          }
          const fingerprint = evidenceReceipt.fingerprint;
          if (!fingerprint) throw new Error("Evidence Pack 校验回执缺少 fingerprint");

          state = transition(state, { type: "tests_failed", fingerprint });
          if (state.phase === "investigate") break;

          state = transition(state, { type: "direct_repair_started" });
          await builder.ask(
            `请根据 Evidence Pack 做最小修复，不修改 tests/ 或放宽断言。证据路径：${evidencePath}\n` +
            `失败现场：\n${acceptance.output}`,
          );
          const repairGates = await runStaticGates(slot.worktree_path, slot.slot_id);
          if (repairGates.redline) {
            state = transition(state, { type: "human_redline", reason: `直连修复触发人工红线：\n${repairGates.output}` });
            break;
          }
          if (!repairGates.ok) {
            state = transition(state, { type: "blocked", reason: `直连修复静态底线失败：\n${repairGates.output}` });
            break;
          }
          state = transition(state, { type: "static_passed" });
          const retest = await runAcceptance(slot.worktree_path, slot.slot_id);
          if (retest.exitCode === 0) {
            state = transition(state, { type: "tests_passed" });
            break;
          }
          acceptance.output = retest.output;
        }
      }
    } else if (state.status === "running") {
      state = transition(state, { type: "blocked", reason: `测试治理门禁未通过：\n${lastGovernanceError}` });
    }
    report({ phase: "Phase 2", status: state.status, nextPhase: state.phase, planKey });
  }

  if (state.phase === "investigate" && state.status === "running") {
    // =======================================================================
    // Phase 3: 2 轮熔断只读根因调查
    // =======================================================================
    phase("Phase 3: 2 轮熔断只读根因调查");

    const before = await world.run("git", ["-C", slot.worktree_path, "status", "--porcelain"], {
      output: { tail: 16_384 },
    });
    const investigatorPersona = await loadPersona("investigator");
    const investigator = agent(`Investigator·${planKey}`, { system: investigatorPersona });
    const verdict = await investigator.ask<InvestigationVerdict>(
      formatAssignment({
        id: `INVESTIGATE-${planKey}-r${state.investigationRound + 1}`,
        role: "investigator",
        responsibility: `全新只读上下文，三角比对 Evidence Pack、代码 diff 与 docs_anchors，定位根因或确认设计矛盾。Repair Contract 只能写 ${artifactsDir}/investigation/repair-contract.json；DCR 只能写 ${dcrArtifactPath(artifactsDir)}。`,
        inputs: [
          `${skillsRoot}/readonly-root-cause-investigation/SKILL.md`,
          `${skillRoot}/schemas/repair-contract.schema.json`,
          envelopePath,
          `${artifactsDir}/r1/evidence-pack.json`,
          `${artifactsDir}/r2/evidence-pack.json`,
        ],
        outputs: [`${artifactsDir}/investigation/repair-contract.json`, dcrArtifactPath(artifactsDir)],
        forbidden: ["业务代码、tests/、docs/ 零写入", "只允许写 .artifacts/ 或仓库外 artifact"],
        doneWhen: ["返回 repair、design_conflict 或 blocked，并给出精确路径"],
      }),
    );
    const after = await world.run("git", ["-C", slot.worktree_path, "status", "--porcelain"], {
      output: { tail: 16_384 },
    });
    if (before.exitCode != 0 || after.exitCode != 0 || before.stdout !== after.stdout) {
      state = transition(state, { type: "blocked", reason: "Investigator 违反只读约束或 git status 校验失败" });
    } else {
      state = transition(state, { type: "investigation_started" });
      if (verdict.verdict === "design_conflict") {
        detectedDcrPath = verdict.dcr_path || dcrArtifactPath(artifactsDir);
        state = transition(state, { type: "design_conflict", reason: verdict.summary });
      } else if (verdict.verdict === "blocked" || !verdict.repair_contract_path) {
        state = transition(state, { type: "blocked", reason: verdict.summary });
      } else {
        const repairReceipt = await validateArtifact("repair", verdict.repair_contract_path);
        if (repairReceipt.status === "human_redline") {
          state = transition(state, { type: "human_redline", reason: `Repair Contract 人工红线：\n${verdict.summary}` });
        } else {
          state = transition(state, { type: "repair_contract_received" });
          const repairTester = agent(`Tester·${planKey}·repair`, { system: await loadPersona("tester") });
        while (state.phase === "build" && state.status === "running") {
          await builder.ask(
            `按 Repair Contract 做最小修复：${verdict.repair_contract_path}\n${verdict.summary}`,
          );
          const repairGates = await runStaticGates(slot.worktree_path, slot.slot_id);
          if (repairGates.redline) {
            state = transition(state, { type: "human_redline", reason: `Repair Contract 修复触发人工红线：\n${repairGates.output}` });
            break;
          }
          if (!repairGates.ok) {
            state = transition(state, { type: "static_failed" });
            if (state.status === "running") {
              await builder.ask(`Repair Contract 修复后静态底线失败：\n${repairGates.output}`);
            }
            continue;
          }
          state = transition(state, { type: "static_passed" });
          const retest = await runAcceptance(slot.worktree_path, slot.slot_id);
          if (retest.exitCode === 0) {
            state = transition(state, { type: "tests_passed" });
            break;
          }

          const round = state.repairRound + 1;
          const evidencePath = `${artifactsDir}/investigation/r${round}/evidence-pack.json`;
          await repairTester.ask(`Repair Contract 复验仍失败，请写 Evidence Pack 到 ${evidencePath}。\n${retest.output}`);
          const evidenceReceipt = await validateArtifact("evidence", evidencePath);
          if (evidenceReceipt.status === "human_redline") {
            state = transition(state, { type: "human_redline", reason: `Evidence Pack 人工红线：\n${retest.output}` });
            break;
          }
          const fingerprint = evidenceReceipt.fingerprint;
          if (!fingerprint) throw new Error("Evidence Pack 校验回执缺少 fingerprint");
          state = transition(state, { type: "tests_failed", fingerprint });
        }
      }
    }
    report({ phase: "Phase 3", status: state.status, verdict: verdict.verdict, planKey });
    }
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
      cleanup: undefined,
      verification: verification(smokeMode ? "mock_fake" : "command_adapter"),
    };
  } else {
    preserveWorktree = state.status === "wait_human" || state.status === "blocked" || state.status === "blocked::design";
    outcome = {
      status: state.status === "wait_human" ? "wait_human" : (state.status === "blocked::design" ? "blocked::design" : "blocked"),
      plan_key: planKey,
      issue_ref: loaded.issue_ref,
      claim_ref: loaded.claim_ref,
      branch,
      slot_id: slot?.slot_id ?? null,
      artifacts_dir: artifactsDir,
      dcr_path: detectedDcrPath || undefined,
      reason: state.reason,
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
  `- PR/MR：${outcome.pr_url ?? "not_created"}`,
  `- DCR：${outcome.dcr_path ?? "none"}`,
  `- 原因：${outcome.reason ?? "无"}`,
  `- Cleanup：${JSON.stringify(outcome.cleanup ?? {})}`,
  "",
  "## 验证边界",
  "",
  ...outcome.verification.verified.map((item) => `- verified: ${item}`),
  ...outcome.verification.notCovered.map((item) => `- notCovered: ${item}`),
].join("\n");
await artifact.markdown("delivery-summary", summary, {
  title: `WF-E1 交付结果 (${planKey})`,
  description: "单 Issue 切片交付状态、清理结果与验证边界",
  primary: true,
});

return outcome;
