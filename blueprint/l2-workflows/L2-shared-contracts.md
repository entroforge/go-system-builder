# L2 Shared Contracts 工作流

## 1. 目的

定义跨 REQ 的共享模型、协议、错误语义和平台能力，防止不同需求各自实现同一概念。

## 2. 适用性

`always`。

## 3. 前置工作流

Program Charter、Architecture Baseline。

## 4. 输入

- Charter Manifest；
- Architecture Manifest；
- 领域模型、外部集成和平台能力现状；
- UI Manifest 中与数据、状态和交互相关的约束（适用时）。

## 5. 输出

- `docs/architecture/shared-model/`、集成协议文档、平台能力目录；
- `docs/handoff/program/scenarios/shared-contracts.json`：Shared Contract Manifest，状态 `approved`。

## 6. 覆盖关注点

S3 契约（共享层）。

## 7. 完成条件

- shared-model、领域术语和错误语义明确；
- API、事件、消息和集成协议有版本和兼容策略；
- 平台能力目录、扩展点和复用边界明确；
- 业务 REQ 不得重复定义的共享约束已声明；
- 独立契约审查通过。

## 8. 完成证据

- 共享契约文档；
- 独立 `Contract Reviewer` 结论；
- 外部协议或平台方向的人工确认。

## 9. 审查要求

`Contract Reviewer` 独立检查一致性、完整性和可扩展性。涉及外部协议或平台方向的决定由人确认。

## 10. 局部阶段

| 局部阶段 | 产物 |
| --- | --- |
| Define Model | shared-model、术语、错误语义 |
| Fix Protocols | API、事件、消息、兼容策略 |
| Catalog Capabilities | 平台能力、扩展点 |
| Review Contracts | 独立审查结论 |

## 11. 返工路由

| 情况 | 路由 |
| --- | --- |
| 契约与架构边界冲突 | 回 Fix Protocols；架构本身有问题则 DCR `program_scenario = architecture` |
| 外部协议决定不明 | `wait_human` |
| 审查耗尽 | `blocked / wait_human` |

## 12. 后继

REQ Portfolio、Requirement Design、Program Assembly。共享契约变化必须列出所有受影响 REQ，并使这些 REQ 的 Readiness Decision 失效。
