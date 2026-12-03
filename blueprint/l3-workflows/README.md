# L3 动态工作流蓝图总纲（按具体 Workflow 切分）

L3 承接 [L2 设计层总纲](../l2-workflows/L2-design-layer.md) 与 [L2 执行层总纲](../l2-workflows/L2-execution-layer.md)，**以每一个独立 Workflow 为主心骨**，逐一讲透其**定位与设计理念 → 输入输出与边界 → 阶段编排与状态机 → 核心机制与数据契约 → 交付结果与质量预期 → 理论依据与业界实践支撑**。

所有跨 Workflow 共同复用的横切协作机制（Agent Team 与 Skill 挂载、交叉审查与 T4 审计、返工路由与 DCR、停顿恢复）以及 ZCode 平台底层原语，统一归口沉淀在 [L4 横切机制与平台底座](../l4-mechanisms/README.md)。

## 1. 全域 Workflow 清单（1 个 Workflow = 1 份完整蓝图）

### 1.1 设计层 Workflows（4 个，面向整体设计、资产看板与 Issue 发布）

| L3 蓝图 | Workflow 域 | 定位与核心职责 | 正式交接出口 | 实现参考（单套件细则） |
| --- | --- | --- | --- | --- |
| **[L3-wf-foundation.md](L3-wf-foundation.md)** | **S0 公共技术基线沉淀** | 高自由度人机对话沉淀系统愿景、Context Map、架构 ADR 与跨子系统共享契约，收口强制上板 | `docs/00-charter/`、`docs/01-foundation/` + `ASSETS.md` 登记 `foundation` | 自由人机对话 + `tools/asset_board.py` |
| **[L3-wf-ui-system.md](L3-wf-ui-system.md)** | **`agentic-ui-system`** | U1–U4 四层视觉语言、四维 DTCG Tokens 与 Vue 3 组件库；支持 `bootstrap` 铺底与 `iterate` 循环演进及三阶规模裁剪 | `ASSETS.md` 双行登记 `ui-spec` 与 `component-library` | [UI 系统套件蓝图](../../agentic-ui-system/blueprint/README.md) |
| **[L3-wf-subsystem-design.md](L3-wf-subsystem-design.md)** | **子系统整体设计**<br>*(以 `agentic-admin-spec` 为范本)* | 以单个完整子系统为单位，跑通 Class A/B/C 分流、演进台阶锁定、OOUX/ORCA、强流程与交互并发推导、16 条审计、六态原型与零上下文 JTBD 盲测 | `docs/02-subsystems/<id>/` 权威规格与原型 + `ASSETS.md` 登记 `<id>-spec` | [后台子系统套件蓝图](../../agentic-admin-spec/blueprint/03-动态工作流架构：ZCode%20编排蓝图与落地计划/03A-ZCode%20动态工作流总体架构与阶段编排规范.md) |
| **[L3-wf-delivery-planner.md](L3-wf-delivery-planner.md)** | **`agentic-delivery-planner`** | Terraform 式 **Plan / Apply**：C1–C8 跨子系统只读审计、曳光弹/SPIDR 拆单、确定性派生 T1–T4 处方、Gate 0–3、全新上下文终审与零 Token 幂等提单 | Plan 登记 `delivery-plan` 至 `ASSETS.md`；Apply 发布 5 区块 Issue + 隐藏 `issue-envelope` | [交付规划套件蓝图](../../agentic-delivery-planner/blueprint/02-平台无关幂等提单与ZCode工作流规范.md) |

### 1.2 执行层 Workflows（4 个短生命周期 ZCode 工作流 + 2 条零 Token 平台原生 CI）

执行层按**触发事件与生命周期**切分为 4 条短平快、干净退出的独立 ZCode 工作流，配合 2 条平台原生确定性 CI 流水线（**CI-1** PR 全量回归与 Flake 分诊、**CI-2** 合并解锁与主干守卫），彻底杜绝本地会话长时挂起或槽位资源泄漏：

| L3 蓝图 | Workflow 域 | 触发事件 | 核心职责与交接出口 |
| --- | --- | --- | --- |
| **[L3-wf-issue-delivery.md](L3-wf-issue-delivery.md)** | **WF-E1：单 Issue 切片交付** | 从 `ready_frontier` 原子领单 | 申请临时 `SLOT_ID` 热环境 → Builder 实现+静态底线 → Tester 局部黑盒+`validate_test_suite.py` → 跨会话直连（≤2 轮）与 2 轮熔断 Investigator → 推送单一 PR，**释放槽位干净退出**（交棒 CI-1） |
| **[L3-wf-pr-remediation.md](L3-wf-pr-remediation.md)** | **WF-E2：PR 失败与合流自愈** | CI-1 经 Flake 分诊后确认持续 `failed`、Merge Queue/Rebase 冲突、或人工/T4 Review 驳回 | 临时申请槽位拉取**同一 PR 分支** → 根因与评论语义分诊（Rebase 冲突 / 回归 Bug / Fixture 兼容 / 规格矛盾 DCR）→ 同分支原地修复并 `git push`，**释放槽位干净退出**（上限 3 轮，严守 `1 Issue = 1 Branch = 1 PR`） |
| **[L3-wf-t4-audit.md](L3-wf-t4-audit.md)** | **WF-E3：T4 高危专项只读审计** | **仅 `difficulty_tier == "T4"` 且 CI-1 全绿** | 全新只读上下文按 `risk_tags`（鉴权/资金/DDL Expand-and-Contract 与回滚/破坏性 API）深审 → 发表 PR 审计报告；PASS 交人类 Approval，REJECT 唤醒 WF-E2 |
| **[L3-wf-mainline-incident.md](L3-wf-mainline-incident.md)** | **WF-E4：主干守卫与回滚** | CI-2 合入后全仓回归或预发冒烟确认 `main` 持续失败 | **Revert-First**：Flake 感知肇事定位（Culprit Finding）→ 发起 Revert PR 迅速恢复主干绿灯（不可逆 DDL 转 `wait_human`）→ **开立全新缺陷 Issue** 进入下一轮 WF-E1 交付 |

## 2. Workflow 间零运行态耦合原则

上述 8 类 Workflow 在运行态彼此完全独立：
- **不共享 run、journal、会话或内存状态**，也不互相嵌套调用；
- **只通过 L2 定义的 5 个系统级交接契约对象耦合**：`ASSETS.md` 资产看板、5 区块标准 Issue 与 `issue-envelope`、DCR 设计变更包、Evidence Pack / Repair Contract / Test Diff Justification、以及 `tests/FLOWS.md` 动线看板；
- 任何新的业务域设计套件（如 C 端前台或纯后端数据管道设计套件），只需遵循 L2 五条接入协议，即可在 L3 新增一份独立的 `L3-wf-<domain>.md` 平级并入体系。

## 3. 向 L4 的下沉引用

各 L3 Workflow 共用的横切协作机制与 ZCode 平台底层能力均不在 L3 重复定义，统一参阅 [L4 横切机制与平台底座](../l4-mechanisms/README.md)：
- **跨工作流通用协作机制**：[Agent Team 与 Skill 挂载](../l4-mechanisms/L4-agent-team.md)、[交叉审查与 T4 专项审计](../l4-mechanisms/L4-cross-review.md)、[返工路由与 DCR 回流](../l4-mechanisms/L4-rework-routing.md)、[停顿、人工闸口与恢复](../l4-mechanisms/L4-pause-resume.md)；
- **ZCode 平台原语与基础设施**：[资产看板](../l4-mechanisms/L4-asset-board.md)、[Workflow Runtime](../l4-mechanisms/L4-workflow-runtime.md)、[Workflow Routing Kit](../l4-mechanisms/L4-workflow-routing-kit.md)、[Subagent 与 Persona](../l4-mechanisms/L4-subagent-personas.md)、[Escalation](../l4-mechanisms/L4-escalation-human-gate.md)、[world.run 与 Worktree](../l4-mechanisms/L4-world-run-worktree.md)、[Governance](../l4-mechanisms/L4-governance.md)。
