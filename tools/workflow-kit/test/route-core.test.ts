import test from "node:test";
import assert from "node:assert/strict";
import {
  DEFAULT_LOOP_POLICY,
  applyRoute,
  createDesignChangeRequest,
  initialLoopCounter,
  isCrossWorkflowRoute,
  isHumanRoute,
  isTerminalRoute,
  nextStage,
  programScenarioForAreas,
  revalidationScope,
  routeForFinding,
  routeSummary,
  workflowForProgramScenario,
} from "../route-core.ts";

function finding(classification: Parameters<typeof routeForFinding>[0]["classification"]) {
  return {
    id: "FIND-001",
    stage: "S7" as const,
    classification,
    summary: `${classification} summary`,
    evidence: ["docs/reports/review/FIND-001.md"],
    impactedAreas: ["contract"],
  };
}

test("implementation defects route to investigation", () => {
  const route = routeForFinding(finding("implementation_defect"));
  assert.equal(route.kind, "investigate");
  assert.equal(nextStage(route), "S8");
});

test("design defects route back to requirement design", () => {
  const route = routeForFinding(finding("design_defect"));
  assert.equal(route.kind, "return_to_design");
  assert.equal(route.targetWorkflow, "requirement_design");
  assert.equal(isCrossWorkflowRoute(route), true);
  assert.equal(nextStage(route), undefined);
});

test("program defects route to the affected program scenario", () => {
  const route = routeForFinding(finding("program_defect"));
  assert.equal(route.kind, "return_to_design");
  assert.equal(route.targetWorkflow, "shared_contracts");
  assert.match(routeSummary(route), /return_to_design -> shared_contracts/);
});

test("program scenarios map to explicit workflow ids", () => {
  assert.equal(workflowForProgramScenario("charter"), "program_charter");
  assert.equal(workflowForProgramScenario("ui-design-system"), "ui_design_system");
  assert.equal(workflowForProgramScenario("assembly"), "program_assembly");
  assert.equal(programScenarioForAreas(["architecture"]), "architecture");
  assert.equal(programScenarioForAreas(["ui", "component"]), "ui-design-system");
  assert.equal(programScenarioForAreas(["unknown"]), "assembly");
});

test("requirement changes wait for a human", () => {
  const route = routeForFinding(finding("requirement_change"));
  assert.equal(route.kind, "wait_human");
  assert.equal(isHumanRoute(route), true);
});

test("environment blockers and false positives do not enter repair", () => {
  assert.equal(routeForFinding(finding("environment_blocker")).kind, "blocked");
  assert.equal(routeForFinding(finding("false_positive")).kind, "continue");
});

test("acceptance gaps route to S10", () => {
  const route = routeForFinding(finding("acceptance_gap"));
  assert.equal(route.kind, "reaccept");
  assert.equal(nextStage(route), "S10");
});

test("route counters increment and exhaust at the configured limit", () => {
  let counter = initialLoopCounter();
  let route = routeForFinding(finding("implementation_defect"));
  for (let round = 0; round < DEFAULT_LOOP_POLICY.maxInvestigationRounds; round += 1) {
    const applied = applyRoute(counter, route, DEFAULT_LOOP_POLICY);
    counter = applied.counter;
    assert.equal(applied.allowed, true);
  }
  const exhausted = applyRoute(counter, route, DEFAULT_LOOP_POLICY);
  assert.equal(exhausted.allowed, false);
  assert.equal(exhausted.exhausted, true);
  assert.equal(exhausted.route.kind, "blocked");
  assert.equal(isTerminalRoute(exhausted.route), true);
});

test("cross-workflow and human routes do not consume repair rounds", () => {
  const counter = initialLoopCounter();
  const design = applyRoute(counter, routeForFinding(finding("design_defect")), DEFAULT_LOOP_POLICY);
  const human = applyRoute(counter, routeForFinding(finding("requirement_change")), DEFAULT_LOOP_POLICY);
  assert.deepEqual(design.counter, counter);
  assert.deepEqual(human.counter, counter);
});

test("route summaries include the destination stage", () => {
  const route = routeForFinding(finding("implementation_defect"));
  assert.match(routeSummary(route), /investigate -> S8/);
});

test("design change requests preserve source and baseline information", () => {
  const dcr = createDesignChangeRequest({
    id: "DCR-001",
    reqId: "REQ-001",
    sourceWorkflow: "implementation",
    sourceStage: "S7",
    findingIds: ["FIND-001"],
    evidencePaths: ["docs/reports/review/FIND-001.md"],
    baselineManifestPath: "docs/handoff/design-manifest.json",
    baselineManifestVersion: "2",
    target: "requirement",
    impactedReqIds: ["REQ-001"],
    classification: "design_defect",
    problem: "Contract cannot represent the required state transition.",
    impactedAreas: ["contract", "task"],
    requestedOutcome: "Revise the contract and affected tasks.",
    constraints: ["Preserve existing implementation evidence."],
  });
  assert.equal(dcr.schema_version, "1.0");
  assert.equal(dcr.source.workflow, "implementation");
  assert.equal(dcr.current_baseline_manifest.version, "2");
  assert.equal(dcr.target, "requirement");
  assert.deepEqual(dcr.impacted_req_ids, ["REQ-001"]);
  assert.equal(dcr.status, "open");
});

test("program change requests list every impacted requirement", () => {
  const dcr = createDesignChangeRequest({
    id: "DCR-PROGRAM-001",
    reqId: "REQ-001",
    sourceWorkflow: "implementation",
    sourceStage: "S10",
    findingIds: ["FIND-001"],
    evidencePaths: ["docs/reports/release-audits/audit.md"],
    baselineManifestPath: "docs/handoff/program-manifest.json",
    baselineManifestVersion: "3",
    target: "program",
    programScenario: "shared-contracts",
    impactedReqIds: ["REQ-001", "REQ-002", "REQ-003"],
    classification: "program_defect",
    problem: "The shared component contract cannot support the release audit.",
    impactedAreas: ["architecture", "contract"],
    requestedOutcome: "Revise the program baseline and revalidate all impacted requirements.",
    constraints: ["Preserve the previous Program Manifest."],
  });
  assert.equal(dcr.target, "program");
  assert.equal(dcr.program_scenario, "shared-contracts");
  assert.equal(dcr.current_baseline_manifest.path, "docs/handoff/program-manifest.json");
  assert.deepEqual(dcr.impacted_req_ids, ["REQ-001", "REQ-002", "REQ-003"]);
});

test("revalidation scope expands for baseline changes", () => {
  assert.deepEqual(revalidationScope(["evidence"]), ["S10"]);
  assert.deepEqual(revalidationScope(["contract"]), ["S6", "S7"]);
  assert.deepEqual(revalidationScope(["requirement"]), ["S10", "S6", "S7"]);
});
