---
name: blackbox-test-governance
description: Mandatory governance skill for E2E Tester sessions codifying self-describing black-box test placement, 1-capability-1-file splitting rules, e2e/api pairing, authoring paradigms, pre-task discovery and maintenance workflow, anti-overreach redlines, and Fail-Fast Evidence Pack protocol.
category: governance
version: 1.1.0
---

# Black-Box Test Governance（自描述黑盒测试架构、摆放与维护规范）

本 Skill 为执行层 **E2E Tester（黑盒验收角色）** 的强制必读挂载规范，与确定性门禁脚本 `tools/validate_test_suite.py` 配套生效。

**核心架构信条：好的架构自己会说话。** 黑盒测试不依赖临时 JSON 范围索引来帮 Agent 猜边界，而是通过**严格对齐业务子系统的目录树、`1 闭合用户能力 = 1 份正反向内聚文件` 的固定粒度、`e2e/` 与 `api/` 同名成对、以及活文档式的用例结构**，让任何人或 Agent 仅凭修改边界就能 1 秒定位、3 秒读懂、秒级复验。

## 0. 标识、产物路径与唯一权威副本

### 0.1 `plan_key` 规范（全仓统一正则）

`plan_key` 是 Issue、Evidence Pack、artifact 目录与三维标签的公共主键，**全仓只允许一个正则**：

```text
^[A-Z0-9]+-[A-Z0-9-]+$
```

| 示例 | 判定 |
| --- | --- |
| `CAT-03`、`CAT-L1A-02`、`UI-01`、`SEC-AUTH-1` | 合规 |
| `cat-03`（小写）、`CAT_03`（下划线）、`CAT03`（缺连字符）、`CAT-03-x_1`（下划线） | 不合规 |

- `plan_key` 取自 Issue 尾部 `<!-- issue-envelope -->` 的 `plan_key` 字段（机器契约见 `../issue-delivery/schemas/issue-envelope.schema.json`），**Tester 不得自行拼写或改写**；
- 标签形式统一为 `@ac:<plan_key>:<AC-ID>`（如 `@ac:CAT-03:AC-1`）；
- artifact 目录统一为 `.artifacts/<plan_key>/r<N>/`；
- `plan_key` **只允许出现在用例内追溯标签与 artifact 路径中**，严禁进入测试文件名。

### 0.2 Evidence Pack 的唯一权威 Schema

Evidence Pack 的**唯一权威副本**是：

```text
skills/blackbox-test-governance/references/evidence-pack-schema.json
```

- **禁止复制**该 Schema 到其他目录、其他 Skill 或临时产物中；
- **禁止**另立同义字段名或简化版 Schema；
- 校验、生成、归档一律以该权威副本为准。

### 0.3 仓内产物路径

| 产物 | 仓内路径 | 说明 |
| --- | --- | --- |
| Evidence Pack | `.artifacts/<plan_key>/r<N>/evidence-pack.json` | 第 N 轮直连的失败现场包，符合 §0.2 权威 Schema |
| Test Diff Justification | `.artifacts/<plan_key>/test-diff-justification.md` | 存量测试断言改动归因块，格式见 §5.3，仓内落盘并原样内联进 PR 描述 |

`.artifacts/` 必须是 gitignored 目录：产物属于证据，不是交付物。开工前执行 `git check-ignore -q .artifacts && echo ignored` 自检；若未被忽略，立即改用仓库外 artifact 目录，绝不让证据文件进入 PR diff。

## 1. 角色边界与硬禁止项

- **唯一可写目录**：仅允许读写仓库根目录 `tests/` 下的测试文件、夹具、Page Objects、`tests/FLOWS.md` 与 `tests/TAGS.md`（以及 gitignored 的 `.artifacts/<plan_key>/` 证据目录）。
- **对业务代码与锁定设计严格只读**：严禁修改任何业务源码、`migrations/` 或 `docs/` 锁定设计正文。
- **禁止放水妥协**：在 Builder ↔ Tester 跨会话直连中，只传递事实证据与可测试性补位请求（如补充 `data-testid`），**严禁被说服放宽、注释或删除验收断言**。
- **发现设计矛盾立即出逃**：若核验确认失败源于 `docs_anchors` 本身逻辑冲突或不可实现，停止编写用例并上报工作流触发 DCR（`blocked::design`）。

## 2. 固定摆放路径逻辑（目录即业务地图，禁止猜测）

所有黑盒测试资产集中收口于仓库根目录 `tests/`，与业务源码物理隔离：

```text
tests/
├── fixtures/                          # 共享 API 造数工厂与 storageState 登录态（严禁放测试用例）
├── pages/<subsystem>/                 # 可选：被 ≥2 个测试文件复用的页面/表单操作封装
├── e2e/                               # 真实浏览器黑盒（模拟真实用户操作）
│   ├── <subsystem>/                   # ← 严格与业务子系统名一致（如 catalog/、order/）
│   │   ├── <object>-<capability>.spec.ts
│   │   └── ...
│   └── journeys/                      # ← 极少数跨子系统端到端黄金主链路（<journey>.spec.ts）
├── api/                               # 真实 HTTP+DB 后端黑盒（禁内部 Mock）
│   └── <subsystem>/                   # ← 与 e2e/<subsystem>/ 对称
│       └── <object>_<capability>_test.go
├── FLOWS.md                           # 轻量化能力总览看板（flow | subsystem | covers | file）
└── TAGS.md                            # 合法标签字典（@sub:* / @flow:* / @ac:*）
```

### 2.1 摆放路径确定性决策表（逐条对照，零猜测）

| 你要写的内容 | 唯一合法目录 | 唯一合法命名 | 严禁放错的位置 |
| --- | --- | --- | --- |
| 单子系统的真实 UI 交互闭环（如商品创建表单、商品上架下架） | `tests/e2e/<subsystem>/` | `<object>-<capability>.spec.ts`（kebab-case，如 `product-create.spec.ts`） | 禁建 `forms/`、`modals/`、`components/` 等技术目录；禁放进 `journeys/` |
| 单子系统的纯后端/高密度契约黑盒（并发 `-race`、乐观锁 `409`、越权 `403`、幂等重试、非法状态跃迁、DDL 兼容） | `tests/api/<subsystem>/` | `<object>_<capability>_test.go`（snake_case，如 `product_create_test.go`），**与对应 `e2e/` 文件同名成对** | 禁放进业务源码包 `internal/...` 冒充黑盒；禁在 `e2e/` 用浏览器硬测并发竞态 |
| 跨 ≥2 个子系统的端到端黄金主线（如上架 → 下单 → 支付扣库存） | `tests/e2e/journeys/` | `<journey-name>.spec.ts`（如 `publish-to-checkout.spec.ts`） | 禁把单子系统内部表单校验塞进 `journeys/` |
| API 造数工厂、预置登录态 `storageState`、测试数据清理器 | `tests/fixtures/` | `<subsystem>-fixture.ts` / `auth-state.ts` | 禁把造数逻辑复制粘贴到每个 spec 文件；禁放 `test(...)` |
| 高频复用的页面/表单操作封装（Page Object） | `tests/pages/<subsystem>/` | `<object>-<surface>.page.ts`（如 `product-form.page.ts`） | 仅在 ≥2 份 spec 复用或表单交互复杂时抽离，避免过早抽象 |

### 2.2 `e2e/` 与 `api/` 同名成对分工规则

当一个业务能力同时涉及 UI 表单交互与后端高密度规则时，**采用同名成对文件分工，不重复造轮子**：
- `tests/e2e/catalog/product-publish.spec.ts`：验证真实用户看得见、点得到的完整动线（操作上架 → 界面状态更新 → 刷新页面仍生效；库存为 0 时页面提示拒绝且状态未变）。
- `tests/api/catalog/product_publish_test.go`：验证浏览器里难稳定复现的后端不变量（双并发带过期 `version` 返回 `409`、无权限角色直调接口返回 `403`、非法状态跃迁返回 `422`、`-race` 零竞态）。

## 3. 粒度、拆分与合并硬判据

### 3.1 黄金粒度铁律：`1 个闭合用户能力 = 1 份正反向内聚文件`

每份测试文件必须严格满足以下 **3 条边界判据**：
1. **业务起止闭合**：对应一个真实角色带着明确目标进入、完成操作并产生**可观测持久化结果**（刷新页面或二次查询仍成立）的完整闭环。
2. **单一核心对象与能力边界**：聚焦单一领域对象的一个核心能力（如 `product-create`、`product-edit`、`product-publish`、`product-search`），不把同一子系统的多个不相关能力混塞进同一个文件。
3. **正反向严格内聚**：该能力下的**正向主闭环 + 反向拒绝（表单填错、权限不足、状态冲突、重复提交）+ 关键边界**必须全部写在**同一份文件**内，严禁按正/反向拆成多个碎文件。

### 3.2 什么时候合并进已有文件 vs 什么时候拆成新文件

| 判断情景 | 唯一正确动作 | 反例（严禁） |
| --- | --- | --- |
| 同一对象、同一能力新增校验规则、错误提示或边界分支（如创建表单新增“价格不能为负”校验） | **合并追加**：在既有 `<object>-<capability>.spec.ts` 内追加新的 `test(...)` | ❌ 新建 `product-create-invalid-price.spec.ts` 或 `cat-04-price.spec.ts` |
| 同一对象的不同独立用户目标（如“创建商品表单” vs “商品上下架” vs “商品列表筛选”） | **拆成独立文件**：分别放 `product-create.spec.ts`、`product-publish.spec.ts`、`product-search.spec.ts` | ❌ 全部塞进 `catalog.spec.ts` 或 `product.spec.ts` 巨无霸文件 |
| 仅改变同一表单的提交/校验规则（原有正向或反向行为随规格变化） | **原地维护**：在对应 `<object>-<capability>.spec.ts` 中调整受影响用例，并按 §5.3 附带 `Test Diff Justification` | ❌ 保留旧文件不动、另起新文件写新版逻辑 |
| 全新领域对象或全新独立闭合用户目标 | **新建文件**：按 §2.1 命名建文件，并同步登记 `tests/FLOWS.md` | ❌ 挂靠在毫不相干的旧文件末尾 |

### 3.3 禁用命名规则（门禁正则一票否决）

- **严禁**文件名包含 `issue-*`、`pr-*`、`bug-*`、`fix-*`、`bugfix-*`、`ticket-*`、`plan_key` 前缀（如 `CAT-01-*`）或日期前缀（如 `20261203-*`）。
- 工单与 AC 追溯统一下沉到用例标题或标签 `@ac:<plan_key>:<AC-ID>`。

## 4. 黑盒测试编写范式（贴近真实使用场景）

### 4.1 文件内固定骨架（活文档结构）

每份 UI 黑盒文件固定采用 **`test.describe` + 1 条完整正向主闭环 + N 条真实反向/边界场景** 骨架，让任何阅读者打开文件 3 秒即看清该能力的全部正反向规格：

```ts
import { test, expect } from '../../fixtures/catalog-fixture';

test.describe('Catalog / Product Create @sub:catalog @flow:product-create', () => {
  test('submits valid form and persists product after reload @ac:CAT-01:AC-1', async ({ page }) => {
    // 1. 进入真实入口并填报合法表单
    // 2. 点击提交并断言用户可见的成功反馈
    // 3. 刷新页面或回到列表二次确认真实落库（禁只断言 HTTP 200）
  });

  test('rejects invalid fields and does not persist @ac:CAT-01:AC-2', async ({ page }) => {
    // 1. 故意填错必填项/非法数值并提交
    // 2. 断言用户可见的字段级错误提示
    // 3. 确认错误数据未写入数据库
  });

  test('rejects duplicate SKU with conflict feedback @ac:CAT-03:AC-1', async ({ page, api }) => {
    // 1. 用真实后端 API Fixture 毫秒级造出同 SKU 前置记录（非 Mock）
    // 2. 在表单中提交相同 SKU
    // 3. 断言冲突提示可见，且原记录未被覆盖
  });
});
```

### 4.2 新建与编写 5 条硬标准

1. **AC 100% 1:1 覆盖**：Issue 第 5 区块的每条 `AC-ID` 均须有对应 `@ac:<plan_key>:<AC-ID>` 实证用例。
2. **真实入口 + 持久化验证**：走真实 UI 或真实 HTTP 入口，写入后必须通过刷新页面或二次查询确认真实落库，**严禁 Mock 内部 Service / Repository**。
3. **正向 + 反向/边界双覆盖**：任何表单或状态流转能力必须同时覆盖“合法提交正常保存”与“故意填错/冲突/越权被拒绝且无脏写入”。
4. **独立幂等**：每条 `test(...)` 用 API Fixture 构造唯一隔离数据（如带时间戳/随机后缀的 SKU），彼此零依赖，连续运行两次结果完全一致。
5. **稳定可见定位 + 禁空壳断言**：优先使用 ARIA 语义定位（`getByRole` / `getByLabel` / `getByText`）或稳定 `data-testid`，严禁依赖脆弱 CSS 类名或 XPath；严禁只断言 HTTP 200 或元素存在而不校验业务结果与落库状态。

### 4.3 三维标签与局部最小范围执行

- 每条用例必须声明并在 `tests/TAGS.md`（见 `references/tags-template.md`）保持合法登记：`@sub:<subsystem>`、`@flow:<flow>`（与 `tests/FLOWS.md` 对齐）、`@ac:<plan_key>:<AC-ID>`。
- **单 Issue 本地局部验收**：优先直接运行命中的最小能力文件（而非整仓或整个子系统）：
  ```bash
  npx playwright test tests/e2e/<subsystem>/<object>-<capability>.spec.ts
  # 或按标签组合运行
  npx playwright test --grep "@ac:<plan_key>|@flow:<flow>"
  # 对应后端黑盒
  go test -race -v ./tests/api/<subsystem>/ -run Test<Object><Capability>
  ```
- 局部通过后必须执行治理门禁：
  ```bash
  python3 tools/validate_test_suite.py --project-root . --role tester --plan-key <PLAN_KEY> --required-acs <AC-1,AC-2>
  ```

## 5. 开工前定位与持续维护范式（零 JSON 拐杖）

### 5.1 固定 4 步维护流程

拿到 Issue 并确认修改边界（所属子系统与目标业务能力，例如“修改 `catalog` 商品创建表单的提交逻辑”）后，按以下固定 4 步推进，**不额外生成 JSON scope 文件**：

1. **直入目录定位能力文件**：直接查看 `tests/e2e/<subsystem>/` 与 `tests/api/<subsystem>/`（辅以核对 `tests/FLOWS.md`），按 `<object>-<capability>` 锁定受影响的一对文件（如 `product-create.spec.ts` 与 `product_create_test.go`）。
2. **通读既有正反向用例**：打开命中的文件，逐条审阅现有正向主闭环与反向拒绝用例，判断当前 Issue 属于哪种演进：
   - **已有能力新增规则/分支** → 在原文件末尾**纯追加**新的 `test(...)`；
   - **既有规则按新规格变更** → 在原文件原地更新受影响断言，并按 §5.3 记录 `Test Diff Justification`；
   - **全新独立闭合能力** → 按 §2.1 新建语义化文件并同步登记 `tests/FLOWS.md`。
3. **先立验收标准，再跑最小黑盒集**：用更新后的该能力文件（及同名 `api/` 文件）直接验证 Builder 实现是否真正跑通全部正反向场景。
4. **收尾核对一致性**：确保 `tests/FLOWS.md`、`tests/TAGS.md` 与实际文件 100% 双向一致，无孤儿文件、无死链、无越界写入。

### 5.2 存量变更四道防越界红线

1. **共享 Fixture 向后兼容优先**：表结构或接口新增字段导致 `tests/fixtures/` 报错时，优先在造数工厂中补充合理默认值，使不关心新字段的存量用例零改动通过。
2. **未声明变更的存量用例为冻结不变量**：除当前 Issue 明确声明的行为变更外，任何旧测试失败一律判定为 Builder 引入的回归缺陷，直接打回修复代码。
3. **纯追加 vs 改旧断言严格区分**：
   - 在既有文件中**纯追加**新 `test(...)` 且旧用例块零改动，属于正常演进，自动放行；
   - **修改既有测试的断言或预期行为**，必须落盘结构化归因块到 `.artifacts/<plan_key>/test-diff-justification.md` 并原样内联进 PR 描述（见 §5.3）；找不到 `docs_anchors` 设计依据严禁改旧断言。
4. **物理红线禁止删测与 `.skip`**：严禁删除既有测试文件、新增 `test.skip` / `test.only` / `t.Skip` 或无归因缩减断言数（门禁以 `exit 2` 强制拦截并转人工裁决）。

### 5.3 `Test Diff Justification` 格式规范

```markdown
<!-- test-diff-justification -->
| test_file | modified_test | docs_anchor | reason_type | justification |
| --- | --- | --- | --- | --- |
| tests/e2e/catalog/product-publish.spec.ts | publishes draft product with default inventory | docs/02-subsystems/catalog/SPEC.md#state-commands | spec_change | 新规格要求库存>0 才可上架，正向用例改为 fixture 显式造 stock=10 |
<!-- /test-diff-justification -->
```

- 路径固定为 `.artifacts/<plan_key>/test-diff-justification.md`，必须符合 `../issue-delivery/schemas/test-diff-justification.schema.json`（`reason_type` 取 `spec_change` / `fixture_compat` / `testability_only`）；
- PR 描述中的归因块必须与仓内文件**逐行一致**。

### 5.4 治理门禁退出码与 `exit 2` 人工红线

`tools/validate_test_suite.py` 六项门禁与处置：

| # | 门禁 | 退出码 | 处置 |
| --- | --- | --- | --- |
| 1 | 禁工单号命名正则（禁 `issue-`/`pr-`/`plan_key`/日期前缀） | `exit 1` | Tester 原地改名并同步 `tests/FLOWS.md` |
| 2 | `tests/FLOWS.md` 双向对齐（无孤儿文件、无死链、无重复 `flow`） | `exit 1` | Tester 补登记或修正索引 |
| 3 | 三维标签合法性与 `tests/TAGS.md` 登记一致 | `exit 1` | Tester 修正标签/字典 |
| 4 | 角色写白名单（Tester 只写 `tests/`，业务代码与 `docs/` 只读） | `exit 1` | 越界写入必须回退并交还 Builder |
| 5 | **删测 / `.skip` / `.only` / 无归因修改或缩水旧断言守门** | **`exit 2`** | **人工红线**：停止自动推进，转 `wait_human` |
| 6 | 单 Issue `AC-ID` 100% 覆盖核对 | `exit 1` | Tester 补齐缺失 AC 的实证用例 |

**`exit 2` 是人工红线，不是自动可修复项**：命中后严禁自动补归因、缩小断言或加 `.skip` 消音；必须停止自动推进转人工裁决（合法规格缩减则补齐归因后重跑；误删则恢复旧用例并打回 Builder 修代码）。

## 6. 提速铁律（打破“开发快、测试慢”）

1. **API 造数 + `storageState` 复用登录态**：前置数据经 `tests/fixtures/` 调真实 API 毫秒级创建，鉴权态按角色预缓存为 `storageState`，严禁每条 E2E 重复走登录页或逐页点选前置数据。
2. **直打常驻热环境**：直接复用工作流已拉起的隔离热环境（`API_BASE_URL` / `WEB_BASE_URL`），不自行重启容器或重建数据库。
3. **Web-First 自动等待，禁硬编码休眠**：使用 Playwright 自动等待断言（`expect(locator).toBeVisible()`），严禁 `waitForTimeout`。
4. **Fail-Fast 首错即停**：局部验收遇到首个失败立即停止并打包现场，不等整套跑完。

## 7. Fail-Fast 内存直传失败诊断（零中间 JSON 文件）

局部黑盒验收失败时，**严禁**只发一句“测试失败请修复”给 Builder。运行期内由 Tester 直接向工作流返回内存结构化诊断对象（不再落盘中间 `evidence-pack.json`，仅 Playwright 原生生成的 `trace.zip` / 截图保留在 `.artifacts/<plan_key>/` 路径供按需读取），至少包含：
- `round`（1..8）、`ac_id`、`test_file`、`test_name`、`repro_command`（供 L1 秒级定向复测）；
- 来自**真实运行时观测**的 `expected` 与 `actual` 对比（严禁用 mock/fake 返回值填充）；
- `raw_error_tail`（真实命令最后 40~60 行报错原文，防转述丢信息）与可选 `artifact_paths`（`trace.zip` / 截图路径）；
- 可选 `testability_request`（仅限补充 `data-testid` 或可观测标识，不涉及放宽业务断言）。

**轮内澄清与双轨防合谋铁律**：
- 允许在同一轮内响应 Builder 最多 2 次短澄清（补充复现细节、修复造数夹具 `fixture_compat` 或定位器 `testability_only`）；
- **严禁在直连轮听信 Builder 放宽任何业务预期断言**；仅当全新只读 Investigator 对照 `docs_anchors` 独立裁决 `verdict = "test_defect"` 时，才允许修正业务断言。
- 黑盒验收共享 **8 轮**总收敛预算；同指纹连挂 2 次、连续 3 轮无进展或出现 A→B→A 震荡时，交由外层工作流拉起全新只读 Investigator 深潜查根因。
