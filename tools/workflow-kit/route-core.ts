export type ProgramScenario =
  | "charter"
  | "architecture"
  | "ui-design-system"
  | "prototypes"
  | "shared-contracts"
  | "req-portfolio"
  | "assembly";

export type WorkflowId =
  | "program_charter"
  | "architecture_baseline"
  | "ui_design_system"
  | "prototype_design"
  | "shared_contracts"
  | "req_portfolio"
  | "program_assembly"
  | "requirement_design"
  | "implementation";

export type ProgramStageId = "P1" | "P2" | "P3" | "P4" | "P5" | "P6";
export type RequirementStageId = "S1" | "S2" | "S3" | "S4" | "S5" | "S6" | "S7" | "S8" | "S9" | "S10" | "S11";
export type StageId = ProgramStageId | RequirementStageId;

export type RouteKind =
  | "continue"
  | "revise"
  | "investigate"
  | "repair"
  | "fresh_s7"
  | "reaccept"
  | "return_to_design"
  | "wait_human"
  | "blocked"
  | "complete";

export type FindingClassification =
  | "implementation_defect"
  | "design_defect"
  | "program_defect"
  | "requirement_change"
  | "environment_blocker"
  | "acceptance_gap"
  | "false_positive";

export interface Finding {
  id: string;
  stage: StageId;
  classification: FindingClassification;
  summary: string;
  evidence: string[];
  impactedAreas: string[];
  programScenario?: ProgramScenario;
}

export interface Route {
  kind: RouteKind;
  reason: string;
  to?: StageId;
  findingIds?: string[];
  contractId?: string;
  changeRequestId?: string;
  targetWorkflow?: WorkflowId;
  round?: number;
}

export interface StageOutcome<T = unknown> {
  stage: StageId;
  status: "ready" | "needs_route" | "waiting_human" | "blocked" | "complete";
  route: Route;
  data?: T;
  artifacts: string[];
  findings: Finding[];
  evidence: string[];
}

export interface LoopPolicy {
  maxReviewRounds: number;
  maxInvestigationRounds: number;
  maxRepairRounds: number;
  maxFreshS7Rounds: number;
  maxReacceptRounds: number;
}

export const DEFAULT_LOOP_POLICY: LoopPolicy = {
  maxReviewRounds: 3,
  maxInvestigationRounds: 3,
  maxRepairRounds: 3,
  maxFreshS7Rounds: 5,
  maxReacceptRounds: 2,
};

export interface LoopCounter {
  review: number;
  investigation: number;
  repair: number;
  freshS7: number;
  reaccept: number;
}

export interface RouteApplication {
  counter: LoopCounter;
  allowed: boolean;
  exhausted: boolean;
  route: Route;
}

export interface DesignChangeRequestInput {
  id: string;
  reqId: string;
  sourceWorkflow: WorkflowId;
  sourceStage: StageId;
  findingIds: string[];
  evidencePaths: string[];
  baselineManifestPath: string;
  baselineManifestVersion: string;
  target: "program" | "requirement";
  programScenario?: ProgramScenario;
  impactedReqIds: string[];
  classification: "program_defect" | "design_defect" | "requirement_change";
  problem: string;
  impactedAreas: string[];
  requestedOutcome: string;
  constraints: string[];
}

export interface DesignChangeRequest {
  schema_version: "1.0";
  id: string;
  req_id: string;
  source: {
    workflow: WorkflowId;
    stage: StageId;
    finding_ids: string[];
    evidence_paths: string[];
  };
  current_baseline_manifest: {
    path: string;
    version: string;
  };
  target: "program" | "requirement";
  program_scenario?: ProgramScenario;
  impacted_req_ids: string[];
  classification: "program_defect" | "design_defect" | "requirement_change";
  problem: string;
  evidence: string[];
  impacted_areas: string[];
  requested_outcome: string;
  constraints: string[];
  status: "open";
}

export function initialLoopCounter(): LoopCounter {
  return { review: 0, investigation: 0, repair: 0, freshS7: 0, reaccept: 0 };
}

export function workflowForProgramScenario(scenario: ProgramScenario): WorkflowId {
  switch (scenario) {
    case "charter":
      return "program_charter";
    case "architecture":
      return "architecture_baseline";
    case "ui-design-system":
      return "ui_design_system";
    case "prototypes":
      return "prototype_design";
    case "shared-contracts":
      return "shared_contracts";
    case "req-portfolio":
      return "req_portfolio";
    case "assembly":
      return "program_assembly";
  }
}

export function programScenarioForAreas(areas: string[]): ProgramScenario {
  for (const area of areas) {
    switch (area) {
      case "intent":
      case "scope":
      case "success":
        return "charter";
      case "architecture":
      case "module":
        return "architecture";
      case "ui":
      case "design-system":
      case "component":
        return "ui-design-system";
      case "prototype":
      case "user-flow":
        return "prototypes";
      case "contract":
      case "shared-model":
      case "platform":
        return "shared-contracts";
      case "req-portfolio":
      case "roadmap":
        return "req-portfolio";
      case "assembly":
        return "assembly";
    }
  }
  return "assembly";
}

export function routeForFinding(finding: Finding): Route {
  switch (finding.classification) {
    case "implementation_defect":
      return { kind: "investigate", to: "S8", reason: finding.summary, findingIds: [finding.id] };
    case "design_defect":
      return {
        kind: "return_to_design",
        targetWorkflow: "requirement_design",
        reason: finding.summary,
        findingIds: [finding.id],
      };
    case "program_defect": {
      const scenario = finding.programScenario ?? programScenarioForAreas(finding.impactedAreas);
      return {
        kind: "return_to_design",
        targetWorkflow: workflowForProgramScenario(scenario),
        reason: finding.summary,
        findingIds: [finding.id],
      };
    }
    case "requirement_change":
      return { kind: "wait_human", reason: finding.summary, findingIds: [finding.id] };
    case "environment_blocker":
      return { kind: "blocked", reason: finding.summary, findingIds: [finding.id] };
    case "acceptance_gap":
      return { kind: "reaccept", to: "S10", reason: finding.summary, findingIds: [finding.id] };
    case "false_positive":
      return { kind: "continue", reason: `false positive: ${finding.summary}`, findingIds: [finding.id] };
  }
}

function counterKey(route: Route): keyof LoopCounter | undefined {
  switch (route.kind) {
    case "revise":
      return "review";
    case "investigate":
      return "investigation";
    case "repair":
      return "repair";
    case "fresh_s7":
      return "freshS7";
    case "reaccept":
      return "reaccept";
    default:
      return undefined;
  }
}

function limitFor(key: keyof LoopCounter, policy: LoopPolicy): number {
  switch (key) {
    case "review":
      return policy.maxReviewRounds;
    case "investigation":
      return policy.maxInvestigationRounds;
    case "repair":
      return policy.maxRepairRounds;
    case "freshS7":
      return policy.maxFreshS7Rounds;
    case "reaccept":
      return policy.maxReacceptRounds;
  }
}

export function applyRoute(counter: LoopCounter, route: Route, policy: LoopPolicy): RouteApplication {
  const key = counterKey(route);
  if (key === undefined) {
    return { counter, allowed: true, exhausted: false, route };
  }
  const next = { ...counter, [key]: counter[key] + 1 };
  const exhausted = next[key] > limitFor(key, policy);
  return {
    counter: next,
    allowed: !exhausted,
    exhausted,
    route: exhausted ? { kind: "blocked", reason: `${route.kind} exhausted after ${next[key]} rounds` } : route,
  };
}

export function nextStage(route: Route): StageId | undefined {
  switch (route.kind) {
    case "continue":
    case "revise":
      return route.to;
    case "investigate":
      return "S8";
    case "repair":
      return "S9";
    case "fresh_s7":
      return "S7";
    case "reaccept":
      return "S10";
    default:
      return undefined;
  }
}

export function isTerminalRoute(route: Route): boolean {
  return route.kind === "complete" || route.kind === "blocked";
}

export function isCrossWorkflowRoute(route: Route): boolean {
  return route.kind === "return_to_design";
}

export function isHumanRoute(route: Route): boolean {
  return route.kind === "wait_human";
}

export function routeSummary(route: Route): string {
  const target = nextStage(route);
  const workflow = route.targetWorkflow ? ` -> ${route.targetWorkflow}` : "";
  return `${route.kind}${target ? ` -> ${target}` : workflow}: ${route.reason}`;
}

export function createDesignChangeRequest(input: DesignChangeRequestInput): DesignChangeRequest {
  return {
    schema_version: "1.0",
    id: input.id,
    req_id: input.reqId,
    source: {
      workflow: input.sourceWorkflow,
      stage: input.sourceStage,
      finding_ids: input.findingIds,
      evidence_paths: input.evidencePaths,
    },
    current_baseline_manifest: {
      path: input.baselineManifestPath,
      version: input.baselineManifestVersion,
    },
    target: input.target,
    program_scenario: input.programScenario,
    impacted_req_ids: input.impactedReqIds,
    classification: input.classification,
    problem: input.problem,
    evidence: input.evidencePaths,
    impacted_areas: input.impactedAreas,
    requested_outcome: input.requestedOutcome,
    constraints: input.constraints,
    status: "open",
  };
}

export function revalidationScope(changedAreas: string[]): StageId[] {
  const stages = new Set<StageId>();
  for (const area of changedAreas) {
    switch (area) {
      case "requirement":
        stages.add("S6");
        stages.add("S7");
        stages.add("S10");
        break;
      case "architecture":
        stages.add("S6");
        stages.add("S7");
        stages.add("S10");
        break;
      case "contract":
        stages.add("S6");
        stages.add("S7");
        break;
      case "task":
        stages.add("S6");
        stages.add("S7");
        break;
      case "acceptance":
        stages.add("S7");
        stages.add("S10");
        break;
      case "evidence":
        stages.add("S10");
        break;
      default:
        stages.add("S7");
        break;
    }
  }
  return [...stages].sort();
}
