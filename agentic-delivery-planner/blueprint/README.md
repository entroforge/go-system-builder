# Delivery Planner（S4–S5）工程蓝图索引

本目录是 `agentic-delivery-planner` 的**单一设计事实源**，定义跨子系统设计收口、可执行 Issue DAG 拆解、确定性校验以及平台无关幂等提单的完整规范。

## 在总体系中的位置

- **上游输入**：先读项目根目录 `ASSETS.md`，再打开表上已有的目录。表是空的，或没有这次要排期的行，就退回产出那些资产的工作流。
- **下游出口**：
  - 在 `ASSETS.md` 上为本次写出的计划目录登记一行（含 `roadmap.md` 与 `issues-plan.json`）；
  - 目标托管平台（GitHub / GitLab / Gitea 等）上已幂等创建的真实 Issues（远端 Milestone 归属由人工在平台上维护，不在本工作流范围内）。

## 文档目录

| 文档 | 核心内容 |
| --- | --- |
| [00-总纲与跨子系统收口规范.md](00-总纲与跨子系统收口规范.md) | 为什么将 S4–S5 与提单收口为独立工作流、行业范式底座、C1–C8 跨子系统一致性检查清单与回流规则 |
| [01-Issue拆解与DAG编排规范.md](01-Issue拆解与DAG编排规范.md) | 曳光弹（Steel Thread）波次切分、SPIDR 五维拆单法、Agent-First DAG（就绪前沿与关键路径）、`docs_anchors` 与 `write_paths` 隔离 |
| [02-平台无关幂等提单与ZCode工作流规范.md](02-平台无关幂等提单与ZCode工作流规范.md) | ZCode `.dwf.ts` 编排拓扑（Terraform 式 Plan/Apply 两段式）、2 类角色、Gate 0~3 确定性门禁与 `plan_key` 幂等提单机制 |
| [03-Issue标准载荷与执行层动态拼装规范.md](03-Issue标准载荷与执行层动态拼装规范.md) | Issue 5 段标准正文 + `issue-envelope` 机器元数据、T1–T4 难度标尺、10 块执行积木库、执行层调度 Agent 现场拼装与动态升级铁律 |

## 维护边界

- 本工作流不修改看板上其他资产的目录；发现跨子系统冲突时，仅产出 `consistency-report.json` 并阻断提单，交回对应设计方修订。
- 本工作流**不绑定**特定代码托管厂商 API；平台差异完全隔离在零 Token 确定性脚本 `scripts/publish_issues.py`（通过 `gh` / `glab` 执行），非常规平台由主会话 Agent 消费已渲染的 `rendered-issues/*.md` 并结合平台 Skill 同步。
