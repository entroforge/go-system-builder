# WF-E1 `issue-delivery` 里程碑评论模板

本模板配套 `issue-delivery/skills/issue-delivery-git-collaboration/SKILL.md`。8 轮内环调试期间不向 Issue 发评论，仅在以下 3 个里程碑节点写入。

## 1. 开工认领（切标 `wf::in-progress` 后）

```markdown
<!-- wf-event: started -->
### 已认领并启动交付

- **分支**：`feat/i42-cat-03-product-publish`
- **工作树**：`../.worktrees/i42-cat-03`（Slot `#2`）
- **目标 AC**：`AC-1`, `AC-2`
```

## 2. 阻塞升级（切标 `wf::blocked` / `wf::blocked-design` / `wf::wait-human` 后）

```markdown
<!-- wf-event: blocked -->
### 交付暂停（`wf::blocked`）

- **原因**：Investigator 根因修复后同根因连续 2 轮未收敛（或：触发 Gate 5 存量测试红线 / 发现上游规格冲突）
- **保留分支**：`feat/i42-cat-03-product-publish`
- **建议人工动作**：请核对下方根因与轨迹；调整后在评论区回复 `/retry`（或审批存量测试改动后回复 `/approve-test-diff`）即可续跑。

<details>
<summary>收敛轨迹（Trajectory Ledger）</summary>

| 轮次 | 阶段 | 指纹 / 裁决 | 摘要 |
| --- | --- | --- | --- |
| 1 | Phase 2 | `AC-1\|...` | HTTP 200 instead of 422 |
| 2 | Phase 3 (r1) | `code_defect` | PublishCommandHandler missing stock guard |

</details>
```

## 3. 交付就绪（推 PR 并切标 `wf::in-review` 后）

```markdown
<!-- wf-event: pr_opened -->
### 局部黑盒验收通过，已开启 PR/MR

- **PR / MR**：#128（合并后自动 `Closes #42`）
- **分支**：`feat/i42-cat-03-product-publish`（本地 Slot 与 Worktree 已回收）
- **收敛统计**：黑盒负反馈 `2 / 8` 轮，根因调查 `0` 次
- **治理门禁**：静态底线通过，`validate_test_suite.py` 6 项门禁全绿
```
