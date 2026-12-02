# L3 Rework Routing：返工与跨工作流回退

## 1. 范围

本篇定义工作流内部和跨工作流的返工路由，包括：

- 局部阶段修订；
- 审查返工；
- 调查与修复循环；
- 完整验证重跑；
- 验收和发布驳回；
- Implementation 回退 Program Design 或 Requirement Design；
- 人工决定、阻塞和恢复。

S0–S11 只是关注点标签，不是路由状态。返工由工作流完成契约、权威关注点表和证据决定。

## 2. 路由类型

| 路由 | 含义 | 是否跨工作流 |
| --- | --- | --- |
| `continue` | 当前局部阶段继续下一责任或检查 | 否 |
| `revise` | 回到本工作流上游局部阶段 | 否 |
| `investigate` | 进入 Implementation 的 Investigate | 否 |
| `repair` | 进入 Implementation 的 Repair | 否 |
| `reverify` | 重新执行完整 Verify | 否 |
| `reaccept` | 返回 Accept & Audit | 否 |
| `return_to_design` | 按 target 回 Program 或 Requirement Design | 是 |
| `wait_human` | 需要人作价值、授权或范围决定 | 否，但暂停自动推进 |
| `blocked` | 无法安全继续，保留现场并返回 | 否 |

用户停止、Provider 错误、进程中断和脚本错误不是业务路由，由 resume 或 amend 处理。

## 3. 路由矩阵

### 3.1 Program Design 场景

| 来源 | 条件 | 路由 |
| --- | --- | --- |
| Charter | 项目方向或边界不清 | 继续澄清或 `wait_human` |
| Architecture | 架构无法支持目标或 REQ 组合 | `revise → architecture` |
| UI Design System | UI、Tokens 或组件库基线冲突 | `revise → ui-design-system` |
| Prototype | 用户流或交互不一致 | `revise → prototypes` |
| Shared Contracts | 共享模型、协议或平台能力不足 | `revise → shared-contracts` |
| REQ Portfolio | REQ 依赖、优先级或路线图不成立 | `revise → req-portfolio` 或回前置场景 |
| Assembly | 单场景产物缺失或过期 | 回对应场景 |
| Assembly | 跨场景冲突 | 主会话协调后回一个或多个场景 |
| Assembly | 全部场景一致 | `continue → Program Manifest` |
| Assembly | 审查耗尽 | `blocked / wait_human` |

### 3.2 Requirement Design

| 来源局部阶段 | 条件 | 路由 |
| --- | --- | --- |
| Frame Requirement | 信息不足或需价值判断 | 澄清或 `wait_human` |
| Frame Requirement | 项目基线缺失 | `return_to_design(target=program)` |
| Shape Design | 设计缺口 | `revise → Shape Design` |
| Fix Contracts | 契约与设计冲突 | `revise → Shape Design / Fix Contracts` |
| Plan Tasks | 契约不足以拆解任务 | `revise → Fix Contracts` |
| Verify Design Package | 规格或任务不可执行 | 回对应局部阶段 |
| Verify Design Package | 审查通过 | `continue → Design Manifest` |
| Verify Design Package | 审查耗尽 | `blocked / wait_human` |

### 3.3 Implementation

| 来源局部阶段 | 条件 | 路由 | 重新验证范围 |
| --- | --- | --- | --- |
| Readiness Gate | 工作流、产物、TASK 或检查未就绪 | `blocked → 前置工作流` | 缺失工作流与产物 |
| Build | TASK、契约或架构不可实现 | `return_to_design` | 受影响 TASK、REQ 和依赖 |
| Build | 普通实现或集成失败 | `continue / retry Build` | 当前 TASK 与集成检查 |
| Build | 真实产品缺陷 | `investigate` | Finding 影响范围 |
| Build | 环境阻塞 | `blocked / resume` | 原检查与现场 |
| Verify | 实现不符合设计 | `investigate` | Finding 影响范围 |
| Verify | 设计或验收基线错误 | `return_to_design` | 设计变更影响 |
| Verify | 环境失败或证据不足 | 恢复原检查 | 当前 Verify 责任 |
| Verify | 干净轮 | `continue → Accept & Audit` | 当前完整轮 |
| Investigate | 根因不明但有新假设 | `retry Investigate` | 当前 Case |
| Investigate | 无需代码变更 | `reverify` | 完整 Verify |
| Investigate | 实现缺陷 | `repair` | RepairContract |
| Investigate | 设计或契约缺陷 | `return_to_design` | 受影响设计层与 REQ |
| Investigate | 需求或授权变化 | `wait_human → return_to_design` | 需求及下游 |
| Repair | Targeted 失败 | `investigate / retry Repair` | Contract 与新证据 |
| Repair | 暴露设计缺陷 | `return_to_design` | 新 Finding 与设计影响 |
| Repair | Targeted 通过 | `reverify` | 完整 Verify |
| Accept & Audit | 材料不完整 | `reaccept` | 缺失材料 |
| Accept & Audit | 实现缺陷 | `investigate` | Finding 影响范围 |
| Accept & Audit | 设计或验收基线缺陷 | `return_to_design` | 受影响设计与实现 |
| Human Release | 批准 | `release_authorized` | 当前交付包 |
| Human Release | 搁置 | `deferred` | 完整现场 |
| Human Release | 驳回实现缺陷 | `investigate` | 驳回 Finding |
| Human Release | 驳回设计缺陷 | `return_to_design` | 驳回证据与影响 |
| Human Release | 驳回验收或审计 | `reaccept` | 对应验收项 |
| Human Release | 中止 | `aborted` | 完整历史 |

## 4. 跨工作流回退：DCR

实现工作流不能直接修改设计，也不能嵌套调用设计工作流。跨工作流回退通过 Design Change Request 完成。

DCR target：

- `requirement`：单个 REQ 的设计、契约、任务或验收问题；
- `program`：项目级架构、UI、组件库、共享模型或平台契约问题，可能影响多个 REQ。

### 触发条件

- 已批准设计无法实现；
- 契约缺失、矛盾或不可解释；
- 验收标准、场景或测试预期与需求不一致；
- 修复必须改变锁定需求、架构或契约；
- 实现证据证明当前基线不成立。

普通代码缺陷留在 Implementation 的 Investigate/Repair 回路，不为每个 Bug 重启设计。

### DCR 产物

路径：`docs/handoff/design-change-requests/DCR-<id>.json`

关键字段：

- 来源工作流和局部阶段；
- Finding 和证据；
- 当前基线 Manifest 版本；
- `target` 与 `program_scenario`；
- `impacted_req_ids`；
- 问题、影响范围和期望结果。

### 回退流程

1. 确认问题属于设计层；
2. 写入 DCR，Implementation Manifest 状态设为 `waiting_design`；
3. 保留实现、测试和审查证据；
4. 主会话展示 DCR，必要时 escalation；
5. 按 target 重开 Requirement Design 或对应 Program 场景；
6. 目标工作流生成新 Manifest，记录 `supersedes` 和 `change_request_id`；
7. Implementation 启动新 run，执行影响分析；
8. 只重做受影响局部阶段，未受影响且仍有效的证据可复用；
9. 设计变化导致的代码或行为变化必须重新经过完整 Verify。

### 重新进入 Implementation

- TASK 细节变化：从受影响 Build 任务开始；
- 契约或模块变化：从相关 Build 批次开始；
- 行为、场景或验收变化：从相关实现和完整 Verify 开始；
- 需求或架构变化：重新评估全部 TASK，默认完整 Verify；
- 仅证据修正且产品未变：可从 Verify 或 Accept & Audit 恢复，但必须说明理由。

## 5. 有界循环

| 循环 | 默认上限 | 逃逸 |
| --- | --- | --- |
| 作者—审查修订 | 3 轮 | 返回未收敛结果 |
| Investigate | 每 Case 3 轮 | 新证据不足则交人 |
| Repair | 每 Contract 3 轮 | 回 Investigate 或 DCR |
| 完整 Verify | 单次 Implementation 5 轮 | 返回全部 Finding |
| Accept & Audit 驳回 | 2 轮 | 交人决定 |

上限是控制流常量，不写进子 Agent ask。每轮使用稳定 Agent 名称；新一轮 Verify 使用新的 Reviewer 上下文。

## 6. 收敛与事实保留

以下情况停止自动循环：

- 达到上限；
- 同一根因连续失败；
- 没有新证据；
- 需要改变需求、契约或授权；
- 设计基线反复变化；
- 环境不足。

返回必须区分 `converged`、`waiting_design`、`waiting_human`、`blocked`、`exhausted`。

Finding 一确认就 report；DCR、RepairContract、Targeted 和 Verify 报告使用稳定路径；跨工作流回退不删除旧 Manifest 和历史证据；恢复优先使用 ZCode resume/amend。

## 7. 可视化

使用 board 展示 Finding 和 DCR 状态。看板只是 report 的投影，不创建第二套权威状态。
