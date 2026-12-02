# L3 动态工作流编排总纲

L3 回答工作流在运行时如何编排：如何组织专职子智能体、如何做独立交叉审查、如何处理返工回流，以及如何在人工闸口与异常中断后安全恢复。

本层遵循**“形散而神不散”**原则：每个专精工作流的具体阶段拓扑与门禁细节保留在其自身目录的蓝图中，本层只维护跨工作流共享的协作范式与编排约束；平台原语与资产看板机制由 [L4](../l4-mechanisms/README.md) 定义。

## 1. 术语

| 蓝图术语 | ZCode 平台 | 说明 |
| --- | --- | --- |
| 局部阶段 Phase | `phase()` | 单个工作流内部的步骤，不是全局阶段游标 |
| 工作流 Workflow | `.dwf.ts` 脚本 | 独立专业域的编排入口 |
| 资产看板 | 根目录 `ASSETS.md` | 唯一跨工作流索引（`asset \| summary \| path`） |
| 路由 Route | 脚本控制流 | 局部阶段间的重试、返工与熔断决策 |
| 运行记录 | journal | 单次 run 的重放与缓存依据 |

## 2. 现行工作流编排目录

| 阶段域 | 工作流 / 执行形态 | 独立编排入口 | 交接方式 |
| --- | --- | --- | --- |
| **S0 & 公共技术基线** | 自由人机对话（不强绑 Workflow） | 无固定脚本 | 结束前调用 `tools/asset_board.py register` 登记目录到 `ASSETS.md` |
| **S1/S2 视觉与组件基线** | `agentic-ui-system` | [UI 系统工作流蓝图](../../agentic-ui-system/blueprint/README.md) | 完工后登记 UI 规范与组件库目录到 `ASSETS.md` |
| **S2/S3 子系统整体设计** | `agentic-admin-spec`（后台域，其他域按需扩展） | [后台子系统工作流蓝图](../../agentic-admin-spec/blueprint/03-动态工作流架构：ZCode%20编排蓝图与落地计划/03A-ZCode%20动态工作流总体架构与阶段编排规范.md) | 完工后登记子系统设计目录到 `ASSETS.md` |
| **S4/S5 收口、拆单与幂等提单** | `agentic-delivery-planner` | [交付规划与提单蓝图](../../agentic-delivery-planner/blueprint/02-平台无关幂等提单与ZCode工作流规范.md) | 读 `ASSETS.md` 审计拆单，经人工拍板后幂等提单并登记计划目录到 `ASSETS.md` |
| **S6–S11 实现与交付** | Issue + PR/MR + CI/CD 动态拼装 | [Issue 标准载荷与现场拼装规范](../../agentic-delivery-planner/blueprint/03-Issue标准载荷与执行层动态拼装规范.md) | 执行层调度 Agent 读取 Issue 的 `issue-envelope`（T1–T4）现场拼装积木并走 CI 交付 |

工作流之间**不共享 run、journal、会话或内存状态**，也不互相嵌套调用；唯一交接面是 `ASSETS.md` 与对应目录中的真实产物。

## 3. 跨工作流共享编排规范

以下四份横切编排文档适用于所有专精工作流：

| 主题 | 解决的问题 | 文档 |
| --- | --- | --- |
| **Agent Team** | 角色双重身份、`Assignment` 契约、读写边界与独立性 | [L3-agent-team.md](L3-agent-team.md) |
| **交叉审查** | `Author → Reviewer → Confirmer → Fresh Final Reviewer` 拓扑与分级深度 | [L3-cross-review.md](L3-cross-review.md) |
| **返工路由** | 有界循环、熔断条件与跨工作流目录变更回流 | [L3-rework-routing.md](L3-rework-routing.md) |
| **停顿恢复** | 原生 `Escalation`、`hole()` 动态填充、`resume` / `amend` 与副作用恢复 | [L3-pause-resume.md](L3-pause-resume.md) |

## 4. 共同约束

1. **目录即事实，看板即入口**：每个工作流收尾必须通过 `world.run` 调用 `tools/asset_board.py register` 登记本次目录；未登记则工作流未完成，下游不扫描仓库猜测路径。
2. **机器判可判定，模型判专业**：DAG 无环、锚点真实性、写路径隔离、Schema 语法、单测与构建全部下沉为零 Token 确定性脚本（`world.run`），不采信模型口头自证。
3. **独立审查是默认路径**：作者不自审；阻塞 Finding 经独立上下文复现去噪；修订后由未见早期稿件的 Fresh Reviewer 终审。
4. **所有循环有界**：自动返工默认上限 2–3 轮，超限或同一根因反复失败立即熔断并保留现场，绝不无限重试。
5. **外部不可逆操作必须幂等且有人把关**：批量提单、重大基线变更与最终发布合并必须经人工确认，不自动批准；提单等外部副作用必须按幂等键先查后建。
6. **执行层只能向上加码**：S6–S11 调度 Agent 现场拼装工作流时可按需追加验证积木，但严禁删减 Issue 声明的 `required_blocks` 与人工闸口。
