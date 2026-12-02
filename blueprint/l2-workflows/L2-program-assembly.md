# L2 Program Assembly 工作流

## 1. 目的

汇总各场景工作流的正式产物，执行跨场景一致性审查，生成 Program Manifest。不替代场景专业判断，不实现业务 REQ。

## 2. 适用性

`always`。任何适用场景完成或变更后都必须重新 Assembly。

## 3. 前置工作流

全部适用 Program 场景工作流。

## 4. 输入

- 各适用场景的 Manifest；
- 各场景的审查报告和残留风险；
- 不适用场景的原因记录；
- 可选 DCR。

## 5. 输出

- `docs/handoff/program-manifest.json`，状态 `ready_for_requirement_design`；
- 跨场景一致性审查报告；
- 受影响 REQ 列表。

## 6. 覆盖关注点

S5 文档验证（跨场景一致性）。

## 7. 完成条件

- 所有适用场景 Manifest 状态为 `approved`，版本一致；
- 不适用场景有明确原因；
- 跨场景审查通过：Charter 目标被覆盖，UI 与架构、共享契约一致，原型使用批准 UI 基线，REQ 组合依赖成立；
- Program Manifest 引用全部场景版本；
- 受影响 REQ 已列出；
- Program 基线发布由人确认。

## 8. 完成证据

- Program Manifest；
- 跨场景审查报告；
- 基线发布的人工确认。

## 9. 审查要求

独立 `Document Verifier` 检查 Program Manifest 是否忠实汇总场景产物，是否遗漏冲突、未知和风险。Assembly 不重新审查各场景的专业内容。

## 10. 局部阶段

| 局部阶段 | 产物 |
| --- | --- |
| Collect Scenarios | 场景版本和状态核对 |
| Check Consistency | 跨场景一致性报告 |
| Compute Impact | 受影响 REQ 列表 |
| Publish Baseline | Program Manifest |

## 11. 返工路由

| 情况 | 路由 |
| --- | --- |
| 单场景产物缺失或过期 | 回对应场景 |
| 跨场景冲突 | 列出冲突，主会话协调后回一个或多个场景 |
| 审查耗尽 | `blocked / wait_human` |

## 12. 后继

Requirement Design，每个 REQ 候选分别进入。Program Manifest 升版时，Compute Impact 输出的受影响 REQ 的 Readiness Decision 标记为 `stale`。
