# WF-E2 PR 自愈资源包

可见、可安装的 ZCode 动态工作流资源包。资源仓库只保存源包与构建产物；目标项目通过 `install.py` 安装到 `.agents/skills/` 与 `.zcode/workflows/`。

## 目录

```text
skills/pr-remediation/
  SKILL.md
  README.md
  references/
    agents-md.md
    personas/
  schemas/
  scripts/
    install.py
    pr_remediation_runtime.py
    artifact_io.py
    validate_pr_remediation.py
    pr_remediation_dcr.py
    audit_pr_remediation.py
    test_*.py
  tools/workflow-kit/
    core.ts
    core.test.ts
    body.ts
    build.py
    facade.d.ts
    verify.sh
  tests/
    fixtures/
    fake-adapter.ts
    real-git-adapter.ts
    real-git.test.ts
workflows/
  pr-remediation.dwf.ts
```

## 安装

```bash
python3 -S skills/pr-remediation/scripts/install.py \
  --target /path/to/project \
  --ignore-zcode
```

安装落点：

- `/path/to/project/.agents/skills/pr-remediation/`
- `/path/to/project/.zcode/workflows/pr-remediation.dwf.ts`

`--force` 允许覆盖已有 WF-E2 Skill；安装器不会覆盖目标项目 `AGENTS.md`。

## 默认安全边界

- `applySideEffects=false`
- `applyApproved=false`
- 未同时显式开启时，工作流在 Phase 3 返回 `wait_human` 并保留 Worktree。
- `exit 2` JSON 人工红线立即 `wait_human`，不重试、不派发 Investigator。
- 所有外部副作用通过 `effects.json` 幂等账本记录。

## WF-E1 owner 依赖

本包不复制以下资源，只通过 `issueDeliveryRoot` 引用：

- `.agents/skills/issue-delivery/scripts/slot_manager.py`
- `.agents/skills/issue-delivery/scripts/run_checks.py`
- `.agents/skills/issue-delivery/scripts/validate_write_scope.py`
- `.agents/skills/issue-delivery/schemas/repair-contract.schema.json`
- `<issueDeliveryRoot>/tools/validate_test_suite.py`

## 验证

```bash
skills/pr-remediation/tools/workflow-kit/verify.sh
```

验证使用独立临时夹具和本地 bare Git remote，不执行外部 push、PR、Review 或 Issue 副作用。
