# L2 设计层总纲（整体设计、资产看板与 Issue 发布）

## 1. 定位、目标与核心产出

设计层负责软件工程的前半段（关注点 S0–S5）：**以系统公共基线与完整业务子系统（Bounded Context）为单位，把架构、视觉组件、领域模型、数据/接口契约与交互原型一次收口在仓库 `docs/` 中，经过跨子系统一致性审计与无环拆解后，向执行层交付可直接领单编码的标准 Issue 树。**

设计层必须交付三类正式产出：
1. **仓库 `docs/` 权威设计资产**：公共基线（愿景、子系统 Context Map、架构 ADR、共享契约）、UI 设计系统与组件库、以及按子系统组织的完整规格（`SPEC.md`、图表、原型与审计报告）；
2. **项目根目录 `ASSETS.md` 资产看板**：串联所有设计产出的唯一 3 列索引表；
3. **平台无关交付计划与远端 Issues**：`docs/03-delivery-plan/` 下的审计报告、演进路线图、结构化 `issues-plan.json`、5 区块精简 Issue 预览，以及幂等同步到目标托管平台的真实 Issues。

## 2. 专精工作流版图与 `ASSETS.md` 串联机制

设计层采用**“分域专精、看板串联”**的组织架构：每个专业领域由独立的工作流套件承载，工作流之间不共享 run、journal 或内存状态，也不互相嵌套调用。

### 2.1 设计层四个专业域（L3 拆分依据）

| 专业域 | 承载形态 | 核心职责 | 演进模式 |
| --- | --- | --- | --- |
| **S0 公共基线与定界** | 自由人机对话（不绑死固定 Workflow） | 沉淀系统愿景、子系统划分（Context Map）、技术栈选型、ADR 与跨子系统共享契约 | 高自由度探索，按需演进；结束前登记目录上板即可接入下游 |
| **S1/S2 视觉与组件基线**<br>*(S1 = 视觉基线锁定，S2 = 组件与数字表面规范)* | **[agentic-ui-system](../../agentic-ui-system/README.md)** | 产出视觉语言、三层 DTCG Tokens 与 Vue 3 组件库，执行 U1–U4 门禁 | 支持前置初始化（`bootstrap`）及实现期缺组件时的循环迭代（`iterate`） |
| **S2/S3 子系统整体设计** | **[agentic-admin-spec](../../agentic-admin-spec/README.md)**（后台域）<br>*(C 端/纯后端等域按业务形态扩展)* | 以单个完整子系统为单位，产出演进台阶、OOUX/ORCA、Event Modeling、Floorplans、六态原型与 16 条交叉审计 | 设计看子系统全局，交付按 `L1-a → L1-b → L2 → L3` 演进台阶分波次推进 |
| **S4/S5 交付收口与提单** | **[agentic-delivery-planner](../../agentic-delivery-planner/README.md)** | 承上启下的龙骨：跨子系统一致性审计、曳光弹/SPIDR 拆单、确定性处方派生、独立终审与幂等提单 | 采用 Terraform 式 **Plan / Apply** 两段式，支持多波次增量拆单与幂等刷新 |

### 2.2 唯一跨工作流索引：`ASSETS.md`

所有设计层工作流通过项目根目录的一张 3 列 Markdown 资产看板交接：

```markdown
| asset | summary | path |
| --- | --- | --- |
| foundation | System charter, context map, architecture ADRs and shared contracts | docs/01-foundation |
| ui-spec | UI design constitution, visual language, tokens and review evidence | ui-system/spec |
| component-library | Vue 3 components, recipes, registry and governance ledgers | ui-system/components |
| catalog-spec | Catalog subsystem full design, DDL/API contracts and 6-state prototype | docs/02-subsystems/catalog |
| delivery-plan | Wave 1 issues DAG, auto-derived execution profiles and rendered previews | docs/03-delivery-plan |
```

- **登记即完成**：每个工作流的最后一步必须调用其包内确定性脚本将本次产出目录登记上板；`agentic-ui-system` 使用 `${skillRoot}/scripts/asset_board.py register`，其他工作流继续使用 `tools/asset_board.py register`。未登记即视为工作流未完成，下游只认看板索引，不盲扫仓库猜测路径。

## 3. `docs/` 权威事实源编排与演进台阶

目标项目的 `docs/` 专门承载设计层单一事实源，推荐按稳定度分层布局（`ASSETS.md` 允许项目自定义真实路径，但须确保登记路径真实存在）：

```text
docs/
├── 00-charter/                    # 系统愿景、边界、子系统 Context Map、演进波次总览
│   ├── charter.md
│   └── context-map.md
├── 01-foundation/                 # 跨子系统共享的公共基线
│   ├── architecture/              # 系统架构、部署拓扑与 ADR
│   ├── shared-contracts/          # 跨子系统共享模型、事件/API 协议、错误码、权限与观测约定
│   └── ui-system/                 # 可选：指向资产看板上 UI 规范与组件库目录的阅读索引
├── 02-subsystems/                 # 按业务子系统组织的完整设计
│   └── <subsystem-id>/            # 例如 catalog/、order/
│       ├── 00-scope.json          # 演进台阶（L1-a~L3）、单向逻辑闭包、明确不做清单
│       ├── SPEC.md                # 融合工程规格书（DDL / API / 状态机 / 页面规则 / 业务约束）
│       ├── diagrams/              # Diagram-as-Code 源码（DBML / Mermaid / XState 等）
│       ├── prototype/             # 可选：六态可交互原型
│       └── audit-report.json      # 独立交叉审查结论
└── 03-delivery-plan/              # 跨子系统审计、演进路线与平台无关 Issue 蓝图
    ├── consistency-report.json    # C1–C8 跨子系统只读审计报告
    ├── roadmap.md                 # 演进波次与依赖顺序说明
    ├── issues-plan.json           # 结构化 Milestone / Issue DAG（含派生处方与外部 ref）
    └── rendered-issues/           # Dry-Run 渲染的 5 区块精简 Issue 预览
```

### `docs/` 与外部 Issue/CI 平台的职责边界

| 维度 | 仓库 `docs/`（设计层单一事实源） | Issue + PR/MR + CI/CD（执行层驱动器） |
| --- | --- | --- |
| **回答的问题** | 系统应该长什么样、为什么这样设计 | 这一步要落地什么、写边界在哪、验收与 CI 过了没有 |
| **内容形态** | 权威架构、共享契约、子系统完整规格、原型与审计证据 | 5 区块精简正文 + 精确 `docs_anchors` 锚点 + 隐藏 `issue-envelope` |
| **禁止越界** | 不在 `docs/` 中维护任务进度游标、个人待办或工单状态 | 不在 Issue 正文大段复制 `docs/` 原文；不在 Issue 评论中口头改设计而不回写 `docs/` |

## 4. 承上启下的收口与发布设计（`agentic-delivery-planner`）

当一个或多个子系统设计就绪并登记在 `ASSETS.md` 后，`agentic-delivery-planner` 负责把多个独立设计缝合为无冲突、可并行执行的工单树。其核心架构由四项机制组成：

### 4.1 两段式编排：Terraform 式 Plan / Apply

- **Plan 阶段（ZCode 工作流，2 角色协作，不挂起等待）**：
  1. **只读跨子系统一致性审计（`delivery-auditor`，C1–C8）**：按 `ASSETS.md` 扫描纳入本次排期的基线与子系统，核查跨子系统术语/枚举一致性、事件与 API 契约匹配、UI 组件库覆盖度、数据所有权与公共基线完备性。存在任意 BLOCKER 冲突即刻阻断拆单，输出冲突报告回流对应设计目录。
  2. **曳光弹 + SPIDR 拆单（`delivery-planner`）**：
     - **Steel Thread（曳光弹垂直主线）**：每个非平凡子系统的首条核心切片必须是一条最薄但端到端穿透的垂直主线（贯通存储 → 服务 → 接口/界面 → 可机验测试），确保第一批合入即可运行闭环。
     - **SPIDR 粒度拆分**：超过单会话可控规模（`L`/`XL`）的任务，按 **S**pike / **P**aths / **I**nterfaces / **D**ata / **R**ules 五维拆分为 `S`/`M` 垂直切片（豁免须显式声明 `split_waiver_reason`）。
  3. **确定性校验与处方自动派生（Gate 1/2 + `--enrich`）**：运行零 Token 脚本校验结构与并发写隔离，并自动计算拓扑调度与风险档位。
  4. **全新上下文独立终审（`delivery-auditor` 新实例）**：不共享 Phase 1 上下文，独立核查切片可执行性与覆盖完整性。
  5. **Dry-Run 渲染预览与登记**：生成全部 Issue 预览文件至 `rendered-issues/`，登记 `delivery-plan` 到 `ASSETS.md` 后干净退出。
- **Apply 阶段（零 Token 确定性脚本 `publish_issues.py --apply`）**：
  - 人工审阅 `roadmap.md` 与 `rendered-issues/` 确认无误后执行单行命令；脚本先强制重跑 Gate 1/2 防止人工改坏约束，再自动识别 GitHub（`gh`）或 GitLab（`glab`），按拓扑序以 `plan_key` 先查后建/更新远端 Issues，**每同步一条立即回写 `external_issue_ref`**，天然支持断点续传与跨波次增量更新。

### 4.2 确定性派生 T1–T4 处方（只允许向上提级）

规划者只需如实声明切片客观事实（`slice_type`、`estimated_scope`、`risk_tags`、`depends_on`、`write_paths`、`docs_anchors`、`acceptance_criteria`），调度拓扑（`topo_order`、`ready_frontier`、`critical_path`）与难度档位均由 `validate_delivery_plan.py --enrich` 确定性派生，支持 `tier_override` 向上提级，严禁向下减配：

| 档位 | 客观触发条件 | 执行层对应策略 |
| --- | --- | --- |
| **T1** | `estimated_scope = S`、零 `risk_tags`、Class A 微调（或 `spike`） | 极速局部验收通道 |
| **T2** | 常规单模块 `S` / `M` 垂直切片，无高危风险标签 | 标准两层黑盒闭环 |
| **T3** | `slice_type = steel_thread` / `verification`，或含 `concurrency`、`state_machine`、`cross_subsystem` | 强契约与并发/状态机黑盒验证 |
| **T4** | 含 `security_auth`、`payment_money`、`data_migration`、`breaking_api` 任一标签 | 叠加专项安全/迁移回滚复核与人工合并发布闸口 |

### 4.3 面向编码者的 5 区块精简正文 + 隐藏 `issue-envelope`

为了不让调度元数据干扰编码者，远端 Issue 正文实行严格信噪分离——可见部分仅保留 5 个面向实现与验收的区块，所有调度元数据（`plan_key`、`difficulty_tier`、`risk_tags`、`human_gates`、`write_paths`）统一收入文末隐藏注释块：

```markdown
## 1. 任务目标与切片边界
- **子系统与里程碑**：`catalog` / `M1-L1a`
- **一句话目标**：实现商品上架、下架命令接口，校验前置状态与 `version` 乐观锁，冲突返回 `409 Conflict`。
- **明确不做（Out of Scope）**：不实现批量上下架、不涉及价格审批流。

## 2. 权威设计锚点（单一事实源，禁止猜测）
- `docs/02-subsystems/catalog/SPEC.md#state-commands`
- `docs/01-foundation/shared-contracts/error-codes.md#conflict-409`

## 3. 代码边界（`write_paths` 与禁止区）
- **允许写入**：`internal/catalog/command/`、`internal/catalog/api/`
- **禁止修改**：`docs/` 锁定设计正文与其他子系统目录

## 4. 依赖与关联
- **前置阻塞（`depends_on`）**：`#101`（`CAT-01`，须先合并）
- **关联参考（`related_to`）**：无

## 5. 可机验验收标准与绑定验证命令
- [ ] `[contract]` AC-1：并发更新携带过期 `version` 返回 HTTP 409 且数据未被篡改
  - 验证命令：`go test -race -run TestPublishVersionConflict ./internal/catalog/api/...`

<!-- issue-envelope
{
  "plan_key": "CAT-02",
  "subsystem_id": "catalog",
  "slice_type": "vertical_slice",
  "difficulty_tier": "T3",
  "risk_tags": ["concurrency", "state_machine"],
  "human_gates": [],
  "write_paths": ["internal/catalog/command/", "internal/catalog/api/"]
}
-->
```

### 4.4 确定性门禁防线（Gate 0–3）

- **Gate 0（看板完整性）**：校验 `ASSETS.md` 结构合法且全部登记目录真实存在。
- **Gate 1（计划结构与切片质量）**：校验 Schema、DAG 无环、物理 `docs_anchors` 锚点存在性、**AC 与验证命令 1:1 强绑定**（且 `verify_type == "e2e"` 禁止用不含 `e2e` 的普通 `go test` 冒充）、**拦截纯建表伪装曳光弹**（`steel_thread` 若 `write_paths` 仅触及 `migrations/db/sql/schema` 直接拒收）、**拦截 S/M 隐性臃肿**（无豁免时 AC > 5 条或 `write_paths` 横跨 ≥ 3 个顶层目录直接打回拆分）、以及禁止向下覆盖难度档位。
- **Gate 2（并发写路径零冲突）**：校验同一 Milestone 内无依赖关系的并发 Issue `write_paths` 前缀零重叠，且禁止通配符（`.`、`*`、`**`）。
- **Gate 3（交付登记与发布回写）**：校验 `delivery-plan` 已登记上板，且 `--require-published` 模式下全部 Issue 均已回写唯一 `external_issue_ref`。

## 5. 多子系统并发与多波次滚动演进（Rolling Wave）

真实项目不会等全部子系统全部设计完才开始写第一行代码，设计层天然支持**多子系统并发设计**与**多波次滚动演进**：

1. **设计态与执行态并行推进**：当 Wave 1（例如 `catalog` L1-a）已发布 Issue 进入执行层分支开发时，Wave 2（例如 `order` L1-a 或 `catalog` L1-b）可以在设计层同步推进设计并登记 `ASSETS.md`，二者互不阻塞。
2. **跨波次增量提单不破坏存量工单**：新一波次运行 `agentic-delivery-planner` 时，规划者必须保留 `issues-plan.json` 中所有已发布条目的 `plan_key` 与 `external_issue_ref`；执行 `publish_issues.py --apply` 时，已关闭的 Wave 1 Issue 保持不动，在途受影响的 Issue 按 `plan_key` 原地刷新正文锚点，新波次 Issue 增量创建。
3. **中途基线变更的分级影响传播**：
   - **非破坏性增量变更**（例如 `agentic-ui-system` 通过 `iterate` 新增一个缺失组件，或 `shared-contracts` 新增向后兼容字段）：只更新对应资产目录并通知需要它的新 Issue，**不挂起无关在跑 Issue**；
   - **破坏性基线变更（Class C）**：经人工确认后在基线目录写入变更短说明 → 仅对受影响的活跃 Issue 标记 `blocked::design` → 重跑受影响子系统规格与 `agentic-delivery-planner --apply` 刷新锚点 → 解锁恢复执行，绝不误伤无关子系统。

## 6. 新设计工作流接入协议（Extensibility Contract）

为保证“形散而神不散”可长期扩展，未来接入任何新的专业设计套件（如 C 端前台设计套件、纯后端/数据管道设计套件），只需满足以下五条 L2 接入协议，即可无缝接入 `ASSETS.md` 与 `agentic-delivery-planner`，无需修改其他工作流：

1. **独立目录与零运行态耦合**：独立维护自身蓝图、角色抽象、Schema 与工作流脚本，不共享其他工作流的 run、journal 或内存状态；
2. **产出可锚定的权威规格**：输出的 `docs/` 正文必须具备稳定 Markdown 标题锚点（`#section-slug`），并显式声明演进台阶与明确不做清单（`outOfScopeList`）；
3. **收尾强制上板**：工作流结束前通过包内资产看板脚本（UI 为 `${skillRoot}/scripts/asset_board.py`，其他套件为 `tools/asset_board.py`）将产出目录登记至 `ASSETS.md`；
4. **自带确定性门禁与独立只读审查**：内部结构规则由零 Token 脚本校验，语义质量由独立只读 Reviewer/Auditor 背书；
5. **显式声明外部契约依赖**：清晰列出所消费的共享契约、跨子系统事件/接口与 UI 组件引用，确保 `delivery-auditor` 的 C1–C8 审计可直接核验。

## 7. 设计层质量保障、DCR 变更回流与覆盖地图

- **独立交叉审查**：设计产物采用“确定性门禁先行 + 独立只读交叉审查”（[L4 交叉审查](../l4-mechanisms/L4-cross-review.md)），作者不自审，修订后由全新上下文复审收口。
- **DCR（设计变更请求）回流契约**：执行期确认上游规格矛盾时，在对应设计资产目录写入结构化变更说明（须包含来源 `plan_key`、冲突 `docs_anchors`、矛盾事实证据、目标归属与期望修订方向），将受影响 Issue 标为 `blocked::design`；设计层修订并通过审查后，运行 `delivery-planner` 按 `plan_key` 幂等刷新 Issue 锚点，执行层恢复推进。

### 设计层关注点覆盖地图（S0–S5）

S0–S5 仅作覆盖审计标签，不构成全局运行时状态机：

| 标签 | 关注点 | 主责载体 | 完成证据 |
| --- | --- | --- | --- |
| **S0** | 系统意图、子系统划分与公共技术基线 | 自由对话沉淀（Charter / Context Map / ADR / Shared Contracts） | 人工确认的基线文档并登记至 `ASSETS.md` |
| **S1** | **范围与视觉基线锁定** | 子系统专精工作流首阶段（如 `agentic-admin-spec` Stage 0，锁定范围与演进定界）+ **`agentic-ui-system`**（锁定视觉基线：U1 设计宪法与 U2 多维 Tokens） | 人工锁定的演进台阶、单向闭包与 `outOfScopeList`；已冻结的 `00-design-constitution.json`、编译通过的 Tokens 与经人工确认的 Style Showcase |
| **S2** | 视觉组件基线与子系统整体设计 | `agentic-ui-system`、子系统专精工作流 | UI Tokens/组件门禁、子系统 `SPEC.md` 与六态原型 |
| **S3** | 共享契约与子系统数据/接口契约 | Shared Contracts、子系统专精工作流 | 契约 Schema、DDL/API 规格与独立交叉审查报告 |
| **S4** | 跨子系统一致性审计与 Issue DAG 拆解 | `agentic-delivery-planner`（Plan 阶段） | C1–C8 `PASS` 审计报告、无环 `issues-plan.json`、Gate 1/2 绿灯 |
| **S5** | 独立计划审查、Dry-Run 预览与幂等发布 | `agentic-delivery-planner`（独立审查 + `publish_issues.py --apply`） | 计划目录登记至 `ASSETS.md`，远端 Issues 按 `plan_key` 幂等创建并回写 `external_issue_ref` |
