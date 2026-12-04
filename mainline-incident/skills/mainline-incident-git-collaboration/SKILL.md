---
name: mainline-incident-git-collaboration
description: Layer-2 workflow collaboration skill for WF-E4 (mainline-incident) — governing Revert-First emergency branches off origin/main, strict prohibition on direct pushes to main or roll-forward business edits, irreversible DDL wait-human gates, approvalRef-gated side effects, and defect Issue dispatch back to wf::ready after revert merge. Installed alongside mainline-incident.
category: workflow
version: 1.0.0
---

# Mainline Incident Git & Issue Collaboration（WF-E4 主干应急止血协作范式）

本 Skill 是 **WF-E4 (`mainline-incident`) 专属的第二层（Layer 2）工作流协作范式**，仅在目标项目安装 `mainline-incident` 时随工作流一并安装。

公共 Git 主干宪法、分支命名正则与 `gh`/`glab` 公共原语见第一层 `skills/git-branch-governance` 与 `skills/issue-forge-cli`，本 Skill 只定义主干红灯应急响应的分支、审批与缺陷闭环协议。

## 1. 车道归属与触发契约

- **唯一触发事件**：
  1. `ci2_failed`：CI-2 排除 Flake / Runner 抖动后确认 `main` 持续红灯；
  2. `revert_pr_merged`：平台确认应急 Revert PR 已过 CI-1 并合入 `main`，进入缺陷 Issue 闭环。
- **核心原则（Revert-First）**：主干止血优先级高于根因修复。**严禁**在应急流程中直接修改业务代码做 roll-forward，**严禁**直推 `main`。

## 2. 应急 Revert 分支与 PR 命名

1. **分支派生**：所有应急 Revert 分支一律从最新 `origin/main` 拉出，严格遵守 `skills/git-branch-governance` 命名规范：
   - Branch：`fix/i<incident_issue_id>-mainline-revert-<short_sha>`（总长 ≤ 64 字符）
   - Worktree：`../.worktrees/i<incident_issue_id>-mainline`
   - PR / MR 标题：`fix(mainline): revert <culprit_sha> (#<incident_issue_id>)`
2. **建前查重**：开分支前强制执行 `git ls-remote --heads origin "*/i<incident_issue_id>-*"`，防止同一事故重复派生多条 Revert 分支。
3. **只做纯回滚**：分支内仅允许 `git revert <culprit_sha>` 及其必需的最小回滚修复；若存在不可逆或未知 DDL，**立即中止**并转 `wf::wait-human`。

## 3. 双重审批与副作用闸口

- 默认运行在 **Dry-Run** 模式（仅输出 culprit report、incident report 与演练计划，不写远端）。
- 所有真实外部写操作（推送 Revert 分支、用原生 `gh`/`glab` 创建 Revert PR、切换标签、发布事故回执、创建缺陷 Issue）必须同时满足：
  1. `applyApproved=true`；
  2. 提供有效且通过 scope/action 校验的 `approvalRef`；
  3. 由工作流批准后的确定性环节执行，子 Agent 严禁擅自触发 Git/平台副作用。

## 4. 事故闭环：向总线回派缺陷 Issue

当 `revert_pr_merged` 确认主干恢复绿灯后：
1. 在原肇事 Issue 或新创建的缺陷跟踪 Issue 上，按 `skills/issue-forge-cli` 用原生 `gh` / `glab` 挂载 `wf::ready` + `type::fix`（如涉及安全/数据迁移叠加 `risk::*`），并附上事故报告与复现证据链接；
2. 后续根治修复交回 `issue-delivery` 正常交付车道，本工作流不越界执行业务代码开发；
3. 释放槽位并清理干净的应急 Worktree。

## 5. 一句话红线

> `mainline-incident` 严禁直推 `main`、严禁 roll-forward 改业务代码、遇不可逆 DDL 必进 `wf::wait-human`，Revert 合入后把缺陷单以 `wf::ready` 交回交付总线。
