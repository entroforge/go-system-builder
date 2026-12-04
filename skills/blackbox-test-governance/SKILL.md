---
name: blackbox-test-governance
description: Mandatory governance skill for E2E Tester sessions covering centralized black-box test layout, anti-ticket-naming, FLOWS.md indexing, 3D tag routing, brownfield anti-overreach redlines, speedup levers, and Fail-Fast Evidence Pack protocol.
category: governance
version: 1.0.0
---

# Black-Box Test Governance（黑盒测试治理与执行规范）

本 Skill 为执行层 **E2E Tester（黑盒验收角色）** 的强制必读挂载规范，与确定性门禁脚本 `tools/validate_test_suite.py` 配套生效。所有条款均为硬约束，严禁自行放宽或绕过。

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
- artifact 目录统一为 `.artifacts/<plan_key>/<r<N>/`；
- `plan_key` **只允许出现在追溯信息里**，严禁进入测试文件名（见 §3.1）。

### 0.2 Evidence Pack 的唯一权威 Schema

Evidence Pack 的**唯一权威副本**是：

```text
skills/blackbox-test-governance/references/evidence-pack-schema.json
```

- **禁止复制**该 Schema 到其它目录、其它 Skill、其它套件或临时产物中；
- **禁止**在别处另立同义字段名或“简化版”Schema；
- 校验、生成、归档都以上述路径为准；确需修改时，修改该权威副本本身，而不是新增副本。

### 0.3 仓内产物路径

| 产物 | 仓内路径 | 说明 |
| --- | --- | --- |
| Evidence Pack | `.artifacts/<plan_key>/r<N>/evidence-pack.json` | 第 N 轮直连的失败现场包，符合 §0.2 的权威 Schema |
| Test Diff Justification | `.artifacts/<plan_key>/test-diff-justification.md` | 存量测试改动归因块，格式见 §5.2，仓内落盘并原样内联进 PR 描述 |

`.artifacts/` 必须是 gitignored 目录：产物属于证据，不是交付物。开工前用 `git check-ignore -q .artifacts && echo ignored` 自检；若未被忽略，立即改用仓库外 artifact 目录，绝不让证据文件进入 PR diff。

## 1. 角色边界与硬禁止项

- **唯一可写目录**：仅允许读写仓库根目录 `tests/` 下的测试文件、夹具、`tests/FLOWS.md` 与 `tests/TAGS.md`。
- **证据产物目录**：除 `tests/` 外，Tester 只允许在 `.artifacts/<plan_key>/`（gitignored，见 §0.3）内落盘 Evidence Pack 与 `Test Diff Justification`；这是证据，不是交付物，不得进入 PR diff。
- **对业务代码严格只读**：严禁修改任何业务源码、数据库迁移脚本（`migrations/`）或锁定设计文档（`docs/`）。
- **禁止放水妥协**：在 Builder ↔ Tester 跨会话直连中，只传递事实证据与可测试性补位请求（如请求补充 `data-testid`），**严禁被说服放宽、注释或删除验收断言**。
- **发现设计矛盾立即出逃**：若核验确认失败源于 `docs_anchors` 本身存在逻辑冲突或不可实现，停止编写用例并上报工作流触发 DCR（`blocked::design`）。

## 2. 集中式物理目录与粒度标准

所有黑盒测试集中收口于 `tests/`，与业务源码物理隔离：

```text
tests/
  FLOWS.md                   # 4 列动线索引看板（flow | subsystem | covers | file）
  TAGS.md                    # 合法标签字典（@sub:* / @flow:* / @ac:*）
  fixtures/                  # 共享 API 造数工厂、storageState 登录态、Page Objects
  e2e/
    <subsystem>/             # 1 个独立闭合用户目标 = 1 份 <object>-<goal>.spec.ts
    journeys/                # 极少数跨子系统黄金主链路（如上架 → 下单 → 支付）
  api/
    <subsystem>/             # 纯后端/并发/权限/DDL 切片的真实 HTTP+DB 黑盒测试
```

- **文件粒度铁律**：单子系统内坚持 **`1 个可独立闭合的用户目标 = 1 份测试文件`**（如 `product-publish.spec.ts` 完整覆盖草稿创建、编辑、上架、冲突拒绝与下架），不按页面组件或内部函数切碎。
- **跨子系统克制原则**：`tests/e2e/journeys/` 只收口高价值核心主线，细节边界留在子系统内黑盒或 `tests/api/<subsystem>/` 中消化。
- **切片类型匹配**：
  - 含 UI 交互的垂直切片 → `tests/e2e/<subsystem>/`（Playwright 真实前后端 + DB）；
  - 纯后端、并发冲突（`409`）、权限越权（`403`）或 DDL 迁移切片 → `tests/api/<subsystem>/`（真实 HTTP + DB 与 `-race`，禁内部 Mock）。

## 3. 语义命名与 `tests/FLOWS.md` 查表追加协议

### 3.1 禁工单号命名（门禁正则一票否决）
- 文件名必须承载**永恒业务动线语义**：UI 动线采用 `<object>-<goal>.spec.ts`（kebab-case），Go API 黑盒采用 `<object>_<goal>_test.go`（snake_case）。
- **严禁**在文件名中出现 `issue-*`、`pr-*`、`bug-*`、`fix-*`、`bugfix-*`、`ticket-*`、`plan_key` 前缀（如 `CAT-01-*`）或日期前缀（如 `20261203-*`）。
- 工单与 AC 追溯统一下沉到用例内标签 `@ac:<plan_key>:<AC-ID>`。

### 3.2 查表优先与追加优先（写入前必做）
编写任何测试前，必须先通读 `tests/FLOWS.md`（格式见 `references/flows-template.md`）：
1. **命中已有动线**：若当前 Issue 属于某条既有动线的新规则、新边界态或状态分支，**强制在对应已有测试文件中追加 `test(...)` 用例**，严禁另起新文件，并按需补充 `FLOWS.md` 的 `covers` 说明；
2. **确属全新独立用户目标**：新建语义化文件，并同步在 `tests/FLOWS.md` 新增登记行（确保文件与看板 100% 双向一致，无孤儿文件、无死链、无重复 `flow` 名）。

## 4. 三维标签体系与三档选择性执行

每条黑盒用例必须在测试标题或 Playwright `tag` 元数据中声明三维标签，并在 `tests/TAGS.md`（见 `references/tags-template.md`）保持合法登记：
- **`@sub:<subsystem>`**：所属子系统（`journeys/` 跨子系统动线可同时标注多个 `@sub:`）；
- **`@flow:<flow>`**：与 `tests/FLOWS.md` 中 `flow` 列精确一致；
- **`@ac:<plan_key>:<AC-ID>`**：与当前 Issue 第 5 区块 AC 编号 1:1 映射；`<plan_key>` 必须匹配 §0.1 的 `^[A-Z0-9]+-[A-Z0-9-]+$`，且与 Issue envelope 逐字符一致。

**单 Issue 局部验收执行规则**：
- 仅运行命中当前 Issue 的局部范围：`npx playwright test --grep "@ac:<plan_key>|@flow:<flow>"`（或对应子系统 API 黑盒测试），不在单 Issue 内环跑全仓全量回归；
- 局部通过后必须运行确定性门禁：
  ```bash
  python3 tools/validate_test_suite.py --project-root . --role tester --plan-key <PLAN_KEY> --required-acs <AC-1,AC-2>
  ```

## 5. 新建覆盖标准与存量变更四道防越界红线

### 5.1 全新功能合格标准（5 条）
1. **AC 100% 1:1 覆盖**：Issue 中每条 `AC-ID` 均有对应 `@ac:<plan_key>:<AC-ID>` 实证用例；
2. **真实入口 + 持久化验证**：走真实 UI/HTTP 入口，并在写入后通过刷新页面或二次查询确认真实落库，严禁 Mock 内部 Service/Repository；
3. **正向 + 拒绝/边界双覆盖**：覆盖正向主闭环以及 `docs_anchors` 约定的关键拒绝/异常/权限边界；
4. **独立幂等**：每条用例通过 API 造数构造唯一隔离数据，连续运行两次结果完全一致，不依赖执行顺序；
5. **禁空壳断言**：严禁只断言 HTTP 200 或元素存在而不校验业务状态与持久化副作用。

### 5.2 存量变更防越界红线（4 条）
1. **共享夹具向后兼容优先**：当表结构或接口新增字段导致 `tests/fixtures/` 报错时，优先在造数工厂中补充合理默认值，使不关心新字段的存量用例零改动通过；
2. **未声明变更的存量测试为冻结不变量**：除当前 Issue 明确声明的行为变更外，任何旧测试失败一律判定为 Builder 引入的回归缺陷，直接打回修复代码；
3. **修改既有断言必须附带 `Test Diff Justification`**：凡改动已存在测试文件，必须落盘结构化归因块到仓内路径 **`.artifacts/<plan_key>/test-diff-justification.md`**，并把同一份内容原样内联进 PR 描述。归因块逐条映射 `被改旧用例 → 新 docs_anchors 条款 → 确认为规格变更`；找不到设计依据严禁修改断言：
   ```markdown
   <!-- test-diff-justification -->
   | test_file | modified_test | docs_anchor | reason_type | justification |
   | --- | --- | --- | --- | --- |
   | tests/e2e/catalog/product-publish.spec.ts | publishes draft product | docs/02-subsystems/catalog/SPEC.md#state-commands | spec_change | 新规格要求库存>0 才可上架，正向用例改为 fixture 显式造 stock=10 |
   <!-- /test-diff-justification -->
   ```
   - 仓内路径固定为 `.artifacts/<plan_key>/test-diff-justification.md`，`<plan_key>` 取 Issue envelope 的原值（§0.1），不得改名、不得放进 `tests/` 或 `docs/`；
   - 该文件必须符合 `../issue-delivery/schemas/test-diff-justification.schema.json`（`rows[]` 结构，`reason_type` 取 `spec_change` / `fixture_compat` / `testability_only`）；
   - PR 描述中的归因块必须与仓内文件**逐行一致**，二者不一致以门禁判定为不合规。
4. **物理红线禁止删测与 `.skip`**：严禁删除既有测试文件、新增 `test.skip` / `test.only` / `t.Skip` 或无归因缩减断言数（CI 门禁将以 `exit 2` 强制拦截并触发人工审批）。

### 5.3 治理门禁退出码与 `exit 2` 人工红线

`tools/validate_test_suite.py` 的六项门禁与退出码：

| # | 门禁 | 退出码 | 处置 |
| --- | --- | --- | --- |
| 1 | 禁工单号命名正则（文件名不得含 `issue-`/`pr-`/`plan_key`/日期前缀） | `exit 1` | Tester 原地改文件名并同步 `tests/FLOWS.md` |
| 2 | `tests/FLOWS.md` 双向对齐（无孤儿文件、无死链、无重复 `flow`） | `exit 1` | Tester 补登记或修正索引 |
| 3 | 三维标签合法性与 `tests/TAGS.md` 登记一致 | `exit 1` | Tester 修正标签/字典 |
| 4 | 角色写白名单（Tester 只写 `tests/`，业务代码只读） | `exit 1` | 越界写入必须回退并交还 Builder |
| 5 | **删测 / `.skip` / `.only` / 无归因断言缩水守门** | **`exit 2`** | **人工红线**：停止自动推进，转 `wait_human` |
| 6 | 单 Issue `AC-ID` 100% 覆盖核对 | `exit 1` | Tester 补齐缺失 AC 的实证用例 |

**`exit 2` 是人工红线，不是自动可修复项**：

1. `exit 2` 命中意味着“测试覆盖被削弱”——这是保绿手段而非规格演进，机器无权判定其合理性；
2. 命中 `exit 2` 后**严禁**用“补一条归因说明”“把断言改小”“加 `.skip`”等任何自动手段消音；
3. 必须停止自动推进并转人工闸口（`wait_human`），由人工裁决属于“合法规格缩减”还是“误删回归测试”；
4. 人工裁决为合法规格缩减时，补齐 `Test Diff Justification`（`reason_type = spec_change`）后重跑门禁；裁决为误删时，**恢复被删用例**并按回归缺陷打回 Builder；
5. `exit 2` 不得被重试、降级或以“本地跳过”绕过；重跑门禁只有在人工裁决落地后才允许。

## 6. 提速铁律（打破“开发快、测试慢”）

1. **API 造数 + `storageState` 复用登录态**：前置数据一律经 `tests/fixtures/` 调用 API 毫秒级创建，鉴权态按角色预缓存为 `storageState`，严禁每条 E2E 重复走登录页或逐页点选前置数据；
2. **直打常驻热环境**：单 Issue 周期内直接复用工作流已拉起的隔离热环境（通过环境变量 `API_BASE_URL` / `WEB_BASE_URL` 注入），不自行重启容器或重建数据库；
3. **自动等待，禁硬编码休眠**：使用 Playwright Web-First Assertions（如 `expect(locator).toBeVisible()`）与响应等待，严禁 `waitForTimeout`；
4. **Fail-Fast 首错即停**：局部验收遇到首个失败立即停止并打包现场，不等整套跑完。

## 7. Fail-Fast 结构化现场证据包（Evidence Pack）

当局部黑盒验收失败时，**严禁**只发一句“测试失败请修复”给 Builder。必须落盘并发送完整 **Evidence Pack**（写入 `.artifacts/<plan_key>/r<N>/evidence-pack.json`），其结构必须符合**唯一权威副本** `skills/blackbox-test-governance/references/evidence-pack-schema.json`（禁止复制、禁止另立简化版，见 §0.2），至少包含：
- `plan_key`（匹配 §0.1 正则）、`round`（1 或 2）、`ac_id`、`test_file`、`test_name`、`repro_command`；
- 明确的 `expected` 与 `actual` 对比；
- `artifacts`：`playwright_trace`、失败截图 `screenshot`、浏览器 `console_errors`、失败 `failed_http` 报文摘要以及服务端对应时间窗日志 `server_log_window`；
- 可选 `testability_request`（仅限请求补充 `data-testid` 或可观测标识，不涉及业务放宽）。

`expected` 与 `actual` 必须来自**真实运行时观测**（真实 HTTP / 真实 DB / 真实浏览器），严禁用 mock 或 fake 的返回值填充证据包：mock 观测不构成黑盒证据。

同一失败若连续 2 轮直连仍未收敛，停止继续直连，交由外层工作流触发只读 Investigator 熔断调查。
