# 03-Issue 标准载荷与执行层动态拼装规范

## 一、 核心理念：Issue 是“自带执行处方的工单”

当 S6–S11 迁移到平台无关的 Issue + CI/CD 驱动后，**Issue 不再只是给人看的一段需求描述，而是执行层调度 Agent 领取任务时的第一手“执行处方（Execution Brief）”**。

如果不同难度的 Issue 都硬套同一条重型 S6–S11 流水线，小改动会被流程压垮；如果完全放任执行 Agent 自由发挥，高风险任务又会跳过独立审查、E2E 或回滚演练。因此，本规范确立两项机制：
1. **标准化 Issue 载荷**：每条 Issue 同时包含**精简的人类可读正文**与**机器可读的执行元数据块（`execution_profile`）**；
2. **执行层动态拼装 Workflow**：将执行期能力拆为一组标准积木，由执行层调度 Agent 读取 Issue 的难度等级（T1–T4）与风险标签后，**在守住最低门禁底线的前提下现场拼装工作流**。

---

## 二、 Issue 标准载荷结构（面向编码者极简正文 + 隐藏调度信封）

一条合格的 Issue 正文面向人类与 S6 编码 Agent 保持极简，仅包含 **5 个可见区块 + 1 个隐藏的机器可读元数据尾块（`<!-- issue-envelope -->`）**，严禁大段复制 `docs/` 设计原文，也不在可见正文中堆砌调度层元数据（`difficulty_tier`、`required_blocks`、`human_gates`、`slice_type`、`risk_tags` 统一收口到隐藏信封中）：

```markdown
## 1. 任务目标与切片边界
- **子系统与里程碑**：`catalog` / `M1-L1a`
- **一句话目标**：实现商品上架、下架两条独立命令接口，校验前置状态与 `version` 乐观锁，冲突返回 `409 Conflict`。
- **明确不做（Out of Scope）**：不实现批量上下架、不涉及价格审批流。

## 2. 权威设计锚点（单一事实源，禁止猜测）
- `docs/02-subsystems/catalog/SPEC.md#state-commands`
- `docs/02-subsystems/catalog/01B-flow.json`
- `docs/01-foundation/shared-contracts/error-codes.md#conflict-409`

## 3. 代码边界（`write_paths` 与禁止区）
- **允许写入**：`internal/catalog/command/`、`internal/catalog/api/`
- **禁止修改**：`docs/` 锁定设计正文与其他子系统目录

## 4. 依赖与关联
- **前置阻塞（`depends_on`）**：`#12`（`CAT-L1A-01`，须先合并）
- **关联参考（`related_to`）**：`#14`（`CAT-L1A-03`）

## 5. 可机验验收标准与绑定验证命令
- [ ] `[unit]` AC-1：非草稿/已下架状态调用上架返回明确业务错误码
  - 验证命令：`go test -run TestPublishInvalidState ./internal/catalog/command/...`
- [ ] `[contract]` AC-2：并发更新携带过期 `version` 时返回 HTTP 409 Conflict 且不修改数据
  - 验证命令：`go test -race -run TestPublishVersionConflict ./internal/catalog/api/...`
- [ ] `[ci_fitness]` AC-3：静态依赖检查无循环引用，不直接读写其他子系统表
  - 验证命令：`go test ./internal/archfitness/...`

<!-- issue-envelope
{
  "plan_key": "CAT-L1A-02",
  "plan_version": "1.0.0",
  "subsystem_id": "catalog",
  "slice_type": "vertical_slice",
  "difficulty_tier": "T3",
  "estimated_scope": "M",
  "risk_tags": ["concurrency", "state_machine"],
  "required_blocks": [
    "worktree_build",
    "strong_check",
    "independent_review",
    "readonly_investigate",
    "pr_ci_gate"
  ],
  "human_gates": [],
  "write_paths": ["internal/catalog/command/", "internal/catalog/api/"]
}
-->
```

### 各区块的消费者分工

| 区块 | 主要消费者 | 作用 |
| --- | --- | --- |
| **1–2 区块** | 人类审阅者 + 实现 Builder | 快速对齐目标、非目标与权威 `docs/` 原文入口 |
| **3–4 区块** | 实现 Builder + 并发协调 | 判定前置是否已关、限制 Worktree 写边界防并发冲突 |
| **5 区块** | Builder + Reviewer + CI | 每条 AC 1:1 绑定可执行验证命令，杜绝口头自证与脱钩 |
| **隐藏 `issue-envelope`** | **执行层调度 Agent** + 幂等提单器 | 驱动动态拼装 Workflow、锁死最低验证底线、提供 `plan_key` 幂等键 |

---

## 三、 Issue 难度/风险四级标尺（T1–T4）

难度等级不由作者凭感觉乱标，而是由 **规模、涉及层数与风险标签（`risk_tags`）** 共同决定。`risk_tags` 包括：`security_auth`、`payment_money`、`data_migration`、`concurrency`、`state_machine`、`cross_subsystem`、`ui_e2e`、`breaking_api`。

| 档位 | 定义与判定条件 | 典型 Issue 示例 |
| --- | --- | --- |
| **T1：微调/低风险确定性任务** | `estimated_scope = S`、单层改动、**零 `risk_tags`**、不改变外部契约或核心逻辑 | 文案/提示语调整、配置补充、简单样式微调、独立文档/脚本小改 |
| **T2：标准单模块切片** | `S` 或 `M`、单子系统内部常规功能、无高危 `risk_tags`（最多含常规 `ui_e2e` 或简单 CRUD） | 只读查询列表 API、常规表单/列表前端页、`contract_stub` 契约桩 |
| **T3：高复杂度/跨边界核心切片** | 满足任一：`slice_type = steel_thread`、含 `concurrency` / `state_machine` / `cross_subsystem`、或端到端联调验收 | 曳光弹主线、乐观锁 409 命令、前后端联调 + E2E、复杂业务规则切片 |
| **T4：高风险基线/生产敏感变更** | 满足任一：含 `security_auth` / `payment_money` / `data_migration` / `breaking_api` | 认证鉴权中间件、资金/账务核心逻辑、生产 DDL 迁移与回滚、破坏性 API 升级 |

---

## 四、 执行层模块化积木库（Execution Building Blocks）

将原本臃肿的单体 S6–S11 拆解为 **10 块职责单一、可自由拼装的执行积木**，每块积木都有清晰的输入、输出与独立性边界：

| 积木 ID | 职责 | 执行载体 | 退出证据 |
| --- | --- | --- | --- |
| `worktree_build` | 在隔离分支/Worktree 中按 `docs_anchors` 实现代码与自测 | Builder Agent | 本地编译通过、干净 Git diff（不越界 `write_paths`） |
| `fast_check` | 运行本模块快速单测、Lint 与类型检查 | `world.run` | 退出码为 0 的真实命令输出 |
| `strong_check` | 运行全量相关测试（含 `-race`/集成/契约/适应度检查） | `world.run` | 退出码为 0 的强检查报告 |
| `independent_review` | 独立只读 Reviewer（QA / Delivery）审查规格符合性与代码质量 | 独立 Reviewer（未参与编码） | 干净审查结论或结构化 Finding |
| `e2e_browser_verify` | 启动真实环境执行浏览器 E2E、接口流与控制台/A11y 检查 | 独立 E2E Tester + Playwright | 真实运行日志、断言结果与截图证据 |
| `readonly_investigate` | 遇到复杂缺陷或重复失败时，只读排查根因并输出修复契约 | 独立 Investigator（只读） | 因果分析与最小修复方案（不直接改业务代码） |
| `confirmer_triage` | 对阻塞级 Finding 在新上下文独立复现去噪 | 独立 Confirmer | `verified` / `unconfirmed` 证据 |
| `security_migration_audit` | 专项审计鉴权越权、敏感数据、DDL 正向/回滚演练与运维风险 | 独立 Security/Release Auditor | 专项审计与回滚演练结论 |
| `pr_ci_gate` | 提交 PR/MR、挂载执行轨迹摘要、等待平台 CI 全绿 | 执行 Agent（`gh`/`glab`/Skill）+ CI | PR/MR 链接 + CI 全绿状态 |
| `human_release_gate` | 高风险或明确要求人工审批的合并/发布闸口 | 原生 `Escalation` / 平台 PR Approval | 明确人工批准记录 |

---

## 五、 执行层调度 Agent 现场拼装协议（Dynamic Assembly）

当执行层的调度 Agent（Dispatcher / Orchestrator）从目标平台领取一条已就绪的 Issue 后，不再执行写死的统一脚本，而是按以下四步**现场拼装工作流**：

### 1. 读取处方与默认拼装矩阵

调度 Agent 解析 Issue 尾部的 `issue-envelope`，按 `difficulty_tier` 选取默认积木组合，并与 `required_blocks` 取**并集**：

| 档位 | 默认现场拼装拓扑 | 典型耗时与成本控制 |
| --- | --- | --- |
| **T1** | `worktree_build` → `fast_check` → `pr_ci_gate` | 极速单 Agent 通道，免多轮审查与 E2E |
| **T2** | `worktree_build` → `fast_check` → `independent_review` → (修复 ≤2 轮) → `pr_ci_gate` | 1 名独立 Reviewer 把关，兼顾速度与质量 |
| **T3** | `worktree_build` → `strong_check` → `independent_review` ∥ `e2e_browser_verify` → `confirmer_triage` → `readonly_investigate`（有缺陷时）→ 修复与复验 → `pr_ci_gate` | 多视角独立验证 + 根因调查闭环 |
| **T4** | T3 全部积木 + `security_migration_audit` + `human_release_gate` | 完整高安全审计与人工发布硬闸口 |

### 2. 在 ZCode 中的两种现场拼装形态

- **形态 A：固定外壳 + `hole()` 动态填充（推荐）**：外层保留一个极薄的 ZCode 安全壳（负责读 Issue、校验 `required_blocks` 底线、最后检查 `pr_ci_gate`），中间的动态执行拓扑由调度 Agent 根据 `issue-envelope` 现场填充 `hole()` 执行，既享受 ZCode `journal` 重放与缓存，又保持完全的动态灵活性。
- **形态 B：主会话调度 Agent 动态派发子 Agent**：调度 Agent 直接按拼装出的积木序列，依次加载对应 `.zcode/agents/<role>.md` 派发子 Agent 与运行 `world.run`，并在每步结束后汇报进度。

### 3. 三条不可违背的拼装铁律

1. **只能向上加码，严禁向下减配**：调度 Agent 可以根据现场代码复杂度追加积木（例如 T2 任务主动挂载 `e2e_browser_verify`），但**绝不允许删除** `issue-envelope.required_blocks` 或 `human_gates` 中声明的任何必选积木。
2. **运行时自动升级（Dynamic Escalation of Tier）**：如果原本标为 T1/T2 的 Issue 在执行中出现以下任一信号，调度 Agent 必须**现场动态升级为 T3**：
   - 同一验证命令连续 **2 轮** 修复失败 → 强制挂载 `readonly_investigate`（禁止盲目试错改代码）；
   - 实际修改文件被迫超出声明的 `write_paths` 或触及共享核心模块 → 强制挂载 `independent_review` 并在 PR 中高亮越界原因；
   - 发现设计文档本身矛盾或不可实现 → 立即停止编码，写入 `DCR` 并在 Issue 上标记 `blocked::design`。
3. **拼装轨迹写入 PR/MR 留痕**：提交 PR/MR 时，正文必须自动附上本次实际执行的积木链（例如 `Assembled Workflow (T3): worktree_build → strong_check → independent_review + e2e_browser_verify → pr_ci_gate`）、各项验证命令结果与人工审批记录，便于事后审计与评测。

---

## 六、 对 `agentic-delivery-planner` 门禁（Gate 1）的补充约束

确定性校验与派生脚本 `validate_delivery_plan.py`（Gate 1）强制执行以下硬拦截：
- **执行处方自动派生（只允许向上提级）**：`difficulty_tier`、`required_blocks` 与 `human_gates` 由脚本根据 `slice_type` / `estimated_scope` / `risk_tags` 确定性派生并写回；`tier_override` 禁止低于规则推导的最低档位（T4 风险标签强制 `T4` + `security_migration_audit` + `human_release_gate`；`steel_thread` / `concurrency` / `state_machine` / `cross_subsystem` 最低 `T3`；`ui_e2e` 必含 `e2e_browser_verify`）。
- **声明值必须在 Schema 枚举内**：手填的 `difficulty_tier` 不是 `T1`–`T4`，或 `required_blocks` 出现拼错的积木名（如 `fast-check`），**一律直接拦截**——该校验基于 `schemas/issues-plan.schema.json` 的枚举常量，**不带 `--enrich` 也照样生效**（`--gate all` 同样拦截）。
- **AC 与验证命令 1:1 强绑定**：每条 `acceptance_criteria` 必须自带非空 `command`；声明 `verify_type == "e2e"` 时禁止使用不含 `e2e` 标识的普通 `go test` 冒充端到端验证。
- **反伪装曳光弹与防隐性臃肿拦截**：
  - `slice_type == "steel_thread"` 若 `write_paths` 仅触及数据库迁移顶层目录（`migrations` / `db` / `sql` / `schema`），直接拦截（禁止纯建表伪装曳光弹）；
  - `estimated_scope` 为 `S` / `M` 且未填写 `split_waiver_reason` 时，若 `acceptance_criteria` 超过 5 条或 `write_paths` 横跨 ≥ 3 个顶层目录，直接拦截并要求按 SPIDR 拆分。
