# L4 Workflow Routing Kit

## 1. 目的

Workflow Routing Kit 把 L3 的返工、修复和跨工作流回退抽象为可复用的动态工作流作者工具。它解决：

1. 多条回环链路使用同一套局部阶段路由语义；
2. 循环有明确上限、计数和逃逸结果；
3. 跨工作流回退使用统一 DCR，不直接修改设计或嵌套调用工作流。

Kit 是作者阶段工具，不是运行时 CLI、Hook 或第二套状态机。运行状态由 ZCode journal 和正式产物表达。

## 2. 平台约束与实现方式

ZCode 动态工作流不支持 `import`、`export`、Node API 或嵌套工作流。Kit 采用“纯核心 + 代码生成”：

```text
route-core.ts --去掉 export--> route-kit.ts
                                      |
                                      +--> 与工作流 body 拼接 --> .dwf.ts
```

- `route-core.ts` 可被 Node 直接测试；
- `route-kit.ts` 是可内联片段；
- `build.mjs` 只做构建期拼接和漂移校验；
- 目标项目不需要安装或运行 Kit。

工具位置：[tools/workflow-kit](../../tools/workflow-kit/README.md)。

## 3. 路由模型

`WorkflowId` 覆盖设计层专精工作流（如 `agentic-ui-system`、`agentic-admin-spec`、`agentic-delivery-planner`）与执行层单 Issue 工作流。跨工作流路由必须通过 `targetWorkflow` 明确目标。

### RouteKind

| 路由 | 目标局部阶段或工作流 | 用途 |
| --- | --- | --- |
| `continue` | `to` 指定或当前局部阶段 | 正常推进 |
| `revise` | `to` 指定 | 设计层作者—审查修订 |
| `investigate` | 执行层只读 Investigator（2 轮熔断触发） | 实现缺陷根因调查 |
| `repair` | 执行层 Builder 同分支修复 | 执行现场包或修复契约 |
| `reverify` | 执行层局部黑盒验收 / PR 全量 CI | 修复后重验 |
| `reaccept` | 执行层 T4 高危专项复核 | 高危审计驳回重做 |
| `return_to_design` | `targetWorkflow` 指向具体公共基线或子系统设计工作流 | 跨层回退设计 |
| `wait_human` | 无 | 人工决定 |
| `blocked` | 无 | 无法安全继续 |
| `complete` | 无 | 正常结束 |

术语映射以 [L3 术语表](../l3-workflows/README.md#1-术语)为准。当前代码原型中的 `fresh_s7`、`StageId`、`StageOutcome` 是迁移前名称；蓝图语义统一对应 `reverify`、`Phase`、`PhaseOutcome`。实现迁移时应同步改名，但不得恢复全局阶段游标。

### Finding 分类

- `implementation_defect → investigate`
- `design_defect → return_to_design(target=requirement_design)`
- `program_defect → return_to_design(target=program scenario workflow)`
- `requirement_change → wait_human`
- `environment_blocker → blocked`
- `acceptance_gap → reaccept`
- `false_positive → continue`

分类是路由输入，不是终态。Finding 仍保留证据、影响范围和来源局部阶段。

## 4. Phase Outcome

每个局部阶段返回统一结构：

```ts
interface PhaseOutcome<T = unknown> {
  phase: string;
  status: "ready" | "needs_route" | "waiting_human" | "blocked" | "complete";
  route: Route;
  data?: T;
  artifacts: string[];
  findings: Finding[];
  evidence: string[];
}
```

工作流正文负责执行局部阶段，Kit 负责把结果转成下一路由。`phase` 是工作流内部标签，不是全局阶段游标。当前代码原型使用 `StageOutcome` 命名，语义相同。

## 5. 有界循环

`applyRoute` 为不同循环维护独立计数：

- `review`
- `investigation`
- `repair`
- `reverify`
- `reaccept`

每次路由先计数，再检查上限。超限时返回：

```ts
{
  allowed: false,
  exhausted: true,
  route: { kind: "blocked", reason: "..." }
}
```

默认上限：

- 审查修订 3 轮；
- 调查 3 轮；
- 修复 3 轮；
- 完整 Verify 5 轮；
- Accept & Audit 驳回重做 2 轮。

上限是控制流常量，不写进子 Agent ask。

## 6. 驱动循环模式

```ts
let route = initialRoute();
let counter = initialLoopCounter();

while (!isTerminalRoute(route) && !isCrossWorkflowRoute(route) && !isHumanRoute(route)) {
  const applied = applyRoute(counter, route, DEFAULT_LOOP_POLICY);
  counter = applied.counter;
  route = applied.route;
  if (!applied.allowed) break;

  report({ route: routeSummary(route) });
  const phase = nextPhase(route);
  if (phase === undefined) break;

  const outcome = await executePhase(phase, route);
  route = outcome.route;
}
```

`executePhase` 由具体 L3 工作流实现，负责 Agent 派发、`world.run` 检查和产物写入。Kit 不代替专业判断。

## 7. 跨工作流回退

`createDesignChangeRequest` 把上游设计缺陷转换为标准变更说明 / DCR，明确 `target`（`subsystem` 或 `foundation`）与受影响的 `plan_key` 列表：

- `target: subsystem`：回退对应子系统设计工作流（如 `agentic-admin-spec`）修订；
- `target: foundation`：回退公共技术基线或 `agentic-ui-system` 修订，随后由 `agentic-delivery-planner` 幂等刷新受影响 Issue 锚点。

```text
执行层发现上游设计冲突
  -> return_to_design(targetWorkflow)
  -> DCR 落盘且受影响 Issue 标记 blocked::design
  -> 工作流返回
  -> 对应设计层工作流修订资产目录
  -> delivery-planner 按 plan_key 刷新 Issue 锚点
  -> 原 PR 分支恢复修复并重跑两层黑盒验证
```

## 8. Checkpoint 与 Report

- 每次路由变化立即 `report`；
- DCR、现场证据包与修复契约写正式路径；
- board 只是 report 的投影；
- return 区分 `complete`、`waiting_design`、`waiting_human`、`blocked`；
- 不把 `waiting_design` 或 `blocked` 写成完成。

## 9. 如何铺开到 L3

1. 每个工作流定义 `executePhase(phase, route)`；
2. 局部阶段只返回 `PhaseOutcome`，不自行决定跨工作流跳转；
3. 所有 Finding 先分类，再进入统一路由；
4. 上游设计缺陷按 target 回退公共基线或对应子系统设计工作流，普通实现缺陷留在执行层直连修复与 2 轮 Investigator 熔断回路；
5. Human Release 驳回根据类型路由到 Investigate、Accept & Audit 或 DCR；
6. 每条链路复用同一份 `DEFAULT_LOOP_POLICY` 或显式覆盖；
7. 新回环先写路由测试，再接入工作流。

## 10. 边界

- Kit 不证明 Finding 真实，Confirmer 和 `world.run` 仍负责证据；
- Kit 不替代人工决定；
- Kit 不保存跨运行状态；
- Kit 不支持运行时动态导入；
- Kit 不自动恢复旧 run，resume/amend 由 ZCode Workflow Runtime 处理；
- Kit 不恢复 S0–S11 全局阶段游标。
