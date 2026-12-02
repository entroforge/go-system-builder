# Delivery Planner（S4–S5）工程蓝图索引

本目录是 `agentic-delivery-planner` 的**单一设计事实源**，定义跨子系统设计收口、可执行 Issue DAG 拆解、确定性校验以及平台无关幂等提单的完整规范。

## 在总体系中的位置

- **上游输入**：
  - 自由沉淀的 `docs/00-charter/` 与 `docs/01-foundation/`（系统定界、技术架构与共享契约，不强绑前置 workflow）；
  - 独立的 `agentic-ui-system` 产出（`ui-system-manifest.json` + `component-catalog.json`）；
  - 一个或多个子系统专精工作流产出（如 `agentic-admin-spec` 产出的 `docs/02-subsystems/<id>/` 与 `subsystems/<id>.manifest.json`）。
- **下游出口**：
  - `docs/03-delivery-plan/roadmap.md` 与 `docs/03-delivery-plan/issues-plan.json`（含回写后的 `external_issue_ref`）；
  - `docs/handoff/delivery-plan-manifest.json`（经独立核对签发）；
  - 目标托管平台（GitHub / GitLab / Gitea 等）上已幂等创建的真实 Milestone 与 Issues。

## 文档目录

| 文档 | 核心内容 |
| --- | --- |
| [00-总纲与跨子系统收口规范.md](00-总纲与跨子系统收口规范.md) | 为什么将 S4–S5 与提单收口为独立工作流、行业范式底座、C1–C8 跨子系统一致性检查清单与回流规则 |
| [01-Issue拆解与DAG编排规范.md](01-Issue拆解与DAG编排规范.md) | 曳光弹（Steel Thread）波次切分、SPIDR 五维拆单法、Agent-First DAG（就绪前沿与关键路径）、`docs_anchors` 与 `write_paths` 隔离 |
| [02-平台无关幂等提单与ZCode工作流规范.md](02-平台无关幂等提单与ZCode工作流规范.md) | ZCode `.dwf.ts` 编排拓扑、原生 `Escalation` 提单闸口、4 类角色、Gate 0~3 确定性门禁与 `plan_key` 幂等提单机制 |
| [03-Issue标准载荷与执行层动态拼装规范.md](03-Issue标准载荷与执行层动态拼装规范.md) | Issue 7 段标准正文 + `issue-envelope` 机器元数据、T1–T4 难度标尺、9 块执行积木库、执行层调度 Agent 现场拼装与动态升级铁律 |

## 维护边界

- 本工作流**绝不修改** `docs/01-foundation/` 或 `docs/02-subsystems/` 的设计正文；发现跨子系统冲突时，仅产出 `consistency-report.json` 并阻断提单，交回对应设计方修订。
- 本工作流**不绑定**特定代码托管厂商 API；平台差异完全隔离在 `issue-publisher` 执行层（通过 `gh` / `glab` / API 探索或可选平台操作 Skill 完成）。
