# 03A-ZCode 动态工作流总体架构与阶段编排规范

> 布局说明：资源仓中蓝图位于 `blueprint/`，skill 源包位于 `skills/admin-spec/`，生成工作流位于 `workflows/`；安装后蓝图进入 `<target>/.agents/skills/admin-spec/references/blueprint/`，工作流进入 `<target>/.zcode/workflows/`。

## 一、 体系定位与设计边界

### 1. 在多工作流工程体系中的卡位

在将大型软件设计与交付拆解为多条协作工作流的工程体系（如 `go-system-builder` 的 L1–L4 架构）中，`agentic-admin-spec` 并非一套孤立的流水线，而是**后台/中台业务域对其中两条核心设计工作流的深度领域特化**：

| 通用工程体系位置 | 覆盖关注点 | `agentic-admin-spec` 的领域增强职责 |
| :--- | :--- | :--- |
| **后台模块整体设计**（前置领域设计，早于下游任务/需求细拆） | S1 范围锁定、S2 模块整体设计、S3 契约、S4 任务规划、S5 文档验证 | 聚焦后台业务模块的整体架构与领域设计（不预先切分细粒度单点需求），通过 **行走骨架定界（00）+ OOUX/ORCA（01A）+ Event Modeling/正交状态机（01B）+ Fiori Floorplans/五态一冲突（01C）** 完成整体建模，并以 **16 条完备性审计 + 两阶段 Readiness 签发** 守住进入实现前的硬边界。 |
| **Prototype Design**（用户流与原型） | S2 用户流与可评审原型 | 将泛化的低保真原型，升级为 **容器定量路由 + SDUI 控件字典 + 组件白名单禁令 + 边界 Seed Data 与六态 Harness 调试浮窗（02C）**。 |

本 skill 严格遵守 **“蓝图（Specification）与实现（Runtime）解耦”** 原则：
- **`blueprint/`（单一设计事实源）**：只沉淀方法论、工作流完成契约、编排拓扑、角色边界、资产交接与门禁逻辑，不混入具体运行脚本或业务模块产物。
- **`references/agents-md.md`、`.zcode/workflows/`（目标项目入口）、`schemas/`、`scripts/`（skill 运行时资产）**：作为 skill 的工程化载体；任何运行时规则修订必须先回溯并对齐本蓝图。

### 2. L2 工作流完成契约声明

为确保上下游工作流只通过资产目录和项目根目录的资产看板交接、不共享运行状态，后台模块设计工作流按统一完成契约声明如下：

| 声明项 | 规范定义 |
| :--- | :--- |
| **工作流标识** | `admin-module-design`（含可选的 `admin-prototype` 交付阶段） |
| **目的** | 将单个后台业务模块的整体需求线性推导为经独立审计、可执行、带 TASK DAG 的工程规格与六态可交互原型；不重新发明项目级架构/UI 基线，不编写业务实现代码，不承担发布授权。 |
| **适用性** | `per admin module`；Class B 与 Class C 适用；Class A 使用轻量 `Change Brief` 替代。 |
| **前置工作流** | `Program Assembly`（消费 `program-manifest.json`；无项目级基线时须显式声明“无项目级基线”，不得自行编造共享规范）。 |
| **输入** | `Program Manifest` 及其场景产物、目标模块整体需求与演进阶段（`L1-a`~`L3`）、变更分级建议、可选 `DCR (target: module)`。 |
| **输出** | `00/01A/01B/01C` 契约 JSON、`SPEC.md`、Diagram-as-Code 建模源码、`audit-report.json`、可选的 `prototype/`，以及资产看板上指向该模块目录的一行。 |
| **覆盖关注点** | `S1`（需求锁定与定界）、`S2`（后台对象/流程/交互与原型设计）、`S3`（DDL/API/权限与校验契约）、`S4`（无环 TASK DAG 与 `write_paths`）、`S5`（16 条交叉审查与 Readiness 签发）。 |
| **完成条件（`done_when`）** | 所有口径灰区均以保守默认策略写入 `resolution` 并置为 `RESOLVED`；Gate 0~1C 全绿；四层融合与 TASK DAG 完成；16 条交叉审查（含 Confirmer 复现与 Fresh Final Reviewer 终审）通过；审查结论写在模块目录；资产看板已登记该模块目录。 |
| **后继工作流** | 交付计划与实现 Agent 先读资产看板，再阅读该模块目录中的 `SPEC.md`。 |

---

## 二、 变更分级路由（Change Class A / B / C）

遵循 **“治理强度与风险成比例”** 原则，严禁将所有后台变更一刀切地塞进全流程：

| 变更级别 | 典型后台场景 | 适用工作流路径 | 审查与验收深度 |
| :--- | :--- | :--- | :--- |
| **Class A：局部修正** | 列表文案/提示语修改、单表展示列顺序微调、不改变 API/DDL/权限/状态语义的缺陷修复 | 起草轻量 **`Change Brief`** → 独立 Reviewer 确认分级与影响范围 → 直接进入 `Implementation` | 跳过 `01A/01B/01C` 全套推导；若实现期发现实际改动了契约或状态机，必须中止并升级为 Class B/C。 |
| **Class B：受限功能** | 新增或改造单个后台模块（如 `L1-a 商品模块`、`订单退款模块`），不改变项目级基线 | 走完整 `admin-module-design` 流水线 → 写出 `SPEC.md`、`task-dag.json`、`REVIEW.md` 与资产看板登记 | 完整 Gate 0~4 + 16 条交叉审查 + 两阶段 Readiness 结论。 |
| **Class C：基线变更** | 修改内核闭包实体（如 SPU/SKU 基础事实源）、变更 arc42 横切协议（Claim Check 上传/异步导出/统一审计）、或修改组件白名单与 Tokens 语义 | 必须提供 `DCR (target: program)`；缺失时工作流直接熔断，不静默降级为 Class B。DCR 通过后重跑受影响模块的完整设计流水线 | 完整三层审查（Reviewer + Confirmer + Fresh Final Reviewer）+ 基线 stale 检测与跨模块重签。 |

---

## 三、 总体架构与 ZCode 原生运行时契约

### 1. 三层运行时载体与 `workflow-kit` 构建内联模式

基于 [ZCode 动态工作流](https://zcode.z.ai/cn/docs/workflow) 与 [ZCode 子智能体](https://zcode.z.ai/cn/docs/subagents) 的原生能力，运行时按三层组织：

1. **全局铁律层（`references/agents-md.md`）**：存放演进台阶、单向闭包、派生状态禁令、UI 负向禁令与门禁校验命令；工作流加载角色时将其附加到 system prompt，不依赖目标项目根 `AGENTS.md`。资源仓本身不提供 `AGENTS.md`，避免与目标项目指令体系冲突。
2. **专职角色层（`references/personas/*.md`）**：按双重身份规范编写各角色文件（见第五节），作为工作流 Persona 的权威正文。skill 目录不会自动注册 ZCode Agent 类型；若还需要平台 Subagent 类型，必须另行安装到 `.zcode/agents/`。
3. **动态编排层（`.zcode/workflows/*.dwf.ts`）**：因为 ZCode `.dwf.ts` 不支持 `import`、`export` 或嵌套工作流，采用 **作者阶段构建内联模式（借鉴 `workflow-kit`）**：
   - 将门禁路由、返工计数上限、DCR 构造、`stripFrontmatter` 等确定性逻辑抽离为可单元测试的纯 TypeScript 核心；
   - 编写仅调用 ZCode facade 全局 API 的工作流正文（`*.body.ts`）；
   - 通过构建脚本去掉 `export`，将核心片段与正文拼装为可交付 ZCode 编译器的 `.zcode/workflows/*.dwf.ts`，并在 CI 中以 `--check` 校验零漂移。

### 2. ZCode `.dwf.ts` 实测运行时契约（强制遵守）

所有 `.zcode/workflows/*.dwf.ts` 必须严格符合以下已验证的 ZCode 运行时语法：

- **文件头 Frontmatter（强制）**：文件第一行必须以 `/* zcode-workflow` 块注释开头，声明 `description`、`whenToUse` 与结构化 `args`（`type` / `description` / `required` / `default`），否则 ZCode 面板会报 `missing_frontmatter` 拒收。
- **全局原语**：顶层 `await` + 最终 `return`；使用 `phase(name)`、`agent(name, persona)`、`ask<T>(instructions)`（由带 JSDoc 的 TS `interface` 自动派生校验 Schema）、`world.run(cmd, args, opts)`（零 Token 确定性门禁）、`files`（`read` / `glob` / `grep`）、`git`、`log(msg)`、`channel`、`future`、`hole`。
- **同步 `report`**：`report(item, artifactId?)` 为同步调用，不加 `await`。
- **三参 `artifact.file`**：发布产物卡片采用 `await artifact.file(id, path, { title, description, primary })`，单次运行至多 1 个 `primary: true`。
- **模型声明**：默认继承本次运行的 `subagent_model`；如需为特定角色绑定固定模型，必须在脚本顶部使用编译期字面量 `model("providerId/modelId")` 声明。

---

## 四、 端到端全自动工作流编排规范（含 `DCR` 回退）

### 1. 标准编排拓扑（与 `admin-module-design.dwf.ts` 执行链路一一对应）

```mermaid
flowchart TD
    START(["启动工作流<br/>输入 args: moduleId, stage, changeClass, requirement, dcrPath..."]) --> ROUTE{"changeClass == 'A' ?"}

    %% ================= Class A 快速通道 =================
    subgraph CLASS_A["分支 1：Class A 局部修正快速通道"]
        direction TB
        A1["变更简报·moduleId (change-brief-author)<br/>产出 change-brief.json"] --> A2["分级确认·moduleId (change-brief-reviewer)<br/>独立背书 confirmed / rejected"]
        A2 --> A3{"Gate readiness (Class A)<br/>world.run 确定性计算"}
        A3 -->|未就绪| A4["准入签发·moduleId (readiness-verifier)<br/>签发 not_ready / blocked / stale Decision"]
        A3 -->|ready| A4
        A4 --> A_OUT(["发布 Change Brief + Readiness 卡片并 return"])
    end

    ROUTE -->|是| A1

    %% ================= Class B/C 完整流水线 =================
    subgraph CLASS_BC["分支 2：Class B / C 完整后台设计流水线 (S1 ~ S5)"]
        direction TB
        S0["Stage 0 (S1): 定界·moduleId (scope-router)<br/>产出 00-scope.json（模糊口径采用保守切片留痕）"] --> G0{"Gate 0 (零环 + 不做清单)<br/>失败自动修复 ≤2 次"}
        G0 -->|超限| FAIL_STOP(["熔断中止并回报主对话"])
        G0 -->|PASS| CHK1A{"run01A ?"}

        CHK1A -->|是| S1A["Stage 1a (S2/S3): ORCA建模·moduleId (ooux-architect)<br/>产出 01A-orca.json（锁全模块词表）"]
        S1A --> G1A{"Gate 1A (L2约束 + 四反例 + ABAC)<br/>失败自动修复 ≤2 次"}
        G1A -->|超限| FAIL_STOP
        G1A -->|PASS| PAR_START(("Stage 1b 并发<br/>Promise.allSettled"))
        CHK1A -->|否| PAR_START

        subgraph STAGE1B["Stage 1b: 01B 与 01C 并发推导"]
            direction LR
            S1B["流程建模·moduleId (flow-modeler)<br/>产出 01B-flow.json（口径灰区采用保守默认假设留痕）"] --> G1B{"Gate 1B (状态/异常/口径)<br/>失败自动修复 ≤2 次"}
            S1C["控盘交互·moduleId (ux-designer)<br/>产出 01C-ux.json + Salt 线框"] --> G1C{"Gate 1C (导航/容器/五态)<br/>失败自动修复 ≤2 次"}
        end

        PAR_START -->|run01B| S1B
        PAR_START -->|run01C| S1C
        G1B -->|PASS| S2
        G1C -->|PASS| S2
        G1B -->|超限| FAIL_STOP
        G1C -->|超限| FAIL_STOP

        subgraph STAGE23["Stage 2 & 3: 融合与 16 条交叉审查循环 (最多 maxReworkRounds 轮返工)"]
            direction TB
            S2["Stage 2 (S4): 跨线融合·moduleId (spec-integrator)<br/>产出 SPEC.md + task-dag.json + diagrams/ + ASSETS 登记"] --> S3["Stage 3 (S5): 审计-rN·moduleId (completeness-auditor, 只读)<br/>16 条审计 → audit-report.json"]
            S3 --> G3{"Gate 3 审计报告自洽？"}
            G3 -->|否| FAIL_STOP
            G3 -->|是| AUD_CHK{"overallStatus == PASS ?"}
            AUD_CHK -->|FAIL 且超返工上限| FAIL_STOP
            AUD_CHK -->|FAIL 且未超限| CONF["复核-rN·moduleId (confirmer, 只读)<br/>独立复现 verified / unconfirmed 剔除误报"]
            CONF --> ACT_CHK{"存在 verified 缺陷 ?"}
            ACT_CHK -->|是| REWORK["并行定向修复: 修复-rN·role·moduleId<br/>同角色目标合并，spec-integrator 进入下一轮融合"]
            REWORK --> S2
            ACT_CHK -->|否（全为误报）| REAUDIT["回传审计员复核误报并更新 audit-report.json"]
            REAUDIT --> S2
        end

        AUD_CHK -->|PASS| FRESH["Fresh Final Reviewer: 终审·moduleId<br/>全新独立上下文最终背书并写 REVIEW.md"]
        FRESH -->|FAIL| FAIL_STOP
        FRESH -->|PASS| R1{"Stage 4 (S5 出口): Gate readiness<br/>world.run 确定性计算（含基线 stale 检测）"}
        R1 -->|ready / not_ready / stale| R2["准入签发·moduleId (readiness-verifier)<br/>核对独立性与证据 → 写 REVIEW.md readiness_status"]
        R2 --> PUB_SPEC["artifact.file 发布<br/>SPEC.md + REVIEW.md + ASSETS.md"]
        PUB_SPEC --> CHK_PROTO{"buildPrototype && ready && run01C ?"}

        CHK_PROTO -->|否| BC_OUT(["完成并 return → 下游 Implementation"])
        CHK_PROTO -->|是| S5["Stage 5 (S2): 原型构建·moduleId (prototype-builder)<br/>产出 seed-data.json + 六态原型"]
        S5 --> G4{"Gate 4 (六态 + AL-01~04 + 覆盖率公开)<br/>失败自动修复 ≤2 次"}
        G4 -->|超限| FAIL_STOP
        G4 -->|PASS| S5B["Stage 5b (S2 原型盲测): 原型盲测·moduleId (prototype-jtbd-tester)<br/>零上下文验证 3 步可达 / D6 / D7 / 隔离"]
        S5B --> GJTBD{"Gate jtbd & 盲测 PASS ?"}
        GJTBD -->|FAIL（最多回修 1 轮）| S5
        GJTBD -->|连续失败| FAIL_STOP
        GJTBD -->|PASS| PUB_PROTO["artifact.file 发布原型为主产物 + 盲测报告"] --> BC_OUT
    end

    ROUTE -->|否 (B / C)| S0
```

### 2. 关键编排设计决策

1. **全自动端到端无中断卡点**：
   - 本工作流全程不设中途审批挂起或等待环节；在 `Stage 0` 或 `Stage 1b` 遇到需求口径灰区时，子 Agent 按最保守的最小闭环与资金/库存安全默认策略推进，并将显式假设记入 `walkingSkeleton`、`resolution` 与 `SPEC.md` 风险章节。
2. **坚持 `01A → (01B ∥ 01C)` 因果顺序**：先由 `01A` 锁定全模块唯一的对象、字段与权限词表，再并行推进 `01B` 和 `01C`，彻底杜绝上下游命名漂移。
3. **补齐 `S4 Plan Tasks`**：Stage 2 融合除产出四层规格书（DDL / API / 页面原型 / 测试用例）外，必须显式产出无环的 `task-dag.json`（每个 TASK 包含 `id`、`role`、`depends_on`、`write_paths`、`check_profile`），并在 `SPEC.md` 中保留 TASK DAG 章节，直接对接下游 `Implementation` 的并行 Worktree 构建与多模块写冲突检查。
4. **交叉审查三层分工（Reviewer → Confirmer → Fresh Final Reviewer）**：
   - `completeness-auditor` 在独立只读上下文中逐条核验 16 条审计清单并输出 `audit-report.json`；
   - 对阻塞级 `FAIL`（如并发锁缺失、派生状态误落库），由新上下文的 **`Confirmer`** 仅做证据复现（标注 `verified` / `unconfirmed`，不修复、不静默删除误报）；
   - 经确认的缺陷按 `reworkTargets` 合并同角色目标后并发定向重跑；`spec-integrator` 目标进入下一轮融合，不得被过滤；上限 `maxReworkRounds = 2`，超限熔断；
   - 修订完成后，由从未看过早期稿件的 **`Fresh Final Reviewer`** 做终审，并在 `REVIEW.md` 记录 `reviewer_assignment` 与 `fresh_final_reviewer_assignment` 证明独立性。
5. **Readiness 两阶段结论（作者不自证）**：
   - **阶段一（确定性计算）**：由 `scripts/validate_gates.py` 在零模型参与下计算基线一致性、已启用分线契约、S1–S5 证据、TASK DAG 与 blocker，派生 `ready / not_ready / blocked / stale`。
   - **阶段二（独立结论）**：Class A 由独立 `Readiness Verifier` 签发 `readiness-decision.json`；Class B/C 由同一独立角色把 `verifier_assignment` 与 `readiness_status` 写入 `REVIEW.md`，不重复封装 Decision。
6. **消费 `DCR` 与漂移传播**：
   - 收到 `target: module` 的 DCR 时，先执行 DCR 门禁，再按 `impact_scope` 仅重跑受影响阶段；随后重新完成融合、交叉审查与 Readiness 结论。
   - Class C 必须提供 `target: program` DCR；缺失时直接熔断，不得按 Class B 静默处理。
   - 若推导中发现项目级共享基线（内核闭包对象、arc42 横切协议或组件库）存在缺口，不擅自在单模块内私自打补丁，而是写出 `target: program` 的 DCR；上游基线升版后，Readiness 通过 `programBaselineVersion` 比对标记 `stale`。

---

## 五、 专职子智能体、Persona 资产与 Assignment 契约

### 1. `references/personas/<role>.md` 的资产与注入铁律

ZCode 动态工作流中的 `agent(name, persona)` **不会自动加载 `references/personas/*.md` 的 frontmatter，frontmatter 中的工具限制对工作流内创建的子 Agent 也不生效**。因此必须执行以下规范：

- **角色文件分工**：frontmatter 仅作为角色元数据；若另行安装为平台 Subagent，才用于 `.zcode/agents/` 发现。正文必须完整包含 `Mission`、职责边界、`Forbidden Actions`、`Output Contract`、`Stop Conditions` 与**模糊口径保守假设留痕规则**。
- **脚本剥离注入**：工作流脚本必须先用 `await files.read("${skillRoot}/references/personas/<role>.md")` 读取角色文件，剥离 frontmatter 后将完整正文传入 `agent(name, { system })`。
- **结构化 `Assignment` 派发**：`ask()` 中只传路径与结构化责任描述（`id`、`role`、`responsibility`、`inputs`、`outputs`、`forbidden`、`doneWhen`），不塞入大文件内容，让子 Agent 自行按需读取。
- **稳定责任命名**：子 Agent 名称采用可读且稳定的责任 ID（如 `定界·03A-L1a-catalog`、`ORCA建模·03A-L1a-catalog`、`审计-r1·03A-L1a-catalog`），既方便时间线追踪，也利于 ZCode `amend` 缓存命中。

### 2. 角色矩阵与模型分层策略

| 角色（`references/personas/`） | 覆盖关注点 | 绑定蓝图章节 | 独立性与写范围边界 | 推荐模型档位 |
| :--- | :--- | :--- | :--- | :--- |
| `scope-router` | S1 | `00` + `02C §1-2` | 只写 `00-scope.json`；记录 Program 基线；模糊边界采用保守切片留痕 | 旗舰高推理档 |
| `ooux-architect` | S2 / S3 | `01A` + `02C §5.3` | 只写 `01A-orca.json` 与 `.dbml` | 中高推理档 |
| `flow-modeler` | S2 / S3 | `01B` + `02C §3` | 只写 `01B-flow.json`；口径灰区必须写保守 resolution 并置 RESOLVED | 旗舰高推理档 |
| `ux-designer` | S2 | `01C` + `02C §4` | 只写 `01C-ux.json` 与 Salt 线框 | 经济快模型 |
| `spec-integrator` | S2 / S3 / S4 | `02A` + `02B` | 只写 `SPEC.md`、`task-dag.json`、`diagrams/` 与 `ASSETS.md` 自己那一行 | 标准或快模型 |
| `completeness-auditor` | S5 | `02A` 16 条 | 常规审计只写 `audit-report.json`；Fresh Final Reviewer 仅额外写 `REVIEW.md` | 旗舰高推理档 |
| `confirmer` | S5 | `02A` + 交叉审查 | 新上下文，只复现阻塞 Finding 证据，不修复 | 经济快模型 / 标准档 |
| `readiness-verifier` | S5 出口 | Readiness 两阶段 | Class A 写 Decision；Class B/C 只写 `REVIEW.md` 独立结论 | 旗舰高推理档 |
| `prototype-builder` | S2 原型 | `02C §5-6` | 只写 `prototype/` | 强编码模型 |
| `prototype-jtbd-tester` | S2 原型盲测 | `02C §5-6` + JTBD Schema | 零上下文隔离（不读 SPEC/契约），只写 `prototype/jtbd-blind-test.json` | 经济快模型 / 标准档 |
| `change-brief-author` | Class A | Change Brief Schema | 只写 `change-brief.json`，发现基线影响必须置 draft | 标准档 |
| `change-brief-reviewer` | Class A | Change Brief Schema | 独立上下文，仅回写 `classification_review` | 标准档 |

---

## 六、 契约体系与确定性硬门禁

### 1. 两层契约文件（模块内接力 vs 跨工作流交接）

| 契约层级 | 文件集合 | 核心职责 |
| :--- | :--- | :--- |
| **模块内中间契约**（`modules/<id>/`） | `00-scope.json`、`01A-orca.json`、`01B-flow.json`、`01C-ux.json`、`audit-report.json`、`task-dag.json` | 阶段间结构化接力与 Gate 0~3、TASK DAG 确定性校验输入。 |
| **模块内审查与规格**（`modules/<id>/`） | `SPEC.md`、`REVIEW.md`、可选 `prototype/` | 下游实现直接阅读的规格、独立审查结论与可交互原型。 |
| **跨工作流交接** | 项目根目录 `ASSETS.md` 的一行 | 只写资产名称、一句话说明、模块目录。下游先读看板，再进入模块目录读原文，不另建 Manifest。 |

### 2. 确定性硬门禁（零 Token 脚本拦截）

所有可由机器判定的规则全部下沉到 `scripts/validate_gates.py`（通过 `world.run` 退出码裁决，绝不用大模型口头“确认通过”）：

- **Gate 0（零环尺 + 阶段纯洁性 + 6 维拆解）**：先做 JSON Schema 实例校验（必填 `decompositionCheck`、`hardConstraints`、`mandatoryConcepts` 与编号化 `outOfScopeList`），再校验拓扑零环、未知依赖、内核出度为 0 且入度最高、路由因果顺序。
- **Gate 1A（三端归属尺 + 四类反例尺 + ABAC）**：Schema 实例校验通过后，检查金额/库存/唯一标识/状态字段 `L2_db_constraint` 非空；`READ_LIST` 声明 `rowScope`；`WRITE` 具备 4 类反例。
- **Gate 1B（漂移反证尺 + 专属命令尺 + 四维异常尺 + 覆盖配比）**：Schema 实例校验通过后（必填 `coverageProfile`、`forbiddenSideEffects`、`recovery`），检查持久化状态绑定写入命令、派生状态具计算公式、高敏命令覆盖四维故障切片、正反场景容量比达标、禁止裸 `recovery="N/A"`（须附 `>=8` 字 `recoveryReason`）、对象名与 `01A` 严格一致；所有 Question 必须为 `RESOLVED` 且 `resolution` 非空。
- **Gate 1C（全局导航铁律 + 容器合规尺 + 五态一冲突 + 概念挂账）**：Schema 实例校验通过后（必填 `conceptLedger` 与 `uniqueFacts`），检查一级菜单仅绑一等对象、破坏性/重度操作容器合规、7 项界面状态齐全、`00-scope.mandatoryConcepts` 中所有 `mustPreserveInUi=true` 项逐条挂账、单屏事实不重复呈现且无负向禁令违规。
- **Gate 3（审计一致性 + 结构化 N/A）**：Schema 实例校验确保每条审计项都有具体 `evidence`（拦截空泛占位词）；凡标注 `N/A` 必须填写四字段 `naChecklist`（禁止裸 N/A）；再校验 16 条完整覆盖、`overallStatus` 与各条结论及 `reworkTargets` 严格自洽。
- **TASK DAG / SPEC / ASSETS 门禁**：分别校验 `task-dag.json` 的依赖无环与写范围、`SPEC.md` 存在且含 TASK DAG 章节、`ASSETS.md` 已登记当前模块目录。
- **Readiness 阶段一（确定性计算）**：按 `00-scope.json` 实际启用的分线消费契约，校验基线一致性、S1–S5 证据、SPEC/REVIEW/TASK DAG/ASSETS、无未关闭 Question 与未处置 blocker，输出待签发的派生结果。
- **Gate 4（原型六态 + 反偷懒 `AL-01~04` + 覆盖率公开）**：校验边界 Seed Data 覆盖 4 类样本，原型源码包含 `ideal / emptyFirstUse / emptyNoMatch / loading / error / conflict409` 六个 Harness 状态标识，执行 `AL-01~04` 反偷懒扫描、剥离 `<details>` 后的主画布 `UX-LINT-02` 零黑话扫描与页面 SHA-256 指纹去重，并在 CLI 公开输出 `GATE 4 COVERAGE` 覆盖率指标。
- **Gate jtbd（零上下文原型盲测门禁）**：校验 `prototype/jtbd-blind-test.json` 的零上下文声明、每条任务卡的 3 步可达性（`clicksToReach <= 3`）、D6/D7/整页零复刻/角色隔离四项判尺、具体取证及 `overallStatus` 自洽。

---

## 七、 运行时 phase 注册表（R5 精确同步依据）

资源仓 `workflows/admin-module-design.dwf.ts` 中出现的每一个 `phase("...")` 都必须在下表精确出现；安装后对应目标项目 `.zcode/workflows/admin-module-design.dwf.ts`。阶段名变更时同步更新本注册表，禁止只用阶段前缀做子串匹配。

| phase 字面量 | 触发条件 | 职责 |
| :--- | :--- | :--- |
| `Class A: 起草 Change Brief 与独立分级确认` | `changeClass == "A"` | 轻量变更简报起草与独立分级确认 |
| `Class A: 两阶段 Readiness 签发` | `changeClass == "A"` | Class A 确定性计算与独立 Decision 签发 |
| `Stage 0 (S1): 定界、行走骨架与五维诊断 (scope-router + Gate 0)` | B/C 全量或 scope DCR | 定界、路由与 Gate 0 |
| `Stage 0 (S1): 复用已有定界并校验 Gate 0` | module DCR 局部重跑 | 复用已有 scope 并确定性校验 |
| `Stage 1a (S2/S3): OOUX 与 ORCA 矩阵建模 (ooux-architect + Gate 1A)` | 启用 01A 且 DCR 需要 | 对象词表与 ORCA 建模 |
| `Stage 1b (S2/S3): 01B 强流程与 01C 控盘交互并发推导` | 启用 01B 或 01C 且 DCR 需要 | 流程与交互并发推导 |
| `Stage 2 & 3 (S4/S5): 四层融合、TASK DAG 与 16 条交叉审查闭环` | B/C 必需 | 融合、TASK DAG、审计、复现与定向返工 |
| `Stage 4 (S5 出口): 两阶段 Readiness 签发` | B/C 必需 | 确定性计算与独立 Verifier 结论 |
| `Stage 5 (S2 原型): 六态可交互原型生成与 Gate 4 验收` | `ready && buildPrototype && run01C` | 六态原型、AL-01~04 与 Gate 4 覆盖率公开 |
| `Stage 5b (S2 原型盲测): 零上下文 JTBD 原型盲测与 Gate jtbd 验收` | `ready && buildPrototype && run01C` | 零上下文 JTBD 盲测、3 步可达与 D6/D7 闭环复验 |
