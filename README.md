# Go System Builder

面向 AI Agent 与人类工程师协同的多工作流软件设计与交付框架。采用**“设计层与执行层彻底解耦、形散而神不散”**的总体架构：

- **设计层（S0–S5）**：按系统基线、UI 设计系统、业务子系统与交付规划分域推进，所有设计产出沉淀于目标项目 `docs/` 并登记至项目根目录 `ASSETS.md`，通过 Terraform 式 Plan/Apply 幂等发布标准 Issues。
- **执行层（S6–S11）**：以平台无关的 **Issue + PR/MR + CI/CD** 驱动，按事件切分为 4 条短生命周期 ZCode 工作流（WF-E1 ~ WF-E4）与 2 条平台原生 CI，结合临时槽位隔离、两层黑盒测试、2 轮只读根因熔断与 Skill 化角色挂载高效交付。

## 架构入口

- **全局工程蓝图（L1–L4）**：[blueprint/README.md](blueprint/README.md)
  - [L1 设计原则](blueprint/l1-principles/L1-design-principles.md)
  - [L2 宏观架构总纲](blueprint/l2-workflows/README.md)（[设计层](blueprint/l2-workflows/L2-design-layer.md) / [执行层](blueprint/l2-workflows/L2-execution-layer.md)）
  - [L3 具体工作流蓝图索引](blueprint/l3-workflows/README.md)
  - [L4 横切机制与平台底座](blueprint/l4-mechanisms/README.md)

## 设计层独立专精套件（`agentic-*/`）

| 套件 | 所属层 | 职责 | 入口 |
| --- | --- | --- | --- |
| **UI Design System** | 设计层（S1/S2） | 视觉语言、四维 W3C DTCG Tokens 与 Vue 3 组件库（`bootstrap` / `iterate`） | [agentic-ui-system](agentic-ui-system/README.md) |
| **后台/中台子系统设计** | 设计层（S2/S3） | 子系统整体设计（OOUX/ORCA、Event Modeling、Floorplans、六态原型、16 条审计与 JTBD 盲测） | [agentic-admin-spec](agentic-admin-spec/README.md) |
| **交付规划与幂等提单** | 设计层（S4/S5） | Terraform 式 Plan/Apply、C1–C8 审计、曳光弹/SPIDR 拆单、确定性处方派生与零 Token 提单 | [agentic-delivery-planner](agentic-delivery-planner/README.md) |

## 执行层独立工作流模块（`<name>/skills/<name>/` + `<name>/workflows/<name>.dwf.ts`）

| 工作流 | 所属层 | 职责 | Skill 源包 | 可见生成产物 |
| --- | --- | --- | --- | --- |
| **WF-E1 单 Issue 切片交付** | 执行层（S6–S9） | 临时槽位隔离热环境、Builder ↔ Tester 跨会话直连、2 轮熔断 Investigator 与单一 PR 推送 | [issue-delivery/skills/issue-delivery](issue-delivery/skills/issue-delivery/README.md) | [issue-delivery/workflows/issue-delivery.dwf.ts](issue-delivery/workflows/issue-delivery.dwf.ts) |
| **WF-E2 PR 修复与收敛** | 执行层（S8–S9） | PR/MR 门禁失败分诊、DCR 记录、2 轮只读根因熔断、幂等推送与槽位释放 | [pr-remediation/skills/pr-remediation](pr-remediation/skills/pr-remediation/README.md) | [pr-remediation/workflows/pr-remediation.dwf.ts](pr-remediation/workflows/pr-remediation.dwf.ts) |
| **WF-E3 T4 安全审计** | 执行层（S10） | T4 高风险变更只读快照审计、提示注入防护、Pass/Reject 路由与 WF-E2 联动 | [t4-security-audit/skills/t4-security-audit](t4-security-audit/skills/t4-security-audit/SKILL.md) | [t4-security-audit/workflows/t4-security-audit.dwf.ts](t4-security-audit/workflows/t4-security-audit.dwf.ts) |
| **WF-E4 主干事件响应** | 执行层（S11） | CI-2 持续失败复现、Flake-aware 定位、不可逆 DDL 人工闸口、Revert-First 与缺陷闭环 | [mainline-incident/skills/mainline-incident](mainline-incident/skills/mainline-incident/README.md) | [mainline-incident/workflows/mainline-incident.dwf.ts](mainline-incident/workflows/mainline-incident.dwf.ts) |

## 仓库目录结构

- `blueprint/`：L1–L4 现行架构蓝图与治理规范。
- `agentic-ui-system/`、`agentic-admin-spec/`、`agentic-delivery-planner/`：设计层独立专精工作流套件。
- `issue-delivery/`、`pr-remediation/`、`t4-security-audit/`、`mainline-incident/`：执行层 4 条独立工作流模块，各自包含 `skills/<name>/` 源包与 `workflows/<name>.dwf.ts` 可见构建产物。
- `skills/`：执行层强制挂载治理 Skill（`slice-implementation`、`blackbox-test-governance`、`readonly-root-cause-investigation`）及通用技术栈参考 Skill。
- `tools/`：跨工作流共享的确定性工具（`asset_board.py`、`json_schema.py`、`validate_test_suite.py`、`workflow-kit/`）。
