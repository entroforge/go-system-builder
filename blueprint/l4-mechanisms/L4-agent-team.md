# L4 Agent Team 组织、Skill 挂载与跨会话协作契约

## 1. Team 的本质：按需编排的责任组合

ZCode 动态工作流中的 Team 是一组**角色抽象、Assignment 契约、必读 Skill 与独立会话上下文**的组合，而非预先创建的常驻组织。工作流在需要时按职责拉起子 Agent，加载对应 Persona 与挂载 Skill，并交付边界明确的 Assignment。

一次完整的 Team 协作由六个要素构成：

- **Role（角色抽象）**：定义稳定的专业能力、读写权限边界与必读 Skill 清单；
- **Mounted Skills（强制挂载规范）**：承载单一职责的高密度工程规则（命名、目录、索引、验收、排障），保证所有同角色会话遵循统一标准；
- **Assignment（本次责任契约）**：声明本次具体目标、精确输入路径、允许输出路径、禁止区与完成条件；
- **Context（独立会话上下文）**：按角色与轮次隔离的执行上下文；
- **Artifact（真实产物）**：写入仓库或报告系统的结构化文件，作为下游唯一事实输入；
- **Deterministic Gate（零 Token 门禁）**：用 `world.run` 确定性脚本校核所有可机验边界，与 Persona 和 Skill 形成三层守门闭环。

## 2. 全域角色抽象目录（设计层与执行层）

| 角色抽象 | 所属层与工作流 | 核心职责与正式产物 | 必读挂载 Skill 与读写边界 |
| --- | --- | --- | --- |
| **子系统架构/设计角色** | 设计层（`agentic-ui-system`、`agentic-admin-spec` 等） | 视觉 Tokens、组件库、子系统 `SPEC.md`、图表与六态原型 | 仅写所属资产目录；不替独立审计员写结论 |
| **设计层独立审查员 / `delivery-auditor`** | 设计层（各设计套件、`agentic-delivery-planner`） | 跨文档一致性审计（如 16 条审计、C1–C8）、交付计划独立终审 | **全仓库只读**；Phase 3 终审与 Phase 1 审计使用全新独立上下文 |
| **`delivery-planner`** | 设计层（`agentic-delivery-planner`） | 演进路线图与无环 `issues-plan.json`（由脚本派生处方并渲染 5 区块 Issue） | 仅写 `docs/03-delivery-plan/`；严禁修改上游设计文档，不删已发布 `plan_key` |
| **Builder（开发）** | 执行层（单 Issue 执行工作流） | 按 Issue 5 区块正文与 `docs_anchors` 实现代码、通过静态底线、响应现场包/修复契约原地修复 | 强制挂载 `slice-implementation`；**仅写 `write_paths`**，严禁修改 `tests/` 与 `docs/` |
| **E2E Tester（黑盒验收）** | 执行层（单 Issue 执行工作流） | 依据 Issue AC 与 `docs_anchors` 维护 `tests/` 与 `tests/FLOWS.md`，运行局部黑盒验收并直连发送 Evidence Pack | 强制挂载 `blackbox-test-governance`；**对业务代码严格只读，仅写 `tests/`** |
| **Investigator（只读根因调查）** | 执行层（卡壳/震荡按需拉起） | 结合内存失败轨迹、代码 diff 与 `docs_anchors` 穿透表象查根因，内存直返三轨裁决（`code_defect` / `test_defect` / `design_conflict`） | 强制挂载 `readonly-root-cause-investigation`；**全仓库只读、全新干净上下文** |
| **专项安全/迁移审计员** | 执行层（仅 `T4` 按需） | 鉴权越权、资金幂等、不可逆 DDL 迁移与回滚演练审计 | **全仓库只读**；输出审计结论供人工审批，不替人作合并决定 |

## 3. 三层守门与 Skill 强制挂载契约

为确保工程规范在长上下文与多并发会话中稳定生效，体系实行**“Role Persona + Mounted Skills + Deterministic Gates”**三层协同守门：

| 守门层 | 载体 | 职责与执行性质 |
| --- | --- | --- |
| **第一层：角色抽象（Persona）** | `.zcode/agents/<role>.md` | 锁定身份定位、读写目录边界、升级条件与**必读 Skill 清单** |
| **第二层：强制挂载 Skill** | `skills/<skill-name>/SKILL.md` | 承载细粒度、单一职责的操作规范（如命名规则、动线查表、防越界红线、现场包格式），由工作流在启动子 Agent 时显式注入必读要求 |
| **第三层：确定性脚本门禁** | `world.run` 校验脚本 | 硬性执行全部可判定约束（设计层 Gate 0–3；执行层 `write_paths` 白名单、`validate_test_suite.py`、只读沙盒 diff 校验），一票否决 |

### Persona 与 Skill 加载规范

工作流在调用 `agent()` 创建子会话时，遵循固定四步加载流程：
1. 读取 `.zcode/agents/<role>.md` 作为子 Agent 的 system persona；
2. 解析角色定义中声明的 `mandatory_skills` 列表，在首次 `ask` 头部要求子 Agent 按路径读取对应 Skill 规范作为硬约束；
3. 在 `ask` 主体传入本次 `Assignment` 的精确文件路径、责任边界与完成条件（传路径不塞整份大文件）；
4. 对所有只读角色（Reviewer / Auditor / Investigator / T4 审计员）追加“独立反驳、严禁修改任何文件、只输出结构化证据结论”约束，并在会话结束后以 `git status --porcelain` 核验零写入。

## 4. Assignment 契约

每次向子 Agent 派发任务必须提供结构完整的 Assignment：

```ts
interface Assignment {
  /** 稳定且唯一的本次责任 ID（如 CAT-03-build、CAT-03-e2e）。 */
  id: string;
  /** 角色定义文件路径（如 .zcode/agents/builder.md）。 */
  role: string;
  /** 本次强制挂载的 Skill 路径列表。 */
  mandatorySkills: string[];
  /** 本次具体责任说明。 */
  responsibility: string;
  /** 精确输入路径（docs_anchors、Issue 路径、现场包路径等）。 */
  inputs: string[];
  /** 允许写入的精确目录或文件路径。 */
  outputs: string[];
  /** 明确禁止触碰的目录与锁定产物。 */
  forbidden: string[];
  /** 前置依赖的 Assignment ID。 */
  dependsOn: string[];
  /** 可机验完成条件与对应 world.run 命令。 */
  doneWhen: string[];
}
```

## 5. ZCode 跨会话零文件内存直连契约（执行层专用）

在单 Issue 执行工作流中，`builder·<plan_key>` 与 `tester·<plan_key>` 作为两个常驻独立会话运行在同一个隔离 Worktree 中，由外层 `.dwf.ts` 以**零中间文件落盘的内存直传**驱动极速负反馈闭环，并遵守五项硬契约：

1. **权限物理正交与双轨防合谋**：Builder 仅能写 `write_paths`，Tester 仅能写 `tests/`。直连轮内允许每轮 ≤2 次轮内短澄清（追问复现细节、补 `data-testid` 或修造数夹具），但**严禁 Tester 听信 Builder 放宽任何业务断言**；仅当独立只读 Investigator 对照 `docs_anchors` 裁决 `verdict = "test_defect"` 时，才授权 Tester 修正业务断言。
2. **全内存高保真直传**：工作流在内存中直接把 Tester 的结构化失败诊断（含 `repro_command`、`expected`/`actual`）连同真实命令最后 40~60 行报错原文透传给 Builder，不写中间交接 JSON 文件；仅 Playwright 原生 `trace.zip`/截图保留磁盘路径按需读取。
3. **8 轮总预算 + 动态卡壳/震荡深潜**：外层 `.dwf.ts` 硬锁黑盒总预算 **8 轮**（静态自修不占预算）。只要失败在持续收敛，直连高速推进；一旦命中**同指纹连挂 2 次、连续 3 轮无进展或 A→B→A 历史指纹震荡**，立即拉起全新只读 `investigator·<plan_key>-r<N>` 穿透表象查根因。
4. **内存轨迹账本与终态留痕**：工作流在内存中维护轻量 `Trajectory Ledger` 并逐轮 `report()`（由 ZCode journal 原生持久化）；拉起 Investigator 时零损注入历史轨迹，退出时一次性渲染为 `delivery-summary.md`。
5. **设计冲突立即出逃**：任一方确认失败源于 `docs_anchors` 本身矛盾或不可实现，立即停止对话，上报工作流触发 DCR 流程（`blocked::design`）。

## 6. 独立性铁律

- **作者不自审**：设计作者不替自己签发审计结论；Builder 不得编写或修改用于验收自己代码的 `tests/` 黑盒用例。
- **审查上下文隔离**：设计层修订后的 Fresh Final Reviewer 不得复用初审上下文；`agentic-delivery-planner` Phase 3 终审 `delivery-auditor` 不得复用 Phase 1 审计上下文。
- **深潜调查上下文清零**：因卡壳或震荡拉起的 Investigator 必须使用全新干净会话，不继承 Builder 之前的排查假设，且全程只读。
- **人类保留最终裁决权**：系统边界、演进范围锁定、Plan → Apply 发布、Class C 破坏性基线变更、测试安全红线放行与 T4 高危合并审批始终由人拍板。

## 7. 子 Agent 命名与缓存友好规范

子 Agent 名称既面向用户展示，也是 ZCode `amend` 的缓存键，必须**稳定、唯一、可读、包含业务实体或 `plan_key`**：

| 场景 | 推荐命名格式 | 上下文策略 |
| --- | --- | --- |
| 设计层子系统设计 | `spec·<subsystem>` | 同一子系统修订复用，保留领域上下文 |
| 设计层初审 / 终审 | `audit-r1·<subsystem>` / `audit-final·<subsystem>` | 终审必须使用新名称以获得全新上下文 |
| 交付规划与审计 | `delivery-audit-p1` / `delivery-plan` / `delivery-audit-p3` | `p1` 与 `p3` 严格隔离 |
| 执行层开发与验收 | `builder·<plan_key>` / `tester·<plan_key>` | 单 Issue 周期内跨轮复用，保留修改意图与测试现场 |
| 执行层根因熔断 | `investigator·<plan_key>-r<N>` | 每次熔断拉起全新只读会话，避免锚定旧假设 |
| T4 高危专项审计 | `t4-audit·<plan_key>` | 全新只读上下文，不复用 Builder 会话 |

## 8. Team Ledger（工程产物索引）

工作流在运行报告中维护轻量 Team Ledger，记录本次运行的 Assignment ID、角色、挂载 Skill、输入输出路径、关键门禁结论与当前阻塞态。Ledger 仅作可观测与人工审计视图，不充当第二套调度状态机。
## 9. 理论依据与业界实践支撑

本机制的“角色抽象 + 必读 Skill 挂载 + 确定性门禁 + 上下文隔离”三层守门架构，直接对齐业界多智能体工程实践：

- **Skill 化团队规程与确定性约束优先**：[Claude Code 官方最佳实践](https://code.claude.com/docs/en/best-practices)明确区分确定性与非确定性指令，提出四条核心实践——把团队工程规程沉淀到 **Skills** 中按需加载、保持全局说明短小精悍、为 Agent 提供可执行的真实检查命令、以及用确定性 **Hooks / 权限规则 / 沙盒** 强制执行不可例外的硬边界，同时通过独立子智能体（Subagents）隔离上下文与控制成本。这直接对应本规范的 `Role Persona + Mounted Skills + world.run Deterministic Gate` 三层守门闭环与角色读写正交隔离。
- **关注点分片（Sectioning）与角色专精**：[Anthropic《Building Effective AI Agents》](https://www.anthropic.com/research/building-effective-agents)在 Parallelization（Sectioning）模式中指出，当复杂任务包含多个独立关注点时，将每个关注点交由各自聚焦的独立 LLM 会话处理，比塞在单一长会话里统筹所有约束的效果显著更好。这解释了为何本体系将 Builder、E2E Tester、Investigator 与设计层 Auditor 拆为独立角色会话，而非让一个全能会话既写代码又写测试又自审。
