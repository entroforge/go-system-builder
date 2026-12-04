# `gh` 与 `glab` 统一命令对照与避坑手册

本手册配套 `skills/issue-forge-cli/SKILL.md`，提供日常执行层高频操作的双平台等价命令。

## 1. 高频操作双平台对照表

| 动作 | GitHub (`gh`) | GitLab (`glab`) |
| --- | --- | --- |
| 扫描 Bot 待办队列 | `gh issue list --assignee @me --label "wf::ready" --state open --json number,title,labels,assignees` | `glab issue list --assignee=@me --label="wf::ready" -F json` |
| 只读查看单条 Issue | `gh issue view 42 --json number,title,body,state,labels,assignees,url` | `glab issue view 42 -F json` |
| 校验前置依赖已关闭 | `gh issue view 41 --json state -q .state`（期望 `CLOSED`） | `glab issue view 41 -F json`（检查 `state == "closed"`） |
| 切换状态标签（认领） | `gh issue edit 42 --remove-label "wf::ready" --add-label "wf::in-progress"` | `glab issue update 42 --label "wf::in-progress"`（Scoped Label 自动替换） |
| 切换状态标签（阻塞） | `gh issue edit 42 --remove-label "wf::in-progress" --add-label "wf::blocked"` | `glab issue update 42 --label "wf::blocked"` |
| 切换状态标签（待审） | `gh issue edit 42 --remove-label "wf::in-progress" --add-label "wf::in-review"` | `glab issue update 42 --label "wf::in-review"` |
| 写入长评论（防转义） | `gh issue comment 42 --body-file /tmp/comment.md` | `glab issue note 42 -m "$(cat /tmp/comment.md)"` |
| 创建原生关联分支 | `gh issue develop 42 --base main --name "feat/i42-cat-03-product-publish"` | `git checkout -b "feat/i42-cat-03-product-publish" origin/main && git push -u origin HEAD` |
| 查看 Issue 已关联分支 | `gh issue develop --list 42` | `git ls-remote --heads origin "*/i42-*"` |
| 创建 PR / MR（禁 merge） | `gh pr create --base main --head "<branch>" --title "<title>" --body-file /tmp/pr.md` | `glab mr create --source-branch "<branch>" --target-branch main --title "<title>" --description "$(cat /tmp/pr.md)" --remove-source-branch --squash-before-merge` |
| 幂等查询已有 PR / MR | `gh pr list --head "<branch>" --state open --json number,url` | `glab mr list --source-branch "<branch>" -F json` |

## 2. 平台高频陷阱速查

1. **`glab issue list` 状态过滤**：`glab` 不支持 `--state`；默认仅返回打开态，查关闭态用 `--closed`，查全量用 `--all`。
2. **`glab` 标签增删语法**：一律使用 `--label "a,b"` 与 `--unlabel "c"`，切勿使用 `+label` / `-label`。
3. **GitHub 互斥标签不会自动替换**：GitHub 没有原生的 `::` Scoped Label 互斥机制，脚本切状态时**必须**显式 `--remove-label` 清除所有其他 `wf::*` 标签，避免同时挂着 `wf::ready` 和 `wf::in-progress`。
4. **JSON 输出字段差异**：
   - Issue 编号：GitHub 为 `number`，GitLab 为 `iid`；
   - Issue 正文：GitHub 为 `body`，GitLab 为 `description`；
   - Issue 链接：GitHub 为 `url`，GitLab 为 `web_url`；
   - 关闭态值：GitHub 为 `"CLOSED"`（大写），GitLab 为 `"closed"`（小写）——校验时统一 `.lower() == "closed"`。
5. **非交互模式防卡死**：在自动化工作流中调用 `gh`/`glab` 必须显式传齐 `--title`、`--body-file`/`--description`、`--base`/`--target-branch`，严禁省略参数触发交互式编辑器挂起。
