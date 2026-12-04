# 修复轮纪律与 DCR 判定表

本文件是 `skills/slice-implementation/SKILL.md` 的展开参考。它回答两个问题：**这一轮我能改什么**，以及**什么时候必须停手写 DCR**。

## 1. 修复轮的两类输入

### 1.1 Evidence Pack（Tester 跨会话直连，第 1–2 轮）

Tester 发来的 Evidence Pack 包含 `plan_key`、`round`、`ac_id`、`test_file`、`test_name`、`repro_command`、`expected` / `actual`、`artifacts`（trace / 截图 / console errors / failed http / 服务端时间窗日志）以及可选 `testability_request`。

Builder 的动作：

1. **先复现**：执行 `repro_command`，确认看到与 `actual` 一致的现象。复现不了就如实回报，不要凭 `expected`/`actual` 文字直接改代码。
2. **定位到违背的 AC**：只处理 `ac_id` 对应的那条 AC 所覆盖的实现路径。
3. **区分两类信息**：
   - `expected` 与锚点条款一致 → 这是实现缺陷，按 §2 修；
   - `expected` 与锚点条款冲突 → 规格问题，走 DCR（§3）。
4. **可测试性请求单独处理**：只补可观测标识（§4），不得借机放宽断言。

### 1.2 Repair Contract（Investigator 熔断产出）

Repair Contract 符合 `../issue-delivery/schemas/repair-contract.schema.json`，关键字段：

| 字段 | Builder 的读法 |
| --- | --- |
| `verdict` | `implementation_defect` 才能按契约修；`design_defect` 走 DCR；`environment_blocker` 报环境问题；`false_positive` 说明测试侧问题，交回 Tester |
| `minimal_fix_scope.allowed_files` | **允许改动的完整清单**，之外的文件一律不动 |
| `minimal_fix_scope.required_behavior` | 修复必须达到的可观察行为（验收口径） |
| `minimal_fix_scope.do_not_touch` | 硬禁区，触碰即视为违约 |
| `reverify_command` | 修复后必须执行的复验命令 |

Builder 对 Repair Contract 的义务：**按契约修，不要顺手重构**。契约没提的“明显问题”另开 Issue，不要塞进本 PR。

## 2. 什么算“原地最小修复”

| 允许 | 禁止 |
| --- | --- |
| 改动落在 `allowed_files` 内 | 改动落在 `allowed_files` 之外 |
| 直接命中失败根因的最小逻辑改动 | 借机重命名、移动、抽象、重排无关代码 |
| 补齐可观测标识 | 放宽 / 删除 / 跳过验收断言 |
| 为修 bug 补一个可复现的回归用例（若 Issue 明确要求且 `write_paths` 允许） | 在 `tests/` 下新建或修改文件（Builder 无权写 `tests/`） |

判定标准一句话：**修复后的 diff 应该让 Reviewer 一眼看出“这里原来错了，现在对了”**。若 diff 里出现与失败无关的格式化、大段搬运、命名调整，说明超出最小修复。

## 3. DCR 触发判定表

| 现象 | 判定 | 动作 |
| --- | --- | --- |
| 锚点条款之间逻辑冲突 | 设计缺陷 | 写 DCR，标 `blocked::design` |
| 锚点条款与 `shared-contracts` 矛盾 | 设计缺陷 | 写 DCR，`target` 指向对应基线 |
| 缺失接口/字段/交互规则，无法不猜测业务语义 | 设计缺陷 | 写 DCR，列明缺失点 |
| Issue 的 AC 与锚点规格冲突 | 设计缺陷 | 写 DCR，列明冲突的两处原文 |
| 唯一可行修复必须改锁定模型/共享契约/公共 UI 基线 | 设计缺陷（Class C） | 写 DCR，`change_class = Class C`，等待人工拍板 |
| 锚点文件或标题锚点不存在 | 设计缺陷（载荷缺陷） | 写 DCR / 报 `blocked`，不要顶替其它文档 |
| 实现缺公共复用 UI 组件 | 非 DCR | `return_to_ui_iterate`，回流 UI 套件 |
| 需要写 `write_paths` 之外的业务文件 | 范围问题 | 上报越界原因，由调度层决定是否重规划 Issue |
| 验证命令在环境里跑不通（缺依赖/缺服务） | 环境问题 | 报 `environment_blocker`，不要伪造通过 |
| 代码与锚点一致但测试断言与之冲突 | 测试侧问题 | 交回 Tester（`false_positive` 路径），不得改 `tests/` |

## 4. 可测试性补位白名单

允许（只解决“看不见”）：

- 补 `data-testid`、`aria-label`、`role`、稳定 `id` 等可观测标识；
- 把已存在的隐式默认值显式化，使分支可稳定触发；
- 让错误响应带上稳定错误码，便于断言（若锚点本就要求错误码，只是没落到响应体）；
- 输出结构化日志字段，便于服务端时间窗对齐。

禁止（改变“做什么”）：

- 新增“测试模式”分支、开关、后门；
- 放宽权限校验、跳过状态机前置条件；
- 把错误码改成更“通用”的成功；
- 调整锚点规定的业务规则、默认值、阈值。

## 5. DCR 落盘格式

路径：`<target-asset-dir>/dcr/DCR-<plan_key>-<seq>.md`（由目标资产目录承载，纳入版本控制）。

```markdown
# DCR-CAT-03-01

- dcr_id: DCR-CAT-03-01
- source_plan_key: CAT-03
- target: subsystem:catalog
- change_class: Class B
- conflicting_anchors:
  - docs/02-subsystems/catalog/SPEC.md#state-commands
  - docs/01-foundation/shared-contracts/error-codes.md#conflict-409

## 事实证据
- 复现命令：<repro command>
- 实际现象：<expected vs actual，来自真实运行>
- 代码位置：<file:line>

## 期望澄清方向
- <只描述希望设计层澄清/修订的点，不替设计层定稿>
```

写 DCR 后：停止实现 → 标 `blocked::design` → 保留 Worktree 与已有提交 → 上报，等待设计层修订并幂等刷新 Issue 锚点后再重入。

## 6. 停止条件汇总

达到下列任一条件，停止自动循环并如实上报：

- 同一失败直连满 2 轮（由外层熔断接管）；
- 按 Repair Contract 修满 2 轮仍不收敛（标 `blocked`，保留现场与证据）；
- 命中人工闸口（`human_gates` 非空、Class C 变更、T4 合并审批）；
- 需要变更需求或设计规格（走 DCR）；
- 基础运行环境不可用。
