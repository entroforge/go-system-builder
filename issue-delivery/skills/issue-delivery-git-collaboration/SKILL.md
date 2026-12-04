---
name: issue-delivery-git-collaboration
description: Workflow-specific Layer-2 Git & Issue collaboration paradigm for WF-E1 (issue-delivery) — defining how an issue-delivery consumer claims bot-assigned wf::ready Issues, enforces 4-step re-entry-safe claiming without external claim-receipt files, binds native Issue branches and SLOT_ID worktrees, posts 3 low-noise milestone comments (with collapsible TrajectoryLedger), handles /retry and /approve-test-diff human wake-up commands, and hands off to CI-1 via wf::in-review without ever merging PRs. Installed alongside issue-delivery.
category: workflow
version: 1.0.0
---

# Issue-Delivery Git Collaboration（WF-E1 `issue-delivery` 专属 Git 与 Issue 协作工作范式）

本 Skill 是 **WF-E1（`issue-delivery`）工作流的第二层（Layer 2）专属协作范式**，随 `issue-delivery` 工作流一并安装。它建立在项目第一层公共治理宪法（`skills/git-branch-governance/SKILL.md` 与 `skills/issue-forge-cli/SKILL.md`）之上，明确规定 `issue-delivery` 消费者在 Issue 总线上的**触发、认领、分支绑定、里程碑留痕、人工唤醒与退场边界**。

## 0. 前置依赖与职责边界

- **前置必读（Layer 1 公共宪法）**：
  1. `git-branch-governance`：分支命名 `<type>/i<issue_id>-<scope>-<slug>`、Worktree `../.worktrees/i<issue_id>-<scope>`、建前查重与 Squash Merge；
  2. `issue-forge-cli`：四维正交标签字典、`gh` / `glab` 安全调用原语与平台避坑。
- **WF-E1 专属边界**：
  - **负责**：消费分配给 Bot 且处于 `wf::ready` 的单条 Issue，完成本地隔离开发与 8 轮黑盒验收，开启唯一 PR/MR，回写 `wf::in-review` 后立刻释放本地槽位退出；
  - **明确不做**：不扫描全仓重排规划（归 `delivery-planner`）；不等待远端 CI 或合并 PR（严禁执行 `gh pr merge` / `glab mr merge`）；不私自修改 `docs/` 锁定设计正文。

## 1. 触发与消费机制（Bot Assignee + `wf::ready`）

1. **触发条件**：当上游（`delivery-planner` 或人类）将一条 Issue **Assign 给交付 Bot 账号**并打上 **`wf::ready`** 时，持有 `issue-delivery` 工作流的消费者被唤醒。
2. **Push + Pull 双模防丢单**：
   - **主通道**：Webhook / Actions 监听 `issues`（`assigned` / `labeled`）与 `comment`（人工 `/retry`、`/approve-test-diff`）事件即时投递；
   - **兜底通道**：消费者启动或有空闲 `SLOT_ID` 时，执行一次只读队列扫描（`assignee=@me` + `label=wf::ready`），自动补领因网络抖动漏掉的工单。

## 2. 4 步防重入原子认领协议（Issue 总线即远端唯一真相）

消费者拿到候选 Issue `#<id>` 后，按以下固定顺序完成远端认领（**不在 Issue 之外另建影子任务数据库**；仅在唤起本地 Phase 0 `load_issue.py` 时生成一份一次性内存/临时 `claimReceipt` 传递 `issue_ref`、`plan_key`、`claimed_by` 做零信任核验）：

1. **实时核验归属与状态**：通过 `gh issue view` / `glab issue view` 核对 `state == open`、`assignees` 包含当前 Bot、标签含 `wf::ready` 且**不含** `wf::in-progress`。
2. **核验前置依赖全关闭**：检查 Issue 依赖清单（或 GitLab `blocked_by`）中全部前置 `#<dep>` 均为 `closed`；任一未关则跳过，保持 `wf::ready`。
3. **本机槽位锁 + 远端切标**：先在本地申请 `SLOT_ID`（1–8）并持有 `issue_<id>` 租约，随后立即将远端标签从 `wf::ready` 切为 `wf::in-progress`（防 Webhook 重试并发重入）。
4. **分支唯一性查重与 Worktree 绑定**：
   - 执行 `git ls-remote --heads origin "*/i<id>-*"`；
   - 若远端已存在 ⇒ 拉取并复用既有分支挂载至 `../.worktrees/i<id>-<scope>`；
   - 若远端不存在 ⇒ 按 `git-branch-governance` 派生唯一分支名（GitHub 优先 `gh issue develop <id> --base main --name <branch>`），基于最新 `origin/main` 创建 Worktree。

## 3. WF-E1 状态流转与终态交接表

| WF-E1 内部终态 | Issue 远端标签切换 | Worktree / Slot 处置 | 下游交接 |
| --- | --- | --- | --- |
| 认领启动 | `wf::ready` → `wf::in-progress` | 分配 `SLOT_ID` 与热环境 | 进入 Phase 1 编码 |
| `pr_opened` | `wf::in-progress` → `wf::in-review` | 停服、删 DB、**回收干净 Worktree** | 自动触发平台 CI-1；失败交 `pr-remediation` |
| `blocked` | `wf::in-progress` → `wf::blocked` | 停服释端口、**保留 Worktree 现场** | 等人工处理后在评论发 `/retry` |
| `blocked::design` | `wf::in-progress` → `wf::blocked-design` | 停服释端口、**保留分支与 DCR 证据** | 回流设计层修订规格后重打 `wf::ready` |
| `wait_human` | `wf::in-progress` → `wf::wait-human` | 停服释端口、**保留 Worktree 现场** | 等人工在评论发 `/approve-test-diff` 或回退测试 |

## 4. 低噪声里程碑评论与人工唤醒指令

8 轮内环修复（Builder ↔ Tester 内存直连与 Investigator 根因调查）**严禁每轮往 Issue 刷屏评论**；仅在 **3 个节点**按 `references/comment-templates.md` 写结构化短评：

1. **开工认领（`started`）**：记录分支名、Worktree、Slot 与目标 AC；
2. **阻塞升级（`blocked` / `blocked-design` / `wait-human`）**：简述阻塞原因与所需人工动作，并用 `<details>` 折叠 `TrajectoryLedger` 收敛轨迹表或 DCR 摘要；
3. **交付就绪（`pr_opened`）**：贴出 PR/MR 链接（含 `Closes #<id>`）、黑盒收敛统计与必要时的 `Test Diff Justification`。

### 4.1 人工评论区唤醒指令

| 评论指令 | 消费者动作 |
| --- | --- |
| `/retry` 或 `/resume` | 校验当前处于 `wf::blocked*` 后切回 `wf::ready`，复用既有分支与 Worktree 续跑 |
| `/approve-test-diff` | 人工放行 Gate 5（`exit 2`）存量测试改动红线，授权继续完成 PR 推送 |
| `/abort` | 终止当前交付，移除 Bot Assignee、切标 `wf::blocked` 并回收保留的本地槽位 |

## 5. 一句话红线

> `issue-delivery` 只消费 `assignee==bot && wf::ready`、严守 4 步防重入认领与单 Issue 单分支、仅 3 类里程碑写评、推完 PR 切 `wf::in-review` 即释放槽位退出，永不代合主干。
