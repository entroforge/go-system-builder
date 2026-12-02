# L3 动态工作流设计

L3 定义工作流如何编排：每个局部阶段做什么、如何组织 Agent Team、如何交叉审查、如何返工，以及如何在人工闸口和失败后恢复。

L2 持有工作流声明（目的、适用性、完成契约）；L3 只持有编排。平台 API、journal、artifact、escalation 等机制由 [L4](../l4-mechanisms/README.md) 定义。

## 1. 术语

蓝图、ZCode 平台和代码原型使用同一套术语，映射如下。正文统一使用“局部阶段”和 `Phase`。

| 蓝图术语 | ZCode 平台 | 代码原型（迁移前） | 说明 |
| --- | --- | --- | --- |
| 局部阶段 Phase | `phase()` | `Stage` / `StageOutcome` | 工作流内部步骤，不是全局阶段 |
| 工作流 Workflow | run 的脚本 | `.dwf.ts` | 完成契约的载体 |
| 路由 Route | 脚本控制流 | `Route` / `RouteKind` | 局部阶段之间的跳转决策 |
| 重新验证 | 脚本控制流 | `fresh_s7` → `reverify` | 修复后的完整 Verify |
| 运行记录 | journal | 无 | 单次 run 的重放依据 |

S0–S11 只是关注点标签，映射见 [L2 权威关注点表](../l2-workflows/README.md#3-权威关注点表)。

## 2. 工作流目录

| 工作流 | 声明 | 编排 |
| --- | --- | --- |
| Program Design 场景套件 | [L2 索引](../l2-workflows/README.md#1-工作流目录) | [场景套件编排](L3-program-design-workflow.md) |
| Requirement Design | [L2 声明](../l2-workflows/L2-requirement-design-workflow.md) | [本层编排](L3-requirement-design-workflow.md) |
| Change Brief | [L2 声明](../l2-workflows/L2-change-brief.md) | [本层编排](L3-change-brief.md) |
| Implementation | [L2 声明](../l2-workflows/L2-implementation-workflow.md) | [本层编排](L3-implementation-workflow.md) |

工作流之间不共享 run、journal、会话或变量，只通过正式产物和 Manifest 交接。工作流不得嵌套调用；返工返回主会话，由人决定重开哪个工作流。

## 3. 局部阶段原则

- 每个工作流自行定义局部阶段，局部阶段可以循环、重试或跳过不适用步骤；
- 局部阶段必须满足 L2 的工作流完成契约，不能自行改变输出契约和覆盖关注点；
- `PhaseOutcome` 一类标签只用于工作流内部，不形成全局 `current_stage`；
- 跨工作流推进只判断前置工作流完成、关注点覆盖、基线一致和无 blocker。

## 4. 设计索引

| 主题 | 文档 |
| --- | --- |
| Program Design | [场景套件编排](L3-program-design-workflow.md) |
| Requirement Design | [REQ 精细化设计编排](L3-requirement-design-workflow.md) |
| Change Brief | [Class A 轻量设计前置编排](L3-change-brief.md) |
| Implementation | [实现、验证、修复与发布编排](L3-implementation-workflow.md) |
| Agent Team | [角色、Assignment 与独立性](L3-agent-team.md) |
| 交叉审查 | [Author / Reviewer / Confirmer](L3-cross-review.md) |
| 返工路由 | [工作流内部与跨工作流回退](L3-rework-routing.md) |
| 停顿恢复 | [escalation / hole / resume / amend](L3-pause-resume.md) |

## 5. 共同约束

1. 工作流是唯一编排入口。
2. 首期不引入 CLI、Hook 或自定义门禁引擎；守门的硬边界只有 Implementation 脚本内的 Readiness Gate phase。
3. 正式产物落盘，执行状态交给 ZCode journal。
4. 独立审查是默认路径，深度按 Change Class 和风险选择。
5. 所有循环有界，耗尽后返回真实未收敛结果。
6. 人工决定通过 escalation，不自动批准。
7. Readiness Decision 由确定性计算派生，由独立签发者背书。
8. hole 只用于拓扑未知，不能绕过完成契约、Readiness Gate 和人工闸口。
9. Finding、修复和阶段结论及时 `report` 或写入 artifact。
