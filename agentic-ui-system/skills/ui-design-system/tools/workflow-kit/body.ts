/* zcode-workflow
description: UI 设计系统双模式动态工作流（bootstrap / iterate × mvb / standard / scale）：U1 设计宪法与一核三投射、U2 四维 DTCG Tokens 与 Style Showcase 人工确认、U3 Vue 3 组件契约与并行实现∥独立测试、破坏性灌测与 axe-core 硬门禁、U4 双阶段盲审→confirmer 复现→fresh 终审、非原作者消费盲测与资产看板登记
whenToUse: 当项目需要独立建立（bootstrap）或增量迭代（iterate）自己的 UI 设计系统时运行。bootstrap 按 tier 切片先立 U1 设计宪法并经人工双方案拍板，再编 U2 Tokens 并经人工确认视觉样板，最后建 U3 组件库并跑完 Gate 0~5；iterate 只对变更范围跑 Gate 2-Diff + Gate 3 + Gate 5（Gate 4 由替代验收承担），不可逆变更经原生 Escalation 人工批准升版。轻量快车道不得声称全量门禁一次性通过。
args:
  mode:
    type: string
    description: 运行模式。bootstrap=前置准备（U1 到 U4 全量建构）；iterate=循环迭代（只处理组件缺口短说明或转正的例外记录）
    default: bootstrap
  tier:
    type: string
    description: 分级切片。mvb=最小可用蓝图（6 个核心组件）；standard=首触点完整版（12 到 15 个生存基线槽位）；scale=规模化多表面工业包（15 个槽位加 L4 表面布局壳）
    default: standard
  requestPath:
    type: string
    description: 必填。bootstrap 指向产品定位/接触面清单/技术栈等需求说明文件；iterate 指向下游在组件库目录留下的组件缺口短说明
    required: true
  targetDir:
    type: string
    description: 必填。目标项目根目录（其中含 ASSETS.md；ui-system/spec 与 ui-system/components 落在此目录下）
    required: true
  components:
    type: string
    description: 逗号分隔的组件清单。留空则按 tier 自动填充槽位（mvb 6 个 / standard 12 个 / scale 15 个加 L4 壳）
    default: ""
  skillRoot:
    type: string
    description: ui-design-system skill 资产根目录（内含 references/、schemas/、scripts/ 与 tools/），用于定位公共铁律、角色、蓝图、Schema 和门禁
    default: .agents/skills/ui-design-system
  baselineRef:
    type: string
    description: iterate 模式的兼容性比对基线（Git ref，或相对目标项目根且包含 ui-system/spec/ 的快照目录）
    default: HEAD
*/

// === BODY START ===

// ---------------------------------------------------------------------------
// 0. 类型与常量
// ---------------------------------------------------------------------------

type EscalationDecision = "approved" | "rejected";

interface EscalationOutcome {
  /** 本次 ask 内是否真的发生了原生人工拍板 */
  escalated: boolean;
  decision: EscalationDecision;
  decisionDetail: string;
}

interface ConstitutionProposal {
  id: "A" | "B";
  name: string;
  coreMechanism: string;
  tradeoff: string;
}

interface ConstitutionResult extends EscalationOutcome {
  specPath: string;
  chosen: "A" | "B";
  proposals: ConstitutionProposal[];
}

interface ShowcaseResult extends EscalationOutcome {
  showcasePath: string;
  grayscalePath: string;
  maskedPath: string;
}

interface ComponentSpecResult {
  specPath: string;
  componentNames: string[];
  recipes: string[];
}

interface ImpactResult {
  changeClass: ChangeClass;
  tokenSemanticChange: boolean;
  addsComplexL3OrL4: boolean;
  constitutionCoreChange: boolean;
  affectedComponents: string[];
  rationale: string;
}

interface BlindReviewFinding {
  id: string;
  severity: "blocking" | "major" | "minor";
  statement: string;
  evidence: string;
  fixInstruction: string;
}

interface BlindReviewResult {
  stage: "first-take" | "counterexample" | "final";
  status: "PASS" | "FAIL";
  findings: BlindReviewFinding[];
  firstTakeRecord: string;
}

interface ConfirmerResult {
  confirmations: Array<{
    findingId: string;
    verdict: "verified" | "unconfirmed";
    evidence: string;
  }>;
}

interface AdoptionResult {
  status: "PASS" | "FAIL";
  blockers: string[];
  reportPath: string;
}

interface LibrarianSelfCheck {
  exceptionsOk: boolean;
  retiredLedgerOk: boolean;
  registryDriftFree: boolean;
  retrievalNotes: string[];
  summary: string;
}

interface GateOutcome {
  gate: string;
  ok: boolean;
  stdout: string;
  stderr: string;
}

interface AssetPaths {
  uiSpec: string;
  componentLibrary: string;
  assetBoard: string;
}

// 人工拍板白名单：仅允许在这三处发起原生 Escalation，禁止用 hole() 代替审批。
const ALLOWED_ESCALATION_MARKERS: string[] = [
  "ESC0-CONSTITUTION-DUAL-PROPOSAL",
  "ESC2-STYLE-SHOWCASE-CONFIRMATION",
  "ESCI0-BREAKING-CHANGE-APPROVAL",
];

const MAX_GATE3_REWORK = 3;
const MAX_BLIND_REWORK = 2;
const MAX_GATE_REPAIR = 0;

// ---------------------------------------------------------------------------
// 1. 运行参数解析
// ---------------------------------------------------------------------------

const mode = normalizeMode(args.mode);
const tier = normalizeTier(args.tier);
const rawRequestPath = String(args.requestPath ?? "").trim();
const targetDir = assertRelativePath(String(args.targetDir ?? ".").trim() || ".", "targetDir");
const skillRoot = assertSkillRoot(
  String(args.skillRoot ?? ".agents/skills/ui-design-system").trim() || ".agents/skills/ui-design-system",
);
const baselineRef = assertRelativePath(
  String(args.baselineRef ?? "HEAD").trim() || "HEAD",
  "baselineRef",
);
const requestedComponents = parseComponentList(args.components);
const runTag = `${mode}-${tier}`;

if (rawRequestPath.length === 0) {
  throw new Error(
    "requestPath 为必填参数：bootstrap 模式指向产品定位与接触面清单需求说明，iterate 模式指向组件缺口短说明。",
  );
}
const requestPath = assertRelativePath(rawRequestPath, "requestPath");

const expansion = expandTier(tier, requestedComponents, mode);
// bootstrap 按 tier 填槽位；iterate 在影响面定级后收窄为本次受影响的组件。
let gateScope: string[] = [...expansion.components, ...expansion.surfaceShells];
const requestFilePath = joinPath(targetDir, requestPath);
const assetBoardPath = joinPath(targetDir, "ASSETS.md");

phase("Preflight: 运行参数解析与资产看板盘点");

const requestText = await readIfExists(requestFilePath);
if (requestText === null) {
  throw new Error(`无法读取 requestPath 指向的文件：${requestFilePath}`);
}

const boardText = await readIfExists(assetBoardPath);
const boardRows = parseAssetBoardRows(boardText ?? "");
const registeredUiSpec = boardRows.find((row) => row.asset === UI_SPEC_ASSET_ID);
const registeredLibrary = boardRows.find((row) => row.asset === COMPONENT_LIBRARY_ASSET_ID);

if (mode === "iterate" && (!registeredUiSpec || !registeredLibrary)) {
  throw new Error(
    "iterate 模式要求资产看板上已登记 ui-spec 与 component-library 两行；当前看板缺少登记，请先跑一次 bootstrap。",
  );
}

if (mode === "iterate") {
  const baselineSnapshot = await files.glob(
    joinPath(joinPath(targetDir, baselineRef), "ui-system/spec/02-component-spec.json"),
  );
  if (baselineSnapshot.length === 0) {
    const baseline = await world.run("git", ["rev-parse", "--verify", `${baselineRef}^{commit}`]);
    if (baseline.exitCode !== 0) {
      throw new Error(
        `baselineRef 既不是快照目录也无法被 git 解析：${baselineRef}\n${baseline.stdout}\n${baseline.stderr}`,
      );
    }
  }
}

// 审查文件名需要日期，但动态工作流脚本禁止直接读取系统时钟或随机数。
// 优先取目标项目 HEAD 的提交日期；非 Git 项目才回退到系统日期命令。
const dateFromGit = await world.run("git", ["show", "-s", "--format=%cs", "HEAD"]);
let today = dateFromGit.exitCode === 0 ? dateFromGit.stdout.trim().slice(0, 10) : "";
if (today.length === 0) {
  const dateFromSystem = await world.run(
    "python3",
    ["-c", "from datetime import date; print(date.today().isoformat())"],
  );
  today = dateFromSystem.exitCode === 0 ? dateFromSystem.stdout.trim().slice(0, 10) : "1970-01-01";
}

report({
  phase: "Preflight",
  status: "PASS",
  mode,
  tier,
  targetDir,
  requestPath: requestFilePath,
  requestChars: requestText.length,
  slotCount: expansion.slotCount,
  components: expansion.components,
  surfaceShells: expansion.surfaceShells,
  registeredAssets: boardRows.map((row) => row.asset),
});

const specDir = joinPath(targetDir, "ui-system/spec");
const componentsDir = joinPath(targetDir, "ui-system/components");
const reviewNotesDir = joinPath(specDir, "review-notes");
const constitutionPath = joinPath(specDir, "00-design-constitution.json");
const glossaryPath = joinPath(specDir, "01-verbal-glossary.json");
const componentSpecPath = joinPath(specDir, "02-component-spec.json");
const showcaseDir = joinPath(specDir, "showcase");
const showcasePath = joinPath(showcaseDir, "index.html");
const showcaseReceiptDir = joinPath(reviewNotesDir, `${today}-showcase`);
const showcaseGrayscalePath = joinPath(showcaseReceiptDir, "grayscale.md");
const showcaseMaskedPath = joinPath(showcaseReceiptDir, "masked.md");
const showcaseConfirmationPath = joinPath(showcaseReceiptDir, "confirmation.md");
const registryPath = joinPath(componentsDir, "registry.json");
const uiIndexPath = joinPath(componentsDir, "ui-index.md");
const exceptionsPath = joinPath(componentsDir, "exceptions.md");
const retiredLedgerPath = joinPath(componentsDir, "retired-ledger.md");
const usageDocPath = joinPath(componentsDir, "README.md");
const visualReportDir = joinPath(componentsDir, "reports/visual");
const axeReportDir = joinPath(componentsDir, "reports/axe");
// 审查短说明按盲审阶段分文件落盘：Gate 4 的结构判定逐份核对 blind_context.phase。
const firstTakeNotePath = joinPath(reviewNotesDir, `${today}-blind-first-take.md`);
const counterexampleNotePath = joinPath(reviewNotesDir, `${today}-blind-counterexample.md`);
const adoptionNotePath = joinPath(reviewNotesDir, `${today}-adoption.md`);
const freshFinalNotePath = joinPath(reviewNotesDir, `${today}-fresh-final.md`);
const substituteNotePath = joinPath(reviewNotesDir, `${today}-gate4-substitute.md`);
const reviewReportSchemaPath = `${skillRoot}/schemas/review-report.schema.json`;
// 主产物：完整车道是 fresh 终审短说明，快车道是 Gate 4 替代验收短说明。
let primaryNotePath = freshFinalNotePath;

function blueprint(file: string): string {
  return `${skillRoot}/references/blueprint/${file}`;
}

// ---------------------------------------------------------------------------
// 2. 通用工具
// ---------------------------------------------------------------------------

async function readIfExists(path: string): Promise<string | null> {
  try {
    return await files.read(path);
  } catch {
    return null;
  }
}

async function loadPersona(role: string): Promise<string> {
  const commonPath = agentsMdPath(skillRoot);
  const commonRules = await readIfExists(commonPath);
  if (commonRules === null) {
    throw new Error(`缺少公共铁律文件：${commonPath}`);
  }
  const candidates = personaPathCandidates(skillRoot, role);
  for (const candidate of candidates) {
    const raw = await readIfExists(candidate);
    if (raw !== null) {
      return `${stripFrontmatter(commonRules)}\n\n${stripFrontmatter(raw)}`;
    }
  }
  throw new Error(`找不到角色文件 ${role}（已尝试：${candidates.join(" / ")}）`);
}

async function runGate(
  gate: string,
  options: { allowMajor?: boolean } = {},
): Promise<GateOutcome> {
  const args = buildGateArgs(gate, {
    skillRoot,
    targetDir,
    tier,
    mode,
    baselineRef,
    projectRoot: targetDir,
    components: gateScope,
    allowMajor: options.allowMajor,
  });
  const res = await world.run("python3", args);
  return { gate, ok: res.exitCode === 0, stdout: res.stdout, stderr: res.stderr };
}

async function runGate3WithE2E(): Promise<GateOutcome> {
  const e2e = await world.run("pnpm", ["--dir", targetDir, "test:e2e"], {
    timeoutMs: 1_800_000,
    output: { tail: 16_384 },
  });
  const gate = await runGate("3");
  if (e2e.exitCode !== 0) {
    return {
      gate: "3",
      ok: false,
      stdout: `${e2e.stdout}\n${gate.stdout}`,
      stderr: `${e2e.stderr}\n${gate.stderr}`,
    };
  }
  return gate;
}

function failureRootCause(outcome: GateOutcome): string {
  const lines = `${outcome.stderr}\n${outcome.stdout}`
    .split("\n")
    .map((line) => line.trim())
    .filter((line) => line.length > 0);
  return lines[0] ?? "unknown";
}

async function runGateWithRepair(
  gate: string,
  worker: Agent,
  targetFile: string,
  maxRounds: number,
  options: { allowMajor?: boolean } = {},
): Promise<GateOutcome> {
  let outcome = await runGate(gate, options);
  for (let round = 0; round < maxRounds && !outcome.ok; round++) {
    log(`Gate ${gate} 第 ${round + 1} 轮未通过，回传定向修复。`);
    await worker.ask(
      `确定性门禁 Gate ${gate} 未通过。请在你被分配的写范围内定向修复 ${targetFile}，` +
        "严禁通过删减需求、删除断言、弱化对比度阈值或绕开净度扫描来换取通过。修复后请重新自检。\n" +
        `门禁原始输出：\n${outcome.stdout}\n${outcome.stderr}`,
    );
    outcome = await runGate(gate, options);
  }
  return outcome;
}

function verifiedBlockingFindings(
  review: BlindReviewResult,
  confirmation: ConfirmerResult,
): BlindReviewFinding[] {
  const verified = new Set(
    confirmation.confirmations.filter((c) => c.verdict === "verified").map((c) => c.findingId),
  );
  return review.findings.filter((f) => f.severity === "blocking" && verified.has(f.id));
}

// ---------------------------------------------------------------------------
// 3. Phase Preflight（已在参数解析后执行）
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// 4. Phase 0 / Phase I0 / Phase 1 / Phase 2
// ---------------------------------------------------------------------------

let lane: Lane = "full";
let impact: ImpactResult | null = null;
let majorApproved = false;
const escalations: string[] = [];
const blockers: string[] = [];
const gatesPassed: string[] = [];
const reworkRecords: ReworkRecord[] = [];
const reviewNotes: string[] = [];
let assetsRegistered = false;

function recordEscalation(marker: string): void {
  if (!ALLOWED_ESCALATION_MARKERS.includes(marker)) {
    throw new Error(`人工拍板点不在白名单内：${marker}`);
  }
  escalations.push(marker);
}

function buildReport(status: "completed" | "exhausted" | "blocked"): WorkflowReport {
  const executed = [...gatesPassed];
  const coverage = gateCoverage(mode, lane);
  const replaced: GateReplacement[] = [];
  if (coverage.lane === "fast") {
    replaced.push({
      gate: "4",
      replaced_by: coverage.gate4Substitute ?? FAST_LANE_GATE4_SUBSTITUTE,
      evidence:
        `快车道以局部盲审 + 例外与退役自检 + registry.json / ui-index.md 零漂移替代 Gate 4，` +
        `结论写入 ${substituteNotePath}`,
    });
  }
  const notRun = coverage.skipped.filter((gate) => !executed.includes(gate));
  return buildWorkflowReport({
    status,
    mode,
    tier,
    gates_executed: executed,
    gates_not_run: notRun,
    gates_replaced: replaced,
    evidence_level: deriveEvidenceLevel(executed),
    release_scope: deriveReleaseScope(executed),
    assets: [
      { asset: "ui-spec", path: UI_SPEC_ASSET_PATH, registered: assetsRegistered },
      {
        asset: "component-library",
        path: COMPONENT_LIBRARY_ASSET_PATH,
        registered: assetsRegistered,
      },
    ],
    review_notes: reviewNotes,
    rework: reworkRecords,
    blockers,
  });
}

function recordReviewNote(path: string): void {
  const relative = path.startsWith(`${specDir}/`) ? path.slice(specDir.length + 1) : path;
  if (!reviewNotes.includes(relative)) {
    reviewNotes.push(relative);
  }
}

function assetPathBundle(): AssetPaths {
  return {
    uiSpec: UI_SPEC_ASSET_PATH,
    componentLibrary: COMPONENT_LIBRARY_ASSET_PATH,
    assetBoard: assetBoardPath,
  };
}

if (mode === "bootstrap") {
  // ---- Phase 0 (U1)：设计宪法 + 双方案人工拍板 ------------------------------
  phase("Phase 0 (U1): 设计宪法、真实不做清单与一核三投射");
  const strategistPersona = await loadPersona("design-constitution-strategist");
  const strategist = agent(`宪法战略·${runTag}`, { system: strategistPersona });

  const constitution = await strategist.ask<ConstitutionResult>(
    formatAssignment({
      id: `P0-ESC0-CONSTITUTION-DUAL-PROPOSAL-${runTag}`,
      role: "design-constitution-strategist",
      responsibility:
        `依据 ${requestFilePath} 与蓝图 U1 规范，为本次 UI 系统立宪：现实诊断、三类替代参照拆解、` +
        "真实不做清单（negative_rules 至少 3 条，每条都可审计，命中空泛词黑名单必被拦截）、" +
        "关系动词与主/补充性格、冲突退让死令、接触面清单（marketing / portal / workspace）与耦合光谱 S-1 到 S-4、" +
        "视觉参数（neutral_bias / accent_hue / elevation_strategy / radius_scale / tabular_nums）与一核三投射" +
        "（core_mechanism 的 verbal / visual / ritual 三项投射齐全）。" +
        "必须同时给出两套在核心生成机制、信息密度、中性色倾向与层次表达（细边框优先 vs 轻阴影优先）上存在实质代差的竞争方案，" +
        "并附推荐项与代价说明；严禁给出只是换主色的伪变体。" +
        "两套方案成形后，必须在本次 ask 内原生发起一次人工拍板（原生 Escalation，标记 ESC0-CONSTITUTION-DUAL-PROPOSAL），" +
        "把两套方案与推荐项交给人选择；禁止用任何替代审批手段代替人工拍板。" +
        `人工选定后把结果冻结进 ${constitutionPath}（status=frozen），并在返回值中给出 chosen 与 decisionDetail。`,
      inputs: [
        requestFilePath,
        blueprint("00-总纲与双模式架构.md"),
        blueprint("01-U1设计宪法与概念转化规范.md"),
        blueprint("05-ZCode动态工作流与门禁规范.md"),
      ],
      outputs: [constitutionPath],
      forbidden: [
        "只写 constitutionPath 一个文件，严禁顺手写 tokens/ 或组件目录",
        "严禁使用现代/简约/科技感/高级/大气一类无参照的空泛形容词",
        "严禁在未获得人工拍板前把任一方案标为 frozen",
        "严禁用文件写入、占位符或任何非原生手段代替人工拍板",
      ],
      doneWhen: [
        "constitutionPath 含 positioning.alternatives、stance.conflict_yield_rule、core_mechanism 三投射、surfaces 非空、negative_rules 至少 3 条",
        "返回值证明本次 ask 内确实发生了原生人工拍板且 decision=approved",
      ],
    }),
  );

  recordEscalation("ESC0-CONSTITUTION-DUAL-PROPOSAL");
  if (constitution.escalated !== true) {
    throw new Error(
      "Phase 0 未发生原生 Escalation：设计宪法方向必须在两套实质差异方案之间由人工拍板，禁止跳过人工确认直接冻结。",
    );
  }
  if (constitution.decision !== "approved") {
    blockers.push(`设计宪法人工拍板未通过：${constitution.decisionDetail}`);
    report({ phase: "Phase 0", status: "BLOCKED", reason: constitution.decisionDetail });
    return buildReport("blocked");
  }

  const gate0 = await runGateWithRepair("0", strategist, constitutionPath, MAX_GATE_REPAIR);
  if (!gate0.ok) {
    blockers.push(`Gate 0（U1 宪法尺）未通过：${gate0.stderr || gate0.stdout}`);
    report({ phase: "Phase 0", status: "BLOCKED", gate: "Gate 0" });
    return buildReport("blocked");
  }
  gatesPassed.push("0");
  report({
    phase: "Phase 0",
    status: "PASS",
    gate: "Gate 0",
    chosenProposal: constitution.chosen,
    proposals: constitution.proposals.map((p) => p.id),
  });

  // ---- Phase 1 (U2)：状态词典与四维 DTCG Tokens ---------------------------
  phase("Phase 1 (U2): 状态词典与四维 DTCG Tokens");
  const tokenPersona = await loadPersona("token-architect");
  const tokenAgent = agent(`Token 架构·${runTag}`, { system: tokenPersona });

  await tokenAgent.ask(
    formatAssignment({
      id: `P1-TOKENS-${runTag}`,
      role: "token-architect",
      responsibility:
        `依据已冻结的 ${constitutionPath} 与 U2 蓝图，产出 ${glossaryPath}（零修辞按钮实词化、前后台统一状态词典、` +
        "冲突场景收敛档，全局使用决策清单不超过 10 条）与 tokens/ 三层四维 DTCG 源文件：" +
        "tokens/primitive.tokens.json、tokens/semantic.light.tokens.json、tokens/semantic.dark.tokens.json、" +
        "tokens/semantic.intensity.tokens.json、tokens/semantic.density.tokens.json、tokens/component.tokens.json" +
        "（tier=scale 时另加 tokens/brands/<brand-id>.tokens.json）。" +
        "必须给出 D-S1 到 D-S5 五大子系统闭包的自检结论，并把表达强度维度命名为 intensity（严禁用 surface 表达强度）、" +
        "明暗维度命名为 mode、密度维度命名为 density。",
      inputs: [
        constitutionPath,
        blueprint("02-U2视觉语言与多维Tokens规范.md"),
        blueprint("03-U3Vue3组件架构与表面体验规范.md"),
      ],
      outputs: [glossaryPath, joinPath(specDir, "tokens/")],
      forbidden: [
        "只写 01-verbal-glossary.json 与 tokens 源文件，严禁手改 dist/tokens 编译产物",
        "严禁在 Semantic 层裸写未登记色值，严禁用 surface 表达强度或用 mode 表达接触面",
        "严禁把 Primitive 层变量直接暴露给组件消费",
      ],
      doneWhen: [
        "tokens 源文件满足 W3C DTCG 结构且引用无环",
        "Gate 1（WCAG 数学对比度加确定性编译）通过",
      ],
    }),
  );

  const gate1 = await runGateWithRepair("1", tokenAgent, glossaryPath, MAX_GATE_REPAIR);
  if (!gate1.ok) {
    blockers.push(`Gate 1（U2 Tokens 与对比度尺）未通过：${gate1.stderr || gate1.stdout}`);
    report({ phase: "Phase 1", status: "BLOCKED", gate: "Gate 1" });
    return buildReport("blocked");
  }
  const compilerCheck = await world.run(
    "python3",
    buildTokenCompilerArgs({ skillRoot, targetDir, tier, check: true }),
  );
  if (compilerCheck.exitCode !== 0) {
    blockers.push(`Token 编译产物 --check 零漂移校验失败：${compilerCheck.stderr || compilerCheck.stdout}`);
    report({ phase: "Phase 1", status: "BLOCKED", check: "token_compiler --check" });
    return buildReport("blocked");
  }
  gatesPassed.push("1");
  report({ phase: "Phase 1", status: "PASS", gate: "Gate 1" });

  // ---- Phase 2 (U2 验真)：Style Showcase 与人工确认 -----------------------
  phase("Phase 2 (U2 验真): Style Showcase 渲染与人工确认");
  const architectPersona = await loadPersona("ui-system-architect");
  const architect = agent(`样板与契约·${runTag}`, { system: architectPersona });

  const showcase = await architect.ask<ShowcaseResult>(
    formatAssignment({
      id: `P2-ESC2-STYLE-SHOWCASE-CONFIRMATION-${runTag}`,
      role: "ui-system-architect",
      responsibility:
        `依据 ${constitutionPath}、${glossaryPath} 与编译产物，产出最小化 Style Showcase：${showcasePath}，` +
        `含真实 WCAG 对比度数值、一键去色灰度预览（${showcaseGrayscalePath} 记录 P-C1 明暗层级核验结论）、` +
        `字号排版阶梯（中英混排与 tabular-nums 等宽数字）、按钮与表单控件组合、微型高密度数据表、` +
        `五类状态提示（含 unknown 未知态）、Light/Dark 与密度切换，以及遮标识别视图（${showcaseMaskedPath} 记录 P-C2 家族感核验结论）。` +
        "样板页渲染完成后，必须在本次 ask 内原生发起一次人工确认（原生 Escalation，标记 ESC2-STYLE-SHOWCASE-CONFIRMATION），" +
        "把样板截图与灰度/遮标核验结论交给人确认；人工确认结论落盘到确认回执；未获确认不得放行 U3 批量组件实现，禁止用任何替代审批手段代替人工确认。",
      inputs: [
        constitutionPath,
        glossaryPath,
        joinPath(specDir, "dist/tokens/tokens.css"),
        blueprint("02-U2视觉语言与多维Tokens规范.md"),
      ],
      outputs: [showcasePath, showcaseGrayscalePath, showcaseMaskedPath, showcaseConfirmationPath],
      forbidden: [
        "严禁在人工确认前擅自进入组件批量实现阶段",
        "严禁在样板上裸写色值或直接引用 Primitive Token",
        "严禁用文件写入、占位符或任何非原生手段代替人工确认",
      ],
      doneWhen: [
        "样板页包含灰度、遮标、双主题与五类状态提示",
        "返回值证明本次 ask 内确实发生了原生人工确认且 decision=approved",
      ],
    }),
  );

  recordEscalation("ESC2-STYLE-SHOWCASE-CONFIRMATION");
  if (showcase.escalated !== true) {
    throw new Error(
      "Phase 2 未发生原生 Escalation：视觉样板必须经人工确认，禁止未确认就进入 U3 批量组件实现。",
    );
  }
  if (showcase.decision !== "approved") {
    blockers.push(`视觉样板人工确认未通过：${showcase.decisionDetail}`);
    report({ phase: "Phase 2", status: "BLOCKED", reason: showcase.decisionDetail });
    return buildReport("blocked");
  }
  recordReviewNote(showcaseConfirmationPath);
  report({ phase: "Phase 2", status: "PASS", showcase: showcase.showcasePath });
} else {
  // ---- Phase I0 (iterate)：增量影响面解析与兼容性定级 ----------------------
  phase("Phase I0 (U4→U1/U2/U3): 增量影响面解析与兼容性定级");

  const impactArchitectPersona = await loadPersona("ui-system-architect");
  const impactArchitect = agent(`增量影响·${runTag}`, { system: impactArchitectPersona });

  impact = await impactArchitect.ask<ImpactResult>(
    formatAssignment({
      id: `P-I0-IMPACT-${runTag}`,
      role: "ui-system-architect",
      responsibility:
        `读取 ${requestFilePath}（组件缺口短说明或待转正的例外记录）、${registeredUiSpec ? joinPath(targetDir, registeredUiSpec.path) : ""} 与 ` +
        `${registeredLibrary ? joinPath(targetDir, registeredLibrary.path) : ""}，只对变更范围做影响面解析：判定本次改动属于 patch / minor / major，` +
        "并给出 tokenSemanticChange、addsComplexL3OrL4、constitutionCoreChange 三个布尔标记与 affectedComponents。" +
        "major 的判据（删改组件/Props/Events/Slots、可选改必填、收窄联合类型、修改既有 Semantic Token 语义、改写 U1 核心定位）" +
        "必须逐条列出证据；严禁把破坏性变更伪装成 minor。",
      inputs: [
        requestFilePath,
        registeredUiSpec ? joinPath(targetDir, registeredUiSpec.path) : "",
        registeredLibrary ? joinPath(targetDir, registeredLibrary.path) : "",
        blueprint("03-U3Vue3组件架构与表面体验规范.md"),
        blueprint("04-U4治理演化与资产台账规范.md"),
      ],
      outputs: ["结构化 ImpactResult 返回值（本阶段不落盘新文件）"],
      forbidden: [
        "严禁在影响面未定级前改动任何组件或 Token 文件",
        "严禁把 breaking change 降级为 patch 或 minor",
      ],
      doneWhen: ["返回可判定的 changeClass 与三个布尔标记，并列出受影响的组件清单"],
    }),
  );

  const affectedComponents = impact.affectedComponents.filter((name) =>
    COMPONENT_NAME_PATTERN.test(name),
  );
  if (affectedComponents.length > 0) {
    gateScope = affectedComponents;
  }

  const laneDecision = deriveLane({
    changeClass: impact.changeClass,
    tokenSemanticChange: impact.tokenSemanticChange,
    addsComplexL3OrL4: impact.addsComplexL3OrL4,
    constitutionCoreChange: impact.constitutionCoreChange,
  });
  lane = laneDecision.lane;
  primaryNotePath = lane === "full" ? freshFinalNotePath : substituteNotePath;

  if (laneDecision.requiresEscalation) {
    const approval = await impactArchitect.ask<EscalationOutcome>(
      formatAssignment({
        id: `P-I0-ESCI0-BREAKING-CHANGE-APPROVAL-${runTag}`,
        role: "ui-system-architect",
        responsibility:
          `本次改动被判定为不可逆的 R3 major 变更（${laneDecision.reasons.join("；")}）。` +
          "必须在本次 ask 内原生发起一次人工批准（原生 Escalation，标记 ESCI0-BREAKING-CHANGE-APPROVAL），" +
          "把改了什么、影响哪些组件、下游如何迁移完整交给人批准；禁止用任何替代审批手段代替人工批准。" +
          "人工批准后在 UI 规范目录写明破坏性变更的迁移指引。",
        inputs: [
          requestFilePath,
          componentSpecPath,
          blueprint("04-U4治理演化与资产台账规范.md"),
          blueprint("05-ZCode动态工作流与门禁规范.md"),
        ],
        outputs: ["结构化 EscalationOutcome 返回值（迁移指引写入 UI 规范目录的审查短说明）"],
        forbidden: [
          "严禁在未获人工批准前落地破坏性 API 变更",
          "严禁用文件写入、占位符或任何非原生手段代替人工批准",
        ],
        doneWhen: ["返回值证明本次 ask 内确实发生了原生人工批准且 decision=approved"],
      }),
    );
    recordEscalation("ESCI0-BREAKING-CHANGE-APPROVAL");
    if (approval.escalated !== true) {
      throw new Error("Phase I0 未发生原生 Escalation：不可逆的破坏性变更必须经人工批准升版。");
    }
    if (approval.decision !== "approved") {
      blockers.push(`破坏性变更人工批准未通过：${approval.decisionDetail}`);
      report({ phase: "Phase I0", status: "BLOCKED", reason: approval.decisionDetail });
      return buildReport("blocked");
    }
    majorApproved = true;
  }

  report({
    phase: "Phase I0",
    status: "PASS",
    lane,
    changeClass: impact.changeClass,
    majorApproved,
    reasons: laneDecision.reasons,
    affectedComponents: impact.affectedComponents,
  });

  if (impact.tokenSemanticChange === true) {
    phase("Phase 1 (U2 复算): Token 语义变更后的重新编译");
    const tokenPersona = await loadPersona("token-architect");
    const tokenAgent = agent(`Token 复算·${runTag}`, { system: tokenPersona });
    await tokenAgent.ask(
      formatAssignment({
        id: `P-I1-TOKENS-REBUILD-${runTag}`,
        role: "token-architect",
        responsibility:
          `本次迭代改动了既有 Semantic Token 语义。请在 ${glossaryPath} 与 tokens/ 源文件中同步该语义变更，` +
          "重新确认 WCAG 对比度阈值仍然达标，并说明下游迁移影响；严禁改动与本次变更无关的 Token。",
        inputs: [glossaryPath, joinPath(specDir, "tokens/"), constitutionPath],
        outputs: [glossaryPath, joinPath(specDir, "tokens/")],
        forbidden: ["严禁手改 dist/tokens 编译产物", "严禁在未复算对比度的情况下交卷"],
        doneWhen: ["Gate 1 与 token_compiler.py --check 重新通过"],
      }),
    );
    const gate1 = await runGateWithRepair("1", tokenAgent, glossaryPath, MAX_GATE_REPAIR);
    if (!gate1.ok) {
      blockers.push(`Gate 1（迭代后复算）未通过：${gate1.stderr || gate1.stdout}`);
      report({ phase: "Phase 1 (iterate 复算)", status: "BLOCKED", gate: "Gate 1" });
      return buildReport("blocked");
    }
    gatesPassed.push("1");
    report({ phase: "Phase 1 (iterate 复算)", status: "PASS", gate: "Gate 1" });
  }
}

// ---------------------------------------------------------------------------
// 5. Phase 3：组件契约（Gate 2）
// ---------------------------------------------------------------------------

phase("Phase 3 (U3 契约): 组件分层 API、表达强度衰减与五态反黑产矩阵");

const contractArchitectPersona = await loadPersona("ui-system-architect");
const contractArchitect = agent(`组件契约·${runTag}`, { system: contractArchitectPersona });

const componentSpec = await contractArchitect.ask<ComponentSpecResult>(
  formatAssignment({
    id: `P3-COMPONENT-SPEC-${runTag}`,
    role: "ui-system-architect",
    responsibility:
      `基于 ${constitutionPath}、${glossaryPath} 与本轮真实核心页反推，产出 ${componentSpecPath}：` +
      "每个组件声明 Props / Events / Slots / ARIA、完整状态矩阵（default、hover、focus-visible、active、disabled、" +
      "loading/pending、error/invalid、empty、unknown/timeout、rejection/cancel、overflow/long-text，" +
      "不适用项必须写明 not_applicable 与理由）、四角色声量说明（归属/性格/阅读/行动）与表达强度三级衰减标注。" +
      "Props 预算软上限为 L1 不超过 8 个、L3 不超过 12 个，超限必须在该组件 @rules JSDoc 写明理由与拆分计划（否则判硬违规）；" +
      "命名必须全库统一：外观用 variant、尺寸用 size、浮层显隐用 v-model:open、表达强度用 intensity、接触面用 surface、明暗用 mode、密度为 density。" +
      `本轮槽位清单：${gateScope.join("、")}；并产出黄金配方层 ${joinPath(componentsDir, "src/recipes/")}。`,
    inputs: [
      constitutionPath,
      glossaryPath,
      requestFilePath,
      blueprint("03-U3Vue3组件架构与表面体验规范.md"),
    ],
    outputs: [componentSpecPath, joinPath(componentsDir, "src/recipes/")],
    forbidden: [
      "严禁在组件契约里出现强绑定具体业务实体的页面模块",
      "严禁省略 unknown/timeout 与 rejection/cancel 状态或用 not_applicable 敷衍高后果组件",
      "严禁用 surface 表达强度或用 mode 表达接触面",
    ],
    doneWhen: ["Gate 2（组件契约与 Diff 尺）通过"],
  }),
);

const phase3Gate = mode === "iterate" ? "2-diff" : "2";
const phase3GateLabel = mode === "iterate" ? "Gate 2-Diff" : "Gate 2";
const gate2 = await runGateWithRepair(
  phase3Gate,
  contractArchitect,
  componentSpecPath,
  MAX_GATE_REPAIR,
  { allowMajor: majorApproved },
);
if (!gate2.ok) {
  blockers.push(`${phase3GateLabel}（U3 契约与 Diff 尺）未通过：${gate2.stderr || gate2.stdout}`);
  report({ phase: "Phase 3", status: "BLOCKED", gate: phase3GateLabel });
  return buildReport("blocked");
}
gatesPassed.push(phase3Gate);
report({
  phase: "Phase 3",
  status: "PASS",
  gate: phase3GateLabel,
  components: componentSpec.componentNames,
  recipes: componentSpec.recipes,
});

// ---------------------------------------------------------------------------
// 6. Phase 4：组件并行实现 ∥ 独立测试编写
// ---------------------------------------------------------------------------

phase("Phase 4 (U3 实现): 组件并行实现与独立测试编写");

const builderPersona = await loadPersona("component-builder");
const testerPersona = await loadPersona("test-builder");

const buildOutcomes = await Promise.allSettled(
  gateScope.map(async (name) => {
    const builder = agent(`组件实现·${name}·${runTag}`, { system: builderPersona });
    const tester = agent(`测试编写·${name}·${runTag}`, { system: testerPersona });
    const componentDir = joinPath(componentsDir, `src/components/${name}`);
    await Promise.all([
      builder.ask(
        formatAssignment({
          id: `P4-IMPL-${name}-${runTag}`,
          role: "component-builder",
          responsibility:
            `按 ${componentSpecPath} 中的契约实现组件 ${name}，写入 ${componentDir}/（${name}.vue、` +
            `${name}.meta.json 可选、${name}.stories.ts 作为最小可运行示例与灌测用例）。` +
            "必须使用 script setup 与 lang=ts，严格三契约（defineProps/defineEmits/defineSlots），" +
            "组件内部类名合并只走 cn() 三段式（baseAndVariant, externalClass, protectedStates），" +
            "状态类一律消费 Semantic Token（严禁裸 hex 色值或 rgb/hsl 函数、严禁 Primitive 直用、严禁 Tailwind 任意值逃逸），" +
            "严禁在组件内发起网络请求或读写业务 Store，顶部写清 @useWhen / @avoidWhen / @rules 三行决策 JSDoc。",
          inputs: [
            componentSpecPath,
            joinPath(specDir, "dist/tokens/tokens.css"),
            blueprint("03-U3Vue3组件架构与表面体验规范.md"),
          ],
          outputs: [`${componentDir}/${name}.vue`, `${componentDir}/${name}.stories.ts`],
          forbidden: [
            `严禁写出 ${componentDir}/ 之外的任何文件（本批次的公共出口由串行收口阶段统一处理）`,
            "严禁裸写色值、Primitive 直用、Tailwind 任意值逃逸、deep 穿透与 important 覆盖",
            "严禁在组件内发起 fetch/axios 或读写业务 Store",
          ],
          doneWhen: ["组件源码与故事文件落盘，且满足样式净度与三行决策 JSDoc 要求"],
        }),
      ),
      tester.ask(
        formatAssignment({
          id: `P4-TEST-${name}-${runTag}`,
          role: "test-builder",
          responsibility:
            `在独立上下文依据 ${componentSpecPath} 为组件 ${name} 编写测试：Vitest 单元测试（Props/Events/Slots 契约、` +
            "五态反黑产断言，尤其 unknown/timeout 禁止播放成功动效与诱导重试、rejection/cancel 与确认按钮同屏等权）、" +
            "键盘可达与 ARIA 契约用例，以及三料破坏性灌测（超长多条件 / 极短无图 / 320px 窄屏加 Dark 主题）与 axe-core 扫描用例，" +
            `断言零横向溢出、零 Console/Page Error、axe-core 零 critical/serious 违规。测试文件写入 ${componentDir}/${name}.test.ts 与 ` +
            `${joinPath(targetDir, `tests/e2e/${name}.spec.ts`)}。本阶段只编写测试，不运行测试、不生成报告；公共导出由并行批次后的串行收口阶段完成，Phase 5 统一运行 typecheck、Vitest、Playwright 与 axe 并产出 ${visualReportDir}/ 与 ${axeReportDir}/ 证据。`,
          inputs: [componentSpecPath, joinPath(specDir, "dist/tokens/tokens.css")],
          outputs: [
            `${componentDir}/${name}.test.ts`,
            joinPath(targetDir, `tests/e2e/${name}.spec.ts`),
          ],
          forbidden: [
            "严禁修改组件实现源码（本角色只写测试文件）",
            "严禁修改 src/index.ts 或公共出口；导出由串行收口阶段统一处理",
            "严禁在本阶段运行测试或生成灌测报告；统一执行属于 Phase 5",
            "严禁依据组件内部实现细节编写断言，只能依据公开契约与公开入口",
            "严禁删减用例或放宽断言阈值换取通过",
          ],
          doneWhen: ["测试与灌测用例齐备，且覆盖五态反黑产与三料破坏性冲击"],
        }),
      ),
    ]);
    return name;
  }),
);

const buildFailures = buildOutcomes
  .map((outcome, index) => ({ outcome, index }))
  .filter((item) => item.outcome.status === "rejected")
  .map(
    (item) =>
      `${gateScope[item.index] ?? item.index}: ${String((item.outcome as PromiseRejectedResult).reason)}`,
  );
if (buildFailures.length > 0) {
  throw new Error(`Phase 4 组件并行实现分支失败：\n${buildFailures.join("\n")}`);
}

// 公共出口串行收口：src/index.ts、src/lib/cn.ts 与组件库用法说明。
const exporter = agent(`公共出口收口·${runTag}`, { system: builderPersona });
await exporter.ask(
  formatAssignment({
    id: `P4-EXPORT-${runTag}`,
    role: "component-builder",
    responsibility:
      `并行批次已完成，现在串行收口公共出口：写 ${joinPath(componentsDir, "src/lib/cn.ts")}（cn() 唯一实现，` +
      `clsx 加 tailwind-merge）、${joinPath(componentsDir, "src/index.ts")}（唯一总入口导出）与 ${usageDocPath}` +
      "（组件库用法说明：每个组件何时用、何时不用、组合范式与三行例外登记入口）。",
    inputs: [componentSpecPath, joinPath(componentsDir, "src/components/")],
    outputs: [
      joinPath(componentsDir, "src/lib/cn.ts"),
      joinPath(componentsDir, "src/index.ts"),
      usageDocPath,
    ],
    forbidden: [
      "严禁在此阶段修改任何组件实现源码",
      "严禁在组件库目录保留第二份 tokens/ 或 dist/tokens/ 拷贝件",
    ],
    doneWhen: ["cn() 唯一实现、总入口导出与用法说明齐备"],
  }),
);
report({
  phase: "Phase 4",
  status: "PASS",
  components: gateScope,
  surfaceShells: expansion.surfaceShells,
});

// ---------------------------------------------------------------------------
// 7. Phase 5：硬门禁（Gate 3）
// ---------------------------------------------------------------------------

phase("Phase 5 (U3 硬门禁): 样式净度、单测、三料破坏性灌测与 A11y");

// Phase 5 先真实运行 Playwright 三料灌测与 axe-core 生成证据，再执行 Gate 3：
// validate_ui_gates.py 负责样式净度、组件目录、pnpm typecheck / test:unit，
// 并复核 reports/visual 截图与 reports/axe 报告（含 critical/serious 违规判定）。
let gate3Attempts = 1;
let gate3 = await runGate3WithE2E();
let previousGate3RootCause = failureRootCause(gate3);
let gate3CircuitBroken = false;
for (let round = 0; round < MAX_GATE3_REWORK && !gate3.ok; round++) {
  log(`Gate 3 第 ${round + 1} 轮未通过，回传定向返工（上限 ${MAX_GATE3_REWORK} 轮）。`);
  const repairBuilder = agent(`门禁返工-r${round + 1}·${runTag}`, { system: builderPersona });
  const repairTester = agent(`测试返工-r${round + 1}·${runTag}`, { system: testerPersona });
  await repairBuilder.ask(
    `Gate 3（样式净度 / typecheck / 灌测 / axe-core）未通过。请在 ${componentsDir}/ 内定向修复实现问题，` +
      "严禁通过删减状态、弱化对比度阈值、删掉 axe 断言或绕开静态扫描换取通过。\n" +
      `门禁原始输出：\n${gate3.stdout}\n${gate3.stderr}`,
  );
  await repairTester.ask(
    "实现侧已完成本轮定向修复。请处理仍属于测试文件、测试夹具或测试工程配置的失败：" +
      "可修正 *.test.ts、tests/e2e/*.spec.ts、vitest.config.ts、playwright.config.ts，以及 package.json/lockfile 中仅与测试依赖和测试脚本相关的项；" +
      "严禁修改组件实现、公共导出、注册表、样式或 Token，严禁删除用例或放宽断言。若实现侧阻塞仍未解除，请如实返回而不要绕过公开入口。\n" +
      `门禁原始输出：\n${gate3.stdout}\n${gate3.stderr}`,
  );
  gate3Attempts += 1;
  gate3 = await runGate3WithE2E();
  const currentRootCause = failureRootCause(gate3);
  if (!gate3.ok && currentRootCause === previousGate3RootCause) {
    gate3CircuitBroken = true;
    break;
  }
  previousGate3RootCause = currentRootCause;
}
if (!gate3.ok) {
  blockers.push(
    `Gate 3 在 ${gate3Attempts - 1} 轮定向返工后仍未通过${gate3CircuitBroken ? "（同根因连续两轮，已熔断）" : ""}：${failureRootCause(gate3)}`,
  );
  if (gate3Attempts > 1) {
    reworkRecords.push({
      phase: "P5",
      attempts: gate3Attempts,
      limit: MAX_GATE3_REWORK + 1,
      root_cause: failureRootCause(gate3),
      circuit_broken: gate3CircuitBroken,
    });
  }
  report({ phase: "Phase 5", status: "EXHAUSTED", gate: "Gate 3", attempts: gate3Attempts });
  return buildReport("exhausted");
}
gatesPassed.push("3");
if (gate3Attempts > 1) {
  reworkRecords.push({
    phase: "P5",
    attempts: gate3Attempts,
    limit: MAX_GATE3_REWORK + 1,
    root_cause: null,
    circuit_broken: false,
  });
}
report({ phase: "Phase 5", status: "PASS", gate: "Gate 3", reworkBudget: MAX_GATE3_REWORK });

// ---------------------------------------------------------------------------
// 8. Phase 6：双阶段盲审 → confirmer 复现 → 定向修复 → fresh 终审
// ---------------------------------------------------------------------------

phase("Phase 6 (U4 独立验真): 双阶段盲审、confirmer 复现与 fresh 终审");

const reviewerPersona = await loadPersona("blind-design-reviewer");
const confirmerPersona = await loadPersona("confirmer");

const blindScope = gateScope;

async function runFirstTake(reviewer: Agent, round: number, scope: string[]): Promise<BlindReviewResult> {
  return reviewer.ask<BlindReviewResult>(
    formatAssignment({
      id: `P6-BLIND-FIRST-TAKE-r${round}-${runTag}`,
      role: "blind-design-reviewer",
      responsibility:
        `执行盲审第一阶段（无题解独立感知）。只看渲染产物：${visualReportDir}/ 下的截图、${axeReportDir}/ 下的扫描报告、` +
        `Showcase 渲染页与可交互预览，对范围 ${scope.join("、")} 独立记录三项观察：` +
        "① 0.1s 到 1s 第一眼层级（去色与正常视角下主次区域、按钮权重与状态色是否一眼分明）；" +
        "② 1s 到 3s 遮标家族感（遮掉项目名后各组件是否像同一家族、会不会撞脸无关默认库）；" +
        "③ 3s 之后零解释理解（高后果确认弹窗的按钮文案、前置条件与未知态提示是否产生歧义或诱导误触）。" +
        "本阶段严禁读取宪法、组件契约与作者说明，把无题解首感原样写进 firstTakeRecord。" +
        `把结构化报告写入 ${firstTakeNotePath}：Markdown 内嵌一个 json 代码块，blind_context.phase 填 "first_take"、` +
        `read_author_explanation 与 read_source_code 必须为 false、independent_context 如实填写；` +
        "findings 每条含 severity / where / what / evidence / status，evidence_level 只能取 L-Complete 或 E-Complete。",
      inputs: [visualReportDir, axeReportDir, showcasePath, reviewReportSchemaPath],
      outputs: [firstTakeNotePath, "结构化 BlindReviewResult 返回值（阶段一记录）"],
      forbidden: [
        "严禁读取 00-design-constitution.json、02-component-spec.json 与任何作者说明",
        "严禁修改组件源码、Token 与作者说明；只允许写本轮审查短说明",
        "严禁用作者解释替代自己的首感判断",
      ],
      doneWhen: ["返回第一阶段无题解观察记录与初步 Finding 列表"],
    }),
  );
}

async function runCounterexample(
  reviewer: Agent,
  round: number,
  scope: string[],
): Promise<BlindReviewResult> {
  return reviewer.ask<BlindReviewResult>(
    formatAssignment({
      id: `P6-BLIND-COUNTEREXAMPLE-r${round}-${runTag}`,
      role: "blind-design-reviewer",
      responsibility:
        `执行盲审第二阶段（还原推导与最强反例核验）。现在才读取 ${constitutionPath} 与 ${componentSpecPath}，` +
        `逐条核对范围 ${scope.join("、")} 的视觉与交互实现是否忠于 U1 负向禁令与一核三投射：` +
        "对每个硬门槛构造最强反例（长条款截断、320px 窄屏、弱网未知态假成功、拒绝入口被藏、状态只靠颜色表达等），" +
        "把成立的阻塞级 Finding 写清证据与修复指引。" +
        `把结构化报告写入 ${counterexampleNotePath}：Markdown 内嵌一个 json 代码块，blind_context.phase 填 "trace_counterexample"、` +
        `read_author_explanation 与 read_source_code 如实填 true；findings 的 status 初始为 open 或 verified（交由 confirmer 复现定性）。`,
      inputs: [constitutionPath, componentSpecPath, visualReportDir, axeReportDir, reviewReportSchemaPath],
      outputs: [counterexampleNotePath, "结构化 BlindReviewResult 返回值（阶段二 Finding 列表）"],
      forbidden: [
        "严禁修改组件源码、Token 与作者说明；只允许写本轮审查短说明",
        "严禁只给笼统评价，每条 Finding 必须带可复现证据与修复指引",
      ],
      doneWhen: ["返回逐条可复现的 Finding 列表并给出 PASS 或 FAIL"],
    }),
  );
}

async function runConfirmer(round: number): Promise<ConfirmerResult> {
  const confirmer = agent(`缺陷复现-r${round}·${runTag}`, { system: confirmerPersona });
  return confirmer.ask<ConfirmerResult>(
    formatAssignment({
      id: `P6-CONFIRM-r${round}-${runTag}`,
      role: "confirmer",
      responsibility:
        "在全新上下文里独立复现本轮盲审报告中的全部阻塞级 Finding，逐条判定 verified（缺陷属实）或 unconfirmed（无法复现），" +
        "并给出复现依据。严禁修复代码、严禁静默删除 Finding。",
      inputs: [counterexampleNotePath, componentSpecPath, visualReportDir, axeReportDir],
      outputs: ["结构化 ConfirmerResult 返回值"],
      forbidden: [
        "严格只读：严禁修改任何文件",
        "严禁把未经复现的 Finding 判为 verified，严禁删除未复现项",
      ],
      doneWhen: ["每条阻塞级 Finding 都有 verified 或 unconfirmed 结论与复现依据"],
    }),
  );
}

const reviewer = agent(`盲审首感·${runTag}`, { system: reviewerPersona });
let firstTake = await runFirstTake(reviewer, 1, blindScope);
recordReviewNote(firstTakeNotePath);
let counterexample = await runCounterexample(reviewer, 1, blindScope);
recordReviewNote(counterexampleNotePath);
let confirmation = await runConfirmer(1);
let pendingFixes = verifiedBlockingFindings(counterexample, confirmation);
let blindRounds = 1;
let blindCircuitBroken = false;
let previousBlockingIds = "";

while (pendingFixes.length > 0 && blindRounds <= MAX_BLIND_REWORK) {
  const round = blindRounds + 1;
  log(`盲审阻塞 Finding 未清零，进入第 ${blindRounds} 轮定向修复（上限 ${MAX_BLIND_REWORK} 轮）。`);
  const fixer = agent(`盲审返工-r${round}·${runTag}`, { system: builderPersona });
  await fixer.ask(
    "以下盲审阻塞 Finding 已经独立复现坐实，请在组件库写范围内定向修复，严禁削弱对比度、删状态或删断言规避问题：\n" +
      pendingFixes
        .map((f) => `- [${f.id}] ${f.statement}\n  证据：${f.evidence}\n  修复指引：${f.fixInstruction}`)
        .join("\n"),
  );
  const reReviewer = agent(`盲审复核-r${round}·${runTag}`, { system: reviewerPersona });
  firstTake = await runFirstTake(reReviewer, round, blindScope);
  recordReviewNote(firstTakeNotePath);
  counterexample = await runCounterexample(reReviewer, round, blindScope);
  recordReviewNote(counterexampleNotePath);
  confirmation = await runConfirmer(round);
  pendingFixes = verifiedBlockingFindings(counterexample, confirmation);
  const currentBlockingIds = pendingFixes.map((finding) => finding.id).sort().join("|");
  blindRounds = round;
  if (currentBlockingIds.length > 0 && currentBlockingIds === previousBlockingIds) {
    blindCircuitBroken = true;
    break;
  }
  previousBlockingIds = currentBlockingIds;
}

if (blindRounds > 1) {
  reworkRecords.push({
    phase: "P6",
    attempts: blindRounds,
    limit: MAX_BLIND_REWORK + 1,
    root_cause: pendingFixes.length > 0 ? pendingFixes.map((f) => f.id).join(", ") : null,
    circuit_broken: blindCircuitBroken,
  });
}

if (pendingFixes.length > 0) {
  blockers.push(
    `盲审阻塞 Finding 在 ${MAX_BLIND_REWORK} 轮返工后仍未清零：${pendingFixes.map((f) => f.id).join(", ")}`,
  );
  report({ phase: "Phase 6", status: "EXHAUSTED", blocking: pendingFixes.map((f) => f.id) });
  return buildReport("exhausted");
}

if (lane === "full") {
  // fresh 终审：由未看过旧稿的新实例签收，其上下文不得包含前几轮盲审记录。
  const freshFinal = agent(`盲审终验·fresh·${runTag}`, { system: reviewerPersona });
  const finalVerdict = await freshFinal.ask<BlindReviewResult>(
    formatAssignment({
      id: `P6-FRESH-FINAL-${runTag}`,
      role: "blind-design-reviewer",
      responsibility:
        `你是未看过前几轮盲审记录的新实例，执行终审签收。只依据当前产物（${constitutionPath}、${componentSpecPath}、` +
        `${visualReportDir}/、${axeReportDir}/）独立判断是否还存在阻塞问题。` +
        `结论写入 ${freshFinalNotePath}：Markdown 正文可另附人读说明，但必须内嵌一个 json 代码块，` +
        `其内容严格符合 ${reviewReportSchemaPath} 的审查报告契约：` +
        `stage 填 "P6"；blind_context.phase 填 "fresh_final"、instance_label 填“盲审终验·fresh”、` +
        `read_author_explanation 与 read_source_code 如实填 true、independent_context 必须为 true；` +
        `findings 每条含 severity / where / what / evidence / status，且阻塞级 Finding 的 status 必须是 fixed、waived 或 unconfirmed；` +
        `blocking 填尚未关闭的阻塞项数量（应为 0）；evidence_level 只能取 L-Complete 或 E-Complete（不得手工拔高，也不得写第三种写法）。` +
        "若仍存在未关闭的阻塞级问题，必须如实以 open 记录并返回 FAIL，绝不允许签收 PASS。" +
        "严禁把上一轮的 Finding 记录当作既定结论照抄。",
      inputs: [constitutionPath, componentSpecPath, visualReportDir, axeReportDir, reviewReportSchemaPath],
      outputs: [freshFinalNotePath],
      forbidden: [
        "严禁读取前几轮盲审报告与复现记录（避免确认偏误）",
        "严禁修改除审查短说明以外的任何文件",
        "严禁在仍有阻塞问题时签收 PASS",
      ],
      doneWhen: ["返回明确的 PASS 或 FAIL 结论，并把实例标签与结论写入审查短说明"],
    }),
  );
  recordReviewNote(freshFinalNotePath);
  if (finalVerdict.status !== "PASS") {
    blockers.push(`fresh 终审未通过：${finalVerdict.findings.map((f) => f.id).join(", ")}`);
    report({ phase: "Phase 6", status: "BLOCKED", reason: "fresh 终审未通过" });
    return buildReport("blocked");
  }
  report({ phase: "Phase 6", status: "PASS", freshFinal: "盲审终验·fresh", rounds: blindRounds });
} else {
  report({ phase: "Phase 6", status: "PASS", lane: "fast", rounds: blindRounds });
}

// ---------------------------------------------------------------------------
// 9. Phase 7：治理发布（非原作者盲测、Gate 4/5、看板登记）
// ---------------------------------------------------------------------------

phase("Phase 7 (U4 治理发布): 非原作者盲测、六态结算与看板登记");

const librarianPersona = await loadPersona("ui-librarian");
const librarian = agent(`驻守顾问·${runTag}`, { system: librarianPersona });

const selfCheck = await librarian.ask<LibrarianSelfCheck>(
  formatAssignment({
    id: `P7-LIBRARIAN-SELFCHECK-${runTag}`,
    role: "ui-librarian",
    responsibility:
      `作为驻守组件库的只读顾问，执行例外与退役自检：核对 ${exceptionsPath} 的 3 行例外探针是否超期（超期例外已转正或归档）、` +
      `核对 ${retiredLedgerPath} 中已归档组件是否留有墓碑、已废弃组件是否已从 ${registryPath} 与 ${uiIndexPath} 隐身、` +
      `并核对 ${registryPath} / ${uiIndexPath} 与源码零漂移（--check）。` +
      "同时给出 0 阶指针与 1 阶检索（ui_search / ui_get）与 2 阶顾问能力的就绪结论，以及本次是否仍存在需要下游登记的例外缺口。",
    inputs: [
      exceptionsPath,
      retiredLedgerPath,
      registryPath,
      uiIndexPath,
      componentSpecPath,
      blueprint("04-U4治理演化与资产台账规范.md"),
    ],
    outputs: ["结构化 LibrarianSelfCheck 返回值（必要时更新 exceptions.md 与 retired-ledger.md）"],
    forbidden: [
      "严禁修改组件实现源码或 Token 文件",
      "严禁把已废弃组件重新放回默认检索结果",
      "严禁删除已归档组件的墓碑记录",
    ],
    doneWhen: ["例外、退役与检索隐身三项自检结论齐备且与实际文件一致"],
  }),
);

if (lane === "full") {
  // 完整车道：非原作者消费盲测 + Gate 4。
  const adoptionPersona = await loadPersona("adoption-verifier");
  const adoptionVerifier = agent(`消费盲测·${runTag}`, { system: adoptionPersona });
  const adoption = await adoptionVerifier.ask<AdoptionResult>(
    formatAssignment({
      id: `P7-ADOPTION-${runTag}`,
      role: "adoption-verifier",
      responsibility:
        `执行非原作者消费盲测：只读 ${registryPath}、${uiIndexPath}、${usageDocPath} 与编译后的 Token，` +
        "严禁阅读组件内部实现源码；仅凭目录里的用法说明组装一页包含复杂表单与表格的真实样例页，" +
        "验证能否正确选型、正确组合、正确配出合规样式。若说明不足以正确选用组件，必须如实报出文档与 API 盲区。" +
        `结论写入 ${adoptionNotePath}：Markdown 正文可另附人读说明，但必须内嵌一个 json 代码块，` +
        `其内容严格符合 ${reviewReportSchemaPath} 的审查报告契约：` +
        `stage 填 "P7"，blind_context.phase 填 "adoption"、instance_label 如实填写、read_author_explanation 与 read_source_code 必须为 false、` +
        `independent_context 必须为 true，findings 逐条含 severity / where / what / evidence / status，` +
        `blocking 填尚未关闭的阻塞项数量，evidence_level 只能取 L-Complete 或 E-Complete。`,
      inputs: [
        registryPath,
        uiIndexPath,
        usageDocPath,
        joinPath(specDir, "dist/tokens/tokens.css"),
        reviewReportSchemaPath,
      ],
      outputs: [adoptionNotePath],
      forbidden: ["严禁读取组件内部实现源码", "严禁在无法完成选型时给出 PASS"],
      doneWhen: ["返回 PASS 或 FAIL 与具体盲区清单，并写入审查短说明"],
    }),
  );
  recordReviewNote(adoptionNotePath);
  if (adoption.status !== "PASS") {
    blockers.push(`非原作者消费盲测未通过：${adoption.blockers.join("；")}`);
    report({ phase: "Phase 7", status: "BLOCKED", reason: "消费盲测未通过" });
    return buildReport("blocked");
  }

  const gate4 = await runGate("4");
  if (!gate4.ok) {
    blockers.push(`Gate 4（U4 状态机、检索与退役尺）未通过：${gate4.stderr || gate4.stdout}`);
    report({ phase: "Phase 7", status: "BLOCKED", gate: "Gate 4" });
    return buildReport("blocked");
  }
  gatesPassed.push("4");
  report({ phase: "Phase 7", status: "PASS", gate: "Gate 4", adoption: "PASS" });
} else {
  // 快车道：Gate 4 由替代验收承担，结论写入审查短说明。
  const substituteNote = await agent(
    `替代验收记录·${runTag}`,
    { system: reviewerPersona },
  ).ask<BlindReviewResult>(
    formatAssignment({
      id: `P7-GATE4-SUBSTITUTE-${runTag}`,
      role: "blind-design-reviewer",
      responsibility:
        "本轮走轻量快车道，Gate 4 由替代验收承担。请把以下三项结论如实写入审查短说明：" +
        "① 局部盲审结论（必须含无题解第一阶段记录）与阻塞项处理结果；" +
        "② 驻守顾问自检结论（exceptions.md 超期例外已转正或归档、retired-ledger.md 墓碑齐备、废弃组件已从默认检索隐身）；" +
        "③ registry.json / ui-index.md 的 --check 零漂移结论。" +
        "同时如实列出本次实际执行的确定性门禁子集，不得声称全量门禁一次性通过。" +
        `报告须写入 ${substituteNotePath}，以内嵌 json 代码块交付并严格符合 ${reviewReportSchemaPath} 的契约：stage 填 "P7"；` +
        `blind_context.phase 填 "first_take"（本轮局部盲审的无题解第一阶段）、read_author_explanation 与 read_source_code 必须为 false；` +
        "gates_executed 只列本次真正执行过的门禁；" +
        "gate_replacements 里写一条 gate 为 Gate 4、replaced_by 写替代验收方式、evidence 写三项替代验收结论；" +
        "evidence_level 只能取 L-Complete 或 E-Complete。",
      inputs: [
        substituteNotePath,
        registryPath,
        uiIndexPath,
        exceptionsPath,
        retiredLedgerPath,
        reviewReportSchemaPath,
        `第一阶段无题解记录：${firstTake.firstTakeRecord}`,
        `驻守顾问自检结论：${selfCheck.summary}`,
      ],
      outputs: [substituteNotePath],
      forbidden: [
        "严禁在审查短说明里声称未执行的门禁已通过",
        "严禁修改组件实现源码",
      ],
      doneWhen: ["审查短说明写明三项替代验收结论与实际执行的门禁子集"],
    }),
  );
  recordReviewNote(substituteNotePath);
  report({
    phase: "Phase 7",
    status: "PASS",
    gate: "Gate 4（替代验收）",
    substitute: substituteNote.status,
  });
}

// 资产看板必须先登记，Gate 5 才能复核两行、目录与证据文件。
const uiSpecRegister = await world.run(
  "python3",
  buildAssetBoardArgs({
    skillRoot,
    projectRoot: targetDir,
    asset: UI_SPEC_ASSET_ID,
    summary: "Design constitution, visual language, and tokens",
    path: UI_SPEC_ASSET_PATH,
  }),
);
if (uiSpecRegister.exitCode !== 0) {
  blockers.push(`ui-spec 登记失败：${uiSpecRegister.stderr || uiSpecRegister.stdout}`);
  report({ phase: "Phase 7", status: "BLOCKED", reason: "ui-spec 登记失败" });
  return buildReport("blocked");
}
const libraryRegister = await world.run(
  "python3",
  buildAssetBoardArgs({
    skillRoot,
    projectRoot: targetDir,
    asset: COMPONENT_LIBRARY_ASSET_ID,
    summary: "Vue 3 components and usage",
    path: COMPONENT_LIBRARY_ASSET_PATH,
  }),
);
if (libraryRegister.exitCode !== 0) {
  blockers.push(`component-library 登记失败：${libraryRegister.stderr || libraryRegister.stdout}`);
  report({ phase: "Phase 7", status: "BLOCKED", reason: "component-library 登记失败" });
  return buildReport("blocked");
}
assetsRegistered = true;

// Gate 5：发布一致尺（所有车道必跑，不可豁免）。
const gate5 = await runGate("5");
if (!gate5.ok) {
  blockers.push(`Gate 5（U4 发布一致尺）未通过：${gate5.stderr || gate5.stdout}`);
  report({ phase: "Phase 7", status: "BLOCKED", gate: "Gate 5" });
  return buildReport("blocked");
}
gatesPassed.push("5");

// ---------------------------------------------------------------------------
// 10. 产物发布与最终报告
// ---------------------------------------------------------------------------

await artifact.file("ui-p0-constitution", constitutionPath, {
  title: `UI 设计宪法（${tier}）`,
  description: "U1 冻结契约：定位取舍、真实不做清单与一核三投射。",
});
await artifact.file("ui-p3-component-spec", componentSpecPath, {
  title: "U3 组件契约与全状态矩阵",
  description: "Props / Events / Slots / ARIA、表达强度衰减与五态反黑产矩阵。",
});
await artifact.file("ui-p7-assets-board", assetBoardPath, {
  title: "项目资产看板",
  description: "已登记 ui-spec 与 component-library 两行。",
});
if (await readIfExists(showcasePath) !== null) {
  await artifact.file("ui-p2-showcase", showcasePath, {
    title: `Style Showcase 样板页（${today}）`,
    description: "去色灰度、遮标家族感、双主题与密度切换的视觉样板，人工确认回执见 review-notes。",
  });
}
await artifact.file("ui-p6-review-notes", primaryNotePath, {
  title: `UI 设计审查短说明（${today}）`,
  description: "双阶段盲审记录、复现结论、证据等级与本轮实际执行的确定性门禁子集。",
  primary: true,
});

const coverage = gateCoverage(mode, lane);
const gateWording = formatGateCoverage(coverage);
if (containsFullGreenClaim(gateWording)) {
  throw new Error("门禁口径检查失败：交付说明出现了越权的全量门禁表述。");
}

report({
  phase: "Workflow",
  status: "COMPLETED",
  mode,
  tier,
  lane,
  gatesExecuted: coverage.executed,
  gatesSkipped: coverage.skipped,
  gate4Substitute: coverage.gate4Substitute,
  escalations,
  evidenceLevel: deriveEvidenceLevel(coverage.executed),
  releaseScope: deriveReleaseScope(coverage.executed),
  gateWording,
});

return buildReport("completed");
