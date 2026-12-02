# L2 工作流目录、docs 编排与变更分级

L2 是整套工程体系的**总纲目录**，持有四类权威定义：
1. **S0–S5 专精工作流版图**（形散而神不散：每个专业域独立构建、通过 Manifest 与 `docs/` 串联）；
2. **S0–S11 权威关注点表**（关注点标签与审计地图，不是全局运行时状态机）；
3. **废止单 REQ 范式后的 `docs/` 权威事实源编排**（设计态留在 `docs/`，执行态 S6–S11 交由平台无关的 **Issue + CI/CD** 驱动）；
4. **变更分级（Class A / B / C）与跨工作流就绪规则**。

---

## 1. 核心范式原则：以子系统整体设计，用 Issue + CI/CD 驱动实现

1. **彻底废止“一 REQ 一设计”**：系统设计不再按单份 `REQ-*.md` 切片。设计层的最小完整单位是**整个系统基线或单个业务子系统（Subsystem / Bounded Context）**，确保领域模型、状态机、契约与交互在完整上下文中一次收口，避免跨 REQ 重复定义与翻译漂移。
2. **设计态与执行态解耦，且执行平台无关**：
   - **S0–S5（设计态，Git 仓库 `docs/`）**：由一组独立专精的 ZCode 工作流分域产出，通过 `docs/handoff/` 下的 Manifest 串联成整体。
   - **S6–S11（执行态，Issue + PR/MR + CI/CD）**：整体设计完成后，按演进台阶（如 `L1-a → L1-b → L2 → L3`）拆解为平台无关的任务清单（`issues-plan.json`）。无论底层使用 **GitHub、GitLab、Gitea 还是任意具备 Issue 与 CI/CD 能力的平台**，都不在蓝图中写死绑定；具体建单、拉分支、提 PR/MR、查 CI 的操作交由领取任务的 Agent 自行探索（如调用 `gh` / `glab` / 平台 API）或按需引入对应平台的操作 Skill 指引。
3. **形散而神不散**：每个专业工作流可以拥有各自的方法论、子智能体、专业工具链与零 Token 确定性门禁（如 [agentic-ui-system](../../agentic-ui-system/README.md) 与 [agentic-admin-spec](../../agentic-admin-spec/README.md)），但必须遵守统一的 `docs/` 目录锚点与 [L4 Handoff Manifest](../l4-mechanisms/L4-handoff-manifest.md) 交接协议。

---

## 2. 专精工作流目录（S0–S5 设计态 + S6–S11 Issue/CI 执行态）

| 阶段关注点 | 工作流 / 套件 | 当前形态与位置 | 正式出口（Manifest / 产物） | 独立演进方式 |
| --- | --- | --- | --- | --- |
| **S0 全局定界与公共技术基线** | **自由沉淀（非强制 Workflow）** | 人机自由对话沉淀至 `docs/00-charter/` 与 `docs/01-foundation/` | `docs/00-charter/`、`docs/01-foundation/`（可选 `charter-manifest.json` / `foundation-manifest.json`） | 系统愿景、子系统划分、技术栈、ADR、跨子系统共享模型与全局错误/观测约定，按需自由演进 |
| **S1/S2 视觉与组件基线** | **[agentic-ui-system](../../agentic-ui-system/README.md)** | 蓝图已独立构建（Vue 3 + TS + Tailwind/CSS Vars） | `tokens/` + Vue 3 组件包 + `ui-system-manifest.json` + `component-catalog.json` | 体系外前置初始化（`bootstrap`），后续缺组件或调样式随时循环迭代（`iterate`） |
| **S2/S3 子系统整体设计** | **[agentic-admin-spec](../../agentic-admin-spec/README.md)**（后台/中台域）<br>*(未来按需扩展前台 C 端 / 纯后端服务等专项套件)* | 后台域已独立落地（含蓝图、Schema、门禁脚本、`.dwf.ts`） | `docs/02-subsystems/<subsystem>/` + `subsystem-design-manifest.json`（含可选原型） | 以整个子系统为单位完成 Walking Skeleton、OOUX/ORCA、Event Modeling、Floorplans、六态原型与 16 条交叉审计 |
| **S4/S5 收口、拆解与幂等提单** | **[agentic-delivery-planner](../../agentic-delivery-planner/README.md)** | 蓝图已独立构建（支持 `plan_only` / `plan_and_publish`） | `docs/03-delivery-plan/` + `issues-plan.json` + `delivery-plan-manifest.json` + 目标平台真实 Issues | 跨子系统一致性审计；拆解无环 Issue DAG；经人工 `Escalation` 拍板后，按 `plan_key` 平台无关幂等提起 Milestone 与 Issues |
| **S6–S11 实现与交付** | **Issue + CI/CD 驱动实现流** | 演进方向（由原 [L2-implementation-workflow.md](L2-implementation-workflow.md) 解耦为平台无关执行规范） | 平台 Issues、PR/MR、CI/CD 与 Verify 证据、人工 Release 决定 | 领取任务的 Agent 借助 CLI（`gh`/`glab` 等）或平台 Skill 驱动开发、独立验证、缺陷回流与合并发布 |

> **过渡说明**：本目录下其余历史单体工作流文档（如 `L2-req-portfolio.md`、`L2-requirement-design-workflow.md` 等）将在对应专精工作流逐个独立重构完成时替换或归档；凡涉及“按单份 REQ 做设计”的旧约定，一律以本总纲为准。

---

## 3. 工作流协作拓扑

```mermaid
flowchart TB
    S0["S0: System Charter & Context Map<br/>系统愿景、子系统划分与演进路线"] --> F1
    S0 --> F2

    subgraph FOUND["公共基线层（可前置初始化，可独立循环迭代）"]
        direction LR
        F1["agentic-ui-system<br/>风格 + 三层 Tokens + Vue 3 组件库"]
        F2["System Architecture & Shared Contracts<br/>技术架构、ADR 与跨子系统共享契约"]
    end

    F1 --> SUB
    F2 --> SUB

    subgraph SUB["S2/S3: 子系统整体设计层（按业务形态选配专精工作流）"]
        direction LR
        SUB1["agentic-admin-spec<br/>后台/中台子系统整体设计 + 六态原型"]
        SUB2["其他领域专项工作流（按需扩展）<br/>如前台 C 端 / 纯后端服务"]
    end

    SUB --> ASM["S4/S5: System Assembly & Issue Planner<br/>跨子系统一致性检查 + 演进波次拆解 + Readiness 签发"]
    ASM -->|"输出平台无关 issues-plan.json<br/>(由 Agent / 平台 Skill 同步到目标平台)"| EXEC["S6–S11: Issue + PR/MR + CI/CD 驱动实现<br/>Build → Verify → Investigate/Repair → Audit → Release"]

    EXEC -.->|"实现期发现组件缺口"| F1
    EXEC -.->|"实现期发现设计/基线缺陷 (DCR)"| SUB
```

---

## 4. `docs/` 权威事实源编排规范（与 Issue / CI 平台的分工）

废止 `docs/requirements/REQ-*.md` 后，目标项目的 `docs/` 目录不再充当任务追踪表或单需求工单池，而是作为**长期演进的系统设计单一事实源**，按“稳定度与子系统边界”组织：

```text
docs/
├── 00-charter/                    # S0: 系统愿景、边界、子系统 Context Map、演进波次总览
│   ├── charter.md
│   └── context-map.md
├── 01-foundation/                 # 公共基线（跨子系统共享，独立演进）
│   ├── architecture/              # 系统级架构、部署拓扑与 ADR
│   ├── shared-contracts/          # 跨子系统共享模型、事件/API 协议、错误码、权限与观测基建
│   └── ui-system/                 # 指向 agentic-ui-system 的版本引用、Tokens 与组件白名单索引
├── 02-subsystems/                 # S2/S3: 按“子系统”组织的完整设计（彻底取代 REQ-*）
│   └── <subsystem-id>/            # 例如 catalog/、order/
│       ├── 00-scope.json          # 演进台阶（L1-a~L3）、单向逻辑闭包、明确不做清单
│       ├── SPEC.md                # 融合工程规格书（DDL / API / 状态机 / 页面规则 / 测试用例）
│       ├── diagrams/              # Diagram-as-Code 源码（DBML / Mermaid / XState 等）
│       ├── prototype/             # 可选：六态可交互原型
│       └── audit-report.json      # 独立交叉审查结论
├── 03-delivery-plan/              # S4/S5: 整体落地排期与平台无关 Issue 蓝图
│   ├── roadmap.md                 # 跨子系统演进波次与依赖顺序
│   └── issues-plan.json           # 结构化 Milestone / Issue 清单（含 docs 锚点与验收标准）
└── handoff/                       # 各专精工作流之间的机器可读 Manifest 与 DCR
    ├── charter-manifest.json
    ├── foundation-manifest.json
    ├── ui-system-manifest.json
    ├── component-catalog.json
    ├── subsystems/
    │   └── <subsystem-id>.manifest.json
    ├── delivery-plan-manifest.json
    └── design-change-requests/
        └── DCR-<id>.json
```

### `docs/` 与 Issue / CI 平台的严格分工

| 维度 | 仓库 `docs/`（设计态事实源） | Issue + PR/MR + CI/CD（执行态驱动器） |
| --- | --- | --- |
| **回答的问题** | 系统现在应该长什么样、为什么这样设计 | 这一步要落地什么、谁在做、CI 和验收过了没有 |
| **内容边界** | 权威架构、共享契约、子系统完整规格、原型与审计证据 | 任务目标、写范围（`write_paths`）、前置 Issue 依赖、**指向 `docs/` 章节的精确锚点**、验收标准、CI 检查与 PR/MR 评审记录 |
| **平台适配** | 完全静态与平台无关 | 不绑定特定厂商；支持任意提供 Issue 与 CI/CD 的平台，由 Agent 自行调用 `gh` / `glab` / API 或加载对应平台操作 Skill |
| **禁止事项** | 禁止在 `docs/` 中维护人工同步的进度游标、个人待办或工单状态 | 禁止在 Issue 正文里大段复制设计文档（防漂移）；禁止在 Issue 评论里口头改设计而不回写 `docs/` |
| **设计变更回流** | 发现设计缺陷时，先通过 DCR 驱动对应专精工作流或提交设计 PR/MR 更新 `docs/` | 关联 Issue 标记阻塞（如 `blocked::design`），待新版本 Manifest 落盘后更新锚点并继续实现 |

---

## 5. 权威关注点表（S0–S11）

S0–S11 仅作为覆盖检查与审计标签，不构成全局运行时状态机。

| 标签 | 关注点 | 主责工作流 / 执行载体 | 完成证据 |
| --- | --- | --- | --- |
| **S0** | 系统意图与子系统边界 | System Charter & Context Map | 人工确认的 Charter 与 Context Map |
| **S1** | 范围锁定与演进定界 | 各子系统专精工作流（如 `agentic-admin-spec` Stage 0） | 人工锁定的演进边界、闭包与 `outOfScopeList` |
| **S2** | 架构、视觉基线与子系统设计 | `agentic-ui-system`、System Architecture、子系统专精工作流 | Tokens/组件门禁、架构 ADR、子系统设计审查 |
| **S3** | 共享契约与子系统接口/数据契约 | Shared Contracts、子系统专精工作流 | 契约 Schema 与独立契约审查 |
| **S4** | 跨子系统落地排期与 Issue 拆解 | System Assembly & Issue Planner | 无环依赖图、`write_paths` 划分与 `issues-plan.json` |
| **S5** | 完备性审计与就绪签发 | 子系统交叉审查 + System Assembly Readiness 签发 | 独立审查报告 + 独立签发的 `delivery-plan-manifest.json` |
| **S6** | 编码实现与集成 | Issue → 分支 / PR(MR)（Builder / Worktree） | 构建、单测、类型检查与 CI 绿灯 |
| **S7** | 独立验证 | PR/MR 关联的 Verify（Delivery / QA / E2E + CI） | 独立 Reviewer 结论、浏览器/API 实证 |
| **S8** | 根因调查 | 缺陷 Issue（只读 Investigator） | 因果模型与修复方案 |
| **S9** | 修复与定向复验 | 修复 PR/MR + 独立 Targeted 验证 | 定向复验通过后重跑完整 Verify |
| **S10** | 验收与发布审计 | Milestone / PR(MR) 验收与审计 | 验收结论、迁移/回滚审计报告 |
| **S11** | 发布决定 | 人工审批合并与 CI/CD Release | 明确人工合并与发布授权 |

---

## 6. 变更分级（Class A / B / C）

变更分级同时决定“需要触发哪些设计工作流”以及“在 Issue / CI 平台中如何流转”：

| 级别 | 定义 | 设计态路径（S0–S5） | 执行态路径（S6–S11 Issue + CI/CD） |
| --- | --- | --- | --- |
| **Class A 局部修正** | 不改子系统领域模型、契约或公共基线（如单模块 Bug 修复、文案/样式微调） | 跳过完整子系统重设；在 Issue 中附带轻量 `Change Brief`（目标、影响面、`write_paths`、验证与回滚）并经独立确认分级 | 直接创建局部修正 Issue → PR/MR + CI → 受影响范围 Verify → 合并 |
| **Class B 子系统功能演进** | 在既有公共基线下，新增一个子系统或推进某子系统的下一个演进台阶（如 `L1-a → L1-b`） | 运行对应子系统专精工作流（如 `agentic-admin-spec`）→ 运行 System Assembly 生成/更新增量 `issues-plan.json` | 按波次在目标平台创建/更新 Milestone 与 Issues → 完整 Verify、CI 与验收 |
| **Class C 公共基线变更** | 改变子系统边界、技术架构、共享契约，或对 `agentic-ui-system` 做 `major` 破坏性 API/Token 变更 | **必须人工确认** → 重跑对应公共基线工作流 → System Assembly 计算受影响子系统与 Issue 并标为 `stale` → 更新受影响子系统设计 | 挂起受影响的活跃 Issue，待新基线与设计锚点更新后恢复实现 |

---

## 7. 共同边界

1. 工作流之间**不共享 run、journal、会话或内存状态**，只通过 `docs/handoff/` 下的 Manifest 与 `docs/` 正式产物交接。
2. 公共基线工作流（`agentic-ui-system`、技术架构与共享契约）支持随时独立循环迭代；非破坏性升级（`patch` / `minor`）不打断下游已签发的执行计划。
3. 进入 Issue 批量落地前，必须通过 S4/S5 的跨子系统一致性与无环依赖校验，避免把设计冲突带入代码阶段。
4. 任何专精工作流的细节规范归属其自身目录（如 `agentic-ui-system/blueprint/`、`agentic-admin-spec/blueprint/`），平台操作细节归属对应平台 Skill 或执行 Agent，本总纲只约束全局架构边界、目录编排与跨工作流接口。
