// Pure TypeScript state machine, persona stripping and Assignment formatting for WF-E1.
// Built into workflows/issue-delivery.dwf.ts by tools/workflow-kit/build.py.

export interface Assignment {
  id: string;
  role: string;
  responsibility: string;
  inputs: string[];
  outputs: string[];
  forbidden: string[];
  doneWhen: string[];
}

export type DeliveryPhase = "preflight" | "build" | "test" | "investigate" | "publish" | "done";
export type DeliveryStatus = "running" | "wait_human" | "blocked" | "blocked::design" | "pr_opened";

export interface DeliveryState {
  phase: DeliveryPhase;
  status: DeliveryStatus;
  staticRound: number;
  directRound: number;
  sameFailureCount: number;
  lastFailureFingerprint: string;
  investigationRound: number;
  repairRound: number;
  repairMode: boolean;
  slotReleased: boolean;
  reason: string;
}

export type DeliveryEvent =
  | { type: "preflight_passed" }
  | { type: "preflight_failed"; reason: string }
  | { type: "static_failed" }
  | { type: "static_passed" }
  | { type: "tests_passed" }
  | { type: "tests_failed"; fingerprint: string }
  | { type: "direct_repair_started" }
  | { type: "investigation_started" }
  | { type: "repair_contract_received" }
  | { type: "design_conflict"; reason: string }
  | { type: "human_redline"; reason: string }
  | { type: "blocked"; reason: string }
  | { type: "pr_opened" }
  | { type: "slot_released" };

export const MAX_STATIC_ROUNDS = 2;
export const MAX_DIRECT_ROUNDS = 2;
export const MAX_REPAIR_ROUNDS = 2;

export function initialDeliveryState(): DeliveryState {
  return {
    phase: "preflight",
    status: "running",
    staticRound: 0,
    directRound: 0,
    sameFailureCount: 0,
    lastFailureFingerprint: "",
    investigationRound: 0,
    repairRound: 0,
    repairMode: false,
    slotReleased: false,
    reason: "",
  };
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
    ...a.inputs.map((p) => `- ${p}`),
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

export function failureFingerprint(input: {
  ac_id: string;
  test_file: string;
  test_name: string;
  expected: string;
  actual: string;
}): string {
  const normalize = (value: string): string => value.replace(/\s+/g, " ").trim();
  return [
    input.ac_id,
    input.test_file,
    input.test_name,
    normalize(input.expected),
    normalize(input.actual),
  ].join("|");
}

export function isTerminal(state: DeliveryState): boolean {
  return state.status === "wait_human" || state.status === "blocked" || state.status === "blocked::design" || state.status === "pr_opened";
}

export function deliveryBranch(planKey: string): string {
  return `feat/${planKey.toLowerCase()}-delivery`;
}

export function dcrArtifactPath(artifactsDir: string): string {
  return `${artifactsDir}/investigation/dcr.md`;
}

export function transition(state: DeliveryState, event: DeliveryEvent): DeliveryState {
  if (state.status !== "running") {
    if (event.type === "slot_released") {
      return { ...state, slotReleased: true };
    }
    throw new Error(`终态 ${state.status} 不接受事件 ${event.type}`);
  }

  switch (event.type) {
    case "preflight_passed":
      if (state.phase !== "preflight") throw new Error("preflight_passed 仅允许在 preflight 阶段");
      return { ...state, phase: "build" };
    case "preflight_failed":
      return { ...state, phase: "done", status: "blocked", reason: event.reason };
    case "static_failed":
      if (state.phase !== "build") throw new Error("static_failed 仅允许在 build 阶段");
      {
        const staticRound = state.staticRound + 1;
        if (staticRound > MAX_STATIC_ROUNDS) {
          return { ...state, staticRound, phase: "done", status: "blocked", reason: "静态底线连续失败超过上限" };
        }
        return { ...state, staticRound };
      }
    case "static_passed":
      if (state.phase !== "build") throw new Error("static_passed 仅允许在 build 阶段");
      return { ...state, phase: "test", staticRound: 0 };
    case "tests_passed":
      if (state.phase !== "test") throw new Error("tests_passed 仅允许在 test 阶段");
      return { ...state, phase: "publish", repairMode: false };
    case "tests_failed":
      if (state.phase !== "test") throw new Error("tests_failed 仅允许在 test 阶段");
      {
        const directRound = state.directRound + 1;
        const sameFailureCount = state.lastFailureFingerprint === event.fingerprint
          ? state.sameFailureCount + 1
          : 1;
        if (state.repairMode) {
          const repairRound = state.repairRound + 1;
          if (repairRound > MAX_REPAIR_ROUNDS) {
            return {
              ...state,
              directRound,
              sameFailureCount,
              lastFailureFingerprint: event.fingerprint,
              repairRound,
              phase: "done",
              status: "blocked",
              reason: "Investigator 修复后仍未收敛",
            };
          }
          return {
            ...state,
            directRound,
            sameFailureCount,
            lastFailureFingerprint: event.fingerprint,
            repairRound,
            phase: "build",
          };
        }
        if (directRound >= MAX_DIRECT_ROUNDS || sameFailureCount >= MAX_DIRECT_ROUNDS) {
          return {
            ...state,
            directRound,
            sameFailureCount,
            lastFailureFingerprint: event.fingerprint,
            phase: "investigate",
          };
        }
        return { ...state, directRound, sameFailureCount, lastFailureFingerprint: event.fingerprint };
      }
    case "direct_repair_started":
      if (state.phase !== "test") throw new Error("direct_repair_started 仅允许在 test 阶段");
      return { ...state, phase: "build", staticRound: 0 };
    case "investigation_started":
      if (state.phase !== "investigate") throw new Error("investigation_started 仅允许在 investigate 阶段");
      return { ...state, investigationRound: state.investigationRound + 1 };
    case "repair_contract_received":
      if (state.phase !== "investigate") throw new Error("repair_contract_received 仅允许在 investigate 阶段");
      return { ...state, phase: "build", repairMode: true, repairRound: 0, staticRound: 0 };
    case "design_conflict":
      if (state.phase !== "test" && state.phase !== "investigate") {
        throw new Error("design_conflict 仅允许在 test 或 investigate 阶段");
      }
      return { ...state, phase: "done", status: "blocked::design", reason: event.reason };
    case "human_redline":
      return { ...state, phase: "done", status: "wait_human", reason: event.reason };
    case "blocked":
      return { ...state, phase: "done", status: "blocked", reason: event.reason };
    case "pr_opened":
      if (state.phase !== "publish") throw new Error("pr_opened 仅允许在 publish 阶段");
      return { ...state, phase: "done", status: "pr_opened" };
    case "slot_released":
      return { ...state, slotReleased: true };
  }
}

export function parseJson<T>(text: string): T {
  return JSON.parse(text) as T;
}

export function scriptArgs(skillRoot: string, script: string, args: string[]): string[] {
  return [`${skillRoot}/scripts/${script}`, ...args];
}
