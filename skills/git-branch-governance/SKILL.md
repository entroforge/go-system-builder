---
name: git-branch-governance
description: Project-wide Layer-1 governance skill for Trunk-Based Development, Google Small CL / Live-at-Head discipline, 5-in-1 self-describing branch and worktree naming (<type>/i<issue_id>-<scope>-<slug>), multi-worktree isolation, pre-branch remote uniqueness checks, Conventional Commits, and Squash Merge invariants. Applies universally across all humans and workflows regardless of whether issue-delivery is enabled.
category: governance
version: 1.1.0
---

# Git Branch Governance（项目全局 Git 主干开发与分支治理宪法）

本 Skill 是**整个项目的第一层（Layer 1）公共 Git 治理宪法**，无论是否启用 `issue-delivery` 或其他自动化工作流，所有人类开发者与 Agent 均须共同遵守。

各具体工作流（如 `issue-delivery`、`pr-remediation`、`t4-security-audit`）的专属协作动作（何时认领、何时建分支、何时写评论）下沉到对应工作流目录的 `<workflow>-git-collaboration` Skill 中按需渐进式披露。

## 0. 适用与不适用

- **适用**：项目内所有创建分支、管理并行 Worktree、同步主干、规范提交/PR 标题、执行合并与清理分支的场景（平台无关，适用于 GitHub、GitLab 及本地裸仓）。
- **不适用**：GitHub/GitLab 平台 CLI 语法与标签体系（归 Layer 1 `skills/issue-forge-cli/SKILL.md`）；单个工作流的专属派单/认领/评论协议（归对应工作流目录下的 `<workflow>-git-collaboration` Skill）。

## 1. 核心工程理念（Google + Trunk-Based 范式）

1. **单一主干事实源（Trunk-Based / Live at Head）**：全仓仅维护唯一长期主干 `main`，杜绝 `develop` 与长生命周期特性分支。短分支目标生命周期 **≤ 24–48 小时**，以自动化测试与 Merge Queue 保障主干常绿，而非靠复杂分支拓扑兜底。
2. **原子小变更 + Squash Merge**：严守 **`1 Issue = 1 Branch = 1 PR = 主干 1 原子提交`**。分支内允许过程 checkpoint 提交，合入 `main` 时强制 Squash，确保任意变更有问题均可单 Commit 秒级 `git revert`。
3. **四位一体双向自解释（零外部映射表）**：Issue、Branch、Worktree、PR 共享同一确定性主键 `i<issue_id>`，凭任意一个对象都能 O(1) 反推出其余三个。

| 维度 | 确定性格式 | 双向反推 |
| --- | --- | --- |
| **Issue** | `#42` + 正交标签（`wf::*` / `type::*` / `sub::*`） | 唯一任务与看板事实源 |
| **Branch** | `feat/i42-cat-03-product-publish` | 正则直接反解 `type`、`issue_id=42`、`scope=cat-03` |
| **Worktree** | `../.worktrees/i42-cat-03` | 多路并发零目录冲突，与分支主键严格一致 |
| **PR / MR** | 标题 `feat(cat-03): <summary> (#42)`；正文尾 `Closes #42` | 合并自动关单；CI 失败直接从分支名反查原 Issue |

## 2. 唯一分支与 Worktree 命名语法（确定性派生，禁止自由发挥）

```text
Branch:   <type>/i<issue_id>-<scope>-<slug>
Worktree: ../.worktrees/i<issue_id>-<scope>
```

| 片段 | 唯一合法来源 | 格式与长度约束 | 说明 |
| --- | --- | --- | --- |
| `<type>` | 由 Issue 的 `type::*` 标签映射（无标签默认 `feat`） | 仅允许 `feat` / `fix` / `refactor` / `docs` / `chore` | 前缀即变更意图与 CI 分流依据（如 `docs/` 免跑全量 E2E） |
| `i<issue_id>` | 托管平台原生 Issue 编号（如 `#42` → `i42`） | `i` + 纯十进制正整数 | **全局唯一主键**，区分于 `plan_key` 与 PR 号 |
| `<scope>` | 有 `plan_key` 取其小写（如 `cat-03`）；手工临时单取 `sub::*` 子系统名（无则取 `core`） | `[a-z0-9-]+` | 同时兼容规划拆单与人工临时提单 |
| `<slug>` | 英文能力短名（优先复用对应黑盒文件名 `<object>-<capability>`） | 小写 kebab-case，`≤ 32` 字符 | **分支总长严控 ≤ 64 字符**（兼容 Docker/K8s/预览域名） |

**全局门禁正则**（由仓库 Branch Protection / CI 门禁直接拦截，正反例与 `git ls-remote` 查重范式见 `references/naming-and-gates.md`）：

```regex
^(feat|fix|refactor|docs|chore)/i[1-9][0-9]*-[a-z0-9]+(?:-[a-z0-9]+)*$
```

## 3. 多 Worktree 并行五条铁律

1. **建前必查重（Git Ref 即唯一性锁）**：开分支前强制执行 `git ls-remote --heads origin "*/i<issue_id>-*"`。远端已存在即复用（续跑或 PR 修复），**严禁**同一 Issue 派生第二条分支。
2. **单一目标主干，严禁分支套分支**：所有并发分支一律从 `origin/main` 拉出并合回 `main`。前置依赖 Issue 未关闭（未入主干）前，下游禁止开分支，杜绝连环 Rebase 地狱。
3. **严禁在途 Worktree 互相合并**：并行 Worktree 各自独立同步 `origin/main`，**绝对禁止**将一个在途 Worktree 分支合并到另一个在途 Worktree 分支。
4. **用完即回收，脏现场永不强删**：工作树干净且任务退出时执行 `git worktree remove <path>`；存在未提交改动时**严禁** `--force` 强删，必须保留现场。
5. **随合即焚（Zero Stale Branches）**：仓库开启平台原生“合并后自动删除源分支”；已关闭 Issue 残留的孤儿远端分支定期只读核对并清理。

## 4. 提交、PR 标题与合入规范

1. **Conventional Commits**：
   ```text
   <type>(<scope>): <imperative summary> (#<issue_id>)
   ```
   禁止 `"Fix bug"`、`"Update code"`、`"Phase 1"` 等无上下文描述。
2. **原生关单锚点**：PR/MR 正文末尾必含 `Closes #<issue_id>`，合并入主干自动关单。
3. **强制 Squash Merge**：主干只保留单 Issue 压缩后的单一原子提交；破坏性变更必带 `BREAKING CHANGE:` 并遵从向后兼容演进规范。

## 5. 一句话红线

> 唯一主干 `main`、唯一命名 `<type>/i<issue_id>-<scope>-<slug>`、建前查重、禁分支套分支、禁跨 Worktree 互合、Squash 合入随合即焚。

## 6. 理论与业界依据

- [Software Engineering at Google — Ch.16 Version Control and Branch Management](https://abseil.io/resources/swe-book/html/ch16.html)
- [Google Engineering Practices — Small CLs](https://google.github.io/eng-practices/review/developer/small-cls.html) & [Writing Good CL Descriptions](https://google.github.io/eng-practices/review/developer/cl-descriptions.html)
- [Trunk-Based Development — Short-Lived Feature Branches（含 Agentic Coding 与 Multi-Worktree 契约）](https://trunkbaseddevelopment.com/short-lived-feature-branches/)
- [Conventional Commits 1.0.0 Specification](https://www.conventionalcommits.org/en/v1.0.0/)
