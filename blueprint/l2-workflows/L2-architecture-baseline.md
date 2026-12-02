# L2 Architecture Baseline 工作流

## 1. 目的

建立项目级系统结构、模块边界、质量属性和演进约束，为多个 REQ 提供共同架构基线。

## 2. 适用性

`always`。

## 3. 前置工作流

Program Charter。

## 4. 输入

- 已批准的 Charter Manifest；
- 现有仓库、技术栈、部署环境和外部依赖；
- 非功能需求、规模、安全、可靠性和性能约束。

## 5. 输出

- `docs/architecture/ARCHITECTURE.md` 及 ADR；
- `docs/handoff/program/scenarios/architecture.json`：Architecture Manifest，状态 `approved`。

## 6. 覆盖关注点

S2 架构（项目级）。

## 7. 完成条件

- 模块边界、集成方式、数据流、状态和质量属性明确；
- 关键 ADR 有决策依据和被否方案；
- 架构支持 Charter 目标和预期 REQ 组合；
- 跨 REQ 复用边界和禁止重复定义的约束已声明；
- 独立架构审查通过。

## 8. 完成证据

- 架构文档和 ADR；
- 独立 Reviewer 审查结论；
- 重大技术方向的人工确认。

## 9. 审查要求

`Solution Architect` 编写，独立 `Contract Reviewer` 或独立架构 Reviewer 检查架构是否支持 Charter、后续 REQ 组合和非功能要求。重大技术方向由人确认。

## 10. 局部阶段

| 局部阶段 | 产物 |
| --- | --- |
| Map System | 模块、边界、集成 |
| Decide Structure | 分层、数据流、状态、ADR |
| Set Quality Attributes | 性能、可靠性、安全、演进 |
| Review Architecture | 独立审查结论 |

## 11. 返工路由

| 情况 | 路由 |
| --- | --- |
| 架构无法支持 Charter | 回 Map System；Charter 本身有问题则 DCR `program_scenario = charter` |
| 质量属性之间冲突 | 回 Set Quality Attributes，必要时 `wait_human` |
| 审查耗尽 | `blocked / wait_human` |

## 12. 后继

Prototype Design、Shared Contracts、REQ Portfolio、Program Assembly。架构变化必须列出受影响能力和 REQ。
