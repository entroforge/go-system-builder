# Issue 契约速查（5 区块 + issue-envelope）

本文件是 `skills/slice-implementation/SKILL.md` 的展开参考，只解释“怎么读 Issue”，不重复实现纪律。

## 1. 5 个可见区块

| 区块 | 标题 | Builder 从中取什么 | 取不到时 |
| --- | --- | --- | --- |
| 1 | 任务目标与切片边界 | 子系统与里程碑、一句话目标、Out of Scope | 目标含糊 → 不猜，回调度层澄清 |
| 2 | 权威设计锚点 | `docs_anchors` 列表（文件 + 标题锚点） | 锚点缺失/不存在 → Phase 0 阻塞 |
| 3 | 代码边界 | 允许写入路径（与 envelope 的 `write_paths` 交叉核对） | 与 envelope 冲突 → 以 envelope 为准并上报 |
| 4 | 依赖与关联 | `depends_on` 前置是否已关闭、`related_to` 参考 | 前置未合入 → 不要开工 |
| 5 | 可机验验收标准 | 每条 AC 的 `AC-ID`、`verify_type`、绑定 `command` | AC 无命令 → 不可自证，上报 |

区块 5 是唯一的“完成定义”：AC 全部实证通过才算实现完成，不是“代码写完了”。

## 2. 隐藏 `<!-- issue-envelope -->` 载荷

Issue 尾部形如：

```markdown
<!-- issue-envelope
{
  "plan_key": "CAT-L1A-02",
  "plan_version": "1.0.0",
  "subsystem_id": "catalog",
  "slice_type": "vertical_slice",
  "difficulty_tier": "T3",
  "estimated_scope": "M",
  "risk_tags": ["concurrency", "state_machine"],
  "required_blocks": ["worktree_build", "strong_check", "independent_review", "readonly_investigate", "pr_ci_gate"],
  "human_gates": [],
  "write_paths": ["internal/catalog/command/", "internal/catalog/api/"]
}
-->
```

字段对 Builder 的实际影响：

| 字段 | Builder 用途 |
| --- | --- |
| `plan_key` | 分支名 `feat/<plan_key>-<slug>`、标签 `@ac:<plan_key>:<AC-ID>`、artifact 目录 `.artifacts/<plan_key>/` |
| `subsystem_id` | 判断是否触及跨子系统共享面（`cross_subsystem` 风险标签时尤其注意） |
| `slice_type` | `steel_thread` / `vertical_slice` 要求端到端闭合；`contract_stub` 只落接口契约；`verification` 只补验证资产 |
| `difficulty_tier` | 决定本会话该做多重验证（T1 静态底线 / T3 强检查 + 独立审查 / T4 追加安全与迁移审计） |
| `risk_tags` | `data_migration` → 读迁移规范；`security_auth` / `payment_money` → 追加安全自查；`concurrency` → 必须有 `-race` 验证 |
| `required_blocks` | 调度层已决定的执行积木；Builder 不得自行删减 |
| `human_gates` | 命中人工闸口时停止等待，不要自行放行 |
| `write_paths` | 唯一写白名单（前缀授权） |

机器可读契约见 `../issue-delivery/schemas/issue-envelope.schema.json`。

## 3. `plan_key` 命名（与全仓统一）

`plan_key` 必须匹配 `^[A-Z0-9]+-[A-Z0-9-]+$`：大写字母数字开头的一段（通常是子系统前缀，如 `CAT`），连字符分隔，后段可含大写字母、数字与连字符。

- 合规：`CAT-L1A-02`、`UI-01`、`SEC-AUTH-1`
- 不合规：`cat-l1a-02`（小写）、`CAT_02`（下划线）、`CAT02`（缺连字符）

`plan_key` 只出现在工单追溯、artifact 目录与标签里，**严禁进入测试文件名**（测试文件名必须承载永恒业务语义，详见 `skills/blackbox-test-governance/SKILL.md`）。

## 4. `docs_anchors` 的读法

锚点是“文件路径 + Markdown 标题锚点”，例如：

```text
docs/02-subsystems/catalog/SPEC.md#state-commands
docs/01-foundation/shared-contracts/error-codes.md#conflict-409
```

读法三条：

1. **标题锚点是条款边界**：只读该标题下的条款，不要把整篇文档当成可自由发挥的说明书；
2. **锚点之间可能冲突**：条款冲突时不要挑一个“看起来合理”的执行，按 DCR 处理；
3. **锚点不存在即阻塞**：不要用文件名相近的其它文档顶替。

## 5. 区块 5 的 `verify_type` 与命令

| `verify_type` | 期望命令形态 | Builder 动作 |
| --- | --- | --- |
| `unit` | `go test -run ...` | 必须真实执行并贴退出码 |
| `contract` | HTTP/DB 契约测试、`-race` | 必须真实执行；并发相关切片不得省略 `-race` |
| `e2e` | Playwright / 浏览器级命令 | Builder 只保证接口与可观测标识就绪，不自己写用例 |
| `ci_fitness` | 架构适应度 / 静态检查 | 属于 CI 断言，Builder 不得为“让检查通过”而绕过架构约束 |

`verify_type == "e2e"` 却只写普通 `go test`，属于载荷缺陷，应上报而不是照做。
