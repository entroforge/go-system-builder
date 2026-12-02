# L4 ZCode 原生机制

本层定义动态工作流共同使用的机制：run/journal、子 Agent、Manifest、工作流完成与 Readiness、artifact、escalation、`world.run`、Git worktree，以及观测、评测、安全与成本治理。L3 负责说明何时、为什么使用这些机制；L4 不重复定义工作流目标。

## 机制索引

| 机制 | 负责的问题 | 文档 |
| --- | --- | --- |
| Workflow Runtime | run 生命周期、journal 重放、副作用幂等、resume、amend | [Runtime](L4-workflow-runtime.md) |
| Workflow Completion | 完成契约、Readiness 两阶段签发、变更分级、漂移传播、多 REQ 并发 | [Completion](L4-workflow-completion.md) |
| Handoff Manifest | Scenario、Program、Design、Change Brief、Readiness、Implementation、DCR 的结构与版本链 | [Manifest](L4-handoff-manifest.md) |
| Workflow Routing Kit | 局部阶段路由、有界循环和跨工作流 DCR 的作者工具 | [Routing Kit](L4-workflow-routing-kit.md) |
| Subagent Persona | 角色文件双重身份、Assignment、独立性 | [Subagent](L4-subagent-personas.md) |
| Escalation | 人工决定如何暂停和继续 | [Escalation](L4-escalation-human-gate.md) |
| Artifact 与 Report | 进度、发现、交付物和失败 salvaging | [Artifact](L4-artifacts-reporting.md) |
| world.run 与 Worktree | 确定性检查、隔离开发和集成 | [world.run](L4-world-run-worktree.md) |
| Governance | 观测、评测、安全、成本和横切关注点 | [Governance](L4-governance.md) |

## 共同边界

- 首期不实现自定义 CLI、Hook、状态机或门禁引擎；唯一的硬边界是 Implementation 脚本内的 Readiness Gate phase。
- 工作流执行状态由 ZCode run/journal 管理；工程事实由正式文件和 Manifest 表达。
- 子 Agent 负责开放的专业工作和可逆写；`world.run` 负责可判定命令和不可重复副作用。
- 不可重复副作用必须幂等化，恢复时缺失标记当作未知。
- 人工决定通过 escalation，不通过脚本自动批准；escalation 带责任人和期望响应时间。
- 所有循环有界，所有重要中间结果及时 `report`。
- 多个工作流只通过 Manifest 交接，不共享运行状态；Manifest 记录消费的上游版本和 `workflow_version`。
- Readiness Decision 由确定性计算派生，由独立 Readiness Verifier 签发；Architect 不参与。
- 变更按 Change Class 决定适用工作流组合和审查深度。
- 治理以 Run Summary、Manifest 字段和 Reviewer 检查承载，不新建独立系统。

## 阅读方式

先读 L3 的具体工作流，再按需进入本层。研究开工资格时，先看 L3 的 Readiness Gate，再看 Workflow Completion；研究失败恢复时，先看 L3 的停顿设计，再看 Runtime 的副作用分级。
