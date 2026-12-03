# AGENTS.md — Agentic Delivery Planner 全局项目指令

本目录是 **S4–S5（跨子系统收口、Issue DAG 拆解与平台无关幂等提单）** 的工程底座，采用 **Terraform 式 Plan / Apply 两段式**：
- **Plan（ZCode 工作流，2 角色）**：完成跨子系统审计、Steel Thread/SPIDR 拆单、自动派生 T1–T4 执行处方、独立审查与 Dry-Run 预览，干净结束不挂起。
- **Apply（零 Token 确定性脚本）**：人工审阅满意后执行 `publish_issues.py --apply`，自动重跑门禁并按 `plan_key` 幂等同步至 GitHub/GitLab。

## 1. 目录与职责边界

- `blueprint/`：只读权威设计蓝图（`00` ~ `03`）。
- `schemas/`：2 份 JSON Schema 契约（`consistency-report.schema.json`、`issues-plan.schema.json`）。
- `scripts/`：零依赖 Python 工具（`validate_delivery_plan.py`、`publish_issues.py`、`test_delivery_gates.py`、`audit_workflow_design.py`）。
- `tools/workflow-kit/`：纯 TS 路由核心与 `.dwf.ts` 内联构建器（`build.py --check` 防漂移）。
- `.zcode/agents/`：2 个职责单一的专职子智能体（`delivery-auditor`、`delivery-planner`）。
- `.zcode/workflows/`：ZCode 原生动态工作流脚本（`delivery-planner.dwf.ts`）。

## 2. 全局铁律

1. **只读设计**：严禁修改 `ASSETS.md` 上其他资产目录中的设计正文。
2. **只声明事实，处方由脚本派生**：`delivery-planner` 只填切片、规模、风险标签与验收标准，`difficulty_tier`、`required_blocks` 与 `human_gates` 由 `validate_delivery_plan.py --enrich` 确定性派生，只允许向上 `tier_override`；手填的非法档位或拼错的积木名一律被 Gate 1 拦截（不带 `--enrich` 也拦）。
3. **曳光弹与 SPIDR**：新子系统首波必含 `steel_thread`；禁止无 `split_waiver_reason` 的 `L/XL` 大单；`docs_anchors` 必须物理存在；同波次并发 `write_paths` 不得前缀重叠。
4. **先 Dry-Run 后 Apply**：所有提单操作默认 `--dry-run` 渲染预览，人工确认后再 `--apply` 按 `plan_key` 幂等同步并即时回写 `external_issue_ref`。
5. **外部副作用零裸崩**：任何 GitHub / GitLab 写操作前必须先过 Gate 0（校验 `ASSETS.md`）；外部失败一律返回结构化回执（`gate_failed` / `publish_interrupted`）并如实汇报已创建 / 已更新数量，禁止抛裸 traceback 或静默吞错。

## 3. 必跑验证命令

```bash
python3 scripts/test_delivery_gates.py -v
python3 tools/workflow-kit/build.py --check
python3 scripts/audit_workflow_design.py
```
