---
name: pr-remediation
description: WF-E2 PR 原地自愈工作流。承接 CI-1 持续 failed、Merge Queue/Rebase 冲突、人类或 T4 Request Changes，在隔离 Worktree 中分诊、修复、确定性复验并重推同一 PR 分支；默认 Dry-Run，外部副作用需显式审批。
category: execution
version: 1.2.0
injectAgentsMd: false
---

# WF-E2 PR 自愈工作流

## 触发契约

仅处理以下确定性事件：

- CI-1 经 Flake/Infra 分诊后确认持续 `failed`；
- Merge Queue / Rebase 冲突；
- 人类 PR Review `Request Changes`；
- WF-E3 `t4_reject` 事件。

Flaky、基础设施失败和非阻断 Review 讨论不会进入修复。

## 安装

在资源仓库执行：

```bash
python3 skills/pr-remediation/scripts/install.py --target /path/to/project
```

可选：

```bash
python3 skills/pr-remediation/scripts/install.py --target /path/to/project --force --ignore-zcode
```

安装落点：

- Skill：`<target>/.agents/skills/pr-remediation/`
- Workflow：`<target>/.zcode/workflows/pr-remediation.dwf.ts`

## 运行参数

- `eventPath`：符合包内 Schema 的事件 JSON。
- `projectRoot`：目标项目根目录。
- `skillRoot`：默认 `.agents/skills/pr-remediation`。
- `issueDeliveryRoot`：默认 `.agents/skills/issue-delivery`，指向 WF-E1 owner 资源。
- `platform`：`github` 或 `gitlab`。
- `applySideEffects`：默认 `false`。
- `applyApproved`：默认 `false`。

只有二者同时为 `true` 才执行 push、PR 评论或标签写入；否则工作流返回 `wait_human` 并保留现场。

## 硬约束

- `1 Issue = 1 Branch = 1 PR`。
- 累计修复轮次最多 3 轮。
- 同一失败 2 轮升级全新只读 Investigator。
- 锁定规格冲突写 DCR 并返回 `blocked::design`。
- 人工红线 `exit 2` 立即进入 `wait_human`，不重试、不派发 Investigator。
- 所有确定性检查由 Python 脚本执行，禁止 Shell 拼接。
- 结果必须通过 `validate_pr_remediation.py --result` 回灌校验。

## 依赖

本包只引用、不复制以下 WF-E1 owner 资源：

- `.agents/skills/issue-delivery/scripts/slot_manager.py`
- `.agents/skills/issue-delivery/scripts/run_checks.py`
- `.agents/skills/issue-delivery/scripts/validate_write_scope.py`
- `.agents/skills/issue-delivery/schemas/repair-contract.schema.json`
- `<issueDeliveryRoot>/tools/validate_test_suite.py`

## 验证

```bash
skills/pr-remediation/tools/workflow-kit/verify.sh
```
