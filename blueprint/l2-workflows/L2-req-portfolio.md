# L2 REQ Portfolio 工作流

## 1. 目的

把项目级目标、架构、体验和共享契约组合成多个 REQ，并定义依赖、优先级和交付路线图。只定义 REQ 组合，不完成单个 REQ 的 TASK 拆解。

## 2. 适用性

`always`。

## 3. 前置工作流

Program Charter、Architecture Baseline、Shared Contracts；UI Design System 和 Prototype Design 适用时为前置。

## 4. 输入

- Charter、Architecture、Shared Contract Manifest；
- UI Manifest 和 Prototype Manifest（适用时）。

## 5. 输出

- `docs/requirements/index.md` 和 REQ 候选文件；
- `docs/handoff/program/scenarios/req-portfolio.json`：Portfolio Manifest，状态 `approved`。

## 6. 覆盖关注点

S0 需求来源（形成候选）；S4 任务规划（REQ 级组合）。

## 7. 完成条件

- REQ 候选、目标、范围和验收方向明确；
- REQ 依赖图无环，交付波次和优先级明确；
- REQ 组合覆盖 Charter，且不重新定义共享基线；
- 每个 REQ 记录与项目级基线的引用关系和预期 `write_paths`；
- 人已确认优先级和路线图。

## 8. 完成证据

- REQ 候选和索引；
- 独立 Reviewer 结论；
- 优先级和路线图的人工确认。

## 9. 审查要求

独立 `Document Verifier` 检查 REQ 是否覆盖 Charter、依赖是否成立、是否与共享基线一致。优先级和路线图由人确认。

## 10. 局部阶段

| 局部阶段 | 产物 |
| --- | --- |
| Draft Candidates | REQ 候选 |
| Map Dependencies | 依赖图、波次 |
| Set Priority | 优先级、风险 |
| Confirm Roadmap | 人确认的路线图 |

## 11. 返工路由

| 情况 | 路由 |
| --- | --- |
| REQ 组合无法覆盖 Charter | 回 Draft Candidates；Charter 本身有问题则 DCR `program_scenario = charter` |
| REQ 依赖成环 | 回 Map Dependencies |
| REQ 与共享基线冲突 | DCR 到对应场景 |
| 优先级取舍需人决定 | `wait_human` |

## 12. 后继

Program Assembly。REQ 组合变化不直接修改单个 REQ 的详细设计；已进入 Requirement Design 或 Implementation 的 REQ 必须进行影响分析。
