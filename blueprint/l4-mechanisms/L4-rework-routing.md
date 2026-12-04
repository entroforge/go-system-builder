# L4 返工路由、熔断与跨层设计变更回流（DCR）

## 1. 范围与设计原则

本篇定义工作流内部与跨层之间的全部返工路由规则，覆盖：
- 设计层局部阶段修订与跨子系统冲突回退；
- 执行层 8 轮局部黑盒零文件内存直连负反馈、按需根因深潜与单一 PR CI 原地修复；
- 执行层 T4 高危专项审计驳回处理；
- 跨层回流设计层（DCR 与公共 UI 组件迭代）；
- 有界循环上限、收敛判定与现场事实保留。

所有路由均由 **L2 两层职责边界、确定性门禁结果与熔断计数器** 驱动；用户暂停、Provider 故障、进程中断与脚本异常属于运行态恢复，见 [L4 停顿与恢复](L4-pause-resume.md)。

## 2. 标准路由动作

| 路由动作 | 语义 | 是否跨工作流 |
| --- | --- | --- |
| `continue` | 当前阶段门禁通过，推进至下一阶段 | 否 |
| `revise` | 回到本工作流上游阶段修订产物（设计层为主） | 否 |
| `direct_fix` | 执行层 Tester 通过内存直传诊断（含轮内 ≤2 次短澄清）给 Builder 在同分支原地修复（共享 8 轮黑盒总预算） | 否 |
| `investigate` | 同指纹连挂 2 次、连 3 轮无进展或 A→B→A 震荡时按需拉起全新只读 Investigator 穿透表象查根因 | 否 |
| `repair` | 按 Investigator 内存直返三轨裁决执行定点修复（`code_defect` 同根因 ≤2 轮；`test_defect` 授权 Tester 修断言） | 否 |
| `ci_inplace_fix` | PR CI 失败，拉回同一 PR 分支原地修复并重推（上限 3 轮；严禁另开新 Issue） | 否 |
| `return_to_ui_iterate` | 实现期确认缺少复用 UI 组件，回流 `agentic-ui-system` 的 `iterate` 循环补齐 | 是 |
| `return_to_design` | 确认上游规格矛盾或基线缺陷，写入 DCR 并将 Issue 标为 `blocked::design`，回流设计层修订 | 是 |
| `wait_human` | 命中人工决策闸口（如范围锁定、Plan→Apply、Class C 变更、删测红线、T4 合并） | 否（暂停自动推进） |
| `blocked` | 达到循环上限或环境/外部条件不可自动收敛，保留现场并交人处理 | 否 |

## 3. 分层路由矩阵

### 3.1 设计层工作流路由矩阵

| 来源工作流与阶段 | 触发条件 | 路由动作 | 恢复/复验范围 |
| --- | --- | --- | --- |
| **S0 公共基线与定界** | 系统边界、Context Map 或技术选型存在歧义 | `wait_human` | 人工拍板并登记 `ASSETS.md` |
| **`agentic-ui-system`** | U1–U4 确定性门禁或独立 Reviewer 发现阻塞项 | `revise → 对应 UI 设计/组件阶段`（上限 2 轮） | 重跑 U1–U4 门禁与 Fresh 终审 |
| **`agentic-ui-system`** | 需对既有组件做破坏性变更（Class C） | `wait_human` | 获批后写入变更说明并通知受影响子系统 |
| **`agentic-admin-spec`** *(及其他子系统设计套件)* | 16 条跨文档一致性审计或内部确定性门禁失败 | `revise → 对应子系统设计阶段`（上限 2 轮） | 重跑门禁与 Fresh 终审 |
| **`agentic-delivery-planner` Phase 1** | C1–C8 只读审计发现任意 BLOCKER 跨子系统冲突 | `blocked → 回退冲突子系统或公共基线目录修订` | 冲突资产修订并重登 `ASSETS.md` 后重跑 Phase 1 |
| **`agentic-delivery-planner` Phase 2/3** | Gate 1/2 门禁失败或 Phase 3 独立终审 `REVISE` | `revise → delivery-planner`（上限 2 轮） | 重跑 Gate 1/2 与全新上下文终审 |
| **`agentic-delivery-planner` Plan 收尾** | 全部门禁与独立终审 `PASS` | 渲染预览、登记 `ASSETS.md` 并干净退出（`wait_human` 审阅后执行 `--apply`） | 人工确认后运行 `publish_issues.py --apply` |

### 3.2 执行层单 Issue 工作流路由矩阵

| 来源阶段 | 触发条件 | 路由动作 | 复验范围 |
| --- | --- | --- | --- |
| **Phase 0 Preflight & Boot** | `depends_on` 未关闭、领单锁冲突、或 `docs_anchors` 不存在 | `blocked` | 补齐依赖或刷新锚点后重新触发 |
| **Phase 0 Preflight & Boot** | 本地槽位端口/DB 初始化失败 | 回收残留槽位并重试 1 次；仍失败转 `blocked` | 完整 Phase 0 健康探针 |
| **Phase 1 Build & Static** | 编译、`go vet`、`tsc`、Linter 或 `write_paths` 白名单失败 | `revise → builder-<plan_key>` 原地自修 | 全套本地静态底线 |
| **Phase 1 Build & Static** | 发现缺少公共复用 UI 组件 | `return_to_ui_iterate` | UI 套件 `iterate` 补齐组件后继续 Phase 1 |
| **Phase 1 Build & Static** | 发现 `docs_anchors` 规格不可实现或内部矛盾 | `return_to_design`（写入 DCR） | 设计层修订并刷新 Issue 锚点后重入 |
| **Phase 2 Local Black-Box** | `validate_test_suite.py` 拦截（工单号命名、`FLOWS.md` 失步、非法标签、越界写业务代码） | `revise → tester-<plan_key>` 原地自修 | 重跑 `validate_test_suite.py` |
| **Phase 2 Local Black-Box** | 局部黑盒测试失败且误差在收敛（`round < 8`） | `direct_fix`（内存直传诊断 + 轮内 ≤2 次短澄清给 Builder） | Builder 修复 → L1 秒测挂掉用例 → 转绿后 L2 跑整能力集 |
| **Phase 2 Local Black-Box** | 同指纹连挂 **2 次**、连 **3 轮**无进展或出现 **A→B→A 震荡** | `investigate`（先验环境干净，按需拉起全新只读 Investigator） | 进入 Phase 3（不耗尽 8 轮则可继续推进） |
| **Phase 2 Local Black-Box** | 局部黑盒全绿且通过 L3 出口治理门禁 | `continue → Phase 4` | 推送单一 PR 并触发平台 CI |
| **Phase 3 Deep Investigation** | Investigator 判定 `verdict == "code_defect"` | `repair`（内存直传根因与最小修复约束回 Builder，同根因 ≤2 轮） | Builder 定点修复 → L1 秒测 → L2 整能力集 |
| **Phase 3 Deep Investigation** | Investigator 判定 `verdict == "test_defect"` | `revise → tester`（独立裁决授权修正业务断言） | 重过治理门禁并重跑 L2 整能力集 |
| **Phase 3 Deep Investigation** | Investigator 判定 `verdict == "design_conflict"` | `return_to_design`（写入 DCR，标 `blocked::design`） | 设计层修订并刷新锚点后重入 |
| **Phase 3 Deep Investigation** | 总黑盒轮次达 **8 轮**或同根因复修 **2 轮**仍无进展 | `blocked` | 释放端口/DB，保留 Worktree 与 `delivery-summary.md` 轨迹交人裁决 |
| **Phase 4 PR & Subsystem CI** | CI 命中删测/`.skip`/断言缩水红线（`exit 2`） | `wait_human` | 人工确认为合法规格缩减还是误删回归测试 |
| **Phase 4 PR & Subsystem CI** | CI 子系统全量黑盒测试或 Rebase 失败（≤ 3 轮） | `ci_inplace_fix`（拉回**同一分支**原地修复重推） | 重跑局部命中动线 + PR 子系统全量 CI |
| **Phase 4 PR & Subsystem CI** | PR CI 连续 3 轮原地修复未收敛 | `investigate`（升级只读 Investigator）→ 仍未收敛转 `blocked` | 保留 PR 现场与 CI 日志交人裁决 |
| **Phase 5 Release & Unlock** | T1–T3 达到子系统全量 CI 绿灯 | `continue → 合并并关闭 Issue` | 回收隔离槽位并刷新 `ready_frontier` |
| **Phase 5 Release & Unlock** | T4 专项安全/迁移审计驳回 | `repair → Phase 1`（同分支修复） | 重跑局部验收 + PR CI + 重新 T4 审计 |
| **Phase 5 Release & Unlock** | T4 人工合并审批通过 / 驳回 | 通过 → 合并解锁；驳回 → 按意见转 `repair` 或 `return_to_design` | 按驳回意见复验 |

## 4. 跨工作流回退：设计变更请求（DCR）

执行层严禁私自修改 `docs/` 锁定设计正文，也不得嵌套调用设计工作流。所有上游规格矛盾统一通过 **DCR（Design Change Request）** 回流设计层。

### 4.1 触发条件

- `docs_anchors` 指向的设计条款之间存在逻辑冲突或与 `shared-contracts` 矛盾；
- 目标数据库、接口或交互规则存在缺失，导致无法在不猜测业务语义的前提下实现；
- Issue AC 与权威设计规格直接冲突；
- 唯一可行的修复方案必须修改已锁定的领域模型、共享契约或公共 UI 基线。

普通实现缺陷留在执行层的 `direct_fix` / `investigate` / `repair` 闭环内解决，不触发 DCR。

### 4.2 DCR 目标归属与落盘契约

DCR 落盘路径：`<target-asset-dir>/dcr/DCR-<plan_key>-<seq>.md`（由目标资产目录承载，纳入 Git 版本控制）。

| 字段 | 说明 |
| --- | --- |
| `dcr_id` | 全局唯一编号，如 `DCR-CAT-03-01` |
| `source_plan_key` | 触发该 DCR 的 Issue `plan_key` 与 PR/分支引用 |
| `target` | 目标归属：`foundation` \| `ui-system` \| `subsystem:<subsystem_id>` |
| `change_class` | 预计影响级别：`Class B`（单子系统）或 `Class C`（公共基线破坏性变更，需人工拍板） |
| `conflicting_anchors` | 存在矛盾的精确 `docs_anchors` 列表 |
| `factual_evidence` | 触发矛盾的复现证据、代码位置、测试失败摘要（只列事实） |
| `proposed_resolution` | 期望设计层澄清或修订的方向（不替设计层越权定稿） |

### 4.3 DCR 回流与恢复执行流程

1. **现场冻结**：Builder / Tester / Investigator 写入 DCR 文件，工作流将对应 Issue 打标 `blocked::design` 并挂起当前分支（保留 Worktree 与已有提交，不丢弃有效工作）；
2. **人工分诊**：主会话向人工展示 DCR 摘要；若属于 `Class C` 公共基线变更，须先获得人工明确批准；
3. **设计层修订**：按 `target` 重新运行对应设计工作流（或修订公共基线），通过其确定性门禁与独立交叉审查并更新 `ASSETS.md`；
4. **幂等刷新工单**：运行 `agentic-delivery-planner`（Plan → Apply），按 `plan_key` 幂等刷新受影响活跃 Issue 的 `docs_anchors` 与 AC 正文（不影响已关闭的无关 Issue）；
5. **精准重入执行层**：移除 `blocked::design` 标签，按变更影响面恢复原分支执行：
   - 仅澄清局部实现细节 → 直接从 Phase 1 继续修改并重跑 Phase 2 局部验收；
   - 变更 AC 或业务行为预期 → 同步更新 `tests/` 断言（附 `Test Diff Justification`）并重跑 Phase 2 与 Phase 4；
   - 变更 `write_paths` 或拆分出新前置依赖 → 先完成新前置依赖合入，再基于最新 `main` Rebase 原分支继续。

## 5. 有界循环总表与收敛规则

所有循环上限均作为外层工作流脚本的控制流常量硬编码管理，绝不依赖子 Agent 自行计数：

| 循环类型 | 所属层 | 默认上限 | 超限逃逸路径 |
| --- | --- | --- | --- |
| 设计层门禁与交叉审查修订 | 设计层 | 2 轮 | 停止自动修订，返回未收敛 Finding 交人裁决 |
| WF-E1 静态底线就地自修 | 执行层 | 每次改动 **2 轮** | 不消耗黑盒预算；超限标 `blocked` |
| WF-E1 黑盒验收总负反馈循环 | 执行层 | **8 轮**（同错连挂 2 次 / 连 3 轮无进展 / A→B→A 震荡按需触发 Investigator） | 达 8 轮标 `blocked`，释放端口/DB 并保留 Worktree 与完整轨迹 |
| WF-E1 同根因 Post-Investigator 复修 | 执行层 | **2 轮** | 标 `blocked`，释放端口/DB 并交人裁决 |
| PR CI 同分支原地修复（WF-E2） | 执行层 | **3 轮** | 升级只读 Investigator；仍未收敛转 `blocked` 交人处理 |
| T4 专项审计驳回修复 | 执行层 | 2 轮 | 标 `blocked`，提交审计报告交人裁决 |

### 强制停止与状态枚举

满足以下任一条件立即停止自动循环：达到 8 轮全局上限、同一根因经 Investigator 介入后连续两轮无进展、确认需要变更需求或设计规格（DCR）、命中人工红线（`exit 2`）、或基础运行环境不可用。工作流终止状态必须明确区分为：`converged`、`waiting_design`、`waiting_human`、`blocked`、`exhausted`。

执行层运行期通过 ZCode 原生 `report()` 实时记录每轮内存轨迹（由 journal 持久化），不写中间交接 JSON 文件；仅 DCR 文件与终态 `delivery-summary.md` 落盘输出。

## 6. 理论依据与业界实践支撑

本规范的“8 轮全局收敛预算 + 局部卡壳/震荡触发只读深潜 + 明确逃逸至人类/设计层”机制，源于分布式系统稳定性工程的经典模式：

- **断路器模式（Circuit Breaker）**：由 Michael Nygard 在《Release It!》中推广并经 [Martin Fowler 总结的 Circuit Breaker 模式](https://martinfowler.com/bliki/CircuitBreaker.html)指出，当受保护调用持续失败达到预设阈值时，断路器必须主动跳闸（Trip to Open），立即阻止后续无意义的重复调用以防资源耗尽与级联雪崩，同时触发告警介入。将这一模式引入多智能体返工路由后，外层工作流把**局部卡壳检测**（同指纹连挂 2 次、连 3 轮无进展或 A→B→A 震荡 → 切全新只读 Investigator 破局）与**全局硬上限**（8 轮未收敛 → 跳闸终止）分离，既给足复杂功能多阶段收敛空间，又彻底消灭原地打转与 Token 雪崩。
