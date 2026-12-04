#!/usr/bin/env node
/**
 * Generate the UI component registry from the component sources.
 *
 * This is the Node ESM twin of `scripts/ui_registry.py`: both implementations
 * share the same extraction rules and must emit byte-identical artefacts, so
 * the Python gate can prove zero drift without requiring Node.
 *
 * Usage:
 *   node scripts/generate_ui_registry.mjs --components-dir ui-system/components
 *   node scripts/generate_ui_registry.mjs --components-dir ui-system/components --check
 *
 * Zero external dependencies (Node 18+ built-ins only).
 */

import { readFileSync, writeFileSync, existsSync, readdirSync, statSync, mkdirSync } from "node:fs";
import { join, relative } from "node:path";
import process from "node:process";

const REGISTRY_SCHEMA_VERSION = "1.0";
const REGISTRY_GENERATOR = "generate_ui_registry";
const HIDDEN_STATES = new Set(["deprecated", "archived"]);

const COMPONENT_KEY_ORDER = [
  "name",
  "path",
  "layer",
  "status",
  "surfaces",
  "intensity",
  "props",
  "prop_count",
  "emits",
  "slots",
  "use_when",
  "avoid_when",
  "rules",
  "do",
  "dont",
  "aliases",
  "data_attributes",
  "replacement",
  "removal_release",
];

const PROP_KEY_ORDER = ["name", "type", "optional", "default", "description"];

const SCRIPT_SETUP_RE = /<script\b[^>]*\bsetup\b[^>]*>([\s\S]*?)<\/script>/i;
const SCRIPT_RE = /<script\b[^>]*>([\s\S]*?)<\/script>/i;
const JSDOC_RE = /\*\*([\s\S]*?)\*\//g;
const DATA_ATTR_RE = /\bdata-[a-z0-9-]+/g;

// ---------------------------------------------------------------------------
// parsing helpers — kept in lockstep with scripts/ui_registry.py
// ---------------------------------------------------------------------------

function matchBrace(text, start) {
  let depth = 0;
  let index = start;
  while (index < text.length) {
    const char = text[index];
    if (char === "{") depth += 1;
    else if (char === "}") {
      depth -= 1;
      if (depth === 0) return index + 1;
    }
    index += 1;
  }
  return -1;
}

function matchGeneric(text, start) {
  let depth = 0;
  let index = start;
  while (index < text.length) {
    const char = text[index];
    if (char === "<") depth += 1;
    else if (char === ">") {
      depth -= 1;
      if (depth === 0) return text.slice(start + 1, index);
    }
    index += 1;
  }
  return "";
}

function splitMembers(body) {
  const members = [];
  let current = "";
  let depth = 0;
  let index = 0;
  while (index < body.length) {
    const char = body[index];
    if ("{[(".includes(char)) depth += 1;
    else if ("}])".includes(char)) depth -= 1;
    if (depth === 0 && char === ";") {
      members.push(current);
      current = "";
      index += 1;
      continue;
    }
    if (depth === 0 && char === "\n") {
      const stripped = current.replace(/\s+$/, "");
      const tail = stripped ? stripped[stripped.length - 1] : "";
      const head = stripped.replace(/^\s+/, "");
      let probe = index + 1;
      while (probe < body.length && (body[probe] === " " || body[probe] === "\t")) probe += 1;
      const nextChar = probe < body.length ? body[probe] : "";
      const incomplete = ["|", "&", ":", "=", "(", "[", "<", "+"].includes(tail) || head === "";
      const continues = nextChar === "|" || nextChar === "&";
      if (!incomplete && !continues && stripped !== "") {
        members.push(current);
        current = "";
        index += 1;
        continue;
      }
    }
    current += char;
    index += 1;
  }
  if (current.trim() !== "") members.push(current);
  return members.filter((member) => member.trim() !== "");
}

function cleanDescription(doc) {
  const parts = doc
    .split("\n")
    .map((line) => line.trim().replace(/^\*/, "").trim())
    .filter((line) => line.length > 0);
  return parts.join(" ").trim();
}

function parseMembers(body) {
  const props = [];
  for (const member of splitMembers(body)) {
    let text = member.trim();
    let description = "";
    const docMatch = text.match(/\*\*([\s\S]*?)\*\//);
    if (docMatch) {
      description = cleanDescription(docMatch[1]);
      text = (text.slice(0, docMatch.index) + text.slice(docMatch.index + docMatch[0].length)).trim();
    }
    if (!text) continue;
    const match = text.match(/^([A-Za-z_$][\w$]*)\??\s*:\s*([\s\S]+)$/);
    if (!match) continue;
    const name = match[1];
    const optional = text[name.length] === "?";
    const typeText = match[2].replace(/\s+/g, " ").trim().replace(/,+$/, "");
    props.push({ name, type: typeText, optional, default: null, description });
  }
  return props;
}

function objectLiteralBody(text) {
  const trimmed = text.trim();
  if (trimmed.startsWith("{")) {
    const end = matchBrace(trimmed, 0);
    if (end > 0) return trimmed.slice(1, end - 1);
  }
  return trimmed;
}

function extractTypeBody(script, genericName) {
  const escaped = genericName.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const interfaceMatch = script.match(new RegExp(`\\binterface\\s+${escaped}\\b[^{]*\\{`));
  if (interfaceMatch) {
    const openIndex = interfaceMatch.index + interfaceMatch[0].length - 1;
    const end = matchBrace(script, openIndex);
    if (end > 0) return script.slice(openIndex + 1, end - 1);
  }
  const aliasMatch = script.match(new RegExp(`\\btype\\s+${escaped}\\s*=\\s*\\{`));
  if (aliasMatch) {
    const openIndex = aliasMatch.index + aliasMatch[0].length - 1;
    const end = matchBrace(script, openIndex);
    if (end > 0) return script.slice(openIndex + 1, end - 1);
  }
  return null;
}

function extractCallArgument(script, call) {
  const generic = script.match(new RegExp(`\\b${call}\\s*<`));
  if (generic) return matchGeneric(script, generic.index + generic[0].length - 1);
  const array = script.match(new RegExp(`\\b${call}\\s*\\(\\s*\\[([^\\]]*)\\]`));
  if (array) return "[" + array[1] + "]";
  return null;
}

function extractDefaults(script) {
  const defaults = {};
  const match = script.match(/withDefaults\s*\(/);
  if (!match) return defaults;
  let depth = 0;
  let index = match.index + match[0].length - 1;
  const argsStart = index + 1;
  while (index < script.length) {
    const char = script[index];
    if ("([{".includes(char)) depth += 1;
    else if (")]}".includes(char)) {
      depth -= 1;
      if (depth === 0) break;
    }
    index += 1;
  }
  const args = script.slice(argsStart, index);
  const brace = args.indexOf("{");
  if (brace < 0) return defaults;
  let body = args.slice(brace + 1);
  const end = matchBrace(args, brace);
  if (end > 0) body = args.slice(brace + 1, end - 1);
  for (const member of splitMembers(body)) {
    const entry = member.trim().match(/^([A-Za-z_$][\w$]*)\s*:\s*([\s\S]+)$/);
    if (entry) defaults[entry[1]] = entry[2].replace(/\s+/g, " ").trim().replace(/,+$/, "");
  }
  return defaults;
}

function extractKeys(body) {
  const keys = [];
  for (const member of splitMembers(body)) {
    let text = member.trim();
    const docMatch = text.match(/\*\*([\s\S]*?)\*\//);
    if (docMatch) text = (text.slice(0, docMatch.index) + text.slice(docMatch.index + docMatch[0].length)).trim();
    if (!text) continue;
    const match = text.match(/^(?:'([^']+)'|"([^"]+)"|([A-Za-z_$][\w$]*))\s*(?::|\(|\?)/);
    if (match) {
      const key = match[1] || match[2] || match[3];
      if (key) keys.push(key);
    }
  }
  return [...new Set(keys)].sort();
}

function extractJsdocTags(text) {
  const tags = {};
  const re = new RegExp(JSDOC_RE.source, "g");
  let docMatch;
  while ((docMatch = re.exec(text)) !== null) {
    const lines = docMatch[1].split("\n").map((line) => line.trim());
    let current = null;
    for (const raw of lines) {
      const stripped = raw.replace(/^\*/, "").trim();
      if (stripped.startsWith("@")) {
        const parts = stripped.slice(1).split(/\s+/);
        current = parts[0] || null;
        if (current) {
          if (!tags[current]) tags[current] = [];
          const remainder = parts.slice(1).join(" ");
          tags[current].push("");
          if (remainder) tags[current][tags[current].length - 1] = remainder.trim();
        }
      } else if (current && stripped) {
        tags[current][tags[current].length - 1] = (tags[current][tags[current].length - 1] + " " + stripped).trim();
      }
    }
  }
  return tags;
}

function tagValue(tags, ...names) {
  for (const name of names) {
    const values = tags[name];
    if (values) {
      const joined = values.filter(Boolean).join(" ").trim();
      if (joined) return joined;
    }
  }
  return "";
}

function tagList(tags, ...names) {
  for (const name of names) {
    const values = tags[name];
    if (values) {
      const joined = values.filter(Boolean).join(" ").trim();
      if (joined) {
        return joined
          .split(/[,;、]/)
          .map((part) => part.trim())
          .filter(Boolean);
      }
    }
  }
  return [];
}

function metaValue(meta, ...names) {
  for (const name of names) {
    const value = meta[name];
    if (value !== undefined && value !== null && value !== "" && !(Array.isArray(value) && value.length === 0)) {
      return value;
    }
  }
  return null;
}

function toStringArray(value) {
  if (value === null || value === undefined) return [];
  if (Array.isArray(value)) return value.map((item) => String(item).trim()).filter(Boolean);
  return [String(value).trim()].filter(Boolean);
}

// ---------------------------------------------------------------------------
// extraction
// ---------------------------------------------------------------------------

function readMeta(componentDir, errors) {
  const metaPath = join(componentDir, `${componentDir.split("/").pop()}.meta.json`);
  if (!existsSync(metaPath)) return {};
  try {
    const data = JSON.parse(readFileSync(metaPath, "utf-8"));
    if (typeof data !== "object" || data === null || Array.isArray(data)) {
      errors.push(`[REGISTRY] ${metaPath}: 根节点必须是对象`);
      return {};
    }
    return data;
  } catch (exc) {
    errors.push(`[REGISTRY] ${metaPath}: JSON 解析失败：${exc.message}`);
    return {};
  }
}

function extractComponent(componentDir) {
  const errors = [];
  const name = componentDir.split("/").pop();
  const source = join(componentDir, `${name}.vue`);
  if (!existsSync(source)) return { component: null, errors: [`[REGISTRY] 缺少组件源码：${source}`] };
  const text = readFileSync(source, "utf-8");
  const meta = readMeta(componentDir, errors);

  const setupMatch = text.match(SCRIPT_SETUP_RE);
  let script = setupMatch ? setupMatch[1] : "";
  if (!script) {
    const fallback = text.match(SCRIPT_RE);
    script = fallback ? fallback[1] : "";
  }

  let props = [];
  const propsArg = extractCallArgument(script, "defineProps");
  if (propsArg) {
    let body = null;
    if (propsArg.trim().startsWith("{")) body = objectLiteralBody(propsArg);
    else body = extractTypeBody(script, propsArg.trim());
    if (body !== null) props = parseMembers(body);
  }
  const defaults = extractDefaults(script);
  for (const prop of props) {
    if (Object.prototype.hasOwnProperty.call(defaults, prop.name)) prop.default = defaults[prop.name];
  }

  let emits = [];
  const emitsArg = extractCallArgument(script, "defineEmits");
  if (emitsArg) {
    if (emitsArg.trim().startsWith("[")) {
      emits = [
        ...new Set(
          emitsArg
            .trim()
            .slice(1, -1)
            .split(",")
            .map((item) => item.trim().replace(/^['"]|['"]$/g, ""))
            .filter(Boolean),
        ),
      ].sort();
    } else {
      let body = emitsArg.trim();
      if (body.startsWith("{")) body = objectLiteralBody(body);
      else body = extractTypeBody(script, body) || "";
      emits = extractKeys(body);
    }
  }

  let slots = [];
  const slotsArg = extractCallArgument(script, "defineSlots");
  if (slotsArg) {
    let body = slotsArg.trim();
    if (body.startsWith("{")) body = objectLiteralBody(body);
    else body = extractTypeBody(script, body) || "";
    slots = extractKeys(body);
  }

  const tags = extractJsdocTags(text);
  const useWhen = String(metaValue(meta, "useWhen", "use_when") || tagValue(tags, "useWhen", "use-when") || "");
  const avoidWhen = String(metaValue(meta, "avoidWhen", "avoid_when") || tagValue(tags, "avoidWhen", "avoid-when") || "");
  let rules = metaValue(meta, "rules") || tagList(tags, "rules");
  if (typeof rules === "string") rules = [rules];
  rules = (rules || []).map((item) => String(item).trim()).filter(Boolean);
  const doText = String(metaValue(meta, "do") || tagValue(tags, "do") || "");
  const dontText = String(metaValue(meta, "dont") || tagValue(tags, "dont") || "");
  let aliases = metaValue(meta, "aliases") || tagList(tags, "aliases");
  if (typeof aliases === "string") aliases = [aliases];
  aliases = [...new Set((aliases || []).map((item) => String(item).trim()).filter(Boolean))].sort();

  const layer = String(metaValue(meta, "layer") || tagValue(tags, "layer") || "");
  const status = String(metaValue(meta, "status") || tagValue(tags, "status") || "frozen").trim() || "frozen";
  let surfaces = metaValue(meta, "surfaces", "surface") || tagList(tags, "surface", "surfaces");
  if (typeof surfaces === "string") surfaces = [surfaces];
  surfaces = [...new Set(toStringArray(surfaces))].sort();
  const intensity = String(metaValue(meta, "intensity") || tagValue(tags, "intensity") || "");
  const replacement = metaValue(meta, "replacement", "replacedBy");
  const removalRelease = metaValue(meta, "removalRelease", "removal_release");

  const component = {
    name,
    path: `src/components/${name}/${name}.vue`,
    layer,
    status,
    surfaces,
    intensity,
    props: props.map((prop) => {
      const entry = {};
      for (const key of PROP_KEY_ORDER) entry[key] = prop[key];
      return entry;
    }),
    prop_count: props.length,
    emits,
    slots,
    use_when: useWhen,
    avoid_when: avoidWhen,
    rules,
    do: doText,
    dont: dontText,
    aliases,
    data_attributes: [...new Set(text.match(DATA_ATTR_RE) || [])].sort(),
    replacement: replacement === null ? null : String(replacement),
    removal_release: removalRelease === null ? null : String(removalRelease),
  };
  return { component, errors };
}

function extractLibrary(componentsDir) {
  const errors = [];
  const components = [];
  const componentsRoot = join(componentsDir, "src", "components");
  if (existsSync(componentsRoot)) {
    const entries = readdirSync(componentsRoot)
      .filter((entry) => statSync(join(componentsRoot, entry)).isDirectory())
      .sort();
    for (const entry of entries) {
      const result = extractComponent(join(componentsRoot, entry));
      errors.push(...result.errors);
      if (result.component) components.push(result.component);
    }
  }

  const recipes = [];
  const recipesRoot = join(componentsDir, "src", "recipes");
  if (existsSync(recipesRoot)) {
    const files = readdirSync(recipesRoot)
      .filter((entry) => entry.endsWith(".md"))
      .sort();
    for (const file of files) {
      const text = readFileSync(join(recipesRoot, file), "utf-8");
      let title = "";
      let description = "";
      for (const line of text.split("\n")) {
        const stripped = line.trim();
        if (stripped.startsWith("# ") && !title) title = stripped.slice(2).trim();
        else if (stripped && !stripped.startsWith("#") && !description) description = stripped;
      }
      const name = file.replace(/\.md$/, "");
      recipes.push({ name, title: title || name, path: `src/recipes/${file}`, description });
    }
  }
  return { components, recipes, errors };
}

// ---------------------------------------------------------------------------
// rendering
// ---------------------------------------------------------------------------

function renderRegistry(components, recipes) {
  const visible = components.filter((item) => item.status !== "archived");
  const payload = {
    schema_version: REGISTRY_SCHEMA_VERSION,
    generated_by: REGISTRY_GENERATOR,
    components: visible.map((item) => {
      const entry = {};
      for (const key of COMPONENT_KEY_ORDER) entry[key] = item[key];
      return entry;
    }),
    recipes,
  };
  return JSON.stringify(payload, null, 2) + "\n";
}

function mdCell(value) {
  return String(value || "")
    .replace(/\|/g, "\\|")
    .replace(/\n/g, " ")
    .trim();
}

function renderIndex(components, recipes) {
  const visible = components.filter((item) => !HIDDEN_STATES.has(item.status));
  const lines = [];
  lines.push(`<!-- Generated by ${REGISTRY_GENERATOR}.mjs — DO NOT EDIT. -->`);
  lines.push("");
  lines.push("# UI 组件索引");
  lines.push("");
  lines.push("| component | layer | status | 何时用 | 何时不用 |");
  lines.push("| --- | --- | --- | --- | --- |");
  for (const item of visible) {
    lines.push(
      `| ${mdCell(item.name)} | ${mdCell(item.layer)} | ${mdCell(item.status)} | ${mdCell(
        item.use_when,
      )} | ${mdCell(item.avoid_when)} |`,
    );
  }
  lines.push("");
  lines.push("## 配方");
  lines.push("");
  lines.push("| recipe | title | path |");
  lines.push("| --- | --- | --- |");
  for (const recipe of recipes) {
    lines.push(`| ${mdCell(recipe.name)} | ${mdCell(recipe.title)} | ${mdCell(recipe.path)} |`);
  }
  lines.push("");
  return lines.join("\n");
}

// ---------------------------------------------------------------------------
// CLI
// ---------------------------------------------------------------------------

function parseArgs(argv) {
  const options = { check: false };
  for (let index = 0; index < argv.length; index += 1) {
    const arg = argv[index];
    if (arg === "--components-dir") {
      options.componentsDir = argv[index + 1];
      index += 1;
    } else if (arg.startsWith("--components-dir=")) {
      options.componentsDir = arg.slice("--components-dir=".length);
    } else if (arg === "--check") {
      options.check = true;
    }
  }
  return options;
}

function main(argv) {
  if (argv.includes("--help") || argv.includes("-h")) {
    console.log(
      "Usage: node scripts/generate_ui_registry.mjs --components-dir <dir> [--check]\n" +
        "  生成或校验 registry.json 与 ui-index.md（与 scripts/ui_registry.py 产物逐字节一致）",
    );
    return 0;
  }
  const options = parseArgs(argv);
  if (!options.componentsDir) {
    console.error("[REGISTRY] 缺少 --components-dir");
    return 1;
  }
  const componentsDir = options.componentsDir;
  const { components, recipes, errors } = extractLibrary(componentsDir);
  if (errors.length) {
    for (const error of errors) console.error(error);
    console.error(`REGISTRY-GEN FAIL — ${errors.length} 个问题`);
    return 1;
  }
  const expected = {
    "registry.json": renderRegistry(components, recipes),
    "ui-index.md": renderIndex(components, recipes),
  };
  if (options.check) {
    const drift = [];
    for (const [name, content] of Object.entries(expected)) {
      const path = join(componentsDir, name);
      if (!existsSync(path)) {
        drift.push(`[REGISTRY] 缺少生成物：${path}（请运行 generate_ui_registry.mjs）`);
        continue;
      }
      if (readFileSync(path, "utf-8") !== content) {
        drift.push(`[REGISTRY] 生成物漂移：${path}（请重新运行 generate_ui_registry.mjs）`);
      }
    }
    if (drift.length) {
      for (const error of drift) console.error(error);
      console.error(`REGISTRY-GEN CHECK FAIL — ${drift.length} 个漂移`);
      return 1;
    }
    console.log(`REGISTRY-GEN CHECK OK components=${components.length} recipes=${recipes.length}`);
    return 0;
  }
  mkdirSync(componentsDir, { recursive: true });
  for (const [name, content] of Object.entries(expected)) {
    writeFileSync(join(componentsDir, name), content, "utf-8");
  }
  console.log(
    `REGISTRY-GEN OK components=${components.length} recipes=${recipes.length} dir=${relative(process.cwd(), componentsDir) || componentsDir}`,
  );
  return 0;
}

process.exit(main(process.argv.slice(2)));
