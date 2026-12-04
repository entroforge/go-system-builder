# L4 停顿、人工闸口与运行态恢复

## 1. 停顿类型与恢复入口

| 停顿类型 | 触发机制 | 典型场景 | 标准恢复方式 |
| --- | --- | --- | --- |
| **工作流内人工决策** | ZCode 原生 `Escalation` | S0 边界定界、子系统 `00-scope.json` 范围锁定、Class C 破坏性基线确认、执行期模糊业务裁决 | 主会话向人展示证据并提问，获答后调用 `ResolveWorkflowQuestion` 继续 |
| **阶段间干净退出等待** | 工作流正常退出（不长时挂起） | `agentic-delivery-planner` Plan 完成等待人工审阅 `roadmap.md` 与 `rendered-issues/` | 人工审阅满意后执行零 Token `publish_issues.py --apply` |
| **平台 PR 治理等待** | 托管平台 PR 状态检查 / Review Gate | T4 高危合并审批、CI 删测/`.skip` 红线告警（`exit 2`） | 人工在 PR 批准（或要求修改）后由平台触发合并或原地修复 |
| **用户主动暂停** | Workflow `stopped` | 用户手动暂停、错峰执行或成本控制 | `ResumeWorkflowRun` |
| **Provider / 进程中断** | Workflow `stopped`（`provider` / `interrupted`） | 鉴权过期、额度耗尽、宿主机重启或进程退出 | 修复外部原因后 `ResumeWorkflowRun` |
| **脚本异常** | Workflow `errored` | 编排脚本类型错误、未捕获异常或产物发布失败 | 修复 `.dwf.ts` 后 `AmendWorkflow` |
| **动态拓扑待补** | `hole()` | 下一步子拓扑必须由前序运行发现决定 | 主会话填写受约束 body 后调用 `FillWorkflowHole` |
| **前置阻塞 / 设计冲突** | Workflow 返回 `blocked` / `waiting_design` | `depends_on` 未关闭、熔断未收敛、或触发 DCR（`blocked::design`） | 解除阻塞或刷新 Issue 锚点后重入工作流 |

## 2. 七大人工闸口（Human-in-the-Loop）的运行时承载

与 [L2 人机边界全景](../l2-workflows/README.md#3-人机边界与人类注意力预算全景human-in-the-loop) 一一对应，不同闸口采用最匹配其等待周期的承载方式，避免把天级人工审阅锁死在长时运行进程里：

| 人类闸口 | 所属层 | 运行时承载机制 | 附带审阅材料 |
| --- | --- | --- | --- |
| **1. S0 愿景与边界定界** | 设计层 | 自由人机对话直接确认 | Charter、Context Map、架构 ADR |
| **2. 子系统演进范围锁定** | 设计层 | 工作流内 `Escalation` | 子系统 `00-scope.json`（演进台阶与 `outOfScopeList`） |
| **3. 交付计划 Plan → Apply** | 设计层 | **Plan 干净退出 + 人工手动 `--apply`** | `roadmap.md` + `rendered-issues/` 5 区块预览 |
| **4. Class C 破坏性基线变更** | 设计层 | 工作流内 `Escalation` | 基线变更短说明与受影响子系统/活跃 Issue 清单 |
| **5. 熔断未收敛 / 设计冲突（DCR）** | 执行层 | 工作流退出为 `blocked` / `waiting_design` | Investigator 根因报告、Evidence Pack 或 DCR 文件 |
| **6. 测试安全红线告警** | 执行层 | PR CI `exit 2` 拦截 + 平台人工确认 | CI 删测/`.skip`/断言缩水 Diff 报告与 `Test Diff Justification` |
| **7. T4 高危合并审批** | 执行层 | 平台 PR 强制 Approval Gate | T4 只读专项安全/迁移审计报告 + 子系统全量 CI 绿灯 |

### Escalation 治理规则

- 仅暂停发出 `Escalation` 的当前子 Agent，其他独立并发分支继续推进；
- 每次 `Escalation` 必须附带问题摘要、精确证据文件路径、备选影响范围与期望响应人；
- **沉默、超时与过往授权均不构成批准**；
- 同一个 `ask` 最多触发 3 次 `Escalation`，防止子 Agent 反复打扰人类。

## 3. 执行层运行态中断恢复协议

执行层持有本地 Worktree、热环境端口、独立数据库与跨会话状态，中断恢复必须遵循**先核对现实世界状态，再决定复用或重建**的幂等原则：

### 3.1 隔离 Worktree 与分支恢复
- **可安全复用**：目标 Worktree（`../.worktrees/<plan_key>`）与分支 `feat/<plan_key>-<slug>` 存在且无损坏锁文件（`.git/index.lock`），未提交改动均落在合法白名单内 → 清理残留锁后直接复用原 Worktree 继续当前阶段；
- **异常重建**：Worktree 损坏或存在越界未提交脏文件 → 保留错误现场快照至 `.artifacts/<plan_key>/recovery/` 后，从远端分支最新提交重新 checkout 干净 Worktree。

### 3.2 热环境与隔离槽位回收
- 进程意外中断可能遗留孤儿进程或占用端口；恢复执行 Phase 0 探针时，若目标 `SLOT_ID` 的 `/healthz` 不可达但端口被占用，先清理该槽位残留进程与异常连接，再拉起热环境并确认数据库迁移处于最新态；
- 若工作流已进入 `blocked` 或 `waiting_design`，**停服释放端口与计算资源，但保留 Worktree 分支与 `.artifacts/<plan_key>/` 证据目录**，确保人工或后续恢复可零损接续。

### 3.3 跨会话直连中断恢复
- WF-E1 运行期内采用零文件内存直传并逐轮调用 ZCode `report()`，中间诊断、轮内澄清与 `Trajectory Ledger` 由 ZCode journal 原生持久化；
- 中断后通过 `ResumeWorkflowRun` 重放 journal 即可无损恢复当前轮次与轨迹状态，不要求从头重跑已通过的前置阶段；终态退出时统一渲染 `delivery-summary.md`。

### 3.4 `publish_issues.py --apply` 幂等断点续传
- 远端提单按拓扑序逐条执行，**每创建或更新一条 Issue 立即将 `external_issue_ref` 回写至 `issues-plan.json`**；
- 网络抖动或限流中断后，只需直接重跑同一条 `publish_issues.py --apply` 命令：已回写且内容未变的条目自动跳过，未同步条目按 `plan_key` 先查远端再建/更新，绝不产生重复 Issue。

### 3.5 PR CI 失败原地恢复
- 平台 CI 失败不新建分支、不另开 Issue；恢复入口直接绑定原 PR 对应分支与 Worktree，拉取 CI 失败日志与 Trace 后切回 Phase 1 原地修复并 `git push` 重触发 CI。

## 4. `hole()` 动态填充治理

`hole()` 仅用于编译期确实无法预知局部子拓扑的场景（如根据前序扫描动态决定并发分支结构），严禁用来绕过蓝图契约：
- 确定性门禁、独立交叉审查与人工闸口之前不得插入 `hole()`；
- `hole()` 填充的代码必须保持所在工作流的输入输出契约不变，且不能出现在 fan-out 回调内部；
- 每次填充须在 run report 中记录原因与影响范围，形成完整审计轨迹。

## 5. Checkpoint 与 `Resume` / `Amend` / 新 Run 选择

### 5.1 阶段级确定性 Checkpoint
- **设计层**：各资产目录权威规格、`audit-report.json`、`issues-plan.json`、`rendered-issues/` 与 `ASSETS.md` 登记行；
- **执行层**：Worktree 分支提交、`.artifacts/<plan_key>/r<N>/` 证据包与修复契约、`tests/FLOWS.md` 与 PR CI 记录；
- 所有关键结论与失败现场一经落地即刻 `report` 并发布 `artifact`。

### 5.2 三种恢复操作的选择边界

| 操作 | 适用场景 | 缓存行为 |
| --- | --- | --- |
| **`ResumeWorkflowRun`** | 同一脚本因暂停、Provider 或进程中断而 `stopped` | 重放 journal，保留已完成步骤缓存 |
| **`AmendWorkflow`** | 需要修复编排脚本、调整提示词、切换模型或并发度 | 仅重跑受变更影响的下游步骤，未变步骤命中缓存 |
| **启动新 Run** | 新子系统/新波次设计、新 Issue 领取、或外部世界状态发生大变化需重新读取 | 全新 journal，通过仓库事实源（`ASSETS.md` / Issue / Git 分支 / `tests/FLOWS.md`）接续 |

### 5.3 恢复前必查清单
1. 确认当前 run 状态（`stopped` / `errored` / `waiting_question`）及未决 `Escalation`；
2. 核对已发布 artifact 与仓库磁盘产物是否完整；
3. 核对外部副作用状态与 journal 是否一致（如远端 Issue 是否已建、PR 是否已推、槽位端口是否残留），见 [L4 Workflow Runtime](L4-workflow-runtime.md)；
4. 确认不会因重跑引发重复提单、重复合并或重复回写。

## 6. 缓存友好编写规则

- 子 Agent 名称使用稳定业务标识（如 `builder·CAT-03`、`tester·CAT-03`、`audit-final·catalog`），不包含随机串或 `run.id`；
- 同一 Issue 周期内的 Builder/Tester 复用同一名称保留上下文；熔断 Investigator 与设计终审使用带轮次的新名称以强制清零上下文；
- `ask` 只传精确文件路径与结构化摘要，不内嵌大文件全文；
- 循环上限等可调阈值放在脚本控制流中，不写入 `ask` 文本，避免调参导致全量缓存失效。

## 7. 跨工作流恢复总原则

工作流之间完全解耦、不共享 journal 也不互相 resume。跨工作流接续一律以**仓库与平台上的唯一事实源**为准：
- 设计层下游通过根目录 `ASSETS.md` 发现并读取上游资产目录；
- 执行层通过托管平台标准 Issue（5 区块正文 + 隐藏 `issue-envelope`）、Git 分支状态与 `tests/FLOWS.md` 重建完整上下文。
## 8. 理论依据与业界实践支撑

本规范的“Journal 重放恢复 + 副作用幂等隔离 + Plan/Apply 干净退出”体系，直接建立在现代持久化执行（Durable Execution）与 IaC 运维实践之上：

- **持久化执行与事件历史重放（Temporal Durable Execution）**：[Temporal 官方关于 Events 与 Event History 的架构文档](https://docs.temporal.io/workflow-execution/event)展示了工业级长时工作流的核心原理——平台通过只追加（append-only）的持久化事件历史记录每一步状态，使工作流在进程崩溃或机器重启后可精确重放恢复；同时明确警示：**绝不要把可能失败的非幂等外部副作用直接混入重放控制流中**，而应将其隔离在具备幂等键的独立执行单元中，必要时通过 Reset / Continue-As-New 重建干净运行态。这与本体系“ZCode `journal` 管单次重放、`world.run` 与 `plan_key` 管外部副作用幂等、跨工作流以 `ASSETS.md` / Issue / `tests/FLOWS.md` 为唯一事实源接续”的设计完全一致。
- **长等待闸口的 Plan / Apply 解耦**：参照 [HashiCorp Terraform Saved Plan 与 Apply 实践](https://developer.hashicorp.com/terraform/cli/commands/apply)，对于等待周期可能跨越数小时甚至数天的人工决策（如审阅整批交付计划与拆单预览），不让工作流进程无限挂起占用状态，而是产出可审阅的确定性制品后干净退出，待人工确认后再触发零 Token 幂等 `--apply`，兼顾了人类审批体验与系统运行态简洁性。
