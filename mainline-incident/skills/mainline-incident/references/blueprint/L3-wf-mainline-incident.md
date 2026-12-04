# L3 Workflow（WF-E4）：主干守卫、肇事定位与回滚（Mainline Incident）

本蓝图定义执行层合并后主干自愈工作流——**主干守卫与回滚（`mainline-incident` / WF-E4）**的设计理念、触发条件、Revert-First 状态机、肇事提交定位与新缺陷 Issue 闭环规范。本工作流严格落实“**合并前原 PR 修、合并后先回滚再开新单**”的主干健康铁律。

## 1. 定位与设计理念

### 1.1 解决什么问题

即便每个 PR 合入前都经过了子系统全量黑盒 CI 与 Merge Queue 校验，在多子系统高并发交付场景下，仍存在两类小概率“合入后炸主干”风险：一是两个不同子系统的 PR 各自通过自己的子系统 CI 合入 `main`，却在合入后的**全仓/夜间全链路回归（CI-2）**中暴露出跨子系统隐性耦合；二是部署至预发环境后在真实基础设施或端到端冒烟测试中暴露回归缺陷。如果此时放任主干持续红灯，会立刻阻塞全团队所有后续并发 PR 的合流。

### 1.2 核心设计理念

1. **Revert-First（先恢复主干绿灯，再从容修 Bug）**：一旦确认 `main` 出现真实持续回归，第一优先级永远不是在红灯主干上“紧急往前修补（roll-forward）”，而是快速定位肇事提交并发起 **Revert PR** 恢复主干绿灯，解除对其他并发开发分支的阻塞。
2. **Flake 感知肇事定位（避免误回滚无辜提交）**：触发 WF-E4 前，**CI-2** 先过滤已知隔离的 `flaky` 用例与环境抖动；WF-E4 在二分定位肇事提交时同步结合重试与改动路径先验，防止把偶发波动归罪给无辜提交。
3. **新开缺陷 Issue，严禁污染已关闭原单**：Revert PR 合入主干后，WF-E4 自动创建一条**全新的缺陷 Issue**（附完整失败 Trace、肇事 Commit SHA、复现动线与原 `docs_anchors`），交回 `ready_frontier` 走标准 **[WF-E1](L3-wf-issue-delivery.md)** 闭环修复，绝不重开或篡改已合并的历史 Issue 与 PR 记录。

## 2. 输入、输出与边界

| 维度 | 具体内容 |
| --- | --- |
| **触发事件** | 平台原生 **CI-2**（合入后全仓回归 / Nightly 全量黑盒 / 预发冒烟）经 Flake 分诊后确认 `main` 出现持续失败（`failed`） |
| **前置输入** | 1. 失败的测试用例列表、Playwright Trace/服务端日志与复现命令<br>2. 上一次主干全绿 Commit SHA 到当前失败 Commit SHA 之间的合并提交窗口（含各提交关联的 PR 与 `plan_key`） |
| **正式产出** | 1. 肇事定位报告（Culprit Commit SHA、受影响动线、触发原因与证据）<br>2. **Revert PR**（若涉及不可逆 DDL 迁移则自动切换 `wait_human` 由人工拍板回滚或前向热修）<br>3. 一条全新标准缺陷 Issue（纳入 `ready_frontier` 进入下一轮 WF-E1 交付） |
| **明确不做（边界）** | 严禁在主干直接强制 push 或跳过 PR；严禁自动回滚包含不可逆数据销毁的已执行生产 DDL（必须触发人工闸口）；严禁直接修改业务代码代替 Revert |

## 3. 阶段编排与状态机

```mermaid
flowchart TB
    TRIG(["CI-2 确认 main 持续失败<br/>（已排除已知 Flake 与 Runner 抖动）"]) --> P0["Phase 0: 失败复现与变更窗口采集<br/>申请临时 SLOT_ID，在当前 main 验证失败稳定可复现，拉取上次绿灯至今的合并列表"]
    P0 -->|"无法稳定复现（确认为新 Flake）"| FLK(["标记新 Flake 并自动建测试稳定化治理 Issue<br/>释放槽位退出"])
    P0 -->|"稳定复现"| P1["Phase 1: Flake 感知肇事定位（Culprit Finding）<br/>按路径先验排序 + git bisect 锁定肇事 Commit SHA"]
    P1 --> CHK{"肇事提交是否含不可逆 DDL 迁移 ?"}
    CHK -->|"是（高危数据变更）"| HUM(["升级人工闸口（wait_human）<br/>提交定位报告与回滚/前向修补预案"])
    CHK -->|"否（安全可回滚）"| P2["Phase 2: 生成并验证 Revert PR<br/>创建 revert/<sha> 分支 → git revert → 跑通 CI-1 合并恢复 main 绿灯"]
    P2 --> P3["Phase 3: 开立全新缺陷 Issue 并释放槽位<br/>创建新缺陷 Issue（附肇事 SHA、Trace 与 docs_anchors）→ 释放 SLOT_ID 退出"]
```

## 4. 核心机制与与 CI-2 的协同

### 4.1 平台原生 CI-2（合并解锁与主干守卫）的职责

- **即时解锁下游**：每当一条 PR 经 CI-1 与 Merge Queue 成功合入 `main`，CI-2 零 Token 自动关闭对应 Issue、校验依赖图并刷新 `ready_frontier`，无缝释放下一批可执行切片；
- **周期性全仓兜底与 Flake 治理**：按定时窗口（或合并累积阈值）运行全仓全量黑盒回归，捕获跨子系统隐性回归并更新 `flaky` 统计表；主干变红且重试仍失败时触发 WF-E4。

### 4.2 不可逆 DDL 的安全兜底

由于 WF-E1 与 WF-E3 已强制推行 **Expand-and-Contract（扩展-迁移-收缩）**，常规 Expand 阶段的业务代码回滚对数据库完全向后兼容、可安全自动 Revert；仅当肇事提交触及 Contraction（删列/删表）或不可逆数据脚本时，WF-E4 强制熔断转为 `wait_human`，绝不盲目回滚破坏数据完整性。

## 5. 交付结果、质量预期与上下游交接

- **交付预期**：主干红灯平均恢复时间（MTTR）压缩至分钟级，团队其他并行 Issue 的合流不受单个合并后故障拖累；同时每条回滚均沉淀为可追溯的新缺陷 Issue 与新的跨子系统回归保护用例。
- **上下游交接**：
  - 由平台 **CI-2** 触发；
  - 新开立的缺陷 Issue 自动进入 `ready_frontier`，交由 **[WF-E1](L3-wf-issue-delivery.md)** 按标准闭环修复并合入主干。

## 6. 理论依据与业界实践支撑

- **Flake 感知的肇事提交定位（Google Research）**：[Google Research《Flake Aware Culprit Finding》](https://research.google/pubs/flake-aware-culprit-finding/)在大规模 13,000+ 次真实测试破坏研究中指出，由于无法对每次提交跑全量测试，提交与发现破坏之间必然存在延迟，而结合改动先验与带噪二分搜索的 Flake-Aware Culprit Finding 能在存在偶发波动的环境中以更低成本精准定位肇事提交。
- **Flaky 隔离与状态机治理**：[Google Flaky Tests 治理实践](https://testing.googleblog.com/2016/05/flaky-tests-at-google-and-how-we.html)与 [Datadog Flaky Management](https://docs.datadoghq.com/tests/flaky_management/)强调在定位阶段区分新暴露的 Flaky 用例与真实代码回归，避免无效回滚。
- **向后兼容回滚前提（Expand-and-Contract）**：依赖 [Martin Fowler《Parallel Change》](https://martinfowler.com/bliki/ParallelChange.html)在合入前保证应用代码与 Schema 解耦，使绝大多数业务提交在合并后均可零停机安全 Revert。
