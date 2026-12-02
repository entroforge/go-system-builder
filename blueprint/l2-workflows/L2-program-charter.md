# L2 Program Charter 工作流

## 1. 目的

定义项目级意图、边界和成功标准，是其他 Program 场景的共同输入。不绑定单个 REQ，不设计架构或 UI。

## 2. 适用性

`always`。

## 3. 前置工作流

无。入口是人类意图和项目事实。

## 4. 输入

- 项目愿景、目标用户和业务问题；
- 现有产品、仓库和约束；
- 商业目标、时间和资源边界。

## 5. 输出

- `docs/project/charter.md`：Project Charter；
- `docs/handoff/program/scenarios/charter.json`：Charter Manifest，状态 `approved`。

## 6. 覆盖关注点

S0 项目意图。

## 7. 完成条件

- 目标、用户、范围、非目标和成功指标明确且可验证；
- 约束、假设、风险和未知项如实列出；
- 初始能力领域和 REQ 候选已记录；
- 人已确认项目方向和成功标准。

## 8. 完成证据

- Charter 文件；
- 人确认项目方向的对话决定；
- 独立 Reviewer 的审查结论。

## 9. 审查要求

`Solution Architect` 编写，独立 `Document Verifier` 检查目标是否可验证、范围是否清楚、未知是否被隐藏。项目方向、价值取舍和成功标准由人确认。

## 10. 局部阶段

| 局部阶段 | 产物 |
| --- | --- |
| Frame Intent | 愿景、用户、业务问题 |
| Set Boundaries | 范围、非目标、约束 |
| Define Success | 成功指标、验收方向 |
| Confirm Direction | 人确认的 Charter |

## 11. 返工路由

| 情况 | 路由 |
| --- | --- |
| 项目方向或边界不清 | 继续澄清或 `wait_human` |
| 成功指标不可验证 | 回 Define Success |
| 人否定方向 | 回 Frame Intent |

## 12. 后继

Architecture Baseline、UI Design System、Shared Contracts、REQ Portfolio。Charter 变化触发所有下游场景重新检查。
