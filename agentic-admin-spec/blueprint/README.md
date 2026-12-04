# 后台系统设计方法论与 Agent Harness 规范

> 本目录是资源仓的方法论唯一权威源。安装 skill 时，内容会合并进 `<target>/.agents/skills/admin-spec/references/blueprint/`。

本 skill 沉淀了一套**从原始业务需求线性推导至可交互原型与工程规格**的后台系统设计方法论。它通过“前置定界 → 场景诊断 → 分线推导 → 跨线融合审计 → 图表即代码 → 原型强约束”的工程流水线，彻底告别“拍脑袋画原型”和“万能大表单 CRUD”，同时可作为 **Agent Harness** 约束智能体高质量、低熵地输出一致的设计与研发交付物。

## 目录结构

```text
.
├── 00-总纲与决策路由：如何诊断业务形态并选择设计范式.md
├── 01-场景分线：不同业务形态的范式选型与处理指南/
│   ├── 01A-对象与结构驱动型：OOUX 与 ORCA 矩阵实操指南.md
│   ├── 01B-强流程与时间线驱动型：Event Modeling 与 Task-Based UI 实操指南.md
│   └── 01C-高频控盘与观测驱动型：SAP Fiori Floorplans 与自动化工作台指南.md
├── 02-端到端收口：跨分线融合与完备性审计/
│   ├── 02A-跨分线融合机制与上线前完备性审计清单.md
│   ├── 02B-可视化建模与图表即代码（Diagram-as-Code）工具链规范.md
│   └── 02C-Agent 原型推导与强约束规范.md
└── 03-动态工作流架构：ZCode 编排蓝图与落地计划/
    ├── 03A-ZCode 动态工作流总体架构与阶段编排规范.md
    ├── 03B-动态工作流分阶段落地路线图与验收标准.md
    └── 03C-工作流设计静态验证与架构审查机制.md
```

## 标准执行流水线

1. **定界与诊断（`00` + `02C 第一节`）**：通过行走骨架（Walking Skeleton）切分阶段边界（L1-a → L3），用依赖入度/出度锁定单向逻辑闭包内核，并按五维诊断量表拆解子场景（A / B / C）。
2. **分线推导（`01A` / `01B` / `01C`）**：
   - `01A`：OOUX + ORCA 矩阵 + OWASP 三层校验 + RBAC/ABAC 数据可见性。
   - `01B`：Event Modeling + Task-Based UI + 正交状态机 + Example Mapping / Saga 补偿表。
   - `01C`：操作共性聚类 + SAP Fiori Floorplans + 五态一冲突（RFC 9110 409 乐观锁）。
3. **收口、可视化与原型生成（`02A` / `02B` / `02C`）**：
   - `02A`：四层工程拼装协议（DDL / REST API / 页面原型 / 测试用例）+ arc42 横切基建 + 16 条完备性审计。
   - `02B`：Diagram-as-Code 与可执行逻辑验证工具链（Mermaid / D2 / Stately XState / DBML / dependency-cruiser / Storybook）。
   - `02C`：容器定量路由、SDUI 控件字典、组件白名单禁令与六态可测 Seed Data 契约。
4. **动态工作流编排与设计审查（`03A` / `03B` / `03C`）**：
   - `03A`：对接多工作流工程体系（作为后台域的前期模块整体设计与六态原型设计特化工作流）、L2 完成契约声明、Change Class (A/B/C) 分级、ZCode 原生 `.dwf.ts` 契约与 `workflow-kit` 内联构建、全自动无人工卡点编排、Persona 双重身份、三层交叉审查（Reviewer / Confirmer / Fresh Final Reviewer）、两阶段 Readiness 结论与 `ASSETS.md` / DCR 闭环。
   - `03B`：M0 → M4 分阶段落地路线图、真实 ZCode 平台验收门禁、三级变更泛化验证与核心风险治理预案。
   - `03C`：工作流设计静态验证与架构审查机制（R1 概念纯洁性、R2 ZCode 语法防漂移、R3 角色完整性、R4 门禁与 Schema 完整性、R5 蓝图同步）。
