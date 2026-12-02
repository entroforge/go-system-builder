# L2 UI Design System 工作流

## 1. 目的

固定项目级 UI 风格、Tokens、组件库和交互范式，避免每个 REQ 自行设计视觉和组件规则。

## 2. 适用性

`project.has_ui`。不适用时由 Program Assembly 记录原因。

## 3. 前置工作流

Program Charter。Architecture Baseline 为推荐前置。

## 4. 输入

- Charter Manifest；
- 品牌、现有 UI、设计系统和组件库；
- 目标平台、可访问性和前端技术约束；
- 典型页面和用户流程。

## 5. 输出

- `docs/design/tokens/`、`docs/design/components/`、设计语言文档；
- 明确授权时：可运行组件包及测试；
- `docs/handoff/program/scenarios/ui-design-system.json`：UI Manifest，状态 `approved`。

## 6. 覆盖关注点

S2 设计（UI 基线）；S6 实现（授权组件库）。

## 7. 完成条件

- 设计语言、Tokens、组件清单、组件 API、状态和可访问性规范明确；
- 组件库范围和授权明确；
- 授权的组件包通过自己的测试和独立审查；
- UI 风格、组件范围和品牌方向由人确认；
- 独立设计审查通过。

## 8. 完成证据

- Tokens、组件规范和设计语言文档；
- 组件包及测试（授权时）；
- 独立 `Design Reviewer` 结论；
- 人工确认记录。

## 9. 审查要求

`Design Reviewer` 独立审查风格一致性、组件复用、可访问性和可实现性。授权的组件包由 `test-builder` 编写测试，`Design Reviewer` 审查组件 API。

## 10. 局部阶段

| 局部阶段 | 产物 |
| --- | --- |
| Define Language | 设计原则、视觉方向 |
| Fix Tokens | 颜色、排版、间距、动效 |
| Specify Components | 组件清单、API、状态、可访问性 |
| Build Package（授权时） | 组件包与测试 |
| Review System | 独立审查结论 |

## 11. 返工路由

| 情况 | 路由 |
| --- | --- |
| 品牌或风格方向不清 | `wait_human` |
| 组件与 Tokens 冲突 | 回 Fix Tokens / Specify Components |
| 组件包测试或审查失败 | 回 Build Package |
| 组件需要架构层支持 | DCR `program_scenario = architecture` |

## 12. 后继

Prototype Design、REQ Portfolio、Program Assembly。UI 基线变化必须列出受影响页面、组件和 REQ。组件库 API 变更按 Class C 处理。
