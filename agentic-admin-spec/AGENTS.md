# AGENTS.md — Agentic Admin Spec 全局项目指令

本仓库是一套**后台系统设计方法论与 Agent Harness 工程底座**，用于将原始业务需求线性推导为可审计的工程规格与可交互原型。所有主对话 Agent 与工作区子智能体必须严格遵守以下全局铁律。

## 1. 仓库目录与职责边界

- `blueprint/`：**只读权威方法论蓝图（00 ~ 03C）**。严禁在此目录写入具体业务模块产出或运行时脚本；若实战发现规则盲区，须先修订蓝图再同步运行时。
- `schemas/`：模块实际消费的 JSON Schema 契约（00/01A/01B/01C/audit/task-dag/change-brief/dcr 等）；旧 Design/Readiness/Prototype Manifest Schema 仅保留为历史兼容。
- `scripts/`：确定性门禁校验脚本（Gate 0 ~ Gate 4、TASK DAG、Readiness 阶段一）与自测用例。
- `tools/workflow-kit/`：纯 TS 路由核心与内联构建器（`build.py` 生成 `.zcode/workflows/*.dwf.ts` 并支持 `--check` 防漂移）。
- `.zcode/agents/`：11 个职责单一、权限隔离的专职子智能体定义（含 Class A 作者/复核者、`confirmer` 与 `readiness-verifier`）。
- `.zcode/workflows/`：ZCode 原生动态工作流脚本（`admin-module-design.dwf.ts`）。
- `modules/<module-id>/`：具体业务模块的运行产出目录（如 `modules/03A-L1a-catalog/`），包含中间 JSON、`SPEC.md`、`task-dag.json`、`REVIEW.md`、图表源码与原型代码；跨工作流只通过项目根目录 `ASSETS.md` 登记模块目录。

## 2. 不可违背的全局铁律

1. **演进台阶铁律**：严格按 `L1-a（极简交易闭环）→ L1-b（复杂履约/计价/溯源）→ L2（业财观测）→ L3（自动化运维与风控自愈）` 切分；每个模块必须明确列出本阶段 `outOfScopeList`（明确不做清单），严禁偷渡下阶段能力。
2. **单向逻辑闭包铁律**：内核对象（出度为 0、入度最高）只提供核心事实，外层域单向消费内层事件，严禁任意两对象间出现双向循环依赖。
3. **单一事实源与派生状态铁律**：严禁将“已售罄”、“已逾期”等可由其他字段或时钟计算得出的派生状态写入数据库持久化枚举；互不互斥的多维生命周期必须拆分为正交状态字段。
4. **模糊口径保守留痕铁律**：全自动工作流不设中途人工卡点；遇到需求未明确的口径灰区，必须采用最保守的最小闭环与资金/库存安全默认策略，并在契约 `resolution` 与 `SPEC.md` 风险章节显式留痕。
5. **契约先行与硬门禁铁律**：各阶段必须输出符合 `schemas/*.schema.json` 的结构化 JSON，并在进入下一阶段前运行门禁校验脚本确认 `PASS`。

## 3. UI 与原型显式负向禁令（Negative Rules）

- ❌ 禁止用 `Card` 卡片列表堆砌高密度结构化业务数据（必须使用 `Table`）。
- ❌ 禁止把高危或控盘类 Command（退款、删除、临时停用、急调库存）混在全量编辑表单的“保存”按钮里。
- ❌ 禁止在重度创建/编辑页滥用多 Tab（必须使用连续分段 Flat View）。
- ❌ 禁止省略列表默认排序规则、分页器、批量操作“部分成功/部分失败”明细反馈，以及“五态一冲突”（含 `409 Conflict` 乐观锁弹窗）。
- ❌ 禁止将强依附子对象（如 SKU、收货地址、退款流水、操作日志）提升为左侧一级导航菜单。

## 4. 提交与阶段交接前必跑验证命令

在任一阶段产出 JSON 或完成原型代码后，必须运行对应门禁校验：

```bash
python3 scripts/validate_gates.py --gate all --dir modules/<module-id>
```

运行门禁脚本自测、工作流设计五维静态审计与防漂移校验：

```bash
python3 scripts/test_gates.py -v
python3 scripts/test_workflow_audit.py -v
python3 scripts/audit_workflow_design.py
python3 tools/workflow-kit/build.py --check
node --experimental-strip-types --test tools/workflow-kit/admin-route-core.test.ts
```
