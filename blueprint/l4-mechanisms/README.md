# L4 ZCode 原生机制

本层定义各独立专精工作流共同使用的底层机制：run/journal、资产看板、工作流完成边界、子 Agent、Escalation、artifact、`world.run` 与治理。L3 负责说明何时及为什么编排这些机制；L4 不重复定义具体工作流目标。

## 机制索引

| 机制 | 负责的问题 | 文档 |
| --- | --- | --- |
| 资产看板 | 工作流收尾时把本次目录登记成 `ASSETS.md` 的一行；不登记，下游就找不到 | [资产看板](L4-asset-board.md) |
| Workflow Completion | 工作流完成边界、目录级审查就绪、变更传播与并发写隔离 | [Completion](L4-workflow-completion.md) |
| Workflow Runtime | run 生命周期、journal 重放、副作用幂等、resume、amend | [Runtime](L4-workflow-runtime.md) |
| Workflow Routing Kit | 纯 TS 路由核心与 `.dwf.ts` 作者期构建内联工具（`build.py --check`） | [Routing Kit](L4-workflow-routing-kit.md) |
| Subagent Persona | `.zcode/agents/*.md` 双重身份、剥离注入、Assignment 与独立性 | [Subagent](L4-subagent-personas.md) |
| Escalation | 人工拍板（如提单审批、高危变更、发布授权）如何暂停和继续 | [Escalation](L4-escalation-human-gate.md) |
| Artifact 与 Report | 进度汇报、中间发现、交付卡片与失败 salvaging | [Artifact](L4-artifacts-reporting.md) |
| world.run 与 Worktree | 零 Token 确定性门禁检查、隔离分支开发与串行集成 | [world.run](L4-world-run-worktree.md) |
| Governance | 观测、评测、安全边界、成本分级与横切关注点矩阵 | [Governance](L4-governance.md) |

## 共同边界

- 工作流执行状态由 ZCode run/journal 管理；长期工程事实由各资产目录中的真实文件表达，由根目录 `ASSETS.md` 索引，不再维护跨工作流 JSON Manifest 层。
- 每个工作流收尾必须通过 `world.run` 调用 `tools/asset_board.py register` 登记本次目录；不登记则工作流未完成，下游不翻仓库猜路径。
- 子 Agent 负责开放的专业工作和可逆写；`world.run` 负责可判定的确定性门禁与不可重复外部副作用。
- 不可重复副作用（如幂等提单、Git 集成）必须按确定性幂等键先查后建、及时回写进度，恢复时缺失标记当作未知。
- 人工决定通过原生 `Escalation` 或平台 PR/MR 审批完成，不通过脚本自动批准。
- 所有循环有界，所有重要中间结果及时同步调用 `report()`。
- 变更按 Class A/B/C 与 Issue 难度档位（T1–T4）匹配治理深度，不套用一刀切的重流程。
- 治理以结构化 `report`、资产目录审查短说明与 PR/MR 执行轨迹承载，不新建独立外部状态机。
