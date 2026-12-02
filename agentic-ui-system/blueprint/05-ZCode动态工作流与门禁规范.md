# 05-ZCode 动态工作流与门禁规范

> **编排与执行层定位**：将 [U1 设计宪法](01-U1设计宪法与概念转化规范.md)、[U2 视觉语言与多维 Tokens](02-U2视觉语言与多维Tokens规范.md)、[U3 Vue 3 组件与表面体验](03-U3Vue3组件架构与表面体验规范.md) 和 [U4 治理演化与资产台账](04-U4治理演化与资产台账规范.md) 落地为确定性、可审计、零漂移的 **ZCode 原生动态工作流（`.dwf.ts`）**、**8 类专职子智能体矩阵**与 **Gate 0 ~ Gate 5 硬门禁体系**。

---

## 一、 L2 工作流完成契约声明

为保证与 `go-system-builder`、`agentic-admin-spec`、`agentic-delivery-planner` 或任意外部项目无缝衔接，本工作流声明如下完成契约：

| 声明项 | 规范定义 |
| --- | --- |
| **工作流标识** | `ui-design-system` |
| **运行模式与分级** | `mode: "bootstrap" \| "iterate"`；`tier: "mvb" \| "standard" \| "scale"`（默认 `standard`） |
| **目的** | 独立按 U1–U4 分层建立或增量迭代项目的 UI 设计系统（设计宪法、概念机制、多维 DTCG Tokens、Vue 3 组件库与表面骨架、治理台账）；不编写具体业务页面，不替代业务架构与业务 E2E |
| **输入** | `bootstrap`：产品定位/替代参照、接触面清单、技术栈配置与 `tier`；`iterate`：当前 `ui-system-manifest.json`、`00-design-constitution.json`、`component-catalog.json` 及本次 `component-request.json`（或转正的 `Exception` 记录） |
| **输出** | `00-design-constitution.json`、`01-verbal-glossary.json`、`tokens/*.tokens.json`、`dist/tokens/*`、`02-component-spec.json`、Vue 3 组件源码与测试、破坏性灌测与 Playwright/`axe-core` 报告、`handoff/component-catalog.json`、`handoff/exception-ledger.json`、`handoff/ui-system-manifest.json` |
| **覆盖关注点** | `S1/S2`（UI 设计宪法、多维 Tokens 与组件/表面规范）、`S6`（可运行 Vue 3 组件包与单元测试）、`S7`（浏览器灌测渲染、视觉截图、A11y 与无题解独立盲审） |
| **完成条件（`done_when`）** | 宪法竞争方案与视觉样板（`bootstrap`）或 `major` 破坏性变更（`iterate`）经原生 `Escalation` 人工确认；Gate 0 ~ Gate 5 确定性门禁全绿；Typecheck + Vitest + Playwright 破坏性灌测 + `axe-core` 全通过；双阶段独立盲审通过（阻塞项经 `confirmer` 复现并清零，`fresh-reviewer` 终审签收）；`ui-system-manifest.json` 版本链与 `evidence_level` 完整 |
| **后继消费方** | 外部主体系（`agentic-delivery-planner` / `Implementation`）或原型推导工作流（`agentic-admin-spec`） |

---

## 二、 ZCode 原生 `.dwf.ts` 运行时契约与 `workflow-kit` 模式

与 `agentic-admin-spec` 保持一致的 ZCode 原生工程约束：

1. **三层运行时载体**：
   - `AGENTS.md`：全局 UI 四层铁律与负向禁令（禁空话风格、禁裸色值/Primitive 直用、禁暗黑模式与假成功未知态、禁跳过 A11y 与灌测、禁在组件内写业务请求）；
   - `.zcode/agents/*.md`：8 个专职子智能体双重身份文件（脚本运行时通过 `files.read()` 读取并剥离 frontmatter 后注入 `agent(name, { system })`）；
   - `.zcode/workflows/ui-design-system.dwf.ts`：通过 `tools/workflow-kit/build.py` 将可单测的纯 TS 路由/Diff/Tier 裁剪核心与工作流正文内联拼装，禁止手写散落重复逻辑，CI 使用 `--check` 保证零漂移。
2. **ZCode `.dwf.ts` 硬语法要求**：
   - 首行必须包含 `/* zcode-workflow ... */` frontmatter，声明 `mode`、`tier`、`requestPath`、`targetDir`、`components` 等结构化参数；
   - 使用顶层 `await` + 最终 `return`；使用 `phase()`、`agent()`、`ask<T>()`、`world.run()`（命令名须为编译期字面量，如 `"python3"`、`"pnpm"`、`"npx"`、`"git"`）、`files.*`；
   - `report(item, artifactId?)` 为同步调用（不加 `await`）；`await artifact.file(id, path, { title, description, primary })` 采用三参形式，单次运行至多一个 `primary: true`；
   - 人工拍板一律走原生 **`Escalation`**，不使用 `hole()` 替代审批。

---

## 三、 双模式 × U1–U4 端到端编排拓扑

```mermaid
flowchart TB
    PRE["Phase Preflight: 读取 mode / tier / 现有 Manifest、宪法与 Request"] --> SPLIT{"mode?"}

    SPLIT -->|"bootstrap"| P0["Phase 0 (U1): 设计宪法、不做清单与一核三投射<br/>(design-constitution-strategist + Gate 0)"]
    P0 -.->|"双实质差异竞争方案拍板"| ESC0(["原生 Escalation"])
    ESC0 -.-> P0
    P0 --> P1["Phase 1 (U2): 状态词典 + 多维 DTCG Tokens + WCAG/明度编译<br/>(token-architect + Gate 1)"]
    P1 --> P2["Phase 2 (U2 验真): Style Showcase 渲染<br/>(去色灰度 + 遮标 DBA + 双主题截图)"]
    P2 -.->|"视觉样板人工确认"| ESC1(["原生 Escalation"])
    ESC1 -.-> P2
    P2 --> P3

    SPLIT -->|"iterate"| I0["Phase I0 (U4→U1/U2/U3): 增量需求 / 例外转正解析与兼容性定级<br/>(ui-system-architect + Gate 2-Diff)"]
    I0 -.->|"存在 Breaking Change (major / R3)"| ESC2(["原生 Escalation<br/>人工批准破坏性升版"])
    ESC2 -.-> I0
    I0 -->|"若涉及 Tokens/宪法微调"| P1
    I0 -->|"仅组件/表面新增或修改"| P3

    P3["Phase 3 (U3 契约): 组件分层 API、表面衰减与五态反黑产矩阵<br/>(ui-system-architect + Gate 2)"] --> P4["Phase 4 (U3 实现): 按组件并行实现 ∥ 独立单测与破坏性灌测编写<br/>(component-builder ∥ test-builder)"]
    P4 --> P5["Phase 5 (U3 硬门禁): 样式净度、单测、三料灌测、Playwright 与 axe-core<br/>(world.run: Gate 3)"]
    P5 -->|"失败定向返工 (≤3轮)"| P4
    P5 --> P6["Phase 6 (U4 独立验真): 双阶段无题解盲审 → confirmer 复现 → 定向修复 (≤2轮) → fresh-reviewer 终审"]
    P6 --> P7["Phase 7 (U4 治理发布): 非原作者盲测校验、四态冻结、Exception 结算与 Manifest 发布<br/>(Gate 4 & Gate 5)"]
```

### 关键编排规则

1. **有界循环与防死磕**：
   - Phase 5（构建/净度/单测/灌测/A11y 失败）定向返工上限 **3 轮**；
   - Phase 6（独立盲审阻塞 Finding）修订上限 **2 轮**；
   - 超过上限或同一根因连续两轮未消除，立即停止循环，保留现场证据与失败报告返回 `exhausted` / `blocked`，交由人工介入。
2. **按 `tier` 自动裁剪范围**：
   - `mvb`：仅生成 6 个核心生死节点组件，跳过 `S-2~S-4` 多品牌矩阵，快速跑通首轮闭环；
   - `standard`：生成完整首批 MVP 组件集 + Light/Dark 双主题 + 三料破坏性灌测；
   - `scale`：激活多品牌耦合光谱（`S-1~S-4`）、全套四维 Token 与 L4 表面布局壳。
3. **按组件并行与写范围隔离**：
   - Phase 4 中多个相互独立的组件可并发派发 `component-builder`（严格限定只写各自目录 `src/components/<Name>/`）；公共导出（`src/index.ts`、`handoff/component-catalog.json`）在并行批次完成后串行收口。
4. **实现、测试与盲审三权分立**：
   - `component-builder` 只写组件源码与 Showcase 示例；
   - `test-builder` 在独立上下文依据 `02-component-spec.json` 编写 Vitest、五态反黑产断言、破坏性灌测与 Playwright `axe-core` 用例；
   - `blind-design-reviewer` 第一阶段严禁读取作者说明与源码，只看渲染截图与交互预览给出无题解首感判断，第二阶段再对照宪法核验反例。

---

## 四、 专职子智能体矩阵（`.zcode/agents/` · 共 8 类角色）

| 角色文件 | 所属本体层与阶段 | 核心职责 | 写范围与独立性要求 |
| --- | --- | --- | --- |
| `design-constitution-strategist.md` | U1 · Phase 0 | 现实诊断、替代参照、真实不做清单、关系动词与**一核三投射**双竞争方案 | 只写 `00-design-constitution.json`；方向未定必须 `Escalation` |
| `token-architect.md` | U2 · Phase 1 | 维护 `01-verbal-glossary.json` 与四维 DTCG Tokens（含去色明度与 WCAG 调优） | 只写 `01-verbal-glossary.json` 与 `tokens/*.tokens.json`，严禁手改 `dist/tokens/*` |
| `ui-system-architect.md` | U2/U3 · Phase 2 / I0 / 3 | 设计 Style Showcase、规划 L1–L4 组件分层、表面三级衰减、五态反黑产矩阵与迭代影响面 | 只写 `02-component-spec.json` 与 Showcase 壳 |
| `component-builder.md` | U3 · Phase 4 | 按契约实现 Vue 3 + TS + Tailwind/CSS Vars 组件与预览故事 | 仅限本次 Assignment 指定的组件目录 |
| `test-builder.md` | U3 · Phase 4 | 独立编写 Vitest 单测、三料破坏性灌测、键盘 APG 与 Playwright `axe-core` 用例 | **独立于 `component-builder`**，只写测试文件 |
| `blind-design-reviewer.md` | U4 · Phase 6 | 执行**双阶段盲审**：先无题解独立看图（层级/遮标 DBA/零解释理解），再还原宪法查反例 | **严格只读**源码与 Tokens，只输出结构化审查报告 |
| `confirmer.md` | U4 · Phase 6 | 仅针对阻塞级 Finding 独立复现证据（标注 `verified` / `unconfirmed`） | 全新上下文，不修复代码、不静默删除 Finding |
| `adoption-verifier.md` | U4 · Phase 7 | 执行**非原作者消费盲测**：仅凭 `component-catalog.json` 与 `dist/tokens/*` 组装复杂样例页验证可消费性 | 严禁读取组件内部实现源码，暴露文档或 API 盲区 |

> 修订完成后，由未看过旧稿的新实例 `blind-design-reviewer`（如 `盲审终验·fresh`）执行终审，并在 Manifest 中记录 `reviewer_assignment`。

---

## 五、 确定性硬门禁规格（Gate 0 ~ Gate 5）

所有确定性门禁通过 `world.run` 执行，退出码非零即硬拦截，绝不采信子 Agent 口头自述：

| 门禁 | 执行命令 | 校验对象 | 核心确定性拦截条件 |
| --- | --- | --- | --- |
| **Gate 0**<br>*(U1 宪法尺)* | `validate_ui_gates.py --gate 0` | `00-design-constitution.json` | Schema 合法；`positioning.alternatives`、`stance.conflict_yield_rule`、`core_mechanism`（一核三投射三项齐全）、`surfaces` 非空；`negative_rules ≥ 3` 且命中空泛词黑名单直接报错 |
| **Gate 1**<br>*(U2 Tokens 与对比度尺)* | `validate_ui_gates.py --gate 1` + `token_compiler.py` | `01-verbal-glossary.json` + `tokens/*.tokens.json` | W3C DTCG 结构与 `{ref}` 无环校验；Semantic 层禁裸写未登记色值；**WCAG 2.1 数学对比度**（正文/按钮/五类状态含 `unknown` ≥ 4.5:1，边框/焦点/图标 ≥ 3.0:1，覆盖全主题与全品牌组合）；确定性编译 `dist/tokens/*` |
| **Gate 2**<br>*(U3 契约与 Diff 尺)* | `validate_ui_gates.py --gate 2` / `--gate 2-diff` | `02-component-spec.json` | 每个组件含 Props/Events/Slots/ARIA/完整状态矩阵（含 `unknown` 与 `rejection` 或明确 `not_applicable` 理由）与四角色声量说明；`iterate` 模式执行 `--gate 2-diff` 比对旧 `component-catalog.json` 与 Tokens，输出 `diff-report.json`（判定 `patch`/`minor`/`major`） |
| **Gate 3**<br>*(U3 净度、灌测与 A11y 尺)* | `validate_ui_gates.py --gate 3` + `pnpm` | `src/components/**` + 运行态预览 | ① 静态扫描禁裸 `#hex`/`rgb()`/`hsl()`、禁 Primitive 直用、禁 Tailwind 任意值逃逸、禁 `!important`、禁 `fetch`/`axios`/业务 Store；② `pnpm typecheck` & `pnpm test:unit` 全绿；③ Playwright 驱动**三料破坏性灌测**（超长多条件 / 极短无图 / `320px` 窄屏 + Light/Dark），断言零横向溢出、零 Console/Page Error，且 **`axe-core` 零 `critical` / `serious` 违规**，落盘截图至 `reports/visual/` |
| **Gate 4**<br>*(U4 状态机与治理尺)* | `validate_ui_gates.py --gate 4` | `handoff/exception-ledger.json` + 审查与盲测报告 | 校验工件状态机合法（无未批准 `Draft` 混入）；校验超期或月复现 ≥ 2 次的 `Exception` 已触发转正或归档；校验 `blind-design-reviewer` 报告含“第一阶段无题解记录”、阻塞项均经 `confirmer` 清零且 `adoption-verifier` 盲测通过 |
| **Gate 5**<br>*(U4 发布一致尺)* | `validate_ui_gates.py --gate 5` | `handoff/ui-system-manifest.json` + `handoff/component-catalog.json` | 校验 Schema 与 SemVer 版本链（`iterate` 下 `supersedes` 严格递增）；校验 `evidence_level`（`L-Complete` / `E-Complete`）与实际证据文件匹配；校验 Manifest 引用路径（宪法、Tokens、组件包、A11y 报告、截图目录、`reviewer_assignment`）全部真实存在 |

---

## 六、 核心交接契约结构

### 1. `handoff/ui-system-manifest.json`（对外唯一版本事实源）

```json
{
  "schema_version": "2.0",
  "workflow_version": "2",
  "mode": "iterate",
  "tier": "standard",
  "version": "1.1.0",
  "change_level": "minor",
  "reversibility": "R2",
  "supersedes": "1.0.0",
  "request_id": "CR-2026-003",
  "evidence_level": "E-Complete",
  "constitution_path": "00-design-constitution.json",
  "verbal_glossary_path": "01-verbal-glossary.json",
  "coupling_level": "S-1",
  "supported_surfaces": ["workspace", "portal"],
  "stack": {
    "framework": "vue3",
    "language": "typescript",
    "styling": "tailwind-css-vars"
  },
  "tokens": {
    "dtcg_dir": "tokens/",
    "css_entry": "dist/tokens/tokens.css",
    "tailwind_theme": "dist/tokens/tailwind-theme.css",
    "ts_entry": "dist/tokens/tokens.ts"
  },
  "catalog_path": "handoff/component-catalog.json",
  "exception_ledger_path": "handoff/exception-ledger.json",
  "package_entry": "src/index.ts",
  "changed_components": ["UiDateRangePicker"],
  "breaking_changes": [],
  "affected_components": [],
  "verification": {
    "gates_passed": ["gate-1", "gate-2", "gate-2-diff", "gate-3", "gate-4", "gate-5"],
    "destructive_stress_passed": true,
    "a11y_report": "reports/a11y/v1.1.0.json",
    "visual_evidence_dir": "reports/visual/v1.1.0/",
    "blind_review_report": "reports/review/v1.1.0-blind.json",
    "adoption_check_passed": true,
    "reviewer_assignment": "盲审终验·fresh·v1.1.0"
  },
  "status": "frozen"
}
```

### 2. `handoff/component-request.json`（下游或例外转正触发迭代的输入）

```json
{
  "schema_version": "2.0",
  "request_id": "CR-2026-003",
  "source": "agentic-admin-spec/modules/03A-L1a-catalog",
  "trigger_type": "add_component",
  "exception_ref": "EX-2026-002",
  "summary": "运营筛选区需要支持快捷区间（近7天/近30天）的日期范围选择器",
  "target_components": ["UiDateRangePicker"],
  "target_surface": "productive",
  "required_states": ["default", "hover", "focus-visible", "disabled", "error", "overflow"],
  "constraints": ["支持键盘日期导航", "遵循 compact 密度与语义 Tokens", "320px 窄屏单月折叠不溢出"]
}
```

---

## 七、 分阶段落地路线图（M0 → M3）

| 里程碑 | 交付目标 | 验收标准 |
| --- | --- | --- |
| **M0：U1–U4 契约与底座** | 编写 `AGENTS.md` 与 7 份 JSON Schema（`design-constitution`、`verbal-glossary`、`component-spec`、`component-request`、`component-catalog`、`exception-ledger`、`ui-system-manifest`） | Schema 自测全绿，示例 JSON 校验无误 |
| **M1：编译器与 Gate 0–5 确定性门禁** | 实现 `scripts/token_compiler.py`（支持四维正交编译）与 `scripts/validate_ui_gates.py`（Gate 0 ~ Gate 5，含空泛词拦截、WCAG 2.1、裸色/Primitive 扫描、API Diff、例外转正检查）及单元测试 | `python3 scripts/test_ui_gates.py -v` 全绿，能准确拦截低对比度、空话宪法、裸 hex、缺失未知态与 Breaking Props |
| **M2：Vue 3 灌测沙盒与 ZCode 工作流** | 搭建最小 Vue 3 + Vite + Tailwind + Vitest + Playwright（含三料灌测与 `axe-core`）工程骨架；编写 8 个 `.zcode/agents/*.md` 与 `tools/workflow-kit` 构建 `ui-design-system.dwf.ts` | `build.py --check` 零漂移；门禁脚本可端到端驱动真实 Vue 3 组件灌测与无障碍校验 |
| **M3：双模式 × 分级实战验收** | 在 ZCode 平台真实运行一次 `bootstrap (standard)`（经双方案拍板、Style Showcase 去色/遮标确认，交付 `v1.0.0 E-Complete`）与一次 `iterate`（消费 `Exception` 转正新增 1 个组件 `v1.1.0` + 模拟 1 次 `R3 major` Breaking Change 触发 `Escalation`） | 两轮真实运行均产出完整 Manifest、三料灌测截图、双阶段盲审记录、非原作者盲测通过与零严重违规 A11y 报告 |
