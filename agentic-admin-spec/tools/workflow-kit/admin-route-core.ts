// Pure TypeScript routing, persona stripping & Assignment formatting core.
// Built into .zcode/workflows/*.dwf.ts by tools/workflow-kit/build.py (export keywords stripped).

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

export function buildGateArgs(
  gate: string,
  moduleDir: string,
  extra?: {
    requireQuestionsClosed?: boolean;
    changeClass?: string;
    programBaselineVersion?: string;
    outPath?: string;
  },
): string[] {
  const cmdArgs = ["scripts/validate_gates.py", "--gate", gate, "--dir", moduleDir];
  if (extra?.requireQuestionsClosed) {
    cmdArgs.push("--require-questions-closed");
  }
  if (extra?.changeClass) {
    cmdArgs.push("--change-class", extra.changeClass);
  }
  if (extra?.programBaselineVersion) {
    cmdArgs.push("--program-baseline-version", extra.programBaselineVersion);
  }
  if (extra?.outPath) {
    cmdArgs.push("--out", extra.outPath);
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
  return targets
    .filter((t) => t.agent !== "spec-integrator")
    .map((t) => ({
      ...t,
      failedItems: t.failedItems.filter((item) => verifiedItems.has(item)),
    }))
    .filter((t) => t.failedItems.length > 0);
}
