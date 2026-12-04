# 05-ZCode 动态工作流与门禁规范

> **编排与执行层定位**：将 [U1 设计宪法](01-U1设计宪法与概念转化规范.md)、[U2 视觉语言与多维 Tokens](02-U2视觉语言与多维Tokens规范.md)、[U3 Vue 3 组件与表面体验](03-U3Vue3组件架构与表面体验规范.md) 和 [U4 治理演化与资产台账](04-U4治理演化与资产台账规范.md) 落地为确定性、可审计、零漂移的 **ZCode 原生动态工作流（`.dwf.ts`）**、**9 类专职子智能体矩阵（含消费期驻守顾问 `ui-librarian`；盲审终审复用 `blind-design-reviewer` 的全新实例，角色总数恒为 9）**与 **Gate 0 ~ Gate 5 硬门禁体系**。

---

## 一、 L2 工作流完成契约声明

为保证与 `go-system-builder`、`agentic-admin-spec`、`agentic-delivery-planner` 或任意外部项目无缝衔接，本工作流声明如下完成契约：

| 声明项 | 规范定义 |
| --- | --- |
| **工作流标识** | `ui-design-system`（同名三处：完成契约表、`workflows/ui-design-system.dwf.ts` 文件名、交付说明；改标识时三处同改） |
| **标识命名空间（三套，不得互换）** | ① **仓库/目录标识** = `agentic-ui-system`（本仓）；② **ZCode 工作流标识** = `ui-design-system`；③ **资产看板行标识** = `ui-spec` / `component-library`（登记在目标项目根 `ASSETS.md`）。三者各自独立，禁止互相代用 |
| **运行模式与分级** | `mode: "bootstrap" \| "iterate"`；`tier: "mvb" \| "standard" \| "scale"`（默认 `standard`） |
| **目的** | 独立按 U1–U4 分层建立或增量迭代项目的 UI 设计系统（设计宪法、概念机制、多维 DTCG Tokens、Vue 3 组件库与表面骨架、治理台账）；不编写具体业务页面，不替代业务架构与业务 E2E |
| **输入** | `bootstrap`：`requestPath` 指向的输入说明（产品定位/替代参照、接触面清单、技术栈配置）＋ `tier`（以及 `ASSETS.md` 中的 `foundation` 基线）；`iterate`：`requestPath` 指向的组件缺口短说明、转正的例外记录或执行层回流的 `dcr/DCR-<plan_key>-<seq>.md` ＋ 资产看板上已登记的 UI 规范目录与组件库目录 ＋ `baselineRef`。**两种模式的输入说明都由 `requestPath` 提供且必须真实存在** |
| **输出** | 规范目录中的宪法、术语、Token 与证据；组件库目录中的 Vue 3 组件、用法说明与测试；`ASSETS.md` 上的 `ui-spec` 与 `component-library` 两行 |
| **覆盖关注点** | **设计层 `S1`**（**视觉基线锁定**：设计宪法与多维 Tokens 基线冻结；同一标签下的“子系统演进范围定界”由子系统专精工作流首阶段承担）与 **`S2`**（组件与数字表面规范）。组件包编译、单元测试、Playwright 灌测与 `axe-core` 属本设计套件内部的自证质量闭环，不替代执行层（`S6–S11`）的业务切片编码与黑盒验收 |
| **完成条件（`done_when`，按车道分列）** | **① `bootstrap`（`standard` / `scale`）**：宪法竞争方案与视觉样板经原生 `Escalation` 人工确认；**Gate 0 ~ Gate 5 全部确定性门禁通过**；Typecheck + Vitest + Playwright 破坏性灌测 + `axe-core` 全通过；双阶段独立盲审通过（阻塞项经 `confirmer` 复现并清零，由 `blind-design-reviewer` 的**全新实例**终审签收）；收尾按 [§六 完整调用形态](05-ZCode动态工作流与门禁规范.md) 登记看板两行。<br>**② `bootstrap`（`mvb`）**：门禁集合与 ① 完全相同（Gate 0 ~ Gate 5 仍全部通过），**仅裁剪检查范围**——Gate 2 / Gate 3 只覆盖 6 个核心组件与**宪法 `themes[]` 中实际声明的主题**（未声明的主题不校验、也不得宣称通过），不降低门禁本身。<br>**③ `iterate` 轻量快车道**：**不重跑 Gate 0 / Gate 1**（沿用首次冻结版本的既有证据），只跑 **Gate 2-Diff + Gate 3（限定变更组件）** + 局部盲审；**必须保留 Gate 5**（看板两行已登记、两个资产目录存在且非空、审查短说明点名的证据文件真实存在）；**Gate 4 由替代验收承担**——局部盲审通过 + `exceptions.md` / `retired-ledger.md` 自检 + `registry.json` / `ui-index.md` 的 `--check` 零漂移，结论写入审查短说明。<br>**④ `iterate` 完整车道**：Gate 2-Diff + Gate 3 + **Gate 4** + **Gate 5** 全部通过（`R3 major / Class C` 另需原生 `Escalation` 人工批准）。<br>**⑤ 通用收尾**：任何车道收尾前都必须调用 `${skillRoot}/scripts/asset_board.py register` 登记本次目录；**未登记则本工作流未完成，下游不搜索仓库**。<br>**禁止事项**：快车道**不得声称“Gate 0 ~ Gate 5 全绿”**——它只跑 Gate 2-Diff / Gate 3 / Gate 5，Gate 0 / Gate 1 沿用既有证据、Gate 4 由替代验收承担；`done_when` 与审查短说明必须按实际上跑的子集如实书写 |
| **后继消费方** | 子系统整体设计套件（如 `agentic-admin-spec`）、交付规划工作流（`agentic-delivery-planner` C1–C8 审计）与[执行层单 Issue 交付工作流](../../blueprint/l3-workflows/L3-wf-issue-delivery.md) |

---

## 二、 ZCode 原生 `.dwf.ts` 运行时契约与 `workflow-kit` 模式

与 `agentic-admin-spec` 保持一致的 ZCode 原生工程约束：

1. **三层运行时载体**（均在 `<skillRoot>` skill 资产根下，默认 `.agents/skills/ui-design-system/`）：
   - `references/agents-md.md`：全局 UI 四层铁律与负向禁令（禁空话风格、禁裸色值/Primitive 直用、禁暗黑模式与假成功未知态、禁跳过 A11y 与灌测、禁在组件内写业务请求）；工作流加载角色时显式读取并与 Persona 拼接注入，不依赖目标项目根 `AGENTS.md`；
   - `references/personas/*.md`：9 个专职子智能体角色文件（全部设置 `injectAgentsMd: false`；脚本运行时通过 `files.read()` 读取并剥离 frontmatter 后注入 `agent(name, { system })`）；**盲审终审由 `blind-design-reviewer` 的全新实例承担**（实例标签如 `盲审终验·fresh`），**不新增角色文件，角色总数恒为 9**；
   - `workflows/ui-design-system.dwf.ts`：资源仓中的可见生成物；通过 `${skillRoot}/tools/workflow-kit/build.py` 将可单测的纯 TS 核心与工作流正文内联拼装，安装时由 `install.py` 生成到目标项目 `.zcode/workflows/ui-design-system.dwf.ts`，CI 使用 `--check` 保证零漂移。
2. **ZCode `.dwf.ts` 硬语法要求**：
   - 首行必须包含 `/* zcode-workflow ... */` frontmatter，声明 `mode`、`tier`、`requestPath`、`targetDir`、`components`、`skillRoot`、`baselineRef` 等结构化参数（**参数全集与语义见 §2.1，禁止出现清单外的隐式参数**）；
   - 使用顶层 `await` + 最终 `return`；使用 `phase()`、`agent()`、`ask<T>()`、`world.run()`（命令名须为编译期字面量，如 `"python3"`、`"pnpm"`、`"npx"`、`"git"`）、`files.*`；
   - `report(item, artifactId?)` 为同步调用（不加 `await`）；`await artifact.file(id, path, { title, description, primary })` 采用三参形式，单次运行至多一个 `primary: true`；
   - 人工拍板一律走原生 **`Escalation`**，不使用 `hole()` 替代审批。

### 2.1 工作流参数契约（7 个参数，缺一不可）

工作流标识 `ui-design-system` 的 frontmatter **只接受**下列 7 个结构化参数；任何"口头补充""环境变量""临时改代码"式的隐式入参一律视为非法输入，Phase Preflight 必须拒绝并回报 `blocked`。

| 参数 | 类型 | 取值 / 默认 | 语义与校验 |
| --- | --- | --- | --- |
| `mode` | 枚举 | `bootstrap` \| `iterate`（默认 `bootstrap`） | 运行模式。`iterate` 必须额外提供 `baselineRef`，否则 Phase Preflight 拒绝启动 |
| `tier` | 枚举 | `mvb` \| `standard` \| `scale`（默认 `standard`） | 分级切片。**只裁剪检查范围，不裁剪门禁集合**（见 §三 规则 2） |
| `requestPath` | 字符串（相对目标项目根） | **两种模式均必填** | 本次输入说明的路径，必须落在目标项目内且**真实存在**。`bootstrap` = 产品定位、替代参照与接触面清单说明；`iterate` = 组件缺口短说明或例外转正记录 |
| `targetDir` | 字符串（相对工作区根） | 必填 | 目标项目根目录（其中含 `ASSETS.md`）。所有产物写入与看板登记都指向它 |
| `components` | 字符串（逗号分隔） | 默认 `""` | 本次纳入范围的组件名（如 `UiButton,UiAlert`）；留空表示按 `tier` 取全量范围。元素须匹配 `^Ui[A-Z][A-Za-z0-9]*$` |
| `skillRoot` | 字符串（相对工作区根） | 默认 `.agents/skills/ui-design-system` | **skill 资产根**：公共铁律、`references/personas/*.md`、`schemas/`、`scripts/` 与 `tools/workflow-kit/` 的加载位置。**与目标项目内的资产根无关**，不得含 `..` |
| `baselineRef` | 字符串（Git ref 或快照目录） | 默认 `HEAD`；`iterate` 必填 | Gate 2-Diff 的比对基线。Git ref 必须可被 `git rev-parse` 解析；快照目录相对目标项目根，须包含 `ui-system/spec/02-component-spec.json` 与 `tokens/`。两者均不可解析即 Gate 2-Diff 失败 |

**路径解析（唯一口径，全篇零歧义）**：

```text
skillRoot      = .agents/skills/ui-design-system   # skill 资产根（references/ schemas/ scripts/ tools/ 所在）
specDir        = <targetDir>/ui-system/spec          # 规范目录
componentsDir  = <targetDir>/ui-system/components    # 组件库目录
showcaseDir    = <specDir>/showcase                 # 样式样板页
reviewNotesDir = <specDir>/review-notes             # 审查短说明与样板确认记录
```

- `skillRoot` 决定**从哪里加载工具与角色**（`<skillRoot>/references/agents-md.md`、`<skillRoot>/references/personas/`、`<skillRoot>/references/blueprint/`、`<skillRoot>/schemas/`、`<skillRoot>/scripts/`、`<skillRoot>/tools/workflow-kit/`）；它**不参与**产物路径计算。
- 目标项目内的资产根是**固定字面量 `ui-system/`**，不随任何参数改写：看板登记的路径恒为相对目标项目根的 `ui-system/spec/` 与 `ui-system/components/`。
- `world.run` 执行 `${skillRoot}/scripts/asset_board.py`，该脚本是 skill 自包含副本，不依赖 monorepo 根 `tools/asset_board.py`，命令形态见 §6.2。


### 2.2 可见 Skill 源包与安装

资源仓必须是可见源包，不是 ZCode 运行工作区：

```text
agentic-ui-system/
├── skills/ui-design-system/
│   ├── SKILL.md
│   ├── references/
│   │   ├── agents-md.md
│   │   ├── personas/*.md
│   │   └── blueprint/                 # 安装时由顶层 blueprint/ 合并
│   ├── schemas/
│   ├── scripts/
│   └── tools/workflow-kit/
├── workflows/ui-design-system.dwf.ts  # 可见生成物
└── blueprint/                         # 方法论唯一权威源
```

在 `agentic-ui-system/` 模块根目录安装到真实项目：

```bash
python3 -S -B skills/ui-design-system/scripts/install.py \
  --target /absolute/path/to/project \
  --ignore-zcode
```

安装器复制 skill、合并顶层蓝图到 `references/blueprint/`，并调用包内 `build.py --output <target>/.zcode/workflows/ui-design-system.dwf.ts`。`--force` 用于更新；安装器不覆盖目标项目根 `AGENTS.md`。

---

## 三、 双模式 × U1–U4 端到端编排拓扑

```mermaid
flowchart TB
    PRE["Phase Preflight: 解析 7 个参数 / 资产看板、规范目录与组件缺口说明"] --> SPLIT{"mode?"}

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
    P5 -->|"失败定向返工 (首次+3, 同根因连续两轮熔断)"| P4
    P5 --> P6["Phase 6 (U4 独立验真): 双阶段无题解盲审 → confirmer 复现 → 定向修复 (首次+2, 同根因连续两轮熔断) → blind-design-reviewer 新实例终审"]
    P6 --> P7["Phase 7 (U4 治理发布): 非原作者盲测校验、六态冻结/退役结算、Exception 处理并登记 ASSETS.md<br/>(Gate 4 & Gate 5)"]
```

### 关键编排规则

1. **有界循环、单变量修订与同根因熔断**（对齐父仓 [L4 返工路由](../../blueprint/l4-mechanisms/L4-rework-routing.md)；返工上限 = 首次尝试之外的额外返工次数）：
   - Phase 5（构建/净度/单测/灌测/A11y 失败）定向返工上限为 **首次 + 3 次**（最多 4 次尝试：首轮 1 次 + 返工 3 次）；
   - Phase 6（独立盲审阻塞 Finding）修订上限为 **首次 + 2 次**（最多 3 次尝试：首轮 1 次 + 返工 2 次）；
   - **同根因熔断**：同一根因**连续两轮**未消除，立即停止该循环，跳过后续返工轮次，保留现场证据与失败报告返回 `exhausted`（Phase 5）/ `blocked`（Phase 6），交由人工介入；
   - **单变量对照修订**：返工必须锁死已通过基准、只针对门禁或盲审定位的单一根因做最小改动，禁止在返工轮次夹带重构、换 API 或扩范围。
   - **Phase 5 返工顺序**：先由 `component-builder` 修复实现、目录与注册表问题，再由 `test-builder` 修正测试文件、测试夹具与测试工程配置（`vitest.config.ts`、`playwright.config.ts`、测试依赖/脚本）；实现侧阻塞未解除时，测试角色不得绕过公开入口或越权修改实现。
2. **按 `tier` 自动裁剪范围**（裁剪的是**范围**，不是**门禁集合**）：
   - `mvb`：仅生成 6 个核心组件（对应 U1 生死节点 ⑥），跳过 `S-2~S-4` 多品牌矩阵，快速跑通首轮闭环；**Gate 0 ~ Gate 5 一个不少**，只把 Gate 2 / Gate 3 的检查对象缩到这 6 个组件与已声明主题；
     - **主题校验范围**：所有涉及主题的校验（Gate 1 的 WCAG 矩阵、Gate 3 的双主题灌测）**只覆盖 `00-design-constitution.json` 的 `themes[]` 中实际声明的主题**；未在 `themes[]` 中声明的主题既不校验，**也不得在任何交付说明中宣称"已通过"**；
   - `standard`：生成完整首批 MVP 组件集 + Light/Dark 双主题 + 三料破坏性灌测；
   - `scale`：激活多品牌耦合光谱（`S-1~S-4`）、全套四维 Token 与 L4 表面布局壳。
   > **三套口径必须分清**（全篇统一）：**生死节点 = 6 项交付里程碑**（U1 契约、状态词典、Tokens、样板确认、灌测、发布）；**生存基线槽位 = 15 个**（动作与输入 5 + 信息与容器 4 + 浮层与确认 3 + 反馈与五态 3，见 [03 规范](03-U3Vue3组件架构与表面体验规范.md)）；**`mvb` 核心组件 = 6 个**，是 15 槽位中的子集。`standard` 填 12–15 槽位，`scale` 填满 15 槽位并追加 L4 表面壳。
3. **按组件并行与写范围隔离**：
   - Phase 4 中多个相互独立的组件可并发派发 `component-builder`（严格限定只写各自目录 `src/components/<Name>/`）；公共导出（`src/index.ts` 和组件库目录里的用法说明）在并行批次完成后串行收口。
4. **实现、测试与盲审三权分立**：
   - `component-builder` 只写组件源码与 Showcase 示例；
   - `test-builder` 在独立上下文依据 `02-component-spec.json` 编写 Vitest、五态反黑产断言、破坏性灌测与 Playwright `axe-core` 用例；**Phase 4 只写测试，不运行测试、不修改公共导出、不生成证据报告**，统一执行与证据落盘属于 Phase 5；
   - `blind-design-reviewer` 第一阶段严禁读取作者说明与源码，只看渲染截图与交互预览给出无题解首感判断，第二阶段再对照宪法核验反例；**终审由该角色的全新实例（实例标签如 `盲审终验·fresh`）执行**，其上下文不得包含前一轮盲审记录。
5. **`iterate` 双车道分流（快车道 vs 完整车道）**：
   - **轻量快车道（`patch` / 简单 `minor` 变体扩展）**：跳过 U1 宪法与全库扫描，无人工 `Escalation`，仅对变更组件执行 Gate 2-Diff + Gate 3（含 `registry.json`/`ui-index.md` `--check` 零漂移、三料灌测与 `axe-core`）+ 局部盲审，分钟级合入，防止流程过重逼出业务侧野生分叉；
     - **快车道必跑的 Gate**：Gate 2-Diff + Gate 3 + **Gate 5**。Gate 5 不可豁免——看板两行必须始终指向真实存在且非空的两个资产目录，审查短说明点名的证据文件必须真实存在，否则下游读不到产出；
     - **快车道不跑的 Gate 与替代验收**：Gate 0 / Gate 1 不重跑（沿用首次冻结版本的既有证据，结论随审查短说明引用）；**Gate 4 由替代验收承担**——① 局部盲审通过（含无题解第一阶段记录）；② `exceptions.md` / `retired-ledger.md` 自检（超期例外已转正或归档、已归档组件留有墓碑、废弃组件已从 `ui_search` / `ui-index.md` 隐身）；③ `registry.json` / `ui-index.md` 的 `--check` 零漂移。三项结论写入规范目录的审查短说明，作为 Gate 4 的等价证据；
     - **禁止书写**：快车道**不得声称“Gate 0 ~ Gate 5 全绿”**，`done_when`、审查短说明与对下游的交付说明必须如实列出实际跑过的 Gate 子集（Gate 2-Diff / Gate 3 / Gate 5）与被替代的 Gate 4 验收方式。
   - **完整车道（新增复杂 L3/L4 组件、Token 语义变更或 `R3 major`）**：跑全量双阶段盲审、`adoption-verifier` 消费盲测、Gate 2-Diff + Gate 3 + Gate 4 + Gate 5 及必要的人工 `Escalation`。

### 3.1 阶段注册表（Phase Registry）

阶段注册表是编排的唯一权威清单：**阶段号、主责角色、门禁归属与写范围**四者一一对应，新增或删除阶段必须同步本表、§三 拓扑图与 §5.1 归属表。

| 阶段 | 名称 | 适用模式 | 主责角色 | 主要输入 | 产出与写范围 | 门禁 | 返工上限 | 人工 `Escalation` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **Preflight** | 参数解析与基线盘点 | `bootstrap` / `iterate` | 工作流本体（无子 Agent） | §2.1 的 7 个参数 | **只读**：`<skillRoot>/references/personas/*.md`、`<skillRoot>/scripts/`、目标项目 `ASSETS.md` 与 `requestPath` 输入说明、既有资产目录 | — | — | 参数缺失/非法即回报 `blocked` |
| **Phase 0** | U1 设计宪法与不做清单 | `bootstrap` | `design-constitution-strategist` | 产品定位、替代参照、接触面清单、`tier` | `00-design-constitution.json` | **Gate 0** | 未单列（失败即 `blocked`） | **必须**：双竞争方案拍板 |
| **Phase 1** | U2 状态词典与多维 Tokens | `bootstrap`；`iterate` 涉 Tokens 微调时 | `token-architect` | 宪法、一核三投射投射项 | `01-verbal-glossary.json`、`tokens/*.tokens.json`、`dist/tokens/*` | **Gate 1** | 未单列（失败即 `blocked`） | — |
| **Phase 2** | U2 验真：Style Showcase | `bootstrap` | `ui-system-architect` | 编译通过的 Tokens | `ui-system/spec/showcase/`（样板页）、`ui-system/spec/review-notes/<date>-showcase/`（截图与确认记录） | 人工确认 | 未单列（失败即 `blocked`） | **必须**：视觉样板确认 |
| **Phase 3** | U3 组件契约 | `bootstrap` / `iterate` | `ui-system-architect` | 真实核心页反推结果 | `02-component-spec.json` | **Gate 2** | 未单列（失败即 `blocked`） | — |
| **Phase 4** | U3 实现 ∥ 独立测试 | `bootstrap` / `iterate` | `component-builder` ∥ `test-builder` | 组件契约 | 组件源码（`src/components/<Name>/`）、测试（`*.test.ts`）、Playwright 用例、配方与总入口；**测试角色只写测试，运行与证据生成统一在 Phase 5** | — | 未单列（失败即 `blocked`） | — |
| **Phase 5** | U3 硬门禁 | `bootstrap` / `iterate` | 工作流本体（`world.run`）+ 返工由 Phase 4 承接 | 实现产物 | 灌测截图（`reports/visual/`）、`axe-core` 报告（`reports/axe/`） | **Gate 3** | **首次 + 3 次**（同根因连续两轮熔断） | — |
| **Phase 6** | U4 独立验真（双阶段盲审） | `bootstrap` / `iterate`（局部盲审） | `blind-design-reviewer`（终审用新实例）+ `confirmer` | 渲染截图与交互预览 | `ui-system/spec/review-notes/<date>-<topic>.md`、结构化审查报告 | — | **首次 + 2 次**（同根因连续两轮熔断） | — |
| **Phase 7** | U4 治理发布与看板登记 | `bootstrap` / `iterate` | `ui-librarian` + `adoption-verifier` + 工作流本体 | 盲审结论、例外与引用快照 | `exceptions.md`、`retired-ledger.md`、目标项目根 `ASSETS.md` 两行 | **Gate 4 + Gate 5** | 未单列（失败即 `blocked`） | — |
| **Phase I0** | `iterate` 增量解析与兼容性定级 | `iterate` | `ui-system-architect` | `requestPath`、`baselineRef` | 兼容性定级结论（写入规范目录审查短说明） | **Gate 2-Diff** | 未单列（失败即 `blocked`） | **必须**：`R3 major` 破坏性升版批准 |

> **返工上限口径**：只有 **Phase 5（首次 + 3）** 与 **Phase 6（首次 + 2）** 设了显式返工上限；其余阶段失败一律停止推进并回报 `blocked`，由人工判断是回退上游阶段还是调整输入。

### 3.2 `return` / `report` / `artifact` 交付约定

工作流的机器可读结论**只有最终 `return` 一处**；`report` 负责过程播报，`artifact` 负责产物挂载，三者不得互相顶替。

**1) 最终 `return` 的唯一合法形状**：

```ts
return {
  status: "completed" | "exhausted" | "blocked",
  mode: "bootstrap" | "iterate",
  tier: "mvb" | "standard" | "scale",
  gates_executed: string[],                 // 实际跑过的门禁，如 ["0","1","2","3","5"]
  gates_not_run: string[],                  // 未跑且未被替代验收的门禁
  gates_replaced: { gate: string; replaced_by: string; evidence: string }[],
  evidence_level: "L-Complete" | "E-Complete",
  release_scope: "internal",                   // 发布范围；当前只允许内部发布，不与证据等级混用
  assets: { asset: "ui-spec" | "component-library"; path: string; registered: boolean }[],
  review_notes: string[],                   // 相对规范目录的审查短说明路径
  rework: {
    phase: string;                          // 如 "P5" / "P6"
    attempts: number;                       // 含首次尝试
    limit: number;                          // 允许的最大尝试次数（Phase 5 = 4，Phase 6 = 3）
    root_cause: string | null;              // 熔断时的根因描述
    circuit_broken: boolean                 // 同根因连续两轮未消除即 true
  }[],
  blockers: string[]                        // status 为 exhausted / blocked 时不得为空
};
```

- `status` 三值互斥：`completed`（全部门禁与看板登记完成）、`exhausted`（返工上限或熔断触发）、`blocked`（缺输入、需人工批准或门禁不可执行）。
- `gates_executed` 必须**如实**列出实际跑过的门禁；`iterate` 快车道**不得**写成 `["0","1","2","3","4","5"]` 或声称"Gate 0 ~ Gate 5 全绿"。
- `evidence_level` 依据 §5.2 的门禁↔证据等级映射**推导**得出，不得手工标注高于实际证据的等级。
- `release_scope` 与 `evidence_level` 分离：当前固定为 `internal`，表示内部发布范围；不得用 `Internal E-Complete` 等第三枚举污染证据等级字段。
- `assets` 固定两条；`registered` 为 `false` 时 `status` 不得为 `completed`（Gate 5 是发布前置）。
- `rework` 只记录**实际发生过返工**的阶段；`limit` 与 §三 规则 1 保持一致（Phase 5 = 4 次尝试，Phase 6 = 3 次尝试）。

**2) `report(item, artifactId?)`**：

- 每个阶段结束调用**一次**，同步调用（不加 `await`）；`item` 描述该阶段结论（阶段号、门禁结果、关键发现、下一阶段入口）。
- `artifactId` 可选，指向本阶段已通过 `artifact.file()` 挂载的条目 id；未挂载产物时传 `undefined`。
- 同一阶段内**禁止重复 report 同一 item**；禁止用 `report` 代替 `return` 输出机器可读结论。

**3) `await artifact.file(id, path, { title, description, primary })`**：

- 三参形式，`id` 全局唯一（建议 `ui-<phase>-<slug>`，如 `ui-p2-showcase`、`ui-p5-visual-report`、`ui-p7-assets-board`）；`path` 为**相对目标项目根**的真实文件或目录。
- **单次运行至多一个 `primary: true`**（默认指向组件库入口 `ui-system/components/` 或 Phase 2 的 Showcase 截图目录）。
- 挂载的路径必须**真实存在**——Gate 5 会复核审查短说明点名的证据文件是否真实存在，挂了不存在的路径即视为发布不一致。


---

## 四、 专职子智能体矩阵（`references/personas/` · 共 9 类角色）

本角色矩阵遵循父仓 [L4 Agent Team](../../blueprint/l4-mechanisms/L4-agent-team.md) 的 **`Role Persona + Mounted Skills + Deterministic Gates`** 三层守门契约与 `Assignment` 派发结构，以及 [L4 交叉审查](../../blueprint/l4-mechanisms/L4-cross-review.md) 的独立只读审查拓扑：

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

所有确定性门禁通过 `world.run` 执行，退出码非零即硬拦截，绝不采信子 Agent 口头自述。**结构层**由 `schemas/` 的 Draft 2020-12 Schema 判定（`00-design-constitution` / `01-verbal-glossary` / `02-component-spec` / `component-meta` / `review-report`），**语义层**由下表的确定性规则判定；两者缺一即视为该门禁未通过。

| 门禁 | 执行命令 | 校验对象 | 核心确定性拦截条件 |
| --- | --- | --- | --- |
| **Gate 0**<br>*(U1 宪法尺)* | `${skillRoot}/scripts/validate_ui_gates.py --gate 0` | `00-design-constitution.json` | Schema 合法；`positioning.alternatives`、`stance.conflict_yield_rule`、`core_mechanism`（一核三投射三项齐全）、`surfaces` 非空；`negative_rules ≥ 3` 且命中空泛词黑名单直接报错 |
| **Gate 1**<br>*(U2 Tokens 与对比度尺)* | `${skillRoot}/scripts/validate_ui_gates.py --gate 1` + `${skillRoot}/scripts/token_compiler.py` | `01-verbal-glossary.json` + `tokens/*.tokens.json` | W3C DTCG 结构与 `{ref}` 无环校验；Semantic 层禁裸写未登记色值；**WCAG 2.1 数学对比度**（正文/按钮/五类状态含 `unknown` ≥ 4.5:1，边框/焦点/图标 ≥ 3.0:1，**覆盖 `00-design-constitution.json` 的 `themes[]` 实际声明主题与已声明品牌组合**；未声明的主题不校验也不得宣称通过）；确定性编译 `dist/tokens/*` |
| **Gate 2**<br>*(U3 契约与 Diff 尺)* | `${skillRoot}/scripts/validate_ui_gates.py --gate 2` / `--gate 2-diff` | 组件说明与 Token 源文件 | 每个组件含 Props/Events/Slots/ARIA/完整状态矩阵（含 `unknown` 与 `rejection` 或明确 `not_applicable` 理由）、四角色声量说明，且遵守 **Props 预算软上限**（L1 ≤ 8 / L3 ≤ 12，超限输出 **warning** 并要求该组件 `@rules` JSDoc 写明理由与拆分计划，**不因此判失败**；缺 `@rules` 说明才判硬违规）与全库统一命名词表（`variant`/`size`/`v-model:open`/`intensity` 等）；`iterate` 模式执行 `--gate 2-diff`，对照组件库目录和 Token 的当前内容判断改动是修补、增补还是破坏性调整 |
| **Gate 3**<br>*(U3 净度、灌测与 A11y 尺)* | `pnpm test:e2e` + `${skillRoot}/scripts/validate_ui_gates.py --gate 3` + `pnpm` | `src/components/**` + 运行态预览 | ① 扁平两层目录结构校验 + `vue-component-meta` 零漂移生成 `registry.json` 与 `ui-index.md`（校验每组件均含 `@useWhen`/`@avoidWhen`/`@rules` 与 Do/Don't 样例）；② 静态扫描禁裸 `#hex`/`rgb()`/`hsl()`、禁 Primitive 直用、禁 Tailwind 任意值逃逸、禁 `!important`、禁 `:deep()` 穿透与皮肤类内联 `style`、禁 `fetch`/`axios`/业务 Store；③ `pnpm typecheck` & `pnpm test:unit` 全绿；④ Playwright 驱动**三料破坏性灌测**（超长多条件 / 极短无图 / `320px` 窄屏 + 已声明主题），断言零横向溢出、零 Console/Page Error，且 **`axe-core` 零 `critical` / `serious` 违规**，落盘截图至 `reports/visual/` |
| **Gate 4**<br>*(U4 状态机、检索与退役尺)* | `${skillRoot}/scripts/validate_ui_gates.py --gate 4` | 组件库目录 `ui-system/components/` 内的 `exceptions.md`、`registry.json`、`retired-ledger.md`，与规范目录 `ui-system/spec/review-notes/` 内的审查/盲测记录 | 未批准草稿未混入可消费导出；`deprecated` 组件已从默认 `ui_search`/`ui-index.md` 隐身；超期例外已转正或归档、**滚动 30 天内同场景复现 ≥ 2 次**的例外已触发转正；已归档组件在 `retired-ledger.md` 留有墓碑；盲审含"第一阶段无题解记录"，阻塞项经 `confirmer` 清零且消费盲测通过 |
| **Gate 5**<br>*(U4 发布一致尺)* | `${skillRoot}/scripts/validate_ui_gates.py --gate 5` | 目标项目根目录 `ASSETS.md` 与两个资产目录 | `ui-spec` 与 `component-library` 两行已登记，目录存在且非空；`registry.json`、`ui-index.md` 及审查短说明点名的证据文件真实存在。不校验看板的 JSON 结构。**本 Gate 在所有车道（含 `iterate` 轻量快车道）均不可豁免** |

### 5.1 规则 → 门禁 / 命令 / 责任方归属表

蓝图里写下的每条可判定规则都必须在下表有归属：**要么**有确定性的门禁/命令承载，**要么**明确标注为后续阶段并**从本轮 `done_when` 中移除**。禁止出现"规范里写了、但没有任何验收载体、却默认已覆盖"的情况。

| 规则 | 来源 | 责任方 (owner) | 确定性验收载体（Gate / 命令） | 本轮状态 |
| --- | --- | --- | --- | --- |
| 宪法结构与空话词拦截 | [U1](01-U1设计宪法与概念转化规范.md) | `design-constitution-strategist` | **Gate 0**：`${skillRoot}/scripts/validate_ui_gates.py --gate 0` | **本轮覆盖** |
| WCAG 对比度与 Token 编译 | [U2](02-U2视觉语言与多维Tokens规范.md) | `token-architect` | **Gate 1**：`${skillRoot}/scripts/validate_ui_gates.py --gate 1` + `${skillRoot}/scripts/token_compiler.py`（含 `--check` 零漂移） | **本轮覆盖** |
| 组件全状态矩阵、命名词表、Props 预算软上限 | [U3](03-U3Vue3组件架构与表面体验规范.md) | `ui-system-architect` | **Gate 2**：`${skillRoot}/scripts/validate_ui_gates.py --gate 2` | **本轮覆盖** |
| 样式净度、扁平目录、单测、灌测、`axe-core` | [U3](03-U3Vue3组件架构与表面体验规范.md) | `component-builder` + `test-builder` | **Gate 3**：`${skillRoot}/scripts/validate_ui_gates.py --gate 3` + `pnpm typecheck/test:unit` + Playwright | **本轮覆盖** |
| 组件内 `cn()` 三段式拼接顺序（`clsx` + `tailwind-merge`） | [U3](03-U3Vue3组件架构与表面体验规范.md) | `component-builder` | **Gate 3 ②** 静态扫描新增"类名合并须经 `cn()` 且 `protectedStates` 段位于最后"检查 | **后续阶段 M2**（静态扫描器未实现前不得声称已覆盖） |
| 例外状态机、检索隐身、退役墓碑 | [U4](04-U4治理演化与资产台账规范.md) | `ui-librarian` | **Gate 4**：`${skillRoot}/scripts/validate_ui_gates.py --gate 4` | **本轮覆盖**；`iterate` 快车道由 [§三 规则 5](05-ZCode动态工作流与门禁规范.md) 的替代验收承担 |
| 看板两行登记与目录存在 | [§六](05-ZCode动态工作流与门禁规范.md) | 工作流收尾脚本 | **Gate 5** + `${skillRoot}/scripts/asset_board.py register` | **本轮覆盖**（所有车道） |
| **默认色板清空**（`--color-*: initial;`）与"禁 `bg-blue-500` 默认色板类" | [U2 §五](02-U2视觉语言与多维Tokens规范.md) | `token-architect` | 编译侧：`${skillRoot}/scripts/token_compiler.py` 在 `standard`/`scale` 期确定性输出 `--color-*: initial;`（**Gate 1 覆盖**）；消费侧禁止默认色板类的静态拦截 | **编译侧本轮覆盖；消费侧拦截属后续阶段 M2/M3**，本轮 `done_when` 不计 |
| **依赖边界**（底层 Headless 原语仅限组件库内部，禁 `no-restricted-imports` 越界） | [U3](03-U3Vue3组件架构与表面体验规范.md) | `component-builder` + 消费仓代码所有者 | ESLint `no-restricted-imports` 配置（组件库内）+ 消费仓 CI | **后续阶段 M2/M3**（本轮无确定性门禁），本轮 `done_when` 不计 |
| **`@ui-staging` 临时件的 AST 普查监控** | [U4 §八](04-U4治理演化与资产台账规范.md) | `ui-librarian` | `python3 "${skillRoot}/scripts/scan_ui_usage.py"` 输出 `reports/usage-snapshot.json`，须单列 staging 分区 | **后续阶段 M1**（脚本未实现前不得声称已覆盖） |
| **消费仓棘轮门禁**（Diff-only：只卡本次新增/修改的 `.vue`） | [U4 §八](04-U4治理演化与资产台账规范.md) | 消费仓代码所有者 | 消费仓 CI/Hook：`git diff --name-only` 增量执行净度与依赖边界检查 | **后续阶段 M3**（属消费仓 CI 责任，不在本工作流门禁内），本轮 `done_when` 不计 |
| **关闭外部通用组件注册表 / MCP**（消费开发 Agent 侧只暴露 `ui_search` / `ui_get`） | [U4 §六](04-U4治理演化与资产台账规范.md) | 消费仓 Agent 配置所有者 | 消费仓 `AGENTS.md` 0 阶指针 + 工具注册清单核对 | **后续阶段 M3**（属消费仓运行时配置，无确定性门禁），本轮 `done_when` 不计 |
| AST 僵尸组件三层统计与安全退役流 | [U4 §七](04-U4治理演化与资产台账规范.md) | `ui-librarian` | `${skillRoot}/scripts/scan_ui_usage.py`（M1）+ 退役流人工确认 | **后续阶段 M1/M2** |

> **书写纪律**：审查短说明与交付说明中，标注"后续阶段"的规则只能写成"**已明确归属、待 Mx 实现**"，**不得**写成"已通过"或"已覆盖"。本轮 `done_when` 只承认上表标注"**本轮覆盖**"的条目。

### 5.2 门禁 ↔ 证据等级映射（`done_when` 的唯一推导依据）

证据等级不是主观评价，而是由**跑过哪些门禁**确定性推导出来的。推导规则如下表，`return` 与审查短说明中的 `evidence_level` 只能按此推导，禁止手工拔高：

| 证据等级 | 门禁集合（全部必须通过） | 附加客观证据 | 严禁越权宣称的结论 |
| --- | --- | --- | --- |
| **`L-Complete`**（逻辑与工程闭合） | **Gate 0 ~ Gate 3 全部通过**（`iterate` 车道以 **Gate 2-Diff** 替代 Gate 2 的全量比对），且 Gate 5 看板登记通过 | 静态扫描零违规、`typecheck` 与 `test:unit` 全绿、`registry.json`/`ui-index.md` 的 `--check` 零漂移 | 不得宣称"真实浏览器排版无溢出""陌生用户一看就懂""已通过无障碍验证"（无灌测与 `axe-core` 证据时） |
| **`E-Complete`**（实证与经验闭合） | `L-Complete` 的**全部**门禁，**另加 Gate 4**（盲审留痕、阻塞项清零、消费盲测通过） | Playwright 三料破坏性灌测截图、`axe-core` 零 `critical`/`serious` 报告、双阶段独立盲审记录、非原作者消费盲测记录 | 未经过真实终端用户线上数据验证时，只能标注"内部实证闭合（Internal E-Complete）"，不得冒充商业转化证明 |
| **不签发** | 任一门禁未跑、未通过或被熔断终止 | — | 只能回报 `exhausted` / `blocked` 并如实列出缺失门禁，禁止填写任何完成度等级 |

> **快车道口径**：`iterate` 轻量快车道**不得**签发 `E-Complete`（未跑 Gate 4 的等价替代验收），最多在 `L-Complete` 前提下如实标注"Gate 0/1 沿用既有证据、Gate 4 由替代验收承担"。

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
| `dist/tokens/tokens.css` | 运行时多维 CSS Variables | `${skillRoot}/scripts/token_compiler.py`（禁手改） |
| `dist/tokens/tailwind-theme.css` | Tailwind 主题映射 | `${skillRoot}/scripts/token_compiler.py`（禁手改） |
| `dist/tokens/tokens.ts` | TS 常量与联合类型 | `${skillRoot}/scripts/token_compiler.py`（禁手改） |
| `showcase/` | **Style Showcase 样板页目录**（Phase 2 渲染：去色灰度、遮标 DBA、双主题与密度切换） | `ui-system-architect` |
| `review-notes/<date>-showcase/` | **Style Showcase 的截图与人工确认回执目录**（`<date>` 形如 `2026-01-31`；内含去色/遮标/双主题截图与确认结论） | `ui-system-architect`（经 `Escalation` 确认后落盘） |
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
| `reports/usage-snapshot.json` | AST 僵尸普查快照（M1 脚本产出） | `${skillRoot}/scripts/scan_ui_usage.py` |

> **单一副本铁律**：Token **源文件与编译产物只存在于规范目录** `ui-system/spec/`，组件库目录**不得**保留第二份 `tokens/` 或 `dist/tokens/`；组件库构建与预览从规范目录引入编译产物（相对路径引用或 workspace 依赖），任何拷贝件同样受 `--check` 零漂移约束。
> **相对路径基准**：本表所有路径均**相对所属资产目录根**；资产目录根在看板上的登记路径是 `ui-system/spec/` 与 `ui-system/components/`。

### 6.2 看板登记的完整调用形态

收尾由脚本调用 skill 自包含工具 `${skillRoot}/scripts/asset_board.py register`，**两个资产目录各调用一次**（同一 `asset` 或同一路径再次登记时更新原行，不追加重复行）。该脚本随 skill 安装到 `<target>/.agents/skills/ui-design-system/scripts/asset_board.py`，工作流通过 `${skillRoot}` 定位，**不得**依赖资源仓或 monorepo 根 `tools/asset_board.py`，也不得写成 `../tools/asset_board.py`。完整命令形态如下，工作流用 `world.run` 执行，禁止手改 `ASSETS.md`：

```bash
python3 "${skillRoot}/scripts/asset_board.py" register \
  --project-root <目标项目根（其中含 ASSETS.md）> \
  --asset ui-spec \
  --summary "Design constitution, visual language, and tokens" \
  --path ui-system/spec/

python3 "${skillRoot}/scripts/asset_board.py" register \
  --project-root <目标项目根（其中含 ASSETS.md）> \
  --asset component-library \
  --summary "Vue 3 components and usage" \
  --path ui-system/components/
```

- 两次调用**退出码都必须为 0**，任一非 0 即视为登记失败，工作流不得宣告完成（`done_when` 第 ⑤ 条）。
- `--path` 必须是目标项目内的相对目录，不写绝对路径、不写 `..`；工具会规范化尾部 `/`。
- 登记后由 **Gate 5** 复核"两行已登记 + 目录存在且非空 + 审查短说明点名的证据文件真实存在"。

### 6.3 下游如何回流（`return_to_ui_iterate` 与 DCR）

下游（子系统设计或执行层单 Issue）触发回流时统一接入 `iterate` 双车道闭环，不另建 Manifest 或请求 JSON：
- **组件缺口或例外转正（`return_to_ui_iterate`）**：在组件库目录写一份缺口短说明（写清缺什么、用在哪个接触面 `surface`、必须守住的状态和约束）或登记 `exceptions.md`，将 `requestPath` 指向该文件启动 `iterate`；
- **上游 UI 规格冲突（DCR）**：执行层按父仓 [L4 返工路由](../../blueprint/l4-mechanisms/L4-rework-routing.md#4-跨工作流回退设计变更请求dcr) 在规范或组件库目录写入 `dcr/DCR-<plan_key>-<seq>.md` 并将受影响 Issue 标 `blocked::design`；以该 DCR 文件作为 `requestPath` 运行 `iterate`（若涉 `R3 major / Class C` 须经原生 `Escalation` 人工批准），修订并重登 `ASSETS.md` 后由 `agentic-delivery-planner` 按 `plan_key` 幂等刷新 Issue 锚点。

---

## 七、 分阶段落地路线图（M0 → M3）

| 里程碑 | 交付目标 | 验收标准 |
| --- | --- | --- |
| **M0：U1–U4 契约与可见 Skill 底座** | 已完成：`skills/ui-design-system/references/agents-md.md`（公共铁律）、`skills/ui-design-system/schemas/`（5 份契约 Schema）、`scripts/install.py`（安装与蓝图合并）、§6.1 唯一路径表与 §2.1 参数契约 | 看板上的两行能指向可阅读的目录；§6.1 唯一路径表与实际目录结构一致；5 份 Schema 均可被 Draft 2020-12 校验器加载；安装到临时目标项目后生成可见工作流对应的 `.zcode/workflows/ui-design-system.dwf.ts` |
| **M1：编译器、普查脚本与 Gate 0–5 确定性门禁** | 实现 `scripts/token_compiler.py`（四维正交编译）、`scripts/validate_ui_gates.py`（Gate 0 ~ Gate 5）、`scripts/scan_ui_usage.py`（AST 僵尸组件普查输出 `reports/usage-snapshot.json`，含 staging 分区）及 0/1 阶极简检索工具（`ui_search` / `ui_get`）与单元测试 | `python3 -S -B skills/ui-design-system/scripts/test_ui_gates.py -v` 全绿，能准确拦截低对比度、空话宪法、裸 hex、缺失未知态、Breaking Props 与未隐身的废弃组件；`${skillRoot}/scripts/scan_ui_usage.py` 可输出含 `@ui-staging` 分区的快照 |
| **M2：Vue 3 灌测沙盒与 ZCode 工作流** | 搭建最小 Vue 3 + Vite + Tailwind + Headless 原语 + `vue-component-meta` + Vitest + Playwright（含三料灌测与 `axe-core`）工程骨架；编写 **9 个** `references/personas/*.md`（含 `ui-librarian.md`，终审复用 `blind-design-reviewer` 新实例，不新增角色文件）与 `skills/ui-design-system/tools/workflow-kit` 构建 `workflows/ui-design-system.dwf.ts`；实现 `cn()`（`clsx` + `tailwind-merge`）唯一实现与三段式拼接静态扫描、组件库内 `no-restricted-imports` 依赖边界配置 | `build.py --check` 零漂移；`registry.json`/`ui-index.md` 自动生成；门禁脚本可端到端驱动真实 Vue 3 组件灌测与无障碍校验；Gate 3 ② 能拦截"未走 `cn()` 或 `protectedStates` 段不在最后"的写法 |
| **M3：双模式 × 分级实战验收** | 在 ZCode 平台真实运行一次 `bootstrap (standard)`（经双方案拍板、Style Showcase 去色/遮标确认）与一次 `iterate`（消费例外转正新增 1 个组件，并模拟 1 次 `R3 major` 破坏性变更触发 `Escalation`）；落地消费仓侧棘轮门禁 CI、默认色板类消费侧拦截与"只暴露 `ui_search`/`ui_get`"的 Agent 工具配置 | 两轮真实运行都更新了资产看板的两行，目录里有三料灌测截图、双阶段盲审记录、非原作者盲测通过与零严重违规 A11y 报告；快车道运行记录中如实标注"Gate 2-Diff / Gate 3 / Gate 5 已跑、Gate 4 由替代验收承担、Gate 0/1 沿用既有证据" |
