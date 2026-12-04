# 02-Plan/Apply 两段式与 ZCode 工作流规范

## 一、 设计取舍：为什么采用 Terraform 式 Plan / Apply 两段式

1. **规划（Plan）归 ZCode 工作流**：需要领域理解与独立判断的环节（跨子系统一致性体检、Steel Thread 与 SPIDR 拆单、独立审查）交给精简的 **2 角色 ZCode 工作流**，跑完自动派生执行处方、产出标准预览 Markdown 并登记 `ASSETS.md` 后**干净结束，不挂起等待**；工程负责人可以随时查阅甚至直接手改 `issues-plan.json`。
2. **发布（Apply）归零 Token 确定性脚本**：往外部托管平台（GitHub `gh` / GitLab `glab`）按拓扑序查重、建单、回写 `external_issue_ref` 是纯机械且不可重复的外部副作用，用 `scripts/publish_issues.py` 确定性执行——**0 Token、几秒跑完、100% 幂等**（非常规平台可直接消费 `rendered-issues/*.md` 由 Agent 按平台 Skill 同步）。
3. **执行处方由规则自动派生**：Architect 只声明事实（`slice_type`、`estimated_scope`、`risk_tags` 等），`difficulty_tier`（T1–T4）、`required_blocks`、`human_gates`、`ready_frontier` 与 `critical_path` 全部由 `validate_delivery_plan.py --enrich` 确定性计算，彻底消除“漏填/错标”导致的无效返工。

---

## 二、 端到端编排拓扑（Plan 工作流 + Apply 脚本）

```mermaid
flowchart TB
    subgraph PLAN["Stage A: Plan（ZCode 工作流 delivery-planner.dwf.ts，2 角色）"]
        direction TB
        P0["Phase 0: Preflight & 资产看板盘点<br/>(world.run: Gate 0 检查 ASSETS.md 与登记目录)"] --> P1
        P1["Phase 1: 只读跨子系统一致性审计 (C1–C8)<br/>(delivery-auditor → consistency-report.json)"] --> CHK1{"BLOCKER?"}
        CHK1 -->|"是"| STOP1["阻断返回 blocked"]
        CHK1 -->|"否"| P2["Phase 2: 曳光弹拆单 + 自动派生处方 + Gate 1/2<br/>(delivery-planner + validate_delivery_plan.py --enrich)"]
        P2 -->|"门禁失败 (≤2轮)"| P2
        P2 --> P3["Phase 3: 独立计划审查 + Dry-Run 预览 + 登记 ASSETS.md<br/>(新实例 delivery-auditor + publish_issues.py --dry-run --register + Gate 3)"]
        P3 -->|"审查不通过 (≤2轮)"| P2
        P3 --> DONE["干净返回 plan_ready（不挂起）<br/>交付 roadmap.md + issues-plan.json + rendered-issues/"]
    end

    DONE -.->|"人工审阅（可直接微调 JSON）"| APPLY["Stage B: Apply（零 Token 确定性脚本）<br/>python3 scripts/publish_issues.py --project-root <dir> --apply"]
    APPLY --> SYNC["重跑 Gate 0/1/2（Gate 0 先校验 ASSETS.md）→ 探测 gh/glab → 按 topo_order 查 plan_key 幂等建/改单 → 逐条回写 → Gate 3"]
```

---

## 三、 2 个专职子智能体（`.zcode/agents/`）

| 角色文件 | 负责阶段 | 核心职责 | 独立性边界 |
| --- | --- | --- | --- |
| `delivery-auditor.md` | Phase 1 / Phase 3 | Phase 1 做 C1–C8 跨子系统一致性审计；Phase 3 以**独立新实例**做拆单质量复核 | **严格只读**资产目录与拆单产物，绝不修改设计或 `issues-plan.json` |
| `delivery-planner.md` | Phase 2 | 按 Steel Thread 优先与 SPIDR 拆分法声明业务切片、依赖、写路径、锚点与风险标签 | 只写 `docs/03-delivery-plan/roadmap.md` 与 `issues-plan.json`，不手填派生处方 |

---

## 四、 零 Token 确定性门禁与发布脚本（`scripts/`）

### 1. `scripts/validate_delivery_plan.py`（Gate 0 ~ Gate 3 + `--enrich`）

| 门禁 | 确定性检查内容 |
| --- | --- |
| **Gate 0** | 校验 `ASSETS.md` 存在且符合三列格式、表上登记路径真实存在、点名的资产已登记 |
| **Gate 1 + `--enrich`** | 1. 校验 Schema、DAG 无环、自动计算 `topo_order` / `ready_frontier` / `critical_path`；<br>2. 物理核验 `docs_anchors` 文件与 Markdown 标题锚点；<br>3. 强制子系统 `steel_thread` 与 SPIDR `S/M` 上限；<br>4. **确定性派生 `difficulty_tier`、`required_blocks`、`human_gates`**，并拦截向下减配的 `tier_override`；<br>5. 拦截非法 `difficulty_tier` 与拼错的 `required_blocks`（**不带 `--enrich` 也照样拦截**） |
| **Gate 2** | 校验同 Milestone 可并发 Issue 的 `write_paths` 无目录前缀重叠，禁止 `.` / `*` 通配 |
| **Gate 3** | 校验 `docs/03-delivery-plan/` 已登记在 `ASSETS.md`；`--require-published` 模式下校验每条 Issue 已回写唯一 `external_issue_ref` |

### 2. `scripts/publish_issues.py`（Terraform 式 `--dry-run` / `--apply`）

- **共同前置**：任何模式都先跑 **Gate 0**（校验 `ASSETS.md` 存在、三列格式合法、登记目录真实存在）与 Gate 1 (`--enrich`) + Gate 2；Gate 0 未通过时**不产生任何外部副作用**，直接返回结构化 `gate_failed` 回执。
- **`--dry-run`（默认）**：确定性渲染每条 Issue 的 **5 段**标准正文 + `<!-- issue-envelope ... -->` 尾块至 `docs/03-delivery-plan/rendered-issues/<plan_key>.md`，不触碰任何远端平台。
- **`--dry-run --register`**：在渲染预览的同时，复用脚本内封装的 `asset_board.upsert_asset` 把 `delivery-plan` 登记到 `ASSETS.md`（summary 统一由 `DELIVERY_PLAN_ASSET_SUMMARY` 单一来源提供）；工作流不再直接调用套件外的看板脚本。
- **`--apply`**：识别 `github`（`gh`）或 `gitlab`（`glab`）→ 严格按 `topo_order` 搜索远端 `plan_key`（存在则更新、不存在才新建）→ **每同步一条立即回写 `external_issue_ref` 到 `issues-plan.json`**（崩溃安全幂等）→ 登记 `ASSETS.md` 并过 Gate 3 (`--require-published`)。
- **失败一律结构化回执**：外部调用失败（`gh`/`glab` 缺失、鉴权失败、返回非法 JSON、看板写入失败等）不抛裸 traceback，一律返回 `publish_interrupted` / `gate_failed` 等结构化结果，并如实汇报**已创建 / 已更新数量**与失败 `plan_key`；已同步条目的 `external_issue_ref` 已即时回写，重跑同一条命令即可按 `plan_key` 幂等续跑。
- **非常规平台兜底**：对于 Jira / Linear / 自建系统，直接由主会话 Agent 消费已渲染好的 `rendered-issues/*.md` 并结合平台 Skill 执行。
