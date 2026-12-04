---
name: issue-forge-cli
description: Project-wide Layer-1 governance skill for Issue-as-the-Bus platform primitives and unified GitHub CLI (gh) / GitLab CLI (glab) usage — defining the 4-dimension orthogonal label taxonomy (wf::*, type::*, sub::*, risk::*), native Issue-Branch-PR linking, safe non-interactive CLI idioms, and platform traps. Applies universally across all humans and workflows regardless of which delivery workflow is installed.
category: governance
version: 1.1.0
---

# Issue Forge CLI（项目全局“Issue 即总线”与 `gh` / `glab` 公共原语规范）

本 Skill 是**整个项目的第一层（Layer 1）公共 Issue 平台规范**：确立 GitHub / GitLab 原生 Issue 作为全项目唯一的**人类看板、Agent 调度总线与审计时间线**，并沉淀 `gh` / `glab` 的安全调用原语与平台避坑清单。

任何具体工作流的消费触发、认领步骤、评论模板与权限边界，均不在本 Skill 中耦合，而是在对应工作流目录的 `<workflow>-git-collaboration` Skill（Layer 2）中独立定义并随工作流安装。

## 0. 适用与不适用

- **适用**：全项目任何人或 Agent 通过 `gh`（GitHub）或 `glab`（GitLab）读写 Issue、维护四维正交标签、建立原生 Issue-Branch-PR 绑定与查询依赖状态。
- **不适用**：Git 主干与分支命名宪法（归 Layer 1 `skills/git-branch-governance/SKILL.md`）；单个工作流的专属派单/认领/评论协议（归对应工作流目录下的 `<workflow>-git-collaboration` Skill）。

## 1. “Issue 即总线”四维正交标签字典

全项目严禁在 Issue 之外另建独立的影子任务表或状态数据库。所有看板状态与分类统一收口为四组正交前缀标签：

| 维度 | 前缀 | 合法取值 | 互斥性 | 作用 |
| --- | --- | --- | --- | --- |
| **看板状态** | `wf::` | `wf::ready` / `wf::in-progress` / `wf::in-review` / `wf::blocked` / `wf::blocked-design` / `wf::wait-human` | 严格互斥（仅 1 个） | 人类看板与工作流状态机唯一事实源 |
| **变更类型** | `type::` | `type::feat` / `type::fix` / `type::refactor` / `type::docs` / `type::chore` | 严格互斥（仅 1 个） | 直接决定分支前缀 `<type>/...` 与 Conventional Commit 类型 |
| **子系统归属** | `sub::` | 与 `tests/TAGS.md` 的 `@sub:<subsystem>` 一致（如 `sub::catalog`、`sub::order`） | 单/多选 | 手工单无 `plan_key` 时充当分支 `<scope>`，并决定局部回归范围 |
| **风险/治理** | `risk::` | `risk::security` / `risk::migration` / `risk::breaking-api` / `risk::t4` | 可选多选 | 标识高危改动，供专项审计与人工闸口识别 |

**协作铁律**：
- **Assignee 即工作分派信号**：给某个 Bot 账号或开发者 Assign 并挂上 `wf::ready`，即表示该工作项已派发且可被消费；
- **前置依赖以远端真实状态为准**：任何依赖 Issue（正文引用或 GitLab `blocked_by` 关联）未处于 `closed` 状态前，不得进入开发实现；
- **Webhook 推 + 轮询拉双模兼容**：事件推送（GitHub Actions/Webhooks、GitLab Project Webhooks）用于低延迟唤醒，只读 `issue list` 轮询用于兜底防丢单。

### 1.1 跨工作流状态所有权矩阵（车道归属，防多工作流互踩）

所有工作流共享同一条 Issue 总线，但对 `wf::*` 标签的**生产权、消费权与禁止触碰边界**严格隔离：

| `wf::*` 状态 | 合法生产者（写入方） | 合法消费者（读取并推进方） | 严禁触碰（防踩脚红线） |
| --- | --- | --- | --- |
| `wf::ready` | 人类、`agentic-delivery-planner`、`mainline-incident`（事故闭环缺陷单） | `issue-delivery`（需匹配其 Bot Assignee） | `pr-remediation`、`t4-security-audit` 不得抢占或改写 |
| `wf::in-progress` | `issue-delivery`（认领成功后） | `issue-delivery` 自身单实例 | 任何其他工作流或并发实例严禁抢单或覆盖 |
| `wf::in-review` | `issue-delivery`（提 PR 后）、`pr-remediation`（自愈重推后） | 人类 Reviewer、`t4-security-audit`（只读审计）、`pr-remediation`（仅在 CI 持续失败 / Rebase 冲突 / `Request Changes` / `t4_reject` 触发时） | `issue-delivery` 交接后不再回写；任何自动工作流不得擅自 Merge PR |
| `wf::blocked` | `issue-delivery`（前置依赖未闭环/环境阻塞）、`t4-security-audit`（`t4_reject`） | 人类或上游依赖解除后由 `/retry` 重新置回 `wf::ready` | 阻塞未解除前严禁静默切回 `wf::in-progress` |
| `wf::blocked-design` | `issue-delivery`、`pr-remediation`（锁定规格冲突，附 DCR） | 人类架构师（审批并修订规格后手工置回 `wf::ready`） | 任何 Agent 严禁绕过规格或自行解除 |
| `wf::wait-human` | 任意工作流（人工红线 `exit 2`、不可逆 DDL、熔断耗尽、Dry-Run 待批） | 人类决策者（通过 `/retry`、`/approve-test-diff` 或显式审批解除） | 未获人类明确指令前，任何工作流严禁自动重试 |

## 2. 原生 Issue-Branch-PR 绑定原语

分支名严格遵循 `skills/git-branch-governance/SKILL.md`（`<type>/i<issue_id>-<scope>-<slug>`）：

- **GitHub（原生绑定）**：使用 [`gh issue develop <id> --base main --name <branch>`](https://cli.github.com/manual/gh_issue_develop) 创建与 Issue 原生绑定的分支；用 `gh pr create --body-file <file>` 创建 PR，正文尾带 `Closes #<id>`。
- **GitLab（原生绑定）**：推送合规分支后用 `glab mr create --source-branch <branch> --target-branch main --remove-source-branch --squash-before-merge` 创建 MR，正文尾带 `Closes #<id>`。

双平台完整等价命令见 `references/gh-glab-cheatsheet.md`。

## 3. `gh` 与 `glab` 五条安全调用铁律（避坑清单）

1. **长文本一律走文件或 stdin，禁行内拼接**：凡含反引号（`` ` ``）、`$`、引号或多行 Markdown 的正文/评论，GitHub 用 `--body-file <file>`，GitLab 用 `-m "$(cat <file>)"` 或 stdin，防止 Shell 转义损坏内容。
2. **`glab issue list` 无 `--state` 参数**：默认仅列 `open`；查已关闭用 `--closed`，查全部用 `--all`。
3. **双平台标签互斥差异**：`glab` 必须用 `--label` / `--unlabel`（禁 `+label` / `-label`），且 Scoped Label（含 `::`）传新 `--label "wf::..."` 会自动替换同作用域旧标签；GitHub 无原生互斥，切状态时**必须**同时显式 `--remove-label` 清除旧 `wf::*` 标签。
4. **JSON 字段与状态大小写归一化**：编号（`number` vs `iid`）、正文（`body` vs `description`）、链接（`url` vs `web_url`）、状态（`"CLOSED"` vs `"closed"`，统一按 `.lower() == "closed"` 判定）。
5. **非交互与零 Shell 注入**：直接调用原生 `gh` / `glab`（禁自造中间封装层），程序化调用传 `argv` 数组（`shell=False`）、显式传齐非交互参数（防触发编辑器挂起），读取一律加 `--json` / `-F json`。

## 4. 一句话红线

> Issue 是全项目唯一任务总线与看板：四维正交标签、Assignee 分派、`gh`/`glab` 非交互机读调用、原生绑定分支与 `Closes #<id>`，绝不在 Issue 之外再造影子状态库。

## 5. 官方文档依据

- [GitHub CLI Manual — `gh issue develop`](https://cli.github.com/manual/gh_issue_develop) & [`gh issue`](https://cli.github.com/manual/gh_issue)
- [GitHub Docs — Events that trigger workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)
- [GitLab Docs — `glab issue create`](https://docs.gitlab.com/cli/issue/create/) & [Webhook events](https://docs.gitlab.com/user/project/integrations/webhook_events/)
- [GitLab Official `glab` AI Skill](https://gitlab.com/gitlab-org/ai/skills/-/blob/main/skills/glab/SKILL.md)
