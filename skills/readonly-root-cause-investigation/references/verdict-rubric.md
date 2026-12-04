# Verdict 判定细则与路由

本文件是 `skills/readonly-root-cause-investigation/SKILL.md` 的展开参考。它定义 `implementation_defect` / `design_defect` / `environment_blocker` / `false_positive` 四个判定的边界，以及各自的下游路由。

唯一权威 Schema：`../issue-delivery/schemas/repair-contract.schema.json`（`verdict` 枚举的权威来源，禁止复制或扩写）。

## 1. 判定决策树

```text
失败是否可稳定复现？
├─ 否 ──→ 复现失败是否由环境/时序/数据造成？
│         ├─ 是（缺依赖、服务不可达、脏数据、并发竞态）──→ environment_blocker
│         └─ 否（无法判断）──────────────────────────────→ environment_blocker（保守）
└─ 是 ──→ 观测是否违背锚点条款？
          ├─ 是 ──→ 锚点条款之间是否自洽？
          │         ├─ 否（条款冲突/缺失/与 AC 冲突）──────→ design_defect（写 DCR）
          │         └─ 是 ──→ 唯一可行修复是否需要改锁定契约？
          │                   ├─ 否 ────────────────────→ implementation_defect
          │                   └─ 是 ────────────────────→ design_defect（写 DCR）
          └─ 否（观测与规格一致但仍失败）
                    ├─ 失败源于测试前提（断言错、fixture 错、未隔离）──→ false_positive
                    └─ 失败源于实现与观测不符（代码路径未执行等）──→ implementation_defect
```

## 2. 四类判定的准入条件

### 2.1 `implementation_defect`

准入全部满足才可判此：

- 锚点条款明确、无冲突、无缺失；
- 观测与条款直接冲突；
- 修复点落在 Issue 的 `write_paths` 内，且不需要改动锁定契约、领域模型或共享契约；
- 已给出可断言的 `required_behavior` 与可执行的 `reverify_command`。

反例：条款写“冲突返回 409”，实现返回 409 但响应体没有错误码 —— 条款只规定了状态码，此时若 AC 要求错误码，要看 `docs_anchors` 里有没有那条要求；没有就是 AC 越出规格，按 `design_defect` 或 `false_positive` 处理，不要自行扩大条款。

### 2.2 `design_defect`

命中任一即可判此：

- 两条及以上锚点条款互相矛盾；
- 锚点要求的接口/字段/交互规则缺失，无法在不猜测业务语义的前提下实现；
- Issue 的 AC 与锚点规格直接冲突；
- 唯一可行修复必须修改锁定的领域模型、共享契约、公共 UI 基线或跨子系统接口。

`change_class` 判定：

| 影响面 | `change_class` | 处置 |
| --- | --- | --- |
| 单子系统内部条款澄清 | Class B | 写 DCR，设计层修订后幂等刷新锚点 |
| 公共基线 / 跨子系统契约破坏性变更 | Class C | 写 DCR，等待人工拍板后再修订 |

`design_defect` 时仍可输出 Repair Contract JSON，但必须满足：`verdict = "design_defect"`、`dcr_path` 填写 DCR 文件路径、`minimal_fix_scope.allowed_files` 为空数组（Schema 允许空数组）。

### 2.3 `environment_blocker`

- 依赖缺失、端口占用、数据库未就绪、迁移未执行、热环境已回收；
- 关键外部服务不可达；
- 数据前置缺失导致测试无法进入被测路径；
- 证据不足无法判断（同样归此类，宁可上报也不要编结论）。

处置：不产出修复契约（或产出 `verdict = "environment_blocker"` 的契约并把 `minimal_fix_scope.allowed_files` 置空），保留现场，标记 `status: environment_blocked` 交人处理。

### 2.4 `false_positive`

- 断言与锚点条款冲突（测试写错了）；
- fixture 造数未满足被测前提（数据不对导致失败）；
- 测试未隔离（并行/共享状态/端口冲突导致偶发）；
- 断言了规格未规定的行为（如具体文案、内部实现细节）。

处置：交回 Tester 修正测试前提，**必须附证据**（指出冲突的锚点条款原文）。Investigator 不得替 Tester 改断言，也不得把 `false_positive` 当作“实现没问题”的结论就此收工——若无法排除实现缺陷，退回 `implementation_defect` 候选并说明不确定点。

## 3. 判定不确定时的处理

模型常被训练成“总要给出结论”。本 Skill 反其道而行：

- 两种判定都成立时，**把两边的证据都写进报告**，由上层（调度层 / 人类）裁决；
- `root_cause` 里用“依据 A 更可能是 X；若锚点 Y 被解释为 Z，则结论应为 W”的形式表达分歧，而不是硬选一个；
- 证据不足时，`verdict` 选 `environment_blocker` 并在 `blocked_reason` 里写清缺什么证据、谁能提供。

## 4. 修复预算与终止

| 轮次 | 允许动作 |
| --- | --- |
| 第 1 轮 | 产出完整 Repair Contract（含 `allowed_files` / `required_behavior` / `do_not_touch` / `reverify_command`） |
| 第 2 轮 | 修复未收敛时再产出一份契约，必须在 `root_cause` 中说明“前一轮方向为何无效”，并把 `required_behavior` 收紧或改判 verdict |

第 2 轮后仍未收敛 ⇒ 工作流标 `blocked`，保留 Worktree 现场、Evidence Pack 与两份契约，交人裁决。此时 Investigator **不得**继续产出第 3 轮契约。

## 5. 报告与契约的一致性要求

同一份事实不能在两处说法不同：

- 报告里的 `root_cause` 与契约里的 `root_cause` 必须一致；
- 报告里的 `reproduced` 必须与 `evidence_refs` 中是否包含真实执行过的复现命令一致；
- 报告里的 `artifact_dir` 必须与契约文件的实际落盘位置一致；
- 报告里的 `zero_write_check` 必须是 §2 快照 `diff` 的真实结果。
