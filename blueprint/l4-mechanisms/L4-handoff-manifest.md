# L4 Handoff Manifest

## 1. 职责

Manifest 是动态工作流之间的机器可读交接契约。它不承载运行状态，也不驱动调度；它描述“哪些正式产物已经就绪、当前版本是什么、下游可以消费什么”。

工作流之间不共享 run ID、journal、会话或变量。Manifest 分为项目级（Scenario、Program）、REQ 级（Design、Change Brief、Readiness Decision、Implementation）和跨工作流请求（DCR）。

所有 Manifest 共同字段：

- `schema_version`：结构兼容性；
- `workflow_version`：产出该 Manifest 的工作流脚本版本；
- `supersedes`：替代的上一版本；
- `change_request_id`：由 DCR 触发时填写。

## 2. Scenario Manifest

路径：`docs/handoff/program/scenarios/<scenario>.json`

每个 Program 场景工作流产出一份：

```json
{
  "schema_version": "1.0",
  "workflow_version": "1",
  "scenario": "ui-design-system",
  "status": "approved",
  "inputs": [{ "manifest": "docs/handoff/program/scenarios/charter.json", "version": "1" }],
  "outputs": [],
  "covers": ["S2", "S6"],
  "review": { "status": "passed", "report_paths": [], "reviewer_assignment": "" },
  "human_decisions": [],
  "risks": [],
  "supersedes": null,
  "change_request_id": null
}
```

`review.reviewer_assignment` 记录独立审查者的 Assignment ID，供 Readiness Verifier 核对独立性。

## 3. Program Manifest

路径：`docs/handoff/program-manifest.json`

```json
{
  "schema_version": "1.0",
  "workflow_version": "1",
  "project_id": "PROJECT-001",
  "baseline_version": "1",
  "scenarios": [
    { "scenario": "ui-design-system", "manifest": "docs/handoff/program/scenarios/ui-design-system.json", "version": "1", "status": "approved" },
    { "scenario": "prototypes", "status": "not_applicable", "reason": "" }
  ],
  "requirements": [
    { "req_id": "REQ-042", "title": "", "priority": "p1", "depends_on": [], "wave": "wave-1", "write_paths": [] }
  ],
  "review": { "status": "passed", "report_paths": [] },
  "risks": [],
  "status": "ready_for_requirement_design",
  "supersedes": null,
  "change_request_id": null
}
```

Program Manifest 引用全部适用场景的版本，并为不适用场景记录原因。每个 REQ 候选声明预期 `write_paths`，供多 REQ 并发检查。

## 4. Design Manifest

路径：`docs/handoff/design-manifest.json`

```json
{
  "schema_version": "1.0",
  "workflow_version": "1",
  "req_id": "REQ-042",
  "change_class": "B",
  "program_manifest": { "path": "docs/handoff/program-manifest.json", "baseline_version": "1" },
  "req_path": "docs/requirements/REQ-042.md",
  "req_status": "locked",
  "covers": ["S1", "S2", "S3", "S4", "S5"],
  "architecture_refs": [],
  "contract_refs": [],
  "task_index": "docs/dev/tasks/index-REQ-042.md",
  "tasks": [
    { "id": "TASK-042-01", "role": "backend-builder", "depends_on": [], "write_paths": [], "check_profile": "go-test" }
  ],
  "review": { "spec_consistency": "passed", "task_executability": "passed", "report_paths": [] },
  "risks": [],
  "status": "ready_for_implementation",
  "supersedes": null,
  "change_request_id": null
}
```

Design Manifest 必须引用消费的 Program Manifest 版本。只有 Verify Design Package 的两路审查通过后，Architect 才能写入 `ready_for_implementation`。

## 5. Change Brief

路径：`docs/handoff/change-briefs/<id>.json`

Class A 变更不走完整 Requirement Design，用 Change Brief 代替 Design Manifest：

```json
{
  "schema_version": "1.0",
  "workflow_version": "1",
  "id": "CB-<id>",
  "change_class": "A",
  "goal": "",
  "reason": "",
  "referenced_req_ids": [],
  "referenced_contracts": [],
  "impacted_areas": [],
  "write_paths": [],
  "verification": [],
  "risks": [],
  "rollback": "",
  "classification_review": { "status": "confirmed", "reviewer_assignment": "" },
  "program_manifest": { "path": "docs/handoff/program-manifest.json", "baseline_version": "1" },
  "status": "ready_for_implementation"
}
```

Change Brief 由 Architect 起草，独立 Reviewer 确认分级和影响范围后，才能作为 Readiness 输入。

## 6. Readiness Decision

路径：`docs/handoff/readiness-decision.json`

Readiness Decision 是确定性计算的派生结果，由独立 Readiness Verifier 签发。它记录：

- REQ 和 Change Class；
- 消费的 Manifest 或 Change Brief 版本；
- 前置工作流完成状态；
- 覆盖的 S 标签及证据路径；
- TASK、检查 profile、审查和人工决定；
- 计算规则版本和签发者 Assignment ID；
- blockers；
- 状态。

它不替代 Design Manifest，不承载运行状态，也不是 Architect 手工维护的第二个事实源。签发机制见 [L4 Workflow Completion](L4-workflow-completion.md)。

## 7. Implementation Manifest

路径：`docs/handoff/implementation-manifest.json`

记录跨运行事实：

- 消费的 Design Manifest 或 Change Brief 版本，以及 Program Manifest 版本；
- 当前 REQ 的 `write_paths`，供其他并发 REQ 检查；
- TASK 交付和集成状态；
- Verify 轮次和报告路径；
- Finding、RepairContract 和 Targeted 结果；
- DCR、target、受影响 REQ 和重新验证范围；
- Accept & Audit 结论和 Human Release 决定；
- run 摘要，见 [L4 Governance](L4-governance.md)。

Manifest 的更新由工作流串行触发相应角色写入，避免多个子 Agent 并发修改同一文件。

## 8. Design Change Request

实现工作流或 Requirement Design 发现设计缺陷时，不直接修改设计，而是写入：

```text
docs/handoff/design-change-requests/DCR-<id>.json
```

DCR 必须包含：

- `target: requirement | program`；
- `program_scenario`（target 为 program 时必填）；
- 来源工作流、局部阶段、Finding 和证据；
- 当前 Program Manifest 或 Design Manifest 版本；
- `impacted_req_ids`；
- 影响范围和期望结果。

`target: requirement` 只重开单个 REQ 的 Requirement Design；`target: program` 按 `program_scenario` 重开对应 Program 场景，再运行 Program Assembly，由 Assembly 计算受影响 REQ 并使其 Readiness Decision 失效。实现工作流将 Implementation Manifest 状态设为 `waiting_design` 后返回；目标工作流消费 DCR，生成新版本 Manifest，并记录 `supersedes` 与 `change_request_id`。

DCR 的生成与路由由 [L4 Workflow Routing Kit](L4-workflow-routing-kit.md) 提供。

## 9. 版本与校验

- `schema_version` 用于兼容性检查；
- Program 或 REQ 设计发生实质变化时生成新版本，不静默覆盖旧交付；
- 每个 Manifest 记录它消费的上游版本和自身的 `workflow_version`；
- Implementation 开始前必须接受已签发且未 `stale` 的 Readiness Decision；
- 上游升版时，受影响 REQ 的 Readiness Decision 标记 `stale`，见 [L4 Workflow Completion](L4-workflow-completion.md#5-漂移传播)；
- 缺失、过期或版本不兼容时停止并返回缺口；
- 不根据文件名猜路径，不把旧 Manifest 当作当前基线。

## 10. 权威边界

| 事实 | 权威来源 |
| --- | --- |
| 项目级架构、体验、组件和共享契约 | Program Manifest 引用的正式产物 |
| 单个 REQ 的详细设计 | Design Manifest 引用的正式产物 |
| Class A 变更范围 | Change Brief |
| 进入实现工作流 | 已签发的 Readiness Decision |
| 单次执行进度 | ZCode run journal |
| 实现跨运行事实 | Implementation Manifest 和正式报告 |
| 实现回退设计 | Design Change Request |
| 人工决定 | 对话中的明确决定及 Manifest 记录 |

Manifest 是索引和交接契约，不替代正式产物，也不证明专业判断正确。
