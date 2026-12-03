# L3 Workflow（WF-E2）：PR CI 失败、合流冲突与 Review 自愈

本蓝图定义执行层事件驱动修复工作流——**PR 自愈（`pr-remediation` / WF-E2）**的设计理念、前置 Flake 分诊边界、阶段编排状态机、人类 Review 评论语义分诊规则与收口预期。本工作流专门承接 PR 推送后的全部异步失败与驳回，严守 **`1 Issue = 1 Branch = 1 PR`**，绝不因合并前失败另开新 Issue。

## 1. 定位与设计理念

### 1.1 解决什么问题

PR 推送到远端托管平台后，真正的集成考验才刚开始：平台原生 **CI-1** 会在干净冷启动环境中运行受影响子系统的全量黑盒回归（含跨子系统黄金动线），并发 PR 进入 Merge Queue 时可能因 `main` 前进产生 Rebase 冲突，人类或 T4 专项审计也可能提出修改意见。由于原 WF-E1 已干净退出，必须有一条独立的事件驱动工作流在需要时精准唤醒、拉取同一个 PR 分支完成原地修复并重推。

### 1.2 核心设计理念

1. **前置零 Token Flake 与基础设施分诊（绝不盲目唤醒 Agent）**：CI-1 变红并不等于代码有 Bug。在唤醒 WF-E2 之前，平台 CI-1 必须先执行确定性 Playwright Retries 与基础设施健康检查：
   - **基础设施/Runner 抖动**：由平台 CI 自动重试，不唤醒 WF-E2；
   - **偶发不稳定测试（`flaky`：首跑挂、重试过）**：记录 Flake 指标；若超过阈值则自动隔离（Quarantine）出阻塞路径并另建测试稳定化治理 Issue，绝不让 Builder 为无关 Flake 胡乱改业务代码；
   - **仅当确认为持续失败（`failed`）、Merge Queue/Rebase 冲突、或人工/T4 Review 驳回时**，才正式唤醒 WF-E2。
2. **先分诊归因，再动手改代码**：唤醒后的第一步不是直接让 Builder 改代码，而是明确区分四种根因——① 主干前进引发的 Rebase/文本冲突；② 本 PR 破坏存量动线的真实回归缺陷；③ 合法接口/字段演进导致共享 `tests/fixtures/` 缺向后兼容默认值；④ Review 或 CI 暴露出上游已锁定规格矛盾（须触发 DCR，严禁在 PR 评论里偷偷改设计）。
3. **短命临时槽位，重推即释放**：临时申请一个空闲 `SLOT_ID` 从远端分支拉起 Worktree 与热环境，修复并复验通过后 `git push` 重触发 CI-1，立即释放本地槽位并干净退出。

## 2. 输入、输出与边界

| 维度 | 具体内容 |
| --- | --- |
| **触发事件** | 以下三类确定性事件之一：<br>1. 平台 CI-1 经 Flake/Infra 分诊后确认持续失败（`failed`）<br>2. Merge Queue / Rebase 合流冲突<br>3. T4 专项审计（[WF-E3](L3-wf-t4-audit.md)）驳回或人类 PR Review `Request Changes` |
| **前置输入** | 1. 目标 PR 编号、分支名 `feat/<plan_key>-<slug>` 与关联 Issue 的 5 区块正文 + `issue-envelope`<br>2. 触发载荷：CI-1 失败日志/Trace/报错用例列表、或 Merge Queue 冲突文件列表、或 Review 评论清单<br>3. 当前分支已消耗的 WF-E2 累计修复轮次（来自 PR 状态标签/元数据） |
| **正式产出** | 1. 推送至**同一个 PR 分支**的增量修复提交（必要时附更新后的 `Test Diff Justification`）<br>2. 释放本地临时 `SLOT_ID` 槽位并返回 `pr_repushed`（自动重触发 CI-1）；或超限/设计冲突返回 `blocked` / `blocked::design` |
| **明确不做（边界）** | 严禁另开新分支或新 Issue；严禁绕过 `validate_test_suite.py` 删测或加 `.skip` 保绿；严禁未经 DCR 私自修改 `docs/` 锁定规格 |

## 3. 阶段编排与状态机（Phase 0 – Phase 3）

```mermaid
flowchart TB
    TRIG(["事件唤醒 WF-E2<br/>CI-1 确认 failed / Merge 冲突 / Review 驳回"]) --> P0["Phase 0: 轮次检查与临时槽位拉起<br/>核查累计轮次 ≤ 3 → 申请空闲 SLOT_ID → 拉取 origin PR 分支与失败载荷"]
    P0 -->|"累计轮次 > 3"| BLK(["熔断返回 blocked 交人裁决"])
    P0 --> P1["Phase 1: 根因分诊（Triage）<br/>区分 Rebase 冲突 / 回归 Bug / Fixture 兼容缺口 / 规格变更 DCR"]

    P1 -->|"规格矛盾或 Review 要求改锁定契约"| DCR(["写入 DCR 并标 blocked::design<br/>释放槽位退出"])
    P1 -->|"同一失败反复出现（≥2 轮）"| INV["拉起全新只读 Investigator<br/>输出最小 Repair Contract"]
    INV -->|"design_conflict"| DCR
    INV -->|"implementation_defect"| P2
    P1 -->|"Rebase 冲突 / 回归 Bug / Fixture 缺口"| P2["Phase 2: 同分支原地修复与局部复验<br/>Builder 修业务/冲突（write_paths）或 Tester 补向后兼容 Fixture → 静态底线 + 失败动线复验 + validate_test_suite.py"]

    P2 -->|"本地复验失败（≤2 轮）"| INV
    P2 -->|"本地复验与治理门禁全绿"| P3["Phase 3: 重推原 PR 分支并释放槽位<br/>git push（Rebase 后用 --force-with-lease）→ 清理 SLOT_ID → 干净返回 pr_repushed"]
```

| 阶段 | 执行主体 | 核心动作 | 零 Token 确定性门禁 | 失败出口 |
| --- | --- | --- | --- | --- |
| **Phase 0<br>Claim & Hydrate** | 工作流脚本 | 1. 校验本 PR 累计 WF-E2 轮次 `≤ 3`<br>2. 申请空闲 `SLOT_ID`，从 `origin/feat/<plan_key>-<slug>` 建临时 Worktree<br>3. 拉取 CI-1 失败 Trace/日志或 Review 评论落盘至 `.artifacts/<plan_key>/ci-r<N>/` | 校验分支与 PR 归属一致、本地热环境健康探针通过 | 超 3 轮直接熔断返回 `blocked` |
| **Phase 1<br>Triage** | 只读分诊 / Investigator | 判定故障类型：<br>• Rebase 冲突（轻量入口冲突 vs 大面积契约冲突）<br>• 存量测试回归（默认按 Builder 引入 Bug 处理）<br>• Fixture 向后兼容缺口<br>• Review 意见（实现补漏 vs 变更锁定规格） | 若为大面积契约冲突或改变锁定规格，禁止进入代码修改 | 规格冲突走 DCR（`blocked::design`）；重复失败强制拉起只读 Investigator |
| **Phase 2<br>In-Place Fix** | `builder·<plan_key>` / `tester·<plan_key>` | 1. Rebase 冲突或代码回归由 Builder 在 `write_paths` 内修复<br>2. 共享 Fixture 兼容默认值由 Tester 在 `tests/fixtures/` 补齐（严禁改松无关旧断言）<br>3. 跑通静态底线 + 本地复跑 CI 失败动线 + `validate_test_suite.py` | 1. `write_paths` 与角色写白名单校验<br>2. `validate_test_suite.py`（禁删测/`.skip`）<br>3. 失败动线本地返回码 `0` | 本地不收敛升级 Investigator，仍不收敛转 `blocked` |
| **Phase 3<br>Repush & Release** | 工作流脚本 | 推送至同一个 PR 分支（Rebase 后使用 `--force-with-lease` 保证并发安全），更新 PR 评论说明修复摘要，立刻停服回收 `SLOT_ID` | 远端分支更新成功、本地槽位已释放 | 推送冲突重新拉取远端状态 |

## 4. 核心机制与防失控红线

### 4.1 平台原生 CI-1 的三档路由与 Flake 防护（WF-E2 的上游守门员）

WF-E2 的高信噪比依赖于平台原生 **CI-1** 的前置确定性治理：
1. **三档选择性执行**：按 `git diff` 命中的子系统路径映射 `--grep "@sub:s1|@sub:s2"`（自动覆盖带该标签的 `journeys/` 跨子系统动线）；一旦 `git diff` 触及 `migrations/**`、共享基建、`packages/ui-system/**`、`tests/fixtures/**` 或依赖/容器配置，自动升级全仓全量黑盒回归；
2. **文件级分片并发**：启用 Playwright 多 Worker 与 `--shard=i/N` 将子系统回归压至分钟级；
3. **Flake 自动识别与隔离**：CI-1 开启有限次数 `retries`；首跑挂但重试过的用例标为 `flaky` 并上报统计，高频 `flaky` 自动隔离出阻塞路径并建治理 Issue；**只有全部重试均失败（`failed`）才向 WF-E2 发告警**；
4. **删测红线（`exit 2`）直交人类**：若 CI-1 命中 `validate_test_suite.py` 的删除旧测试、新增 `.skip` 或无归因断言缩水拦截，直接触发 **人类闸口 #6**，不唤醒 WF-E2 自动绕过。

### 4.2 人类 Review 评论语义分诊规则

| Review 意见类型 | 判定特征 | WF-E2 处理路径 |
| --- | --- | --- |
| **实现瑕疵 / 边界补漏** | 指出空指针、并发竞态、错误码未对齐 `docs_anchors`、代码可读性或缺少测试边界 | 留在 WF-E2，由 Builder/Tester 同分支原地修复并回复评论 |
| **变更既有锁定规格** | 要求新增 Issue Out of Scope 功能、修改字段语义或调整已批准状态机 | **禁止私自改代码**，自动生成 DCR 草案、标 `blocked::design` 并在 PR 回复请人工确认回流设计层 |
| **纯讨论 / 建议性评论** | 未触发 `Request Changes` 的非阻断性提问 | 不触发代码修改，记录待人工确认 |

## 5. 交付结果、质量预期与上下游交接

- **交付预期**：所有合并前的子系统回归、合流冲突与合规 Review 驳回均在单一 PR 内静默自愈，最多 3 轮即收敛或干净熔断交人，永不产生碎片化的“修复 PR 的新 PR”。
- **上下游交接**：
  - 由平台 **CI-1** 或 **[WF-E3](L3-wf-t4-audit.md)** 失败事件唤醒；
  - 重推后自动重新进入 **CI-1** 与 Merge Queue 验证；
  - 确认上游设计矛盾时按 **[L4 DCR 协议](../l4-mechanisms/L4-rework-routing.md)** 回流设计层。

## 6. 理论依据与业界实践支撑

- **Flaky 检测与隔离治理（Playwright Retries + Google + Datadog）**：[Playwright Test Retries](https://playwright.dev/docs/test-retries) 与 [Currents.dev CI 实践](https://currents.dev/posts/playwright-flaky-tests-detect-them-in-ci-with-retries)明确区分 `flaky` 与 `failed` 两种完全不同的信号；[Google《Flaky Tests at Google》](https://testing.googleblog.com/2016/05/flaky-tests-at-google-and-how-we.html)与 [Datadog Flaky Management](https://docs.datadoghq.com/tests/flaky_management/)用自动隔离（Quarantine）将不稳定用例移出阻塞路径并单独建单修复，防止误杀正常 PR 或诱导错误代码修改。
- **并发合流保护与大 Diff 绕行（GitHub Merge Queue + Uber SubmitQueue）**：[GitHub Merge Queue](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue)通过临时合流分支（`main/pr-1`、`main/pr-2`）自动踢出失败 PR、守护主干绿灯；[Uber SubmitQueue](https://www.uber.com/us/en/blog/bypassing-large-diffs-in-submitqueue/)与[后续 CI 降本实践](https://www.uber.com/ci/en/blog/slashing-ci-costs-at-uber/)证明通过冲突分析与推测合流可将等待时间降低 74%、CI 成本降低 53%。
- **标签驱动的选择性 CI 与全量兜底**：[GitHub Actions + Playwright 选择性执行实践](https://medium.com/@denisskvrtsv/selective-test-execution-mechanism-with-playwright-using-github-actions-f4673073405e)与 [Datadog Test Impact Analysis](https://docs.datadoghq.com/tests/test_impact_analysis/)共同支撑按 `git diff` 精准过滤子系统黑盒并在触及共享基建时自动升级全量回归。
- **PR Review 分级响应**：参考 [GitHub Copilot Code Review 的评论与审批分离实践](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/use-code-review)，严格区分阻断性 `Request Changes` 与非阻断建议评论，防止过度反应。
