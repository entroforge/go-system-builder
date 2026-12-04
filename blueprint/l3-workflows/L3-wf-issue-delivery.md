# L3 Workflow（WF-E1）：单 Issue 切片交付与局部黑盒验收

本蓝图定义执行层首个工作流——**单 Issue 切片交付（`issue-delivery` / WF-E1）**的设计理念、输入输出、本地隔离热环境状态机、机读交接载荷、`validate_test_suite.py` 六项门禁与三大治理 Skill 规范。推完单一 PR 后本工作流**立即释放本地槽位并干净退出**，后续异步全量回归交由平台原生 **CI-1**，失败自愈交由 **[WF-E2](L3-wf-pr-remediation.md)**，T4 高危审计交由 **[WF-E3](L3-wf-t4-audit.md)**。

## 1. 定位与设计理念

### 1.1 解决什么问题

进入编码与验证阶段后，执行层面临三大高频瓶颈：一是全量回归塞进开发内环拖慢反馈节奏；二是黑盒测试缺乏索引与命名硬约束，极易腐化为 `issue-1.spec.ts` 式工单号坟场；三是开发与测试缺乏权限隔离与熔断阈值，容易陷入低效乒乓或合谋放宽断言。此外，若让本地开发工作流一直挂起等待远端 CI、Merge Queue 或跨天的人工审批，会长期锁死本地容器与端口资源。

### 1.2 核心设计理念

1. **短生命周期、推完 PR 即释放**：WF-E1 只负责单条 Issue 在本地隔离热环境中的极速闭环（编码 → 静态底线 → 局部黑盒验收 → 2 轮熔断根因修复 → 推送单一 PR）。PR 推送成功后立刻停服回收本地 Worktree/端口/DB 槽位并干净退出，不长时挂起等待异步远端 CI 或人工审阅。
2. **两层黑盒中的“第 1 层快反馈”**：本地只跑当前 Issue 命中的局部黑盒范围（含 UI 交互切片跑局部 Playwright E2E；纯后端/并发/权限/DDL 迁移切片跑真实 HTTP+DB 的 API 黑盒与 `-race` 测试），叠加秒级零 Token 静态底线，拒绝为覆盖率编写耦合内部实现的碎片 Mock 单测。
3. **硬权限隔离 + 跨会话直连 + 2 轮熔断**：Builder（仅写 `write_paths`）与 E2E Tester（对业务只读，仅写 `tests/`）在同一个热环境中跨会话直连传递结构化 Evidence Pack；外层脚本计数同一失败连挂 **2 轮**即强制跳闸，拉起全新干净上下文的只读 Investigator 查透根因，输出 Repair Contract 或向上游触发 DCR。
4. **正交测试治理与 Skill 强制挂载**：以“物理目录按子系统 + 文件按独立用户动线 + 三维标签路由”组织 `tests/`，以 `tests/FLOWS.md` 强制查表与追加优先，用 `validate_test_suite.py` 一票否决工单号命名与删测保绿，三大治理 Skill 强制挂载至对应角色。
5. **并发安全迁移规范**：凡涉及数据库 DDL 变更，迁移文件名一律采用**时间戳前缀**（杜绝多并发 PR 连续编号撞车），不兼容表结构调整遵循 **Expand-and-Contract（扩展-迁移-收缩）**三步演进。

## 2. 输入、输出与边界

| 维度 | 具体内容 |
| --- | --- |
| **触发事件** | 从 `ready_frontier`（全部 `depends_on` 已关闭且无 `in-progress`/`blocked` 锁）原子领取单条标准 Issue |
| **前置输入** | 1. 托管平台标准 Issue：5 区块精简正文 + 隐藏 `<!-- issue-envelope -->`（`plan_key`、`subsystem_id`、`difficulty_tier`、`risk_tags`、`human_gates`、`write_paths`）<br>2. 仓库权威资产：`ASSETS.md` 指向的 `docs_anchors`、`tests/FLOWS.md`、`tests/TAGS.md`、`tests/fixtures/` |
| **正式产出** | 1. 严格限定在 `write_paths` 内的业务代码与时间戳前缀迁移提交（通过静态底线）<br>2. `tests/` 下语义化黑盒用例、向后兼容的 `tests/fixtures/` 与同步登记的 `tests/FLOWS.md`<br>3. 推送至托管平台的唯一 PR/MR（分支 `feat/<plan_key>-<slug>`，严守 `1 Issue = 1 Branch = 1 PR`）<br>4. 清理释放本地 `SLOT_ID` 槽位并返回 `pr_opened`（触发平台原生 CI-1） |
| **明确不做（边界）** | 不长时等待远端 PR CI、Merge Queue 或人工 PR Approval；不私自修改 `docs/` 锁定设计正文；不直接合并主干 |

## 3. 阶段编排与状态机（Phase 0 – Phase 4）

```mermaid
flowchart TB
    P0["Phase 0: 领单与临时槽位启动<br/>原子打标 in-progress → 分配 SLOT_ID（Worktree/端口/DB）→ 核对 docs_anchors → 热环境就绪"]
    P1["Phase 1: 切片实现与静态底线<br/>builder·<plan_key> 编码 → 编译/Vet/Lint + write_paths 白名单 + 迁移时间戳校验"]
    P2["Phase 2: 局部黑盒验收与跨会话直连<br/>tester·<plan_key> 查 FLOWS.md → 局部黑盒 + validate_test_suite.py"]
    P3["Phase 3: 2 轮熔断只读根因调查<br/>全新 investigator·<plan_key>-rN 只读排查 → Repair Contract 或 DCR"]
    P4["Phase 4: 推送单一 PR 并释放本地槽位<br/>git push → 创建唯一 PR → 停服回收 SLOT_ID → 干净返回 pr_opened（交棒 CI-1）"]
    DCR["回流设计层（blocked::design）<br/>写入 DCR 变更包 → 停服释放端口（保留分支与证据）"]
    BLK["人工介入（blocked）<br/>停服释放端口，保留 Worktree 现场与证据包"]

    P0 --> P1
    P1 -->|"静态底线通过"| P2
    P1 -.->|"静态门禁失败"| P1
    P2 -->|"Fail-Fast Evidence Pack（直连 ≤ 2 轮）"| P1
    P2 -.->|"同一失败连挂 2 轮熔断"| P3
    P2 -.->|"确认上游设计冲突"| DCR
    P2 -->|"局部黑盒 + 治理门禁全绿"| P4
    P3 -->|"Repair Contract（定点修复 ≤ 2 轮）"| P1
    P3 -->|"确认上游设计矛盾"| DCR
    P3 -.->|"修复后仍未收敛"| BLK
```

| 阶段 | 执行主体 | 核心动作 | 零 Token 确定性门禁（`world.run`） | 失败出口 |
| --- | --- | --- | --- | --- |
| **Phase 0<br>Preflight & Boot** | 工作流脚本 | 1. 核验 `depends_on` 均已关闭并原子打标 `in-progress`<br>2. 申请临时空闲槽位 `SLOT_ID`，创建 Worktree `../.worktrees/<plan_key>` 与分支 `feat/<plan_key>-<slug>`<br>3. 拉起隔离热环境并跑通迁移与健康探针 | 1. `docs_anchors` 文件与标题锚点存在性校验<br>2. 热环境 `/healthz` 与独立 DB 连通性探针 | 依赖未就绪、锚点缺失或槽位启动失败返回 `blocked` |
| **Phase 1<br>Build & Static** | `builder·<plan_key>`<br>（挂载 `slice-implementation`） | 按 5 区块正文与 `docs_anchors` 编码；复修轮按 Evidence Pack 或 Repair Contract 最小改动并增量热重载 | 1. `go build` / `tsc --noEmit`、`go vet` + Linter<br>2. `write_paths` Git diff 白名单校验（禁碰 `tests/` 与 `docs/`）<br>3. `migrations/` 时间戳前缀与向后兼容检查 | 门禁报错原地自修；缺复用组件回流 [L3 UI 系统](L3-wf-ui-system.md) `iterate` |
| **Phase 2<br>Local Black-Box** | `tester·<plan_key>`<br>（挂载 `blackbox-test-governance`） | 1. 必查 `tests/FLOWS.md`，命中追加 `test(...)`，否则新建语义化文件并登记<br>2. 仅跑当前 Issue 命中范围（UI 走局部 Playwright E2E；纯后端/并发/DDL 走真实 HTTP+DB API 黑盒与 `-race`） | 1. `validate_test_suite.py` 全套 6 项检查<br>2. 局部黑盒测试命令返回码 `0` | **Fail-Fast**：首错即停发 Evidence Pack 直连 Builder；外层计数满 **2 轮**强制熔断切入 Phase 3 |
| **Phase 3<br>Circuit Breaker** | `investigator·<plan_key>-r<N>`<br>（挂载 `readonly-root-cause-investigation`） | 全新干净上下文通读 Evidence Pack、代码 diff 与 `docs_anchors`，定位根因或上游设计矛盾 | 只读沙盒校验（`git status --porcelain` 增量写入为零） | 输出 Repair Contract 回 Phase 1（上限 2 轮，仍不收敛转 `blocked`）；确认设计矛盾写 DCR 标 `blocked::design` |
| **Phase 4<br>Push PR & Release** | 工作流脚本 | 1. `git push -u origin feat/<plan_key>-<slug>`<br>2. 创建唯一 PR（正文附 `plan_key`、AC 摘要及必要时的 `Test Diff Justification`）<br>3. 停服清理本地 `SLOT_ID` 端口/DB 与 Worktree，返回 `pr_opened` | PR URL 创建成功且本地槽位资源已完全释放 | 推送或建 PR 异常重试并输出结构化回执 |

## 4. 核心机制、数据契约与治理规范

### 4.1 临时隔离槽位（Ephemeral Slot）与热环境复用

- **三层隔离**：每条并发 WF-E1 领取唯一空闲 `SLOT_ID`（Worktree `../.worktrees/<plan_key>`、`API_PORT = 18000 + SLOT_ID`、`WEB_PORT = 15000 + SLOT_ID`、独立数据库 `app_slot_<SLOT_ID>`），与平台 CI-1 共用同一套编排定义、迁移命令与 `tests/fixtures/` 造数层。
- **随用随放**：单 Issue 内部多轮修复复用热环境（增量重编秒级就绪）；一旦 PR 推送成功或进入 `blocked`/`blocked::design`，**立即停服释放端口与计算资源**，远端分支成为唯一持久化状态，杜绝长时占用槽位。

### 4.2 三大机读交接载荷（Schemas）

**1. 失败现场证据包（Evidence Pack：Tester → Builder）**

```json
{
  "plan_key": "CAT-03",
  "round": 1,
  "ac_id": "AC-1",
  "test_file": "tests/e2e/catalog/product-publish.spec.ts",
  "test_name": "rejects publishing product when stock is zero",
  "repro_command": "npx playwright test --grep \"@ac:CAT-03:AC-1\"",
  "expected": "HTTP 422 with code STOCK_ZERO and toast error visible",
  "actual": "HTTP 200 and status changed to PUBLISHED",
  "artifacts": {
    "playwright_trace": ".artifacts/CAT-03/r1/trace.zip",
    "screenshot": ".artifacts/CAT-03/r1/failure.png",
    "console_errors": ["..."],
    "failed_http": [
      { "method": "POST", "url": "/api/v1/products/42/publish", "status": 200, "body_excerpt": "..." }
    ],
    "server_log_window": ".artifacts/CAT-03/r1/server-142010-142025.log"
  },
  "testability_request": "Optional: add data-testid=\"publish-error-banner\" if missing"
}
```

**2. 最小修复契约（Repair Contract：Investigator → Builder）**

```json
{
  "plan_key": "CAT-03",
  "investigation_round": 1,
  "verdict": "implementation_defect",
  "root_cause": "PublishCommandHandler skips stock validation when product transitions from DRAFT to PUBLISHED.",
  "docs_anchor_refs": ["docs/02-subsystems/catalog/SPEC.md#state-commands"],
  "evidence_refs": ["internal/catalog/command/publish.go:74-92"],
  "minimal_fix_scope": {
    "allowed_files": ["internal/catalog/command/publish.go"],
    "required_behavior": "Enforce stock > 0 invariant before state transition; return domain.ErrStockZero mapped to HTTP 422.",
    "do_not_touch": ["tests/", "internal/catalog/repo/"]
  },
  "reverify_command": "npx playwright test --grep \"@flow:product-publish\""
}
```

**3. 存量测试修改归因（Test Diff Justification：Tester → PR/CI-1）**

```markdown
<!-- test-diff-justification -->
| test_file | modified_test | docs_anchor | reason_type | justification |
| --- | --- | --- | --- | --- |
| tests/e2e/catalog/product-publish.spec.ts | publishes draft product with default inventory | docs/02-subsystems/catalog/SPEC.md#state-commands | spec_change | 规格更新为库存=0 禁止上架，正向用例改由 fixture 显式造 stock=10 |
<!-- /test-diff-justification -->
```

### 4.3 集中式黑盒测试组织、`validate_test_suite.py` 六项门禁与四大提速杠杆

```text
tests/
  FLOWS.md                   # 4 列动线索引看板（flow | subsystem | covers | file）
  TAGS.md                    # 合法标签字典（@sub:* / @flow:* / @ac:*）
  fixtures/                  # 共享 API 造数工厂、storageState 登录态、Page Objects
  e2e/<subsystem>/           # 1 独立闭合用户目标 = 1 份 <object>-<goal>.spec.ts
  e2e/journeys/              # 极少数跨子系统黄金主链路
  api/<subsystem>/           # 纯后端/并发/权限/DDL 切片的真实 HTTP+DB 黑盒测试
```

- **新建 5 条标准**：AC 100% 1:1 覆盖；真实 UI/HTTP 入口 + 落库持久化验证（禁内部 Mock）；正向与拒绝/边界双覆盖；独立唯一数据且连续运行幂等；禁空壳 HTTP 200 断言。
- **存量 4 道防越界红线**：共享 Fixture 扩展优先补向后兼容默认值；未声明变更的存量测试为冻结不变量；改旧断言必附 `Test Diff Justification`；CI 拦截删测、`.skip`/`.only` 或断言数异常缩水。
- **`validate_test_suite.py` 六项门禁**：① 禁工单号命名正则（`exit 1`）；② `FLOWS.md` 双向对齐（`exit 1`）；③ 三维标签与 `TAGS.md` 合法性（`exit 1`）；④ 角色写白名单校验（`exit 1`）；⑤ 删测/`.skip`/无归因断言缩水守门（`exit 2` 人工红线告警）；⑥ 单 Issue `AC-ID` 100% 覆盖核对（`exit 1`）。
- **四大提速杠杆**：API 造数 + `storageState` 复用登录态；本地隔离热环境常驻；Fail-Fast 首错即停 + 一次性结构化现场包；PR CI 文件级多 Worker 与 `--shard=i/N` 分片。

### 4.4 三大治理 Skill 强制挂载矩阵

| Skill 名称 | 挂载角色 | 核心规范 | 配对确定性门禁 |
| --- | --- | --- | --- |
| **`slice-implementation`** | Builder | 消费 5 区块 Issue 与 `docs_anchors`、严守 `write_paths`、时间戳迁移与 Expand-and-Contract、可测试性契约、原地最小修复与 DCR 识别 | 编译、`go vet`/`tsc`、Linter、`write_paths` diff 校验 |
| **`blackbox-test-governance`** | E2E Tester | 集中目录与 `1 目标 = 1 文件`、禁工单号命名与 `FLOWS.md` 查表追加优先、三维标签与 `TAGS.md`、API 造数与真实落库、存量四道防越界、Fail-Fast 现场包 | `validate_test_suite.py` 全套 6 项检查 |
| **`readonly-root-cause-investigation`** | Investigator | 脱离 Builder 假设独立复核、Evidence Pack + diff + `docs_anchors` 三角比对、区分 Repair Contract 与 DCR | 全只读沙盒（`git status` 零写入） |

## 5. 交付结果、质量预期与上下游交接

- **交付预期**：每条从 WF-E1 推送出去的 PR 均已通过静态底线、局部黑盒验收与全部 6 项测试治理门禁，且零本地槽位泄漏。
- **上下游交接**：
  - 消费上游 **[L3 交付规划与提单](L3-wf-delivery-planner.md)** 发布的标准 Issue；
  - 推完 PR 后自动触发平台原生 **CI-1（子系统全量黑盒回归 + Flake 分诊 + Merge Queue）**；
  - CI-1 确认真实失败或合流冲突时由 **[WF-E2](L3-wf-pr-remediation.md)** 接管原地修复；CI-1 全绿且为 T4 时由 **[WF-E3](L3-wf-t4-audit.md)** 接管专项审计；
  - 遇公共 UI 缺口回流 **[L3 UI 系统](L3-wf-ui-system.md)** `iterate`；遇上游设计矛盾按 **[L4 DCR 协议](../l4-mechanisms/L4-rework-routing.md)** 回流设计层。

## 6. 理论依据与业界实践支撑

- **测试奖杯（Testing Trophy）与信心优先**：[Kent C. Dodds《Write tests. Not too many. Mostly integration.》](https://kentcdodds.com/blog/write-tests)与[《The Testing Trophy》](https://kentcdodds.com/blog/the-testing-trophy-and-testing-classifications)指出静态类型与 Linter 提供低成本基础置信度，而为追求 100% 覆盖率编写耦合实现细节的 Mock 单测会拖慢重构。本工作流据此用零 Token 静态底线打底，把测试投入集中在外部黑盒行为验证。
- **Playwright 隔离与 `storageState` 最佳实践**：[Playwright 官方最佳实践](https://playwright.dev/docs/best-practices)与[标签过滤文档](https://playwright.dev/docs/test-annotations)强调面向用户可见行为、用例间完全隔离及复用 `storageState` 登录态，构成单 Issue 秒级局部验收的工程底座。
- **数据库 Parallel Change（Expand-and-Contract）**：[Martin Fowler《Parallel Change》](https://martinfowler.com/bliki/ParallelChange.html)与[数据库扩展-迁移-收缩实践](https://medium.com/@jasminfluri/expand-and-contract-method-for-database-changes-414d236f236f)通过三阶段兼容演化杜绝并发分支与零停机升级中的破坏性 Schema 冲突。
- **Evaluator-Optimizer、Skill 化规程与断路器**：[Anthropic《Building Effective AI Agents》](https://www.anthropic.com/research/building-effective-agents)、[Claude Code 最佳实践](https://code.claude.com/docs/en/best-practices)与 [Martin Fowler《Circuit Breaker》](https://martinfowler.com/bliki/CircuitBreaker.html)共同支撑 Builder ↔ Tester 独立评估闭环、Skill 强制挂载 + 确定性门禁以及 2 轮跳闸熔断设计。
