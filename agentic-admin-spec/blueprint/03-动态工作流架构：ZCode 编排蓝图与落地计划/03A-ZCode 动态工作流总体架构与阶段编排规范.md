# 03A-ZCode 动态工作流总体架构与阶段编排规范

## 一、 体系定位与设计边界

### 1. 在多工作流工程体系中的卡位

在将大型软件设计与交付拆解为多条协作工作流的工程体系（如 `go-system-builder` 的 L1–L4 架构）中，`agentic-admin-spec` 并非一套孤立的流水线，而是**后台/中台业务域对其中两条核心设计工作流的深度领域特化**：

| 通用工程体系位置 | 覆盖关注点 | `agentic-admin-spec` 的领域增强职责 |
| :--- | :--- | :--- |
| **Requirement Design**（单 REQ 详细设计） | S1 需求锁定、S2 REQ 级设计、S3 契约、S4 任务规划、S5 文档验证 | 将通用的需求细化与契约设计，升级为后台专属的 **行走骨架定界（00）+ OOUX/ORCA（01A）+ Event Modeling/正交状态机（01B）+ Fiori Floorplans/五态一冲突（01C）**，并以 **16 条完备性审计 + 两阶段 Readiness 签发** 守住进入实现前的硬边界。 |
| **Prototype Design**（用户流与原型） | S2 用户流与可评审原型 | 将泛化的低保真原型，升级为 **容器定量路由 + SDUI 控件字典 + 组件白名单禁令 + 边界 Seed Data 与六态 Harness 调试浮窗（02C）**。 |

本仓库严格遵守 **“蓝图（Specification）与实现（Runtime）解耦”** 原则：
- **`blueprint/`（单一设计事实源）**：只沉淀方法论、工作流完成契约、编排拓扑、角色边界、交接 Manifest 与门禁逻辑，不混入具体运行脚本或业务模块产物。
- **`AGENTS.md`、`.zcode/`、`schemas/`、`scripts/`（运行时实现产物）**：作为蓝图的工程化载体；任何运行时规则修订必须先回溯并对齐本蓝图。

### 2. L2 工作流完成契约声明

为确保上下游工作流只通过正式产物和 Manifest 交接、不共享运行状态，后台模块设计工作流按统一完成契约声明如下：

| 声明项 | 规范定义 |
| :--- | :--- |
| **工作流标识** | `admin-module-design`（含可选的 `admin-prototype` 交付阶段） |
| **目的** | 将单个后台业务模块（REQ）的原始需求线性推导为经独立审计、可执行、带 TASK DAG 的工程规格与六态可交互原型；不重新发明项目级架构/UI 基线，不编写业务实现代码，不承担发布授权。 |
| **适用性** | `per REQ / per admin module`；Class B 与 Class C 适用；Class A 使用轻量 `Change Brief` 替代。 |
| **前置工作流** | `Program Assembly`（消费 `program-manifest.json`；无项目级基线时须显式声明“无项目级基线”，不得自行编造共享规范）。 |
| **输入** | `Program Manifest` 及其场景产物、目标模块需求与演进阶段（`L1-a`~`L3`）、变更分级建议、可选 `DCR (target: requirement)`。 |
| **输出** | `00/01A/01B/01C` 契约 JSON、`SPEC.md`、Diagram-as-Code 建模源码、`TASK DAG`、`audit-report.json`、`design-manifest.json`、`readiness-decision.json`，以及可选的 `prototype/` 与 `prototype-manifest.json`。 |
| **覆盖关注点** | `S1`（需求锁定与定界）、`S2`（后台对象/流程/交互与原型设计）、`S3`（DDL/API/权限与校验契约）、`S4`（无环 TASK DAG 与 `write_paths`）、`S5`（16 条交叉审查与 Readiness 签发）。 |
| **完成条件（`done_when`）** | 需求与未决 `Question` 经人明确锁定；Gate 0~1C 全绿；四层融合与 TASK DAG 无环；16 条交叉审查（含 Confirmer 复现与 Fresh Final Reviewer 终审）通过；`design-manifest.json` 版本链一致；独立 `Readiness Verifier` 签发 `ready`。 |
| **后继工作流** | `Implementation`（消费已签发且未 `stale` 的 `readiness-decision.json` 与 `design-manifest.json`）。 |

---

## 二、 变更分级路由（Change Class A / B / C）

遵循 **“治理强度与风险成比例”** 原则，严禁将所有后台变更一刀切地塞进全流程：

| 变更级别 | 典型后台场景 | 适用工作流路径 | 审查与验收深度 |
| :--- | :--- | :--- | :--- |
| **Class A：局部修正** | 列表文案/提示语修改、单表展示列顺序微调、不改变 API/DDL/权限/状态语义的缺陷修复 | 起草轻量 **`Change Brief`** → 独立 Reviewer 确认分级与影响范围 → 直接进入 `Implementation` | 跳过 `01A/01B/01C` 全套推导；若实现期发现实际改动了契约或状态机，必须中止并升级为 Class B/C。 |
| **Class B：受限功能** | 新增或改造单个后台模块（如 `L1-a 商品模块`、`订单退款模块`），不改变项目级基线 | 走完整 `admin-module-design` 流水线 → 签发 `Design Manifest` + `Readiness Decision` → `Implementation` | 完整 Gate 0~4 + 16 条交叉审查 + 两阶段 Readiness 签发。 |
| **Class C：基线变更** | 修改内核闭包实体（如 SPU/SKU 基础事实源）、变更 arc42 横切协议（Claim Check 上传/异步导出/统一审计）、或修改组件白名单与 Tokens 语义 | **必须由人确认** → 发出 `DCR (target: program)` → 重跑对应 Program 场景与 `Program Assembly`（标记受影响 REQ 为 `stale`）→ 再执行受影响模块的 `admin-module-design` | 完整三层审查（Reviewer + Confirmer + Fresh Final Reviewer）+ 跨 REQ 漂移重签。 |

---

## 三、 总体架构与 ZCode 原生运行时契约

### 1. 三层运行时载体与 `workflow-kit` 构建内联模式

基于 [ZCode 动态工作流](https://zcode.z.ai/cn/docs/workflow) 与 [ZCode 子智能体](https://zcode.z.ai/cn/docs/subagents) 的原生能力，运行时按三层组织：

1. **全局铁律层（`AGENTS.md`）**：存放演进台阶、单向闭包、派生状态禁令、UI 负向禁令与门禁校验命令，默认注入各上下文。
2. **专职角色层（`.zcode/agents/*.md`）**：按双重身份规范编写各角色文件（见第五节），同时服务平台 Subagent 与工作流 Persona。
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

## 四、 端到端工作流编排规范（含原生 `Escalation` 与 `DCR` 回退）

### 1. 标准编排拓扑（与 `admin-module-design.dwf.ts` 执行链路一一对应）

```mermaid
flowchart TD
    START(["启动工作流<br/>输入 args: moduleId, reqId, stage, changeClass, requirement, dcrPath..."]) --> ROUTE{"changeClass == 'A' ?"}

    %% ================= Class A 快速通道 =================
    subgraph CLASS_A["分支 1：Class A 局部修正快速通道"]
        direction TB
        A1["变更简报·moduleId (scope-router)<br/>产出 change-brief.json"] --> A2["分级确认·moduleId (completeness-auditor)<br/>独立背书 confirmed / rejected"]
        A2 --> A3{"Gate readiness (Class A)<br/>world.run 确定性计算"}
        A3 -->|失败| A_ERR(["中止并报错"])
        A3 -->|通过| A4["准入签发·moduleId (readiness-verifier)<br/>签发 readiness-decision.json"]
        A4 --> A_OUT(["发布 Change Brief + Readiness 卡片并 return"])
    end

    ROUTE -->|是| A1

    %% ================= Class B/C 完整流水线 =================
    subgraph CLASS_BC["分支 2：Class B / C 完整后台设计流水线 (S1 ~ S5)"]
        direction TB
        S0["Stage 0 (S1): 定界·moduleId (scope-router)<br/>产出 00-scope.json（需锁需求时原生 Escalation）"] --> G0{"Gate 0 (零环 + 不做清单)<br/>失败自动修复 ≤2 次"}
        G0 -->|超限| FAIL_STOP(["熔断中止并回报主对话"])
        G0 -->|PASS| CHK1A{"run01A ?"}

        CHK1A -->|是| S1A["Stage 1a (S2/S3): ORCA建模·moduleId (ooux-architect)<br/>产出 01A-orca.json（锁全模块词表）"]
        S1A --> G1A{"Gate 1A (L2约束 + 四反例 + ABAC)<br/>失败自动修复 ≤2 次"}
        G1A -->|超限| FAIL_STOP
        G1A -->|PASS| PAR_START(("Stage 1b 并发<br/>Promise.all"))
        CHK1A -->|否| PAR_START

        subgraph STAGE1B["Stage 1b: 01B 与 01C 并发推导"]
            direction LR
            S1B["流程建模·moduleId (flow-modeler)<br/>产出 01B-flow.json<br/>遇 OPEN Question 原生 Escalation（不阻塞 01C）"] --> G1B{"Gate 1B (零未决问题)<br/>失败自动修复 ≤2 次"}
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
            S2["Stage 2 (S4): 跨线融合·moduleId (spec-integrator)<br/>产出 SPEC.md + diagrams/ + TASK DAG + design-manifest.json"] --> S3["Stage 3 (S5): 审计-rN·moduleId (completeness-auditor, 只读)<br/>16 条审计 → audit-report.json"]
            S3 --> G3{"Gate 3 审计报告自洽？"}
            G3 -->|否| FAIL_STOP
            G3 -->|是| AUD_CHK{"overallStatus == PASS ?"}
            AUD_CHK -->|FAIL 且超返工上限| FAIL_STOP
            AUD_CHK -->|FAIL 且未超限| CONF["复核-rN·moduleId (confirmer, 只读)<br/>独立复现 verified / unconfirmed 剔除误报"]
            CONF --> ACT_CHK{"存在 verified 缺陷 ?"}
            ACT_CHK -->|是| REWORK["并行定向修复: 修复-rN·role·moduleId<br/>仅重跑出问题的分线角色"]
            REWORK --> S2
        end

        AUD_CHK -->|PASS| FRESH["Fresh Final Reviewer: 终审·moduleId<br/>全新独立上下文最终背书"]
        ACT_CHK -->|否（全为误报）| FRESH
        FRESH -->|FAIL| FAIL_STOP
        FRESH -->|PASS| R1{"Stage 4 (S5 出口): Gate readiness<br/>world.run 确定性计算（含基线 stale 检测）"}
        R1 -->|未就绪 / stale| FAIL_STOP
        R1 -->|ready| R2["准入签发·moduleId (readiness-verifier)<br/>核对独立性与证据 → 签发 readiness-decision.json"]
        R2 --> PUB_SPEC["artifact.file 发布<br/>SPEC.md + design-manifest + readiness-decision"]
        PUB_SPEC --> CHK_PROTO{"buildPrototype && ready ?"}

        CHK_PROTO -->|否| BC_OUT(["完成并 return → 下游 Implementation"])
        CHK_PROTO -->|是| S5["Stage 5 (S2): 原型构建·moduleId (prototype-builder)<br/>产出 seed-data.json + 六态原型 + prototype-manifest.json"]
        S5 --> G4{"Gate 4 (六态浮窗 + 边界样本)<br/>失败自动修复 ≤2 次"}
        G4 -->|超限| FAIL_STOP
        G4 -->|PASS| PUB_PROTO["artifact.file 发布原型为主产物"] --> BC_OUT
    end

    ROUTE -->|否 (B / C)| S0
```

### 2. 关键编排设计决策

1. **用原生 `Escalation` 处理工作流内人工澄清，而非一遇问题就整条中断**：
   - 在 `Stage 0`（需求锁定）与 `Stage 1b`（`01B` Example Mapping 出现 `OPEN Question`）中，子 Agent 通过原生 `Escalation` 向主会话提问并附上问题、证据与影响；**仅当前子 Agent 暂停，另一路并发的 `ux-designer (01C)` 继续执行**，主会话通过 `ResolveWorkflowQuestion` 给出明确决定后无缝续跑。
   - **区分 `Escalation` 与 `hole`**：只有用户能回答的业务口径/授权走 `Escalation`；`hole()` 仅用于真正未知的后续工作流拓扑。
   - 若组织希望把“需求调研与推导”与“融合审计与原型”拆为跨天异步审批，也允许通过同一套中间契约 JSON 保留两段式入口，但交接边界仍由 Manifest 约束。
2. **坚持 `01A → (01B ∥ 01C)` 因果顺序**：先由 `01A` 锁定全模块唯一的对象、字段与权限词表，再并行推进 `01B` 和 `01C`，彻底杜绝上下游命名漂移。
3. **补齐 `S4 Plan Tasks`**：Stage 2 融合除产出四层规格书（DDL / API / 页面原型 / 测试用例）外，必须显式产出无环的 `TASK DAG`（每个 TASK 包含 `id`、`role`、`depends_on`、`write_paths`、`check_profile`），直接对接下游 `Implementation` 的并行 Worktree 构建与多 REQ 写冲突检查。
4. **交叉审查三层分工（Reviewer → Confirmer → Fresh Final Reviewer）**：
   - `completeness-auditor` 在独立只读上下文中逐条核验 16 条审计清单并输出 `audit-report.json`；
   - 对阻塞级 `FAIL`（如并发锁缺失、派生状态误落库），由新上下文的 **`Confirmer`** 仅做证据复现（标注 `verified` / `unconfirmed`，不修复、不静默删除误报）；
   - 经确认的缺陷按 `reworkTargets` 并发定向重跑对应分线角色（上限 `maxReworkRounds = 2`，超限熔断交人）；
   - 修订完成后，由从未看过早期稿件的 **`Fresh Final Reviewer`** 做终审，并在 Manifest 中记录 `reviewer_assignment` 证明独立性。
5. **Readiness 两阶段签发（作者不自证）**：
   - **阶段一（确定性计算）**：由 `scripts/validate_gates.py` 在零模型参与下计算前置版本一致性、Gate 0~4 结果、S1–S5 覆盖证据与 blocker，派生 `ready / not_ready / blocked / stale`。
   - **阶段二（独立签发）**：由独立上下文的 **`Readiness Verifier`**（不得是本模块任何设计作者）核对证据真实性、独立性记录与 `Change Class` 匹配度后签发 `readiness-decision.json`。
6. **消费 `DCR` 与漂移传播**：
   - 收到 `target: requirement` 的 DCR 时，仅重跑受影响的局部阶段（如只重修 `01B` 或 `01C`），随后重新完成融合、交叉审查与 Readiness 签发，生成新版本 `design-manifest.json` 并记录 `supersedes` 与 `change_request_id`（保留历史版本）。
   - 若推导中发现项目级共享基线（内核闭包对象、arc42 横切协议或组件库）存在缺口，不擅自在单模块内私自打补丁，而是写入 `target: program` 的 DCR 并标记本模块等待基线升版；上游基线升版后，受影响模块的 `readiness-decision.json` 自动标记为 `stale`。

---

## 五、 专职子智能体、Persona 双重身份与 Assignment 契约

### 1. `.zcode/agents/<role>.md` 的双重身份与注入铁律

ZCode 动态工作流中的 `agent(name, persona)` **不会自动加载 `.zcode/agents/*.md` 的 frontmatter，frontmatter 中的工具限制对工作流内创建的子 Agent 也不生效**。因此必须执行以下规范：

- **角色文件分工**：frontmatter 仅服务 ZCode 平台原生 subagent 发现；正文必须完整包含 `Mission`、职责边界、`Forbidden Actions`、`Output Contract`、`Stop Conditions` 以及 **`Escalation` 规则**（明确遇到不可能通过的检查、冲突指令或业务口径灰区时必须 escalate，严禁伪造结果）。
- **脚本剥离注入**：工作流脚本必须先用 `await files.read(".zcode/agents/<role>.md")` 读取角色文件，剥离 frontmatter 后将完整正文传入 `agent(name, { system })`。
- **结构化 `Assignment` 派发**：`ask()` 中只传路径与结构化责任描述（`id`、`role`、`responsibility`、`inputs`、`outputs`、`forbidden`、`doneWhen`），不塞入大文件内容，让子 Agent 自行按需读取。
- **稳定责任命名**：子 Agent 名称采用可读且稳定的责任 ID（如 `定界·03A-L1a-catalog`、`ORCA建模·03A-L1a-catalog`、`审计-r1·03A-L1a-catalog`），既方便时间线追踪，也利于 ZCode `amend` 缓存命中。

### 2. 角色矩阵与模型分层策略

| 角色（`.zcode/agents/`） | 覆盖关注点 | 绑定蓝图章节 | 独立性与写范围边界 | 推荐模型档位 |
| :--- | :--- | :--- | :--- | :--- |
| `scope-router` | S1 | `00` + `02C §1-2` | 只写 `00-scope.json`；需锁需求时 escalate | 旗舰高推理档 |
| `ooux-architect` | S2 / S3 | `01A` + `02C §5.3` | 只写 `01A-orca.json` 与 `.dbml` | 中高推理档 |
| `flow-modeler` | S2 / S3 | `01B` + `02C §3` | 只写 `01B-flow.json`；遇 `OPEN Question` escalate | 旗舰高推理档 |
| `ux-designer` | S2 | `01C` + `02C §4` | 只写 `01C-ux.json` 与 Salt 线框 | 经济快模型 |
| `spec-integrator` | S2 / S3 / S4 | `02A` + `02B` | 只写 `SPEC.md`、`diagrams/` 与 `TASK DAG` | 标准或快模型 |
| `completeness-auditor` | S5 | `02A` 16 条 | **严格只读业务产物**，只写 `audit-report.json` | 旗舰高推理档 |
| `confirmer` | S5 | `02A` + 交叉审查 | 新上下文，只复现阻塞 Finding 证据，不修复 | 经济快模型 / 标准档 |
| `readiness-verifier` | S5 出口 | Readiness 两阶段 | **严格独立于所有作者**，只核对证据并签发 Decision | 旗舰高推理档 |
| `prototype-builder` | S2 原型 | `02C §5-6` | 只写 `prototype/` 与 `prototype-manifest.json` | 强编码模型 |

---

## 六、 契约体系与确定性硬门禁

### 1. 两层契约文件（模块内接力 vs 跨工作流交接）

| 契约层级 | 文件集合 | 核心职责 |
| :--- | :--- | :--- |
| **模块内中间契约**（`modules/<id>/`） | `00-scope.json`、`01A-orca.json`、`01B-flow.json`、`01C-ux.json`、`audit-report.json` | 阶段间结构化接力与 Gate 0~3 确定性校验输入。 |
| **跨工作流交接契约**（`docs/handoff/`） | `design-manifest.json`、`readiness-decision.json`、`prototype-manifest.json`、`change-briefs/<id>.json`、`design-change-requests/DCR-<id>.json` | 统一记录 `schema_version`、`workflow_version`、上游版本链、`covers`、`tasks`、`reviewer_assignment`、`supersedes` 与 `change_request_id`，作为与上游 Program 层及下游 Implementation 层的唯一接口。 |

### 2. 确定性硬门禁（零 Token 脚本拦截）

所有可由机器判定的规则全部下沉到 `scripts/validate_gates.py`（通过 `world.run` 退出码裁决，绝不用大模型口头“确认通过”）：

- **Gate 0（零环尺 + 阶段纯洁性）**：拓扑排序校验 `entitiesDependencyGraph` 零环、内核实体出度为 0、`outOfScopeList` 非空。
- **Gate 1A（三端归属尺 + 四类反例尺 + ABAC）**：金额/库存/唯一标识/状态字段 `L2_db_constraint` 非空；`READ_LIST` 声明 `rowScope`；`WRITE` 具备 4 类反例。
- **Gate 1B（漂移反证尺 + 专属命令尺 + 四维异常尺 + 口径一致）**：持久化状态绑定写入命令、派生状态具计算公式、高敏命令覆盖四维故障切片、对象名与 `01A` 严格一致。
- **Gate 1C（全局导航铁律 + 容器合规尺 + 五态一冲突）**：一级菜单仅绑一等对象、破坏性/重度操作容器合规、7 项界面状态齐全且无负向禁令违规。
- **Gate 3（审计一致性）**：16 条审计项完整覆盖 `1..16`，`overallStatus` 与各条结论及 `reworkTargets` 严格自洽。
- **Readiness 阶段一（确定性计算）**：校验上游 `Program Manifest` 版本一致性、S1–S5 证据路径存在、TASK DAG 无环且 `write_paths` 完整、无未关闭 `Question` 与未处置 blocker，输出待签发的派生结果。
- **Gate 4（原型六态与白名单净度）**：校验边界 Seed Data 覆盖 4 类样本（`normal` / `overflow` / `derivedState` / `maskedPii`）、六态调试浮窗标识齐全且源码无负向禁令违规。
