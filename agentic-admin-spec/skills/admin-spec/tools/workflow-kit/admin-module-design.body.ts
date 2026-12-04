/* zcode-workflow
description: 后台模块全自动端到端设计工作流（Change Class 分级、三线并发推导、16 条交叉审查、两阶段 Readiness 签发与六态原型）
whenToUse: 收到后台系统模块整体设计或局部修正任务时运行。Class A 走轻量 Change Brief；Class B/C 走全自动 00 定界 → 01A ORCA → 01B/01C 并发 → S4 TASK DAG 融合 → 16 条交叉审查（含 Confirmer 与 Fresh Final Reviewer）→ 两阶段 Readiness 签发与可选六态原型，全程无人工阻断卡点。
args:
  moduleId:
    type: string
    description: 模块标识，如 "03A-L1a-catalog"，产物写入 modules/<moduleId>/
    required: true
  stage:
    type: string
    description: 演进阶段，可选 "L1-a"、"L1-b"、"L2" 或 "L3"
    default: L1-a
  changeClass:
    type: string
    description: 变更分级：A（局部修正走 Change Brief）、B（单模块受限功能）、C（基线变更）
    default: B
  requirement:
    type: string
    description: 原始业务需求文本或需求文档路径
    required: true
  programBaselineVersion:
    type: string
    description: 上游 Program Manifest 基线版本（留空则跳过基线漂移比对）
    default: ""
  dcrPath:
    type: string
    description: 可选：触发本次重开的 target=module DCR 文件路径
    default: ""
  buildPrototype:
    type: boolean
    description: Readiness 签发通过后是否继续生成六态可交互原型（仅 Class B/C）
    default: true
  maxReworkRounds:
    type: string
    description: 16 条交叉审查的最大定向返工轮数（整数字符串）
    default: "2"
  skillRoot:
    type: string
    description: admin-spec skill 安装目录（工作区相对路径）
    default: .agents/skills/admin-spec
*/

// === BODY START ===

interface ScopeSummary {
  /** 模块目录路径，如 modules/03A-L1a-catalog */
  moduleDir: string;
  /** 锁定的单向闭包内核实体名 */
  coreKernelEntity: string;
}

interface DcrSummary {
  /** DCR 目标类型 */
  target: "module" | "program";
  /** 受影响阶段，如 01B-flow / 01C-ux / SPEC */
  impactScope: string;
}

interface AuditVerdict {
  /** 整体结论：PASS 或 FAIL */
  overallStatus: "PASS" | "FAIL";
  /** 通过项数量（不含 N/A） */
  passedCount: number;
  /** 附结构化 naChecklist 证据的合规 N/A 项数量（passedCount + naCount = 16 时方可 PASS） */
  naCount?: number;
  /** 若为 FAIL，需定向返工的目标与说明 */
  reworkTargets: ReworkTarget[];
}

interface ConfirmerResult {
  /** 逐条阻塞 Finding 的独立复现结论 */
  confirmations: ConfirmedFinding[];
}

interface FinalReviewResult {
  /** 终审结论：PASS 或 FAIL */
  status: "PASS" | "FAIL";
  /** 终审发现或背书说明 */
  summary: string;
}

interface ReadinessVerdict {
  /** 独立 Readiness Verifier 签发状态 */
  status: "ready" | "not_ready" | "blocked" | "stale";
  /** 若未通过，列出阻塞原因 */
  blockers: string[];
}

interface PrototypeOutput {
  /** 可点击预览的原型入口文件 */
  entryFile: string;
  /** 边界种子数据路径 */
  seedDataFile: string;
}

interface JtbdBlindTestVerdict {
  /** 零上下文盲测整体结论 */
  overallStatus: "PASS" | "FAIL";
  /** 若为 FAIL，给出可执行修复说明 */
  reworkInstructions?: string;
}

const moduleId = String(args.moduleId ?? "03A-L1a-catalog");
const stage = String(args.stage ?? "L1-a");
const changeClass = String(args.changeClass ?? "B").toUpperCase();
const requirement = String(args.requirement ?? "");
const programBaselineVersion = String(args.programBaselineVersion ?? "").trim();
const dcrPath = String(args.dcrPath ?? "").trim();
const buildPrototype = args.buildPrototype !== false;
const maxReworkRounds = Number(args.maxReworkRounds ?? 2);
const skillRoot = String(args.skillRoot ?? ".agents/skills/admin-spec").replace(/\/+$/, "");
const moduleDir = `modules/${moduleId}`;
const gateScript = `${skillRoot}/scripts/validate_gates.py`;

function skillPath(relativePath: string): string {
  return `${skillRoot}/${relativePath}`;
}

function gateArgs(
  gate: string,
  extra?: Parameters<typeof buildGateArgs>[3],
): string[] {
  return buildGateArgs(gate, moduleDir, gateScript, extra);
}

async function registerAsset(summary: string): Promise<void> {
  const registered = await world.run("python3", [
    skillPath("scripts/asset_board.py"),
    "register",
    "--project-root",
    ".",
    "--asset",
    moduleId,
    "--summary",
    summary,
    "--path",
    `${moduleDir}/`,
  ]);
  if (registered.exitCode !== 0) {
    throw new Error(`登记资产失败：\n${registered.stdout}\n${registered.stderr}`);
  }
}

async function loadPersona(role: string): Promise<string> {
  const [raw, rules] = await Promise.all([
    files.read(skillPath(`references/personas/${role}.md`)),
    files.read(skillPath("references/agents-md.md")),
  ]);
  const expand = (text: string) => text.replaceAll("${ZCODE_SKILL_DIR}", skillRoot);
  return `${expand(stripFrontmatter(rules))}\n\n${expand(stripFrontmatter(raw))}`;
}

async function runGateWithRepair(
  gate: string,
  worker: Agent,
  targetFile: string,
): Promise<string> {
  for (let round = 0; round <= 2; round++) {
    const res = await world.run("python3", gateArgs(gate));
    if (res.exitCode === 0) return res.stdout.trim();
    log(`Gate ${gate} 第 ${round + 1} 次未通过，回传修复`);
    if (round === 2) {
      throw new Error(`Gate ${gate} 连续 3 次失败已熔断：\n${res.stdout}\n${res.stderr}`);
    }
    await worker.ask(
      `确定性门禁 Gate ${gate} 未通过，请修复 ${targetFile} 并重新自检：\n${res.stdout}\n${res.stderr}`,
    );
  }
  return "";
}

async function publishWithRepair(
  publish: () => Promise<unknown>,
  worker: Agent,
  targetPath: string,
  label: string,
): Promise<void> {
  try {
    await publish();
  } catch (error) {
    log(`${label} 发布失败，回交产出者修复后重发：${String(error)}`);
    await worker.ask(
      `产物发布失败，请确保 ${targetPath} 存在、非空且路径正确，然后重新自检。原始错误：${String(error)}`,
    );
    await publish();
  }
}

function summarizeDcr(raw: string): DcrSummary {
  const parsed = JSON.parse(raw) as { target?: unknown; impact_scope?: unknown };
  return {
    target: parsed.target === "program" ? "program" : "module",
    impactScope: typeof parsed.impact_scope === "string" ? parsed.impact_scope : "all",
  };
}

function shouldRunStageForDcr(dcr: DcrSummary | null, stage: "0" | "1A" | "1B" | "1C" | "SPEC"): boolean {
  if (!dcr || dcr.target === "program") return true;
  const scope = dcr.impactScope.toLowerCase();
  if (scope === "all" || scope === "00-scope" || scope === "scope") return true;
  if (stage === "0") return false;
  if (scope === "spec") return stage === "SPEC";
  if (scope.includes("01a")) return stage === "1A" || stage === "1B" || stage === "1C";
  if (scope.includes("01b")) return stage === "1B";
  if (scope.includes("01c")) return stage === "1C";
  return true;
}

async function loadScopeState(): Promise<{ summary: ScopeSummary; routing: RoutingSummary }> {
  const raw = await files.read(`${moduleDir}/00-scope.json`);
  const scope = JSON.parse(raw) as {
    entitiesDependencyGraph?: Array<{ entity?: string; isCoreKernel?: boolean; closureLevel?: number }>;
  };
  const core = (scope.entitiesDependencyGraph ?? []).find(
    (entity) => entity.isCoreKernel === true || entity.closureLevel === 1,
  );
  return {
    summary: { moduleDir, coreKernelEntity: core?.entity ?? "" },
    routing: deriveRouting(scope),
  };
}

// ===========================================================================
// 分支 1：Class A 局部修正快速通道（Change Brief → 独立确认 → Readiness）
// ===========================================================================
if (changeClass === "A") {
  phase("Class A: 起草 Change Brief 与独立分级确认");

  const briefAuthorPersona = await loadPersona("change-brief-author");
  const briefAuthor = agent(`变更简报·${moduleId}`, { system: briefAuthorPersona });
  await briefAuthor.ask(
    formatAssignment({
      id: `CB-AUTHOR-${moduleId}`,
      role: "change-brief-author",
      responsibility: `为 Class A 局部修正需求起草 ${moduleDir}/change-brief.json（严格符合 ${skillPath("schemas/change-brief.schema.json")}）。若评估发现实际涉及契约、DDL、权限或状态机变更，在 risks 中标明需升级为 Class B/C 并置 status="draft" 触发门禁拦截。`,
      inputs: [skillPath("schemas/change-brief.schema.json"), `原始需求：${requirement}`],
      outputs: [`${moduleDir}/change-brief.json`],
      forbidden: ["严禁直接修改业务实现代码", "严禁将 Class B/C 基线变更伪装为 Class A"],
      doneWhen: ["change-brief.json 包含明确的 write_paths、verification 与 rollback"],
    }),
  );

  const briefReviewerPersona = await loadPersona("change-brief-reviewer");
  const classReviewer = agent(`分级确认·${moduleId}`, { system: briefReviewerPersona });
  await classReviewer.ask(
    formatAssignment({
      id: `CB-REVIEW-${moduleId}`,
      role: "change-brief-reviewer",
      responsibility: `独立审查 ${moduleDir}/change-brief.json 是否确属 Class A（未改动契约与基线），将 classification_review.status 置为 confirmed 或 rejected 并填写 reviewer_assignment="分级确认·${moduleId}"。`,
      inputs: [`${moduleDir}/change-brief.json`, skillPath("schemas/change-brief.schema.json")],
      outputs: [`${moduleDir}/change-brief.json`],
      forbidden: ["严禁修改需求目标以外的内容；若分级错误必须标记 rejected"],
      doneWhen: ["classification_review 已完成独立背书"],
    }),
  );

  await registerAsset(`Class A change brief for ${moduleId}`);

  phase("Class A: 两阶段 Readiness 签发");
  const stage1 = await world.run(
    "python3",
    gateArgs("readiness", {
      changeClass: "A",
      programBaselineVersion: programBaselineVersion || undefined,
      outPath: `${moduleDir}/readiness-stage1.json`,
    }),
  );
  if (stage1.exitCode !== 0) {
    log(`Class A Readiness 阶段一未就绪，转独立 Verifier 出具拒绝结论：\n${stage1.stdout}\n${stage1.stderr}`);
  }

  const readinessPersona = await loadPersona("readiness-verifier");
  const readinessVerifier = agent(`准入签发·${moduleId}`, { system: readinessPersona });
  const verdict = await readinessVerifier.ask<ReadinessVerdict>(
    formatAssignment({
      id: `READINESS-${moduleId}`,
      role: "readiness-verifier",
      responsibility: `核对 ${moduleDir}/readiness-stage1.json 与 ${moduleDir}/change-brief.json，签发 ${moduleDir}/readiness-decision.json（verifier_assignment="准入签发·${moduleId}"）。`,
      inputs: [
        `${moduleDir}/readiness-stage1.json`,
        `${moduleDir}/change-brief.json`,
        skillPath("schemas/readiness-decision.schema.json"),
      ],
      outputs: [`${moduleDir}/readiness-decision.json`],
      forbidden: ["严禁修改 change-brief.json"],
      doneWhen: ["readiness-decision.json 符合 schema 且返回结构化结论"],
    }),
  );

  const isClassA = changeClass === "A";
  await publishWithRepair(
    () => artifact.file("change-brief", `${moduleDir}/change-brief.json`, {
      title: `Class A Change Brief (${moduleId})`,
    }),
    briefAuthor,
    `${moduleDir}/change-brief.json`,
    "Change Brief",
  );
  await publishWithRepair(
    () => artifact.file("readiness", `${moduleDir}/readiness-decision.json`, {
      title: `Readiness Decision (${moduleId})`,
      primary: isClassA,
    }),
    readinessVerifier,
    `${moduleDir}/readiness-decision.json`,
    "Readiness Decision",
  );
  report({ stage: "Class A Readiness", status: verdict.status, blockers: verdict.blockers });

  return {
    moduleId,
    changeClass: "A",
    readinessStatus: verdict.status,
    blockers: verdict.blockers,
  };
}

// ===========================================================================
// 分支 2：Class B / C 完整后台设计流水线（S1 ~ S5 + 可选 Prototype）
// ===========================================================================
let dcrSummary: DcrSummary | null = null;
if (dcrPath) {
  const rawDcr = await files.read(dcrPath);
  dcrSummary = summarizeDcr(rawDcr);
  const expectedTarget = changeClass === "C" ? "program" : "module";
  const dcrGate = await world.run(
    "python3",
    gateArgs("dcr", {
      dcrFile: dcrPath,
      expectedTarget,
      expectedModuleId: moduleId,
    }),
  );
  if (dcrGate.exitCode !== 0) {
    throw new Error(`DCR 门禁未通过：\n${dcrGate.stdout}\n${dcrGate.stderr}`);
  }
} else if (changeClass === "C") {
  throw new Error("Class C 基线变更必须提供 target=program 的 dcrPath；缺少 DCR 时禁止静默按 Class B 处理。");
}

let scopeSummary: ScopeSummary;
if (shouldRunStageForDcr(dcrSummary, "0")) {
  phase("Stage 0 (S1): 定界、行走骨架与五维诊断 (scope-router + Gate 0)");

  const scopePersona = await loadPersona("scope-router");
  const scopeRouter = agent(`定界·${moduleId}`, { system: scopePersona });

  const stage0Inputs = [
    skillPath("references/blueprint/00-总纲与决策路由：如何诊断业务形态并选择设计范式.md"),
    skillPath("references/blueprint/02-端到端收口：跨分线融合与完备性审计/02C-Agent 原型推导与强约束规范.md"),
    skillPath("schemas/00-scope.schema.json"),
    `原始业务需求：${requirement}`,
    `Program 基线版本：${programBaselineVersion || "null"}`,
  ];
  if (dcrPath) stage0Inputs.push(`触发本次重开的 DCR：${dcrPath}`);

  scopeSummary = await scopeRouter.ask<ScopeSummary>(
    formatAssignment({
      id: `STAGE0-${moduleId}`,
      role: "scope-router",
      responsibility: `为模块 ${moduleId}（演进阶段=${stage}，变更级别=Class ${changeClass}）产出 ${moduleDir}/00-scope.json，programBaselineVersion 必须写入 ${programBaselineVersion || "null"}。必须补全 decompositionCheck（6 维拆解判尺与跨模块 sharedFacts 唯一写主/handoffBoundary）、hardConstraints（含 breakCost）、mandatoryConcepts（MND-01..N 必保概念与不变量）以及带稳定编号（OOS-01..N）的 outOfScopeList。若需求边界存在模糊点，采用保守的最小闭环切片并将显式假设写入 walkingSkeleton，不阻塞流水线。`,
      inputs: stage0Inputs,
      outputs: [`${moduleDir}/00-scope.json`],
      forbidden: [`严禁修改 ${skillPath("references/blueprint/")}`, "严禁留空 outOfScopeList 或保留循环依赖", "严禁省略 decompositionCheck / hardConstraints / mandatoryConcepts"],
      doneWhen: ["00-scope.json 通过 Gate 0 校验并返回核心实体摘要"],
    }),
  );

  await runGateWithRepair("0", scopeRouter, `${moduleDir}/00-scope.json`);
} else {
  phase("Stage 0 (S1): 复用已有定界并校验 Gate 0");
  scopeSummary = (await loadScopeState()).summary;
  const gate0 = await world.run("python3", gateArgs("0"));
  if (gate0.exitCode !== 0) {
    throw new Error(`复用已有 00-scope.json 的 Gate 0 校验失败：\n${gate0.stdout}\n${gate0.stderr}`);
  }
}

const scopeState = await loadScopeState();
scopeSummary = scopeState.summary;
const routing = scopeState.routing;
const contractInputs = [`${moduleDir}/00-scope.json`];
if (routing.run01A) contractInputs.push(`${moduleDir}/01A-orca.json`);
if (routing.run01B) contractInputs.push(`${moduleDir}/01B-flow.json`);
if (routing.run01C) contractInputs.push(`${moduleDir}/01C-ux.json`);
report({ stage: "Stage 0", status: "PASS", coreKernel: scopeSummary.coreKernelEntity, routing });

// ---------------------------------------------------------------------------
// Stage 1a: 对象与结构驱动推导 (01A)
// ---------------------------------------------------------------------------
if (routing.run01A && shouldRunStageForDcr(dcrSummary, "1A")) {
  phase("Stage 1a (S2/S3): OOUX 与 ORCA 矩阵建模 (ooux-architect + Gate 1A)");

  const oouxPersona = await loadPersona("ooux-architect");
  const oouxArchitect = agent(`ORCA建模·${moduleId}`, { system: oouxPersona });
  await oouxArchitect.ask(
    formatAssignment({
      id: `STAGE1A-${moduleId}`,
      role: "ooux-architect",
      responsibility: `基于 00-scope.json 完成 OOUX + ORCA 四步矩阵、RBAC+ABAC 四元组与 OWASP 三层校验，产出 ${moduleDir}/01A-orca.json（可选附带 diagrams/schema.dbml）。必须落实 00-scope.decompositionCheck.sharedFacts 的「共享对象 ≠ 共享写入权」约束（非本模块 soleWriter 的外部事实只读引用），并将 hardConstraints 中数据一致性约束落入 L2_db_constraint。`,
      inputs: [
        `${moduleDir}/00-scope.json`,
        skillPath("references/blueprint/01-场景分线：不同业务形态的范式选型与处理指南/01A-对象与结构驱动型：OOUX 与 ORCA 矩阵实操指南.md"),
        skillPath("schemas/01A-orca.schema.json"),
      ],
      outputs: [`${moduleDir}/01A-orca.json`],
      forbidden: ["严禁修改 00-scope.json", "严禁省略金额/库存/唯一标识的 L2 数据库硬约束", "严禁将外部只读共享事实建成本模块可写主表"],
      doneWhen: ["01A-orca.json 通过 Gate 1A 校验"],
    }),
  );

  await runGateWithRepair("1A", oouxArchitect, `${moduleDir}/01A-orca.json`);
  report({ stage: "Stage 1a", status: "PASS", artifact: `${moduleDir}/01A-orca.json` });
}

// ---------------------------------------------------------------------------
// Stage 1b: 01B（强流程与状态机）∥ 01C（控盘交互）并发推导
// ---------------------------------------------------------------------------
const run01B = routing.run01B && shouldRunStageForDcr(dcrSummary, "1B");
const run01C = routing.run01C && shouldRunStageForDcr(dcrSummary, "1C");
if (run01B || run01C) {
  phase("Stage 1b (S2/S3): 01B 强流程与 01C 控盘交互并发推导");

  const parallelBranches: Promise<void>[] = [];

  if (run01B) {
    parallelBranches.push(
      (async () => {
        const flowPersona = await loadPersona("flow-modeler");
        const flowModeler = agent(`流程建模·${moduleId}`, { system: flowPersona });
        await flowModeler.ask(
          formatAssignment({
            id: `STAGE1B-${moduleId}`,
            role: "flow-modeler",
            responsibility: `产出 ${moduleDir}/01B-flow.json（Example Mapping、coverageProfile 正反场景容量配比、持久化/派生/正交状态三分法、Saga 补偿与四维异常切片）。异常切片须写明 forbiddenSideEffects 与 recovery 恢复路径（若无恢复路径须写 recovery="N/A" 并附 >=8 字符的 recoveryReason，禁止裸 N/A）。遇到需求未明确的口径灰区，必须采用最保守的资金/库存安全默认策略写入 resolution 并置为 RESOLVED，同时把假设与风险写进 questions[].resolution，供 spec-integrator 继承到 SPEC.md 风险章节；严禁以 OPEN 状态交卷。`,
            inputs: [
              `${moduleDir}/00-scope.json`,
              `${moduleDir}/01A-orca.json`,
              skillPath("references/blueprint/01-场景分线：不同业务形态的范式选型与处理指南/01B-强流程与时间线驱动型：Event Modeling 与 Task-Based UI 实操指南.md"),
              skillPath("schemas/01B-flow.schema.json"),
            ],
            outputs: [`${moduleDir}/01B-flow.json`],
            forbidden: ["严禁修改 00-scope.json 或 01A-orca.json", "严禁把派生状态写入 STORED 枚举", "严禁遗留 OPEN Question", "严禁写裸 recovery='N/A' 而不说明原因"],
            doneWhen: ["01B-flow.json 通过 Gate 1B（含 coverageProfile 配比与恢复路径）校验且所有 Question 均为 RESOLVED"],
          }),
        );
        await runGateWithRepair("1B", flowModeler, `${moduleDir}/01B-flow.json`);
        report({ stage: "Stage 1b (01B)", status: "PASS", artifact: `${moduleDir}/01B-flow.json` });
      })(),
    );
  }

  if (run01C) {
    parallelBranches.push(
      (async () => {
        const uxPersona = await loadPersona("ux-designer");
        const uxDesigner = agent(`控盘交互·${moduleId}`, { system: uxPersona });
        await uxDesigner.ask(
          formatAssignment({
            id: `STAGE1C-${moduleId}`,
            role: "ux-designer",
            responsibility: `产出 ${moduleDir}/01C-ux.json（全局导航、操作聚类、SAP Fiori Floorplans、容器定量路由、五态一冲突、conceptLedger 概念挂账与 uniqueFacts 单屏事实唯一落点）及 ${moduleDir}/diagrams/ 下的 PlantUML Salt 线框。必须将 00-scope.mandatoryConcepts 中所有 mustPreserveInUi=true 的概念逐条落入 conceptLedger 并标明 SAME_PAGE 或 HANDOFF_SCREEN 判据，同时满足 D6（工作区优先、审计折叠）与 D7（建后可见可改闭环）。`,
            inputs: [
              `${moduleDir}/00-scope.json`,
              `${moduleDir}/01A-orca.json`,
              skillPath("references/blueprint/01-场景分线：不同业务形态的范式选型与处理指南/01C-高频控盘与观测驱动型：SAP Fiori Floorplans 与自动化工作台指南.md"),
              skillPath("schemas/01C-ux.schema.json"),
            ],
            outputs: [`${moduleDir}/01C-ux.json`, `${moduleDir}/diagrams/`],
            forbidden: ["严禁将子对象放入一级导航", "严禁使用多 Tab 重度表单或 Card 堆砌列表", "严禁漏挂 mandatoryConcepts 或同屏重复渲染同一事实"],
            doneWhen: ["01C-ux.json 通过 Gate 1C（含 conceptLedger 与 uniqueFacts）校验"],
          }),
        );
        await runGateWithRepair("1C", uxDesigner, `${moduleDir}/01C-ux.json`);
        report({ stage: "Stage 1b (01C)", status: "PASS", artifact: `${moduleDir}/01C-ux.json` });
      })(),
    );
  }

  const branchResults = await Promise.allSettled(parallelBranches);
  const branchFailures = branchResults
    .map((result, index) => ({ result, index }))
    .filter((item) => item.result.status === "rejected")
    .map((item) => `分支 ${item.index + 1}: ${String((item.result as PromiseRejectedResult).reason)}`);
  if (branchFailures.length > 0) {
    throw new Error(`Stage 1b 并发分支失败：\n${branchFailures.join("\n")}`);
  }
}

// ---------------------------------------------------------------------------
// Stage 2 & Stage 3: 四层融合 + S4 TASK DAG + 交叉审查（Reviewer → Confirmer → Fresh Final）
// ---------------------------------------------------------------------------
phase("Stage 2 & 3 (S4/S5): 四层融合、TASK DAG 与 16 条交叉审查闭环");

const integratorPersona = await loadPersona("spec-integrator");
const auditorPersona = await loadPersona("completeness-auditor");
const confirmerPersona = await loadPersona("confirmer");

const specIntegrator = agent(`跨线融合·${moduleId}`, { system: integratorPersona });
let finalAudit: AuditVerdict = { overallStatus: "FAIL", passedCount: 0, reworkTargets: [] };
let lastAuditorAssignment = "";
let lastConfirmerAssignment: string | null = null;
let pendingIntegratorInstructions = "";
let pendingAuditFeedback = "";

for (let iteration = 1; iteration <= maxReworkRounds + 1; iteration++) {
  log(`第 ${iteration} 轮：执行 Stage 2 跨线融合与 S4 TASK DAG 产出`);
  await specIntegrator.ask(
    formatAssignment({
      id: `STAGE2-r${iteration}-${moduleId}`,
      role: "spec-integrator",
      responsibility: `融合已启用的 00/01A/01B/01C 契约，产出 ${moduleDir}/SPEC.md、${moduleDir}/task-dag.json 与 diagrams/（module_id=${moduleId}，change_class=${changeClass}）。SPEC.md 必须显式合入 00-scope 的 decompositionCheck.sharedFacts（soleWriter 与 handoffBoundary）、hardConstraints（含 breakCost）、mandatoryConcepts（MND-01..N），以及 01C 的 conceptLedger（SAME_PAGE/HANDOFF_SCREEN 判据）、uniqueFacts 与 D6/D7，包含 TASK DAG 章节，并把 01B 中所有 RESOLVED Question 的 resolution 继承到“风险与假设”章节。不要手改 ASSETS.md，登记由工作流收尾脚本完成。${dcrPath ? `若存在变更说明 ${dcrPath}，把它吸收进 SPEC.md。` : ""}${pendingIntegratorInstructions ? ` 本轮必须处理上一轮审计返工：${pendingIntegratorInstructions}` : ""}`,
      inputs: [...contractInputs, skillPath("schemas/task-dag.schema.json")],
      outputs: [`${moduleDir}/SPEC.md`, `${moduleDir}/task-dag.json`],
      forbidden: ["严禁另写 design-manifest.json 或 readiness-decision.json", "严禁遗漏 01B resolution 的风险留痕", "严禁手改 ASSETS.md"],
      doneWhen: ["SPEC.md 与 task-dag.json 落盘，且 task-dag/spec 门禁通过"],
    }),
  );
  pendingIntegratorInstructions = "";
  await runGateWithRepair("task-dag", specIntegrator, `${moduleDir}/task-dag.json`);
  await runGateWithRepair("spec", specIntegrator, `${moduleDir}/SPEC.md`);
  await registerAsset(`Admin module ${moduleId}`);
  await runGateWithRepair("assets", specIntegrator, "ASSETS.md");

  lastAuditorAssignment = `审计-r${iteration}·${moduleId}`;
  const auditor = agent(lastAuditorAssignment, { system: auditorPersona });
  finalAudit = await auditor.ask<AuditVerdict>(
    formatAssignment({
      id: `STAGE3-AUDIT-r${iteration}-${moduleId}`,
      role: "completeness-auditor",
      responsibility: `对 ${moduleDir}/ 全部已启用契约、SPEC.md、task-dag.json 与 diagrams/ 执行 02A 16 条独立审计（iteration=${iteration}），写入 ${moduleDir}/audit-report.json。凡某审计项不适用，必须记为 N/A 并在 naChecklist 逐条说明适用条件与上游依据（如 OOS-01 或未启用分线），严禁裸 N/A、严禁“未知即 N/A”、严禁用 TODO/占位语充当 evidence。${pendingAuditFeedback ? ` 上一轮 Confirmer 的复核反馈：${pendingAuditFeedback}` : ""}`,
      inputs: [
        `${moduleDir}/SPEC.md`,
        ...contractInputs,
        `${moduleDir}/task-dag.json`,
        skillPath("schemas/audit-report.schema.json"),
      ],
      outputs: [`${moduleDir}/audit-report.json`],
      forbidden: ["严格只读：严禁修改除 audit-report.json 以外的任何文件", "严禁输出裸 N/A 或空洞 evidence"],
      doneWhen: ["audit-report.json 通过 Gate 3（含 naChecklist 与反懒惰证据检查）且返回结构化结论"],
    }),
  );
  pendingAuditFeedback = "";

  const gate3 = await world.run("python3", gateArgs("3"));
  if (gate3.exitCode !== 0) {
    throw new Error(`Gate 3 审计报告一致性校验失败：\n${gate3.stdout}\n${gate3.stderr}`);
  }

  report({
    stage: `Stage 3 Audit (Round ${iteration})`,
    overallStatus: finalAudit.overallStatus,
    passedCount: finalAudit.passedCount,
    naCount: finalAudit.naCount ?? 0,
  });

  if (finalAudit.overallStatus === "PASS") {
    break;
  }

  if (iteration > maxReworkRounds) {
    throw new Error(
      `16 条交叉审查在 ${maxReworkRounds} 轮自动返工后仍未收敛，已熔断。请查看 ${moduleDir}/audit-report.json。`,
    );
  }

  // Confirmer 独立复现阻塞 Finding，剔除误报后再定向返工
  lastConfirmerAssignment = `复核-r${iteration}·${moduleId}`;
  const confirmer = agent(lastConfirmerAssignment, { system: confirmerPersona });
  const confRes = await confirmer.ask<ConfirmerResult>(
    formatAssignment({
      id: `STAGE3-CONFIRM-r${iteration}-${moduleId}`,
      role: "confirmer",
      responsibility: `独立复现 ${moduleDir}/audit-report.json 中所有 FAIL 项，逐条判定 verified 或 unconfirmed。`,
      inputs: [`${moduleDir}/audit-report.json`, `${moduleDir}/SPEC.md`, ...contractInputs],
      outputs: ["结构化 ConfirmerResult 返回值"],
      forbidden: ["严格只读：严禁修改任何文件，严禁静默删除未复现项"],
      doneWhen: ["每条 FAIL 项均有独立复现证据结论"],
    }),
  );

  const actionable = filterVerifiedReworkTargets(finalAudit.reworkTargets, confRes.confirmations);
  const integratorTarget = actionable.find((target) => target.agent === "spec-integrator");
  const workerTargets = actionable.filter((target) => target.agent !== "spec-integrator");
  if (integratorTarget) {
    pendingIntegratorInstructions = `失败项 [${integratorTarget.failedItems.join(", ")}]：${integratorTarget.fixInstructions}`;
  }

  if (workerTargets.length === 0) {
    if (integratorTarget) {
      log("已确认缺陷只需重跑跨线融合，进入下一轮迭代");
      continue;
    }
    pendingAuditFeedback = `Confirmer 未复现任何阻塞 Finding：${JSON.stringify(confRes.confirmations)}。请重新核对误报并更新 audit-report.json；不得保留无证据的 FAIL。`;
    log("没有可定向修复的已确认缺陷，回传审计员复核误报");
    continue;
  }

  const reworkResults = await Promise.allSettled(
    workerTargets.map(async (target) => {
      const workerPersona = await loadPersona(target.agent);
      const worker = agent(`修复-r${iteration}·${target.agent}·${moduleId}`, {
        system: workerPersona,
      });
      await worker.ask(
        formatAssignment({
          id: `REWORK-r${iteration}-${target.agent}-${moduleId}`,
          role: target.agent,
          responsibility: `修复经 Confirmer 坐实的审计失败项 [${target.failedItems.join(", ")}]：${target.fixInstructions}`,
          inputs: [`${moduleDir}/audit-report.json`, `${moduleDir}/SPEC.md`, ...contractInputs],
          outputs: [`${moduleDir}/ 对应分线契约 JSON`],
          forbidden: ["严禁缩小需求或删除测试以换取通过"],
          doneWhen: ["对应契约已修复并通过本分线 Gate 校验"],
        }),
      );
    }),
  );
  const reworkFailures = reworkResults
    .map((result, index) => ({ result, index }))
    .filter((item) => item.result.status === "rejected")
    .map((item) => `${workerTargets[item.index]?.agent ?? item.index}: ${String((item.result as PromiseRejectedResult).reason)}`);
  if (reworkFailures.length > 0) {
    throw new Error(`定向返工分支失败：\n${reworkFailures.join("\n")}`);
  }
}

// Fresh Final Reviewer：未看过早期稿件的独立终审
const freshAssignment = `终审·${moduleId}`;
const freshReviewer = agent(freshAssignment, { system: auditorPersona });
const freshVerdict = await freshReviewer.ask<FinalReviewResult>(
  formatAssignment({
    id: `FRESH-FINAL-${moduleId}`,
    role: "completeness-auditor",
    responsibility: `作为未见过早期稿件的 Fresh Final Reviewer，从最终产物出发独立核验 ${moduleDir}/SPEC.md、${moduleDir}/task-dag.json 与 ${moduleDir}/audit-report.json 还会坏在哪里、还缺什么。若通过，在 ${moduleDir}/REVIEW.md 写入审查者（reviewer_assignment: ${lastAuditorAssignment} / fresh_final_reviewer_assignment: ${freshAssignment}）、status: PASS 和还没收口的问题。`,
    inputs: [`${moduleDir}/SPEC.md`, `${moduleDir}/task-dag.json`, `${moduleDir}/audit-report.json`],
    outputs: [`${moduleDir}/REVIEW.md`],
    forbidden: ["除 REVIEW.md 外，严禁修改任何业务文件"],
    doneWhen: ["REVIEW.md 包含两个独立审查者字段与 status: PASS，并返回明确 PASS/FAIL 结论"],
  }),
);
if (freshVerdict.status !== "PASS") {
  throw new Error(`Fresh Final Reviewer 终审未通过，已阻断签发：\n${freshVerdict.summary}`);
}

// ---------------------------------------------------------------------------
// Stage 4 (S5 出口): Readiness 两阶段签发（确定性计算 → 独立 Readiness Verifier）
// ---------------------------------------------------------------------------
phase("Stage 4 (S5 出口): 两阶段 Readiness 签发");

const readinessStage1 = await world.run(
  "python3",
  gateArgs("readiness", {
    changeClass,
    programBaselineVersion: programBaselineVersion || undefined,
    outPath: `${moduleDir}/readiness-stage1.json`,
  }),
);
if (readinessStage1.exitCode !== 0) {
  log(`Readiness 阶段一未就绪，转独立 Verifier 出具拒绝结论：\n${readinessStage1.stdout}\n${readinessStage1.stderr}`);
}

const readinessPersona = await loadPersona("readiness-verifier");
const verifierAssignment = `准入签发·${moduleId}`;
const readinessVerifier = agent(verifierAssignment, { system: readinessPersona });
const readinessVerdict = await readinessVerifier.ask<ReadinessVerdict>(
  formatAssignment({
    id: `READINESS-${moduleId}`,
    role: "readiness-verifier",
    responsibility: `核对 ${moduleDir}/readiness-stage1.json、${moduleDir}/SPEC.md、${moduleDir}/REVIEW.md 与 ${moduleDir}/audit-report.json，确认证据真实且审查者独立（${lastAuditorAssignment} / ${freshAssignment}）。确认项目根目录资产看板已有一行指向 ${moduleDir}/。将最终结论写入 ${moduleDir}/REVIEW.md：保留 reviewer_assignment 与 fresh_final_reviewer_assignment，新增 verifier_assignment: ${verifierAssignment} 和 readiness_status: ready / not_ready / blocked / stale；不得把 status: PASS 改成其他值。不另写 readiness-decision.json。`,
    inputs: [
      `${moduleDir}/readiness-stage1.json`,
      `${moduleDir}/SPEC.md`,
      `${moduleDir}/task-dag.json`,
      `${moduleDir}/audit-report.json`,
      `${moduleDir}/REVIEW.md`,
      "ASSETS.md",
    ],
    outputs: [`${moduleDir}/REVIEW.md`],
    forbidden: ["严禁修改 SPEC.md 或补写任何上游产物", "严禁另写 design-manifest.json"],
    doneWhen: ["REVIEW.md 写明结论，资产看板已登记本模块目录"],
  }),
);

const willBuildPrototype = buildPrototype && readinessVerdict.status === "ready" && routing.run01C;
if (buildPrototype && readinessVerdict.status === "ready" && !routing.run01C) {
  log("本次未启用 01C 交互分线，跳过六态原型生成");
}

await publishWithRepair(
  () => artifact.file("spec", `${moduleDir}/SPEC.md`, {
    title: `研发规格书 (${moduleId})`,
    description: "经 16 条交叉审查与 Fresh Final Reviewer 终审通过的四层融合规格书。",
    primary: !willBuildPrototype,
  }),
  specIntegrator,
  `${moduleDir}/SPEC.md`,
  "SPEC.md",
);
await publishWithRepair(
  () => artifact.file("review-note", `${moduleDir}/REVIEW.md`, {
    title: `审查说明 (${moduleId})`,
  }),
  readinessVerifier,
  `${moduleDir}/REVIEW.md`,
  "REVIEW.md",
);
await publishWithRepair(
  () => artifact.file("asset-board", "ASSETS.md", {
    title: "项目资产看板",
  }),
  specIntegrator,
  "ASSETS.md",
  "ASSETS.md",
);
report({
  stage: "Stage 4 Readiness",
  status: readinessVerdict.status,
  freshReview: freshVerdict.status,
  confirmer: lastConfirmerAssignment,
});

// ---------------------------------------------------------------------------
// Stage 5 (S2 原型，可选): 六态可交互原型生成与 Gate 4 验收
// ---------------------------------------------------------------------------
let prototypeOutput: PrototypeOutput | null = null;

if (willBuildPrototype) {
  phase("Stage 5 (S2 原型): 六态可交互原型生成与 Gate 4 验收");

  const protoPersona = await loadPersona("prototype-builder");
  const protoBuilder = agent(`原型构建·${moduleId}`, { system: protoPersona });

  prototypeOutput = await protoBuilder.ask<PrototypeOutput>(
    formatAssignment({
      id: `STAGE5-PROTO-${moduleId}`,
      role: "prototype-builder",
      responsibility: `基于已就绪的 00-scope.json、SPEC.md、01A-orca.json 与 01C-ux.json，在 ${moduleDir}/prototype/ 下生成 seed-data.json 和内置六态 Harness 调试浮窗的可交互原型。必须落齐 00-scope.mandatoryConcepts 与 01C.conceptLedger，遵守 D6（工作区优先，审计/ID/版本元数据折入 <details>）、D7（建后可见可改闭环）、主画布零技术术语与 AL-01~04 反懒惰底线。`,
      inputs: [
        `${moduleDir}/00-scope.json`,
        `${moduleDir}/SPEC.md`,
        `${moduleDir}/01A-orca.json`,
        `${moduleDir}/01C-ux.json`,
      ],
      outputs: [
        `${moduleDir}/prototype/seed-data.json`,
        `${moduleDir}/prototype/index.html`,
      ],
      forbidden: [
        "严禁违反 02C 组件白名单与负向禁令",
        "严禁省略 409 乐观锁弹窗或边界样本",
        "严禁在主画布裸露技术/审计术语或未折叠审计元数据（必须用 <details> 折叠）",
        "严禁触犯 AL-01~04（空壳页面/假表单无写回/页间整页复制/TODO 占位）",
      ],
      doneWhen: ["Gate 4（含 AL-01~04、UX-LINT-02 与页面指纹去重）校验通过并返回入口文件路径"],
    }),
  );

  let gate4Output = await runGateWithRepair("4", protoBuilder, `${moduleDir}/prototype/`);
  const prototypeEntry = prototypeOutput.entryFile;

  // -------------------------------------------------------------------------
  // Stage 5b (S2 原型盲测): 零上下文 JTBD 原型盲测与 Gate jtbd 验收
  // -------------------------------------------------------------------------
  phase("Stage 5b (S2 原型盲测): 零上下文 JTBD 原型盲测与 Gate jtbd 验收");
  const jtbdPersona = await loadPersona("prototype-jtbd-tester");
  const scopeRawForJtbd = JSON.parse(await files.read(`${moduleDir}/00-scope.json`)) as {
    walkingSkeleton?: { backboneSteps?: string[]; minimalSliceGoal?: string };
  };
  const jtbdGoalSummary = JSON.stringify(scopeRawForJtbd.walkingSkeleton ?? {});
  const jtbdReportPath = `${moduleDir}/prototype/jtbd-blind-test.json`;

  let jtbdVerdict: JtbdBlindTestVerdict = { overallStatus: "FAIL" };
  for (let blindRound = 1; blindRound <= 2; blindRound++) {
    const testerAssignment = `原型盲测-r${blindRound}·${moduleId}`;
    const jtbdTester = agent(testerAssignment, { system: jtbdPersona });
    jtbdVerdict = await jtbdTester.ask<JtbdBlindTestVerdict>(
      formatAssignment({
        id: `STAGE5B-JTBD-r${blindRound}-${moduleId}`,
        role: "prototype-jtbd-tester",
        responsibility: `以零上下文业务操盘手视角盲测 ${prototypeEntry}，按行走骨架业务目标（${jtbdGoalSummary}）验证 3 步可达性、D6 工作区优先与 <details> 审计折叠、D7 建后可见可改闭环、整页零复刻与角色侧边栏权限隔离，将结果写入 ${jtbdReportPath}（testerAssignment="${testerAssignment}"）。`,
        inputs: [
          prototypeEntry,
          prototypeOutput.seedDataFile,
          skillPath("schemas/jtbd-blind-test.schema.json"),
          `业务任务卡目标：${jtbdGoalSummary}`,
        ],
        outputs: [jtbdReportPath],
        forbidden: [
          "零上下文铁律：严禁阅读 SPEC.md、01A/01B/01C 契约 JSON 或 audit-report.json",
          "严格只读原型：严禁修改除 jtbd-blind-test.json 以外的任何文件",
        ],
        doneWhen: ["jtbd-blind-test.json 通过 Gate jtbd 校验并返回结构化盲测结论"],
      }),
    );
    await runGateWithRepair("jtbd", jtbdTester, jtbdReportPath);

    if (jtbdVerdict.overallStatus === "PASS") {
      break;
    }
    if (blindRound === 2) {
      throw new Error(`零上下文 JTBD 原型盲测连续 2 轮未通过，已阻断发布：${jtbdVerdict.reworkInstructions ?? "请查看 jtbd-blind-test.json"}`);
    }
    log("JTBD 原型盲测发现可用性缺陷，回交原型构建员定向修复 1 轮");
    await protoBuilder.ask(
      `零上下文 JTBD 原型盲测未通过，请按以下缺陷修复 ${moduleDir}/prototype/ 并保持 Gate 4 全绿：${jtbdVerdict.reworkInstructions ?? "请读取 jtbd-blind-test.json 修复所有 FAIL 任务"}`,
    );
    gate4Output = await runGateWithRepair("4", protoBuilder, `${moduleDir}/prototype/`);
  }

  await publishWithRepair(
    () => artifact.file("prototype", prototypeEntry, {
      title: `六态可交互原型 (${moduleId})`,
      description: "含边界 Seed Data 与六态 Harness 调试浮窗的可交互原型入口。",
      primary: true,
    }),
    protoBuilder,
    prototypeEntry,
    "原型入口",
  );
  await publishWithRepair(
    () => artifact.file("jtbd-blind-test", jtbdReportPath, {
      title: `零上下文 JTBD 原型盲测报告 (${moduleId})`,
    }),
    protoBuilder,
    jtbdReportPath,
    "JTBD 盲测报告",
  );
  report({
    stage: "Stage 5 Prototype & JTBD Blind Test",
    status: "PASS",
    entryFile: prototypeEntry,
    gate4Coverage: gate4Output,
    jtbdStatus: jtbdVerdict.overallStatus,
  });
}

await registerAsset(`Admin module ${moduleId}`);

return {
  moduleId,
  changeClass,
  specFile: `${moduleDir}/SPEC.md`,
  assetPath: moduleDir,
  readinessStatus: readinessVerdict.status,
  prototype: prototypeOutput,
};
