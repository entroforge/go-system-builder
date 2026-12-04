# L2 顶层架构：设计层与执行层总纲

L2 定义整套工程体系的**宏观架构、两层职责划分、人机介入边界、系统级交接总线与变更路由**。阅读本层三份文档，即可完整掌握多子系统、多波次、多 Issue 并发运转的全局图景，并据此理解 L3 各独立 Workflow 的切分依据与 L4 平台机制的设计目标。

| 文档 | 职责域 | 核心目标与正式产出 |
| --- | --- | --- |
| [L2 设计层总纲](L2-design-layer.md) | 整体设计、资产看板、多波次演进与 Issue 发布（S0–S5） | 以系统基线与业务子系统为单位收口权威设计，支持多子系统并发设计与滚动波次演进，经一致性审计后交付无环、可机验、平台无关的标准 Issue 树 |
| [L2 执行层总纲](L2-execution-layer.md) | 多 Issue 并发交付、两层黑盒测试、运行态隔离与 Skill 治理（S6–S11） | 从 `ready_frontier` 并发领取标准 Issue，在隔离 Worktree 与热环境中完成实现、两层黑盒验收、跨会话直连熔断与单一 PR 全量 CI 合流 |

## 1. 两层架构总览

本体系将软件工程划分为**职责、载体与质量模型完全独立的两层**：

| 维度 | 设计层（Design Layer） | 执行层（Execution Layer） |
| --- | --- | --- |
| **做什么** | 沉淀系统基线、UI 组件库与子系统完整设计，执行跨子系统一致性审计，拆解并幂等发布可执行工单 | 并发领取就绪 Issue，在隔离分支与热环境中完成编码实现、局部黑盒验收、按需根因修复与 PR CI 全量回归合流 |
| **处理单位** | 系统公共基线、完整业务子系统（Bounded Context） | 单条垂直切片 Issue（以及由 `depends_on` 组成的并行交付网） |
| **核心产出** | 仓库 `docs/` 权威设计、根目录 `ASSETS.md` 资产看板、托管平台上的标准 Issues | 严格限定 `write_paths` 的业务代码、集中式 `tests/` 黑盒用例与 `tests/FLOWS.md` 动线看板、CI 全绿的 PR/MR 合并记录 |
| **质量模型** | 零 Token 结构门禁 + 独立交叉审查（Author → Reviewer → Fresh Reviewer） | 零 Token 静态底线 + 两层真实黑盒测试 + 8 轮有界负反馈与按需只读根因调查（T4 高危按需叠加专项安全/迁移闸口） |
| **交接与状态载体** | Git 仓库 `docs/` + `ASSETS.md` | 平台无关的 Issue + Branch/Worktree + PR/MR + CI/CD + `tests/FLOWS.md` |

两层之间通过 `agentic-delivery-planner` 单向桥接：设计层发布标准 Issue 交给执行层消费；执行层在实现期仅当遇到上游设计矛盾（触发 DCR）或公共 UI 组件缺口（触发 UI 迭代）时，才逆向回流设计层修订单一事实源。

## 2. 全局协作拓扑

```mermaid
flowchart TB
    subgraph DESIGN["设计层（仓库 docs/ + ASSETS.md，支持多子系统并发与多波次滚动）"]
        direction TB
        S0["S0 公共基线与定界<br/>Charter / Context Map / 架构 ADR / 共享契约"]
        UI["agentic-ui-system<br/>视觉语言 + 三层 DTCG Tokens + Vue 3 组件库"]
        SUB["子系统整体设计套件<br/>agentic-admin-spec（后台域）/ 遵循接入协议扩展其他域"]
        DP["agentic-delivery-planner（Plan / Apply）<br/>C1–C8 审计 → 曳光弹/SPIDR 拆单 → 自动派生处方 → 幂等提单"]

        S0 --> UI
        S0 --> SUB
        UI --> SUB
        SUB --> DP
    end

    DP -->|"登记 ASSETS.md<br/>幂等发布 5 区块正文 + 隐藏 issue-envelope"| FRONTIER

    subgraph EXEC["执行层（平台无关 Issue + PR/MR + CI/CD，多 Issue 并发执行与合流）"]
        direction TB
        FRONTIER["就绪前沿 ready_frontier<br/>并发领取无未解 depends_on 的 Issues"]
        B["Builder 会话（隔离 Worktree + 热环境 / 仅写 write_paths）"]
        T["E2E Tester 会话（只读业务 / 仅写 tests/，局部黑盒验收）"]
        INV["只读 Investigator 会话（卡壳/震荡按需深潜查根因）"]
        CI["单一 PR/MR + 平台 CI（受影响子系统全量黑盒回归 + 治理门禁）"]

        FRONTIER --> B
        B -->|"编译 + 静态底线通过"| T
        T -->|"内存直传诊断 + 轮内短澄清（≤8轮）"| B
        T -.->|"同错连挂 2 次 / A→B→A 震荡"| INV
        INV -->|"内存直传根因与三轨裁决"| B
        T -->|"局部黑盒全绿"| CI
        CI -.->|"CI 失败：同 PR 分支原地修复"| B
        CI -->|"合并主干并关闭 Issue：解锁下游依赖"| FRONTIER
    end

    EXEC -.->|"发现组件缺口"| UI
    EXEC -.->|"发现上游设计矛盾（DCR）"| SUB
```

## 3. 人机边界与人类注意力预算全景（Human-in-the-Loop）

人类工程负责人（Owner）的注意力是最稀缺的资源。整套架构在设计层与执行层划清了**“必须人工拍板的闸口”**与**“默认无人值守自治的区间”**：

| 阶段域 | 人类介入节点 | 审阅材料 | 人类做出的决定 | 其余区间的系统自治行为 |
| --- | --- | --- | --- | --- |
| **设计层** | **1. S0 愿景与边界定界** | Charter、Context Map、技术栈 ADR | 拍板系统边界、子系统划分与核心技术选型 | 无 |
| **设计层** | **2. 子系统演进范围锁定** | 子系统 `00-scope.json`（演进台阶与 `outOfScopeList`） | 锁定本波次做什么、明确不做什么 | 后续建模、图表、原型与交叉审计自动推进 |
| **设计层** | **3. 交付计划 Plan → Apply** | `roadmap.md` 与 `rendered-issues/` 预览 | 审阅拆单粒度与依赖合理性，满意后执行 `--apply` | C1–C8 审计、拆单、处方派生与终审自动完成并干净退出 |
| **设计层** | **4. Class C 公共基线破坏性变更** | 基线变更说明与受影响子系统清单 | 批准破坏性架构/契约/UI 变更 | 非破坏性基线补充按需迭代 |
| **执行层** | **5. 8 轮未收敛（`blocked`）或设计冲突（DCR）** | `delivery-summary.md` 8 轮轨迹或 DCR 变更包 | 裁决业务取舍或批准回流设计层修订 | **T1–T3 常规开发、局部黑盒验收、8 轮内负反馈收敛与 PR CI 全程无人值守** |
| **执行层** | **6. 测试安全红线告警** | CI 拦截报告（删测、`.skip`、断言缩水） | 确认为合法规格缩减还是误删回归测试 | 正常新增与带设计归因的合法更新自动放行 |
| **执行层** | **7. T4 高危合并与发布审批** | 专项安全/迁移回滚复核结论 + CI 绿灯 | 批准涉及资金、鉴权、不可逆 DDL 或破坏性 API 的合并 | T1–T3 达到 CI 全绿即可按常规策略合并 |

## 4. 系统级交接总线（Core System Bus Contracts）

所有 L3 工作流与角色之间不依赖口头摘要或隐式内存状态，而是通过 **5 个标准化交接契约对象**耦合，任何新接入的工作流只需生产或消费对应契约即可融入全局：

| 交接对象 | 生产方 → 消费方 | 承载位置 | 不可变核心契约字段 |
| --- | --- | --- | --- |
| **1. 资产看板条目** | 各设计层工作流 → 下游设计工作流 / `delivery-planner` | 根目录 `ASSETS.md` | `asset`（唯一标识）、`summary`（摘要）、`path`（真实存在目录） |
| **2. 标准 Issue 载荷** | `delivery-planner` → 执行层调度 / Builder / Tester | 托管平台 Issue + `issues-plan.json` | 可见 5 区块（目标/Out of Scope、`docs_anchors`、`write_paths`、依赖、1:1 绑定命令的 AC）+ 隐藏 `issue-envelope`（`plan_key`、`subsystem_id`、`difficulty_tier`、`risk_tags`、`human_gates`） |
| **3. 设计变更请求（DCR）** | 执行层（Builder / Tester / Investigator）→ 设计层对应资产工作流 | 对应设计资产目录的变更说明 + Issue `blocked::design` 标签 | 来源 `plan_key`、冲突 `docs_anchors`、矛盾事实证据、目标归属（`foundation` / `ui-system` / `<subsystem>`）、期望修订方向 |
| **4. 失败现场包 / 修复契约 / 测试归因** | Tester → Builder（直连）；Investigator → Builder（熔断）；Tester → PR/CI（存量改测） | 会话直连载荷 / PR 描述 | 现场包（复现步骤、Trace/截图、控制台、HTTP 报文、服务端时间窗日志、`AC-ID`）；修复契约（根因、涉及文件、最小改动约束）；测试归因（旧用例 → 新 `docs_anchors` → 变更理由） |
| **5. 动线看板条目** | E2E Tester → 后续所有 Tester / 门禁脚本 | `tests/FLOWS.md` | `flow`（业务动线名）、`subsystem`、`covers`（覆盖范围）、`file`（语义化测试文件路径） |

## 5. 变更分级（Class A / B / C）跨层路由

不同量级的研发变更按风险分级匹配对应的设计层与执行层路径：

| 级别 | 适用场景 | 设计层路径 | 执行层路径 |
| --- | --- | --- | --- |
| **Class A 局部修正** | 单模块缺陷修复、文案或样式微调，不改变领域模型、外部契约与公共基线 | 跳过子系统重设；在 Issue 中附带轻量 `Change Brief`（目标、影响面、`write_paths`、验收命令与回滚方式） | 单 Issue 局部黑盒验收 → 单一 PR/MR + 受影响子系统 CI 回归 → 合并 |
| **Class B 子系统功能演进** | 在既有公共基线下新增子系统，或推进子系统进入下一个演进台阶（如 `L1-a → L1-b`） | 运行对应子系统专精工作流并登记 `ASSETS.md` → 运行 `agentic-delivery-planner`（Plan/Apply）增量拆单与幂等提单 | Builder ↔ E2E Tester 8 轮内存直连负反馈（卡壳/震荡触发只读 Investigator）→ 单一 PR/MR + 子系统全量黑盒 CI → 合并 |
| **Class C 公共基线变更** | 调整子系统边界、核心技术架构、共享契约，或对 `agentic-ui-system` 做破坏性变更 | **人工确认** → 更新基线目录并写入破坏性变更短说明 → 重跑受影响子系统设计与 `agentic-delivery-planner`（按 `plan_key` 幂等刷新活跃 Issue 锚点） | 挂起受影响活跃 Issue，待锚点刷新后按 `T4` 高危底线执行（含专项安全/迁移回滚复核与人工合并闸口） |

## 6. 向 L3 与 L4 的结构展开

- **向 L3 展开（[L3 动态工作流编排总纲](../l3-workflows/README.md)）**：设计层按专业域拆分为独立 Workflow（`agentic-ui-system`、`agentic-admin-spec`、`agentic-delivery-planner`）；执行层按事件与生命周期拆分为 4 条短生命周期工作流（`L3-wf-issue-delivery.md`、`L3-wf-pr-remediation.md`、`L3-wf-t4-audit.md`、`L3-wf-mainline-incident.md`）并配合 2 条零 Token 平台原生 CI（CI-1 / CI-2）；每个 Workflow 均在 L3 以独立蓝图讲透理念、编排、契约与结果预期。
- **向 L4 展开（[L4 ZCode 原生机制](../l4-mechanisms/README.md)）**：跨工作流共用的协作机制（Agent Team 与 Skill 挂载、交叉审查、返工路由与 DCR、停顿恢复）以及 ZCode 平台底层原语（`ASSETS.md`、Run/Journal、Routing Kit、`world.run` 与 Worktree），统一归口在 L4。

## 7. 全局硬边界

1. **目录即事实，看板即入口**：设计层产出必须登记到 `ASSETS.md`，执行层黑盒用例必须双向登记到 `tests/FLOWS.md`；未登记产物对下游不可见。
2. **设计归 `docs/`，执行归 Issue/CI**：严禁在 Issue 评论或业务代码中口头修改设计，上游设计变更一律回流设计层修订 `docs/` 并刷新 Issue 锚点。
3. **平台无关**：设计资产、工单结构与执行编排均不绑定特定托管平台，具体远端操作由 CLI（`gh` / `glab` / API）或平台操作 Skill 承载。
