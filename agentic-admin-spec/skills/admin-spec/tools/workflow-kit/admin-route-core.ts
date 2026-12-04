// Pure TypeScript routing, persona stripping & Assignment formatting core.
// Built into workflows/*.dwf.ts (source) or .zcode/workflows/*.dwf.ts (installed) by build.py.

export interface Assignment {
  id: string;
  role: string;
  responsibility: string;
  inputs: string[];
  outputs: string[];
  forbidden: string[];
  doneWhen: string[];
}

export interface ReworkTarget {
  /** 需要定向返工的子智能体角色名 */
  agent: "scope-router" | "ooux-architect" | "flow-modeler" | "ux-designer" | "spec-integrator";
  /** 未通过的 02A 审计项编号列表 (1..16) */
  failedItems: number[];
  /** 精准修复指令 */
  fixInstructions: string;
}

export interface ConfirmedFinding {
  /** 对应的 02A 审计项编号 (1..16) */
  itemNumber: number;
  /** 复现结论：verified 表示缺陷属实，unconfirmed 表示无法复现 */
  verdict: "verified" | "unconfirmed";
  /** 复现依据或未复现说明 */
  evidence: string;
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

export interface RoutingSummary {
  run01A: boolean;
  run01B: boolean;
  run01C: boolean;
}

export function deriveRouting(scope: unknown): RoutingSummary {
  const routes = new Set<string>();
  if (typeof scope === "object" && scope !== null) {
    const scenarios = (scope as { subScenarioRouting?: unknown }).subScenarioRouting;
    if (Array.isArray(scenarios)) {
      for (const scenario of scenarios) {
        if (typeof scenario !== "object" || scenario === null) continue;
        const candidate = (scenario as { routes?: unknown }).routes;
        if (!Array.isArray(candidate)) continue;
        for (const route of candidate) {
          if (route === "01A" || route === "01B" || route === "01C") routes.add(route);
        }
      }
    }
  }
  return {
    run01A: routes.has("01A"),
    run01B: routes.has("01B"),
    run01C: routes.has("01C"),
  };
}

export function buildGateArgs(
  gate: string,
  moduleDir: string,
  gateScript: string,
  extra?: {
    changeClass?: string;
    programBaselineVersion?: string;
    outPath?: string;
    dcrFile?: string;
    expectedTarget?: string;
    expectedModuleId?: string;
  },
): string[] {
  const cmdArgs = [gateScript, "--gate", gate, "--dir", moduleDir];
  if (extra?.changeClass) {
    cmdArgs.push("--change-class", extra.changeClass);
  }
  if (extra?.programBaselineVersion) {
    cmdArgs.push("--program-baseline-version", extra.programBaselineVersion);
  }
  if (extra?.outPath) {
    cmdArgs.push("--out", extra.outPath);
  }
  if (extra?.dcrFile) {
    cmdArgs.push("--dcr-file", extra.dcrFile);
  }
  if (extra?.expectedTarget) {
    cmdArgs.push("--expected-target", extra.expectedTarget);
  }
  if (extra?.expectedModuleId) {
    cmdArgs.push("--expected-module-id", extra.expectedModuleId);
  }
  return cmdArgs;
}

export function filterVerifiedReworkTargets(
  targets: ReworkTarget[],
  confirmations: ConfirmedFinding[],
): ReworkTarget[] {
  const verifiedItems = new Set(
    confirmations.filter((c) => c.verdict === "verified").map((c) => c.itemNumber),
  );
  if (verifiedItems.size === 0) {
    return [];
  }

  const merged = new Map<ReworkTarget["agent"], ReworkTarget>();
  for (const target of targets) {
    const failedItems = target.failedItems.filter((item) => verifiedItems.has(item));
    if (failedItems.length === 0) continue;
    const existing = merged.get(target.agent);
    if (!existing) {
      merged.set(target.agent, { ...target, failedItems });
      continue;
    }
    existing.failedItems = Array.from(new Set([...existing.failedItems, ...failedItems]));
    existing.fixInstructions = [existing.fixInstructions, target.fixInstructions]
      .filter((instruction) => instruction.trim().length > 0)
      .join("；");
  }
  return Array.from(merged.values());
}
