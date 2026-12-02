# Agentic Admin Spec

一套**后台系统设计方法论与 ZCode 动态工作流 Harness 工程底座**，将“原始业务需求 → 工程规格书 → 可交互原型”转化为确定性、可审计、低熵的多智能体流水线。

## 仓库结构

```text
.
├── AGENTS.md                   # ZCode 工作区全局指令（演进台阶、单向闭包、负向禁令、验证命令）
├── blueprint/                  # 只读方法论蓝图（00 总纲 / 01A-C 三分线 / 02A-C 收口与约束 / 03A-B 工作流架构与计划）
├── schemas/                    # 10 份契约（5 份模块内中间契约 + 5 份跨工作流 Handoff Manifest / Readiness / DCR / Change Brief）
├── scripts/                    # 零依赖 Python 确定性门禁校验器（Gate 0~4、S4 TASK DAG、Readiness 阶段一）与单元测试
├── tools/workflow-kit/         # 作者阶段纯 TS 路由核心与内联构建器（build.py + --check 防漂移）
├── .zcode/
│   ├── agents/                 # 9 个工作区级专职子智能体（含 confirmer 与 readiness-verifier，支持双重身份剥离注入）
│   └── workflows/              # ZCode 原生动态工作流脚本（admin-module-design.dwf.ts）
```

## 快速开始

### 1. 运行门禁自测与工作流设计五维静态审计

```bash
python3 scripts/test_gates.py -v
python3 scripts/test_workflow_audit.py -v
python3 scripts/audit_workflow_design.py
```

### 2. 在 ZCode 中运行动态工作流

1. 在 ZCode 中打开本仓库，工作区会自动加载根目录 `AGENTS.md`、`.zcode/agents/` 下的 9 个专职子智能体（[ZCode 子智能体文档](https://zcode.z.ai/cn/docs/subagents)），以及 `.zcode/workflows/admin-module-design.dwf.ts`（[ZCode 动态工作流文档](https://zcode.z.ai/cn/docs/workflow)）。
2. 在 ZCode 顶部 **自动化 → 工作流** 面板中运行 **`admin-module-design.dwf.ts`**（支持 `changeClass: A | B | C` 分级、全自动端到端无人工卡点、三层交叉审查、两阶段 Readiness 签发与可选六态原型）。

### 3. 手动运行单阶段或全量门禁

```bash
python3 scripts/validate_gates.py --gate all --dir modules/<module-id>
```
