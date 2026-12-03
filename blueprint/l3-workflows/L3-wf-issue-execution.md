# L3 Workflow：执行层单 Issue 并发执行与黑盒测试治理

本蓝图定义执行层核心工作流——**单 Issue 并发执行与两层黑盒测试治理工作流**的设计理念、输入输出边界、Phase 0–5 完整状态机、多 Issue 三层运行态隔离、机读交接契约、黑盒测试治理门禁与三大治理 Skill 规范。通用跨工作流协作机制（角色加载、返工路由与 DCR、运行态恢复）详见 [L4 机制与平台底座](../l4-mechanisms/README.md)。

## 1. 定位与设计理念

### 1.1 解决什么问题

进入代码实现与交付阶段后，研发吞吐的核心瓶颈集中在三个结构性矛盾：第一，验证与反馈速度跟不上编码速度，全量回归跑在开发内环里会拖垮吞吐；第二，缺乏强治理的黑盒测试目录极易演变为按工单号堆砌（如 `issue-1.spec.ts`）的重复建设坟场，改存量功能时也容易误删或放宽旧断言；第三，开发与测试如果缺乏清晰的权限边界与熔断机制，要么合谋放水把测试“改绿”，要么在低效乒乓里空耗上下文。

### 1.2 核心设计理念

1. **两层黑盒测试分治（快反馈 + 守底线）**：单 Issue 工作流内只跑切片级局部黑盒验收（UI 切片跑局部 Playwright E2E，纯后端/并发/权限/DDL 迁移切片跑真实 HTTP+DB 的 API 黑盒与 `-race` 测试），叠加秒级零 Token 静态底线；代码推至 PR/MR 后，由平台 CI 按 `git diff` 跑受影响子系统的**全量黑盒回归**，全绿方可合并（仅 T4 高危叠加只读安全/迁移专项审计与人工合并闸口）。
2. **严守 `1 Issue = 1 Branch = 1 PR`**：无论是局部黑盒失败还是 PR CI 全量回归失败，在代码未合入主干前一律拉回**当前同一个 PR 分支原地修复**，绝不因修复缺陷另开新 Issue 或新 PR。
3. **硬权限隔离 + 跨会话直连 + 2 轮根因熔断**：Builder（仅写 `write_paths`）与 E2E Tester（对业务只读，仅写 `tests/`）在同一个隔离 Worktree 与常驻热环境中通过 ZCode 跨会话直连传递结构化现场证据；同一失败连挂 **2 轮**即由工作流脚本强制熔断，拉起全新干净上下文的只读 Investigator 查透根因，输出最小修复契约或向上游触发 DCR。
4. **正交黑盒治理与 Skill 强制挂载**：以“物理目录按子系统 + 文件按独立用户动线 + 三维标签路由”组织 `tests/`，以 `tests/FLOWS.md` 强制查表与追加优先，用确定性脚本 `validate_test_suite.py` 一票否决工单号命名与删测保绿；所有规范沉淀为三大高密度 Skill 并按角色抽象强制挂载。

## 2. 输入、输出与边界

| 维度 | 具体内容 |
| --- | --- |
| **前置输入** | 1. 处于 `ready_frontier`（全部 `depends_on` 已关闭）的标准 Issue：5 区块正文 + 隐藏 `<!-- issue-envelope -->`（`plan_key`、`subsystem_id`、`difficulty_tier`、`risk_tags`、`human_gates`、`write_paths`）<br>2. 仓库权威资产：`ASSETS.md` 指向的 `docs_anchors` 文档、`tests/FLOWS.md`、`tests/TAGS.md`、`tests/fixtures/` |
| **正式产出** | 1. 严格限定在 `write_paths` 内的业务代码与迁移提交（通过全部静态底线）<br>2. 沉淀在集中式 `tests/` 下的语义化黑盒用例、向后兼容的 `tests/fixtures/` 与同步更新的 `tests/FLOWS.md`<br>3. 单一 PR/MR 经受影响子系统全量黑盒 CI 绿灯合并记录（T4 附专项审计与人工批准），关闭 Issue 并解锁下游 `depends_on` |
| **明确不做（边界）** | 严禁私自修改 `docs/` 锁定设计正文（发现规格矛盾写 DCR 标 `blocked::design`）；严禁为追求覆盖率编写与内部实现耦合的碎片 Mock 单测；严禁未经人工确认删除既有黑盒测试或新增 `.skip` |

## 3. 端到端阶段编排与状态机（Phase 0 – Phase 5）

```mermaid
flowchart TB
    P0["Phase 0: 领单与隔离运行态启动<br/>原子锁单 → Worktree/端口/DB 槽位 → 锚点核对 → 常驻热环境就绪"]
    P1["Phase 1: 切片实现与静态底线<br/>builder-<plan_key> 编码 → 编译/Vet/Lint + write_paths 白名单门禁"]
    P2["Phase 2: 局部黑盒验收与跨会话直连<br/>tester-<plan_key> 查 FLOWS.md → 局部黑盒 + validate_test_suite.py"]
    P3["Phase 3: 2 轮熔断只读根因调查<br/>全新 investigator-<plan_key>-rN 只读排查 → Repair Contract 或 DCR"]
    P4["Phase 4: 单一 PR 合流与子系统全量 CI<br/>Rebase/Merge Queue → git diff 映射子系统全量黑盒 CI"]
    P5["Phase 5: T4 高危闸口、合并与下游解锁<br/>T1–T3 绿灯合并 / T4 专项审计+人工批准 → 回收槽位解锁下游"]
    DCR["回流设计层（blocked::design）<br/>写入 DCR 变更包，挂起当前分支"]
    BLK["人工介入（blocked）<br/>停服释放端口，保留 Worktree 现场与证据包"]

    P0 --> P1
    P1 -->|"静态底线通过"| P2
    P1 -.->|"静态门禁失败"| P1
    P2 -->|"Fail-Fast Evidence Pack（直连 ≤ 2 轮）"| P1
    P2 -.->|"同一失败连挂 2 轮强制熔断"| P3
    P2 -.->|"确认上游设计冲突"| DCR
    P2 -->|"局部黑盒 + 治理门禁全绿"| P4
    P3 -->|"输出 Repair Contract（定点修复 ≤ 2 轮）"| P1
    P3 -->|"确认上游设计矛盾"| DCR
    P3 -.->|"修复后仍未收敛"| BLK
    P4 -.->|"CI 失败（同分支原地修复 ≤ 3 轮）"| P1
    P4 -.->|"CI 连续 3 轮未收敛"| P3
    P4 -->|"子系统全量 CI 全绿"| P5
```

| 阶段 | 执行主体 | 核心动作 | 零 Token 确定性门禁（`world.run`） | 失败出口 |
| --- | --- | --- | --- | --- |
| **Phase 0<br>Preflight & Boot** | 工作流脚本 | 1. 校验 `depends_on` 均已关闭并给 Issue 打 `in-progress` 原子锁<br>2. 分配隔离槽位 `SLOT_ID`，创建 Worktree 与分支 `feat/<plan_key>-<slug>`<br>3. 拉起隔离热环境并跑通数据库迁移与健康探针 | 1. `docs_anchors` 文件与标题锚点存在性校验<br>2. 热环境 `/healthz` 与独立 DB 连通性探针 | 依赖未就绪、锚点缺失或槽位启动失败返回 `blocked` |
| **Phase 1<br>Build & Static** | `builder·<plan_key>`<br>（挂载 `slice-implementation`） | 按 5 区块正文与 `docs_anchors` 实现功能；复修轮按 Evidence Pack 或 Repair Contract 最小改动并触发热环境增量重编 | 1. `go build` / `tsc --noEmit`<br>2. `go vet` + Linter<br>3. `write_paths` Git diff 白名单校验（拦截触碰 `tests/` 或 `docs/`） | 门禁报错回传 Builder 原地自修；发现 UI 组件缺口回流 `agentic-ui-system` `iterate` |
| **Phase 2<br>Local Black-Box** | `tester·<plan_key>`<br>（挂载 `blackbox-test-governance`） | 1. 必查 `tests/FLOWS.md`：命中则追加 `test(...)`，否则新建语义化文件并登记<br>2. 仅跑当前 Issue 命中范围（UI 走局部 Playwright E2E；纯后端/并发/DDL 走真实 HTTP+DB API 黑盒与 `-race`） | 1. `validate_test_suite.py` 全套 6 项检查<br>2. 局部黑盒验收命令返回码 `0` | **Fail-Fast**：首错即停打包 Evidence Pack 直连发给 Builder；外层计数满 **2 轮**强制切入 Phase 3 |
| **Phase 3<br>Circuit Breaker** | `investigator·<plan_key>-r<N>`<br>（挂载 `readonly-root-cause-investigation`） | 全新干净上下文通读 Evidence Pack、代码 diff 与 `docs_anchors`，穿透表象定位根因或设计冲突 | 只读沙盒校验（`git status --porcelain` 增量写入必须为零） | 输出 Repair Contract 回 Phase 1（上限 2 轮，仍不收敛转 `blocked`）；确认设计冲突输出 DCR 标 `blocked::design` |
| **Phase 4<br>PR & Subsystem CI** | 工作流脚本 + 平台 CI | 1. 推送至唯一 PR（已存在则增量追加提交）<br>2. 基于最新 `main` 执行 Rebase/Merge（或进入 Merge Queue）<br>3. 平台 CI 按 `git diff` 跑受影响子系统全量黑盒回归 + 治理门禁 + 静态底线 | 1. 静态底线与 `validate_test_suite.py`<br>2. `git diff` 映射子系统全量黑盒（含关联 `journeys/`；触及共享基建升级全量）<br>3. 删测/`.skip`/断言缩水守门（`exit 2` 需人工审批） | CI 失败直接拉回**同一分支**原地修复重推（上限 3 轮，超限升级 Phase 3） |
| **Phase 5<br>Release & Unlock** | 平台合并 / T4 审计员 / 人工 | 1. T1–T3 绿灯按仓库策略合并<br>2. T4 拉起全新只读 `t4-audit·<plan_key>` 输出专项安全/迁移审计报告并挂起等待人工 PR 审批<br>3. 合并关闭 Issue，回收 Worktree/端口/DB 槽位，刷新 `ready_frontier` 解锁下游 | 1. PR Merge Commit 已入主干<br>2. 隔离槽位资源已完全回收 | T4 审计驳回回 Phase 1 同分支修复；人工驳回按意见转修复或 DCR |

## 4. 核心机制、数据契约与治理规范

### 4.1 多 Issue 并发调度与三层运行态隔离

- **无冲突并发领取**：基于设计层 Gate 2 保证的同 Milestone 并发 `write_paths` 前缀零重叠，调度层从 `ready_frontier` 并发拉起多条工作流，通过 `in-progress` 原子锁杜绝重复领单。
- **Worktree + 端口 + 数据库槽位隔离**：每条工作流绑定确定性槽位 `SLOT_ID`：
  - Worktree：`../.worktrees/<plan_key>`，分支 `feat/<plan_key>-<slug>`；
  - 端口组：`API_PORT = 18000 + SLOT_ID`、`WEB_PORT = 15000 + SLOT_ID`；
  - 数据隔离：独立数据库/Schema `app_slot_<SLOT_ID>`（或独立容器 Project `gsb-slot-<SLOT_ID>`）与独立缓存索引。
- **本地常驻热环境 vs. PR CI 干净冷启动**：二者共用同一套编排定义、迁移脚本与 `tests/fixtures/` API 造数层（零环境漂移）；本地在单 Issue 周期内常驻热重载实现秒级复测，PR CI 每次干净冷启动守住绝对可复现底线。
- **合流与基线推进**：先合入的 PR 推进 `main` 后，后续并发 PR 合并前必须通过 Rebase/Merge 或 Merge Queue 基于最新 `main` 重跑子系统 CI，确保主干永远绿灯。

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

若 `verdict == "design_conflict"`，Investigator 按 [L4 返工路由与 DCR 协议](../l4-mechanisms/L4-rework-routing.md) 写出 DCR 变更包。

**3. 存量测试修改归因（Test Diff Justification：Tester → PR/CI）**

```markdown
<!-- test-diff-justification -->
| test_file | modified_test | docs_anchor | reason_type | justification |
| --- | --- | --- | --- | --- |
| tests/e2e/catalog/product-publish.spec.ts | publishes draft product with default inventory | docs/02-subsystems/catalog/SPEC.md#state-commands | spec_change | 规格更新为库存=0 禁止上架，正向用例改由 fixture 显式造 stock=10 |
<!-- /test-diff-justification -->
```

### 4.3 集中式黑盒测试组织、三维标签与 `validate_test_suite.py` 六项门禁

```text
tests/
  FLOWS.md                   # 4 列动线索引看板（flow | subsystem | covers | file）
  TAGS.md                    # 合法标签字典（@sub:* / @flow:* / @ac:*）
  fixtures/                  # 共享 API 造数工厂、storageState 登录态、Page Objects
  e2e/
    <subsystem>/             # 1 独立闭合用户目标 = 1 份 <object>-<goal>.spec.ts
    journeys/                # 少数跨子系统黄金主链路
  api/
    <subsystem>/             # 纯后端/并发/权限/DDL 切片的真实 HTTP+DB 黑盒测试
```

- **三档选择性执行路由**：单 Issue 局部验收跑 `--grep "@ac:<plan_key>\|@flow:<flow>"`；PR CI 按 `git diff` 命中的子系统路径映射 `--grep "@sub:<sub>"`（连带捞出带该标签的 `journeys/`）；一旦 `git diff` 触及 `migrations/**`、共享基建、`packages/ui-system/**`、`tests/fixtures/**` 或依赖/容器配置，自动升级跑全量黑盒回归。
- **新建覆盖 5 条标准**：独立 Tester 按 AC 100% 1:1 覆盖；走真实 UI/HTTP 入口并验证落库持久化（禁内部 Mock）；覆盖正向闭环与关键拒绝/边界态；自带独立唯一数据且连续运行幂等；禁空壳 HTTP 200 断言。
- **存量变更 4 道防越界红线**：共享 Fixture 扩展优先补向后兼容默认值；未声明变更的存量测试为冻结不变量；合法改旧断言必附 `Test Diff Justification` 锚定新 `docs_anchors`；CI Diff 守门拦截删测、`.skip`/`.only` 或断言缩水。

**`validate_test_suite.py` 六项零 Token 确定性门禁**：

| 检查项 | 校验逻辑 | 退出码 |
| --- | --- | --- |
| **1. 禁工单号命名正则** | 拒绝 `tests/e2e/**` 与 `tests/api/**` 中匹配 `(?i)(issue\|pr\|bug\|fix\|ticket)[-_]?\d+` 或 `^[A-Z]{2,6}[-_]\d+` 的文件名 | `exit 1` 阻断 |
| **2. `FLOWS.md` 双向对齐** | 所有测试文件均须在 `FLOWS.md` 登记，且无死链、无重复 `flow` 名 | `exit 1` 阻断 |
| **3. 三维标签与 `TAGS.md` 校验** | 每条用例至少含 `@sub:` 与 `@flow:`，且标签值均已在 `TAGS.md` / `FLOWS.md` 注册 | `exit 1` 阻断 |
| **4. 角色写白名单校验** | Builder diff 零触碰 `tests/` 与 `docs/`；Tester diff 仅落在 `tests/` 内 | `exit 1` 阻断 |
| **5. 存量删测与 `.skip` 守门** | 对比 `base..HEAD`：拦截删除既有测试文件、新增 `.skip`/`.only`/`t.Skip`、或断言数下降且缺 `test-diff-justification` | `exit 2`（人工红线告警） |
| **6. AC 覆盖度核对** | 单 Issue 模式下校验当前 Issue 全部 `AC-ID` 均已映射至对应测试标签或绑定命令 | `exit 1` 阻断 |

### 4.4 测试与反馈链路四大提速杠杆

1. **API 造数 + `storageState` 复用登录态**：前置数据一律走 `tests/fixtures/` API 毫秒级造数并缓存登录态，消灭重复登录表单与菜单点选耗时；
2. **单 Issue 隔离热环境常驻**：Builder 修复后增量重编/热重载，Tester 直接打热环境复测；
3. **Fail-Fast + 一次性结构化现场包**：首错即停并聚合全套现场直连送达 Builder；
4. **PR CI 文件级并发与分片（Sharding）**：按独立动线拆分的 `.spec.ts` 天然无状态依赖，CI 启用多 Worker 与 `--shard=i/N` 将子系统回归压至分钟级。

### 4.5 三大治理 Skill 规范蓝图与角色挂载

| Skill 名称 | 挂载角色 | 核心规范内容 | 配对确定性门禁 |
| --- | --- | --- | --- |
| **`slice-implementation`** | Builder | 消费 5 区块 Issue 与 `docs_anchors`、严守 `write_paths`、前端可测试性契约（`data-testid`）、消费 Evidence Pack / Repair Contract 原地修复、识别设计冲突触发 DCR | 编译、`go vet`/`tsc`、Linter、`write_paths` diff 校验 |
| **`blackbox-test-governance`** | E2E Tester | 集中目录与 `1 目标 = 1 文件`、禁工单号命名与 `FLOWS.md` 查表追加优先、三维标签与 `TAGS.md`、API 造数与真实落库、存量四道防越界与 `Test Diff Justification`、Fail-Fast 现场包 | `validate_test_suite.py` 全套 6 项检查 |
| **`readonly-root-cause-investigation`** | Investigator | 脱离 Builder 假设独立复核、Evidence Pack + 代码 diff + `docs_anchors` 三角比对、区分实现缺陷（Repair Contract）与设计冲突（DCR）、划定最小改动边界 | 全只读沙盒（`git status` 零写入） |

## 5. 交付结果、质量预期与上下游交接

### 5.1 交付预期

- **主干持续绿灯且零测试腐化**：每次合入均经子系统全量黑盒 CI 与 `validate_test_suite.py` 验证，测试目录永远保持按业务动线清晰索引、无工单号碎片；
- **研发吞吐与反馈闭环高效可控**：常规 T1–T3 切片在单分支隔离热环境中全程无人值守闭环交付，2 轮不收敛自动熔断查根因，彻底避免无限试错或 PR 爆炸；
- **上游同步契约**：落地本工作流套件时，同步将 `agentic-delivery-planner` 的常规 T1–T3 处方默认指向本工作流两层黑盒通道（仅 T4 保留专项审计与人工合并闸口），并在 AC 命令模板中优先绑定 `@flow:<flow>` / `@ac:<plan_key>:<AC-ID>`。

### 5.2 上下游交接

- **消费上游**：直接消费 [L3 交付规划与提单工作流](L3-wf-delivery-planner.md) 发布的 5 区块精简 Issue 与隐藏 `issue-envelope`；
- **异常回流**：遇公共 UI 组件缺口回流 [L3 UI 系统工作流](L3-wf-ui-system.md)（`iterate` 模式）；遇上游规格矛盾按 [L4 返工路由与 DCR 协议](../l4-mechanisms/L4-rework-routing.md) 回流对应设计层工作流修订并刷新 Issue 锚点。
## 6. 理论依据与业界实践支撑

执行层的两层黑盒测试、选择性 CI 路由、合并队列与 Skill 化门禁体系，建立在现代软件测试工程与 AI 编程最佳实践之上：

- **测试奖杯（Testing Trophy）与“信心优先于覆盖率”**：[Kent C. Dodds 在《Write tests. Not too many. Mostly integration.》](https://kentcdodds.com/blog/write-tests)及[《The Testing Trophy》](https://kentcdodds.com/blog/the-testing-trophy-and-testing-classifications)中指出，强类型与静态分析（TypeScript/ESLint/编译器）已经以极低成本提供了基础置信度，而盲目追求 100% 代码覆盖率会迫使团队编写大量耦合内部实现细节的脆弱单测，反而拖慢重构。本工作流据此用零 Token 静态底线打底，把测试预算全部投入高置信度的外部行为黑盒验证（UI Playwright E2E + 真实 HTTP/DB API 契约测试）。
- **Playwright 最佳实践与标签驱动的选择性 CI 回归**：[Playwright 官方最佳实践](https://playwright.dev/docs/best-practices)强调测试应只面向用户可见行为、用例间完全隔离并复用 `storageState` 登录态；配合 [Playwright Test Annotations（`--grep` 标签过滤）](https://playwright.dev/docs/test-annotations) 与业界在 GitHub Actions 中验证的 [基于 `git diff` 路径到 `@tag` 映射的选择性执行模式](https://medium.com/@denisskvrtsv/selective-test-execution-mechanism-with-playwright-using-github-actions-f4673073405e)，以及 [Datadog Test Impact Analysis 对共享基础文件自动回退全量测试的防漏测机制](https://docs.datadoghq.com/tests/test_impact_analysis/)，构成了本工作流“单 Issue 跑局部动线 + PR CI 按子系统跑全量 + 触及共享基建自动升级全量”的三档精准路由底座。
- **并发合流保护（GitHub Merge Queue）**：[GitHub Merge Queue 官方实践](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue)通过为队列中待合并 PR 依次生成临时合流分支（`main/pr-1`、`main/pr-2`）触发 CI 校验，并在某个 PR 失败时自动将其踢出队列、重建后续健康 PR 的合流分支，从工程上根治多并发 PR 各自绿灯、合入主干却互相冲突的经典顽疾。
- **评估-优化闭环与确定性规则执行**：[Anthropic《Building Effective AI Agents》](https://www.anthropic.com/research/building-effective-agents)指出，在具备清晰验收标准的场景下，将生成者与独立评估者组成 Evaluator-Optimizer 闭环能显著提升交付质量；[Claude Code 官方最佳实践](https://code.claude.com/docs/en/best-practices)进一步强调“把团队流程写进 Skill、给 Agent 可运行的真实检查、并用确定性 Hook 与权限沙盒强制执行不可例外的规则”。这正是本工作流采用 Builder ↔ Tester 跨会话直连、三大治理 Skill 强制挂载与 `validate_test_suite.py` 硬门禁的核心推导依据。
