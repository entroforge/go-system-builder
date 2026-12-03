# L2 执行层总纲（Issue 驱动、两层黑盒测试与 Skill 化治理）

## 1. 定位、目标与核心产出

执行层负责软件工程的后半段（关注点 S6–S11）：**面向设计层发布的标准 Issue 树，在平台无关的 Issue + PR/MR + CI/CD 体系中，通过多 Issue 并发调度、隔离运行态、两层真实黑盒测试、跨会话直连熔断与 Skill 化角色治理，将设计规格高效、零回归地合入主干。**

执行层必须交付三类正式产出：
1. **严格限定在 `write_paths` 内的业务代码变更**：通过零 Token 静态底线，并与 `docs_anchors` 规格保持一致；
2. **持续干净、可索引的黑盒测试资产**：沉淀在集中式 `tests/` 目录与 `tests/FLOWS.md` 动线看板中，100% 追溯 Issue 验收标准；
3. **单一闭环的 PR/MR 合并记录**：严守 **`1 Issue = 1 Branch = 1 PR`**，经受影响子系统全量黑盒 CI 验证通过后合并（T4 高危附加专项审计与人工发布审批）。

## 2. 两层黑盒测试架构

执行层以**外部真实行为效果**为核心验证标尺，建立“零 Token 静态底线 + 两层黑盒测试 + T4 高危按需加闸”的分层验证模型：

| 层级 | 执行载体与时机 | 验证内容 | 失败处理规则 |
| --- | --- | --- | --- |
| **零 Token 静态底线** | Builder 本地 & PR CI | 编译检查、`go vet`、`tsc --noEmit`、Linter、`write_paths` 越界校验、`validate_test_suite.py` 测试治理门禁 | 秒级阻断，责任方就地自修 |
| **第 1 层：切片级局部黑盒验收（快）** | 单 Issue 工作流内（E2E Tester 会话） | 仅跑当前 Issue 命中的局部黑盒动线：<br>• **含 UI 交互切片**：局部 Playwright E2E（真实前后端 + DB）<br>• **纯后端/并发/权限/DDL 迁移切片**：真实 HTTP + DB 的 API 黑盒契约与 `-race` 并发测试 | **Fail-Fast**：首错即停并打包全套现场，通过跨会话直连反馈 Builder；同一失败连挂 2 轮熔断拉起只读 Investigator |
| **第 2 层：子系统全量黑盒回归（稳）** | PR/MR 触发的平台 CI | 按 `git diff` 命中的子系统运行该子系统**全量黑盒测试**（含 E2E、API 黑盒契约与关联跨子系统黄金动线）；触及共享基建/迁移/公共夹具时自动升级全量回归 | 失败直接拉回**当前同一个 PR 分支**原地修复重推（未合入主干前严禁另开新 Issue） |
| **T4 高危专项闸口（按需）** | 仅 `issue-envelope.difficulty_tier == "T4"` | 针对资金/支付、认证鉴权、不可逆 DDL 迁移、破坏性 API 执行专项安全/回滚复核与人工合并审批 | 未获明确人工批准禁止合并（T1–T3 走极速通道，不叠加此闸口） |

## 3. 多 Issue 并发调度、合流与依赖解锁机制

执行层不是一次只跑一条 Issue 的单车道，而是面向 `issues-plan.json` 依赖网的**并发交付流水线**：

1. **从 `ready_frontier` 并发领取**：执行调度读取当前所有 `depends_on` 已关闭的就绪 Issue（`ready_frontier`），同时拉起多条彼此隔离的单 Issue 执行工作流。由于设计层 Gate 2 已保证同 Milestone 内并发 Issue 的 `write_paths` 前缀零重叠，多条分支可以安全并行推进。
2. **主干前进后的合流与基线漂移处理（Rebase / Merge Queue）**：多条并发 PR 陆续合入主干时，先合入的 PR 会推进 `main` 基线。后续 PR 在合入前必须基于最新 `main` 执行 Rebase/Merge 并重跑 PR CI（或在托管平台启用 Merge Queue 串行化验证合流），确保合入后的主干始终保持子系统全量黑盒绿灯；若在路由注册等极少数公共入口出现轻量文本冲突，在原 PR 分支就地解决并重跑 CI。
3. **合并关闭即解锁下游依赖**：当一条前置 Issue 的 PR 合入主干并关闭 Issue 后，以它为前置依赖的下游 Issue（所有 `depends_on` 均已关闭）自动进入新一轮 `ready_frontier`，无缝触发下一批并发领取。

## 4. 单 Issue 执行协作模型：跨会话直连与 2 轮根因熔断

单 Issue 工作流由三个职责与读写权限硬隔离的角色抽象协同完成，充分利用 ZCode 原生跨会话对话能力保留上下文、在同一个 Worktree 与分支内完成极速闭环。

### 4.1 角色抽象与硬权限隔离

| 角色抽象 | 读写权限边界 | 核心职责 | 严禁行为 |
| --- | --- | --- | --- |
| **Builder（开发）** | 仅写 Issue 声明的 `write_paths` 业务代码与系统迁移 | 消费 5 区块 Issue 正文与 `docs_anchors` 实现代码、通过静态底线、响应 Tester 现场包原地修复 | 严禁修改 `tests/` 下的测试文件与断言；严禁修改 `docs/` 锁定设计正文 |
| **E2E Tester（黑盒验收）** | **只读业务代码**；仅写 `tests/` 下的测试文件、夹具与 `tests/FLOWS.md` | 仅依据 Issue AC 与 `docs_anchors` 维护并运行局部黑盒测试，发现失败立即输出结构化现场包 | 严禁修改业务代码；严禁在对话中被说服放宽或删减验收断言 |
| **Investigator（只读根因调查）** | **全仓库只读**（全新干净上下文，不继承 Builder 先前假设） | 仅在熔断触发时介入，深入表象之下查清代码根因或设计缺漏，输出最小修复契约或 DCR | 严禁直接修改任何业务代码或测试代码 |

### 4.2 四段式执行闭环与核心交接契约

1. **切片实现（Builder）**：在独立 Worktree 切出单一分支，按 `docs_anchors` 编码并通过静态底线。
2. **局部黑盒验收与跨会话直连（E2E Tester ↔ Builder）**：Tester 查 `tests/FLOWS.md` 后追加或新建动线用例，仅跑当前 Issue 命中范围；若失败立即 Fail-Fast 停跑，向 Builder 发送标准**失败现场证据包（Evidence Pack）**：
   - 必须包含：违背的 `AC-ID`、最小复现步骤、预期 vs. 实际结果、Playwright Trace/截图、浏览器控制台报错、失败 HTTP 请求/响应报文、服务端对应时间窗日志。
   - **防合谋放水**：双方读写路径物理隔离，对话只传递现场事实与可测试性补位（如补 `data-testid`），绝不协商降低断言标准。
   - **防无限乒乓与表象补丁**：同一失败的直连修复上限锁定为 **2 轮**。
3. **2 轮根因熔断（只读 Investigator）**：同一失败连挂 2 轮时，工作流强制中止直连，拉起全新上下文的只读 Investigator 查透根因，输出标准**最小修复契约（Repair Contract）**：
   - 必须包含：底层根因与代码位置、对照 `docs_anchors` 的实现缺漏清单、允许触碰的最小改动边界、以及复验命令。
   - Builder 按修复契约定点修复后交回 Tester 复验；若再经 1–2 轮仍不收敛则标 `blocked` 交人裁决。
4. **单一 PR 全量回归合并（Platform CI）**：局部全绿后推送到唯一 PR，由 CI 运行受影响子系统全量黑盒测试与治理门禁，全绿后合并。

### 4.3 两条向上游设计层的逃生通道

- **上游设计矛盾（DCR）**：若排查确认是 `docs_anchors` 设计文档本身存在冲突或不可实现，执行层严禁私自脑补改规格，必须中止编码、将 Issue 标记 `blocked::design` 并写入 DCR 变更包回流设计层。
- **公共 UI 组件缺口**：若实现期确认缺少复用组件，不直接在业务代码硬写一次性替代件，而是回流 `agentic-ui-system` 的 `iterate` 循环补齐组件基线。

## 5. 执行层运行态与隔离拓扑（Runtime & Isolation）

为支撑多条 Issue 并行跑黑盒测试且保证本地与 CI 行为一致，执行层确立三项运行态约束：

1. **Worktree + 端口 + 数据库三层隔离**：每条并行 Issue 运行在独立的 Git Worktree 中，并分配独立的服务端口组与独立的数据库实例/Schema（或隔离容器网络），彻底杜绝多条 Issue 并发执行时的端口争抢与脏数据互相污染。
2. **本地常驻热环境与 PR CI 同源不同寿**：本地单 Issue 环境与 PR CI 共用同一套环境编排定义、数据库迁移命令与 `tests/fixtures/` API 造数层，消除环境漂移导致的“本地全绿、CI 全红”；二者的唯一差异在于生命周期——本地在单 Issue 周期内**常驻热启动**（Builder 增量重编/热重载后秒级复测），PR CI 每次**干净冷启动**确保绝对纯净与可复现。
3. **UI E2E 与纯后端 API 黑盒测试共享造数底座**：浏览器 E2E 与纯后端 API 契约测试统一复用 `tests/fixtures/` 的 API 造数工厂与鉴权状态构造，不维护两套重复的数据准备逻辑。

## 6. 黑盒测试资产组织与治理规范

执行层采用**“物理目录按子系统 + 测试文件按独立用户动线 + 三维标签做跨维度路由”**的正交结构，同时满足高验证参考性与精准变更定位。

### 6.1 集中式目录布局与文件粒度

所有黑盒测试集中存放在仓库根目录 `tests/` 下，与业务源码物理隔离：

```text
tests/
  FLOWS.md                   # 4 列动线索引看板（flow | subsystem | covers | file）
  TAGS.md                    # 合法标签字典，防止标签拼写漂移
  fixtures/                  # 共享 API 造数工厂、storageState 登录态、Page Objects
  e2e/
    <subsystem>/             # 单子系统内的完整用户动线（1 独立用户目标 = 1 份 .spec.ts）
      product-publish.spec.ts
      product-search.spec.ts
    journeys/                # 少数跨子系统黄金主线（如：上架 → 下单 → 支付）
      order-checkout.spec.ts
  api/
    <subsystem>/             # 无 UI 切片的纯后端黑盒契约与并发测试（走真实 HTTP + DB）
```

- **单子系统粒度**：**1 个可独立闭合的用户目标 = 1 份 `.spec.ts`**（例如 `product-publish.spec.ts` 完整覆盖草稿创建、编辑、上架、状态冲突拒绝与下架），前置状态由 `storageState` 与 API 造数就绪，用例彼此完全独立。
- **跨子系统粒度**：`tests/e2e/journeys/` 只保留少数高价值跨子系统黄金主线，细节规则留在子系统内黑盒或 API 契约测试中覆盖。

### 6.2 动线看板（`tests/FLOWS.md`）、语义命名与正则门禁

- **文件名只承载永恒业务语义**：严格采用 `<业务对象>-<用户目标>.spec.ts`，严禁出现 `issue-1`、`pr-12`、`cat-01`、`bugfix-*` 或日期；工单与 AC 追溯统一下沉为代码内标签（`@ac:<plan_key>:<AC-ID>`）。
- **正则门禁一票否决**：`validate_test_suite.py` 扫描 `tests/` 下新增与重命名文件，凡匹配 `issue[-_]?\d+`、`pr[-_]?\d+`、`bug[-_]?\d+`、`fix[-_]?\d+`、`ticket[-_]?\d+` 或 `plan_key` 前缀格式直接报错拦截。
- **查表优先与追加优先**：`tests/FLOWS.md` 维护全仓黑盒动线索引：

```markdown
| flow | subsystem | covers | file |
| --- | --- | --- | --- |
| product-publish | catalog | 商品草稿创建、编辑、上架、下架及状态冲突拒绝 | tests/e2e/catalog/product-publish.spec.ts |
| product-search | catalog | 商品列表筛选、分页与关键词搜索 | tests/e2e/catalog/product-search.spec.ts |
```

Tester 写测试前必须先查 `tests/FLOWS.md`：属于已有动线的新规则或分支，**强制在现有 `.spec.ts` 中追加 `test(...)` 用例**，严禁另起新文件；确属全新独立目标才建新文件并登记上板，门禁脚本强制校验文件与看板双向一致。

### 6.3 三维标签与三档选择性执行路由

每条用例强制声明三维标准标签：`@sub:<subsystem>`（跨子系统动线可标多个）、`@flow:<动线名>`、`@ac:<plan_key>:<AC-ID>`，实现三档精准触发：

| 触发场景 | 路由依据 | 实际执行范围 |
| --- | --- | --- |
| **单 Issue 局部验收** | 当前 Issue 的 `plan_key` 与关联 `flow` | `--grep "@ac:<plan_key>\|@flow:<动线名>"`（秒级只跑命中动线） |
| **PR CI 子系统全量** | `git diff` 命中的 `internal/<sub>` 或 `web/src/modules/<sub>` | 自动映射 `--grep "@sub:<sub>"`，连带捞出 `journeys/` 中带该标签的跨子系统动线 |
| **共享基建敏感变更** | `git diff` 触及 `migrations/`、公共中间件、`tests/fixtures/` 或依赖配置 | 跳过过滤，自动升级跑全量黑盒回归 |

### 6.4 新建覆盖标准与存量变更四道防越界红线

- **全新功能（无存量覆盖）合格标准**：由独立 Tester 依据 Issue AC 与 `docs_anchors` 编写，做到 `AC-ID` 100% 1:1 覆盖；走真实 UI/HTTP 入口并验证真实落库持久化（禁内部 Mock）；同时覆盖正向闭环与关键拒绝/边界态；每条用例自带独立唯一数据、连续运行结果一致；严禁只判 HTTP 200 的空壳断言。
- **存量变更（旧测试或夹具失效）四道防越界红线**：
  1. **夹具归属切分与向后兼容优先**：`tests/fixtures/` 归 Tester，`migrations/` 归 Builder。表结构或接口新增字段时，Tester 更新共享 Fixture 工厂须**优先补合理默认值**，让不关心新字段的存量用例零改动继续通过。
  2. **未声明变更的存量测试为冻结不变量**：只有当前 Issue 明确声明的行为变更点才允许更新旧断言，其余旧测试失败默认按“Builder 引入回归 Bug”打回。
  3. **改旧断言必附设计归因（Test Diff Justification）**：修改已存在测试文件须在 PR 描述中逐条列明 `被改旧用例 → 对应新 docs_anchors 条款 → 确认为规格变更而非回归`；无明确设计锚点支撑严禁改断言。
  4. **物理 Diff 守门防“删测保绿”**：脚本校验 Builder 不碰 `tests/`、Tester 不碰业务目录；PR 出现删除旧测试文件、新增 `.skip` 或断言数明显缩水时，CI 自动拦截并强制人工确认。

### 6.5 单条 Issue 端到端流转示例

以存量演进 Issue `CAT-03`（“商品上架时若库存为 0 须拒绝并返回业务错误码”）为例：
1. **领取与实现**：`CAT-03` 进入 `ready_frontier` 后被领取，Builder 在隔离 Worktree 单一分支中读取 5 区块正文与 `docs_anchors`，仅修改 `internal/catalog/command/`，跑通编译与 `go vet`。
2. **局部验收**：Tester 查 `tests/FLOWS.md` 命中 `product-publish`，在 `tests/e2e/catalog/product-publish.spec.ts` 中追加新 `test(...)`（打标 `@sub:catalog @flow:product-publish @ac:CAT-03:AC-1`），通过 `tests/fixtures/` 走 API 造出库存为 0 的商品，在隔离热环境执行 `--grep "@flow:product-publish"`。
3. **直连与熔断**：若首跑失败，Tester 立即 Fail-Fast 打包标准现场证据包直连传给 Builder 原地修复重测；若连挂 2 轮，工作流自动熔断拉起只读 Investigator 输出最小修复契约交回 Builder。
4. **全量 CI 合流与解锁**：推送到唯一 PR，合流前基于最新 `main` 运行 CI，按 `git diff` 映射 `--grep "@sub:catalog"` 跑完整个 `catalog` 子系统全部黑盒测试（含关联 `journeys/`）与 `validate_test_suite.py` 门禁，全绿合并并自动解锁依赖 `CAT-03` 的下游 Issue。

## 7. 测试与反馈链路四大提速设计

1. **API 造数 + `storageState` 登录态复用**：前置测试数据一律通过 `tests/fixtures/` 走 API 毫秒级构造并复用缓存登录态，消除重复走登录页与菜单点击的耗时。
2. **单 Issue 周期内保持隔离热环境常驻**：工作流启动时拉起一次独立热环境，Builder 修复后仅做增量重编/热重载，Tester 直接打热环境复测，消除每轮容器与建库冷启动。
3. **Fail-Fast + 一次性结构化现场包**：局部验收首错即停，一次性打包全套现场证据直连传给 Builder，避免信息不全反复追问。
4. **PR CI 文件级并发与分片（Sharding）**：按独立动线拆分的 `.spec.ts` 天然无状态依赖，在 PR CI 中启用多 Worker 并发与分片，将子系统全量回归耗时压缩至分钟级。

## 8. Skill 化角色挂载矩阵

执行层全部工程规范（命名、目录、索引、标签、防越界、提速、直连协议与根因调查）统一沉淀为高密度、单一职责的 Skill，按角色抽象显式挂载为**必读项**，并配零 Token 确定性门禁脚本强制执行：

| 角色抽象 | 必读挂载 Skill | 对应零 Token 确定性门禁 |
| --- | --- | --- |
| **Builder（开发）** | `slice-implementation`（按 `docs_anchors` 与 `write_paths` 编码、可测试性契约与 `data-testid` 约定、响应现场包最小修复） | 编译检查、`go vet` / `tsc --noEmit`、Linter、`write_paths` Git diff 白名单校验 |
| **E2E Tester（黑盒验收）** | `blackbox-test-governance`（集中目录、语义命名、`tests/FLOWS.md` 查表与追加优先、三维 Tag 与 `TAGS.md`、存量四道防越界、API 造数与 Fail-Fast 现场包） | `validate_test_suite.py`（禁工单号命名正则、文件与 `FLOWS.md` 双向对齐、合法 Tag 校核、Tester 目录白名单、禁删测/`.skip` 守门） |
| **Investigator（只读根因调查）** | `readonly-root-cause-investigation`（从失败现场包反推代码与 `docs_anchors` 根因、区分漏实现与设计冲突 DCR、输出最小修复契约） | 全只读沙盒校验（零文件写入 diff） |

## 9. 执行层关注点覆盖地图（S6–S11）

S6–S11 仅作覆盖审计标签，已完整对齐两层黑盒执行模型：

| 标签 | 关注点 | 主责载体 | 完成证据 |
| --- | --- | --- | --- |
| **S6** | 切片实现与本地静态底线 | Builder 会话（隔离 Worktree / 单一分支） | 编译、静态检查通过且 Git diff 严守 `write_paths` |
| **S7** | 局部黑盒验收与子系统全量回归 | E2E Tester 会话（局部）+ PR/MR 平台 CI（子系统全量） | 局部 AC 100% 绑定黑盒实证通过 + 子系统全量 CI 绿灯 |
| **S8** | 根因调查（2 轮熔断按需触发） | 只读 Investigator 会话（干净上下文） | 最小修复契约（或上游设计冲突 DCR） |
| **S9** | 原地修复与定向复验 | 同一分支 Builder 修复 → Tester 重跑命中动线 | 同分支复验通过，严守 `1 Issue = 1 Branch = 1 PR` |
| **S10** | 治理门禁与高危专项审计 | 确定性测试治理门禁 + T4 按需安全/迁移回滚复核 | `validate_test_suite.py` 绿灯；T4 附专项审计与回滚演练结论 |
| **S11** | 合并与发布决定 | PR/MR 平台合并（T4 须人工发布审批）+ CI/CD Release | CI 全绿合并记录（T4 附明确人工批准记录） |
