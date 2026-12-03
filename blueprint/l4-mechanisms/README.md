# L4 横切协作机制与 ZCode 平台底座

本层沉淀所有 [L3 动态工作流](../l3-workflows/README.md) 共同复用的**两类底层能力**：第一组是跨工作流共享的**通用协作与治理机制**（角色与 Skill 挂载、交叉审查、返工路由与 DCR、停顿恢复）；第二组是承载这些机制的 **ZCode 平台原生原语与基础设施**（资产看板、Run/Journal、Routing Kit、Persona、Escalation、Artifact、`world.run` 与 Worktree）。

L3 以具体 Workflow 为主心骨讲透业务编排，L4 不重复定义具体业务工作流目标，而是为所有 L3 Workflow 提供统一的机制标准与平台支撑。

## 1. 跨工作流通用协作机制

| 机制 | 解决的核心问题 | 文档 |
| --- | --- | --- |
| **Agent Team 与 Skill 挂载** | 全域角色目录、`Role + Mounted Skills + Deterministic Gate` 三层守门、Assignment 契约与 ZCode 跨会话直连边界 | [L4-agent-team.md](L4-agent-team.md) |
| **交叉审查与 T4 专项审计** | 设计层 `Author → Reviewer → Confirmer → Triage → Fresh Final Reviewer` 拓扑、Finding Schema 与执行层 T4 安全/迁移审计清单 | [L4-cross-review.md](L4-cross-review.md) |
| **返工路由与 DCR 回流** | 设计层与执行层完整路由矩阵、2 轮熔断与有界循环常量、标准化 DCR 落盘与精准重入协议 | [L4-rework-routing.md](L4-rework-routing.md) |
| **停顿、人工闸口与恢复** | 7 个人工闸口的运行时承载、Worktree/热环境/跨会话/幂等提单中断恢复、`hole()` 治理与缓存友好规范 | [L4-pause-resume.md](L4-pause-resume.md) |

## 2. ZCode 平台原语与基础设施

| 机制 | 解决的核心问题 | 文档 |
| --- | --- | --- |
| **资产看板** | 设计层工作流收尾将产出目录登记为根目录 `ASSETS.md` 的一行，作为跨工作流唯一索引 | [L4-asset-board.md](L4-asset-board.md) |
| **Workflow Completion** | 工作流完成边界、目录级审查就绪、变更传播与并发写隔离 | [L4-workflow-completion.md](L4-workflow-completion.md) |
| **Workflow Runtime** | run 生命周期、journal 重放、副作用幂等、resume、amend、会话启动与审批边界 | [L4-workflow-runtime.md](L4-workflow-runtime.md) |
| **Workflow Routing Kit** | 纯 TS 路由核心与 `.dwf.ts` 作者期构建内联工具（`build.py --check`） | [L4-workflow-routing-kit.md](L4-workflow-routing-kit.md) |
| **Subagent 与 Persona 承载** | `.zcode/agents/*.md` 双重身份、frontmatter 剥离注入、Skill 挂载加载与跨会话边界 | [L4-subagent-personas.md](L4-subagent-personas.md) |
| **Escalation** | 工作流内人工拍板（范围锁定、Class C 基线变更等）如何暂停与继续 | [L4-escalation-human-gate.md](L4-escalation-human-gate.md) |
| **Artifact 与 Report** | 进度汇报、中间发现即时落盘、交付卡片与失败 salvaging | [L4-artifacts-reporting.md](L4-artifacts-reporting.md) |
| **world.run 与 Worktree** | 零 Token 确定性门禁检查、隔离 Worktree 分支开发与串行合流 | [L4-world-run-worktree.md](L4-world-run-worktree.md) |
| **Governance** | 观测、评测、安全边界、Class A/B/C 成本分级与横切关注点矩阵 | [L4-governance.md](L4-governance.md) |

## 3. 共同底座边界

- **状态与事实分离**：单次运行进度由 ZCode run/journal 管理；设计层长期事实由 `docs/` 与 `ASSETS.md` 表达，执行层黑盒测试由 `tests/` 与 `tests/FLOWS.md` 索引。
- **规范 Skill 化 + 脚本兜底**：命名、目录、索引、防越界与提速规范沉淀为高密度 Skill 强制挂载至角色抽象，并由 `world.run` 零 Token 脚本硬拦截。
- **副作用幂等与人工把关**：不可重复外部副作用（如远端提单）必须按 `plan_key` 先查后建并逐条回写；Class C 破坏性基线变更、测试安全红线与 T4 高危合并须经人工明确批准。
- **所有循环有界且由脚本计数**：设计审查上限 2 轮、Builder↔Tester 直连上限 2 轮、Post-Investigator 修复上限 2 轮、PR CI 原地修复上限 3 轮，所有中间发现即时 `report()`。
