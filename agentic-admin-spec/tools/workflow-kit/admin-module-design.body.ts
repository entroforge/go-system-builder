/* zcode-workflow
description: 后台模块端到端设计工作流（对齐 go-system-builder：Change Class 分级、原生 Escalation、交叉审查、两阶段 Readiness 签发与六态原型）
whenToUse: 收到后台系统模块需求或局部修正任务时运行。Class A 走轻量 Change Brief；Class B/C 走完整 00 定界 → 01A ORCA → 01B/01C 并发（遇未决问题原生 Escalation）→ S4 TASK DAG 融合 → 16 条交叉审查（含 Confirmer 与 Fresh Final Reviewer）→ 两阶段 Readiness 签发与可选六态原型。
args:
  moduleId:
    type: string
    description: 模块标识，如 "03A-L1a-catalog"，产物写入 modules/<moduleId>/
    required: true
  reqId:
    type: string
    description: 需求编号，如 "REQ-001"，写入 Design Manifest 与 Readiness Decision
    default: REQ-001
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
    description: 可选：触发本次重开的 target=requirement DCR 文件路径
    default: ""
  buildPrototype:
    type: boolean
    description: Readiness 签发通过后是否继续生成六态可交互原型（仅 Class B/C）
    default: true
  maxReworkRounds:
    type: number
    description: 16 条交叉审查的最大定向返工轮数
    default: 2
*/

// === BODY START ===

interface ScopeSummary {
  /** 模块目录路径，如 modules/03A-L1a-catalog */
  moduleDir: string;
  /** 是否执行 01A（对象与结构分线） */
  run01A: boolean;
  /** 是否执行 01B（强流程与时间线分线） */
  run01B: boolean;
  /** 是否执行 01C（高频控盘与交互分线） */
  run01C: boolean;
  /** 锁定的单向闭包内核实体名 */
  coreKernelEntity: string;
}

interface AuditVerdict {
  /** 整体结论：PASS 或 FAIL */
  overallStatus: "PASS" | "FAIL";
  /** 通过项数量（满分 16） */
  passedCount: number;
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
  status: "ready" | "not_ready" | "blocked" | "waiting_human" | "stale";
  /** 若未通过，列出阻塞原因 */
  blockers: string[];
}

interface PrototypeOutput {
  /** 可点击预览的原型入口文件 */
  entryFile: string;
  /** 边界种子数据路径 */
  seedDataFile: string;
}

const moduleId = String(args.moduleId ?? "03A-L1a-catalog");
const reqId = String(args.reqId ?? "REQ-001");
const stage = String(args.stage ?? "L1-a");
const changeClass = String(args.changeClass ?? "B").toUpperCase();
const requirement = String(args.requirement ?? "");
const programBaselineVersion = String(args.programBaselineVersion ?? "").trim();
const dcrPath = String(args.dcrPath ?? "").trim();
const buildPrototype = args.buildPrototype !== false;
const maxReworkRounds = Number(args.maxReworkRounds ?? 2);
const moduleDir = `modules/${moduleId}`;

async function loadPersona(role: string): Promise<string> {
  const raw = await files.read(`.zcode/agents/${role}.md`);
  return stripFrontmatter(raw);
}

async function runGateWithRepair(
  gate: string,
  worker: Agent,
  targetFile: string,
  extra?: { requireQuestionsClosed?: boolean },
): Promise<void> {
  for (let round = 0; round <= 2; round++) {
    const res = await world.run("python3", buildGateArgs(gate, moduleDir, extra));
    if (res.exitCode === 0) return;
    log(`Gate ${gate} 第 ${round + 1} 次未通过，回传修复`);
    if (round === 2) {
      throw new Error(`Gate ${gate} 连续 3 次失败已熔断：\n${res.stdout}\n${res.stderr}`);
    }
    await worker.ask(
      `确定性门禁 Gate ${gate} 未通过，请修复 ${targetFile} 并重新自检：\n${res.stdout}\n${res.stderr}`,
    );
  }
}

// ===========================================================================
// 分支 1：Class A 局部修正快速通道（Change Brief → 独立确认 → Readiness）
// ===========================================================================
if (changeClass === "A") {
  phase("Class A: 起草 Change Brief 与独立分级确认");

  const scopePersona = await loadPersona("scope-router");
  const briefAuthor = agent(`变更简报·${moduleId}`, { system: scopePersona });
  await briefAuthor.ask(
    formatAssignment({
      id: `CB-AUTHOR-${moduleId}`,
      role: "scope-router",
      responsibility: `为 Class A 局部修正需求起草 ${moduleDir}/change-brief.json（严格符合 schemas/change-brief.schema.json）。若评估发现实际涉及契约、DDL、权限或状态机变更，立即 escalate 申请升级为 Class B/C。`,
      inputs: ["schemas/change-brief.schema.json", `原始需求：${requirement}`],
      outputs: [`${moduleDir}/change-brief.json`],
      forbidden: ["严禁直接修改业务实现代码", "严禁将 Class B/C 基线变更伪装为 Class A"],
      doneWhen: ["change-brief.json 包含明确的 write_paths、verification 与 rollback"],
    }),
  );

  const auditorPersona = await loadPersona("completeness-auditor");
  const classReviewer = agent(`分级确认·${moduleId}`, { system: auditorPersona });
  await classReviewer.ask(
    formatAssignment({
      id: `CB-REVIEW-${moduleId}`,
      role: "completeness-auditor",
      responsibility: `独立审查 ${moduleDir}/change-brief.json 是否确属 Class A（未改动契约与基线），将 classification_review.status 置为 confirmed 或 rejected 并填写 reviewer_assignment="分级确认·${moduleId}"。`,
      inputs: [`${moduleDir}/change-brief.json`, "schemas/change-brief.schema.json"],
      outputs: [`${moduleDir}/change-brief.json`],
      forbidden: ["严禁修改需求目标以外的内容；若分级错误必须标记 rejected"],
      doneWhen: ["classification_review 已完成独立背书"],
    }),
  );

  phase("Class A: 两阶段 Readiness 签发");
  const stage1 = await world.run(
    "python3",
    buildGateArgs("readiness", moduleDir, {
      changeClass: "A",
      programBaselineVersion: programBaselineVersion || undefined,
      outPath: `${moduleDir}/readiness-stage1.json`,
    }),
  );
  if (stage1.exitCode !== 0) {
    throw new Error(`Class A Readiness 阶段一确定性计算未通过：\n${stage1.stdout}\n${stage1.stderr}`);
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
        "schemas/readiness-decision.schema.json",
      ],
      outputs: [`${moduleDir}/readiness-decision.json`],
      forbidden: ["严禁修改 change-brief.json"],
      doneWhen: ["readiness-decision.json 符合 schema 且返回结构化结论"],
    }),
  );

  const isClassA = changeClass === "A";
  await artifact.file("change-brief", `${moduleDir}/change-brief.json`, {
    title: `Class A Change Brief (${moduleId})`,
  });
  await artifact.file("readiness", `${moduleDir}/readiness-decision.json`, {
    title: `Readiness Decision (${reqId})`,
    primary: isClassA,
  });
  report({ stage: "Class A Readiness", status: verdict.status, blockers: verdict.blockers });

  return {
    moduleId,
    reqId,
    changeClass: "A",
    readinessStatus: verdict.status,
    blockers: verdict.blockers,
  };
}

// ===========================================================================
// 分支 2：Class B / C 完整后台设计流水线（S1 ~ S5 + 可选 Prototype）
// ===========================================================================
phase("Stage 0 (S1): 定界、行走骨架与五维诊断 (scope-router + Gate 0)");

const scopePersona = await loadPersona("scope-router");
const scopeRouter = agent(`定界·${moduleId}`, { system: scopePersona });

const stage0Inputs = [
  "blueprint/00-总纲与决策路由：如何诊断业务形态并选择设计范式.md",
  "blueprint/02-端到端收口：跨分线融合与完备性审计/02C-Agent 原型推导与强约束规范.md",
  "schemas/00-scope.schema.json",
  `原始业务需求：${requirement}`,
];
if (dcrPath) stage0Inputs.push(`触发本次重开的 DCR：${dcrPath}`);

let scopeSummary = await scopeRouter.ask<ScopeSummary>(
  formatAssignment({
    id: `STAGE0-${moduleId}`,
    role: "scope-router",
    responsibility: `为模块 ${moduleId}（reqId=${reqId}，演进阶段=${stage}，变更级别=Class ${changeClass}）产出 ${moduleDir}/00-scope.json。若需求边界模糊或需人工锁定 REQ，直接 escalate。`,
    inputs: stage0Inputs,
    outputs: [`${moduleDir}/00-scope.json`],
    forbidden: ["严禁修改 blueprint/", "严禁留空 outOfScopeList 或保留循环依赖"],
    doneWhen: ["00-scope.json 通过 Gate 0 校验并返回路由摘要"],
  }),
);

await runGateWithRepair("0", scopeRouter, `${moduleDir}/00-scope.json`);
report({ stage: "Stage 0", status: "PASS", coreKernel: scopeSummary.coreKernelEntity });

// ---------------------------------------------------------------------------
// Stage 1a: 对象与结构驱动推导 (01A)
// ---------------------------------------------------------------------------
if (scopeSummary.run01A) {
  phase("Stage 1a (S2/S3): OOUX 与 ORCA 矩阵建模 (ooux-architect + Gate 1A)");

  const oouxPersona = await loadPersona("ooux-architect");
  const oouxArchitect = agent(`ORCA建模·${moduleId}`, { system: oouxPersona });
  await oouxArchitect.ask(
    formatAssignment({
      id: `STAGE1A-${moduleId}`,
      role: "ooux-architect",
      responsibility: `基于 00-scope.json 完成 OOUX + ORCA 四步矩阵、RBAC+ABAC 四元组与 OWASP 三层校验，产出 ${moduleDir}/01A-orca.json（可选附带 diagrams/schema.dbml）。`,
      inputs: [
        `${moduleDir}/00-scope.json`,
        "blueprint/01-场景分线：不同业务形态的范式选型与处理指南/01A-对象与结构驱动型：OOUX 与 ORCA 矩阵实操指南.md",
        "schemas/01A-orca.schema.json",
      ],
      outputs: [`${moduleDir}/01A-orca.json`],
      forbidden: ["严禁修改 00-scope.json", "严禁省略金额/库存/唯一标识的 L2 数据库硬约束"],
      doneWhen: ["01A-orca.json 通过 Gate 1A 校验"],
    }),
  );

  await runGateWithRepair("1A", oouxArchitect, `${moduleDir}/01A-orca.json`);
  report({ stage: "Stage 1a", status: "PASS", artifact: `${moduleDir}/01A-orca.json` });
}

// ---------------------------------------------------------------------------
// Stage 1b: 01B（强流程与状态机，遇 OPEN Question 原生 Escalation）∥ 01C（控盘交互）
// ---------------------------------------------------------------------------
phase("Stage 1b (S2/S3): 01B 强流程与 01C 控盘交互并发推导");

const parallelBranches: Promise<void>[] = [];

if (scopeSummary.run01B) {
  parallelBranches.push(
    (async () => {
      const flowPersona = await loadPersona("flow-modeler");
      const flowModeler = agent(`流程建模·${moduleId}`, { system: flowPersona });
      await flowModeler.ask(
        formatAssignment({
          id: `STAGE1B-${moduleId}`,
          role: "flow-modeler",
          responsibility: `产出 ${moduleDir}/01B-flow.json（Example Mapping、持久化/派生/正交状态三分法、Saga 补偿与四维异常切片）。凡遇到业务口径灰区，直接 escalate 向主会话确认后再将 Question 置为 RESOLVED，严禁自行编造规则。`,
          inputs: [
            `${moduleDir}/00-scope.json`,
            `${moduleDir}/01A-orca.json`,
            "blueprint/01-场景分线：不同业务形态的范式选型与处理指南/01B-强流程与时间线驱动型：Event Modeling 与 Task-Based UI 实操指南.md",
            "schemas/01B-flow.schema.json",
          ],
          outputs: [`${moduleDir}/01B-flow.json`],
          forbidden: ["严禁修改 00-scope.json 或 01A-orca.json", "严禁把派生状态写入 STORED 枚举"],
          doneWhen: ["01B-flow.json 通过 Gate 1B 且全部 Question 已 RESOLVED"],
        }),
      );
      await runGateWithRepair("1B", flowModeler, `${moduleDir}/01B-flow.json`, {
        requireQuestionsClosed: true,
      });
      report({ stage: "Stage 1b (01B)", status: "PASS", artifact: `${moduleDir}/01B-flow.json` });
    })(),
  );
}

if (scopeSummary.run01C) {
  parallelBranches.push(
    (async () => {
      const uxPersona = await loadPersona("ux-designer");
      const uxDesigner = agent(`控盘交互·${moduleId}`, { system: uxPersona });
      await uxDesigner.ask(
        formatAssignment({
          id: `STAGE1C-${moduleId}`,
          role: "ux-designer",
          responsibility: `产出 ${moduleDir}/01C-ux.json（全局导航、操作聚类、SAP Fiori Floorplans、容器定量路由、五态一冲突）及 ${moduleDir}/diagrams/ 下的 PlantUML Salt 线框。`,
          inputs: [
            `${moduleDir}/00-scope.json`,
            `${moduleDir}/01A-orca.json`,
            "blueprint/01-场景分线：不同业务形态的范式选型与处理指南/01C-高频控盘与观测驱动型：SAP Fiori Floorplans 与自动化工作台指南.md",
            "schemas/01C-ux.schema.json",
          ],
          outputs: [`${moduleDir}/01C-ux.json`, `${moduleDir}/diagrams/`],
          forbidden: ["严禁将子对象放入一级导航", "严禁使用多 Tab 重度表单或 Card 堆砌列表"],
          doneWhen: ["01C-ux.json 通过 Gate 1C 校验"],
        }),
      );
      await runGateWithRepair("1C", uxDesigner, `${moduleDir}/01C-ux.json`);
      report({ stage: "Stage 1b (01C)", status: "PASS", artifact: `${moduleDir}/01C-ux.json` });
    })(),
  );
}

await Promise.all(parallelBranches);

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

for (let iteration = 1; iteration <= maxReworkRounds + 1; iteration++) {
  log(`第 ${iteration} 轮：执行 Stage 2 跨线融合与 S4 TASK DAG 产出`);
  await specIntegrator.ask(
    formatAssignment({
      id: `STAGE2-r${iteration}-${moduleId}`,
      role: "spec-integrator",
      responsibility: `融合 00/01A/01B/01C 产出 ${moduleDir}/SPEC.md、diagrams/ 及 ${moduleDir}/design-manifest.json（req_id=${reqId}，change_class=${changeClass}，含无环 S4 TASK DAG 与 write_paths；${programBaselineVersion ? `program_manifest.baseline_version="${programBaselineVersion}"` : "无项目级基线时显式声明 no_program_baseline"}；${dcrPath ? `关联 DCR ${dcrPath}` : "change_request_id=null"}）。`,
      inputs: [
        `${moduleDir}/00-scope.json`,
        `${moduleDir}/01A-orca.json`,
        `${moduleDir}/01B-flow.json`,
        `${moduleDir}/01C-ux.json`,
        "schemas/design-manifest.schema.json",
      ],
      outputs: [`${moduleDir}/SPEC.md`, `${moduleDir}/design-manifest.json`],
      forbidden: ["严禁自己填写 readiness-decision.json", "严禁省略 TASK write_paths"],
      doneWhen: ["SPEC.md 完备且 design-manifest.json 通过 manifest 门禁"],
    }),
  );

  lastAuditorAssignment = `审计-r${iteration}·${moduleId}`;
  const auditor = agent(lastAuditorAssignment, { system: auditorPersona });
  finalAudit = await auditor.ask<AuditVerdict>(
    formatAssignment({
      id: `STAGE3-AUDIT-r${iteration}-${moduleId}`,
      role: "completeness-auditor",
      responsibility: `对 ${moduleDir}/ 全部契约、SPEC.md、diagrams/ 与 design-manifest.json 执行 02A 16 条独立审计（iteration=${iteration}），写入 ${moduleDir}/audit-report.json。`,
      inputs: [
        `${moduleDir}/SPEC.md`,
        `${moduleDir}/design-manifest.json`,
        `${moduleDir}/00-scope.json`,
        `${moduleDir}/01A-orca.json`,
        `${moduleDir}/01B-flow.json`,
        `${moduleDir}/01C-ux.json`,
        "schemas/audit-report.schema.json",
      ],
      outputs: [`${moduleDir}/audit-report.json`],
      forbidden: ["严格只读：严禁修改除 audit-report.json 以外的任何文件"],
      doneWhen: ["audit-report.json 通过 Gate 3 且返回结构化结论"],
    }),
  );

  const gate3 = await world.run("python3", buildGateArgs("3", moduleDir));
  if (gate3.exitCode !== 0) {
    throw new Error(`Gate 3 审计报告一致性校验失败：\n${gate3.stdout}\n${gate3.stderr}`);
  }

  report({
    stage: `Stage 3 Audit (Round ${iteration})`,
    overallStatus: finalAudit.overallStatus,
    passedCount: finalAudit.passedCount,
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
      inputs: [`${moduleDir}/audit-report.json`, `${moduleDir}/SPEC.md`, `${moduleDir}/design-manifest.json`],
      outputs: ["结构化 ConfirmerResult 返回值"],
      forbidden: ["严格只读：严禁修改任何文件，严禁静默删除未复现项"],
      doneWhen: ["每条 FAIL 项均有独立复现证据结论"],
    }),
  );

  const actionable = filterVerifiedReworkTargets(finalAudit.reworkTargets, confRes.confirmations);
  if (actionable.length === 0) {
    log("所有阻塞 Finding 均未被 Confirmer 复现，跳出返工并交 Fresh Final Reviewer 复核");
    break;
  }

  await Promise.all(
    actionable.map(async (target) => {
      const workerPersona = await loadPersona(target.agent);
      const worker = agent(`修复-r${iteration}·${target.agent}·${moduleId}`, {
        system: workerPersona,
      });
      await worker.ask(
        formatAssignment({
          id: `REWORK-r${iteration}-${target.agent}-${moduleId}`,
          role: target.agent,
          responsibility: `修复经 Confirmer 坐实的审计失败项 [${target.failedItems.join(", ")}]：${target.fixInstructions}`,
          inputs: [`${moduleDir}/audit-report.json`, `${moduleDir}/SPEC.md`],
          outputs: [`${moduleDir}/ 对应分线契约 JSON`],
          forbidden: ["严禁缩小需求或删除测试以换取通过"],
          doneWhen: ["对应契约已修复并通过本分线 Gate 校验"],
        }),
      );
    }),
  );
}

// Fresh Final Reviewer：未看过早期稿件的独立终审
const freshAssignment = `终审·${moduleId}`;
const freshReviewer = agent(freshAssignment, { system: auditorPersona });
const freshVerdict = await freshReviewer.ask<FinalReviewResult>(
  formatAssignment({
    id: `FRESH-FINAL-${moduleId}`,
    role: "completeness-auditor",
    responsibility: `作为未见过早期稿件的 Fresh Final Reviewer，从最终产物出发独立核验 ${moduleDir}/SPEC.md、${moduleDir}/design-manifest.json 与 ${moduleDir}/audit-report.json 还会坏在哪里、还缺什么。若通过，确认 design-manifest.json 中 review 字段记录了独立审查者（reviewer_assignment="${lastAuditorAssignment}"，fresh_final_reviewer_assignment="${freshAssignment}"）。`,
    inputs: [`${moduleDir}/SPEC.md`, `${moduleDir}/design-manifest.json`, `${moduleDir}/audit-report.json`],
    outputs: ["结构化 FinalReviewResult 返回值"],
    forbidden: ["严格只读：严禁修改任何业务文件"],
    doneWhen: ["给出明确的 PASS 或 FAIL 终审结论"],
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
  buildGateArgs("readiness", moduleDir, {
    changeClass,
    programBaselineVersion: programBaselineVersion || undefined,
    outPath: `${moduleDir}/readiness-stage1.json`,
  }),
);
if (readinessStage1.exitCode !== 0) {
  throw new Error(
    `Readiness 阶段一确定性计算未就绪：\n${readinessStage1.stdout}\n${readinessStage1.stderr}`,
  );
}

const readinessPersona = await loadPersona("readiness-verifier");
const verifierAssignment = `准入签发·${moduleId}`;
const readinessVerifier = agent(verifierAssignment, { system: readinessPersona });
const readinessVerdict = await readinessVerifier.ask<ReadinessVerdict>(
  formatAssignment({
    id: `READINESS-${moduleId}`,
    role: "readiness-verifier",
    responsibility: `核对 ${moduleDir}/readiness-stage1.json、${moduleDir}/design-manifest.json 与 ${moduleDir}/audit-report.json，确认证据真实、版本无漂移且审查者独立（${lastAuditorAssignment} / ${freshAssignment}），签发 ${moduleDir}/readiness-decision.json（verifier_assignment="${verifierAssignment}"）。`,
    inputs: [
      `${moduleDir}/readiness-stage1.json`,
      `${moduleDir}/design-manifest.json`,
      `${moduleDir}/audit-report.json`,
      "schemas/readiness-decision.schema.json",
    ],
    outputs: [`${moduleDir}/readiness-decision.json`],
    forbidden: ["严禁修改 SPEC.md、design-manifest.json 或补写任何上游产物"],
    doneWhen: ["readiness-decision.json 已签发并返回结构化状态"],
  }),
);

const willBuildPrototype = buildPrototype && readinessVerdict.status === "ready";

await artifact.file("spec", `${moduleDir}/SPEC.md`, {
  title: `研发规格书 (${moduleId})`,
  description: "经 16 条交叉审查与 Fresh Final Reviewer 终审通过的四层融合规格书。",
  primary: !willBuildPrototype,
});
await artifact.file("design-manifest", `${moduleDir}/design-manifest.json`, {
  title: `Design Manifest (${reqId})`,
});
await artifact.file("readiness-decision", `${moduleDir}/readiness-decision.json`, {
  title: `Readiness Decision (${reqId})`,
});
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
      responsibility: `基于已签发就绪的 SPEC.md、01A-orca.json 与 01C-ux.json，在 ${moduleDir}/prototype/ 下生成 seed-data.json、内置六态 Harness 调试浮窗的可交互原型，并产出 ${moduleDir}/prototype-manifest.json（符合 schemas/prototype-manifest.schema.json）。`,
      inputs: [
        `${moduleDir}/SPEC.md`,
        `${moduleDir}/01A-orca.json`,
        `${moduleDir}/01C-ux.json`,
        "schemas/prototype-manifest.schema.json",
      ],
      outputs: [
        `${moduleDir}/prototype/seed-data.json`,
        `${moduleDir}/prototype/index.html`,
        `${moduleDir}/prototype-manifest.json`,
      ],
      forbidden: ["严禁违反 02C 组件白名单与负向禁令", "严禁省略 409 乐观锁弹窗或边界样本"],
      doneWhen: ["Gate 4 校验通过并返回入口文件路径"],
    }),
  );

  await runGateWithRepair("4", protoBuilder, `${moduleDir}/prototype/`);

  await artifact.file("prototype", prototypeOutput.entryFile, {
    title: `六态可交互原型 (${moduleId})`,
    description: "含边界 Seed Data 与六态 Harness 调试浮窗的可交互原型入口。",
    primary: true,
  });
  await artifact.file("prototype-manifest", `${moduleDir}/prototype-manifest.json`, {
    title: `Prototype Manifest (${moduleId})`,
  });
  report({ stage: "Stage 5 Prototype", status: "PASS", entryFile: prototypeOutput.entryFile });
}

return {
  moduleId,
  reqId,
  changeClass,
  specFile: `${moduleDir}/SPEC.md`,
  designManifest: `${moduleDir}/design-manifest.json`,
  readinessStatus: readinessVerdict.status,
  prototype: prototypeOutput,
};
