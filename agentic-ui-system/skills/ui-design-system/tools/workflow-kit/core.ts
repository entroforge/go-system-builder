// Pure TypeScript core for the agentic-ui-system ZCode dynamic workflow.
//
// No I/O, no ZCode facade access: every export here is deterministic and unit-testable.
// `tools/workflow-kit/build.py` inlines this file (with the `export ` keyword stripped)
// into the visible `workflows/ui-design-system.dwf.ts` (or the target project's
// `.zcode/workflows/ui-design-system.dwf.ts` after installation), so this file must stay free of
// imports/exports side effects and must never touch `args`, `files`, `world` or `agent`.
//
// Authority: blueprint/00 (dual mode × tier), blueprint/03 (L0–L4 slots, tier filling),
// blueprint/04 (R1/R2/R3 governance, evidence levels), blueprint/05 (Gate 0~5, lane split).

export type WorkflowMode = "bootstrap" | "iterate";
export type Tier = "mvb" | "standard" | "scale";
export type Lane = "full" | "fast";
export type ChangeClass = "patch" | "minor" | "major";
export type Reversibility = "R1" | "R2" | "R3";
/** 证据等级严格对齐 schemas/review-report.schema.json 的 evidence_level 枚举（两值）。 */
export type EvidenceLevel = "L-Complete" | "E-Complete";
/** 发布范围：Internal 表示内部实证闭合，尚未经过真实终端用户线上数据验证。 */
export type ReleaseScope = "internal" | "public";

// --------------------------------------------------------------------------- //
// Persona / Assignment helpers
// --------------------------------------------------------------------------- //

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
  const lines: string[] = [
    `# Assignment: ${a.id}`,
    `- Role: ${a.role}`,
    `- Responsibility: ${a.responsibility}`,
    "",
    "## Inputs (请使用你的文件工具自行读取)",
    ...a.inputs.filter((p) => p.trim().length > 0).map((p) => `- ${p}`),
    "",
    "## Expected Outputs",
    ...a.outputs.map((p) => `- ${p}`),
    "",
    "## Forbidden Actions",
    ...a.forbidden.map((f) => `- ${f}`),
    "",
    "## Done When",
    ...a.doneWhen.map((d) => `- ${d}`),
  ];
  return lines.join("\n");
}

/** Resolve the shared rules file explicitly injected into every persona. */
export function agentsMdPath(skillRoot: string): string {
  const root = assertSkillRoot(skillRoot);
  return `${root}/references/agents-md.md`;
}

/** Persona files live only inside the installed skill package. */
export function personaPathCandidates(skillRoot: string, role: string): string[] {
  const root = assertSkillRoot(skillRoot);
  return [`${root}/references/personas/${role}.md`];
}

// --------------------------------------------------------------------------- //
// Tier expansion: 6 (mvb) / 12 (standard) / 15 + L4 shells (scale)
// --------------------------------------------------------------------------- //

/** 15 个生存基线槽位（动作与输入 5 + 信息与容器 4 + 浮层与确认 3 + 反馈与五态 3）。 */
export const BASELINE_SLOTS: readonly string[] = [
  "UiButton",
  "UiInput",
  "UiSelect",
  "UiCheckbox",
  "UiFormField",
  "UiCard",
  "UiBadge",
  "UiTable",
  "UiTabs",
  "UiConfirmDialog",
  "UiDrawer",
  "UiDropdown",
  "UiAlert",
  "UiEmptyState",
  "UiSkeleton",
];

/** mvb 生死节点 ⑥ 的 6 个核心组件（15 槽位的子集）。 */
export const MVB_COMPONENTS: readonly string[] = [
  "UiButton",
  "UiInput",
  "UiCard",
  "UiBadge",
  "UiAlert",
  "UiEmptyState",
];

/** standard 档填 12 个槽位（15 槽位中扣除 UiDrawer / UiDropdown / UiSkeleton）。 */
export const STANDARD_COMPONENTS: readonly string[] = [
  "UiButton",
  "UiInput",
  "UiSelect",
  "UiCheckbox",
  "UiFormField",
  "UiCard",
  "UiBadge",
  "UiTable",
  "UiTabs",
  "UiConfirmDialog",
  "UiAlert",
  "UiEmptyState",
];

/** scale 档填满 15 个槽位，并追加 L4 表面布局壳。 */
export const SCALE_COMPONENTS: readonly string[] = BASELINE_SLOTS;

/** L4 表面布局壳（scale 档追加；只接收插槽与通用配置）。 */
export const SURFACE_SHELLS: readonly string[] = [
  "UiPageHeader",
  "UiFilterBar",
  "UiDetailSection",
  "UiSplitWorkbench",
  "UiHeroThreshold",
];

export const KNOWN_COMPONENTS: readonly string[] = Array.from(
  new Set([...BASELINE_SLOTS, ...SURFACE_SHELLS]),
);

export interface TierExpansion {
  tier: Tier;
  /** 组件槽位（Gate 2 / Gate 3 的检查对象之一） */
  components: string[];
  /** L4 表面布局壳（仅 scale 档） */
  surfaceShells: string[];
  /** Gate 2 / Gate 3 的完整检查范围 */
  gateScope: string[];
  /** 已填槽位数 */
  slotCount: number;
  /** 接触面耦合光谱激活等级数（S-1 ~ S-4） */
  couplingLevels: number;
  /** 声明支持的主题 */
  themes: string[];
  /** 编译期是否清空 Tailwind 默认色板（--color-*: initial;） */
  defaultPaletteCleared: boolean;
  /** 是否产出多品牌覆写 tokens（tokens/brands/<brand-id>.tokens.json） */
  brandTokenOverrides: boolean;
}

export function normalizeMode(raw: unknown): WorkflowMode {
  const value = typeof raw === "string" ? raw.trim().toLowerCase() : "";
  return value === "iterate" ? "iterate" : "bootstrap";
}

export function normalizeTier(raw: unknown): Tier {
  const value = typeof raw === "string" ? raw.trim().toLowerCase() : "";
  if (value === "mvb") return "mvb";
  if (value === "scale") return "scale";
  return "standard";
}

function dedupe(values: string[]): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const value of values) {
    if (seen.has(value)) continue;
    seen.add(value);
    out.push(value);
  }
  return out;
}

/** components 参数：逗号分隔；数组入参同样接受。 */
export function parseComponentList(raw: unknown): string[] {
  if (Array.isArray(raw)) {
    return dedupe(
      raw
        .filter((item): item is string => typeof item === "string")
        .map((item) => item.trim())
        .filter((item) => item.length > 0),
    );
  }
  if (typeof raw !== "string") return [];
  return dedupe(
    raw
      .split(",")
      .map((item) => item.trim())
      .filter((item) => item.length > 0),
  );
}

export const COMPONENT_NAME_PATTERN = /^Ui[A-Z][A-Za-z0-9]*$/;

/** skillRoot 必须是不含 `..` 的相对目录名（blueprint/05 §2.1）。 */
export function assertSkillRoot(skillRoot: string): string {
  const root = skillRoot.trim().replace(/\/+$/, "");
  if (root.length === 0) {
    throw new Error("skillRoot 不能为空。");
  }
  if (root.includes("..")) {
    throw new Error(`skillRoot 不得包含相对路径逃逸：${skillRoot}`);
  }
  if (root.startsWith("/") || /^[A-Za-z]:/.test(root)) {
    throw new Error(`skillRoot 必须是相对目录名：${skillRoot}`);
  }
  return root;
}

/** Target-project paths must stay relative and must not escape the project root. */
export function assertRelativePath(raw: string, label: string): string {
  const value = raw.trim().replace(/\/+$/, "");
  if (value.length === 0) {
    throw new Error(`${label} 不能为空。`);
  }
  if (value.startsWith("/") || /^[A-Za-z]:/.test(value)) {
    throw new Error(`${label} 必须是相对路径：${raw}`);
  }
  if (value.split("/").includes("..")) {
    throw new Error(`${label} 不得包含相对路径逃逸：${raw}`);
  }
  return value;
}

export function expandTier(
  tier: Tier,
  requested: string[],
  mode: WorkflowMode = "bootstrap",
): TierExpansion {
  const wanted = dedupe(requested);
  const malformed = wanted.filter((name) => !COMPONENT_NAME_PATTERN.test(name));
  if (malformed.length > 0) {
    throw new Error(
      `组件名不合法：${malformed.join(", ")}；必须匹配 ${COMPONENT_NAME_PATTERN.source}`,
    );
  }
  if (mode === "bootstrap") {
    const unknown = wanted.filter((name) => !KNOWN_COMPONENTS.includes(name));
    if (unknown.length > 0) {
      throw new Error(
        `未知组件名：${unknown.join(", ")}；可选集合为 ${KNOWN_COMPONENTS.join(", ")}`,
      );
    }
  }

  const tierComponents =
    tier === "mvb" ? MVB_COMPONENTS : tier === "standard" ? STANDARD_COMPONENTS : SCALE_COMPONENTS;

  const components = wanted.length > 0 ? wanted.filter((name) => !SURFACE_SHELLS.includes(name)) : [...tierComponents];
  const surfaceShells =
    wanted.length > 0 ? wanted.filter((name) => SURFACE_SHELLS.includes(name)) : tier === "scale" ? [...SURFACE_SHELLS] : [];

  return {
    tier,
    components,
    surfaceShells,
    gateScope: [...components, ...surfaceShells],
    slotCount: components.length,
    couplingLevels: tier === "scale" ? 4 : 1,
    themes: tier === "mvb" ? ["light"] : ["light", "dark"],
    defaultPaletteCleared: tier !== "mvb",
    brandTokenOverrides: tier === "scale",
  };
}

// --------------------------------------------------------------------------- //
// Deterministic command builders
// --------------------------------------------------------------------------- //

export const SUPPORTED_GATES: readonly string[] = ["0", "1", "2", "2-diff", "3", "4", "5"];

export interface GateArgsOptions {
  skillRoot: string;
  targetDir: string;
  tier: Tier;
  mode: WorkflowMode;
  baselineRef?: string;
  allowMajor?: boolean;
  projectRoot?: string;
  components?: string[];
  outPath?: string;
}

export function joinPath(base: string, rel: string): string {
  const cleaned = base.trim().replace(/\/+$/, "");
  if (cleaned === "" || cleaned === ".") return rel;
  return `${cleaned}/${rel}`;
}

/**
 * validate_ui_gates.py 的命令行契约（scripts/validate_ui_gates.py）：
 *   --gate {0,1,2,2-diff,3,4,5} --project-root --spec-dir --components-dir
 *   --tier --mode --baseline-ref --allow-major --components --out
 * 门禁的检查范围由 tier 与可选组件清单共同限定。
 */
export function buildGateArgs(gate: string, options: GateArgsOptions): string[] {
  if (!SUPPORTED_GATES.includes(gate)) {
    throw new Error(`未定义的门禁：${gate}；可用门禁为 ${SUPPORTED_GATES.join(", ")}`);
  }
  const root = assertSkillRoot(options.skillRoot);
  const args: string[] = [
    `${root}/scripts/validate_ui_gates.py`,
    "--gate",
    gate,
    "--spec-dir",
    joinPath(options.targetDir, "ui-system/spec"),
    "--components-dir",
    joinPath(options.targetDir, "ui-system/components"),
    "--tier",
    options.tier,
    "--mode",
    options.mode,
  ];
  if (options.baselineRef) {
    args.push("--baseline-ref", options.baselineRef);
  }
  if (options.allowMajor === true && gate === "2-diff") {
    args.push("--allow-major");
  }
  if (options.projectRoot) {
    args.push("--project-root", options.projectRoot);
  }
  if (options.components && options.components.length > 0) {
    args.push("--components", options.components.join(","));
  }
  if (options.outPath) {
    args.push("--out", options.outPath);
  }
  return args;
}

export interface TokenCompilerArgsOptions {
  skillRoot: string;
  targetDir: string;
  tier: Tier;
  check?: boolean;
}

/**
 * token_compiler.py 的命令行契约（scripts/token_compiler.py）：
 *   --spec-dir --tier --check
 * 编译产物固定落在规范目录的 dist/tokens/ 下，由编译脚本自行决定输出位置。
 */
export function buildTokenCompilerArgs(options: TokenCompilerArgsOptions): string[] {
  const root = assertSkillRoot(options.skillRoot);
  const args: string[] = [
    `${root}/scripts/token_compiler.py`,
    "--spec-dir",
    joinPath(options.targetDir, "ui-system/spec"),
    "--tier",
    options.tier,
  ];
  if (options.check) {
    args.push("--check");
  }
  return args;
}

export interface AssetBoardArgsOptions {
  skillRoot: string;
  projectRoot: string;
  asset: string;
  summary: string;
  path: string;
}

/** 资产看板统一入口：skill 自包含 scripts/asset_board.py。 */
export function buildAssetBoardArgs(options: AssetBoardArgsOptions): string[] {
  const root = assertSkillRoot(options.skillRoot);
  return [
    `${root}/scripts/asset_board.py`,
    "register",
    "--project-root",
    options.projectRoot,
    "--asset",
    options.asset,
    "--summary",
    options.summary,
    "--path",
    options.path,
  ];
}

export const UI_SPEC_ASSET_PATH = "ui-system/spec/";
export const COMPONENT_LIBRARY_ASSET_PATH = "ui-system/components/";
export const UI_SPEC_ASSET_ID = "ui-spec";
export const COMPONENT_LIBRARY_ASSET_ID = "component-library";

export interface AssetBoardRow {
  asset: string;
  summary: string;
  path: string;
}

/** 解析项目根 ASSETS.md 的 Markdown 表格行（表头与分隔行自动跳过）。 */
export function parseAssetBoardRows(markdown: string): AssetBoardRow[] {
  const rows: AssetBoardRow[] = [];
  const lines = markdown.replace(/\r\n/g, "\n").split("\n");
  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed.startsWith("|")) continue;
    const cells = trimmed.split("|").slice(1, -1).map((cell) => cell.trim());
    if (cells.length < 3) continue;
    const asset = cells[0];
    const summary = cells[1];
    const path = cells[2];
    if (!asset || !path) continue;
    if (asset.toLowerCase() === "asset" || asset.startsWith("---")) continue;
    rows.push({ asset, summary, path });
  }
  return rows;
}

// --------------------------------------------------------------------------- //
// Change classification & lane routing (iterate mode)
// --------------------------------------------------------------------------- //

export interface DiffSignals {
  removedComponents?: string[];
  renamedComponents?: string[];
  removedProps?: string[];
  narrowedPropTypes?: string[];
  optionalToRequired?: string[];
  removedSlots?: string[];
  removedEvents?: string[];
  removedSemanticTokens?: string[];
  changedSemanticTokenSemantics?: string[];
  constitutionCoreChanged?: boolean;
  addedComponents?: string[];
  addedProps?: string[];
  addedSlots?: string[];
  addedEvents?: string[];
  addedSemanticTokens?: string[];
}

export interface ChangeClassification {
  changeClass: ChangeClass;
  reversibility: Reversibility;
  reasons: string[];
}

export function classifyChange(signals: DiffSignals): ChangeClassification {
  const reasons: string[] = [];
  const majorChecks: Array<[string, string[] | undefined]> = [
    ["删除或重命名组件", signals.removedComponents],
    ["重命名组件", signals.renamedComponents],
    ["删除 Props", signals.removedProps],
    ["收窄 Props 类型", signals.narrowedPropTypes],
    ["可选 Props 改为必填", signals.optionalToRequired],
    ["删除 Slot", signals.removedSlots],
    ["删除 Event", signals.removedEvents],
    ["删除 Semantic Token", signals.removedSemanticTokens],
    ["修改既有 Semantic Token 语义", signals.changedSemanticTokenSemantics],
  ];
  for (const [label, items] of majorChecks) {
    if (items && items.length > 0) {
      reasons.push(`${label}：${items.join(", ")}`);
    }
  }
  if (signals.constitutionCoreChanged === true) {
    reasons.push("改写 U1 设计宪法核心定位");
  }

  if (reasons.length > 0) {
    return { changeClass: "major", reversibility: "R3", reasons };
  }

  const minorChecks: Array<[string, string[] | undefined]> = [
    ["新增组件", signals.addedComponents],
    ["新增可选 Props", signals.addedProps],
    ["新增 Slot", signals.addedSlots],
    ["新增 Event", signals.addedEvents],
    ["新增 Semantic Token", signals.addedSemanticTokens],
  ];
  const minorReasons: string[] = [];
  for (const [label, items] of minorChecks) {
    if (items && items.length > 0) {
      minorReasons.push(`${label}：${items.join(", ")}`);
    }
  }
  if (minorReasons.length > 0) {
    return { changeClass: "minor", reversibility: "R2", reasons: minorReasons };
  }

  return { changeClass: "patch", reversibility: "R1", reasons: ["对外契约无变化，属可逆修复"] };
}

export interface IterateImpact {
  changeClass: ChangeClass;
  tokenSemanticChange?: boolean;
  addsComplexL3OrL4?: boolean;
  constitutionCoreChange?: boolean;
}

export interface LaneDecision {
  lane: Lane;
  requiresEscalation: boolean;
  reasons: string[];
}

export function deriveLane(impact: IterateImpact): LaneDecision {
  const reasons: string[] = [];
  let lane: Lane = "fast";
  if (impact.changeClass === "major") {
    lane = "full";
    reasons.push("存在 R3 破坏性基线变更，必须走完整车道");
  }
  if (impact.tokenSemanticChange === true) {
    lane = "full";
    reasons.push("既有 Semantic Token 语义变更，必须走完整车道");
  }
  if (impact.addsComplexL3OrL4 === true) {
    lane = "full";
    reasons.push("新增复杂 L3/L4 组件或表面布局壳，必须走完整车道");
  }
  if (lane === "fast") {
    reasons.push("仅涉及可逆修补或简单变体扩展，走轻量快车道");
  }
  const requiresEscalation =
    impact.changeClass === "major" || impact.constitutionCoreChange === true;
  if (requiresEscalation) {
    reasons.push("不可逆变更，必须经原生 Escalation 人工批准升版");
  }
  return { lane, requiresEscalation, reasons };
}

// --------------------------------------------------------------------------- //
// Gate coverage & honest wording
// --------------------------------------------------------------------------- //

export interface GateCoverage {
  lane: Lane;
  /** 实际执行的门禁编号（"0" / "2-diff" / ...），与 blueprint/05 §3.2 的 gates_executed 同口径 */
  executed: string[];
  /** 未跑且未被替代验收的门禁编号 */
  skipped: string[];
  /** 快车道下承担 Gate 4 职责的替代验收方式 */
  gate4Substitute: string | null;
}

export const FAST_LANE_GATE4_SUBSTITUTE =
  "局部盲审通过（含无题解第一阶段记录）+ exceptions.md / retired-ledger.md 自检 + registry.json / ui-index.md 的 --check 零漂移，结论写入规范目录审查短说明";

export function gateCoverage(mode: WorkflowMode, lane: Lane): GateCoverage {
  if (mode === "bootstrap") {
    return {
      lane: "full",
      executed: ["0", "1", "2", "3", "4", "5"],
      skipped: [],
      gate4Substitute: null,
    };
  }
  if (lane === "fast") {
    return {
      lane: "fast",
      executed: ["2-diff", "3", "5"],
      skipped: ["0", "1"],
      gate4Substitute: FAST_LANE_GATE4_SUBSTITUTE,
    };
  }
  return {
    lane: "full",
    executed: ["2-diff", "3", "4", "5"],
    skipped: ["0", "1"],
    gate4Substitute: null,
  };
}

export function formatGateList(gates: string[]): string {
  return gates.length > 0 ? gates.map((gate) => `Gate ${gate}`).join(" / ") : "无";
}

/** 交付说明里必须如实写出的门禁口径。快车道不得声称全量门禁一次通过。 */
export function formatGateCoverage(coverage: GateCoverage): string {
  if (coverage.lane === "fast") {
    return [
      `本次实际执行的确定性门禁：${formatGateList(coverage.executed)}。`,
      `未重跑且未被替代验收的门禁：${formatGateList(coverage.skipped)}（沿用首次冻结版本的既有证据）。`,
      `Gate 4 由替代验收承担：${coverage.gate4Substitute ?? "无"}。`,
      "交付说明必须如实列出上述门禁子集，不得声称全量门禁一次性通过。",
    ].join("");
  }
  if (coverage.skipped.length > 0) {
    return [
      `本次实际执行的确定性门禁：${formatGateList(coverage.executed)}。`,
      `未重跑的门禁：${formatGateList(coverage.skipped)}（沿用首次冻结版本的既有证据）。`,
    ].join("");
  }
  return `本次实际执行的确定性门禁：${formatGateList(coverage.executed)}。`;
}

/** 检测“全量门禁一次性通过”式的越权表述。 */
export function containsFullGreenClaim(text: string): boolean {
  const patterns: RegExp[] = [
    /Gate\s*0\s*[~～至到\-—]\s*5\s*全绿/,
    /Gate\s*0\s*[~～至到\-—]\s*5\s*全部通过/,
    /全部(?:确定性)?门禁(?:都)?全绿/,
    /所有(?:确定性)?门禁(?:都)?全绿/,
    /Gate\s*0\s*~?\s*Gate\s*5\s*全绿/,
  ];
  return patterns.some((pattern) => pattern.test(text));
}

/**
 * 证据等级推导（取值严格等于 schemas/review-report.schema.json 的 evidence_level 枚举）：
 * 依据 blueprint/05 §5.2 的门禁↔证据等级映射确定性推导——
 *   * 跑过 Gate 4（盲审留痕、阻塞项清零、消费盲测通过）⇒ E-Complete；
 *   * 其余（未跑 Gate 4，例如 iterate 快车道）⇒ L-Complete。
 * 任何未跑或未通过的门禁都不得签发等级，只能回报 blocked / exhausted。
 * “内部实证闭合”的语义由 releaseScope 承载，不另造第三枚举值。
 */
export function deriveEvidenceLevel(gatesExecuted: string[]): EvidenceLevel {
  return gatesExecuted.includes("4") ? "E-Complete" : "L-Complete";
}

/**
 * 发布范围：本工作流内不采集真实终端用户线上数据，
 * 因此任何 E-Complete 都只能声明为内部实证闭合（Internal）。
 */
export function deriveReleaseScope(_gatesExecuted: string[]): ReleaseScope {
  return "internal";
}

// --------------------------------------------------------------------------- //
// Escalation whitelist (人工拍板只能发生在以下三个白名单点)
// --------------------------------------------------------------------------- //

export const ALLOWED_ESCALATION_POINTS: readonly string[] = [
  "CONSTITUTION-DUAL-PROPOSAL",
  "STYLE-SHOWCASE-CONFIRMATION",
  "BREAKING-CHANGE-APPROVAL",
];

export const ESCALATION_POINT_IDS: readonly string[] = [
  "ESC0-CONSTITUTION-DUAL-PROPOSAL",
  "ESC2-STYLE-SHOWCASE-CONFIRMATION",
  "ESCI0-BREAKING-CHANGE-APPROVAL",
];

// --------------------------------------------------------------------------- //
// Workflow report
// --------------------------------------------------------------------------- //

// --------------------------------------------------------------------------- //
// Workflow report —— 形状严格对齐 blueprint/05 §3.2「return 的唯一合法形状」
// --------------------------------------------------------------------------- //

export interface GateReplacement {
  /** 被替代验收的门禁编号 */
  gate: string;
  /** 替代验收方式 */
  replaced_by: string;
  /** 替代验收的客观证据 */
  evidence: string;
}

export interface AssetRegistration {
  asset: "ui-spec" | "component-library";
  path: string;
  registered: boolean;
}

export interface ReworkRecord {
  /** 发生过返工的阶段号，如 "P5" / "P6" */
  phase: string;
  /** 含首次尝试 */
  attempts: number;
  /** 允许的最大尝试次数（Phase 5 = 4，Phase 6 = 3） */
  limit: number;
  /** 熔断时的根因描述 */
  root_cause: string | null;
  /** 同根因连续两轮未消除即 true */
  circuit_broken: boolean;
}

export interface WorkflowReport {
  status: "completed" | "exhausted" | "blocked";
  mode: WorkflowMode;
  tier: Tier;
  gates_executed: string[];
  gates_not_run: string[];
  gates_replaced: GateReplacement[];
  evidence_level: EvidenceLevel;
  /** 扩展字段：内部实证闭合语义（blueprint/05 §5.2 要求标注 Internal，但不新增证据等级枚举值） */
  release_scope: ReleaseScope;
  assets: AssetRegistration[];
  review_notes: string[];
  rework: ReworkRecord[];
  blockers: string[];
}

export function buildWorkflowReport(
  input: Partial<WorkflowReport> & { mode: WorkflowMode; tier: Tier },
): WorkflowReport {
  return {
    status: input.status ?? "completed",
    mode: input.mode,
    tier: input.tier,
    gates_executed: input.gates_executed ?? [],
    gates_not_run: input.gates_not_run ?? [],
    gates_replaced: input.gates_replaced ?? [],
    evidence_level: input.evidence_level ?? "L-Complete",
    release_scope: input.release_scope ?? "internal",
    assets: input.assets ?? [
      { asset: "ui-spec", path: UI_SPEC_ASSET_PATH, registered: false },
      { asset: "component-library", path: COMPONENT_LIBRARY_ASSET_PATH, registered: false },
    ],
    review_notes: input.review_notes ?? [],
    rework: input.rework ?? [],
    blockers: input.blockers ?? [],
  };
}
