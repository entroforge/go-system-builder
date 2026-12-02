# L2 Change Brief 工作流

## 1. 目的

为 Class A 局部修正提供轻量的设计前置：明确目标、影响范围、验证方式和回滚，并经独立确认分级。不重新设计需求或契约，引用现有 REQ 和契约。

## 2. 适用性

`per change`，仅 Class A。若分级被认定为 B 或 C，转 Requirement Design。

## 3. 前置工作流

Program Assembly。需要 Program Manifest 确认变更不触及共享基线。

## 4. 输入

- Program Manifest；
- 引用的现有 REQ 和契约；
- 变更目标、原因和初始影响范围；
- 其他活跃 REQ 的 Implementation Manifest（检查 `write_paths` 重叠）。

## 5. 输出

- `docs/handoff/change-briefs/<id>.json`，状态 `ready_for_implementation`；
- Readiness Decision（由独立签发者生成）。

## 6. 覆盖关注点

S1（引用现有 REQ）、S3（引用现有契约）。不新增需求或契约。

## 7. 完成条件

- 目标、原因、影响范围和 `write_paths` 明确；
- 引用的 REQ 和契约存在且版本一致；
- 分级经独立 Reviewer 确认为 A；
- `write_paths` 不与其他活跃 REQ 重叠；
- 验证方式和回滚明确；
- Readiness Decision 已签发且无 blocker。

## 8. 完成证据

- Change Brief；
- 独立 Reviewer 的分级确认；
- Readiness Decision。

## 9. 审查要求

- `Solution Architect` 起草，提供 Readiness 输入；
- 独立 `Document Verifier` 确认分级和影响范围，不能是起草者；
- `readiness-verifier` 独立签发 Readiness Decision，见 [L4 Workflow Completion](../l4-mechanisms/L4-workflow-completion.md)。

Architect 不自证分级，也不参与签发。

## 10. 局部阶段

| 局部阶段 | 覆盖标签 | 产物 |
| --- | --- | --- |
| Frame Change | S1/S3 引用 | 目标、原因、影响范围、`write_paths`、验证、回滚 |
| Classify Change | — | 独立分级确认 |
| Issue Readiness | — | Readiness Decision |

编排细节见 [L3 Change Brief](../l3-workflows/L3-change-brief.md)。

## 11. 返工路由

| 情况 | 路由 |
| --- | --- |
| 影响范围不清 | 回 Frame Change |
| 分级被认定为 B 或 C | 转 Requirement Design |
| 变更触及共享基线 | DCR `target: program` |
| `write_paths` 与活跃 REQ 重叠 | 回 Frame Change 调整范围，或等待 |
| Readiness 核对失败 | 回 Frame Change |

## 12. 后继

Implementation。Implementation 中若发现变更实际改变了契约或共享基线，必须停止并升级为 Class B 或 C。
