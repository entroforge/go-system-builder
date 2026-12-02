interface DemoReport {
  status: "complete" | "waiting_design" | "waiting_human" | "blocked";
  processed: string[];
  routes: string[];
  dcr?: DesignChangeRequest;
  evidence: string[];
}

interface WorkerResult {
  route: Route;
  evidence: string[];
}

artifact.board("routes", {
  title: "返工路由",
  key: "findingId",
  status: "status",
  columns: ["received", "routed", "waiting_design", "waiting_human", "closed", "blocked"],
  detail: [{ field: "route" }],
});

const findingsPath = String(args.findingsPath ?? "docs/handoff/demo-findings.json");
const raw = await files.read(findingsPath);
const findings = JSON.parse(raw) as Finding[];
const counter = initialLoopCounter();
const processed: string[] = [];
const routes: string[] = [];
const evidence: string[] = [];

phase("读取发现并计算初始路由");
log(`loaded ${findings.length} findings from ${findingsPath}`);

for (const finding of findings) {
  let route = routeForFinding(finding);
  let rounds = 0;

  while (
    rounds < 8 &&
    !isTerminalRoute(route) &&
    !isCrossWorkflowRoute(route) &&
    !isHumanRoute(route)
  ) {
    rounds += 1;
    const applied = applyRoute(counter, route, DEFAULT_LOOP_POLICY);
    counter = applied.counter;
    route = applied.route;
    const summary = routeSummary(route);
    routes.push(`${finding.id}: ${summary}`);
    report({ findingId: finding.id, status: "routed", route: summary }, "routes");

    if (!applied.allowed || isTerminalRoute(route)) break;
    const stage = nextStage(route);
    if (stage === undefined) break;

    phase("执行当前路由指向的阶段");
    const result = await agent(`worker-${finding.id}-${rounds}`, {
      system:
        `You execute one bounded ${stage} responsibility for finding ${finding.id}. ` +
        "Read the actual repository materials, do the professional work, and return the next Route. " +
        "Never invent evidence or mark an impossible check passed; escalate if a human decision is required.",
    }).ask<WorkerResult>(
      `Finding: ${JSON.stringify(finding)}\n` +
        `Current route: ${JSON.stringify(route)}\n` +
        `Execute ${stage} and return the next route plus actual evidence paths.`,
    );
    evidence.push(...result.evidence);
    route = result.route;
  }

  if (isCrossWorkflowRoute(route)) {
    const target = finding.classification === "program_defect" ? "program" : "requirement";
    const baselineManifestPath =
      target === "program"
        ? String(args.programManifestPath ?? "docs/handoff/program-manifest.json")
        : String(args.designManifestPath ?? "docs/handoff/design-manifest.json");
    const baselineManifestVersion =
      target === "program"
        ? String(args.programManifestVersion ?? "1")
        : String(args.designManifestVersion ?? "1");
    const programScenario =
      target === "program"
        ? finding.programScenario ?? programScenarioForAreas(finding.impactedAreas)
        : undefined;
    const dcr = createDesignChangeRequest({
      id: `DCR-${finding.id}`,
      reqId: String(args.reqId ?? "REQ-DEMO"),
      sourceWorkflow: "implementation",
      sourceStage: finding.stage,
      findingIds: [finding.id],
      evidencePaths: evidence,
      baselineManifestPath,
      baselineManifestVersion,
      target,
      programScenario,
      impactedReqIds: [String(args.reqId ?? "REQ-DEMO")],
      classification: finding.classification === "program_defect" ? "program_defect" : "design_defect",
      problem: finding.summary,
      impactedAreas: finding.impactedAreas,
      requestedOutcome:
        target === "program"
          ? "Revise the program baseline and list every affected requirement."
          : "Revise the affected requirement design and produce a new Design Manifest.",
      constraints: ["Preserve existing implementation evidence.", "Revalidate all impacted stages."],
    });
    const dcrPath = `docs/handoff/design-change-requests/${dcr.id}.json`;
    await agent(`scribe-${dcr.id}`, {
      system: "Write only the exact JSON file requested. Do not modify any other file.",
    }).ask<string>(`Write this Design Change Request to ${dcrPath}:\n${JSON.stringify(dcr, null, 2)}`);
    await artifact.file(`dcr-${dcr.id}`, dcrPath, { title: dcr.id, primary: true });
    report({ findingId: finding.id, status: "waiting_design", route: dcr.id }, "routes");
    const report: DemoReport = {
      status: "waiting_design",
      processed: [...processed, finding.id],
      routes,
      dcr,
      evidence,
    };
    return report;
  }

  if (isHumanRoute(route)) {
    const decision = await agent(`human-gate-${finding.id}`, {
      system:
        "You are a human gateway. Ask for the explicit human decision with its evidence and impact. " +
        "Do not infer approval from silence or prior authorization.",
    }).ask<string>(`Human decision required: ${route.reason}\nEvidence: ${JSON.stringify(evidence)}`);
    report({ findingId: finding.id, status: "waiting_human", route: decision }, "routes");
    const report: DemoReport = {
      status: "waiting_human",
      processed: [...processed, finding.id],
      routes,
      evidence,
    };
    return report;
  }

  processed.push(finding.id);
  report(
    { findingId: finding.id, status: isTerminalRoute(route) ? "blocked" : "closed", route: routeSummary(route) },
    "routes",
  );
}

const blocked = routes.some((route) => route.includes("blocked"));
const report: DemoReport = {
  status: blocked ? "blocked" : "complete",
  processed,
  routes,
  evidence,
};

await artifact.markdown(
  "route-report",
  [
    "# 返工路由报告",
    "",
    `- 处理发现：${processed.length}`,
    `- 路由记录：${routes.length}`,
    `- 状态：${report.status}`,
    "",
    ...routes.map((route) => `- ${route}`),
  ].join("\n"),
  { title: "返工路由报告", primary: true },
);

return report;
