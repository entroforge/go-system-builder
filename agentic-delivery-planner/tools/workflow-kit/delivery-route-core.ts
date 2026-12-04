// Pure TypeScript routing, persona stripping & Assignment formatting core.
// Built into .zcode/workflows/delivery-planner.dwf.ts by tools/workflow-kit/build.py.

export interface Assignment {
  id: string;
  role: string;
  responsibility: string;
  inputs: string[];
  outputs: string[];
  forbidden: string[];
  doneWhen: string[];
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
  projectRoot: string,
  extra?: {
    subsystems?: string;
    enrich?: boolean;
    requirePublished?: boolean;
    outPath?: string;
  },
): string[] {
  const cmdArgs = [
    "scripts/validate_delivery_plan.py",
    "--gate",
    gate,
    "--project-root",
    projectRoot,
  ];
  if (extra?.subsystems) {
    cmdArgs.push("--subsystems", extra.subsystems);
  }
  if (extra?.enrich) {
    cmdArgs.push("--enrich");
  }
  if (extra?.requirePublished) {
    cmdArgs.push("--require-published");
  }
  if (extra?.outPath) {
    cmdArgs.push("--out", extra.outPath);
  }
  return cmdArgs;
}
