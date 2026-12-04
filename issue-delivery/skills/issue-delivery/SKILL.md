---
name: issue-delivery
description: WF-E1 单 Issue 切片交付与局部黑盒验收工作流。当用户已经由外部调度器或人工领取一条标准 Issue，并提供 claim receipt，要求完成 Phase 0–4、实现切片、运行真实局部黑盒、熔断只读根因调查、推送唯一 PR 并释放槽位时使用；触发语包括“WF-E1”“issue-delivery”“交付这个已领取 Issue”“单 Issue 切片交付”“领取后推送唯一 PR”。不用于未领取 Issue、设计文档编写或既有 PR 自愈。
category: execution
version: 1.0.0
injectAgentsMd: false
---

# WF-E1 单 Issue 切片交付

本 Skill 是 WF-E1 的执行层入口。它消费**外部已领取**的标准 Issue 与 claim receipt，在隔离 Worktree 和热环境中完成 Phase 0–4，最终只创建或更新一个 PR/MR，并释放本地槽位。工作流不负责原子领取，不等待远端 CI，不合并 PR。

## 触发契约

满足以下条件时运行：

- 已存在一条标准 Issue，包含 5 个可见区块或隐藏 `<!-- issue-envelope -->` 载荷；
- Issue 已由用户或外部调度器领取，并提供 claim receipt；
- 需要从实现、局部黑盒验收、失败调查一直推进到唯一 PR/MR。

缺少 Issue、claim receipt 或 `expectedClaimant` 时不要启动。未领取 Issue 先返回领取层；既有 PR 的 CI 失败或 Review 修复不属于本 Skill。

## 安装

在资源仓库根目录执行：

```bash
python3 skills/issue-delivery/scripts/install.py --target /absolute/path/to/project --ignore-zcode
```

覆盖本 Skill 并忽略目标项目中的 ZCode 运行态：

```bash
python3 skills/issue-delivery/scripts/install.py --target /absolute/path/to/project --force --ignore-zcode
```

安装器使用 staging 事务：先复制 Skill、共享工具和缺失的 sibling Skill，再调用包内 `build.py --output <target>/.zcode/workflows/issue-delivery.dwf.ts`；构建或提交失败时恢复旧 Skill、旧工作流和 `.gitignore`，并清理 staging。

安装落点：

| 资产 | 目标路径 |
| --- | --- |
| 本 Skill | `<target>/.agents/skills/issue-delivery/` |
| 第二层工作流协作 Skill | `<target>/.agents/skills/issue-delivery-git-collaboration/`（随 `issue-delivery` 共装与升级） |
| ZCode 工作流 | `<target>/.zcode/workflows/issue-delivery.dwf.ts` |
| 共享 Python 工具 | `<skillRoot>/tools/json_schema.py`、`<skillRoot>/tools/validate_test_suite.py` |
| 第一层全局治理 Skill | `<skillsRoot>/blackbox-test-governance/`、`slice-implementation/`、`readonly-root-cause-investigation/`、`git-branch-governance/`、`issue-forge-cli/` |

`--force` 同步替换 `issue-delivery` 与其专属的 `issue-delivery-git-collaboration`。第一层全局治理 Skill 已存在时一律保留，即使同时传入 `--force`。安装器不读取或修改目标项目 `AGENTS.md`；公共规则由工作流显式注入。

## 资产地图

以下路径均相对于已安装的 `<skillRoot>`：

| 路径 | 用途 |
| --- | --- |
| `SKILL.md` | 触发、安装、参数与产出边界 |
| `references/agents-md.md` | 公共执行铁律；由 `loadPersona()` 显式注入每个角色 |
| `references/personas/builder.md` | Builder 角色与写边界 |
| `references/personas/tester.md` | Tester 角色与黑盒验收边界 |
| `references/personas/investigator.md` | Investigator 只读调查边界 |
| `references/blueprint/00-实现契约与阶段规范.md` | Phase 0–4 权威阶段契约 |
| `schemas/*.schema.json` | Issue、claim、repair、justification、delivery 回执契约 |
| `scripts/load_issue.py` | Issue 与 claim receipt 只读装载 |
| `scripts/slot_manager.py` | Worktree、端口、数据库和槽位租约 |
| `scripts/run_checks.py` | migrate、health、static、acceptance 命令适配 |
| `scripts/validate_*.py` | 写边界、迁移、工件与 Schema 门禁 |
| `scripts/publish_pr.py` | 唯一 PR/MR 发布与幂等账本 |
| `scripts/audit_workflow_design.py` | R1–R7 静态设计审计 |
| `tools/json_schema.py` | 零第三方依赖 Schema 校验器 |
| `tools/validate_test_suite.py` | 六项黑盒测试治理门禁 |
| `tools/workflow-kit/` | 纯 TS core、body、构建器和测试 |

Evidence Pack 的唯一权威 Schema 位于 `<skillsRoot>/blackbox-test-governance/references/evidence-pack-schema.json`，不得复制到本 Skill。

## 运行参数

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `projectRoot` | `.` | 目标项目根目录；配置读取 `<projectRoot>/.issue-delivery.json` |
| `skillRoot` | `.agents/skills/issue-delivery` | 本 Skill 安装根目录 |
| `skillsRoot` | `.agents/skills` | 三个 sibling 治理 Skill 的父目录 |
| `validateTestSuiteScript` | `<skillRoot>/tools/validate_test_suite.py` | 六项测试治理门禁脚本 |
| `issue` | 必填 | 已领取的 Issue 编号或 URL |
| `claimReceipt` | 必填 | 外部 claim receipt JSON 路径 |
| `expectedClaimant` | 必填 | 必须与 receipt 的 `claimed_by` 一致 |
| `platform` | `auto` | `github`、`gitlab` 或 `auto` |
| `baseRef` | `main` | 静态底线与测试 diff 比较基线 |
| `smokeMode` | `false` | 使用 mock/fake adapter，禁止真实 push 与远端写操作 |

`skillRoot` 与 `skillsRoot` 必须是目标运行项目可解析的路径；推荐传绝对路径，或使用相对于目标项目根目录的路径。自定义 Skill 位置时，同时调整 `validateTestSuiteScript`。

## 阶段与角色

| 阶段 | 主体 | 出口 |
| --- | --- | --- |
| Phase 0 | 工作流脚本 | claim 归属校验通过，合规分支、槽位、迁移与健康探针就绪 |
| Phase 1 | Builder | `write_paths`、迁移与静态底线通过 |
| Phase 2 | Tester | 8 轮零文件负反馈内 L1/L2 局部真实黑盒与 L3 六项测试治理门禁通过 |
| Phase 3 | Investigator | 停滞/震荡熔断后内存返回四类 `InvestigationRelay`（`code_defect` / `test_defect` / `design_conflict` / `environment_blocker`） |
| Phase 4 | 工作流脚本 | 唯一 PR/MR 创建成功（带 `Closes #<id>`），槽位释放，返回 `pr_opened` |

Builder 只写 Issue envelope 的 `write_paths`；Tester 对业务只读，只写 `tests/` 与允许的 artifact；Investigator 对业务代码、测试和 docs 零写入，仅 `design_conflict` 时写 DCR 到 gitignored `.artifacts/`。

## 产出边界

- 业务交付落在隔离 Worktree 和合规分支 `<type>/i<issue_id>-<scope>-<slug>`（无数字 Issue 号时回退 `feat/<scope>-delivery`），始终保持 `1 Issue = 1 Branch = 1 PR`。
- 8 轮负反馈期间 `TestFailureRelay` 与 `InvestigationRelay` 内存直连流转；仅 Playwright 二进制产物、DCR 草稿、`test-diff-justification.md` 和回执写 `.artifacts/<plan_key>/`。
- `.artifacts/`、`.zcode/` 和安装 staging 不得进入业务 PR diff。
- 终状态仅为 `pr_opened`、`wait_human`、`blocked` 或 `blocked::design`；WF-E1 绝不执行 merge。
- 任一确定性门禁返回 `exit 2` 且 stdout 为 JSON 红线时，立即停止自动重试，转 `wait_human` 并保留 Worktree。
- `smokeMode` 或 mock/fake 结果只能证明编排与门禁，不得作为真实 AC、Evidence Pack 或 Delivery Receipt 的验收证据；未执行的真实运行时必须进入 `notCovered`。

## 验证

资源仓库根目录：

```bash
python3 -B skills/issue-delivery/scripts/test_install.py -v
skills/issue-delivery/tools/workflow-kit/verify.sh
```

已安装目标项目：

```bash
python3 -B .agents/skills/issue-delivery/tools/workflow-kit/build.py --check \
  --output .zcode/workflows/issue-delivery.dwf.ts
python3 -B .agents/skills/issue-delivery/scripts/audit_workflow_design.py \
  --root .agents/skills/issue-delivery \
  --workflow .zcode/workflows/issue-delivery.dwf.ts
```
