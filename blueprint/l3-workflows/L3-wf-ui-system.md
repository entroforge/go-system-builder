# L3 Workflow：视觉语言与组件库建设（`agentic-ui-system`）

本蓝图定义设计层视觉与组件基线工作流——**`agentic-ui-system`** 的核心设计理念、双模式与三阶裁剪架构、阶段编排、角色与确定性门禁体系及交付预期。详细脚本与 Schema 实现参见 [agentic-ui-system 蓝图索引](../../agentic-ui-system/blueprint/README.md)。

## 1. 定位与设计理念

### 1.1 解决什么问题

如果直接在各业务子系统中边写页面边拼界面样式，很快就会出现同一系统内色阶混乱、交互反馈不一致、组件反复造轮子、长文本与极端状态下页面崩盘等问题。UI 设计系统拥有与业务领域设计截然不同的专业范式（明暗对比度、语义 Token、组件多态矩阵、无障碍键盘导航与真实浏览器渲染验证），因此独立为一个专精设计工作流，在业务编码前铺好统一视觉与组件底座，并在项目全生命周期内按需演进。

### 1.2 核心设计理念

1. **U1–U4 四层本体架构**：
   - **U1 设计宪法与概念层**：拒绝“现代/简约”类空话，通过现实诊断、真实“不做清单”、关系动词与**「一核三投射」概念转化桥**，将产品立场转化为可推导的语言、视觉语法与交互仪式；
   - **U2 外显编码与多维 Tokens 层**：遵循“先黑白明度、后赋色”原则，构建四维正交 W3C DTCG Tokens（`Brand × Intensity × Mode × Density`），以 WCAG 2.1 数学对比度门禁校验，单源编译为 CSS Variables 与 Tailwind 配置；
   - **U3 组件工程与表面体验层**：按 L0–L4 五层谱系建设 Vue 3 组件，坚持 **15 个生存基线槽位 + 三次法则**（绝不过度预造）、Headless 行为底座 + 自有皮肤、Agent-Native 扁平同置布局与 `vue-component-meta` 单源文档萃取，所有组件强制通过五态反黑产与破坏性长内容灌测；
   - **U4 免疫治理与演化层**：建立工件六态生命周期（含 `Deprecated → Archived` 退役闭环）、3 行例外探针与僵尸组件统计，防止组件库随时间腐化。
2. **双模式运行（`bootstrap` / `iterate`）**：
   - **`bootstrap`（前置铺底）**：在业务子系统大规模开发前，按项目规模一次铺好视觉语言、Tokens 与基础生存组件；
   - **`iterate`（按需循环演进）**：当子系统设计或执行层编码期发现公共组件缺口或例外需求时，提交组件缺口短说明触发轻量迭代，补齐组件并升版，不绑着业务需求重跑全量设计。
3. **三阶分级切片（`mvb` / `standard` / `scale`）**：根据产品规模自动裁剪交付深度，小项目不背大中台的过度设计包袱，大型多产品矩阵支持多品牌耦合光谱（`S-1 ~ S-4`）。

## 2. 输入、输出与边界

| 维度 | 具体内容 |
| --- | --- |
| **前置输入** | 1. `ASSETS.md` 中的 `foundation` 基线（系统愿景、目标用户、前端技术栈）<br>2. 模式与规模参数（`mode: bootstrap \| iterate`、`tier: mvb \| standard \| scale`）<br>3. `iterate` 模式下的组件缺口短说明或例外探针 |
| **正式产出** | 1. **UI 规范目录**（`ui-spec`）：`00-design-constitution.json`、四维 DTCG Tokens 源码、视觉与交互规范文档、审计与渲染证据<br>2. **Vue 3 组件库目录**（`component-library`）：扁平同置的 Vue 3 + TypeScript + Tailwind 组件、编译后的 Tokens 产物、单源萃取的组件元数据清单与渲染测试<br>3. 根目录 `ASSETS.md` 中登记的两行资产：`ui-spec` 与 `component-library` |
| **明确不做（边界）** | 不包含具体业务领域模型、后端 API 契约或业务页面逻辑；不替代业务子系统设计页面信息架构 |

## 3. 阶段编排与双模式状态机

```mermaid
flowchart TB
    START(["启动 agentic-ui-system<br/>args: mode (bootstrap/iterate), tier (mvb/standard/scale)"]) --> G0["Phase 0: Gate 0 前置盘点<br/>核对 ASSETS.md foundation 与模式参数"]
    G0 --> MODE{"mode == bootstrap ?"}

    MODE -->|"是 (bootstrap)"| U1["Phase 1 (U1): 设计宪法与概念桥<br/>产出 00-design-constitution.json + Gate 1"]
    U1 --> ESC1{"人工确认方向<br/>（Escalation）"}
    ESC1 -->|"修订"| U1
    ESC1 -->|"锁定"| U2["Phase 2 (U2): 明度/色板/字体与四维 DTCG Tokens<br/>WCAG 2.1 数学对比度 Gate 2 + 单源编译"]
    U2 --> U3["Phase 3 (U3): 基线槽位 Vue 3 组件与配方<br/>五态/破坏性内容灌测 + 键盘无障碍 Gate 3"]
    U3 --> U4["Phase 4 (U4): 双阶段盲审与治理台账<br/>blind-design-reviewer 盲审 + 浏览器渲染证据 Gate 4"]

    MODE -->|"否 (iterate)"| IT1["增量分析: ui-librarian 检索既有组件与例外探针<br/>判定复用 / 扩展 / 新建组件"]
    IT1 --> IT2["增量实现: 更新 Tokens 或新增/扩展组件<br/>过 Gate 2/3（向后兼容校验；破坏性变更触发 Class C 审批）"]
    IT2 --> U4

    U4 -->|"盲审 FAIL（≤2 轮）"| U3
    U4 -->|"PASS"| G5["Phase 5: Gate 5 终验与双行上板<br/>登记 ui-spec 与 component-library 至 ASSETS.md"]
```

### 阶段核心控制点

1. **U1 宪法锁定先行**：在进入配色与编码前先经人工确认概念定位与“不做清单”，避免视觉方向南辕北辙导致大规模返工。
2. **U2 数学与编译硬门禁**：所有文字/背景/状态对比度均由确定性脚本按 WCAG 2.1 公式校核，杜绝肉眼估算；Tokens 必须成功编译输出可供组件与业务项目直接消费的 CSS Variables。
3. **U3 真实浏览器与极端态灌测**：组件必须通过空态、加载态、错误态、超长多语言文本与高频点击等破坏性灌测，以及完整键盘焦点与无障碍属性验证。
4. **U4 盲审独立终审**：引入不看作者推导过程的 `blind-design-reviewer` 新实例，基于真实渲染截图与元数据独立评估家族感（DBA）、可用性与规范一致性。

## 4. 核心机制、角色与确定性门禁

### 4.1 角色分工与检索减负

工作流按专业职责组织专职子智能体（共 9 类角色 Persona），并引入驻守型 **`ui-librarian`** 承担 0/1/2 阶轻量检索：
- **宪法与视觉角色**：负责 U1 设计宪法、U2 明度色板、字体语域与四维 DTCG Tokens 建模；
- **组件工程角色**：基于 Headless 底座与 `cn()` 三段式类名保护实现 Vue 3 组件与复合配方；
- **`ui-librarian`（组件馆长）**：维护单源萃取的组件索引，在 `iterate` 模式与下游查询时以极低 Token 成本快速定位既有组件、Props 契约与例外记录，避免重复造轮子；
- **`blind-design-reviewer`（盲审员）**：严格只读，终审时强制拉起全新实例，基于渲染证据独立裁决。

### 4.2 Gate 0 – Gate 5 确定性门禁体系

| 门禁 | 校验核心 | 拦截目标 |
| --- | --- | --- |
| **Gate 0** | 前置 `ASSETS.md` 与模式参数合法性 | 拦截缺失基线或非法裁剪参数 |
| **Gate 1** | `00-design-constitution.json` Schema 与概念桥完整性 | 拦截空泛形容词与缺失“不做清单” |
| **Gate 2** | W3C DTCG Tokens Schema、WCAG 2.1 数学对比度、CSS/Tailwind 编译零错误 | 拦截低对比度配色、非法 Token 引用与硬编码色值 |
| **Gate 3** | Vue 3 类型检查、`vue-component-meta` 单源萃取、五态与破坏性灌测、键盘无障碍 | 拦截缺失交互态、样式溢出与无障碍缺陷 |
| **Gate 4** | 真实浏览器渲染证据完整性、盲审报告自洽与 L/E 证据分级 | 拦截无实证口头通过 |
| **Gate 5** | SemVer 版本合规（破坏性变更须 Class C 审批）与 `ASSETS.md` 双行登记 | 确保 `ui-spec` 与 `component-library` 真实存在且可被下游发现 |

## 5. 交付结果、质量预期与下游交接

### 5.1 交付预期

- **零硬编码样式**：所有视觉属性统一收敛至四维 DTCG Tokens，支持一键切换明暗模式（Mode）与信息密度（Density）；
- **组件即文档**：通过扁平同置布局与 `vue-component-meta` 自动萃取组件接口与用法，确保下游设计与编码 Agent 读到的永远是与代码完全一致的契约；
- **演进可控**：常规组件新增向后兼容，不打断在途业务 Issue；破坏性 Token/组件调整按 Class C 走人工审批并通知受影响子系统。

### 5.2 上板登记与下游消费

工作流收尾必须在根目录 `ASSETS.md` 登记两行资产：
- `ui-spec` → 指向 UI 设计规范与 Tokens 源码目录；
- `component-library` → 指向 Vue 3 组件库实现目录。

**下游消费方**：
- **[L3 子系统整体设计工作流](L3-wf-subsystem-design.md)**：读取 `ui-spec` 与 `component-library` 白名单，确保 Floorplans 与六态原型只引用真实存在的设计系统组件与 Tokens；
- **[L3 交付规划与提单工作流](L3-wf-delivery-planner.md)**：在 Phase 1（C1–C8 审计）中核查各子系统引用的 UI 组件是否均已被 `component-library` 覆盖；
- **[L3 执行层单 Issue 工作流](L3-wf-issue-execution.md)**：前端切片直接复用组件库；若实现期发现复用组件缺口，通过提交组件缺口说明回流本工作流的 `iterate` 模式补齐。

## 6. 理论依据与业界实践支撑

本工作流将视觉语言与组件工程拆为独立于业务研发的 U1–U4 体系，核心机制直接对齐国际开放标准与无障碍工程规范：

- **W3C 设计令牌标准格式（DTCG 2025.10）**：[W3C Design Tokens Community Group 发布的首个稳定规范（2025.10）](https://www.w3.org/community/design-tokens/2025/10/28/design-tokens-specification-reaches-first-stable-version/)确立了厂商中立的单一事实源格式，原生支持多主题/明暗模式与无障碍变体（消除文件复制漂移）、现代色彩空间（Oklch / Display P3 / CSS Color Module 4）以及跨平台单源编译。本工作流 U2 层的四维正交 DTCG Tokens（`Brand × Intensity × Mode × Density`）与单源编译策略直接建立在这一标准之上。
- **W3C WCAG 对比度数学标准（SC 1.4.3 Level AA）**：[W3C WAI 对 SC 1.4.3（最小对比度）的规范说明](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)明确规定：常规正文文本与背景的相对亮度对比度不得低于 `4.5:1`，大号文本不得低于 `3:1`，并指出可读性本质上取决于明暗亮度差而非色相。这正是本工作流坚持“先黑白明度、后赋色”并将对比度校验下沉为 Gate 2 零 Token 数学门禁（而非依赖肉眼或模型主观评价）的工程依据。
