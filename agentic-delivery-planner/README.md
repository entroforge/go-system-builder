# Agentic Delivery Planner

一套独立负责 **S4–S5（跨子系统收口、拆解可执行 Issue 树、并幂等提起至目标托管平台）** 的 ZCode 动态工作流蓝图，用于打通“设计态（`docs/`）→ 执行态（Issue + PR/MR + CI/CD）”的最后一公里。

它不绑定特定代码托管平台（GitHub、GitLab、Gitea 等均可），通过以下四步闭环保证设计不带病进入编码：
1. **跨子系统一致性审计**：只读核对公共技术基线、UI 组件目录与各子系统整体设计，拦截跨子系统契约冲突与循环依赖。
2. **演进波次与 Issue DAG 拆解**：按演进台阶（如 `L1-a → L1-b`）将整体设计拆解为平台无关的 `docs/03-delivery-plan/issues-plan.json`（含 `plan_key`、无环依赖、`write_paths`、`docs_anchors` 与验收命令）。
3. **确定性硬门禁与人工拍板**：零 Token 脚本校验 DAG 无环、所有 `docs/` 锚点真实存在、并发写路径不撞车；通过原生 `Escalation` 经人批准排期与 Issue 清单。
4. **平台无关幂等提单**：由执行子智能体（结合 `gh` / `glab` / API 或可选平台操作 Skill）按 `plan_key` 先查后建/更新，并将真实 `external_issue_ref` 回写至 `issues-plan.json` 与 `delivery-plan-manifest.json`。

## 仓库目标结构

```text
agentic-delivery-planner/
├── README.md                                        # 本文件：定位与目录说明
├── AGENTS.md                                        # （后续落地）S4–S5 全局铁律与幂等提单约束
├── blueprint/                                       # 权威设计蓝图（当前已产出）
│   ├── README.md                                    # 蓝图索引与边界说明
│   ├── 00-总纲与跨子系统收口规范.md                    # 独立定位、行业范式底座与 C1–C8 跨子系统审计清单
│   ├── 01-Issue拆解与DAG编排规范.md                   # Steel Thread 波次、SPIDR 拆单、锚点铁律与写路径隔离
│   ├── 02-平台无关幂等提单与ZCode工作流规范.md         # .dwf.ts 编排、角色矩阵、Gate 0~3 与幂等提单机制
│   └── 03-Issue标准载荷与执行层动态拼装规范.md         # Issue 标准正文与元数据、T1–T4 难度分级与执行层现场拼装协议
├── schemas/                                         # （后续落地）issues-plan / consistency-report / delivery-plan-manifest
├── scripts/                                         # （后续落地）零依赖确定性门禁校验器（DAG / 锚点 / 写冲突 / 映射完整度）
├── tools/workflow-kit/                              # （后续落地）纯 TS 路由核心与 .dwf.ts 内联构建器
└── .zcode/
    ├── agents/                                      # （后续落地）4 个专职子智能体 Persona
    └── workflows/
        └── delivery-planner.dwf.ts                  # （后续落地）ZCode 原生动态工作流
```

## 阅读顺序

按 `blueprint/README.md` → `00` → `01` → `02` 顺序阅读。
