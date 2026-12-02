# L2 Prototype Design 工作流

## 1. 目的

把项目级用户流程、交互和界面方案转化为可评审原型，为 REQ 组合和后续详细设计提供依据。

## 2. 适用性

`project.has_ui or program.requires_prototype`。不适用时由 Program Assembly 记录原因。

## 3. 前置工作流

Program Charter、UI Design System、Architecture Baseline。

## 4. 输入

- Charter Manifest；
- UI Manifest；
- Architecture Manifest 中与交互相关的约束；
- 目标用户、关键任务和业务规则。

## 5. 输出

- `docs/design/prototypes/`：用户流、信息架构、原型、交互状态；
- 场景模型、用例和验证脚本；
- `docs/handoff/program/scenarios/prototypes.json`：Prototype Manifest，状态 `approved`。

## 6. 覆盖关注点

S2 设计（用户流与原型）。

## 7. 完成条件

- 关键用户流、信息架构和任务明确；
- 原型覆盖正常、错误和边界状态；
- 原型使用已批准的 UI 基线；
- 原型与 UI 组件、架构约束的追溯关系已记录；
- 独立设计审查通过。

## 8. 完成证据

- 原型和用户流文档；
- 独立 `Design Reviewer` 结论；
- 关键体验方向的人工确认。

## 9. 审查要求

`Design Reviewer` 独立审查流程完整性、交互一致性、可访问性和可验证性。关键用户体验方向由人确认。

## 10. 局部阶段

| 局部阶段 | 产物 |
| --- | --- |
| Map Flows | 用户流、信息架构 |
| Draft Prototype | 低保真原型 |
| Refine States | 错误、边界、空状态 |
| Review Prototype | 独立审查结论 |

## 11. 返工路由

| 情况 | 路由 |
| --- | --- |
| 用户流与 UI 基线冲突 | 回 Map Flows；UI 基线本身有问题则 DCR `program_scenario = ui-design-system` |
| 交互需要架构支持 | DCR `program_scenario = architecture` |
| 审查耗尽 | `blocked / wait_human` |

## 12. 后继

REQ Portfolio、Program Assembly。原型变化必须记录受影响用户流和验收场景。
