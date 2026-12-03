# Agentic Delivery Planner

一套独立负责 **S4–S5（跨子系统收口、拆解可执行 Issue 树、并零 Token 幂等提起至目标托管平台）** 的工程套件，采用 **Terraform 式 Plan / Apply 两段式**：

1. **Plan（ZCode 工作流 `delivery-planner.dwf.ts`，仅 2 角色）**：
   - `delivery-auditor`（只读）：读 `ASSETS.md` 核对 C1–C8 跨子系统一致性；
   - `delivery-planner`：按曳光弹（Steel Thread）与 SPIDR 拆解 `roadmap.md` + `issues-plan.json`（只声明事实）；
   - `validate_delivery_plan.py --enrich`：零 Token 自动派生 T1–T4 难度、必选执行积木、`ready_frontier` 与 `critical_path`，卡死环依赖、锚点真实性与并发写冲突；
   - 新实例 `delivery-auditor` 复核后，自动运行 `--dry-run --register` 渲染全部 Issue 预览并登记 `ASSETS.md`，**干净结束不挂起**。
2. **Apply（零 Token 确定性脚本 `scripts/publish_issues.py`）**：
   - 人工审阅（可随时直接微调 `issues-plan.json`）满意后，执行单行 `--apply` 命令：自动重跑 **Gate 0/1/2**（Gate 0 先校验 `ASSETS.md`，未通过则不产生任何外部副作用）→ 探测 `gh` / `glab` → 按拓扑序以 `plan_key` 先查后建/更新 → 逐条回写 `external_issue_ref` → 过 Gate 3；
   - 任一外部失败（`gh`/`glab` 缺失、鉴权失败、看板写入失败等）都返回**结构化回执**（`publish_interrupted` / `gate_failed`）并如实汇报已创建 / 已更新数量，绝不抛裸 traceback；重跑同一条命令即可按 `plan_key` 幂等续跑。

## 目录结构

```text
agentic-delivery-planner/
├── README.md
├── AGENTS.md
├── blueprint/
│   ├── README.md
│   ├── 00-总纲与跨子系统收口规范.md
│   ├── 01-Issue拆解与DAG编排规范.md
│   ├── 02-平台无关幂等提单与ZCode工作流规范.md
│   └── 03-Issue标准载荷与执行层动态拼装规范.md
├── schemas/
│   ├── consistency-report.schema.json
│   └── issues-plan.schema.json
├── scripts/
│   ├── validate_delivery_plan.py    # Gate 0~3 + 自动派生 T1-T4 处方 + 就绪前沿/关键路径
│   ├── publish_issues.py            # 零 Token Dry-Run 预览渲染 & GitHub/GitLab 幂等提单
│   ├── test_delivery_gates.py       # 单元测试套件
│   └── audit_workflow_design.py     # R1~R5 静态设计审计
├── tools/workflow-kit/              # 纯 TS 路由核心与 .dwf.ts 内联构建器
└── .zcode/
    ├── agents/                      # 2 个专职角色（delivery-auditor / delivery-planner）
    └── workflows/
        └── delivery-planner.dwf.ts  # Plan 阶段 ZCode 原生动态工作流
```

## 快速验证

```bash
python3 scripts/test_delivery_gates.py -v
python3 tools/workflow-kit/build.py --check
python3 scripts/audit_workflow_design.py
```
