# WF-E1 Issue Delivery Skill

`issue-delivery` 是可安装的 WF-E1 执行层 Skill 包：零配置、零中间 JSON 交接，直接消费 GitHub/GitLab 原生标准 Issue，在隔离热环境中完成实现、局部黑盒验收、只读根因调查和唯一 PR/MR 发布。

资源仓库只保存可见源包与构建入口；安装后的 `.agents/` 与 `.zcode/` 属于目标项目运行态。

## 双布局

资源仓库布局：

```text
<resource-repo>/
├── tools/
│   ├── json_schema.py
│   └── validate_test_suite.py
├── skills/
│   ├── blackbox-test-governance/
│   ├── slice-implementation/
│   ├── readonly-root-cause-investigation/
│   ├── git-branch-governance/
│   └── issue-forge-cli/
└── issue-delivery/
    ├── skills/
    │   ├── issue-delivery/
    │   │   ├── SKILL.md
    │   │   ├── references/{agents-md.md,personas/,blueprint/}
    │   │   ├── schemas/
    │   │   ├── scripts/{install.py,test_install.py,...}
    │   │   └── tools/workflow-kit/{build.py,issue-delivery-core.ts,issue-delivery.body.ts,verify.sh}
    │   └── issue-delivery-git-collaboration/
    └── workflows/
        └── issue-delivery.dwf.ts      # 源布局构建产物
```

安装后的目标项目布局：

```text
<target>/
├── .agents/skills/
│   ├── issue-delivery/
│   │   ├── SKILL.md
│   │   ├── references/
│   │   ├── schemas/
│   │   ├── scripts/
│   │   └── tools/
│   │       ├── json_schema.py
│   │       ├── validate_test_suite.py
│   │       └── workflow-kit/
│   ├── issue-delivery-git-collaboration/  # 随 issue-delivery 共装
│   ├── blackbox-test-governance/
│   ├── slice-implementation/
│   ├── readonly-root-cause-investigation/
│   ├── git-branch-governance/
│   └── issue-forge-cli/
└── .zcode/
    └── workflows/issue-delivery.dwf.ts
```

## 安装

在资源仓库根目录执行：

```bash
python3 skills/issue-delivery/scripts/install.py \
  --target /absolute/path/to/project \
  --ignore-zcode
```

| 参数 | 行为 |
| --- | --- |
| `--target` | 必填；目标项目根目录 |
| `--force` | 替换已存在的 `issue-delivery` Skill 与生成的工作流 |
| `--ignore-zcode` | 向目标 `.gitignore` 幂等追加 `/.zcode/` |

安装器执行以下步骤：

1. 校验目标不是资源仓库或 Skill 包自身；
2. 在目标目录内创建临时 staging，复制完整 `issue-delivery` 与其第二层协作 Skill `issue-delivery-git-collaboration`；
3. 把资源仓库根 `tools/json_schema.py` 与 `tools/validate_test_suite.py` 复制到安装 Skill 的 `tools/`；
4. 确保五个第一层全局治理 Skill（执行三件套 + `git-branch-governance` + `issue-forge-cli`）存在；缺失时从资源仓复制，已存在时默认且始终不覆盖；
5. 调用包内 `tools/workflow-kit/build.py --output <target>/.zcode/workflows/issue-delivery.dwf.ts`；
6. 提交 staging；任一步失败时恢复旧 Skill、旧工作流和旧 `.gitignore`，清理 staging 与本次创建的空目录。

安装器不读取或修改目标项目 `AGENTS.md`。工作流通过 `injectAgentsMd: false` 和显式读取 `references/agents-md.md` 注入公共铁律。

## 零配置约定（开箱即用）

目标项目**无需创建任何 `.issue-delivery.json` 或 `claim-receipt.json`**，安装后即可直接运行：

- `slot_manager.py` 内置默认槽位区间 `1–8`（`API_PORT=18000+SLOT_ID`、`WEB_PORT=15000+SLOT_ID`、Worktree `../.worktrees`）；
- `run_checks.py` 自动探测目标项目栈（`go.mod`、`server/go.mod`、`tsconfig.json`、`web/tsconfig.json`）并直接从 Issue `acceptance_criteria[].command` 取验收命令；
- `load_issue.py` 直接校验托管平台 Issue 原生 `state`（`open`/`opened`）与可选 `assignees`。

## 运行入口

安装后由 ZCode 加载：

```text
<target>/.zcode/workflows/issue-delivery.dwf.ts
```

关键参数：

- `issue`：**唯一必填参数**（标准 Issue 编号或 URL）；
- `expectedClaimant`：可选，传入时核验位于 Issue 原生 `assignees`；
- `projectRoot`：目标项目根目录（默认 `.`）；
- `skillRoot` / `skillsRoot` / `validateTestSuiteScript`：默认指向 `.agents/skills/issue-delivery` 及其工具；
- `platform`、`baseRef`、`smokeMode`：按交付环境设置。

自定义安装位置时必须同步传入 `skillRoot`、`skillsRoot` 和 `validateTestSuiteScript`。

## 安全与产出边界

- `1 Issue = 1 Branch = 1 PR`；WF-E1 不 merge。
- Builder 只写 `write_paths`；Tester 只写 `tests/` 与允许的 artifact；Investigator 对业务代码、测试、docs 零写入。
- 证据只写 gitignored `.artifacts/<plan_key>/` 或仓库外目录。
- `exit 2` JSON 红线立即进入 `wait_human`，保留 Worktree，不自动重试。
- mock/fake 通过结果不得写成真实 AC 或 Evidence Pack 结论；未执行项必须列入 `notCovered`。

## 验证

资源仓库根目录执行一键验证：

```bash
skills/issue-delivery/tools/workflow-kit/verify.sh
```

它依次运行 Python 测试、TS core 测试、临时产物 `build --check`、R1–R7 audit、临时目标安装 smoke，以及安装后构建与审计复核。

只运行安装契约测试：

```bash
python3 skills/issue-delivery/scripts/test_install.py -v
```

安装测试覆盖防自装、`--force`、staging 回滚、共享工具与 sibling Skill 复制、工作流生成、`.gitignore` 幂等和目标 `AGENTS.md` 不变。所有测试使用独立临时目录，不创建真实 PR，也不修改资源仓库业务文件。
