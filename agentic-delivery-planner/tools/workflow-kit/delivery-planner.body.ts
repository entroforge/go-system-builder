/* zcode-workflow
description: S4-S5 跨子系统收口、Issue DAG 拆解与平台无关幂等提单工作流
whenToUse: 当一个或多个子系统完成整体设计（ready_for_assembly）准备进入 S6 编码阶段，或推进下一个演进波次时运行。依次执行只读跨子系统一致性审计（C1-C8）→ Steel Thread 与 SPIDR Issue DAG 拆解 → Gate 1/2 确定性校验（环依赖、docs 锚点、粒度、风险难度一致、并发写冲突）与独立审查 → 人工拍板 → 平台无关按 plan_key 幂等提单并回写 external_issue_ref。
args:
  projectRoot:
    type: string
    description: 目标项目根目录路径（包含 docs/02-subsystems/ 与 docs/handoff/）
    default: .
  subsystems:
    type: string
    description: 可选：逗号分隔的纳入本次排期的子系统 ID 列表（留空则扫描全部 ready_for_assembly 子系统）
    default: ""
  mode:
    type: string
    description: 运行模式：plan_only（仅审计与生成 issues-plan.json）或 plan_and_publish（经人工批准后幂等提单至目标平台）
    default: plan_and_publish
  planVersion:
    type: string
    description: 本次交付计划 SemVer 版本号，如 "1.0.0"
    default: 1.0.0
  platformSkillPath:
    type: string
    description: 可选：目标平台操作 Skill 路径（如 .zcode/skills/github-ops/SKILL.md 或 gitlab-ops）
    default: ""
  maxReworkRounds:
    type: number
    description: 拆单门禁与独立计划审查的最大自动返工轮数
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

interface HumanApprovalDecision {
  /** 人工决策：approve（批准继续）、revise（按反馈调整拆单）或 abort（中止） */
  decision: "approve" | "revise" | "abort";
  /** 人工补充调整要求或说明 */
  notes: string;
}

interface PublishSummary {
  /** 实际识别到的目标平台（如 github / gitlab / gitea） */
  platform: string;
  /** 新建 Issue 数量 */
  createdCount: number;
  /** 幂等复用/更新 Issue 数量 */
  updatedCount: number;
  /** 失败或阻塞说明（全部成功则为空数组） */
  errors: string[];
}

const projectRoot = String(args.projectRoot ?? ".").trim() || ".";
const subsystems = String(args.subsystems ?? "").trim();
const mode = String(args.mode ?? "plan_and_publish") === "plan_only" ? "plan_only" : "plan_and_publish";
const planVersion = String(args.planVersion ?? "1.0.0").trim();
const platformSkillPath = String(args.platformSkillPath ?? "").trim();
const maxReworkRounds = Number(args.maxReworkRounds ?? 2);

const planDir = `${projectRoot}/docs/03-delivery-plan`;
const consistencyReportPath = `${planDir}/consistency-report.json`;
const roadmapPath = `${planDir}/roadmap.md`;
const issuesPlanPath = `${planDir}/issues-plan.json`;
const scheduleOutPath = `${planDir}/computed-schedule.json`;
const manifestPath = `${projectRoot}/docs/handoff/delivery-plan-manifest.json`;

async function loadPersona(role: string): Promise<string> {
  const raw = await files.read(`.zcode/agents/${role}.md`);
  return stripFrontmatter(raw);
}

// ===========================================================================
// Phase 0: Preflight & 输入盘点 (Gate 0)
// ===========================================================================
phase("Phase 0: Preflight & 输入盘点");

const gate0 = await world.run(
  "python3",
  buildGateArgs("0", projectRoot, { subsystems: subsystems || undefined }),
);
if (gate0.exitCode !== 0) {
  throw new Error(`Gate 0 上游子系统 Manifest 检查未通过：\n${gate0.stdout}\n${gate0.stderr}`);
}
report({ phase: "Phase 0", status: "PASS", projectRoot, subsystems: subsystems || "ALL" });

// ===========================================================================
// Phase 1: 只读跨子系统一致性审计 (C1-C8)
// ===========================================================================
phase("Phase 1: 只读跨子系统一致性审计 (C1–C8)");

const auditorPersona = await loadPersona("cross-subsystem-auditor");
const auditorAssignment = `跨子系统审计·v${planVersion}`;
const auditor = agent(auditorAssignment, { system: auditorPersona });

const auditVerdict = await auditor.ask<ConsistencyVerdict>(
  formatAssignment({
    id: `AUDIT-C1C8-${planVersion}`,
    role: "cross-subsystem-auditor",
    responsibility: `以严格只读视角对 ${projectRoot} 中纳入排期的子系统（${subsystems || "全部 ready_for_assembly 子系统"}）执行 C1–C8 跨子系统一致性审计，将报告写入 ${consistencyReportPath}（auditor_assignment="${auditorAssignment}"）。`,
    inputs: [
      "blueprint/00-总纲与跨子系统收口规范.md",
      "schemas/consistency-report.schema.json",
      `${projectRoot}/docs/handoff/subsystems/`,
      `${projectRoot}/docs/01-foundation/`,
    ],
    outputs: [consistencyReportPath],
    forbidden: ["严格只读：严禁修改 docs/00-charter/、docs/01-foundation/ 或 docs/02-subsystems/"],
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
    reason: "跨子系统一致性审计存在 BLOCKER 冲突，已阻断拆单与提单",
    blockers: auditVerdict.blockers,
    missingUiComponents: auditVerdict.missingUiComponents,
    consistencyReportPath,
  };
}

// ===========================================================================
// Phase 2 & 3: 曳光弹波次拆解 + Gate 1/2 确定性校验 + 独立审查 + Phase 4 人工拍板
// ===========================================================================
phase("Phase 2 & 3: 曳光弹波次拆解、确定性门禁与独立审查");

const plannerPersona = await loadPersona("delivery-planner-architect");
const reviewerPersona = await loadPersona("plan-reviewer");
const planner = agent(`交付拆单·v${planVersion}`, { system: plannerPersona });

let reviewerAssignment = "";
let revisionHint = "";
let approved = false;

for (let cycle = 1; cycle <= maxReworkRounds + 1; cycle++) {
  let gatePassed = false;
  let lastGateError = "";

  for (let round = 1; round <= maxReworkRounds + 1; round++) {
    await planner.ask(
      formatAssignment({
        id: `PLAN-c${cycle}-r${round}-${planVersion}`,
        role: "delivery-planner-architect",
        responsibility: `基于 ${consistencyReportPath} 与各子系统整体设计，产出 ${roadmapPath} 与 ${issuesPlanPath}（plan_version="${planVersion}"）。遵循 Steel Thread 曳光弹优先、SPIDR 拆单上限、风险-难度一致与并发写路径隔离。${revisionHint ? `\n本轮必须吸收的修改意见：${revisionHint}` : ""}${lastGateError ? `\n上一轮确定性门禁报错：\n${lastGateError}` : ""}`,
        inputs: [
          "blueprint/01-Issue拆解与DAG编排规范.md",
          "blueprint/03-Issue标准载荷与执行层动态拼装规范.md",
          "schemas/issues-plan.schema.json",
          consistencyReportPath,
        ],
        outputs: [roadmapPath, issuesPlanPath],
        forbidden: [
          "严禁修改任何子系统设计文档",
          "严禁大段复制 SPEC.md 正文，必须使用精确 docs_anchors",
          "严禁删除已有已发布条目的 plan_key 与 external_issue_ref",
        ],
        doneWhen: ["issues-plan.json 同时通过 Gate 1 与 Gate 2"],
      }),
    );

    const g1 = await world.run(
      "python3",
      buildGateArgs("1", projectRoot, { outPath: scheduleOutPath }),
    );
    const g2 = await world.run("python3", buildGateArgs("2", projectRoot));

    if (g1.exitCode === 0 && g2.exitCode === 0) {
      gatePassed = true;
      lastGateError = "";
      break;
    }
    lastGateError = `${g1.stdout}\n${g1.stderr}\n${g2.stdout}\n${g2.stderr}`.trim();
    log(`Gate 1/2 第 ${round} 轮校验未通过，回传 delivery-planner-architect 修复`);
  }

  if (!gatePassed) {
    throw new Error(`Gate 1/2 确定性校验在自动返工后仍未通过：\n${lastGateError}`);
  }

  // 独立只读计划审查
  reviewerAssignment = `计划审查-c${cycle}·v${planVersion}`;
  const reviewer = agent(reviewerAssignment, { system: reviewerPersona });
  const rev = await reviewer.ask<PlanReviewVerdict>(
    formatAssignment({
      id: `REVIEW-c${cycle}-${planVersion}`,
      role: "plan-reviewer",
      responsibility: `独立审查 ${issuesPlanPath}、${roadmapPath} 与 ${scheduleOutPath}，核对是否存在水平切片、遗漏共享基建或高风险低标问题。`,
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

  if (rev.status !== "PASS") {
    if (cycle > maxReworkRounds) {
      throw new Error(`独立计划审查在 ${maxReworkRounds} 轮后仍未收敛：\n${rev.feedback}`);
    }
    revisionHint = rev.feedback;
    continue;
  }

  // Phase 4: 原生 Escalation 人工拍板（提单前硬闸口）
  phase("Phase 4: 原生 Escalation 人工拍板");
  const approval = await planner.ask<HumanApprovalDecision>(
    `请读取 ${roadmapPath}、${issuesPlanPath} 与 ${scheduleOutPath}，整理一份精简的排期摘要（含 Milestone 列表、Issue 总数、关键路径 critical_path、首批可并发前沿 ready_frontier、T3/T4 高风险清单与任何 split_waiver_reason），通过原生 Escalation 向工程负责人请求批准（当前模式=${mode}）。严禁替人自动批准；收到明确回复后返回 decision="approve" | "revise" | "abort" 及 notes。`,
  );

  report({ phase: "Phase 4 Human Approval", decision: approval.decision, notes: approval.notes });

  if (approval.decision === "abort") {
    return {
      status: "aborted",
      reason: approval.notes || "工程负责人中止了本次交付计划",
      issuesPlanPath,
    };
  }
  if (approval.decision === "approve") {
    approved = true;
    break;
  }
  revisionHint = `人工拍板调整意见：${approval.notes}`;
}

if (!approved) {
  throw new Error("交付计划未在最大轮次内获得人工批准，已终止。");
}

// ===========================================================================
// Phase 5: 平台无关幂等提单（仅 plan_and_publish 模式）
// ===========================================================================
let publishSummary: PublishSummary | null = null;

if (mode === "plan_and_publish") {
  phase("Phase 5: 平台无关幂等提单");

  const publisherPersona = await loadPersona("issue-publisher");
  const publisher = agent(`幂等提单·v${planVersion}`, { system: publisherPersona });
  const pubInputs = [
    "blueprint/02-平台无关幂等提单与ZCode工作流规范.md",
    "blueprint/03-Issue标准载荷与执行层动态拼装规范.md",
    issuesPlanPath,
    scheduleOutPath,
  ];
  if (platformSkillPath) pubInputs.push(`目标平台操作 Skill：${platformSkillPath}`);

  publishSummary = await publisher.ask<PublishSummary>(
    formatAssignment({
      id: `PUBLISH-${planVersion}`,
      role: "issue-publisher",
      responsibility: `严格按 ${scheduleOutPath} 的 topo_order 拓扑序，探测当前仓库目标托管平台（或使用提供的平台 Skill），按 plan_key 先查后建/更新真实 Milestone 与 Issues（正文严格遵循 03 蓝图的 7 段结构 + issue-envelope 尾块），每成功一条立即将 external_issue_ref 回写至 ${issuesPlanPath}。`,
      inputs: pubInputs,
      outputs: [issuesPlanPath],
      forbidden: [
        "严禁增删计划条目或修改难度档位/required_blocks",
        "严禁跳过 plan_key 远端查重直接盲建",
        "严禁伪造 external_issue_ref",
      ],
      doneWhen: ["全部目标 Milestone 与 Issue 均已幂等同步并回写 external_issue_ref"],
    }),
  );

  report({ phase: "Phase 5 Publish", ...publishSummary });
  if (publishSummary.errors.length > 0) {
    throw new Error(`Phase 5 提单存在未解决错误（已保留已回写进度，可安全重跑恢复）：\n${publishSummary.errors.join("\n")}`);
  }
}

// ===========================================================================
// Phase 6: 终态核对与发布 Manifest (Gate 3)
// ===========================================================================
phase("Phase 6: 终态核对与发布 Manifest");

await planner.ask(
  formatAssignment({
    id: `MANIFEST-${planVersion}`,
    role: "delivery-planner-architect",
    responsibility: `汇总本次审计、审查、调度计算与提单结果，写出符合 schemas/delivery-plan-manifest.schema.json 的 ${manifestPath}（version="${planVersion}"，mode="${mode}"，consistency_review.auditor_assignment="${auditorAssignment}"，plan_review.reviewer_assignment="${reviewerAssignment}"）。`,
    inputs: [
      "schemas/delivery-plan-manifest.schema.json",
      consistencyReportPath,
      issuesPlanPath,
      scheduleOutPath,
    ],
    outputs: [manifestPath],
    forbidden: ["严禁篡改审查者 Assignment 名称或虚构 external_issue_ref"],
    doneWhen: ["delivery-plan-manifest.json 通过 Gate 3 校验"],
  }),
);

const gate3 = await world.run(
  "python3",
  buildGateArgs("3", projectRoot, { mode }),
);
if (gate3.exitCode !== 0) {
  throw new Error(`Gate 3 终态 Manifest 与提单映射校验失败：\n${gate3.stdout}\n${gate3.stderr}`);
}

await artifact.file("issues-plan", issuesPlanPath, {
  title: `平台无关 Issue 计划与执行处方 (v${planVersion})`,
  description: "含 DAG 依赖、Steel Thread、T1-T4 执行底线与 external_issue_ref 映射。",
  primary: true,
});
await artifact.file("roadmap", roadmapPath, {
  title: `演进波次路线图 (v${planVersion})`,
});
await artifact.file("delivery-manifest", manifestPath, {
  title: `Delivery Plan Manifest (v${planVersion})`,
});
report({ phase: "Phase 6", status: "READY", mode, manifestPath });

return {
  status: "ready",
  mode,
  planVersion,
  issuesPlanPath,
  roadmapPath,
  manifestPath,
  publishSummary,
};
