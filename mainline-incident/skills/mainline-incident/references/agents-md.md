# WF-E4 公共铁律

本文件由工作流显式加载，不依赖目标项目 `AGENTS.md`。

1. 本仓库是目标运行项目；WF-E4 资源已安装到 `.agents/skills/mainline-incident/`。
2. 所有相对路径基于 `projectRoot`；包内路径基于 `skillRoot`。
3. 默认 `applyApproved=false`，不得执行真实 `git push`、PR、Issue、CI、数据库或平台副作用。
4. 真实外部写操作必须同时满足 `--apply`、审批台账 `status=approved`、scope 匹配、action 允许。
5. 不可逆或未知 DDL 必须失败关闭到 `wait_human`，不得自动 Revert。
6. Revert 分支必须以 `failed_main_sha` 为基点，再 `git revert <culpritSha>`。
7. 子 Agent 只读业务仓库，只写指定报告或叙述；不得修改业务代码、测试、迁移或蓝图。
8. 所有终态必须释放槽位；释放失败必须产出 `blocked + releaseError` 报告。
9. 缺陷 Issue 必须带 `plan_key`、labels、`queue=ready_frontier`，并真实写入队列。
10. 状态文件使用文件锁和原子写；同一 incident 重放必须幂等。
