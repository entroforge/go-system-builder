# 02-平台无关幂等提单与 ZCode 工作流规范

## 一、 L2 工作流完成契约声明

| 声明项 | 规范定义 |
| --- | --- |
| **工作流标识** | `delivery-planner` |
| **运行模式** | `mode: "plan_only" \| "plan_and_publish"`（默认 `plan_and_publish`，支持先演练规划再择机提单） |
| **目的** | 完成只读跨子系统一致性审计（C1–C8）、按曳光弹与 SPIDR 原则拆解平台无关的 `issues-plan.json`、确定性计算就绪前沿与关键路径、经人工确认后幂等提起至目标托管平台，并签发 `delivery-plan-manifest.json` |
| **输入** | `docs/00-charter/`、`docs/01-foundation/`、`docs/handoff/ui-system-manifest.json`（适用时）、`docs/handoff/subsystems/*.manifest.json`、可选既有 `docs/03-delivery-plan/issues-plan.json` |
| **输出** | `docs/03-delivery-plan/consistency-report.json`、`docs/03-delivery-plan/roadmap.md`、`docs/03-delivery-plan/issues-plan.json`、`docs/handoff/delivery-plan-manifest.json`、目标平台已创建的真实 Milestone 与 Issues |
| **覆盖关注点** | `S4`（跨子系统落地排期、Steel Thread 与 Issue DAG）、`S5`（跨子系统一致性审计与就绪签发） |
| **完成条件（`done_when`）** | C1–C8 跨子系统审计零未决 `BLOCKER`；Gate 1~2 确定性门禁通过；独立 `plan-reviewer` 通过；人工经 `Escalation` 批准排期、关键路径与 Issue 清单；若 `mode = plan_and_publish`，全部目标 Issue 已幂等同步并回写 `external_issue_ref` 且通过 Gate 3 |

---

## 二、 端到端 ZCode 动态工作流编排拓扑

```mermaid
flowchart TB
    P0["Phase 0: Preflight & 输入盘点<br/>(world.run: Gate 0 检查上游 Manifest 与 docs 存在性)"] --> P1

    P1["Phase 1: 只读跨子系统一致性审计 (C1–C8)<br/>(cross-subsystem-auditor → consistency-report.json)"] --> CHK1{"存在 BLOCKER 冲突?"}
    CHK1 -->|"是"| STOP1["阻断返回 blocked<br/>输出冲突清单与建议 DCR / Component Request"]
    CHK1 -->|"否"| P2

    P2["Phase 2: 曳光弹波次与 SPIDR Issue DAG 拆解<br/>(delivery-planner-architect → roadmap.md + issues-plan.json)"] --> P3

    P3["Phase 3: 确定性硬门禁 (Gate 1/2) + 独立审查<br/>(DAG/锚点/写冲突/粒度检查 + 自动算 ready_frontier & 关键路径 + plan-reviewer)"]
    P3 -->|"校验或审查失败 (≤2轮)"| P2
    P3 --> ESC(["Phase 4: 原生 Escalation 人工拍板<br/>展示 Milestone、关键路径、首批并发前沿与 Issue 树"])

    ESC -->|"人要求调整波次/粒度"| P2
    ESC -->|"人批准"| SPLIT{"mode?"}

    SPLIT -->|"plan_only"| P6
    SPLIT -->|"plan_and_publish"| P5["Phase 5: 平台无关幂等提单<br/>(issue-publisher: 按拓扑序先查 plan_key → 创建/更新 → 逐条回写 external_issue_ref)"]
    P5 --> P6["Phase 6: 终态核对与发布 Manifest<br/>(world.run: Gate 3 → delivery-plan-manifest.json)"]
```

### 关键编排约束

1. **绝不未经人工拍板向外部平台批量提单**：Phase 4 的原生 `Escalation` 是硬闸口；展示由确定性脚本算出的**波次总数、Issue 总数、关键路径（CPM）、首批 `ready_frontier` 并发清单**以及任何 `split_waiver_reason`，获人明确批准后才进入 Phase 5。
2. **有界修订**：Phase 3 审查与门禁失败自动返工上限 **2 轮**，超限停止并保留现场交人处理。
3. **支持 `plan_only` 演练与 Git-First 追踪**：`issues-plan.json` 本身就是受 Git 管理的机器可读依赖图（借鉴 [Beads](https://github.com/gastownhall/beads)），随时可以先用 `plan_only` 验证并审阅，再切换到 `plan_and_publish` 同步到目标平台。

---

## 三、 专职子智能体矩阵（`.zcode/agents/`）

延续双重身份文件规范（脚本 `files.read()` 剥离 frontmatter 后注入 `agent(name, { system })`），精简为 4 个职责清晰的角色：

| 角色文件 | 负责阶段 | 核心职责 | 写范围与独立性边界 |
| --- | --- | --- | --- |
| `cross-subsystem-auditor.md` | Phase 1 | 逐条核对 C1–C8 跨子系统一致性、组件缺口、契约桩与适应度准备情况 | **严格只读** `docs/`，只写 `consistency-report.json` |
| `delivery-planner-architect.md` | Phase 2 | 按 Steel Thread 优先与 SPIDR 拆分法产出 `roadmap.md` 与 `issues-plan.json` | 只写 `docs/03-delivery-plan/roadmap.md` 与 `issues-plan.json` |
| `plan-reviewer.md` | Phase 3 | 独立审查是否犯“水平切片”错误、是否遗漏共享基建或子系统关键验收点、粒度是否适合单会话 AI 执行 | **独立于拆解作者**，只读并输出审查结论 |
| `issue-publisher.md` | Phase 5 | 探测仓库托管平台（或读取平台操作 Skill），按拓扑序与幂等协议同步 Milestone/Issues 并回写 `external_issue_ref` | **禁止修改设计内容或增删计划条目**，仅执行同步与回写 `external_issue_ref` |

---

## 四、 平台无关的幂等提单机制（Phase 5 核心）

提起 Issue 是典型的**不可重复外部副作用**。本工作流通过以下机制同时做到**“平台无关”**与**“绝对幂等”**：

### 1. 平台探测与可选 Skill 注入（不写死厂商）

`issue-publisher` 不绑定固定 API 代码，按以下顺序适配目标平台：
1. **显式 Skill 优先**：若项目提供了平台操作 Skill（例如 `.zcode/skills/github-ops/`、`gitlab-ops/` 或 Gitea 规范），优先加载该 Skill 指引；
2. **环境自动探测**：否则通过 `git remote -v` 识别托管平台，并检查本机可用 CLI（如 `gh`、`glab`、`tea`）与鉴权状态；
3. **鉴权或工具缺失时升级**：若未登录或无建单权限，严禁伪造成功或静默跳过，立即通过 `Escalation` 或返回 `blocked` 提示人工补齐鉴权后 `ResumeWorkflowRun`。

### 2. 四步幂等提单协议（防重复建单）

严格按**拓扑序**（上游依赖 Issue 先于下游 Issue，确保下游正文能直接写入上游的真实 `#编号`）执行：

1. **确定性幂等键**：每条计划以 `plan_key`（如 `CAT-L1A-02`）作为唯一幂等键，嵌入 Issue 正文末尾注释 `<!-- plan_key: CAT-L1A-02 | plan_version: 1.0.0 -->`。
2. **先查后建（Check-Before-Create）**：
   - 若本地 `issues-plan.json` 中该条目已有 `external_issue_ref`，先查询远端确认存在，按需更新正文/标签/Milestone；
   - 若本地 `external_issue_ref` 为 `null`（可能是首次执行，也可能是上次建单后尚未回写就崩溃），**必须先在远端搜索正文包含 `plan_key: <KEY>` 的已有 Issue**：
     - 查到则直接复用其编号并更新内容，**绝不新建第二条**；
     - 确认不存在时才执行创建。
3. **逐条即时回写与 `report()`**：每完成一条 Milestone 或 Issue 的同步，立即将真实 `external_issue_ref`（如 `#42` 或完整 URL）回写到本地 `issues-plan.json`，并同步调用 `report()` 记录进度。
4. **失败可安全恢复**：若同步到第 N 条时因网络限流或 Token 过期中断，修复环境后直接重跑或 `ResumeWorkflowRun`，已回写的条目自动跳过，未回写但远端已建的条目通过步骤 2 自动认领，彻底杜绝重复工单。

---

## 五、 确定性硬门禁规格（Gate 0 ~ Gate 3）

所有可由机器判定的校验下沉到 `scripts/validate_delivery_plan.py`（零 Token，经 `world.run` 执行）：

| 门禁 | 执行时机 | 确定性检查内容 |
| --- | --- | --- |
| **Gate 0：输入完备尺** | Phase 0 | 校验纳入本次排期的全部 `subsystems/<id>.manifest.json` 存在、状态为 `ready_for_assembly`，且引用的 `docs_root` 真实存在 |
| **Gate 1：DAG、锚点与粒度硬尺** | Phase 3 | 1. 校验 `issues-plan.json` 符合 Schema；<br>2. 拓扑排序校验 `depends_on` 严格无环且引用目标均存在，并输出 **`ready_frontier`** 与 **`critical_path`**；<br>3. **物理检查每一条 `docs_anchors`**：文件必须存在；若带 `#anchor`，校验目标 Markdown 存在对应标题或明确锚点；<br>4. **曳光弹与 AI 认知负载检查**：每个新子系统首波必须含 `steel_thread` 切片；拦截无 `split_waiver_reason` 的 `L/XL` 大单；校验每条 Issue 的 `acceptance_criteria`（含 `verify_type`）与 `verification_commands` 非空 |
| **Gate 2：并发写路径冲突尺** | Phase 3 | 计算同 Milestone 内不存在偏序依赖（可并发执行）的所有 Issue 对，检查其 `write_paths` 是否存在目录前缀重叠，并拒绝 `.` / `*` 等全仓通配符；发现重叠立即报错并列出冲突对 |
| **Gate 3：提单映射与 Manifest 尺** | Phase 6 | `plan_and_publish` 模式下校验本次波次全部 Issue 均已回写非空 `external_issue_ref`（无遗漏、无重复编号）；校验 `delivery-plan-manifest.json` 版本链、独立审查与 `ready_frontier` 摘要完整 |

---

## 六、 分阶段落地路线图（M0 → M3）

| 里程碑 | 交付目标 | 验收标准 |
| --- | --- | --- |
| **M0：契约定义** | 编写 `AGENTS.md` 与 3 份 Schema（`consistency-report`、`issues-plan`、`delivery-plan-manifest`） | Schema 自测通过，样例 JSON 校验无误 |
| **M1：确定性门禁与调度计算脚本** | 实现 `scripts/validate_delivery_plan.py`（Gate 0~3：DAG 环检测、`ready_frontier` 与关键路径计算、Markdown 锚点校验、SPIDR 粒度拦截、写路径前缀冲突检测）及单元测试 | `python3 scripts/test_delivery_gates.py -v` 全绿，准确拦截环依赖、失效锚点、未拆分大单与写冲突 |
| **M2：ZCode 工作流与角色** | 编写 4 个 `.zcode/agents/*.md` 与 `tools/workflow-kit/` 内联构建 `delivery-planner.dwf.ts` | `build.py --check` 零漂移；`plan_only` 模式端到端跑通并输出关键路径与就绪前沿 |
| **M3：真实平台幂等提单验收** | 在真实 GitHub 或 GitLab 测试仓库执行一次 `plan_and_publish`，并在中途模拟中断后重跑验证幂等性 | 全部 Milestone/Issues 准确建单、正文锚点正确、重跑零重复建单且 `external_issue_ref` 100% 回写 |
