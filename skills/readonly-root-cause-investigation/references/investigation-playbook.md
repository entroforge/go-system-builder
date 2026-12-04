# 只读根因调查操作手册

本文件是 `skills/readonly-root-cause-investigation/SKILL.md` 的展开参考。它给出从“拿到 Evidence Pack”到“写出 Repair Contract”的可重复步骤。

## 0. 开工序列（严格按序）

| 步 | 动作 | 产出 |
| --- | --- | --- |
| 1 | 判定 artifact 目录（`git check-ignore -q .artifacts`） | `ARTIFACT_DIR` 变量 |
| 2 | 快照 tracked 状态（§2 of SKILL.md） | `git-status-before.txt` / `git-diff-before.txt` |
| 3 | 读 Evidence Pack，确认 `plan_key` / `round` / `ac_id` / `repro_command` | 事实基线 |
| 4 | 执行 `repro_command`，记录真实输出 | 复现结论 |
| 5 | 读 `docs_anchors` 原文，逐条摘出与本 AC 相关的条款 | 规格基线 |
| 6 | 读代码 diff + 相关实现 | 实现基线 |
| 7 | 三角比对，定位根因机制 | `root_cause` |
| 8 | 判定 verdict | `verdict` |
| 9 | 写 Repair Contract（或 DCR）到 artifact 目录 | JSON |
| 10 | 再次快照并 `diff` 验证零写入 | `ZERO-WRITE VERIFIED` |
| 11 | 输出报告 | 见 SKILL.md §8 |

## 1. 复现纪律

- **必须真实执行** `repro_command`。没跑过就写 `reproduced: no`，并把结论降级为“基于静态证据的推断”。
- 复现时保持环境与 Evidence Pack 一致：同一个热环境、同一份数据、同一套环境变量。
- 复现结果与 Evidence Pack 的 `actual` **不一致**时（例如现在不失败了），这本身就是重要事实：
  - 说明存在 Flake 或环境漂移 → 倾向 `environment_blocker`；
  - 说明前一轮修复实际生效但未复验 → 在报告里写明，并把 `reverify_command` 收紧为包含原 `repro_command` 的完整命令。

## 2. 三角比对的三个问题

### 2.1 规格说了什么（spec ↔ observation）

逐条把锚点条款翻译成可观察断言：

| 锚点条款 | 可观察断言 | Evidence Pack 观测 | 判定 |
| --- | --- | --- | --- |
| `SPEC.md#state-commands`：库存为 0 时禁止上架 | 上架请求返回 422 且状态不变 | 返回 200，状态变为 PUBLISHED | 违背 ⇒ 实现缺陷 |

### 2.2 规格之间是否自洽（spec ↔ spec）

逐条检查锚点之间、锚点与 `shared-contracts` 之间是否冲突：

- 同一状态在不同文档里前置条件不同；
- 错误码表与流程图对同一场景给出不同结论；
- AC 期望的行为与锚点条款相反。

出现冲突 ⇒ `design_defect`，写 DCR，**不要**挑一个“看起来更合理”的执行然后把它写成实现缺陷。

### 2.3 观测为什么与实现对不上（observation ↔ code）

这是最容易被跳过、也最容易抓出真根因的一步。常见机制：

| 现象 | 可能的机制 | 定位方法 |
| --- | --- | --- |
| 代码明明校验了却没生效 | 校验在事务之外 / 在错误的事务层；或写入后又被覆盖 | 追事务边界与提交顺序 |
| 断言不成立但日志显示成功 | 中间件短路、错误被吞、错误码映射缺失 | 追响应构造链路 |
| 偶发失败 | 并发竞态、时钟依赖、共享夹具污染 | `-race`、重复执行、隔离复现 |
| 只有并发时失败 | 乐观锁版本未参与更新条件；或隔离级别不足 | 看 WHERE 条件与事务隔离级别 |
| 数据没落库 | 回滚、软删除过滤、读写分离延迟、连接未提交 | 看事务提交与查询路由 |
| 迁移后行为异常 | 迁移与代码顺序违反 Expand-and-Contract；或回填未幂等 | 看迁移文件时间戳与阶段 |

## 3. 前两轮失败的模式判读

| 模式 | 含义 | 处置 |
| --- | --- | --- |
| 两轮改了不同位置，都没命中 | 根因判错 | 重新做三角比对，契约指向真实路径 |
| 两轮改了同一位置，仍然失败 | 该路径不是根因，或修复方向反了 | 契约里明确写出“前一轮方向错误在哪里” |
| 两轮反复加条件/加分支 | 症状压制而非根因消除 | 契约要求回到规格条款重写，而非继续叠加判断 |
| 两轮无新证据 | 调查预算耗尽 | `investigation_round = 2`，在 `root_cause` 里说明并建议 `blocked` |

## 4. `allowed_files` 怎么定

- 只列**必须改**的文件，通常 1–3 个；不要列目录通配；
- 允许包含修复必需的**同包内**辅助文件（如新增一个错误码定义文件），但要逐个列出；
- **不得包含**：`tests/` 任何路径、`docs/` 任何路径、与根因无关的模块；
- 若根因必然落在 `write_paths` 之外（例如共享契约错误），不要把文件硬塞进 `allowed_files`，而应改判 `design_defect` 并写 DCR。

## 5. `reverify_command` 怎么定

- 必须**可执行**且覆盖原失败点；
- 优先使用 Issue 区块 5 中该 AC 绑定的命令；
- 并发类根因用带 `-race` 的命令；
- UI 类根因用带 `@flow:` / `@ac:` 标签过滤的局部命令，而不是全量回归；
- 不得写成“跑一遍全仓测试”这种无法定位成败的模糊命令。

## 6. DCR 落盘（`verdict == "design_defect"` 时）

路径：`<target-asset-dir>/dcr/DCR-<plan_key>-<seq>.md`，字段见 `skills/slice-implementation/references/repair-and-dcr.md` §5。

注意：DCR 是**唯一**允许 Investigator 写入仓库受版本控制路径的例外产物，因为它属于设计层的回流通道，不是对设计正文的修改。若目标资产目录不在本仓库内，则改为在 artifact 目录内生成同结构草稿并在报告中标注“待人工落盘到目标资产目录”。

## 7. 常见错误写法对照

| 错误写法 | 问题 | 正确写法 |
| --- | --- | --- |
| `allowed_files: ["internal/catalog/"]` | 目录通配，等于放开整个子系统 | `["internal/catalog/command/publish.go"]` |
| `required_behavior: "修复上架逻辑"` | 不可断言 | `"stock <= 0 时返回 domain.ErrStockZero（HTTP 422）且不写库"` |
| `root_cause: "上架接口有问题"` | 现象复述 | `"publish.go:88 在状态迁移后写库，库存校验分支在 :91 之后才执行"` |
| `reverify_command: "go test ./..."` | 无法定位成败 | `"go test -run TestPublishInvalidState ./internal/catalog/command/..."` |
| `evidence_refs: ["已复现失败"]` | 非定位信息 | `["internal/catalog/command/publish.go:74-92", ".artifacts/CAT-03/r1/evidence-pack.json"]` |
| 直接把补丁 diff 贴进契约 | 越界变成实现者 | 只写行为与文件清单 |
