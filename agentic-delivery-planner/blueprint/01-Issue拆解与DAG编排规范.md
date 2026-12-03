# 01-Issue 拆解与 DAG 编排规范

## 一、 核心理念：Issue 是“单会话可闭环的垂直切片”，不是设计副本

1. **设计真相留在 `docs/`**：Issue 绝不大段复制 `SPEC.md` 正文，而是通过精确的 **`docs_anchors`**（文件路径 + Markdown 标题锚点）直达权威原文，防止设计微调后工单过期。
2. **单会话 AI 认知负载上限**：综合 [GitHub Spec Kit 原子任务分解实践](https://www.epam.com/insights/ai/blogs/inside-spec-driven-development-what-githubspec-kit-makes-possible-for-ai-engineering) 与 [AI 编码任务粒度经验](https://weblog.plexobject.com/archives/category/computing/methodologies)，Coding Agent 在单次会话中修改超过 **5–8 个核心文件或 300–500 行净变更** 时，上下文一致性会急剧退化。因此，每个进入执行态的 Issue 都必须被拆解为 **单次会话可独立实现、自测通过并提交干净 PR/MR** 的原子增量。

---

## 二、 曳光弹（Steel Thread）优先的演进波次

摒弃“先建完所有表 → 再写完所有接口 → 最后写所有页面”的**水平切片**（直到最后一天才知道各层接不上）。借鉴 [Steel Thread / Tracer Bullet 垂直切片范式](https://www.rubick.com/steel-threads/)（[AI 场景实践](https://www.aihero.dev/tracer-bullets)），波次按以下四层组织：

1. **Wave 0：最小共享底座与契约桩（`shared_infra` / `contract_stub`）**
   - 仅放多子系统强依赖的公共基础设施（如迁移框架、鉴权中间件、UI Tokens 接入）以及前后端/跨子系统**契约测试桩（OpenAPI / Mock / Schema）**，使下游前后端立刻获得并行能力。
2. **Wave 1：Steel Thread 曳光弹主线（`steel_thread`，强制）**
   - 每个子系统的 `L1-a` 必须先拆出 1 条**贯穿 DB → Service/API → UI → CI 烟雾测试的极薄端到端垂直主线**（如“创建并查看一条最小商品记录”），尽早把架构接缝、鉴权与部署流水线真实打通。
3. **Wave 2：`L1-a` 其余垂直切片与 `L1-b` 复杂规则（`vertical_slice`）**
   - 在曳光弹跑通的骨架上，并行铺开其余业务命令、查询、边界状态（409 乐观锁、补偿逻辑、批量操作）与交互页面。
4. **Wave 3：`L2 / L3` 观测、报表与自动化能力**
   - 业财对账、异步导出、风控与自动运维切片。

---

## 三、 SPIDR 五维定量拆单法（防大包干）

当某个子系统能力预计规模达到 `L / XL`（影响 > 5 个核心文件、净变更预计 > 500 行、或任务描述出现“并且同时…”多目标信号）时，**禁止直接生成大单**，必须采用 Mike Cohn 提出的 **[SPIDR 五维拆分法](https://www.mountaingoatsoftware.com/agile/five-simple-but-powerful-ways-to-split-user-stories)** 切分为 `S / M` 级原子 Issue：

| 维度 | 含义 | 拆单应用示例 |
| --- | --- | --- |
| **S — Spike（探针）** | 存在未知技术风险或外部三方协议不确定 | 先拆 1 个限时只读 `spike` Issue 验证可行性与结论，不与正式业务编码混写 |
| **P — Paths（路径）** | 同一能力包含主路径与多条异常/分支路径 | 先拆 Happy Path（正常下单/上架），再独立拆出异常补偿/409 并发冲突/退款逆向路径 |
| **I — Interfaces（接口）** | 同一数据存在多种交互形态 | 先拆基础 API 与核心列表页，再独立拆出批量导入导出、快捷筛选或移动端适配 |
| **D — Data（数据）** | 涉及多种数据形态或实体子集 | 先拆单规格商品闭环，再拆多规格 SKU 矩阵与组合套餐 |
| **R — Rules（规则）** | 包含复杂业务规则、权限或风控策略 | 先落地基础数据流与必填校验，再独立叠加 ABAC 行级权限、阶梯计价或审批流规则 |

---

## 四、 切片类型与粒度标尺

每个 Issue 必须声明 `slice_type` 与 `estimated_scope`：

| `slice_type` | 用途 | 典型规模与并行特征 |
| --- | --- | --- |
| `shared_infra` | 跨子系统共享基建（鉴权、日志、迁移底座） | 排在 Wave 0，阻塞下游业务切片 |
| `contract_stub` | OpenAPI / 事件 Schema / Mock 契约桩 | 排在 Wave 0/1 开头，完成后立即解锁前后端与跨子系统并行 |
| `steel_thread` | 贯穿 DB → API → UI → CI 的极薄端到端主线 | 每个子系统首波必有，用于尽早验证全链路接缝 |
| `vertical_slice` | 独立业务能力切片（按 SPIDR 拆细） | 常规开发主力，同波次间通过 `write_paths` 隔离并发 |
| `spike` | 限时技术探针/可行性验证（只产出结论或最小 PoC） | 不修改生产主干路径，结论用于解锁后续切片 |
| `verification` | 跨切片端到端联调、E2E 回归或架构适应度验收 | 挂在 Milestone 末尾收口 |

**规模硬红线**：
- **`S`（1–3 个核心文件 / ≤ 200 行净变更）**、**`M`（3–5 个核心文件 / ≤ 400 行净变更）**：允许直接进入 `issues-plan.json`。
- **`L / XL`（> 5 个核心文件或 > 500 行净变更）**：Gate 1 直接拦截，强制按 SPIDR 二次拆分（确需保留的极少数场景须写明 `split_waiver_reason` 并在 Phase 4 人工审批）。

---

## 五、 Agent-First DAG：依赖图、并发组与 Ready-Work Frontier

借鉴 [Beads 的 Agent-First 依赖图模型](https://peterwarnock.com/tools/beads-distributed-task-management-for-agents/) 与 [Spec Kit 并发标记](https://www.marktechpost.com/2026/05/08/meet-github-spec-kit-an-open-source-toolkit-for-spec-driven-development-with-ai-coding-agents/)，`issues-plan.json` 必须显式区分图结构与调度属性：

1. **强阻塞 vs 弱关联**：
   - `depends_on`：强前置阻塞边（未合并前下游不可开始），必须构成严格无环 DAG；
   - `related_to`：弱关联参考边（仅提示上下文关联，不阻塞并发）。
2. **`write_paths` 写路径隔离**：
   - 同一波次内无偏序依赖的 Issue，其 `write_paths` 不得存在目录前缀重叠，保障多个 Coding Agent 在独立分支 / Worktree 并行开发零冲突；
   - 禁止通配整个仓库（如 `.` 或 `*`）。
3. **确定性计算 `ready_frontier` 与关键路径（CPM）**：
   - 由脚本基于 `depends_on` 自动算出：
     - **`ready_frontier`（就绪前沿）**：当前所有前置依赖已满足、可立即被多个 Agent 并行领取的 Issue 集合；
     - **`critical_path`（关键路径）**：决定整波交付最短工期的最长依赖链，在人工拍板时重点高亮。

---

## 六、 `issues-plan.json` 标准条目与平台正文模板

### 1. 结构化条目（含机验验收特征）

```json
{
  "plan_key": "CAT-L1A-02",
  "milestone_id": "M1-L1a-core",
  "subsystem_id": "catalog",
  "change_class": "B",
  "slice_type": "vertical_slice",
  "estimated_scope": "M",
  "parallel_group": "P1-catalog-commands",
  "title": "[catalog][L1-a] 实现商品上下架专属命令与乐观锁校验",
  "labels": ["subsystem::catalog", "stage::L1-a", "slice::vertical", "layer::backend"],
  "depends_on": ["CAT-L1A-01"],
  "related_to": ["CAT-L1A-03"],
  "write_paths": ["internal/catalog/command/", "internal/catalog/api/"],
  "docs_anchors": [
    "docs/02-subsystems/catalog/SPEC.md#state-commands",
    "docs/02-subsystems/catalog/01B-flow.json"
  ],
  "summary": "实现商品上架、下架两条独立命令接口，校验前置状态与 version 乐观锁，冲突返回 409。",
  "acceptance_criteria": [
    {
      "id": "AC-1",
      "description": "非草稿/已下架状态调用上架返回明确业务错误码",
      "verify_type": "unit",
      "command": "go test -run TestPublishInvalidState ./internal/catalog/command/..."
    },
    {
      "id": "AC-2",
      "description": "并发更新携带过期 version 时返回 HTTP 409 Conflict",
      "verify_type": "contract",
      "command": "go test -race -run TestPublishVersionConflict ./internal/catalog/api/..."
    },
    {
      "id": "AC-3",
      "description": "跨包依赖检查无循环引用且不直接读写其他子系统表",
      "verify_type": "ci_fitness",
      "command": "go test ./internal/archfitness/..."
    }
  ],
  "verification_commands": [
    "go test ./internal/catalog/command/... ./internal/catalog/api/..."
  ],
  "external_issue_ref": null
}
```

> 作者**只声明事实**：`difficulty_tier`、`required_blocks`、`human_gates` 与 `computed_schedule` 由 `validate_delivery_plan.py --enrich` 确定性派生，禁止手填（Gate 1 会拦截非法档位与拼错的积木名）。

### 2. 渲染到目标平台的 Issue 正文模板

无论同步到 GitHub、GitLab 还是其他平台，统一采用 **5 段精简正文 + 隐藏 `<!-- issue-envelope -->` 幂等信封**（完整规范见 `blueprint/03-Issue标准载荷与执行层动态拼装规范.md`）：

```markdown
## 1. 任务目标与切片边界
- **子系统与里程碑**：`catalog` / `M1-L1a-core`
- **一句话目标**：实现商品上架、下架两条独立命令接口，校验前置状态与 version 乐观锁，冲突返回 409。
- **明确不做（Out of Scope）**：不实现批量上下架、不涉及价格审批流。

## 2. 权威设计锚点（单一事实源，禁止猜测）
- `docs/02-subsystems/catalog/SPEC.md#state-commands`
- `docs/02-subsystems/catalog/01B-flow.json`

## 3. 代码边界（`write_paths` 与禁止区）
- **允许写入**：`internal/catalog/command/`、`internal/catalog/api/`
- **禁止修改**：`docs/` 锁定设计正文与其他子系统目录

## 4. 依赖与关联
- **前置阻塞（`depends_on`）**：`CAT-L1A-01`（如已建单附真实引用，如 `#12`）
- **关联参考（`related_to`）**：`CAT-L1A-03`

## 5. 可机验验收标准与绑定验证命令
- [ ] `[unit]` AC-1：非草稿/已下架状态调用上架返回明确业务错误码
  - 验证命令：`go test -run TestPublishInvalidState ./internal/catalog/command/...`
- [ ] `[contract]` AC-2：并发更新携带过期 version 时返回 HTTP 409 Conflict
  - 验证命令：`go test -race -run TestPublishVersionConflict ./internal/catalog/api/...`
- [ ] `[ci_fitness]` AC-3：跨包依赖检查无循环引用且不直接读写其他子系统表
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
    "confirmer_triage",
    "readonly_investigate",
    "pr_ci_gate"
  ],
  "human_gates": [],
  "write_paths": ["internal/catalog/command/", "internal/catalog/api/"]
}
-->
```
