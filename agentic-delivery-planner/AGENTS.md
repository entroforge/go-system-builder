# AGENTS.md — Agentic Delivery Planner 全局项目指令

本目录是 **S4–S5（跨子系统收口、Issue DAG 拆解与平台无关幂等提单）** 的工程底座，将 `docs/` 中的子系统整体设计转化为可并行执行、自带执行处方（`issue-envelope`）的平台无关 `issues-plan.json` 与目标平台真实 Issues。所有主会话与工作区子智能体必须严格遵守以下全局铁律。

## 1. 目录与职责边界

- `blueprint/`：**只读权威设计蓝图（00 ~ 03）**。严禁在此目录写入业务交付计划或运行日志；规则修订须先更新蓝图再同步运行时。
- `schemas/`：3 份 JSON Schema 契约（`consistency-report.schema.json`、`issues-plan.schema.json`、`delivery-plan-manifest.schema.json`）。
- `scripts/`：零依赖 Python 确定性门禁脚本（`validate_delivery_plan.py`、`test_delivery_gates.py`、`audit_workflow_design.py`）。
- `tools/workflow-kit/`：纯 TS 路由与格式化核心 + 内联构建器（`build.py` 生成 `.zcode/workflows/delivery-planner.dwf.ts` 并支持 `--check` 防漂移）。
- `.zcode/agents/`：4 个职责单一的专职子智能体（`cross-subsystem-auditor`、`delivery-planner-architect`、`plan-reviewer`、`issue-publisher`）。
- `.zcode/workflows/`：ZCode 原生动态工作流脚本（`delivery-planner.dwf.ts`）。

## 2. 不可违背的全局铁律

1. **只读设计铁律**：本工作流严禁修改 `docs/00-charter/`、`docs/01-foundation/`、`docs/02-subsystems/` 中的设计正文。发现跨子系统冲突时，仅输出 `consistency-report.json` 并阻断提单。
2. **曳光弹与 SPIDR 拆单铁律**：每个新子系统首波必须包含 `steel_thread` 极薄端到端主线；禁止输出无 `split_waiver_reason` 的 `L/XL` 大单，必须按 SPIDR（Spike/Paths/Interfaces/Data/Rules）切分为单会话可控的 `S/M` 切片。
3. **锚点直达铁律**：Issue 正文禁止大段复制 `SPEC.md`，必须通过经 Gate 1 物理核验的 `docs_anchors` 指向权威原文。
4. **风险-难度一致铁律**：含 `security_auth` / `payment_money` / `data_migration` / `breaking_api` 的 Issue 必须标为 `T4` 并挂载 `security_migration_audit` 与 `human_release_gate`；含 `steel_thread` / `concurrency` / `state_machine` / `cross_subsystem` 不得低于 `T3`。
5. **并发写路径隔离铁律**：同一 Milestone 内无前置依赖关系的并发 Issue，`write_paths` 不得存在目录前缀重叠，且禁止 `.` 或 `*` 通配。
6. **平台无关与幂等提单铁律**：核心工作流不写死 GitHub/GitLab API；提单前必须经人工确认，建单时按拓扑序以 `plan_key` 先查后建/更新并逐条回写 `external_issue_ref`，严禁重复建单。

## 3. 必跑验证命令

```bash
python3 scripts/test_delivery_gates.py -v
python3 tools/workflow-kit/build.py --check
python3 scripts/audit_workflow_design.py
```
