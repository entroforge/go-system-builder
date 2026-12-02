# L4 Handoff Manifest 与 Issue/CI 桥接契约

## 1. 职责

Manifest 是各独立专精工作流之间以及“设计态（S0–S5）→ 执行态（S6–S11 Issue + CI/CD）”之间唯一的**机器可读交接契约**。

- 工作流之间不共享 run ID、journal、会话或变量；
- Manifest 只声明“权威产物在哪里、当前版本是什么、消费了哪些上游版本、审查与门禁是否通过、下游可以安全消费什么”；
- Manifest 不替代 `docs/` 正文，不绑定特定代码托管厂商（GitHub / GitLab / Gitea 等均可），也不充当 Issue 平台之外的第二套任务状态机。

所有 Manifest 必须包含以下公共头字段：

- `schema_version`：契约结构版本；
- `workflow_id` 与 `workflow_version`：产出该 Manifest 的专精工作流标识与脚本版本；
- `version`：本产物的 SemVer 版本号；
- `supersedes`：替代的上一版本号（首次为 `null`）；
- `change_request_id`：由 DCR 触发修订时填写，否则为 `null`。

---

## 2. 跨工作流 Manifest 版本链

```text
charter-manifest.json (S0)
  ├── foundation-manifest.json (S1/S2 技术架构与共享契约)
  └── ui-system-manifest.json + component-catalog.json (S1/S2 agentic-ui-system)
        ↓
subsystems/<subsystem-id>.manifest.json (S2/S3 子系统整体设计，如 agentic-admin-spec)
        ↓
delivery-plan-manifest.json + issues-plan.json (S4/S5 跨子系统收口与平台无关 Issue 蓝图)
        ↓
目标平台 Issues + PR/MR + CI/CD (S6–S11 执行与交付，由 Agent 或平台 Skill 适配)
        └── (实现期发现设计/组件缺陷) ──→ DCR-<id>.json / component-request.json ──→ 回流对应专精工作流
```

---

## 3. 各层 Manifest 契约定义

### 3.1 `docs/handoff/charter-manifest.json`（S0 系统定界与子系统划分）

```json
{
  "schema_version": "2.0",
  "workflow_id": "system-charter",
  "workflow_version": "1",
  "version": "1.0.0",
  "project_id": "PROJECT-001",
  "charter_path": "docs/00-charter/charter.md",
  "context_map_path": "docs/00-charter/context-map.md",
  "subsystems": [
    {
      "id": "catalog",
      "name": "商品子系统",
      "domain_type": "admin-backend",
      "spec_workflow": "agentic-admin-spec",
      "depends_on": [],
      "target_stage": "L1-a"
    }
  ],
  "human_approval": { "status": "approved", "approved_at": "2026-12-01" },
  "status": "approved",
  "supersedes": null,
  "change_request_id": null
}
```

### 3.2 `docs/handoff/foundation-manifest.json`（S1/S2 技术架构与共享契约）

```json
{
  "schema_version": "2.0",
  "workflow_id": "system-foundation",
  "workflow_version": "1",
  "version": "1.0.0",
  "upstream": { "charter_version": "1.0.0" },
  "architecture_refs": ["docs/01-foundation/architecture/ARCHITECTURE.md"],
  "shared_contract_refs": [
    "docs/01-foundation/shared-contracts/shared-model.md",
    "docs/01-foundation/shared-contracts/error-codes.md"
  ],
  "review": { "status": "passed", "report_paths": [], "reviewer_assignment": "" },
  "breaking_changes": [],
  "status": "approved",
  "supersedes": null,
  "change_request_id": null
}
```

### 3.3 `docs/handoff/ui-system-manifest.json`（S1/S2 视觉与组件基线）

由 [agentic-ui-system](../../agentic-ui-system/blueprint/05-ZCode动态工作流与门禁规范.md) 产出并独立演进，核心字段包括：
- `mode`（`bootstrap` | `iterate`）、`tier`（`mvb` | `standard` | `scale`）、`version`（SemVer）、`change_level`（`patch` | `minor` | `major`）、`evidence_level`（`L-Complete` | `E-Complete`）；
- `constitution_path`（`00-design-constitution.json`）与 `tokens`（DTCG JSON、编译后的 `tokens.css`、`tailwind-theme.css`、`tokens.ts`）；
- `catalog_path`（指向 `component-catalog.json`，供下游子系统原型与前端实现直接消费）与 `exception_ledger_path`（3 行例外探针台账）；
- `breaking_changes` 与 `affected_components`（仅 `major` 变更触发下游漂移检查）。

### 3.4 `docs/handoff/subsystems/<subsystem-id>.manifest.json`（S2/S3 子系统整体设计）

取代原有的单 REQ `design-manifest.json`，以**完整子系统**为单位交付（例如由 [agentic-admin-spec](../../agentic-admin-spec/README.md) 产出）：

```json
{
  "schema_version": "2.0",
  "workflow_id": "agentic-admin-spec",
  "workflow_version": "1",
  "version": "1.0.0",
  "subsystem_id": "catalog",
  "evolution_stage": "L1-a",
  "upstream": {
    "charter_version": "1.0.0",
    "foundation_version": "1.0.0",
    "ui_system_version": "1.0.0"
  },
  "docs_root": "docs/02-subsystems/catalog/",
  "spec_entry": "docs/02-subsystems/catalog/SPEC.md",
  "contracts": {
    "scope": "docs/02-subsystems/catalog/00-scope.json",
    "orca": "docs/02-subsystems/catalog/01A-orca.json",
    "flow": "docs/02-subsystems/catalog/01B-flow.json",
    "ux": "docs/02-subsystems/catalog/01C-ux.json"
  },
  "prototype_manifest": "docs/02-subsystems/catalog/prototype-manifest.json",
  "covers": ["S1", "S2", "S3", "S5"],
  "review": {
    "status": "passed",
    "audit_report": "docs/02-subsystems/catalog/audit-report.json",
    "reviewer_assignment": "设计终审·fresh·catalog"
  },
  "status": "ready_for_assembly",
  "supersedes": null,
  "change_request_id": null
}
```

---

## 4. S5 → S6 桥接契约：Delivery Plan 与平台无关 Issue 蓝图

这是设计态交接给执行态的**唯一正式出口**，由 S4/S5 的 `System Assembly & Issue Planner` 产出，并经独立 `Readiness Verifier` 签发。

### 4.1 `docs/handoff/delivery-plan-manifest.json`

记录跨子系统一致性核对结论、消费的全部上游 Manifest 版本、受影响范围与独立签发状态：

```json
{
  "schema_version": "2.0",
  "workflow_id": "system-assembly-issue-planner",
  "workflow_version": "1",
  "version": "1.0.0",
  "upstream": {
    "charter_version": "1.0.0",
    "foundation_version": "1.0.0",
    "ui_system_version": "1.0.0",
    "subsystems": [
      { "id": "catalog", "version": "1.0.0" },
      { "id": "order", "version": "1.0.0" }
    ]
  },
  "consistency_review": {
    "status": "passed",
    "report_path": "docs/03-delivery-plan/consistency-report.json",
    "reviewer_assignment": ""
  },
  "issues_plan_path": "docs/03-delivery-plan/issues-plan.json",
  "readiness": {
    "status": "ready",
    "verifier_assignment": "readiness-verifier·v1.0.0",
    "blockers": []
  },
  "supersedes": null,
  "change_request_id": null
}
```

### 4.2 `docs/03-delivery-plan/issues-plan.json`（平台无关 Issue 与 CI 验收蓝图）

把整体设计按演进波次拆解为**平台无关**的 Milestone 与 Issue 清单。具体如何落地到 GitHub（`gh`）、GitLab（`glab`）或其他平台，由领取任务的 Agent 自行探索或按对应平台操作 Skill 执行，蓝图不写死厂商字段：

```json
{
  "schema_version": "2.0",
  "plan_version": "1.0.0",
  "milestones": [
    {
      "id": "M1-L1a-core",
      "title": "Wave 1: L1-a 极简交易闭环",
      "subsystems": ["catalog", "order"]
    }
  ],
  "issues": [
    {
      "plan_key": "CAT-01",
      "milestone_id": "M1-L1a-core",
      "subsystem_id": "catalog",
      "change_class": "B",
      "title": "[catalog][L1-a] 实现商品 SPU/SKU 核心表结构与只读查询 API",
      "labels": ["subsystem::catalog", "stage::L1-a", "layer::backend"],
      "depends_on": [],
      "write_paths": ["internal/catalog/", "migrations/catalog/"],
      "docs_anchors": [
        "docs/02-subsystems/catalog/SPEC.md#ddl",
        "docs/02-subsystems/catalog/SPEC.md#api-read"
      ],
      "acceptance_criteria": [
        "DDL 与 01A-orca.json 的 L2 约束一致，支持唯一索引与并发版本字段",
        "列表查询默认按更新时间倒序并强制分页"
      ],
      "verification_commands": ["go test ./internal/catalog/..."],
      "external_issue_ref": null
    }
  ]
}
```

**桥接铁律**：
1. **依赖无环与写路径隔离**：生成 `issues-plan.json` 前必须通过确定性脚本校验 `depends_on` 构成无环 DAG，并标注同波次可并发 Issue 的 `write_paths` 不相交。
2. **平台无关 + 可选 Skill 适配**：蓝图只约束最小公共原语（Issue + PR/MR + CI/CD）；通过稳定的 `plan_key` 与 `external_issue_ref`（如 `#42` 或完整 URL）支持幂等映射，具体建单、关联依赖和触发 CI 交给执行 Agent 或平台操作 Skill。
3. **锚点直达 `docs/`**：Issue 正文必须保留 `docs_anchors` 指向具体 `docs/` 章节，实现期 Agent 与开发者直接阅读 `docs/` 权威原文。

---

## 5. 反向回流契约：DCR 与 Component Request

在 Issue + CI/CD 实现与验证（S6–S11）期间，如果发现缺陷属于设计或公共基线层，禁止在代码里私自绕过或静默偏离 `docs/`，必须走两条结构化回流通道：

1. **组件/视觉缺口 → `component-request.json`**：投递给 `agentic-ui-system` 运行 `iterate` 模式增量补全组件库，发布 `minor` 版本后直接消费，不阻断无关子系统。
2. **设计或公共基线缺陷 → `docs/handoff/design-change-requests/DCR-<id>.json`**：
   - `target` 取值为 `subsystem`（回流单个子系统专精工作流）、`foundation`（回流技术架构/共享契约）或 `charter`（回流子系统边界划分）；
   - 记录来源 Issue 引用（`external_issue_ref`）、PR/MR 链接、证据与当前基线版本；
   - 对应专精工作流消费 DCR 生成新版本 Manifest 后，由 `System Assembly` 计算受影响子系统与活跃 Issues，仅将真正受影响的下游标记 `stale`。

---

## 6. 版本与漂移规则

- **非破坏性升级平滑消费**：`ui-system-manifest` 或 `foundation-manifest` 的 `patch` / `minor` 升版不自动使下游子系统或活跃 Issues 失效。
- **破坏性升级显式传播**：`major` 升版或子系统契约变更时，由 `System Assembly` 根据 `upstream` 引用与 `write_paths` 精确列出受影响子系统与 `plan_key`，仅对受影响范围标 `stale` 并要求更新设计锚点。
- **单一权威边界**：任何时候，系统应该长什么样以 `docs/` 为准；当前正在执行什么、CI 与评审状态如何以目标平台的 Issue / PR(MR) / CI 为准；两者之间靠 `delivery-plan-manifest.json` 与 `issues-plan.json` 保持可审计映射。
