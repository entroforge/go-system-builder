# L2 工作流目录、关注点与变更分级

L2 按“一条工作流一份文档”组织，并持有三类权威定义：工作流目录、交付关注点表和变更分级。工作流是执行和完成的基本单位；S0–S11 只是关注点标签，不是全局阶段游标。

## 1. 工作流目录

| 工作流 | 覆盖关注点 | 文档 | 正式出口 |
| --- | --- | --- | --- |
| Program Charter | S0 项目意图 | [Program Charter](L2-program-charter.md) | Charter Manifest |
| Architecture Baseline | S2 项目级架构 | [Architecture Baseline](L2-architecture-baseline.md) | Architecture Manifest |
| UI Design System | S2/S6 UI 基线与组件库 | [UI Design System](L2-ui-design-system.md) | UI Manifest |
| Prototype Design | S2 用户流与原型 | [Prototype Design](L2-prototype-design.md) | Prototype Manifest |
| Shared Contracts | S3 共享契约 | [Shared Contracts](L2-shared-contracts.md) | Shared Contract Manifest |
| REQ Portfolio | S0/S4 REQ 组合 | [REQ Portfolio](L2-req-portfolio.md) | Portfolio Manifest |
| Program Assembly | S5 跨场景一致性 | [Program Assembly](L2-program-assembly.md) | Program Manifest |
| Requirement Design | S1–S5 单 REQ | [Requirement Design](L2-requirement-design-workflow.md) | Design Manifest + Readiness Decision |
| Change Brief | S1/S3 引用（Class A） | [Change Brief](L2-change-brief.md) | Change Brief + Readiness Decision |
| Implementation | S6–S11 | [Implementation](L2-implementation-workflow.md) | Implementation Manifest + 交付结论 |

共 10 条工作流：Program Design 场景套件 7 条，Requirement Design、Change Brief、Implementation 各 1 条。

## 2. 工作流依赖

```mermaid
flowchart TD
    C[Program Charter] --> A[Architecture Baseline]
    C --> U[UI Design System]
    C --> S[Shared Contracts]
    U --> P[Prototype Design]
    A --> P
    A --> R[REQ Portfolio]
    U --> R
    P --> R
    S --> R
    C --> R
    R --> ASM[Program Assembly]
    A --> ASM
    U --> ASM
    P --> ASM
    S --> ASM
    ASM --> PM[Program Manifest]
    PM --> RD[Requirement Design]
    PM --> CB[Change Brief]
    RD --> DM[Design Manifest + Readiness Decision]
    CB --> DM2[Change Brief + Readiness Decision]
    DM --> IW[Implementation]
    DM2 --> IW
```

## 3. 权威关注点表

本表是 S0–S11 与工作流、证据的唯一映射。[L4 Workflow Completion](../l4-mechanisms/L4-workflow-completion.md) 和所有工作流声明都引用本表，不另行定义。

| 标签 | 关注点 | 主责工作流 / 局部阶段 | 协同 | 完成证据 |
| --- | --- | --- | --- | --- |
| S0 | 项目意图与需求来源 | Program Charter；REQ Portfolio | — | 人确认的 Charter；批准的 REQ 候选 |
| S1 | 单 REQ 需求锁定 | Requirement Design / Frame Requirement | — | 人明确锁定的 REQ |
| S2 | 架构与设计 | Architecture Baseline（项目级）；Requirement Design / Shape Design（REQ 级） | UI Design System、Prototype Design | 独立设计审查 |
| S3 | 契约 | Shared Contracts（共享）；Requirement Design / Fix Contracts（REQ 级） | — | 契约审查 |
| S4 | 任务规划 | REQ Portfolio（组合）；Requirement Design / Plan Tasks（TASK） | — | DAG 可执行性检查 |
| S5 | 文档验证 | Requirement Design / Verify Design Package；Program Assembly（跨场景） | — | 独立审查 + Readiness 签发 |
| S6 | 实现 | Implementation / Build | UI Design System（授权组件库） | 构建、测试、集成结果 |
| S7 | 独立验证 | Implementation / Verify | — | Reviewer 结论、复现证据 |
| S8 | 调查 | Implementation / Investigate | — | 因果证据 |
| S9 | 修复 | Implementation / Repair | — | Targeted 复验 |
| S10 | 验收与审计 | Implementation / Accept & Audit | — | 验收结论、审计 |
| S11 | 发布决定 | Implementation / Human Release | — | 人工处置 |

S0–S11 只用于覆盖检查、追溯审计和角色选择；不用于维护全局 `current_stage`、要求每个变更机械走完、替代工作流完成契约或跨工作流调度。

## 4. 变更分级

不是每个变更都需要全部工作流。变更分三级，决定适用工作流组合和审查深度。

| 级别 | 定义 | 适用工作流组合 | 审查深度 |
| --- | --- | --- | --- |
| **Class A 局部修正** | 不改变需求语义、契约、架构或共享基线；影响范围限定在单模块或文档。例如 Bug 修复、重构、文案、样式微调 | Change Brief → Implementation | Verify 覆盖受影响范围；Accept & Audit 简化为变更验收 |
| **Class B 受限功能** | 新增或修改单个 REQ 范围内的行为，不改变项目级基线 | Requirement Design → Implementation | 完整 Verify；完整 Accept & Audit |
| **Class C 基线变更** | 改变项目级架构、共享契约、UI 设计系统、REQ 组合，或引入新 REQ | 相关 Program 场景 → Program Assembly → Requirement Design → Implementation | 完整 Verify；完整 Accept & Audit；Human Release |

### 4.1 Change Brief

Class A 不走完整 Requirement Design，而是运行 [Change Brief 工作流](L2-change-brief.md)。它由 Architect 起草，独立 Reviewer 确认分级和影响范围，Readiness Verifier 签发后才能进入 Implementation。Change Brief 的 Manifest 结构见 [L4 Handoff Manifest](../l4-mechanisms/L4-handoff-manifest.md#5-change-brief)。

### 4.2 分级判定

- 主会话提出分级建议，Architect 在 Change Brief 或 Design Manifest 中确认；
- Class C 必须由人确认；
- 分级错误（把 C 当作 A 或 B）是流程 Finding，由 Reviewer 记录并触发 DCR；
- Change Class 写入 Readiness Decision。

### 4.3 组件库变更

UI Design System 授权生成的组件库属于 Program 交付：

- 新增组件且不改变已有组件 API：按 Class B；
- 修改或删除已有组件 API、Tokens 语义：按 Class C，DCR `program_scenario = ui-design-system`。

## 5. 工作流声明模板

每份工作流文档必须按以下结构编写。这是 Workflow Completion Contract 在 L2 的载体。

| 章节 | 必须回答 |
| --- | --- |
| 目的 | 为什么存在，不做什么 |
| 适用性 | `always` / `project.has_ui` / `per REQ` / `only after readiness` 等条件 |
| 前置工作流 | `depends_on` |
| 输入 | 精确位置和用途 |
| 输出 | 正式产物及目标状态 |
| 覆盖关注点 | 引用第 3 节的 S 标签 |
| 完成条件 | 可验证的 `done_when` |
| 完成证据 | 证明完成的产物、审查和人工决定 |
| 审查要求 | 谁审、审什么、独立性要求 |
| 局部阶段 | 名称、覆盖标签和产物；编排细节放 L3 |
| 返工路由 | 本工作流内部的回退 |
| 后继 | 正常下一步 |

L2 只持有声明（What / Why / 完成契约）；L3 持有编排（How / Who）。同一事实只在一层定义。

## 6. 工作流完成与 Readiness

工作流按完成契约判断是否完成。进入下一工作流前必须通过 Readiness：

```text
前置工作流完成
+ 必要关注点覆盖
+ 产物与证据有效
+ 基线版本一致
+ 无 blocker
= 可以进入下一工作流
```

Readiness Decision 是确定性计算的派生结果，由独立签发者背书，不是 Architect 手写的状态。签发机制见 [L4 Workflow Completion](../l4-mechanisms/L4-workflow-completion.md)。

## 7. 共同边界

- 工作流之间只通过正式产物和 Manifest 交接，不共享运行状态；
- Program Assembly 是 Program Manifest 的唯一汇总入口；
- Requirement Design 消费 Program Manifest，不重复发明项目级基线；
- Implementation 消费 Design Manifest 或 Change Brief，不重新解释需求或设计；
- 适用工作流不能跳过，不适用工作流必须记录原因；
- 单次执行状态由 ZCode journal 管理，人工决定通过 escalation；
- 具体编排见 [L3 工作流](../l3-workflows/README.md)，平台机制见 [L4 原生机制](../l4-mechanisms/README.md)。
