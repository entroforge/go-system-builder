// Pure TypeScript state machine, persona stripping, in-memory relay types, and
// Assignment formatting for WF-E1 (8-round zero-file-handoff negative feedback).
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
export type InvestigationVerdictKind =
  | "code_defect"
  | "test_defect"
  | "design_conflict"
  | "environment_blocker";

export interface TestFailureRelay {
  round: number;
  fingerprint: string;
  ac_id: string;
  test_file: string;
  test_name: string;
  repro_command: string;
  expected: string;
  actual: string;
  raw_output_tail: string;
  binary_artifacts?: {
    playwright_trace?: string;
    screenshot?: string;
  };
  testability_request?: string;
}

export interface InvestigationRelay {
  investigation_round: number;
  verdict: InvestigationVerdictKind;
  root_cause_key: string;
  root_cause: string;
  docs_anchor_refs: string[];
  evidence_refs: string[];
  target_files: string[];
  required_behavior: string;
  reverify_command: string;
  dcr_path?: string;
}

export interface TrajectoryEntry {
  round: number;
  phase: string;
  fingerprint?: string;
  verdict?: string;
  summary: string;
}

export interface DeliveryState {
  phase: DeliveryPhase;
  status: DeliveryStatus;
  staticRound: number;
  blackboxRound: number;
  sameFailureCount: number;
  noProgressRounds: number;
  lastFailureFingerprint: string;
  seenFingerprints: string[];
  investigationRound: number;
  activeRootCauseKey: string;
  postInvestigatorSameRootCount: number;
  authorizedTestFix: boolean;
  slotReleased: boolean;
  reason: string;
}

export type DeliveryEvent =
  | { type: "preflight_passed" }
  | { type: "preflight_failed"; reason: string }
  | { type: "static_failed" }
  | { type: "static_passed" }
  | { type: "tests_passed" }
  | { type: "tests_failed"; fingerprint: string; madeProgress?: boolean }
  | { type: "direct_repair_started" }
  | { type: "investigation_started" }
  | {
      type: "investigation_verdict";
      verdict: InvestigationVerdictKind;
      rootCauseKey: string;
      reason?: string;
    }
  | { type: "design_conflict"; reason: string }
  | { type: "human_redline"; reason: string }
  | { type: "blocked"; reason: string }
  | { type: "pr_opened" }
  | { type: "slot_released" };

export const MAX_STATIC_ROUNDS = 2;
export const MAX_BLACKBOX_ROUNDS = 8;
export const STALL_SAME_FINGERPRINT = 2;
export const STALL_NO_PROGRESS_ROUNDS = 3;
export const MAX_POST_INVESTIGATOR_SAME_ROOT = 2;
export const MAX_CLARIFY_TURNS = 2;

export function initialDeliveryState(): DeliveryState {
  return {
    phase: "preflight",
    status: "running",
    staticRound: 0,
    blackboxRound: 0,
    sameFailureCount: 0,
    noProgressRounds: 0,
    lastFailureFingerprint: "",
    seenFingerprints: [],
    investigationRound: 0,
    activeRootCauseKey: "",
    postInvestigatorSameRootCount: 0,
    authorizedTestFix: false,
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

export function tailLines(text: string, maxLines = 50): string {
  const lines = text.replace(/\r\n/g, "\n").split("\n");
  if (lines.length <= maxLines) {
    return text.trim();
  }
  return lines.slice(-maxLines).join("\n").trim();
}

export function renderTrajectoryLedger(entries: TrajectoryEntry[]): string {
  if (entries.length === 0) {
    return "无失败收敛记录（首轮通过）。";
  }
  const rows = entries.map((entry) => {
    const marker = entry.verdict ?? entry.fingerprint ?? "-";
    const safeSummary = entry.summary.replace(/\|/g, "\\|").replace(/\s+/g, " ").trim();
    const safeMarker = marker.replace(/\|/g, "\\|").replace(/\s+/g, " ").trim();
    return `| ${entry.round} | ${entry.phase} | ${safeMarker} | ${safeSummary} |`;
  });
  return [
    "| 轮次 | 阶段 | 指纹 / 裁决 | 摘要 |",
    "| --- | --- | --- | --- |",
    ...rows,
  ].join("\n");
}

export function isTerminal(state: DeliveryState): boolean {
  return (
    state.status === "wait_human" ||
    state.status === "blocked" ||
    state.status === "blocked::design" ||
    state.status === "pr_opened"
  );
}

export function extractIssueNumber(issueRef: string): string {
  const trimmed = (issueRef || "").trim();
  const direct = trimmed.match(/^#?([1-9][0-9]*)$/);
  if (direct) return direct[1];
  const urlMatch = trimmed.match(/\/(?:issues|work_items)\/([1-9][0-9]*)(?:$|[/?#])/i);
  return urlMatch ? urlMatch[1] : "";
}

export function deliveryBranch(
  planKey: string,
  issueRef = "",
  changeType: "feat" | "fix" | "refactor" | "docs" | "chore" = "feat",
  slug = "delivery",
): string {
  const scope = planKey.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
  const cleanSlug = slug.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "") || "delivery";
  const issueNum = extractIssueNumber(issueRef);
  const prefix = issueNum ? `${changeType}/i${issueNum}-${scope}-` : `${changeType}/${scope}-`;
  const maxSlug = Math.max(1, Math.min(32, 64 - prefix.length));
  const boundedSlug = cleanSlug.slice(0, maxSlug).replace(/-+$/g, "") || "slice";
  return `${prefix}${boundedSlug}`;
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
          return {
            ...state,
            staticRound,
            phase: "done",
            status: "blocked",
            reason: "静态底线连续失败超过上限",
          };
        }
        return { ...state, staticRound };
      }
    case "static_passed":
      if (state.phase !== "build") throw new Error("static_passed 仅允许在 build 阶段");
      return { ...state, phase: "test", staticRound: 0 };
    case "tests_passed":
      if (state.phase !== "test") throw new Error("tests_passed 仅允许在 test 阶段");
      return {
        ...state,
        phase: "publish",
        activeRootCauseKey: "",
        postInvestigatorSameRootCount: 0,
        authorizedTestFix: false,
      };
    case "tests_failed":
      if (state.phase !== "test") throw new Error("tests_failed 仅允许在 test 阶段");
      {
        const blackboxRound = state.blackboxRound + 1;
        const sameFailureCount =
          state.lastFailureFingerprint === event.fingerprint ? state.sameFailureCount + 1 : 1;
        const isOscillating =
          state.lastFailureFingerprint !== "" &&
          state.lastFailureFingerprint !== event.fingerprint &&
          state.seenFingerprints.includes(event.fingerprint);
        const seenFingerprints = state.seenFingerprints.includes(event.fingerprint)
          ? state.seenFingerprints
          : [...state.seenFingerprints, event.fingerprint];
        const noProgressRounds = event.madeProgress ? 0 : state.noProgressRounds + 1;
        const postInvestigatorSameRootCount =
          state.activeRootCauseKey !== "" ? state.postInvestigatorSameRootCount + 1 : 0;

        const nextBase: DeliveryState = {
          ...state,
          blackboxRound,
          sameFailureCount,
          noProgressRounds,
          lastFailureFingerprint: event.fingerprint,
          seenFingerprints,
          postInvestigatorSameRootCount,
          authorizedTestFix: false,
        };

        if (
          state.activeRootCauseKey !== "" &&
          postInvestigatorSameRootCount >= MAX_POST_INVESTIGATOR_SAME_ROOT
        ) {
          return {
            ...nextBase,
            phase: "done",
            status: "blocked",
            reason: "Investigator 根因修复后同根因连续 2 轮未收敛",
          };
        }

        if (blackboxRound >= MAX_BLACKBOX_ROUNDS) {
          return {
            ...nextBase,
            phase: "done",
            status: "blocked",
            reason: "黑盒负反馈达到 8 轮全局上限仍未收敛",
          };
        }

        if (
          sameFailureCount >= STALL_SAME_FINGERPRINT ||
          noProgressRounds >= STALL_NO_PROGRESS_ROUNDS ||
          isOscillating
        ) {
          return {
            ...nextBase,
            phase: "investigate",
          };
        }

        return { ...nextBase, phase: "test" };
      }
    case "direct_repair_started":
      if (state.phase !== "test") throw new Error("direct_repair_started 仅允许在 test 阶段");
      return { ...state, phase: "build", staticRound: 0 };
    case "investigation_started":
      if (state.phase !== "investigate") throw new Error("investigation_started 仅允许在 investigate 阶段");
      return { ...state, investigationRound: state.investigationRound + 1 };
    case "investigation_verdict":
      if (state.phase !== "investigate") throw new Error("investigation_verdict 仅允许在 investigate 阶段");
      switch (event.verdict) {
        case "code_defect":
          return {
            ...state,
            phase: "build",
            activeRootCauseKey: event.rootCauseKey,
            postInvestigatorSameRootCount: 0,
            sameFailureCount: 0,
            noProgressRounds: 0,
            authorizedTestFix: false,
            staticRound: 0,
          };
        case "test_defect":
          return {
            ...state,
            phase: "test",
            activeRootCauseKey: event.rootCauseKey,
            postInvestigatorSameRootCount: 0,
            sameFailureCount: 0,
            noProgressRounds: 0,
            authorizedTestFix: true,
          };
        case "design_conflict":
          return {
            ...state,
            phase: "done",
            status: "blocked::design",
            reason: event.reason ?? "确认上游设计冲突",
          };
        case "environment_blocker":
          return {
            ...state,
            phase: "done",
            status: "blocked",
            reason: event.reason ?? "运行环境阻塞",
          };
      }
    case "design_conflict":
      if (state.phase !== "build" && state.phase !== "test" && state.phase !== "investigate") {
        throw new Error("design_conflict 仅允许在 build、test 或 investigate 阶段");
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
