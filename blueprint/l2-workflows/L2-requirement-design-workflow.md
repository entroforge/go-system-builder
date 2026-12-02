# L2 Requirement Design 工作流

## 1. 目的

针对单个 REQ 做精细化设计，输出可执行、可审查、可交给 Implementation 的设计交付包。不重新定义项目级基线，不实现代码。

## 2. 适用性

`per REQ`，Class B 和 Class C 适用。Class A 使用 Change Brief 代替，见 [L2 索引第 4 节](README.md#4-变更分级)。

## 3. 前置工作流

Program Assembly。

## 4. 输入

- Program Manifest 及其场景产物；
- 一个明确的 REQ 候选；
- 用户目标、约束和授权；
- 可选 DCR（`target: requirement`）。

没有 Program Manifest 时可显式记录“无项目级基线”，但不能自行发明共享架构或 UI 规范。

## 5. 输出

- 锁定 REQ、设计文档、契约、TASK 索引；
- 两路独立审查报告；
- `docs/handoff/design-manifest.json`，状态 `ready_for_implementation`；
- Readiness Decision（由独立签发者生成，见第 9 节）。

## 6. 覆盖关注点

S1、S2（REQ 级）、S3（REQ 级）、S4（TASK）、S5。

## 7. 完成条件

- REQ 被人明确锁定；
- 设计、契约和 TASK 完整且相互一致；
- TASK DAG 无环，每个 TASK 有角色、依赖、写范围和检查 profile；
- Verify Design Package 的两路独立审查通过；
- 阻塞 Finding 已处置，残留风险有明确归属；
- Design Manifest 引用正确的 Program Manifest 版本；
- Readiness Decision 已签发且无 blocker。

## 8. 完成证据

- Design Manifest 及引用文件；
- 两路审查报告；
- Readiness Decision；
- 需求锁定的人工决定。

## 9. 审查要求

- `Design Reviewer` 独立审查设计；
- `Contract Reviewer` 独立审查契约；
- 两个 `Document Verifier` 并行验证规格一致性和任务可执行性；
- 阻塞 Finding 经独立 Confirmer 复核，修订后由 Fresh Reviewer 复审；
- `Readiness Verifier` 独立签发 Readiness Decision，见 [L4 Workflow Completion](../l4-mechanisms/L4-workflow-completion.md)。

Architect 提供输入，不参与 Readiness 的计算和签发。

## 10. 局部阶段

| 局部阶段 | 覆盖标签 | 产物 |
| --- | --- | --- |
| Frame Requirement | S1 | 锁定 REQ、验收标准、非目标 |
| Shape Design | S2 | 设计、场景包、原型引用 |
| Fix Contracts | S3 | FE/BE/SYNC/shared-model 契约 |
| Plan Tasks | S4 | TASK、DAG、写范围、检查 profile |
| Verify Design Package | S5 | 两路审查报告、Design Manifest |

编排细节见 [L3 Requirement Design](../l3-workflows/L3-requirement-design-workflow.md)。

## 11. 返工路由

| 情况 | 路由 |
| --- | --- |
| 需求不清或需要价值判断 | escalation |
| 设计缺口 | 回 Shape Design |
| 契约冲突 | 回 Shape Design / Fix Contracts |
| 任务不可执行 | 回 Fix Contracts / Plan Tasks |
| 项目级基线缺失或错误 | DCR `target: program` |
| 审查耗尽 | `blocked`，不签发 Readiness |

## 12. 后继

Implementation。设计段完成不代表实现完成，也不构成发布授权。
