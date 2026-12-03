/* zcode-workflow
description: S4-S5 交付规划工作流（Plan 阶段）：跨子系统只读审计、Steel Thread/SPIDR 拆单、自动派生 T1-T4 执行处方、独立审查与 Dry-Run 预览；确认后通过 publish_issues.py --apply 零 Token 幂等提单
whenToUse: 当 ASSETS.md 上已登记一个或多个子系统设计目录，准备拆解可执行 Issue 树并进入 S6 编码阶段时运行。采用 Terraform 式 Plan/Apply 两段式：本工作流干净完成审计、拆单、自动派生执行处方与渲染预览（不挂起等待）；人工审阅满意后执行单行 --apply 命令幂等同步至 GitHub/GitLab。
args:
  projectRoot:
    type: string
    description: 目标项目根目录路径（包含 ASSETS.md 与各资产目录）
    default: .
  subsystems:
    type: string
    description: 可选：逗号分隔的纳入本次排期的资产标识（须已登记在 ASSETS.md，留空则扫描看板全部资产）
    default: ""
  planVersion:
    type: string
    description: 本次交付计划 SemVer 版本号，如 "1.0.0"
    default: 1.0.0
  maxReworkRounds:
    type: number
    description: 拆单门禁与独立审查的最大自动返工轮数
    default: 2
*/

// === BODY START ===

interface ConsistencyVerdict {
  /** 审计结论：PASS 或 BLOCKED */
  overallStatus: "PASS" | "BLOCKED";
  /** 阻塞冲突摘要（若 BLOCKED） */
  blockers: string[];
  /** 发现的缺失 UI 组件清单 */
  missingUiComponents: string[];
}

interface PlanReviewVerdict {
  /** 独立审查结论：PASS 或 FAIL */
  status: "PASS" | "FAIL";
  /** 审查意见与精确修复指引 */
  feedback: string;
}

const projectRoot = String(args.projectRoot ?? ".").trim() || ".";
const subsystems = String(args.subsystems ?? "").trim();
const planVersion = String(args.planVersion ?? "1.0.0").trim();
const maxReworkRounds = Number(args.maxReworkRounds ?? 2);

const planDir = `${projectRoot}/docs/03-delivery-plan`;
const consistencyReportPath = `${planDir}/consistency-report.json`;
const roadmapPath = `${planDir}/roadmap.md`;
const issuesPlanPath = `${planDir}/issues-plan.json`;
const scheduleOutPath = `${planDir}/computed-schedule.json`;
const assetBoardPath = `${projectRoot}/ASSETS.md`;

async function loadPersona(role: string): Promise<string> {
  const raw = await files.read(`.zcode/agents/${role}.md`);
  return stripFrontmatter(raw);
}

// ===========================================================================
// Phase 0: Preflight & 资产看板盘点 (Gate 0)
// ===========================================================================
phase("Phase 0: Preflight & 资产看板盘点");

const gate0 = await world.run(
  "python3",
  buildGateArgs("0", projectRoot, { subsystems: subsystems || undefined }),
);
if (gate0.exitCode !== 0) {
  throw new Error(`Gate 0 资产看板检查未通过：\n${gate0.stdout}\n${gate0.stderr}`);
}
report({ phase: "Phase 0", status: "PASS", projectRoot, subsystems: subsystems || "ALL" });

// ===========================================================================
// Phase 1: 只读跨子系统一致性审计 (C1-C8)
// ===========================================================================
phase("Phase 1: 只读跨子系统一致性审计 (C1–C8)");

const auditorPersona = await loadPersona("delivery-auditor");
const auditorAssignment = `跨子系统审计·v${planVersion}`;
const auditor = agent(auditorAssignment, { system: auditorPersona });

const auditVerdict = await auditor.ask<ConsistencyVerdict>(
  formatAssignment({
    id: `AUDIT-C1C8-${planVersion}`,
    role: "delivery-auditor",
    responsibility: `执行职责 A：先读 ${assetBoardPath}，再只读打开其中登记的目录，对 ${projectRoot} 中纳入本次排期的子系统（${subsystems || "看板上的全部子系统规格"}）执行 C1–C8 跨子系统一致性审计，将报告写入 ${consistencyReportPath}（auditor_assignment="${auditorAssignment}"）。`,
    inputs: [
      "blueprint/00-总纲与跨子系统收口规范.md",
      "schemas/consistency-report.schema.json",
      assetBoardPath,
    ],
    outputs: [consistencyReportPath],
    forbidden: ["严格只读：只写一致性报告，不修改看板上其他资产的目录"],
    doneWhen: ["consistency-report.json 符合 schema 且返回结构化审计结论"],
  }),
);

report({
  phase: "Phase 1",
  overallStatus: auditVerdict.overallStatus,
  blockers: auditVerdict.blockers,
  missingUiComponents: auditVerdict.missingUiComponents,
});

if (auditVerdict.overallStatus !== "PASS") {
  await artifact.file("consistency-report", consistencyReportPath, {
    title: `跨子系统一致性冲突报告 (v${planVersion})`,
    primary: true,
  });
  return {
    status: "blocked",
    reason: "跨子系统一致性审计存在 BLOCKER 冲突，已阻断拆单",
    blockers: auditVerdict.blockers,
    missingUiComponents: auditVerdict.missingUiComponents,
    consistencyReportPath,
  };
}

// ===========================================================================
// Phase 2: 曳光弹拆单 + 自动派生执行处方 + Gate 1/2 确定性校验
// ===========================================================================
phase("Phase 2: 曳光弹拆单、处方派生与确定性门禁");

const plannerPersona = await loadPersona("delivery-planner");
const planner = agent(`交付拆单·v${planVersion}`, { system: plannerPersona });

let reviewerAssignment = "";
let reviewFeedback = "";
let planApproved = false;

for (let cycle = 1; cycle <= maxReworkRounds + 1; cycle++) {
  let gatePassed = false;
  let lastGateError = "";

  for (let round = 1; round <= maxReworkRounds + 1; round++) {
    await planner.ask(
      formatAssignment({
        id: `PLAN-c${cycle}-r${round}-${planVersion}`,
        role: "delivery-planner",
        responsibility: `基于 ${assetBoardPath}、${consistencyReportPath} 与各子系统整体设计，产出 ${roadmapPath} 与 ${issuesPlanPath}（plan_version="${planVersion}"）。只需准确声明业务切片与风险事实（slice_type、estimated_scope、risk_tags、depends_on、write_paths、docs_anchors、acceptance_criteria 及每条 1:1 绑定的 command），difficulty_tier 与 required_blocks 将由确定性脚本自动派生。${reviewFeedback ? `\n独立审查反馈：\n${reviewFeedback}` : ""}${lastGateError ? `\n上一轮确定性门禁报错：\n${lastGateError}` : ""}`,
        inputs: [
          "blueprint/01-Issue拆解与DAG编排规范.md",
          "blueprint/03-Issue标准载荷与执行层动态拼装规范.md",
          "schemas/issues-plan.schema.json",
          assetBoardPath,
          consistencyReportPath,
        ],
        outputs: [roadmapPath, issuesPlanPath],
        forbidden: [
          "严禁修改任何子系统设计文档",
          "严禁大段复制 SPEC.md 正文，必须使用精确 docs_anchors",
          "严禁删除已有已发布条目的 plan_key 与 external_issue_ref",
        ],
        doneWhen: ["issues-plan.json 通过 Gate 1 (--enrich) 与 Gate 2"],
      }),
    );

    const g1 = await world.run(
      "python3",
      buildGateArgs("1", projectRoot, { enrich: true, outPath: scheduleOutPath }),
    );
    const g2 = await world.run("python3", buildGateArgs("2", projectRoot));

    if (g1.exitCode === 0 && g2.exitCode === 0) {
      gatePassed = true;
      lastGateError = "";
      break;
    }
    lastGateError = `${g1.stdout}\n${g1.stderr}\n${g2.stdout}\n${g2.stderr}`.trim();
    log(`Gate 1/2 第 ${round} 轮未通过，回传 delivery-planner 修复`);
  }

  if (!gatePassed) {
    throw new Error(`Gate 1/2 确定性校验在自动返工后仍未通过：\n${lastGateError}`);
  }

  // =========================================================================
  // Phase 3: 独立只读计划审查（新实例，不共享 Phase 1 上下文）
  // =========================================================================
  phase("Phase 3: 独立计划审查与 Dry-Run 预览登记");

  reviewerAssignment = `计划审查-c${cycle}·v${planVersion}`;
  const reviewer = agent(reviewerAssignment, { system: auditorPersona });
  const rev = await reviewer.ask<PlanReviewVerdict>(
    formatAssignment({
      id: `REVIEW-c${cycle}-${planVersion}`,
      role: "delivery-auditor",
      responsibility: `执行职责 B：独立审查 ${issuesPlanPath}（含自动派生的 T1–T4 处方）、${roadmapPath} 与 ${scheduleOutPath}，核对是否存在水平切片、遗漏共享基建或单会话不可执行问题。`,
      inputs: [
        "blueprint/01-Issue拆解与DAG编排规范.md",
        "blueprint/03-Issue标准载荷与执行层动态拼装规范.md",
        issuesPlanPath,
        roadmapPath,
        scheduleOutPath,
        consistencyReportPath,
      ],
      outputs: ["结构化 PlanReviewVerdict 返回值"],
      forbidden: ["严格只读：严禁修改任何文件"],
      doneWhen: ["返回明确的 PASS 或 FAIL 及具体修改指引"],
    }),
  );

  report({ phase: `Phase 3 Review (Cycle ${cycle})`, status: rev.status, reviewer: reviewerAssignment });

  if (rev.status === "PASS") {
    planApproved = true;
    break;
  }
  if (cycle > maxReworkRounds) {
    throw new Error(`独立计划审查在 ${maxReworkRounds} 轮后仍未收敛：\n${rev.feedback}`);
  }
  reviewFeedback = rev.feedback;
}

if (!planApproved) {
  throw new Error("交付计划未在最大轮次内通过独立审查。");
}

// 确定性 Dry-Run 渲染全部标准 Issue 预览 + 登记 ASSETS.md + Gate 3 核验
// 资产看板登记统一走 publish_issues.py --register（复用其内部封装的 asset_board.upsert_asset），
// 避免工作流再直接依赖套件外的相对路径脚本。
const dryRun = await world.run("python3", [
  "scripts/publish_issues.py",
  "--project-root",
  projectRoot,
  "--dry-run",
  "--register",
]);
if (dryRun.exitCode !== 0) {
  throw new Error(`Dry-Run 预览渲染与 ASSETS.md 登记失败：\n${dryRun.stdout}\n${dryRun.stderr}`);
}

const gate3 = await world.run("python3", buildGateArgs("3", projectRoot));
if (gate3.exitCode !== 0) {
  throw new Error(`Gate 3 交付计划登记检查失败：\n${gate3.stdout}\n${gate3.stderr}`);
}

await artifact.file("issues-plan", issuesPlanPath, {
  title: `平台无关 Issue 计划与执行处方 (v${planVersion})`,
  description: "已自动派生 T1–T4 难度、必选积木、就绪前沿与关键路径；审阅满意后执行 --apply 幂等提单。",
  primary: true,
});
await artifact.file("roadmap", roadmapPath, {
  title: `演进波次路线图 (v${planVersion})`,
});
await artifact.file("asset-board", assetBoardPath, {
  title: "项目资产看板",
});
report({ phase: "Phase 3", status: "PLAN_READY", reviewer: reviewerAssignment, assetBoardPath });

return {
  status: "plan_ready",
  planVersion,
  issuesPlanPath,
  roadmapPath,
  renderedPreviewDir: `${planDir}/rendered-issues/`,
  assetBoardPath,
  nextApplyCommand: `python3 scripts/publish_issues.py --project-root ${projectRoot} --apply`,
};
