# L2 执行层总纲（多 Workflow 事件驱动、两层黑盒测试与 Skill 化治理）

## 1. 定位、目标与核心产出

执行层负责软件工程的后半段（关注点 S6–S11）：**面向设计层发布的标准 Issue 树，在平台无关的 Issue + PR/MR + CI/CD 体系中，通过按触发事件切分的 4 条短生命周期 ZCode 工作流（WF-E1 ~ WF-E4）与 2 条零 Token 平台原生 CI 流水线（CI-1 / CI-2），结合临时槽位隔离、两层黑盒测试、跨会话直连熔断与 Skill 化角色治理，将设计规格高效、零回归地合入主干。**

执行层必须交付三类正式产出：
1. **严格限定在 `write_paths` 内的业务代码与向后兼容迁移**：通过零 Token 静态底线与时间戳/Expand-and-Contract 迁移规范，与 `docs_anchors` 规格保持一致；
2. **持续干净、可索引的黑盒测试资产**：沉淀在集中式 `tests/` 目录与 `tests/FLOWS.md` 动线看板中，100% 追溯 Issue 验收标准；
3. **单一闭环的 PR/MR 合并记录与常绿主干**：合入前严守 **`1 Issue = 1 Branch = 1 PR`**，经受影响子系统全量黑盒 CI 与 Merge Queue 验证后合并（T4 高危附加独立审计与人工审批）；合入后若暴露主干回归则执行 Revert-First 并另开新缺陷 Issue。

## 2. 执行层事件驱动拓扑（4 条 ZCode 工作流 + 2 条平台原生 CI）

为避免本地开发会话长时挂起等待异步远端 CI、Merge Queue 或跨天人工审批，执行层严格按**触发事件与生命周期**解耦：

| 执行单元 | 载体形态 | 触发事件 | 核心职责与出口 | L3 详细蓝图 |
| --- | --- | --- | --- | --- |
| **WF-E1：`issue-delivery`** | ZCode 工作流 | 从 `ready_frontier` 原子领单 | 申请临时 `SLOT_ID` 热环境 → Builder 编码+静态底线 → Tester 局部黑盒+治理门禁 → 8 轮零文件内存直连负反馈（卡壳/震荡按需触发只读 Investigator）→ 推单一 PR，**释放槽位干净退出** | [L3-wf-issue-delivery.md](../l3-workflows/L3-wf-issue-delivery.md) |
| **CI-1：PR 回归与分诊** | 平台原生 CI（零 Token） | PR 创建、增量 Push、进入 Merge Queue | 干净冷启动 → 静态底线 + `validate_test_suite.py`（删测红线 `exit 2`）→ `git diff` 映射子系统全量黑盒（共享基建/迁移升级全量）→ **Retries 区分 `flaky` vs `failed`** → Merge Queue 合流 | 见 [L3-wf-pr-remediation.md](../l3-workflows/L3-wf-pr-remediation.md) §4.1 |
| **WF-E2：`pr-remediation`** | ZCode 工作流 | CI-1 确认为持续 `failed`、Merge Queue/Rebase 冲突、或人工/T4 Review 驳回 | 临时申请槽位拉取**同一 PR 分支** → 根因与 Review 评论语义分诊 → 同分支原地修复（连挂升级 Investigator；规格变更走 DCR）→ 复验重推并**释放槽位干净退出**（≤3 轮） | [L3-wf-pr-remediation.md](../l3-workflows/L3-wf-pr-remediation.md) |
| **WF-E3：`t4-security-audit`** | ZCode 工作流 | **仅 `difficulty_tier == "T4"` 且 CI-1 全绿** | 全新只读上下文按 `risk_tags`（鉴权/资金/DDL Expand-and-Contract 与回滚/破坏性 API）深审 → 发表 PR 审计报告；PASS 交人类 Approval，REJECT 唤醒 WF-E2 | [L3-wf-t4-audit.md](../l3-workflows/L3-wf-t4-audit.md) |
| **CI-2：合并解锁与主干守卫** | 平台原生 CI（零 Token） | PR 合入 `main` / 定时 Nightly 全仓回归 | 1. 合并后关闭 Issue、刷新 `ready_frontier` 解锁下游<br>2. 定时全仓全量黑盒回归与 Flaky 隔离统计；`main` 变红时触发 WF-E4 | 见 [L3-wf-mainline-incident.md](../l3-workflows/L3-wf-mainline-incident.md) §4.1 |
| **WF-E4：`mainline-incident`** | ZCode 工作流 | CI-2 确认 `main` 持续失败（已排除已知 Flake） | **Revert-First**：Flake 感知肇事定位（Culprit Finding）→ 发起 Revert PR 迅速恢复主干绿灯（不可逆 DDL 交人）→ **另开新缺陷 Issue** 进入下一轮 WF-E1 | [L3-wf-mainline-incident.md](../l3-workflows/L3-wf-mainline-incident.md) |

## 3. 两层黑盒测试、Flake 分诊与主干保护模型

| 层级 | 执行载体与时机 | 验证内容 | 失败处理规则 |
| --- | --- | --- | --- |
| **零 Token 静态底线** | WF-E1 / WF-E2 本地 & CI-1 | 编译检查、`go vet`、`tsc --noEmit`、Linter、`write_paths` 越界校验、时间戳迁移校验、`validate_test_suite.py` | 秒级阻断，责任方就地自修 |
| **第 1 层：切片级局部黑盒（快）** | WF-E1 本地热环境（Tester 会话） | 仅跑当前 Issue 命中范围：<br>• **含 UI 交互切片**：局部 Playwright E2E（真实前后端 + DB）<br>• **纯后端/并发/权限/DDL 切片**：真实 HTTP + DB API 黑盒契约与 `-race` 测试 | **Fail-Fast + 三级递增复测**：全内存直传诊断给 Builder（含轮内 ≤2 次短澄清），总预算 **8 轮**；同指纹连挂 2 次、连 3 轮无进展或 A→B→A 震荡即拉起全新只读 Investigator |
| **第 2 层：子系统全量黑盒与 Flake 分诊（稳）** | 平台原生 CI-1（干净冷启动） | 按 `git diff` 映射运行受影响子系统**全量黑盒**（含关联 `journeys/`；触及共享基建/迁移/公共夹具自动升级全量），并通过 Retries 区分 `flaky` 与 `failed` | `flaky` 记账并按阈值自动隔离（Quarantine）另建稳定化单；仅持续 `failed` 或合流冲突唤醒 WF-E2 在**同一 PR 分支原地修复** |
| **T4 高危专项闸口（按需）** | WF-E3（仅 `T4` 且 CI-1 全绿） | 针对鉴权、资金、Expand-and-Contract DDL 迁移与回滚、破坏性 API 做独立只读深审 | 审计驳回唤醒 WF-E2；通过后强制经人类 PR Approval 方可合并 |
| **合并后主干守卫（兜底）** | 平台原生 CI-2 + WF-E4 | 定时全仓全量黑盒回归捕获跨子系统隐性耦合 | **Revert-First**：定位肇事提交并 Revert 恢复主干绿灯，再开**新缺陷 Issue** 走 WF-E1 |

## 4. 多 Issue 并发调度、Merge Queue 合流与并发 DDL 治理

1. **从 `ready_frontier` 并发领取**：调度层扫描所有 `depends_on` 已关闭且无锁的就绪 Issue 并发拉起多条 WF-E1；设计层 Gate 2 已保证同 Milestone 并发 `write_paths` 前缀零重叠。
2. **Merge Queue 推测合流**：多条并发 PR 陆续就绪后进入托管平台 Merge Queue，基于最新 `main` 串行/推测校验合流并自动踢出失败 PR，防止大 Diff 阻塞小切片、保证主干永远绿灯。
3. **并发安全数据库迁移**：所有 DDL 迁移文件统一采用**时间戳前缀**（消除多 PR 编号撞车），不兼容表结构调整严格遵循 **Expand-and-Contract（扩展-迁移-收缩）**三步演进，保证在线兼容与合并后安全 Revert。
4. **合并关闭即解锁下游**：PR 合入 `main` 后由 CI-2 自动关闭 Issue 并刷新 `ready_frontier`，无缝释放下一批并发切片。

## 5. 单 Issue 协作模型：零文件内存直连、8 轮负反馈与上游逃生通道

- **三角色硬权限隔离**：Builder（仅写 `write_paths`）、E2E Tester（对业务只读，仅写 `tests/`）、Investigator（全仓库只读、全新干净上下文）。
- **零文件内存直连与 8 轮负反馈**：WF-E1 运行期内不落盘中间交接 JSON 文件，由 ZCode 外层工作流将 Tester 的结构化失败诊断与真实命令报错尾部直接内存透传给 Builder，并支持轮内 ≤2 次短澄清（补 `data-testid` 或核对前置条件，严禁放宽业务断言）。黑盒验收总收敛预算硬锁为 **8 轮**（静态编译/Lint 就地自修不计入此预算）；一旦出现**同指纹连挂 2 次、连续 3 轮无进展或 A→B→A 历史指纹震荡**，立刻拉起全新只读 Investigator 注入内存失败轨迹查透根因，内存直返三轨裁决（`code_defect` / `test_defect` / `design_conflict`）。
- **两条向上游设计层的逃生通道**：确认 `docs_anchors` 规格矛盾（含人类 PR Review 要求改变已锁定契约）时严禁私自改代码，写入 DCR 并标 `blocked::design` 回流设计层；确认缺少公共复用 UI 组件时回流 `agentic-ui-system` 的 `iterate` 循环。

## 6. 执行层运行态与短命槽位隔离（Ephemeral Runtime & Isolation）

1. **Worktree + 端口 + 数据库三层隔离**：每条运行中的 WF-E1 / WF-E2 / WF-E4 临时分配空闲 `SLOT_ID`（独立 Worktree、独立端口组、独立 DB 实例/Schema），彻底隔离并发干扰。
2. **随用随放（短命本地槽位 + 持久远端分支）**：WF-E1 推完 PR、WF-E2 重推完成或进入 `blocked` 后**立刻停服并回收本地热环境与端口槽位**，只保留远端分支作为持久化事实源，杜绝长时等待审批导致本地资源枯竭。
3. **本地热环境与 CI-1 同源不同寿**：二者共用同一套编排定义、迁移命令与 `tests/fixtures/` API 造数层（零环境漂移）；本地在单次工作流周期内热重载实现秒级复测，CI-1 每次干净冷启动保证绝对可复现。

## 7. 自描述黑盒测试架构、Skill 化挂载与四大提速杠杆

- **架构自描述组织（零 JSON 范围拐杖）**：所有黑盒测试集中收口于根目录 `tests/`（`fixtures/`、`pages/<subsystem>/`、`e2e/<subsystem>/`、`e2e/journeys/`、`api/<subsystem>/`、`FLOWS.md`、`TAGS.md`）。目录树直接镜像业务子系统，文件粒度严守 **`1 个闭合用户能力（<object>-<capability>）= 1 份语义化文件`**，该能力下的**正向主闭环 + 反向拒绝 + 边界场景**全部内聚于同一文件内；UI 动线（`e2e/<sub>/<object>-<capability>.spec.ts`）与后端契约黑盒（`api/<sub>/<object>_<capability>_test.go`）**同名成对**。开工前按修改边界直接从目录树定位对应能力文件，以 `validate_test_suite.py` 门禁一票否决工单号命名与删测保绿（存量改测必附 `Test Diff Justification`）。
- **四大提速杠杆**：API 造数 + `storageState` 登录态复用；本地隔离热环境常驻；Fail-Fast 首错即停 + 一次性结构化现场包；CI-1 文件级多 Worker 与 `--shard=i/N` 分片。
- **三大治理 Skill 强制挂载**：

| 角色抽象 | 必读挂载 Skill | 对应零 Token 确定性门禁 |
| --- | --- | --- |
| **Builder（开发）** | `slice-implementation` | 编译、`go vet` / `tsc --noEmit`、Linter、`write_paths` diff 白名单、时间戳迁移校验 |
| **E2E Tester（黑盒验收）** | `blackbox-test-governance` | `validate_test_suite.py`（禁工单号命名正则、`FLOWS.md` 双向对齐、合法 Tag、写白名单、删测/`.skip` 守门、AC 100% 映射） |
| **Investigator（只读根因调查）** | `readonly-root-cause-investigation` | 全只读沙盒校验（零文件写入 diff） |

## 8. 执行层关注点覆盖地图（S6–S11）

| 标签 | 关注点 | 主责载体 | 完成证据 |
| --- | --- | --- | --- |
| **S6** | 切片实现与本地静态底线 | WF-E1 Builder（临时槽位 Worktree） | 编译、静态底线、时间戳迁移通过且严守 `write_paths` |
| **S7** | 局部黑盒验收与子系统全量回归 | WF-E1 Tester（局部）+ CI-1（子系统全量与 Flake 分诊） | 局部 AC 100% 实证通过 + CI-1 子系统全量绿灯 |
| **S8** | 根因调查（卡壳/震荡按需触发） | WF-E1 / WF-E2 只读 Investigator | 内存直传根因与三轨裁决（`code_defect` / `test_defect` / `design_conflict` DCR） |
| **S9** | 原地修复与合流冲突自愈 | WF-E1（局部直连）/ WF-E2（PR CI 与 Review 自愈） | 同分支复验通过，严守 `1 Issue = 1 Branch = 1 PR` |
| **S10** | 测试治理门禁与 T4 高危专项审计 | `validate_test_suite.py` + WF-E3（仅 T4 按需） | 治理门禁绿灯；T4 附独立安全/Expand-and-Contract 迁移审计报告 |
| **S11** | 合并发布、下游解锁与主干守卫 | Merge Queue + 人类 Approval（T4）+ CI-2 + WF-E4 | 绿灯合入记录、下游 `ready_frontier` 刷新、异常 Revert-First 记录 |
