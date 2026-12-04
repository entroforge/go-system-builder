---
name: pr-remediation-git-collaboration
description: Layer-2 workflow collaboration skill for WF-E2 (pr-remediation) — governing in-place remediation on existing PR branches under wf::in-review (never opening a second branch or PR), force-with-lease rebase discipline, Dry-Run/approval side-effect gates, and state transitions to wf::in-review, wf::blocked-design, or wf::wait-human. Installed alongside pr-remediation.
category: workflow
version: 1.0.0
---

# PR Remediation Git & Issue Collaboration（WF-E2 原地自愈协作范式）

本 Skill 是 **WF-E2 (`pr-remediation`) 专属的第二层（Layer 2）工作流协作范式**，仅在目标项目安装 `pr-remediation` 时随工作流一并安装。

公共 Git 主干宪法、分支命名正则与 `gh`/`glab` 公共原语见第一层 `skills/git-branch-governance` 与 `skills/issue-forge-cli`，本 Skill 不重复抄录，只定义 `pr-remediation` 在共享 Issue 总线上的专属车道与操作红线。

## 1. 车道归属与触发契约

- **唯一消费车道**：仅处理关联 Issue 处于 `wf::in-review` 状态的既有 PR/MR，且必须命中以下 4 类确定性事件之一：
  1. CI-1 经 Flake/Infra 分诊后确认持续 `failed`；
  2. Merge Queue / Rebase 冲突；
  3. 人类 Reviewer 提交 `Request Changes`；
  4. WF-E3 `t4_reject` 阻断事件。
- **严禁越界**：严禁抢占 `wf::ready` 或 `wf::in-progress` 状态的 Issue（归 `issue-delivery` 车道），严禁对 Flaky、Runner 抖动或非阻断评论触发修复。

## 2. 原地续作分支协议（严禁另开分支 / 另开 PR）

1. **严守 `1 Issue = 1 Branch = 1 PR`**：自愈必须在既有 PR 源分支上原地续作，**绝对禁止**为同一 Issue 新建第二条分支或新开第二条 PR。
2. **分支校验与隔离 Worktree**：检出前先确认既有 PR 分支满足 `skills/git-branch-governance` 正则并反解 `issue_id`；在隔离 Worktree（`../.worktrees/i<issue_id>-<scope>`）中执行修复与复验，绝不污染主工作区。
3. **重推纪律**：
   - 普通修复提交直接追加到原 PR 分支后推送；
   - 仅当处理 Merge Queue / Rebase 冲突且必须重演 `origin/main` 时，才允许 `git push --force-with-lease`，**严禁**无条件 `git push --force`。

## 3. Dry-Run 与副作用闸口

- 默认运行在 **Dry-Run** 模式（`applySideEffects=false` 或 `applyApproved=false`），只产出修复补丁、复验报告与待执行计划，不执行任何远端写入。
- 仅当 **`applySideEffects=true` 且 `applyApproved=true`** 同时成立时，才允许直接通过原生 `git` / `gh` / `glab` 执行：
  - `git push`（或 `--force-with-lease`）重推原 PR 分支；
  - 用 `gh pr comment <pr_id> --body-file <file>` / `glab mr note <mr_id> -m "$(cat <file>)"` 在 PR 下发布简洁自愈回执；
  - 按 `skills/issue-forge-cli` 切换原 Issue 的 `wf::*` 状态标签。

## 4. 状态流转与终止边界

| 结局 | Issue `wf::*` 状态 | 动作与评论要求 |
| --- | --- | --- |
| 自愈修复并复验通过 | 保持 `wf::in-review` | 重推同一 PR 分支；发 1 条结构化自愈回执（含根因、修复提交 SHA、复验命令结果），交回人类 Reviewer 与 CI |
| 命中锁定规格冲突 | 切至 `wf::blocked-design` | 附 DCR（变更请求）说明冲突条款，停止修复等待架构师拍板 |
| 人工红线 `exit 2` / 3 轮熔断耗尽 / Dry-Run 待批 | 切至 `wf::wait-human` | 保留 Worktree 现场，列明阻塞点与人工介入步骤，禁止自动重试 |

## 5. 一句话红线

> `pr-remediation` 只接管 `wf::in-review` 下的既有 PR，原地续作不另开分支、双开关批准才写远端、绝不擅自 Merge PR。
