# 05-ZCode 动态工作流与门禁规范

> **编排与执行层定位**：将 [U1 设计宪法](01-U1设计宪法与概念转化规范.md)、[U2 视觉语言与多维 Tokens](02-U2视觉语言与多维Tokens规范.md)、[U3 Vue 3 组件与表面体验](03-U3Vue3组件架构与表面体验规范.md) 和 [U4 治理演化与资产台账](04-U4治理演化与资产台账规范.md) 落地为确定性、可审计、零漂移的 **ZCode 原生动态工作流（`.dwf.ts`）**、**9 类专职子智能体矩阵（含消费期驻守顾问 `ui-librarian`；盲审终审复用 `blind-design-reviewer` 的全新实例，角色总数恒为 9）**与 **Gate 0 ~ Gate 5 硬门禁体系**。

---

## 一、 L2 工作流完成契约声明

为保证与 `go-system-builder`、`agentic-admin-spec`、`agentic-delivery-planner` 或任意外部项目无缝衔接，本工作流声明如下完成契约：

| 声明项 | 规范定义 |
| --- | --- |
| **工作流标识** | `ui-design-system`（同名三处：完成契约表、`.zcode/workflows/ui-design-system.dwf.ts` 文件名、交付说明；改标识时三处同改） |
| **标识命名空间（三套，不得互换）** | ① **仓库/目录标识** = `agentic-ui-system`（本仓）；② **ZCode 工作流标识** = `ui-design-system`；③ **资产看板行标识** = `ui-spec` / `component-library`（登记在目标项目根 `ASSETS.md`）。三者各自独立，禁止互相代用 |
| **运行模式与分级** | `mode: "bootstrap" \| "iterate"`；`tier: "mvb" \| "standard" \| "scale"`（默认 `standard`） |
| **目的** | 独立按 U1–U4 分层建立或增量迭代项目的 UI 设计系统（设计宪法、概念机制、多维 DTCG Tokens、Vue 3 组件库与表面骨架、治理台账）；不编写具体业务页面，不替代业务架构与业务 E2E |
| **输入** | `bootstrap`：产品定位/替代参照、接触面清单、技术栈配置与 `tier`；`iterate`：资产看板上已登记的 UI 规范目录、组件库目录，以及本次组件缺口短说明或转正的例外记录 |
| **输出** | 规范目录中的宪法、术语、Token 与证据；组件库目录中的 Vue 3 组件、用法说明与测试；`ASSETS.md` 上的 `ui-spec` 与 `component-library` 两行 |
| **覆盖关注点** | `S1/S2`（UI 设计宪法、多维 Tokens 与组件/表面规范）、`S6`（可运行 Vue 3 组件包与单元测试）、`S7`（浏览器灌测渲染、视觉截图、A11y 与无题解独立盲审） |
| **完成条件（`done_when`，按车道分列）** | **① `bootstrap`（`standard` / `scale`）**：宪法竞争方案与视觉样板经原生 `Escalation` 人工确认；**Gate 0 ~ Gate 5 全部确定性门禁通过**；Typecheck + Vitest + Playwright 破坏性灌测 + `axe-core` 全通过；双阶段独立盲审通过（阻塞项经 `confirmer` 复现并清零，由 `blind-design-reviewer` 的**全新实例**终审签收）；收尾按 [§六 完整调用形态](05-ZCode动态工作流与门禁规范.md) 登记看板两行。<br>**② `bootstrap`（`mvb`）**：门禁集合与 ① 完全相同（Gate 0 ~ Gate 5 仍全部通过），**仅裁剪检查范围**——Gate 2 / Gate 3 只覆盖 6 个核心组件与已声明主题，不降低门禁本身。<br>**③ `iterate` 轻量快车道**：**不重跑 Gate 0 / Gate 1**（沿用首次冻结版本的既有证据），只跑 **Gate 2-Diff + Gate 3（限定变更组件）** + 局部盲审；**必须保留 Gate 5**（看板两行已登记、两个资产目录存在且非空、审查短说明点名的证据文件真实存在）；**Gate 4 由替代验收承担**——局部盲审通过 + `exceptions.md` / `retired-ledger.md` 自检 + `registry.json` / `ui-index.md` 的 `--check` 零漂移，结论写入审查短说明。<br>**④ `iterate` 完整车道**：Gate 2-Diff + Gate 3 + **Gate 4** + **Gate 5** 全部通过（`R3 major` 另需原生 `Escalation` 人工批准）。<br>**⑤ 通用收尾**：任何车道收尾前都必须调用 `../tools/asset_board.py register` 登记本次目录；**未登记则本工作流未完成，下游不搜索仓库**。<br>**禁止事项**：快车道**不得声称“Gate 0 ~ Gate 5 全绿”**——它只跑 Gate 2-Diff / Gate 3 / Gate 5，Gate 0 / Gate 1 沿用既有证据、Gate 4 由替代验收承担；`done_when` 与审查短说明必须按实际上跑的子集如实书写 |
| **后继消费方** | 外部主体系（`agentic-delivery-planner` / `Implementation`）或原型推导工作流（`agentic-admin-spec`） |

---

## 二、 ZCode 原生 `.dwf.ts` 运行时契约与 `workflow-kit` 模式

与 `agentic-admin-spec` 保持一致的 ZCode 原生工程约束：

1. **三层运行时载体**：
   - `AGENTS.md`：全局 UI 四层铁律与负向禁令（禁空话风格、禁裸色值/Primitive 直用、禁暗黑模式与假成功未知态、禁跳过 A11y 与灌测、禁在组件内写业务请求）；
   - `.zcode/agents/*.md`：9 个专职子智能体双重身份文件（脚本运行时通过 `files.read()` 读取并剥离 frontmatter 后注入 `agent(name, { system })`）；**盲审终审由 `blind-design-reviewer` 的全新实例承担**（实例标签如 `盲审终验·fresh`，对应 agentic-admin-spec 的 `fresh_final_reviewer_assignment` 惯例），**不新增角色文件，角色总数恒为 9**；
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
    PRE["Phase Preflight: 读取 mode / tier / 资产看板、规范目录与组件缺口说明"] --> SPLIT{"mode?"}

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
    I0 -->|"仅组件或 L4 表面壳新增或修改"| P3

    P3["Phase 3 (U3 契约): 组件分层 API、表达强度衰减与五态反黑产矩阵<br/>(ui-system-architect + Gate 2)"] --> P4["Phase 4 (U3 实现): 按组件并行实现 ∥ 独立单测与破坏性灌测编写<br/>(component-builder ∥ test-builder)"]
    P4 --> P5["Phase 5 (U3 硬门禁): 样式净度、单测、三料灌测、Playwright 与 axe-core<br/>(world.run: Gate 3)"]
    P5 -->|"失败定向返工 (≤3轮)"| P4
    P5 --> P6["Phase 6 (U4 独立验真): 双阶段无题解盲审 → confirmer 复现 → 定向修复 (≤2轮) → blind-design-reviewer 新实例终审"]
    P6 --> P7["Phase 7 (U4 治理发布): 非原作者盲测校验、六态冻结/退役结算、Exception 处理并登记 ASSETS.md<br/>(Gate 4 & Gate 5)"]
```

### 关键编排规则

1. **有界循环与防死磕**：
   - Phase 5（构建/净度/单测/灌测/A11y 失败）定向返工上限 **3 轮**；
   - Phase 6（独立盲审阻塞 Finding）修订上限 **2 轮**；
   - 超过上限或同一根因连续两轮未消除，立即停止循环，保留现场证据与失败报告返回 `exhausted` / `blocked`，交由人工介入。
2. **按 `tier` 自动裁剪范围**（裁剪的是**范围**，不是**门禁集合**）：
   - `mvb`：仅生成 6 个核心组件（对应 U1 生死节点 ⑥），跳过 `S-2~S-4` 多品牌矩阵，快速跑通首轮闭环；**Gate 0 ~ Gate 5 一个不少**，只把 Gate 2 / Gate 3 的检查对象缩到这 6 个组件与已声明主题；
   - `standard`：生成完整首批 MVP 组件集 + Light/Dark 双主题 + 三料破坏性灌测；
   - `scale`：激活多品牌耦合光谱（`S-1~S-4`）、全套四维 Token 与 L4 表面布局壳。
   > **三套口径必须分清**（全篇统一）：**生死节点 = 6 项交付里程碑**（U1 契约、状态词典、Tokens、样板确认、灌测、发布）；**生存基线槽位 = 15 个**（动作与输入 5 + 信息与容器 4 + 浮层与确认 3 + 反馈与五态 3，见 [03 规范](03-U3Vue3组件架构与表面体验规范.md)）；**`mvb` 核心组件 = 6 个**，是 15 槽位中的子集。`standard` 填 12–15 槽位，`scale` 填满 15 槽位并追加 L4 表面壳。
3. **按组件并行与写范围隔离**：
   - Phase 4 中多个相互独立的组件可并发派发 `component-builder`（严格限定只写各自目录 `src/components/<Name>/`）；公共导出（`src/index.ts` 和组件库目录里的用法说明）在并行批次完成后串行收口。
4. **实现、测试与盲审三权分立**：
   - `component-builder` 只写组件源码与 Showcase 示例；
   - `test-builder` 在独立上下文依据 `02-component-spec.json` 编写 Vitest、五态反黑产断言、破坏性灌测与 Playwright `axe-core` 用例；
   - `blind-design-reviewer` 第一阶段严禁读取作者说明与源码，只看渲染截图与交互预览给出无题解首感判断，第二阶段再对照宪法核验反例；**终审由该角色的全新实例（实例标签如 `盲审终验·fresh`）执行**，其上下文不得包含前一轮盲审记录。
5. **`iterate` 双车道分流（快车道 vs 完整车道）**：
   - **轻量快车道（`patch` / 简单 `minor` 变体扩展）**：跳过 U1 宪法与全库扫描，无人工 `Escalation`，仅对变更组件执行 Gate 2-Diff + Gate 3（含 `registry.json`/`ui-index.md` `--check` 零漂移、三料灌测与 `axe-core`）+ 局部盲审，分钟级合入，防止流程过重逼出业务侧野生分叉；
     - **快车道必跑的 Gate**：Gate 2-Diff + Gate 3 + **Gate 5**。Gate 5 不可豁免——看板两行必须始终指向真实存在且非空的两个资产目录，审查短说明点名的证据文件必须真实存在，否则下游读不到产出；
     - **快车道不跑的 Gate 与替代验收**：Gate 0 / Gate 1 不重跑（沿用首次冻结版本的既有证据，结论随审查短说明引用）；**Gate 4 由替代验收承担**——① 局部盲审通过（含无题解第一阶段记录）；② `exceptions.md` / `retired-ledger.md` 自检（超期例外已转正或归档、已归档组件留有墓碑、废弃组件已从 `ui_search` / `ui-index.md` 隐身）；③ `registry.json` / `ui-index.md` 的 `--check` 零漂移。三项结论写入规范目录的审查短说明，作为 Gate 4 的等价证据；
     - **禁止书写**：快车道**不得声称“Gate 0 ~ Gate 5 全绿”**，`done_when`、审查短说明与对下游的交付说明必须如实列出实际跑过的 Gate 子集（Gate 2-Diff / Gate 3 / Gate 5）与被替代的 Gate 4 验收方式。
   - **完整车道（新增复杂 L3/L4 组件、Token 语义变更或 `R3 major`）**：跑全量双阶段盲审、`adoption-verifier` 消费盲测、Gate 2-Diff + Gate 3 + Gate 4 + Gate 5 及必要的人工 `Escalation`。

---

## 四、 专职子智能体矩阵（`.zcode/agents/` · 共 9 类角色）

| 角色文件 | 所属本体层与阶段 | 核心职责 | 写范围与独立性要求 |
| --- | --- | --- | --- |
| `design-constitution-strategist.md` | U1 · Phase 0 | 现实诊断、替代参照、真实不做清单、关系动词与**一核三投射**双竞争方案 | 只写 `00-design-constitution.json`；方向未定必须 `Escalation` |
| `token-architect.md` | U2 · Phase 1 | 维护 `01-verbal-glossary.json` 与四维 DTCG Tokens（含去色明度与 WCAG 调优） | 只写 `01-verbal-glossary.json` 与 `tokens/*.tokens.json`，严禁手改 `dist/tokens/*` |
| `ui-system-architect.md` | U2/U3 · Phase 2 / I0 / 3 | 设计 Style Showcase、基于真实核心页反推 L1–L4 组件（不含 L0 Token 变量）与 `src/recipes/` 配方、表达强度三级衰减、五态反黑产矩阵与迭代影响面 | 只写 `02-component-spec.json` 与 Showcase 壳 |
| `component-builder.md` | U3 · Phase 4 | 按契约与复合组件范式实现 Vue 3 + TS + Tailwind/CSS Vars 组件（Headless 原语 + 自有皮肤）与预览故事 | 仅限本次 Assignment 指定的扁平组件目录 |
| `test-builder.md` | U3 · Phase 4 | 独立编写 Vitest 单测、三料破坏性灌测、键盘 APG 与 Playwright `axe-core` 用例 | **独立于 `component-builder`**，只写测试文件 |
| `blind-design-reviewer.md` | U4 · Phase 6 | 执行**双阶段盲审**：先无题解独立看图（层级/遮标 DBA/零解释理解），再还原宪法查反例 | **严格只读**源码与 Tokens，只输出结构化审查报告 |
| `confirmer.md` | U4 · Phase 6 | 仅针对阻塞级 Finding 独立复现证据（标注 `verified` / `unconfirmed`） | 全新上下文，不修复代码、不静默删除 Finding |
| `adoption-verifier.md` | U4 · Phase 7 | 执行**非原作者消费盲测**：只读自动生成的 `registry.json`/`ui-index.md` 和编译后的 Token，组装复杂样例页验证可消费性 | 严禁读取组件内部实现源码，暴露文档或 API 盲区 |
| `ui-librarian.md` | U4 · 消费期 2 阶检索 | **驻守组件库的专职选型与组合顾问**：在独立隔离上下文中解答业务开发 Agent 的复杂组合选型、配方推荐与缺口/例外判定 | **严格只读**，强制先查 `registry.json`/`src/recipes/`，不污染主开发 Agent 上下文 |

> **盲审终审的实例化规则（全篇统一）**：返工完成后，由**未看过旧稿的新实例 `blind-design-reviewer`**（实例标签如 `盲审终验·fresh`，写入规范目录的审查短说明）执行终审签收。终审复用既有角色文件，**不新增额外角色文件**，全篇角色计数恒为 **9**（含消费期驻守顾问 `ui-librarian`）。凡出现“终审/复审/新鲜视角”字样，一律解释为该角色的新实例，禁止虚构不存在的角色文件。

---

## 五、 确定性硬门禁规格（Gate 0 ~ Gate 5）

所有确定性门禁通过 `world.run` 执行，退出码非零即硬拦截，绝不采信子 Agent 口头自述：

| 门禁 | 执行命令 | 校验对象 | 核心确定性拦截条件 |
| --- | --- | --- | --- |
| **Gate 0**<br>*(U1 宪法尺)* | `validate_ui_gates.py --gate 0` | `00-design-constitution.json` | Schema 合法；`positioning.alternatives`、`stance.conflict_yield_rule`、`core_mechanism`（一核三投射三项齐全）、`surfaces` 非空；`negative_rules ≥ 3` 且命中空泛词黑名单直接报错 |
| **Gate 1**<br>*(U2 Tokens 与对比度尺)* | `validate_ui_gates.py --gate 1` + `token_compiler.py` | `01-verbal-glossary.json` + `tokens/*.tokens.json` | W3C DTCG 结构与 `{ref}` 无环校验；Semantic 层禁裸写未登记色值；**WCAG 2.1 数学对比度**（正文/按钮/五类状态含 `unknown` ≥ 4.5:1，边框/焦点/图标 ≥ 3.0:1，覆盖全主题与全品牌组合）；确定性编译 `dist/tokens/*` |
| **Gate 2**<br>*(U3 契约与 Diff 尺)* | `validate_ui_gates.py --gate 2` / `--gate 2-diff` | 组件说明与 Token 源文件 | 每个组件含 Props/Events/Slots/ARIA/完整状态矩阵（含 `unknown` 与 `rejection` 或明确 `not_applicable` 理由）、四角色声量说明，且遵守 **Props 预算软上限**（L1 ≤ 8 / L3 ≤ 12，超限输出 **warning** 并要求该组件 `@rules` JSDoc 写明理由与拆分计划，**不因此判失败**；缺 `@rules` 说明才判硬违规）与全库统一命名词表（`variant`/`size`/`v-model:open`/`intensity` 等）；`iterate` 模式执行 `--gate 2-diff`，对照组件库目录和 Token 的当前内容判断改动是修补、增补还是破坏性调整 |
| **Gate 3**<br>*(U3 净度、灌测与 A11y 尺)* | `validate_ui_gates.py --gate 3` + `pnpm` | `src/components/**` + 运行态预览 | ① 扁平两层目录结构校验 + `vue-component-meta` 零漂移生成 `registry.json` 与 `ui-index.md`（校验每组件均含 `@useWhen`/`@avoidWhen`/`@rules` 与 Do/Don't 样例）；② 静态扫描禁裸 `#hex`/`rgb()`/`hsl()`、禁 Primitive 直用、禁 Tailwind 任意值逃逸、禁 `!important`、禁 `:deep()` 穿透与皮肤类内联 `style`、禁 `fetch`/`axios`/业务 Store；③ `pnpm typecheck` & `pnpm test:unit` 全绿；④ Playwright 驱动**三料破坏性灌测**（超长多条件 / 极短无图 / `320px` 窄屏 + Light/Dark），断言零横向溢出、零 Console/Page Error，且 **`axe-core` 零 `critical` / `serious` 违规**，落盘截图至 `reports/visual/` |
| **Gate 4**<br>*(U4 状态机、检索与退役尺)* | `validate_ui_gates.py --gate 4` | 组件库目录 `ui-system/components/` 内的 `exceptions.md`、`registry.json`、`retired-ledger.md`，与规范目录 `ui-system/spec/review-notes/` 内的审查/盲测记录 | 未批准草稿未混入可消费导出；`deprecated` 组件已从默认 `ui_search`/`ui-index.md` 隐身；超期或月复现 ≥ 2 次的例外已转正或归档；已归档组件在 `retired-ledger.md` 留有墓碑；盲审含“第一阶段无题解记录”，阻塞项经 `confirmer` 清零且消费盲测通过 |
| **Gate 5**<br>*(U4 发布一致尺)* | `validate_ui_gates.py --gate 5` | 目标项目根目录 `ASSETS.md` 与两个资产目录 | `ui-spec` 与 `component-library` 两行已登记，目录存在且非空；`registry.json`、`ui-index.md` 及审查短说明点名的证据文件真实存在。不校验看板的 JSON 结构。**本 Gate 在所有车道（含 `iterate` 轻量快车道）均不可豁免** |

### 5.1 规则 → 门禁 / 命令 / 责任方归属表

蓝图里写下的每条可判定规则都必须在下表有归属：**要么**有确定性的门禁/命令承载，**要么**明确标注为后续阶段并**从本轮 `done_when` 中移除**。禁止出现"规范里写了、但没有任何验收载体、却默认已覆盖"的情况。

| 规则 | 来源 | 责任方 (owner) | 确定性验收载体（Gate / 命令） | 本轮状态 |
| --- | --- | --- | --- | --- |
| 宪法结构与空话词拦截 | [U1](01-U1设计宪法与概念转化规范.md) | `design-constitution-strategist` | **Gate 0**：`validate_ui_gates.py --gate 0` | **本轮覆盖** |
| WCAG 对比度与 Token 编译 | [U2](02-U2视觉语言与多维Tokens规范.md) | `token-architect` | **Gate 1**：`validate_ui_gates.py --gate 1` + `token_compiler.py`（含 `--check` 零漂移） | **本轮覆盖** |
| 组件全状态矩阵、命名词表、Props 预算软上限 | [U3](03-U3Vue3组件架构与表面体验规范.md) | `ui-system-architect` | **Gate 2**：`validate_ui_gates.py --gate 2` | **本轮覆盖** |
| 样式净度、扁平目录、单测、灌测、`axe-core` | [U3](03-U3Vue3组件架构与表面体验规范.md) | `component-builder` + `test-builder` | **Gate 3**：`validate_ui_gates.py --gate 3` + `pnpm typecheck/test:unit` + Playwright | **本轮覆盖** |
| 组件内 `cn()` 三段式拼接顺序（`clsx` + `tailwind-merge`） | [U3](03-U3Vue3组件架构与表面体验规范.md) | `component-builder` | **Gate 3 ②** 静态扫描新增"类名合并须经 `cn()` 且 `protectedStates` 段位于最后"检查 | **后续阶段 M2**（静态扫描器未实现前不得声称已覆盖） |
| 例外状态机、检索隐身、退役墓碑 | [U4](04-U4治理演化与资产台账规范.md) | `ui-librarian` | **Gate 4**：`validate_ui_gates.py --gate 4` | **本轮覆盖**；`iterate` 快车道由 [§三 规则 5](05-ZCode动态工作流与门禁规范.md) 的替代验收承担 |
| 看板两行登记与目录存在 | [§六](05-ZCode动态工作流与门禁规范.md) | 工作流收尾脚本 | **Gate 5** + `../tools/asset_board.py register` | **本轮覆盖**（所有车道） |
| **默认色板清空**（`--color-*: initial;`）与"禁 `bg-blue-500` 默认色板类" | [U2 §五](02-U2视觉语言与多维Tokens规范.md) | `token-architect` | 编译侧：`token_compiler.py` 在 `standard`/`scale` 期确定性输出 `--color-*: initial;`（**Gate 1 覆盖**）；消费侧禁止默认色板类的静态拦截 | **编译侧本轮覆盖；消费侧拦截属后续阶段 M2/M3**，本轮 `done_when` 不计 |
| **依赖边界**（底层 Headless 原语仅限组件库内部，禁 `no-restricted-imports` 越界） | [U3](03-U3Vue3组件架构与表面体验规范.md) | `component-builder` + 消费仓代码所有者 | ESLint `no-restricted-imports` 配置（组件库内）+ 消费仓 CI | **后续阶段 M2/M3**（本轮无确定性门禁），本轮 `done_when` 不计 |
| **`@ui-staging` 临时件的 AST 普查监控** | [U4 §八](04-U4治理演化与资产台账规范.md) | `ui-librarian` | `python3 scripts/scan_ui_usage.py` 输出 `reports/usage-snapshot.json`，须单列 staging 分区 | **后续阶段 M1**（脚本未实现前不得声称已覆盖） |
| **消费仓棘轮门禁**（Diff-only：只卡本次新增/修改的 `.vue`） | [U4 §八](04-U4治理演化与资产台账规范.md) | 消费仓代码所有者 | 消费仓 CI/Hook：`git diff --name-only` 增量执行净度与依赖边界检查 | **后续阶段 M3**（属消费仓 CI 责任，不在本工作流门禁内），本轮 `done_when` 不计 |
| **关闭外部通用组件注册表 / MCP**（消费开发 Agent 侧只暴露 `ui_search` / `ui_get`） | [U4 §六](04-U4治理演化与资产台账规范.md) | 消费仓 Agent 配置所有者 | 消费仓 `AGENTS.md` 0 阶指针 + 工具注册清单核对 | **后续阶段 M3**（属消费仓运行时配置，无确定性门禁），本轮 `done_when` 不计 |
| AST 僵尸组件三层统计与安全退役流 | [U4 §七](04-U4治理演化与资产台账规范.md) | `ui-librarian` | `scan_ui_usage.py`（M1）+ 退役流人工确认 | **后续阶段 M1/M2** |

> **书写纪律**：审查短说明与交付说明中，标注"后续阶段"的规则只能写成"**已明确归属、待 Mx 实现**"，**不得**写成"已通过"或"已覆盖"。本轮 `done_when` 只承认上表标注"**本轮覆盖**"的条目。

---

## 六、 对外交接与目录落盘闭环

完工时把本工作流实际写出的目录登记到**目标项目根目录**的 `ASSETS.md`。下面是当前这一版工作流选用的两行；项目一开始的看板是空表，不预填它们：

| asset | summary | path |
| --- | --- | --- |
| ui-spec | Design constitution, visual language, and tokens | `ui-system/spec/` |
| component-library | Vue 3 components and usage | `ui-system/components/` |

### 6.1 资产目录唯一路径表（零歧义）

同一份工件在全篇**只允许一个路径**。下表是唯一权威来源；U1–U4 各章出现的路径一律以本表为准，出现分歧时以本表覆盖。

**规范目录 `ui-system/spec/`**

| 文件 / 目录 | 职责 | 写入方 |
| --- | --- | --- |
| `00-design-constitution.json` | U1 冻结契约 | `design-constitution-strategist` |
| `01-verbal-glossary.json` | 状态词典与全局使用决策清单 | `token-architect` |
| `tokens/primitive.tokens.json` | Primitive 色阶与基础刻度 | `token-architect` |
| `tokens/semantic.light.tokens.json` / `tokens/semantic.dark.tokens.json` | 明暗模式语义映射 | `token-architect` |
| `tokens/semantic.density.tokens.json` | 空间密度映射 | `token-architect` |
| `tokens/semantic.intensity.tokens.json` | **表达强度**映射（原 `semantic.surface.*`，随 `surface` 唯一义改名） | `token-architect` |
| `tokens/brands/<brand-id>.tokens.json` | 多品牌覆写（`S-2 ~ S-4` 才存在） | `token-architect` |
| `tokens/component.tokens.json` | 组件专属变量与防错约束 | `token-architect` |
| `dist/tokens/tokens.css` | 运行时多维 CSS Variables | `token_compiler.py`（禁手改） |
| `dist/tokens/tailwind-theme.css` | Tailwind 主题映射 | `token_compiler.py`（禁手改） |
| `dist/tokens/tokens.ts` | TS 常量与联合类型 | `token_compiler.py`（禁手改） |
| `review-notes/<date>-<topic>.md` | **审查短说明**（双阶段盲审记录、盲测结论、`L-Complete`/`E-Complete` 证据等级、`major` 迁移指引、快车道 Gate 4 替代验收结论） | `blind-design-reviewer` / `adoption-verifier` |

**组件库目录 `ui-system/components/`**

| 文件 / 目录 | 职责 | 写入方 |
| --- | --- | --- |
| `src/components/<Name>/` | 扁平同置组件目录（最多 2 层，含 `.vue` / `.meta.json` / `.test.ts` / `.stories.ts`） | `component-builder` |
| `src/recipes/` | **黄金配方层**（唯一路径；筛选列表页 / 高后果确认流 / 标准表单页等） | `ui-system-architect` |
| `src/lib/cn.ts` | **`cn()` 唯一实现**（`clsx` + `tailwind-merge`），经 `src/index.ts` 导出 | `component-builder` |
| `src/index.ts` | 唯一总入口导出（业务统一 `import { ... } from '@/ui'`） | `component-builder` |
| `registry.json` | `vue-component-meta` 自动萃取的机器可读注册表 | 构建期自动生成（禁手改） |
| `ui-index.md` | 自动萃取的极简索引（每组件/配方 1 行） | 构建期自动生成（禁手改） |
| `exceptions.md` | **3 行例外探针**（唯一位置；规范目录不再另设例外文件） | `ui-librarian` / 下游登记 |
| `retired-ledger.md` | 退役墓碑（组件名 \| 原因 \| 替代方案 \| 归档 Commit） | `ui-librarian` |
| `reports/visual/` | 三料破坏性灌测截图 | `test-builder`（Playwright 落盘） |
| `reports/axe/` | `axe-core` 无障碍扫描报告 | `test-builder` |
| `reports/usage-snapshot.json` | AST 僵尸普查快照（M1 脚本产出） | `scan_ui_usage.py` |

> **单一副本铁律**：Token **源文件与编译产物只存在于规范目录** `ui-system/spec/`，组件库目录**不得**保留第二份 `tokens/` 或 `dist/tokens/`；组件库构建与预览从规范目录引入编译产物（相对路径引用或 workspace 依赖），任何拷贝件同样受 `--check` 零漂移约束。
> **相对路径基准**：本表所有路径均**相对所属资产目录根**；资产目录根在看板上的登记路径是 `ui-system/spec/` 与 `ui-system/components/`。

### 6.2 看板登记的完整调用形态

收尾由脚本调用 monorepo 共享工具 `../tools/asset_board.py register`，**两个资产目录各调用一次**（同一 `asset` 或同一路径再次登记时更新原行，不追加重复行）。完整命令形态如下，工作流用 `world.run` 执行，禁止手改 `ASSETS.md`：

```bash
python3 ../tools/asset_board.py register \
  --project-root <目标项目根（其中含 ASSETS.md）> \
  --asset ui-spec \
  --summary "Design constitution, visual language, and tokens" \
  --path ui-system/spec/

python3 ../tools/asset_board.py register \
  --project-root <目标项目根（其中含 ASSETS.md）> \
  --asset component-library \
  --summary "Vue 3 components and usage" \
  --path ui-system/components/
```

- 两次调用**退出码都必须为 0**，任一非 0 即视为登记失败，工作流不得宣告完成（`done_when` 第 ⑤ 条）。
- `--path` 必须是目标项目内的相对目录，不写绝对路径、不写 `..`；工具会规范化尾部 `/`。
- 登记后由 **Gate 5** 复核"两行已登记 + 目录存在且非空 + 审查短说明点名的证据文件真实存在"。

### 6.3 下游怎么补组件

下游要补组件或反馈高频例外转正时，在组件库目录写一份短说明（写清缺什么、用在哪个接触面 `surface`、必须守住的状态和约束）或登记 `exceptions.md`，触发 `iterate` 双车道闭环；不另建 Manifest 或请求 JSON。

---

## 七、 分阶段落地路线图（M0 → M3）

| 里程碑 | 交付目标 | 验收标准 |
| --- | --- | --- |
| **M0：U1–U4 契约与底座** | 编写 `AGENTS.md`，约定 UI 规范目录与组件库目录如何登记到资产看板 | 看板上的两行能指向可阅读的目录；[§6.1 唯一路径表](05-ZCode动态工作流与门禁规范.md) 与实际目录结构一致 |
| **M1：编译器、普查脚本与 Gate 0–5 确定性门禁** | 实现 `scripts/token_compiler.py`（四维正交编译）、`scripts/validate_ui_gates.py`（Gate 0 ~ Gate 5）、`scripts/scan_ui_usage.py`（AST 僵尸组件普查输出 `reports/usage-snapshot.json`，含 staging 分区）及 0/1 阶极简检索工具（`ui_search` / `ui_get`）与单元测试 | `python3 scripts/test_ui_gates.py -v` 全绿，能准确拦截低对比度、空话宪法、裸 hex、缺失未知态、Breaking Props 与未隐身的废弃组件；`scan_ui_usage.py` 可输出含 `@ui-staging` 分区的快照 |
| **M2：Vue 3 灌测沙盒与 ZCode 工作流** | 搭建最小 Vue 3 + Vite + Tailwind + Headless 原语 + `vue-component-meta` + Vitest + Playwright（含三料灌测与 `axe-core`）工程骨架；编写 **9 个** `.zcode/agents/*.md`（含 `ui-librarian.md`，终审复用 `blind-design-reviewer` 新实例，不新增角色文件）与 `tools/workflow-kit` 构建 `ui-design-system.dwf.ts`；实现 `cn()`（`clsx` + `tailwind-merge`）唯一实现与三段式拼接静态扫描、组件库内 `no-restricted-imports` 依赖边界配置 | `build.py --check` 零漂移；`registry.json`/`ui-index.md` 自动生成；门禁脚本可端到端驱动真实 Vue 3 组件灌测与无障碍校验；Gate 3 ② 能拦截"未走 `cn()` 或 `protectedStates` 段不在最后"的写法 |
| **M3：双模式 × 分级实战验收** | 在 ZCode 平台真实运行一次 `bootstrap (standard)`（经双方案拍板、Style Showcase 去色/遮标确认）与一次 `iterate`（消费例外转正新增 1 个组件，并模拟 1 次 `R3 major` 破坏性变更触发 `Escalation`）；落地消费仓侧棘轮门禁 CI、默认色板类消费侧拦截与"只暴露 `ui_search`/`ui_get`"的 Agent 工具配置 | 两轮真实运行都更新了资产看板的两行，目录里有三料灌测截图、双阶段盲审记录、非原作者盲测通过与零严重违规 A11y 报告；快车道运行记录中如实标注"Gate 2-Diff / Gate 3 / Gate 5 已跑、Gate 4 由替代验收承担、Gate 0/1 沿用既有证据" |
