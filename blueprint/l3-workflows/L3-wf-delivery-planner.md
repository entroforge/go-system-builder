# L3 Workflow：跨子系统收口、拆单与幂等提单（`agentic-delivery-planner`）

本蓝图定义连接设计层与执行层的核心枢纽工作流——**`agentic-delivery-planner`** 的设计理念、Terraform 式 Plan/Apply 两段式架构、C1–C8 跨子系统审计、拆单与处方派生机制、Gate 0–3 确定性防线及幂等发布预期。详细脚本、Schema 与测试实现参见 [agentic-delivery-planner 总览](../../agentic-delivery-planner/README.md) 与 [Plan/Apply 规范](../../agentic-delivery-planner/blueprint/02-平台无关幂等提单与ZCode工作流规范.md)。

## 1. 定位与设计理念

### 1.1 解决什么问题

各个子系统独立设计完成后，仍面临三类关键工程风险：一是不同子系统之间可能存在术语、事件/API 契约、数据归属或 UI 组件引用冲突；二是直接把庞大的 `SPEC.md` 丢给执行层会导致编码任务粒度失控、并发分支互相踩踏代码文件；三是把远端建单动作混在 LLM 会话里执行容易因网络抖动产生重复工单或消耗无意义的 Token。本工作流作为设计层的出口龙骨，统一完成**跨子系统体检、无环垂直切片拆解、执行处方确定性派生与零 Token 幂等提单**。

### 1.2 核心设计理念

1. **Terraform 式 Plan / Apply 两段式解耦**：
   - **Plan（ZCode 动态工作流，仅 2 角色）**：把需要领域推理与独立判断的工作（跨子系统一致性审计、曳光弹与 SPIDR 拆单、独立计划终审）收口在工作流内；跑完自动渲染预览 Markdown 并登记 `ASSETS.md` 后**干净退出，不长时挂起等待人类审阅**。
   - **Apply（零 Token 确定性脚本）**：人类审阅 `roadmap.md` 与 `rendered-issues/`（甚至手工微调 `issues-plan.json`）满意后，执行单行 `publish_issues.py --apply` 命令。脚本强制重跑全部门禁，按拓扑序幂等同步至 GitHub/GitLab，**0 Token、秒级完成、崩溃可续传**。
2. **模型只声明客观事实，机器确定性派生执行处方**：规划者只负责如实声明业务切片事实（`slice_type`、`estimated_scope`、`risk_tags`、`depends_on`、`write_paths`、`docs_anchors`、`acceptance_criteria`）；调度拓扑（`topo_order`、`ready_frontier`、`critical_path`）与难度档位（`T1–T4`）、必选积木和人工闸口全部由 `validate_delivery_plan.py --enrich` 确定性计算，允许向上提级（`tier_override`），严禁向下减配。
3. **面向编码者的信噪分离**：同步到托管平台的 Issue 正文严格收口为 5 个编码与验收核心区块，将全部调度与治理解析字段收进文末隐藏注释块 `<!-- issue-envelope -->`，既保持人类与编码者阅读极简，又满足执行层自动编排的机读契约。

## 2. 输入、输出与边界

| 维度 | 具体内容 |
| --- | --- |
| **前置输入** | 1. 项目根目录 `ASSETS.md` 及其指向的 `foundation`、`ui-spec` / `component-library` 与待排期的一个或多个 `<subsystem>-spec` 目录<br>2. 演进波次范围（如 Wave 1 / Wave 2）与目标托管平台类型（`github` / `gitlab` / 平台无关预览）<br>3. 多波次演进时既有 `docs/03-delivery-plan/issues-plan.json`（用于保留存量 `plan_key` 与 `external_issue_ref`） |
| **正式产出** | 位于 `docs/03-delivery-plan/`：<br>1. `consistency-report.json`（C1–C8 跨子系统只读审计报告）<br>2. `roadmap.md`（演进波次、里程碑与关键路径说明）<br>3. `issues-plan.json`（含派生拓扑、T1–T4 处方与回写 `external_issue_ref` 的结构化 DAG）<br>4. `rendered-issues/<plan_key>.md`（Dry-Run 渲染的 5 区块精简 Issue 预览）<br>5. 根目录 `ASSETS.md` 中的 `delivery-plan` 资产行；Apply 后远端平台上的真实 Issues |
| **明确不做（边界）** | 不修改任何上游设计文档（发现跨子系统矛盾立即阻断并回退对应设计目录）；不删除已发布条目的 `plan_key`；不直接触发业务编码或 PR 合并 |

## 3. Plan / Apply 两段式编排与状态机

```mermaid
flowchart TB
    subgraph PLAN["Stage A: Plan（ZCode 工作流 delivery-planner.dwf.ts，2 角色）"]
        direction TB
        P0["Phase 0: Gate 0 资产看板盘点<br/>world.run 校验 ASSETS.md 与全部登记目录真实存在"] --> P1
        P1["Phase 1: C1–C8 跨子系统只读审计<br/>delivery-auditor → consistency-report.json"] --> CHK{"存在 BLOCKER ?"}
        CHK -->|"是"| STOP["立即阻断返回 blocked<br/>输出冲突定位回流设计目录"]
        CHK -->|"否"| P2["Phase 2: 曳光弹/SPIDR 拆单 + 处方自动派生<br/>delivery-planner + validate_delivery_plan.py --enrich (Gate 1/2)"]
        P2 -->|"Gate 1/2 失败（≤2 轮）"| P2
        P2 --> P3["Phase 3: 全新上下文独立终审 + Dry-Run 预览与上板<br/>新实例 delivery-auditor + publish_issues.py --dry-run --register + Gate 3"]
        P3 -->|"终审 REVISE（≤2 轮）"| P2
        P3 --> EXIT["干净返回 plan_ready（不挂起）<br/>交付 roadmap.md + issues-plan.json + rendered-issues/"]
    end

    EXIT -.->|"人类闸口 #3：人工审阅（可直接微调 JSON）"| APPLY["Stage B: Apply（零 Token 确定性脚本）<br/>python3 scripts/publish_issues.py --project-root <dir> --apply"]
    APPLY --> SYNC["强制重跑 Gate 0/1/2 → 探测 gh/glab → 按 topo_order 以 plan_key 幂等建/改单 → 逐条回写 external_issue_ref → Gate 3"]
```

## 4. 核心机制、角色与确定性门禁

### 4.1 极简双角色与严格独立性

| 角色（`.zcode/agents/`） | 负责阶段 | 唯一可写范围 | 独立性红线 |
| --- | --- | --- | --- |
| **`delivery-auditor`** | Phase 1 & Phase 3 | Phase 1 写 `consistency-report.json`；Phase 3 输出审查结论 | **严格只读**所有上游设计资产与 `issues-plan.json`；Phase 3 终审强制使用全新独立实例，不复用 Phase 1 上下文 |
| **`delivery-planner`** | Phase 2 | 仅写 `docs/03-delivery-plan/roadmap.md` 与 `issues-plan.json` | 严禁修改任何上游设计文档；只填客观事实，不手填派生处方字段；多波次更新时严禁删改已发布 `plan_key` |

### 4.2 C1–C8 跨子系统只读审计清单（Phase 1）

`delivery-auditor` 在拆单前逐项核查全部纳入排期的资产：
- **C1 术语与枚举一致**：跨子系统同一业务概念的命名与状态枚举无冲突；
- **C2 数据所有权唯一**：无两个子系统同时宣称同一核心表的权威写入权；
- **C3 同步 API 契约匹配**：消费方引用的接口路径、参数与错误码在提供方 `SPEC.md` 中真实一致；
- **C4 异步事件契约匹配**：事件生产者与消费者的 Topic、Payload 与幂等键对齐；
- **C5 UI 组件覆盖度**：子系统页面引用的组件均已在 `component-library` 就绪（或已显式列出前置 UI 迭代项）；
- **C6 公共基线对齐**：错误码、鉴权、并发锁与观测规范均遵循 `foundation/shared-contracts/`；
- **C7 演进波次闭包**：本波次纳入的功能闭环无悬空的外部未定义依赖；
- **C8 物理锚点可达**：关键跨文档引用指向真实存在的文档与标题锚点。

### 4.3 曳光弹（Steel Thread）+ SPIDR 垂直拆单与 T1–T4 自动派生

- **Steel Thread 强制前置**：每个非平凡子系统的首条核心切片必须是端到端穿透的最小垂直主线（贯通存储 → 服务 → 接口/界面 → 可机验黑盒测试），禁止拆出纯建表或纯接口壳子冒充曳光弹；
- **SPIDR 五维控粒度**：超单会话规模（`L`/`XL`）的任务按 **S**pike / **P**aths / **I**nterfaces / **D**ata / **R**ules 拆为 `S`/`M` 切片（豁免须填写 `split_waiver_reason`）；
- **确定性 T1–T4 派生**：`T1`（`S` 且零风险标签）、`T2`（常规 `S`/`M` 垂直切片）、`T3`（`steel_thread`/`verification` 或含 `concurrency`/`state_machine`/`cross_subsystem`）、`T4`（含 `security_auth`/`payment_money`/`data_migration`/`breaking_api` 任一标签，强制绑定专项安全/迁移复核与人工合并闸口）。

### 4.4 Gate 0 – Gate 3 零 Token 确定性防线

| 门禁 | 校验核心 | 典型拦截项 |
| --- | --- | --- |
| **Gate 0** | `ASSETS.md` 存在性、三列格式与登记目录真实存在 | 缺失看板、死链路径、未登记子系统 |
| **Gate 1 + `--enrich`** | Schema、DAG 无环、物理 `docs_anchors` 存在性、**AC 与验证命令 1:1 强绑定**（`e2e` 类型禁冒充）、**反伪造曳光弹**（`steel_thread` 仅改 `migrations/db/sql/schema` 直接拒收）、**反隐性臃肿**（无豁免时 AC > 5 条或 `write_paths` 跨 ≥ 3 顶层目录拒收）、自动派生 T1–T4 与拓扑并禁止向下减配 | 环依赖、悬空锚点、空壳验收、伪曳光弹、巨无霸切片、人为降级风险档位 |
| **Gate 2** | 同 Milestone 内无依赖关系的并发 Issue `write_paths` 前缀零重叠，禁止 `.` / `*` / `**` 通配符 | 并发分支代码文件踩踏、越界写范围 |
| **Gate 3** | `delivery-plan` 已登记在 `ASSETS.md`；`--require-published` 模式下每条 Issue 均已回写唯一 `external_issue_ref` | 漏登看板、漏同步远端工单 |

### 4.5 崩溃安全幂等发布与多波次增量更新

`publish_issues.py --apply` 在每次执行前强制重跑 Gate 0/1/2（防止人工误改破坏约束）；同步时严格按 `topo_order` 逐条通过 `plan_key` 先查远端再建/更新，**每同步一条立即将 `external_issue_ref` 回写至 `issues-plan.json`**。遇网络中断或 API 限流一律返回结构化回执（如 `publish_interrupted` 与已完成统计），重跑同一命令即可零重复断点续传。新一波次演进或 DCR 刷新时，已关闭的存量 Issue 保持不动，在途受影响 Issue 原地更新正文锚点，新波次 Issue 增量创建。

## 5. 交付结果、质量预期与下游交接

### 5.1 交付预期（5 区块精简 Issue + 隐藏 `issue-envelope`）

每条发布至托管平台的标准 Issue 均呈现 5 个清晰区块：
1. 任务目标与切片边界（含明确不做清单）；
2. 权威设计锚点（物理核验过的 `docs_anchors`）；
3. 代码边界（精确 `write_paths` 与禁止区）；
4. 依赖与关联（已解析为真实远端 Issue 编号的 `depends_on`）；
5. 可机验验收标准与 1:1 绑定的验证命令（UI 切片优先指向 `@flow:<flow>` / `@ac:<plan_key>:<AC-ID>`，纯后端/并发切片指向真实 HTTP+DB 黑盒测试命令）。

文末附带隐藏注释块 `<!-- issue-envelope { plan_key, subsystem_id, slice_type, difficulty_tier, risk_tags, human_gates, write_paths } -->`，供执行层直接机读。

### 5.2 下游交接

Apply 完成后，所有无未解前置依赖的 Issue 自动组成初始 **`ready_frontier`**，直接交由 **[L3 执行层单 Issue 并发执行工作流](L3-wf-issue-execution.md)** 并发领取与交付。
## 6. 理论依据与业界实践支撑

本工作流的“Plan/Apply 两段式 + 曳光弹与 SPIDR 拆单 + 逐条状态回写”直接借鉴了基础设施即代码（IaC）与敏捷工程领域的三项经典实践：

- **Terraform Plan / Apply 与部分失败幂等收敛**：[HashiCorp Terraform `apply` 官方规范](https://developer.hashicorp.com/terraform/cli/commands/apply)将“生成可审阅计划（Saved Plan）”与“执行不可逆外部变更（Apply）”彻底分离，并在 Apply 遇到中途错误时不盲目回滚，而是将已成功变更的资源立即写入状态文件后安全退出，待修复外部问题后重跑同一 Apply 即可收敛至目标状态。本工作流的 `delivery-planner.dwf.ts`（Plan 干净退出）与 `publish_issues.py --apply`（按 `topo_order` 每同步一条即回写 `external_issue_ref`）完整复刻了这一高可靠工程范式。
- **SPIDR 五维故事拆分法**：[Mike Cohn 总结的 SPIDR 拆分体系](https://www.mountaingoatsoftware.com/agile/five-simple-but-powerful-ways-to-split-user-stories)从 15 年超千条真实故事中归纳出五种通用垂直切分维度——**S**pike（探针调研）、**P**aths（多路径分支）、**I**nterfaces（接口/端形态）、**D**ata（数据子集）与 **R**ules（业务规则分批）。Phase 2 与 Gate 1 强制将超出单会话可控规模的 `L`/`XL` 任务按 SPIDR 切分为 `S`/`M` 切片，确保每个 Issue 都能在单次隔离执行周期内闭环。
- **行走骨架 / 曳光弹（Walking Skeleton / Steel Thread）**：参照 [Walking Skeleton 垂直贯通原则](https://wiki.c2.com/?WalkingSkeleton)，Gate 1 强制要求每个非平凡子系统的首条核心切片贯通端到端链路，并确定性拦截仅触及 `migrations/db/sql/schema` 的纯建表伪曳光弹，防止系统在大量横向分层代码堆叠后才暴露集成断裂。
