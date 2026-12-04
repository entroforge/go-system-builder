#!/usr/bin/env node
/**
 * AST based UI usage census — Node ESM twin of `scripts/scan_ui_usage.py`.
 *
 * Parses Vue SFCs into a template tag tree and tokenises the script block for
 * real `import` statements, so stories / tests / showcases never count as a
 * business reference. Reports real references, prop/variant distribution, the
 * `@ui-staging` partition, the 60-90 day zero-reference series and the wild
 * local alternatives that poke holes into the library.
 *
 * Usage:
 *   node scripts/scan_ui_usage.mjs \
 *     --components-dir ui-system/components \
 *     --consumer-root . \
 *     --out ui-system/components/reports/usage-snapshot.json
 *
 * Zero external dependencies (Node 18+ built-ins only).
 */

import { readFileSync, writeFileSync, existsSync, readdirSync, statSync, mkdirSync } from "node:fs";
import { join, relative, extname, basename, resolve } from "node:path";
import { execFileSync } from "node:child_process";
import process from "node:process";

const SNAPSHOT_SCHEMA_VERSION = "1.0";

const EXCLUDED_SUFFIXES = [".stories.ts", ".stories.js", ".test.ts", ".test.js", ".spec.ts", ".spec.js"];
const EXCLUDED_DIR_NAMES = new Set([
  "node_modules",
  "dist",
  "build",
  "coverage",
  "__tests__",
  "__snapshots__",
  "stories",
  "showcase",
  "style-showcase",
  "showcases",
  ".git",
  ".next",
  ".output",
]);
const STAGING_MARKER = "@ui-staging";
const LEGACY_MARKER = "@ui-legacy";

const WILD_SUFFIXES = [
  "Button", "Card", "Modal", "Drawer", "Dialog", "Picker", "Table", "Input", "Select",
  "Checkbox", "Switch", "Badge", "Tag", "Alert", "Toast", "Tooltip", "Dropdown", "Tabs",
  "Panel", "Field", "Empty", "Icon", "Spinner", "Skeleton", "Header", "Sidebar", "List",
  "Filter", "Toolbar",
];

const VOID_TAGS = new Set([
  "area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param",
  "source", "track", "wbr",
]);

const TEMPLATE_BLOCK_RE = /<template\b[^>]*>([\s\S]*?)<\/template>/i;
const SCRIPT_BLOCK_RE = /<script\b[^>]*>([\s\S]*?)<\/script>/i;
const COMMENT_RE = /<!--[\s\S]*?-->/g;
const TAG_RE = new RegExp("<(/?)([A-Za-z][\\w:.-]*)((?:\"[^\"]*\"|'[^']*'|[^>])*?)(/?)>", "g");
const ATTRIBUTE_RE = /([:@#v\-A-Za-z_][\w:.@-]*)(?:\s*=\s*("[^"]*"|'[^']*'|[^\s"'>]+))?/g;
const IMPORT_RE = /^[ \t]*import\s+(?:type\s+)?([^;'"`]*?)\s*from\s*['"]([^'"]+)['"]/gm;
const SIDE_EFFECT_IMPORT_RE = /^[ \t]*import\s*['"]([^'"]+)['"]/gm;
const DYNAMIC_IMPORT_RE = /\bimport\s*\(\s*['"]([^'"]+)['"]\s*\)/g;

// ---------------------------------------------------------------------------
// parsing
// ---------------------------------------------------------------------------

function parseAttributes(raw) {
  const attributes = {};
  ATTRIBUTE_RE.lastIndex = 0;
  let match;
  while ((match = ATTRIBUTE_RE.exec(raw)) !== null) {
    let value = match[2] || "";
    if ((value.startsWith('"') || value.startsWith("'")) && value.length >= 2) {
      value = value.slice(1, -1);
    }
    attributes[match[1]] = value;
  }
  return attributes;
}

function parseTemplate(template) {
  const roots = [];
  const stack = [];
  const text = template.replace(COMMENT_RE, " ");
  TAG_RE.lastIndex = 0;
  let match;
  while ((match = TAG_RE.exec(text)) !== null) {
    const [, closing, name, raw] = match;
    const lowered = name.toLowerCase();
    if (closing) {
      for (let index = stack.length - 1; index >= 0; index -= 1) {
        if (stack[index].name.toLowerCase() === lowered) {
          stack.length = index;
          break;
        }
      }
      continue;
    }
    const selfClosing = raw.trimEnd().endsWith("/");
    const node = { name, attributes: parseAttributes(raw), children: [] };
    if (stack.length) stack[stack.length - 1].children.push(node);
    else roots.push(node);
    if (!selfClosing && !VOID_TAGS.has(lowered)) stack.push(node);
  }
  return roots;
}

function stripJsComments(script) {
  return script
    .replace(/\/\*[\s\S]*?\*\//g, " ")
    .replace(/^[ \t]*\/\/.*$/gm, " ")
    .replace(/(?<![:'"])\/\/[^\n]*$/gm, " ");
}

function parseImports(script) {
  const text = stripJsComments(script);
  const imports = {};
  IMPORT_RE.lastIndex = 0;
  let match;
  while ((match = IMPORT_RE.exec(text)) !== null) {
    const module = match[2];
    const clause = (match[1] || "").trim();
    if (!clause) continue;
    const defaultMatch = clause.match(/^([A-Za-z_$][\w$]*)/);
    if (defaultMatch) imports[defaultMatch[1]] = module;
    const braces = clause.match(/\{([^}]*)\}/);
    if (braces) {
      for (const item of braces[1].split(",")) {
        const name = item.split(" as ").pop().trim().replace(/^type\s+/, "").trim();
        if (name) imports[name] = module;
      }
    }
  }
  SIDE_EFFECT_IMPORT_RE.lastIndex = 0;
  while ((match = SIDE_EFFECT_IMPORT_RE.exec(text)) !== null) {
    if (!imports["*side-effect*"]) imports["*side-effect*"] = match[1];
  }
  const dynamic = new Set();
  DYNAMIC_IMPORT_RE.lastIndex = 0;
  while ((match = DYNAMIC_IMPORT_RE.exec(text)) !== null) dynamic.add(match[1]);
  return { imports, dynamic };
}

function walkTags(nodes, flat = []) {
  for (const node of nodes) {
    flat.push(node);
    walkTags(node.children, flat);
  }
  return flat;
}

// ---------------------------------------------------------------------------
// file discovery
// ---------------------------------------------------------------------------

function listFiles(root) {
  const files = [];
  const stack = [root];
  while (stack.length) {
    const current = stack.pop();
    let entries;
    try {
      entries = readdirSync(current, { withFileTypes: true });
    } catch {
      continue;
    }
    for (const entry of entries) {
      const full = join(current, entry.name);
      if (entry.isDirectory()) {
        if (EXCLUDED_DIR_NAMES.has(entry.name)) continue;
        stack.push(full);
      } else if (entry.isFile()) {
        files.push(full);
      }
    }
  }
  return files.sort();
}

function isExcluded(path, root) {
  const rel = relative(root, path);
  const parts = rel.split("/");
  const dirParts = parts.slice(0, -1);
  if (dirParts.some((part) => EXCLUDED_DIR_NAMES.has(part))) return true;
  const name = basename(path);
  if (EXCLUDED_SUFFIXES.some((suffix) => name.endsWith(suffix))) return true;
  if (name.includes(".stories.") || name.includes(".test.") || name.includes(".spec.")) return true;
  if (parts.includes("showcase")) return true;
  return false;
}

function libraryComponentNames(componentsDir) {
  const names = new Set();
  const root = join(componentsDir, "src", "components");
  if (!existsSync(root)) return names;
  for (const entry of readdirSync(root)) {
    if (statSync(join(root, entry)).isDirectory()) names.add(entry);
  }
  return names;
}

function isWildName(name, libraryNames) {
  if (libraryNames.has(name)) return false;
  if (name.startsWith("Local")) return true;
  return WILD_SUFFIXES.some((suffix) => name.endsWith(suffix));
}

function suggestLibraryName(name, libraryNames) {
  for (const suffix of WILD_SUFFIXES) {
    if (name.endsWith(suffix)) {
      const candidate = "Ui" + suffix;
      if (libraryNames.has(candidate)) return candidate;
    }
  }
  for (const candidate of [...libraryNames].sort()) {
    if (candidate.toLowerCase() === ("ui" + name.toLowerCase())) return candidate;
  }
  return null;
}

function gitFirstCommitDate(root, relativePath) {
  try {
    const out = execFileSync(
      "git",
      ["-C", root, "log", "--diff-filter=A", "--format=%as", "--", relativePath],
      { encoding: "utf-8", stdio: ["ignore", "pipe", "ignore"] },
    );
    const dates = out.split("\n").map((line) => line.trim()).filter(Boolean);
    return dates.length ? dates[dates.length - 1] : null;
  } catch {
    return null;
  }
}

function loadHistory(consumerRoot, componentsDir, today, exclude) {
  const history = [];
  const excluded = exclude ? resolve(exclude) : null;
  for (const root of [join(consumerRoot, "reports"), join(componentsDir, "reports")]) {
    if (!existsSync(root)) continue;
    for (const entry of readdirSync(root).sort()) {
      if (!entry.startsWith("usage-snapshot") || !entry.endsWith(".json")) continue;
      const full = join(root, entry);
      if (excluded && resolve(full) === excluded) continue;
      try {
        const payload = JSON.parse(readFileSync(full, "utf-8"));
        if (!payload || !Array.isArray(payload.components)) continue;
        if (String(payload.generated_at || "").slice(0, 10) === today) continue;
        payload._path = full;
        history.push(payload);
      } catch {
        /* ignore broken snapshot */
      }
    }
  }
  history.sort((a, b) => String(a.generated_at || "").localeCompare(String(b.generated_at || "")));
  return history;
}

function daysBetween(fromDate, toDate) {
  const from = new Date(`${fromDate}T00:00:00Z`);
  const to = new Date(`${toDate}T00:00:00Z`);
  return Math.floor((to.getTime() - from.getTime()) / 86400000);
}

// ---------------------------------------------------------------------------
// census
// ---------------------------------------------------------------------------

export function buildSnapshot(componentsDir, consumerRoot, windowDays = 60, excludePaths = []) {
  const libraryNames = libraryComponentNames(componentsDir);
  const references = new Map();
  for (const name of [...libraryNames].sort()) {
    references.set(name, { name, references: 0, files: [], prop_variants: {}, staging: 0 });
  }
  const stagingEntries = [];
  const wild = new Map();
  let scannedFiles = 0;

  for (const path of listFiles(consumerRoot)) {
    const ext = extname(path);
    if (![".vue", ".ts", ".tsx", ".js", ".jsx", ".mts", ".mjs"].includes(ext)) continue;
    if (isExcluded(path, consumerRoot)) continue;
    const rel = relative(consumerRoot, path).split("\\").join("/");
    scannedFiles += 1;

    const text = readFileSync(path, "utf-8");
    const staging = text.includes(STAGING_MARKER);
    const legacy = text.includes(LEGACY_MARKER);
    const scriptMatch = text.match(SCRIPT_BLOCK_RE);
    const templateMatch = text.match(TEMPLATE_BLOCK_RE);
    const { imports, dynamic } = scriptMatch ? parseImports(scriptMatch[1]) : { imports: {}, dynamic: new Set() };
    const tags = templateMatch ? walkTags(parseTemplate(templateMatch[1])) : [];
    const importedNames = new Set(Object.keys(imports));

    let localName = null;
    if (ext === ".vue") {
      localName = basename(path, ".vue");
      if (localName && /^[A-Z]/.test(localName) && isWildName(localName, libraryNames)) {
        if (!wild.has(localName)) {
          wild.set(localName, {
            name: localName,
            files: [],
            usages: 0,
            library_alternative: suggestLibraryName(localName, libraryNames),
          });
        }
      }
    }

    for (const tag of tags) {
      if (!tag.name || !/^[A-Z]/.test(tag.name)) continue;
      if (libraryNames.has(tag.name)) {
        const entry = references.get(tag.name);
        entry.references += 1;
        if (!entry.files.includes(rel)) entry.files.push(rel);
        if (staging) entry.staging += 1;
        for (const [attribute, value] of Object.entries(tag.attributes).sort()) {
          if (attribute.startsWith(":") || attribute.startsWith("@") || attribute.startsWith("v-")) continue;
          const key = value ? `${attribute}=${value}` : attribute;
          entry.prop_variants[key] = (entry.prop_variants[key] || 0) + 1;
        }
      } else if (localName && tag.name === localName) {
        const record = wild.get(localName);
        if (record) {
          record.usages += 1;
          if (!record.files.includes(rel)) record.files.push(rel);
        }
      } else if (importedNames.has(tag.name)) {
        let entry = references.get(tag.name);
        if (!entry) {
          entry = { name: tag.name, references: 0, files: [], prop_variants: {}, staging: 0 };
          references.set(tag.name, entry);
        }
        entry.references += 1;
        if (!entry.files.includes(rel)) entry.files.push(rel);
      }
    }

    for (const [name, module] of Object.entries(imports)) {
      if (name === "*side-effect*") continue;
      if (!libraryNames.has(name)) continue;
      const entry = references.get(name);
      const rendered = tags.some((tag) => tag.name === name);
      if (!entry.files.includes(rel)) {
        entry.files.push(rel);
        entry.references += 1;
        if (staging) entry.staging += 1;
      } else if (!rendered) {
        entry.references += 1;
        if (staging) entry.staging += 1;
      }
    }

    if (staging) {
      stagingEntries.push({
        file: rel,
        legacy,
        components: [
          ...new Set(tags.filter((tag) => libraryNames.has(tag.name)).map((tag) => tag.name)),
        ].sort(),
      });
    }
    void dynamic;
  }

  const today = new Date().toISOString().slice(0, 10);
  const history = loadHistory(
    consumerRoot,
    componentsDir,
    today,
    excludePaths.length ? excludePaths[0] : null,
  );
  for (const entry of references.values()) {
    const dates = entry.files
      .map((file) => gitFirstCommitDate(consumerRoot, file))
      .filter(Boolean)
      .sort();
    entry.first_seen = dates.length ? dates[0] : null;
    let zeroDays = null;
    for (const snapshot of history) {
      const counts = new Map(
        snapshot.components
          .filter((item) => item && typeof item === "object")
          .map((item) => [String(item.name || ""), Number(item.references || 0)]),
      );
      const generated = String(snapshot.generated_at || "").slice(0, 10);
      if (!/^\d{4}-\d{2}-\d{2}$/.test(generated)) continue;
      if ((counts.get(entry.name) || 0) === 0) {
        const age = daysBetween(generated, today);
        zeroDays = zeroDays === null ? age : Math.max(zeroDays, age);
      } else {
        zeroDays = 0;
      }
    }
    entry.zero_days = zeroDays;
    const age = entry.first_seen ? daysBetween(entry.first_seen, today) : null;
    entry.age_days = age;
    entry.retire_candidate = Boolean(
      entry.references === 0 &&
        entry.staging === 0 &&
        zeroDays !== null &&
        zeroDays >= windowDays &&
        (age === null || age >= windowDays),
    );
    const alternatives = [...wild.values()].filter(
      (item) => item.library_alternative === entry.name,
    );
    if (entry.references === 0 && alternatives.length) entry.verdict = "api-hard-to-use";
    else if (entry.references === 0) entry.verdict = "zombie";
    else if (entry.retire_candidate) entry.verdict = "zombie";
    else entry.verdict = "in-use";
    entry.files.sort();
    entry.prop_variants = Object.fromEntries(
      Object.entries(entry.prop_variants).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)),
    );
  }

  for (const record of wild.values()) record.files.sort();

  return {
    schema_version: SNAPSHOT_SCHEMA_VERSION,
    generated_at: today,
    components_dir: componentsDir,
    consumer_root: consumerRoot,
    window_days: windowDays,
    scanned_files: scannedFiles,
    history_snapshots: history.map((item) => item._path),
    components: [...references.values()].sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0)),
    staging: stagingEntries,
    wild_alternatives: [...wild.values()].sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0)),
  };
}

function parseArgs(argv) {
  const options = { windowDays: 60 };
  for (let index = 0; index < argv.length; index += 1) {
    const arg = argv[index];
    if (arg === "--components-dir") {
      options.componentsDir = argv[index + 1];
      index += 1;
    } else if (arg.startsWith("--components-dir=")) {
      options.componentsDir = arg.slice("--components-dir=".length);
    } else if (arg === "--consumer-root") {
      options.consumerRoot = argv[index + 1];
      index += 1;
    } else if (arg.startsWith("--consumer-root=")) {
      options.consumerRoot = arg.slice("--consumer-root=".length);
    } else if (arg === "--out") {
      options.out = argv[index + 1];
      index += 1;
    } else if (arg.startsWith("--out=")) {
      options.out = arg.slice("--out=".length);
    } else if (arg === "--window-days") {
      options.windowDays = Number(argv[index + 1]);
      index += 1;
    }
  }
  return options;
}

function main(argv) {
  const options = parseArgs(argv);
  if (!options.componentsDir || !options.consumerRoot || !options.out) {
    console.error("[USAGE] 需要 --components-dir / --consumer-root / --out");
    return 1;
  }
  const snapshot = buildSnapshot(
    options.componentsDir,
    options.consumerRoot,
    options.windowDays,
    options.out ? [options.out] : [],
  );
  mkdirSync(join(options.out, ".."), { recursive: true });
  writeFileSync(options.out, JSON.stringify(snapshot, null, 2) + "\n", "utf-8");
  console.log(
    `USAGE-SNAPSHOT OK components=${snapshot.components.length} staging=${snapshot.staging.length} wild=${snapshot.wild_alternatives.length} out=${options.out}`,
  );
  return 0;
}

if (process.argv[1] && process.argv[1].endsWith("scan_ui_usage.mjs")) {
  process.exit(main(process.argv.slice(2)));
}
