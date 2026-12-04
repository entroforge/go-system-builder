import assert from "node:assert/strict";
import test from "node:test";

import {
  ALLOWED_ESCALATION_POINTS,
  agentsMdPath,
  assertRelativePath,
  assertSkillRoot,
  BASELINE_SLOTS,
  FAST_LANE_GATE4_SUBSTITUTE,
  KNOWN_COMPONENTS,
  MVB_COMPONENTS,
  STANDARD_COMPONENTS,
  SURFACE_SHELLS,
  buildAssetBoardArgs,
  buildGateArgs,
  buildTokenCompilerArgs,
  buildWorkflowReport,
  classifyChange,
  containsFullGreenClaim,
  deriveEvidenceLevel,
  deriveLane,
  deriveReleaseScope,
  expandTier,
  formatAssignment,
  formatGateCoverage,
  gateCoverage,
  joinPath,
  normalizeMode,
  normalizeTier,
  parseAssetBoardRows,
  parseComponentList,
  personaPathCandidates,
  stripFrontmatter,
} from "./core.ts";

test("stripFrontmatter 剥离 YAML frontmatter 并保留正文", () => {
  const raw = "---\nname: token-architect\ndescription: 词表架构师\n---\n\n# 角色定位\n\n正文内容。\n";
  assert.equal(stripFrontmatter(raw), "# 角色定位\n\n正文内容。");
});

test("stripFrontmatter 兼容 CRLF 与无 frontmatter 的纯文本", () => {
  assert.equal(stripFrontmatter("---\r\nname: a\r\n---\r\n正文"), "正文");
  assert.equal(stripFrontmatter("  直接正文  "), "直接正文");
});

test("formatAssignment 覆盖责任、输入、输出、禁止与完成条件", () => {
  const text = formatAssignment({
    id: "P0-ESC0-CONSTITUTION-DUAL-PROPOSAL-run",
    role: "design-constitution-strategist",
    responsibility: "产出宪法并原生升级",
    inputs: ["a.json"],
    outputs: ["b.json"],
    forbidden: ["严禁写裸色值"],
    doneWhen: ["Gate 0 通过"],
  });
  assert.match(text, /# Assignment: P0-ESC0-CONSTITUTION-DUAL-PROPOSAL-run/);
  assert.match(text, /## Inputs \(请使用你的文件工具自行读取\)/);
  assert.match(text, /严禁写裸色值/);
  assert.match(text, /Gate 0 通过/);
});

test("tier 展开：mvb 六组件、standard 十二槽位、scale 十五槽位加 L4 壳", () => {
  const mvb = expandTier("mvb", []);
  assert.deepEqual(mvb.components, [...MVB_COMPONENTS]);
  assert.equal(mvb.slotCount, 6);
  assert.equal(mvb.surfaceShells.length, 0);
  assert.equal(mvb.defaultPaletteCleared, false);
  assert.deepEqual(mvb.themes, ["light"]);

  const standard = expandTier("standard", []);
  assert.deepEqual(standard.components, [...STANDARD_COMPONENTS]);
  assert.equal(standard.slotCount, 12);
  assert.ok(standard.slotCount >= 12 && standard.slotCount <= 15);
  assert.equal(standard.surfaceShells.length, 0);
  assert.equal(standard.defaultPaletteCleared, true);

  const scale = expandTier("scale", []);
  assert.equal(scale.slotCount, 15);
  assert.deepEqual(scale.components, [...BASELINE_SLOTS]);
  assert.deepEqual(scale.surfaceShells, [...SURFACE_SHELLS]);
  assert.equal(scale.gateScope.length, 20);
  assert.equal(scale.couplingLevels, 4);
  assert.equal(scale.brandTokenOverrides, true);
});

test("mvb 六组件是 15 槽位的真子集", () => {
  for (const name of MVB_COMPONENTS) {
    assert.ok(BASELINE_SLOTS.includes(name), `${name} 必须属于 15 槽位`);
  }
  assert.equal(BASELINE_SLOTS.length, 15);
});

test("assertSkillRoot 拒绝相对路径逃逸与绝对路径", () => {
  assert.equal(assertSkillRoot(".agents/skills/ui-design-system"), ".agents/skills/ui-design-system");
  assert.equal(assertSkillRoot("custom/ui-skill/"), "custom/ui-skill");
  assert.throws(() => assertSkillRoot("../other"), /相对路径逃逸/);
  assert.throws(() => assertSkillRoot("/abs/path"), /相对目录名/);
  assert.throws(() => assertSkillRoot("C:\\outside"), /相对目录名/);
  assert.throws(() => assertSkillRoot("   "), /不能为空/);
});

test("assertRelativePath 限制目标项目输入与产物路径边界", () => {
  assert.equal(assertRelativePath("apps/admin/", "targetDir"), "apps/admin");
  assert.equal(assertRelativePath("./request.md", "requestPath"), "./request.md");
  assert.throws(() => assertRelativePath("../outside", "requestPath"), /相对路径逃逸/);
  assert.throws(() => assertRelativePath("/tmp/outside", "targetDir"), /相对路径/);
  assert.throws(() => assertRelativePath("C:\\outside", "targetDir"), /相对路径/);
  assert.throws(() => assertRelativePath("", "requestPath"), /不能为空/);
});

test("expandTier 显式 components 覆盖 tier 默认，iterate 模式允许新晋升自定义组件", () => {
  const custom = expandTier("standard", ["UiButton", "UiTable", "UiHeroThreshold"]);
  assert.deepEqual(custom.components, ["UiButton", "UiTable"]);
  assert.deepEqual(custom.surfaceShells, ["UiHeroThreshold"]);
  assert.throws(() => expandTier("standard", ["UiNotExists"]), /未知组件名/);
  const promoted = expandTier("standard", ["UiDatePicker"], "iterate");
  assert.deepEqual(promoted.components, ["UiDatePicker"]);
  assert.throws(() => expandTier("standard", ["button"]), /组件名不合法/);
  assert.throws(() => expandTier("standard", ["Ui-Button"]), /组件名不合法/);
  assert.ok(KNOWN_COMPONENTS.includes("UiButton"));
});

test("parseComponentList 支持逗号分隔、数组与去空去重", () => {
  assert.deepEqual(parseComponentList(" UiButton , UiInput ,,UiButton"), ["UiButton", "UiInput"]);
  assert.deepEqual(parseComponentList(["UiCard", " UiCard "]), ["UiCard"]);
  assert.deepEqual(parseComponentList(undefined), []);
});

test("normalizeMode / normalizeTier 对非法值回落到默认值", () => {
  assert.equal(normalizeMode("iterate"), "iterate");
  assert.equal(normalizeMode("ITERATE"), "iterate");
  assert.equal(normalizeMode("weird"), "bootstrap");
  assert.equal(normalizeTier("mvb"), "mvb");
  assert.equal(normalizeTier("scale"), "scale");
  assert.equal(normalizeTier("nonsense"), "standard");
});

test("buildGateArgs 产出确定性 argv 并覆盖门禁全集合", () => {
  const args = buildGateArgs("0", {
    skillRoot: ".agents/skills/ui-design-system",
    targetDir: ".",
    tier: "standard",
    mode: "bootstrap",
  });
  assert.equal(args[0], ".agents/skills/ui-design-system/scripts/validate_ui_gates.py");
  assert.deepEqual(args.slice(1, 3), ["--gate", "0"]);
  assert.ok(args.includes("ui-system/spec"));
  assert.ok(args.includes("ui-system/components"));
  assert.ok(args.includes("--tier"));
  assert.ok(args.includes("--mode"));
  assert.throws(() => buildGateArgs("9", { skillRoot: "x", targetDir: ".", tier: "mvb", mode: "bootstrap" }), /未定义的门禁/);
});

test("buildGateArgs 只使用门禁脚本真实支持的命令行契约", () => {
  const args = buildGateArgs("2-diff", {
    skillRoot: ".agents/skills/ui-design-system",
    targetDir: ".",
    tier: "standard",
    mode: "iterate",
    baselineRef: "HEAD",
    projectRoot: ".",
  });
  const flags = args.filter((arg) => arg.startsWith("--"));
  assert.deepEqual(flags, [
    "--gate",
    "--spec-dir",
    "--components-dir",
    "--tier",
    "--mode",
    "--baseline-ref",
    "--project-root",
  ]);
  assert.ok(!flags.includes("--components"), "门禁脚本不接收 --components，范围由门禁自行推导");
});

test("buildGateArgs 可把变更组件范围传给 Gate 3 且支持 --allow-major", () => {
  const args = buildGateArgs("3", {
    skillRoot: ".agents/skills/ui-design-system",
    targetDir: "apps/admin",
    tier: "standard",
    mode: "iterate",
    projectRoot: "apps/admin",
    components: ["UiSkeleton"],
  });
  assert.ok(args.includes("--components"));
  assert.equal(args[args.indexOf("--components") + 1], "UiSkeleton");
  const majorArgs = buildGateArgs("2-diff", {
    skillRoot: ".agents/skills/ui-design-system",
    targetDir: "apps/admin",
    tier: "standard",
    mode: "iterate",
    baselineRef: "HEAD",
    allowMajor: true,
    projectRoot: "apps/admin",
  });
  assert.ok(majorArgs.includes("--allow-major"));
});

test("buildGateArgs 目标目录非空时拼接到资产目录且不产生 ..", () => {
  const args = buildGateArgs("2-diff", {
    skillRoot: ".agents/skills/ui-design-system",
    targetDir: "apps/admin",
    tier: "standard",
    mode: "iterate",
    baselineRef: "HEAD",
  });
  assert.ok(args.includes("apps/admin/ui-system/spec"));
  assert.ok(args.includes("apps/admin/ui-system/components"));
  assert.ok(args.includes("--baseline-ref"));
  assert.ok(!args.some((a) => a.includes("..")));
});

test("buildTokenCompilerArgs 输出编译与 --check 两种形态", () => {
  const base = { skillRoot: ".agents/skills/ui-design-system", targetDir: ".", tier: "standard" as const };
  assert.deepEqual(buildTokenCompilerArgs(base), [
    ".agents/skills/ui-design-system/scripts/token_compiler.py",
    "--spec-dir",
    "ui-system/spec",
    "--tier",
    "standard",
  ]);
  assert.ok(buildTokenCompilerArgs({ ...base, check: true }).includes("--check"));
});

test("buildAssetBoardArgs 固定使用 skill 自包含 scripts/asset_board.py", () => {
  const args = buildAssetBoardArgs({
    skillRoot: ".agents/skills/ui-design-system",
    projectRoot: ".",
    asset: "ui-spec",
    summary: "Design constitution, visual language, and tokens",
    path: "ui-system/spec/",
  });
  assert.equal(args[0], ".agents/skills/ui-design-system/scripts/asset_board.py");
  assert.equal(args[1], "register");
  assert.ok(args.includes("--project-root"));
  assert.ok(args.includes("ui-system/spec/"));
  assert.ok(!args.some((a) => a.includes("..")));
});

test("joinPath 归一化目标目录前缀", () => {
  assert.equal(joinPath(".", "ui-system/spec"), "ui-system/spec");
  assert.equal(joinPath("", "a/b"), "a/b");
  assert.equal(joinPath("apps/", "a/b"), "apps/a/b");
});

test("classifyChange 依据 Diff 信号判定 patch / minor / major", () => {
  assert.equal(classifyChange({}).changeClass, "patch");
  assert.equal(classifyChange({}).reversibility, "R1");
  assert.equal(classifyChange({ addedComponents: ["UiBadge"] }).changeClass, "minor");
  assert.equal(classifyChange({ addedProps: ["tone"] }).reversibility, "R2");
  const major = classifyChange({ removedProps: ["UiCard.size"], narrowedPropTypes: ["UiButton.size"] });
  assert.equal(major.changeClass, "major");
  assert.equal(major.reversibility, "R3");
  assert.equal(major.reasons.length, 2);
  assert.equal(classifyChange({ constitutionCoreChanged: true }).changeClass, "major");
  assert.equal(classifyChange({ changedSemanticTokenSemantics: ["status.unknown.bg"] }).changeClass, "major");
});

test("deriveLane 快车道与完整车道分流，major 必须升级", () => {
  const fast = deriveLane({ changeClass: "patch" });
  assert.equal(fast.lane, "fast");
  assert.equal(fast.requiresEscalation, false);

  const minor = deriveLane({ changeClass: "minor" });
  assert.equal(minor.lane, "fast");

  const major = deriveLane({ changeClass: "major" });
  assert.equal(major.lane, "full");
  assert.equal(major.requiresEscalation, true);

  const tokenSemantic = deriveLane({ changeClass: "minor", tokenSemanticChange: true });
  assert.equal(tokenSemantic.lane, "full");

  const complexComponent = deriveLane({ changeClass: "minor", addsComplexL3OrL4: true });
  assert.equal(complexComponent.lane, "full");

  const constitution = deriveLane({ changeClass: "minor", constitutionCoreChange: true });
  assert.equal(constitution.requiresEscalation, true);
});

test("gateCoverage 快车道只跑 Gate 2-Diff / Gate 3 / Gate 5 并保留 Gate 5", () => {
  const fast = gateCoverage("iterate", "fast");
  assert.deepEqual(fast.executed, ["2-diff", "3", "5"]);
  assert.deepEqual(fast.skipped, ["0", "1"]);
  assert.equal(fast.gate4Substitute, FAST_LANE_GATE4_SUBSTITUTE);

  const full = gateCoverage("iterate", "full");
  assert.deepEqual(full.executed, ["2-diff", "3", "4", "5"]);
  assert.deepEqual(full.skipped, ["0", "1"]);

  const bootstrap = gateCoverage("bootstrap", "full");
  assert.deepEqual(bootstrap.executed, ["0", "1", "2", "3", "4", "5"]);
  assert.deepEqual(bootstrap.skipped, []);
});

test("快车道口径不得声称全量门禁一次性通过", () => {
  const wording = formatGateCoverage(gateCoverage("iterate", "fast"));
  assert.equal(containsFullGreenClaim(wording), false);
  assert.match(wording, /Gate 2-diff \/ Gate 3 \/ Gate 5/);
  assert.match(wording, /Gate 4 由替代验收承担/);
  assert.equal(containsFullGreenClaim("Gate 0 ~ Gate 5 全绿"), true);
  assert.equal(containsFullGreenClaim("全部确定性门禁全绿"), true);
});

test("deriveEvidenceLevel 按 blueprint/05 §5.2 的门禁集合确定性推导", () => {
  assert.equal(deriveEvidenceLevel(["0", "1", "2", "3", "4", "5"]), "E-Complete");
  assert.equal(deriveEvidenceLevel(["2-diff", "3", "4", "5"]), "E-Complete");
  assert.equal(deriveEvidenceLevel(["2-diff", "3", "5"]), "L-Complete");
  assert.equal(deriveEvidenceLevel(["0", "1", "2", "3", "5"]), "L-Complete");
});

test("deriveReleaseScope 把内部实证闭合语义与证据等级分开承载", () => {
  assert.equal(deriveReleaseScope(["0", "1", "2", "3", "4", "5"]), "internal");
  assert.equal(deriveReleaseScope(["2-diff", "3", "5"]), "internal");
});

test("personaPathCandidates 只从 skillRoot/references/personas 加载角色", () => {
  assert.deepEqual(personaPathCandidates(".agents/skills/ui-design-system", "confirmer"), [
    ".agents/skills/ui-design-system/references/personas/confirmer.md",
  ]);
  assert.deepEqual(personaPathCandidates("custom/ui-skill/", "ui-librarian"), [
    "custom/ui-skill/references/personas/ui-librarian.md",
  ]);
  assert.throws(() => personaPathCandidates("../escape", "confirmer"), /相对路径逃逸/);
});

test("agentsMdPath 显式定位 skill 内公共铁律", () => {
  assert.equal(
    agentsMdPath(".agents/skills/ui-design-system"),
    ".agents/skills/ui-design-system/references/agents-md.md",
  );
});

test("Escalation 白名单恰好三个人工拍板点", () => {
  assert.deepEqual([...ALLOWED_ESCALATION_POINTS], [
    "CONSTITUTION-DUAL-PROPOSAL",
    "STYLE-SHOWCASE-CONFIRMATION",
    "BREAKING-CHANGE-APPROVAL",
  ]);
});

test("buildWorkflowReport 产出 blueprint/05 §3.2 定义的唯一合法形状", () => {
  const report = buildWorkflowReport({ mode: "bootstrap", tier: "standard" });
  assert.deepEqual(Object.keys(report).sort(), [
    "assets",
    "blockers",
    "evidence_level",
    "gates_executed",
    "gates_not_run",
    "gates_replaced",
    "mode",
    "release_scope",
    "review_notes",
    "rework",
    "status",
    "tier",
  ]);
  assert.equal(report.status, "completed");
  assert.equal(report.mode, "bootstrap");
  assert.equal(report.tier, "standard");
  assert.deepEqual(report.gates_executed, []);
  assert.deepEqual(report.gates_not_run, []);
  assert.deepEqual(report.gates_replaced, []);
  assert.equal(report.evidence_level, "L-Complete");
  assert.equal(report.release_scope, "internal");
  assert.equal(report.assets.length, 2);
  assert.equal(report.assets[0].asset, "ui-spec");
  assert.equal(report.assets[0].path, "ui-system/spec/");
  assert.equal(report.assets[1].asset, "component-library");
  assert.deepEqual(report.review_notes, []);
  assert.deepEqual(report.rework, []);
});

test("parseAssetBoardRows 解析 ASSETS.md 表格并跳过表头与分隔行", () => {
  const board = [
    "# 资产看板",
    "",
    "| asset | summary | path |",
    "| --- | --- | --- |",
    "| ui-spec | Design constitution | ui-system/spec/ |",
    "| component-library | Vue 3 components | ui-system/components/ |",
    "",
    "正文说明。",
  ].join("\n");
  assert.deepEqual(parseAssetBoardRows(board), [
    { asset: "ui-spec", summary: "Design constitution", path: "ui-system/spec/" },
    { asset: "component-library", summary: "Vue 3 components", path: "ui-system/components/" },
  ]);
  assert.deepEqual(parseAssetBoardRows(""), []);
});
