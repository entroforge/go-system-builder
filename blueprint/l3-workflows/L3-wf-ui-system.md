# L3 Workflow：视觉语言与组件库建设（`agentic-ui-system`）

本蓝图定义设计层视觉与组件基线工作流——**`agentic-ui-system`**（ZCode 工作流标识 `ui-design-system`）的核心设计理念、双模式与三阶裁剪架构、阶段编排、角色与确定性门禁体系及交付预期。详细 U1–U4 方法论、Schema 与门禁归属参见 [agentic-ui-system 蓝图索引](../../agentic-ui-system/blueprint/README.md)。

## 1. 定位与设计理念

### 1.1 解决什么问题

如果直接在各业务子系统中边写页面边拼界面样式，很快就会出现同一系统内色阶混乱、交互反馈不一致、组件反复造轮子、长文本与极端状态下页面崩盘等问题。UI 设计系统拥有与业务领域设计截然不同的专业范式（设计宪法与概念机制、明暗对比度、四维语义 Tokens、组件全状态矩阵与反黑产、破坏性内容灌测、无障碍键盘导航与真实浏览器渲染验证），因此独立为一个设计层专精工作流（覆盖关注点 `S1` 视觉基线锁定与 `S2` 组件与数字表面规范），在业务编码前铺好统一视觉与组件底座，并在项目全生命周期内按需演进。

### 1.2 核心设计理念

1. **U1–U4 四层本体架构**：
   - **U1 设计宪法与概念层**：拒绝“现代/简约”类空话，通过现实诊断、真实“不做清单”、关系动词与**「一核三投射」概念转化桥**，将产品立场转化为可推导的语言、视觉语法与交互仪式，并声明接触面（`surface`）与多产品耦合光谱（`S-1 ~ S-4`）；
   - **U2 外显编码与多维 Tokens 层**：遵循“先黑白明度、后赋色”原则与双轨 DAG 闭包（感知闭包 `P-C1~P-C3` ↔ 工程闭包 `D-S1~D-S5`），构建三层 × 四维正交 W3C DTCG Tokens（`Brand × Intensity × Mode × Density`），以 WCAG 2.1 数学对比度门禁校验，单源编译为 CSS Variables、Tailwind 映射与 TS 常量，并先经 Style Showcase 视觉样板人工确认；
   - **U3 组件工程与表面体验层**：按 L0–L4 五层谱系建设 Vue 3 组件，坚持 **15 个生存基线槽位 + 三次法则**（绝不过度预造）、真实页面反推、Headless 行为底座 + 自有皮肤、复合组件 + `cn()` 三段式类名保护、Agent-Native 扁平同置布局与 `vue-component-meta` 单源文档萃取；所有组件强制通过 11 态矩阵（含五态反黑产）与三料破坏性灌测；
   - **U4 免疫治理与演化层**：建立工件六态生命周期（含 `Deprecated → Archived` 退役闭环）、3 行例外探针（滚动 30 天同场景复现 ≥ 2 次转正）、0/1/2 阶轻量检索、五维正交验证与单变量对照修订、可逆度分级治理（`R1/R2/R3` 对齐 `Class A/B/C`）与僵尸组件统计，防止组件库随时间腐化。
2. **双模式运行（`bootstrap` / `iterate`）与双车道分流**：
   - **`bootstrap`（前置铺底）**：在业务子系统大规模开发前，按项目规模一次铺好视觉语言、Tokens、Style Showcase 与基础生存组件；
   - **`iterate`（按需循环演进）**：当子系统设计或执行层编码期触发 `return_to_ui_iterate`（组件缺口短说明、DCR 或例外探针达到转正阈值）时，按**轻量快车道**（`patch` / 简单 `minor` 变体）或**完整车道**（新增复杂 L3/L4 组件、Token 语义变更或 `R3 major / Class C` 破坏性变更）增量演进，不绑着业务需求重跑全量设计。
3. **三阶分级切片（`mvb` / `standard` / `scale`）**：根据产品规模裁剪检查范围（`mvb` 填 6 核心组件、`standard` 填 12–15 生存基线槽位、`scale` 填满 15 槽位 + L4 表面壳与 `S-1~S-4` 多品牌），**只裁剪检查范围，不裁剪门禁集合**。

## 2. 输入、输出与边界

| 维度 | 具体内容 |
| --- | --- |
| **前置输入** | 1. 7 个结构化工作流参数：`mode`（`bootstrap \| iterate`）、`tier`（`mvb \| standard \| scale`）、`requestPath`、`targetDir`、`components`、`skillRoot`（默认 `.agents/skills/ui-design-system`）、`baselineRef`<br>2. `ASSETS.md` 中的 `foundation` 基线（系统愿景、目标用户、前端技术栈）<br>3. `iterate` 模式下的组件缺口短说明、例外转正记录或执行层回流的 `dcr/DCR-<plan_key>-<seq>.md` |
| **正式产出** | 1. **UI 规范目录**（`ui-system/spec/`）：`00-design-constitution.json`、`01-verbal-glossary.json`、四维 DTCG Tokens 源码与 `dist/tokens/*` 编译产物、`showcase/` 样板页及 `review-notes/` 审查与确认记录<br>2. **Vue 3 组件库目录**（`ui-system/components/`）：扁平同置的 Vue 3 + TS + Tailwind 组件、`src/recipes/` 黄金配方、`src/lib/cn.ts`、`vue-component-meta` 单源萃取的 `registry.json` 与 `ui-index.md`、`exceptions.md`、`retired-ledger.md` 及灌测/无障碍报告<br>3. 目标项目根目录 `ASSETS.md` 中登记的两行资产：`ui-spec` 与 `component-library` |
| **明确不做（边界）** | 不包含具体业务领域模型、后端 API 契约或业务页面逻辑；不替代业务子系统设计页面信息架构；组件库目录不保留第二份 Token 源文件或编译产物 |

## 3. 阶段编排与双模式状态机

```mermaid
flowchart TB
    PRE["Phase Preflight: 校验 7 参数、ASSETS.md 与请求说明"] --> MODE{"mode?"}

    MODE -->|"bootstrap"| P0["Phase 0 (U1): 设计宪法、不做清单与一核三投射<br/>Gate 0"]
    P0 -.->|"双实质差异竞争方案拍板"| ESC0(["原生 Escalation"])
    ESC0 -.-> P0
    P0 --> P1["Phase 1 (U2): 状态词典 + 四维 DTCG Tokens + WCAG 编译<br/>Gate 1"]
    P1 --> P2["Phase 2 (U2 验真): Style Showcase 渲染<br/>去色灰度 / 遮标 DBA / 双主题"]
    P2 -.->|"视觉样板人工确认"| ESC1(["原生 Escalation"])
    ESC1 -.-> P2
    P2 --> P3

    MODE -->|"iterate"| I0["Phase I0 (U4→U1/U2/U3): 增量需求/DCR/例外解析与兼容性定级<br/>Gate 2-Diff"]
    I0 -.->|"R3 major / Class C 破坏性变更"| ESC2(["原生 Escalation"])
    ESC2 -.-> I0
    I0 -->|"涉及 Tokens 微调"| P1
    I0 -->|"仅组件/配方增量"| P3

    P3["Phase 3 (U3 契约): 分层 API、表达强度衰减与 11 态反黑产矩阵<br/>Gate 2"] --> P4["Phase 4 (U3 实现): 按组件并行实现 ∥ 独立单测与灌测编写"]
    P4 --> P5["Phase 5 (U3 硬门禁): 样式净度、单测、三料灌测与 axe-core<br/>Gate 3"]
    P5 -->|"单变量定向返工（首次+3，同根因连挂两轮熔断）"| P4
    P5 --> P6["Phase 6 (U4 独立验真): 双阶段无题解盲审 → confirmer 复现 → 定向修订（首次+2，同根因连挂两轮熔断）→ 新实例终审"]
    P6 --> P7["Phase 7 (U4 治理发布): 非原作者消费盲测、六态/退役结算与双行上板<br/>Gate 4 & Gate 5"]
```

### 阶段核心控制点

1. **U1 宪法与 U2 样板双锁先行**：宪法双竞争方案与 Style Showcase（去色明度 + 遮标 DBA + 双主题）均须经原生 [Escalation](../l4-mechanisms/L4-escalation-human-gate.md) 人工确认，未确认绝不进入大批量组件编码。
2. **U2 数学与编译硬门禁**：所有文字/背景/状态（含 `unknown` 未知态）对比度由确定性脚本按 WCAG 2.1 公式校核，Tokens 单源编译输出 CSS Variables、Tailwind 映射与 TS 常量且经 `--check` 零漂移校验。
3. **U3 真实浏览器三料灌测与单变量返工**：组件必须通过超长多条件、极短无图、`320px` 窄屏与已声明主题的三料破坏性灌测及 `axe-core` 无障碍零严重违规；返工严格遵循单变量对照修订与同根因连续两轮熔断规则（对齐 [L4 返工路由](../l4-mechanisms/L4-rework-routing.md)）。
4. **U4 双阶段盲审与消费盲测**：遵循 [L4 交叉审查](../l4-mechanisms/L4-cross-review.md) 独立性铁律，由 `blind-design-reviewer` 先无题解看图评估层级/DBA/理解度，再对照宪法核验反例，阻塞项经只读 `confirmer` 复现，修订后拉起 `blind-design-reviewer` 全新实例终审，并由 `adoption-verifier` 执行非原作者消费盲测。

## 4. 核心机制、角色与确定性门禁

### 4.1 角色分工与三层守门

工作流遵循 [L4 Agent Team](../l4-mechanisms/L4-agent-team.md) 的 `Role Persona + Mounted Skills + Deterministic Gates` 三层守门体系，按专业职责组织 **9 类专职子智能体**（终审复用 `blind-design-reviewer` 新实例，不新增角色文件）：
- **宪法与视觉角色**（`design-constitution-strategist`、`token-architect`、`ui-system-architect`）：负责 U1 设计宪法、U2 状态词典与四维 DTCG Tokens、Style Showcase 及 U3 组件契约与配方；
- **实现与测试分离**（`component-builder` ∥ `test-builder`）：组件源码与测试/灌测用例在独立会话并行编写，写范围物理隔离；
- **独立审查与消费盲测**（`blind-design-reviewer`、`confirmer`、`adoption-verifier`）：全程只读，独立验证视觉/语义质量与非原作者可消费性；
- **`ui-librarian`（消费期驻守顾问）**：配合 0/1/2 阶轻量检索体系（`AGENTS.md` 指针 + `ui_search`/`ui_get` + 驻守顾问），在 `iterate` 与下游消费期以极低 Token 成本定位既有组件、配方与例外记录。

### 4.2 Gate 0 – Gate 5 确定性门禁体系

门禁体系与 [agentic-ui-system 05 规范](../../agentic-ui-system/blueprint/05-ZCode动态工作流与门禁规范.md) 保持单一口径，证据等级（`L-Complete` / `E-Complete`）由实际执行的门禁集合确定性推导：

| 门禁 | 校验核心 | 拦截目标 |
| --- | --- | --- |
| **Gate 0** | `00-design-constitution.json` Schema、一核三投射完整性与空话词黑名单 | 拦截空泛形容词、缺失“不做清单”与不完整概念桥 |
| **Gate 1** | `01-verbal-glossary.json`、W3C DTCG Tokens 无环引用、WCAG 2.1 数学对比度与 `dist/tokens/*` 零漂移编译 | 拦截低对比度配色、非法 Token 引用与手改编译产物 |
| **Gate 2 / Gate 2-Diff** | `02-component-spec.json` 11 态矩阵（含 `unknown`/`rejection`）、四角色声量、统一 Prop 词表与 Props 预算软上限；`iterate` 时执行 API/Token 兼容性 Diff | 拦截缺失状态、命名漂移、未声明理由的 Props 膨胀及未经审批的破坏性变更 |
| **Gate 3** | 扁平目录、`vue-component-meta` 零漂移萃取、样式净度静态扫描、`typecheck`/`test:unit`、Playwright 三料破坏性灌测与 `axe-core` | 拦截裸色值/Primitive 直用、样式溢出、交互崩溃与无障碍严重违规 |
| **Gate 4** | 六态生命周期、废弃组件检索隐身、滚动 30 天 ≥ 2 次例外转正、退役墓碑、无题解盲审留痕与消费盲测 | 拦截未批准草稿外泄、僵尸污染与无实证口头通过（`iterate` 快车道由等价替代验收承担并如实标注） |
| **Gate 5** | 目标项目根 `ASSETS.md` 双行登记、两个资产目录存在且非空、审查短说明引用证据真实存在 | 确保 `ui-spec` 与 `component-library` 可被下游直接发现（所有车道不可豁免） |

## 5. 交付结果、质量预期与下游交接

### 5.1 交付预期与变更分级对齐

- **零硬编码样式与单一副本**：所有视觉属性统一收敛至规范目录的四维 DTCG Tokens，支持切换明暗模式（`mode`）、表达强度（`intensity`）与空间密度（`density`）；组件库不保留第二份 Token 副本；
- **组件即文档**：通过扁平同置布局与 `vue-component-meta` 自动萃取 `registry.json` 与 `ui-index.md`，CI `--check` 保证代码与文档零漂移；
- **演进分级对齐 L2/L4**：`R1 patch` / `R2 minor` 属非破坏性增量，直接平滑升级且不挂起无关在途 Issue；`R3 major` 对应 **Class C 公共基线破坏性变更**，强制经原生 `Escalation` 人工批准，并在规范目录写入迁移指引，受影响活跃 Issue 标为 `blocked::design` 待上游修订与锚点刷新后恢复。

### 5.2 上板登记与下游消费

工作流收尾通过 `world.run` 调用包内自包含工具 `${skillRoot}/scripts/asset_board.py register`（见 [L4 资产看板](../l4-mechanisms/L4-asset-board.md)），在目标项目根目录 `ASSETS.md` 登记两行资产：
- `ui-spec` → `ui-system/spec/`（UI 设计规范、Tokens 源码与编译产物、样板与审查记录）；
- `component-library` → `ui-system/components/`（Vue 3 组件库、配方、自动萃取注册表与治理台账）。

**下游消费与回流闭环**：
- **[L3 子系统整体设计工作流](L3-wf-subsystem-design.md)**：读取 `ui-spec` 与 `component-library` 白名单，确保 Floorplans 与六态原型只引用真实存在的组件、配方与 Tokens；
- **[L3 交付规划与提单工作流](L3-wf-delivery-planner.md)**：在 Phase 1（C1–C8 审计）中核查各子系统引用的 UI 组件是否均已被 `component-library` 覆盖；
- **[L3 执行层单 Issue 交付工作流](L3-wf-issue-delivery.md)**：前端切片直接通过 0/1/2 阶检索消费组件库；若实现期确认公共组件缺口或上游 UI 规范冲突，按 [L4 返工路由](../l4-mechanisms/L4-rework-routing.md) 触发 `return_to_ui_iterate` 或写入 `dcr/DCR-<plan_key>-<seq>.md` 回流本工作流 `iterate` 模式补齐。

## 6. 理论依据与业界实践支撑

本工作流将视觉语言与组件工程拆为独立于业务研发的 U1–U4 体系，核心机制直接对齐国际开放标准与无障碍工程规范：

- **W3C 设计令牌标准格式（DTCG 2025.10）**：[W3C Design Tokens Community Group 发布的首个稳定规范（2025.10）](https://www.w3.org/community/design-tokens/2025/10/28/design-tokens-specification-reaches-first-stable-version/)确立了厂商中立的单一事实源格式，原生支持多主题/明暗模式与无障碍变体（消除文件复制漂移）、现代色彩空间（Oklch / Display P3 / CSS Color Module 4）以及跨平台单源编译。本工作流 U2 层的四维正交 DTCG Tokens（`Brand × Intensity × Mode × Density`）与单源编译策略直接建立在这一标准之上。
- **W3C WCAG 对比度数学标准（SC 1.4.3 Level AA）**：[W3C WAI 对 SC 1.4.3（最小对比度）的规范说明](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)明确规定：常规正文文本与背景的相对亮度对比度不得低于 `4.5:1`，大号文本不得低于 `3:1`，并指出可读性本质上取决于明暗亮度差而非色相。这正是本工作流坚持“先黑白明度、后赋色”并将对比度校验下沉为 Gate 1 零 Token 数学门禁（而非依赖肉眼或模型主观评价）的工程依据。
