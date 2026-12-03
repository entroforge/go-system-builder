# L3 动态工作流蓝图总纲（按具体 Workflow 切分）

L3 承接 [L2 设计层总纲](../l2-workflows/L2-design-layer.md) 与 [L2 执行层总纲](../l2-workflows/L2-execution-layer.md)，**以每一个独立 Workflow 为主心骨**，逐一讲透其**定位与设计理念 → 输入输出与边界 → 阶段编排与状态机 → 核心机制与数据契约 → 交付结果与质量预期**。

所有跨 Workflow 共同复用的横切协作机制（Agent Team 与 Skill 挂载、交叉审查与 T4 审计、返工路由与 DCR、停顿恢复）以及 ZCode 平台底层原语，统一归口沉淀在 [L4 横切机制与平台底座](../l4-mechanisms/README.md)。

## 1. 全域 Workflow 清单（1 个 Workflow = 1 份完整蓝图）

### 1.1 设计层 Workflows（面向整体设计、资产看板与 Issue 发布）

| L3 蓝图 | Workflow 域 | 定位与核心职责 | 正式交接出口 | 实现参考（单套件细则） |
| --- | --- | --- | --- | --- |
| **[L3-wf-foundation.md](L3-wf-foundation.md)** | **S0 公共技术基线沉淀** | 高自由度人机对话沉淀系统愿景、Context Map、架构 ADR 与跨子系统共享契约，收口强制上板 | `docs/00-charter/`、`docs/01-foundation/` + `ASSETS.md` 登记 `foundation` | 自由人机对话 + `tools/asset_board.py` |
| **[L3-wf-ui-system.md](L3-wf-ui-system.md)** | **`agentic-ui-system`** | U1–U4 四层视觉语言、四维 DTCG Tokens 与 Vue 3 组件库；支持 `bootstrap` 铺底与 `iterate` 循环演进及三阶规模裁剪 | `ASSETS.md` 双行登记 `ui-spec` 与 `component-library` | [UI 系统套件蓝图](../../agentic-ui-system/blueprint/README.md) |
| **[L3-wf-subsystem-design.md](L3-wf-subsystem-design.md)** | **子系统整体设计**<br>*(以 `agentic-admin-spec` 为范本)* | 以单个完整子系统为单位，跑通 Class A/B/C 分流、演进台阶锁定、OOUX/ORCA、强流程与交互并发推导、16 条审计、六态原型与零上下文 JTBD 盲测 | `docs/02-subsystems/<id>/` 权威规格与原型 + `ASSETS.md` 登记 `<id>-spec` | [后台子系统套件蓝图](../../agentic-admin-spec/blueprint/03-动态工作流架构：ZCode%20编排蓝图与落地计划/03A-ZCode%20动态工作流总体架构与阶段编排规范.md) |
| **[L3-wf-delivery-planner.md](L3-wf-delivery-planner.md)** | **`agentic-delivery-planner`** | Terraform 式 **Plan / Apply**：C1–C8 跨子系统只读审计、曳光弹/SPIDR 拆单、确定性派生 T1–T4 处方、Gate 0–3、全新上下文终审与零 Token 幂等提单 | Plan 登记 `delivery-plan` 至 `ASSETS.md`；Apply 发布 5 区块 Issue + 隐藏 `issue-envelope` | [交付规划套件蓝图](../../agentic-delivery-planner/blueprint/02-平台无关幂等提单与ZCode工作流规范.md) |

### 1.2 执行层 Workflow（面向多 Issue 并发交付与两层黑盒验收）

| L3 蓝图 | Workflow 域 | 定位与核心职责 | 正式交接出口 |
| --- | --- | --- | --- |
| **[L3-wf-issue-execution.md](L3-wf-issue-execution.md)** | **单 Issue 并发执行与黑盒测试治理** | 从 `ready_frontier` 并发领单，在 Worktree/端口/DB 三层隔离热环境中完成实现、局部黑盒验收、Builder↔Tester 跨会话直连、2 轮只读 Investigator 熔断与单一 PR 子系统全量黑盒 CI | CI 全绿合并主干并关闭 Issue 解锁下游（`1 Issue = 1 Branch = 1 PR`；T4 附专项审计与人工审批）；设计冲突走 DCR 回流 |

## 2. Workflow 间零运行态耦合原则

上述 5 类 Workflow 在运行态彼此完全独立：
- **不共享 run、journal、会话或内存状态**，也不互相嵌套调用；
- **只通过 L2 定义的 5 个系统级交接契约对象耦合**：`ASSETS.md` 资产看板、5 区块标准 Issue 与 `issue-envelope`、DCR 设计变更包、Evidence Pack / Repair Contract / Test Diff Justification、以及 `tests/FLOWS.md` 动线看板；
- 任何新的业务域设计套件（如 C 端前台或纯后端数据管道设计套件），只需遵循 L2 五条接入协议，即可在 L3 新增一份独立的 `L3-wf-<domain>.md` 平级并入体系。

## 3. 向 L4 的下沉引用

各 L3 Workflow 共用的横切协作机制与 ZCode 平台底层能力均不在 L3 重复定义，统一参阅 [L4 横切机制与平台底座](../l4-mechanisms/README.md)：
- **跨工作流通用协作机制**：[Agent Team 与 Skill 挂载](../l4-mechanisms/L4-agent-team.md)、[交叉审查与 T4 专项审计](../l4-mechanisms/L4-cross-review.md)、[返工路由与 DCR 回流](../l4-mechanisms/L4-rework-routing.md)、[停顿、人工闸口与恢复](../l4-mechanisms/L4-pause-resume.md)；
- **ZCode 平台原语与基础设施**：[资产看板](../l4-mechanisms/L4-asset-board.md)、[Workflow Runtime](../l4-mechanisms/L4-workflow-runtime.md)、[Workflow Routing Kit](../l4-mechanisms/L4-workflow-routing-kit.md)、[Subagent 与 Persona](../l4-mechanisms/L4-subagent-personas.md)、[Escalation](../l4-mechanisms/L4-escalation-human-gate.md)、[world.run 与 Worktree](../l4-mechanisms/L4-world-run-worktree.md)、[Governance](../l4-mechanisms/L4-governance.md)。
