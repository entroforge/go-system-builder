# UI Design System 工程蓝图索引

本目录是 `agentic-ui-system` 的**单一设计事实源（Specification）**，定义将 UI 作为**品牌驱动的完整工程系统**进行分层构建、分级产出、独立验证与长期演化的专业方法论、契约模型、ZCode 动态工作流编排与确定性硬门禁。

## 为什么把 UI 当作“品牌级系统”独立构建

UI 设计与品牌设计本质同构：它们都不是“画几张好看的页面或攒一套组件代码”，而是建造一个**“有清晰立场边界（U1）、能被第一眼认出并读懂（U2）、在真实多态交互与长内容冲击下接得住（U3）、且交给他人与多代迭代后不会走样（U4）”**的完整系统。

它与业务子系统研发拥有截然不同的专业范式、验证工具和迭代节奏：
- 业务子系统设计与执行以领域模型、接口契约、子系统规格与黑盒动线为核心；
- UI 设计系统以设计宪法与概念机制、明暗与色彩对比度、多维语义 Tokens、表达强度三级衰减、组件全状态矩阵（含反黑产与未知态）、破坏性内容灌测、键盘无障碍与真实浏览器渲染证据为核心；
- UI 系统作为[设计层（S1 视觉基线锁定 / S2 组件与数字表面规范）](../../blueprint/l2-workflows/L2-design-layer.md)的独立专精工作流（总览契约见 [L3-wf-ui-system.md](../../blueprint/l3-workflows/L3-wf-ui-system.md)），需要在业务子系统开发前按三阶分级切片（`mvb` / `standard` / `scale`）完成铺底，并在项目全生命周期内通过组件缺口短说明、执行层回流的 DCR 或例外探针按需增量演进，而不必绑着单个业务切片同步重跑。

因此，本系统作为**独立专业工作流套件**运行，横向协作机制（Agent Team 与 Skill 挂载、交叉审查、返工路由与 DCR、资产看板、原生 Escalation）直接对齐父仓 [L4 横切机制](../../blueprint/l4-mechanisms/README.md)。完工时通过 `${skillRoot}/scripts/asset_board.py register` 在项目根目录的 `ASSETS.md` 登记两行：`ui-spec` 指向规范目录，`component-library` 指向 Vue 3 组件目录。下游读这两行再进目录，不共享运行状态、journal 或阶段游标。

## U1–U4 分层文档地图

| 文档 | 所属本体层 | 核心内容 | 解决的问题 |
| --- | --- | --- | --- |
| [00-总纲与双模式架构.md](00-总纲与双模式架构.md) | **总纲** | UI 四层本体（`U1–U4`）、三条正交认知轨迹（建构/验真/排障）、`bootstrap`/`iterate` 双模式、三阶分级切片（`mvb`/`standard`/`scale`）、SemVer/Class 分级对齐与 L2 五条接入协议 | 为什么按四层构建、什么时候启动与迭代、不同规模如何裁剪以及如何接入设计层/执行层全局体系 |
| [01-U1设计宪法与概念转化规范.md](01-U1设计宪法与概念转化规范.md) | **U1 设计宪法与概念层** | 现实诊断与替代参照、真实“不做清单”、关系动词与主次性格、**「一核三投射」概念转化桥**、接触面 `surface` 清单与多产品耦合光谱（`S-1~S-4`）与 `00-design-constitution.json` 契约 | 如何告别“现代/简约”空话，把产品立场翻译成可推导的语言、视觉语法与交互仪式 |
| [02-U2视觉语言与多维Tokens规范.md](02-U2视觉语言与多维Tokens规范.md) | **U2 外显编码与 Tokens 层** | 受众感知闭包（`P-C1~P-C3`）↔ 工程子系统闭包（`D-S1~D-S5`）双轨 DAG、先黑白明度后赋色、字体语域四项绑定、四维正交 W3C DTCG Tokens（`Brand × Intensity × Mode × Density`）、WCAG 2.1 数学门禁与 Tailwind/CSS Vars 单源编译 | 如何让视觉风格成为跨端同源、可数学校验且具备遮标家族感（DBA）的工程资产 |
| [03-U3Vue3组件架构与表面体验规范.md](03-U3Vue3组件架构与表面体验规范.md) | **U3 组件工程与表面体验层** | L0–L4 五层谱系、**四大组件建设范式**（15 个生存基线槽位 + 三次法则 / 真实页反推 / Headless+自有皮肤 / 复合组件）、**Agent-Native 扁平同置布局与 `vue-component-meta` 单源萃取**、表达强度三级衰减、`cn()` 三段式类名保护、完整规则四句式、命名唯一义词表、11 态反黑产与三料破坏性灌测 | 如何避免过度预造与形态错配，让 Agent 稳定产出在长内容与异常态下不崩盘、无障碍且易组合的 Vue 3 组件与配方 |
| [04-U4治理演化与资产台账规范.md](04-U4治理演化与资产台账规范.md) | **U4 免疫治理与演化层** | 工件**六态生命周期**（含 `Deprecated → Archived` 退役闭环）、**3 行例外探针**、**五维正交验证与单变量对照修订**、**可逆度分级禁例与三段分离交接**、**0/1/2 阶轻量检索体系**（2 元工具 + 驻守 `ui-librarian`）、**僵尸组件三层统计与安全退役流**、`L/E` 证据分级、双阶段盲审与六维回流 | 如何压低 LLM 检索成本、防止设计系统“三个月变僵尸”或堆积无用组件，实现持续自愈演进 |
| [05-ZCode动态工作流与门禁规范.md](05-ZCode动态工作流与门禁规范.md) | **编排与硬门禁层** | L2 完成契约（含分车道 `done_when`）、ZCode `.dwf.ts` 双模式 × 三阶编排拓扑与 **7 个工作流参数**、**阶段注册表（Phase Registry）**、**`return`/`report`/`artifact` 交付约定**、原生 `Escalation`、**9 类角色 Persona（含 `ui-librarian` 与 L4 三层守门对齐；终审复用 `blind-design-reviewer` 新实例）**、Gate 0~5 确定性门禁、**§5.1 规则→门禁归属表**、**§5.2 门禁↔证据等级映射**、**§6.1 资产目录唯一路径表**、DCR/`ASSETS.md` 交接与 M0–M3 落地路线 | 如何用 ZCode 动态工作流与零 Token 脚本把 U1–U4 专业规范稳定跑通并自动验收 |

## 契约 Schema 索引（`../skills/ui-design-system/schemas/`）

蓝图定义"应该长什么样"，`schemas/` 定义"能不能过门禁"。五份 JSON Schema 是 Gate 0~4 的结构校验依据，采用 JSON Schema **Draft 2020-12**，每份自带唯一 `$id`、中文 `description` 与确定性的 `required`/`enum`/`pattern`/`min`/`max` 约束。

| Schema | 校验对象 | 主要消费门禁 | 结构要点 |
| --- | --- | --- | --- |
| `00-design-constitution.schema.json` | U1 冻结契约 `00-design-constitution.json` | **Gate 0** | `positioning` / `stance` / `core_mechanism`（一核三投射三项齐全）/ `surfaces` / `coupling_level` / `themes` / `visual_parameters` / `negative_rules`（≥ 3 条）/ `status` / `evidence_level` |
| `01-verbal-glossary.schema.json` | 状态词典 `01-verbal-glossary.json` | **Gate 1** | `status_terms[]`（状态词 + `color_token_ref` + 禁用同义词 + 适用接触面 + 场景）、`action_labels[]`（动词 + 宾语 + 禁用词）、`conflict_scene_policy`（零修辞收敛档）、`global_decisions[]`（**上限 10 条**） |
| `02-component-spec.schema.json` | 组件契约 `02-component-spec.json` | **Gate 2 / Gate 2-Diff** | `components[]` 含 Props/Events/Slots/ARIA、**11 态矩阵**、**四角色 1–5 声量**、Props 预算、规则、依赖与 `write_path`；`recipes[]` 配方层 |
| `component-meta.schema.json` | 单组件 `Ui*.meta.json` | **Gate 3**（`vue-component-meta` 萃取与校验） | `name` / `status` / `replacement` / `removalRelease` / `useWhen` / `avoidWhen` / `rules` |
| `review-report.schema.json` | 盲审与盲测结构化报告 | **Gate 4** | `stage` / `blind_context`（含"是否读过作者解释"）/`findings[]`（严重度 + 位置 + 现象 + 证据 + 状态）/ `blocking` / `evidence_level` |

> **Schema 只描述结构，不替代语义门禁**：空话形容词、对比度数值、命名违规等语义判定仍由 `../skills/ui-design-system/scripts/validate_ui_gates.py` 承担（属 M1，落地中）。

## 维护边界

1. **蓝图与运行时解耦**：本目录只保存分层设计规范、契约结构、编排逻辑与门禁规则；具体业务项目的视觉产物、生成的组件代码、运行日志与测试报告不得写入本目录。
2. **先改蓝图再改实现**：在真实组件构建或验证中发现规则盲区或门禁误报时，必须先修订对应蓝图章节，再同步更新 `../skills/ui-design-system/schemas/`、`../skills/ui-design-system/scripts/`、`../skills/ui-design-system/references/personas/` 与 `../workflows/`。
3. **技术栈分层解耦**：`00`、`01`、`02`、`04` 与 `05` 的分层本体、概念桥、DTCG Token 模型、治理状态机与编排逻辑保持框架无关；Vue 3 + TypeScript + Tailwind CSS / CSS Variables 的组件实现与测试细节集中在 `03` 与对应门禁配置中，未来可平滑派生其他前端技术栈。
4. **蓝图 ↔ Schema ↔ 门禁三方同步**：任何新增或修改的契约字段，必须同时在蓝图正文、`../skills/ui-design-system/schemas/` 对应 Schema 与 `05` 规范 §5.1 归属表三处落笔；只改其中一处视为未完成。
