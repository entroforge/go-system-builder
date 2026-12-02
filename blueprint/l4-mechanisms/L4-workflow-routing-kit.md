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

`WorkflowId` 包含 Program 场景工作流、`requirement_design` 和 `implementation`。跨工作流路由必须通过 `targetWorkflow` 明确目标。

### RouteKind

| 路由 | 目标局部阶段或工作流 | 用途 |
| --- | --- | --- |
| `continue` | `to` 指定或当前局部阶段 | 正常推进 |
| `revise` | `to` 指定 | 作者—审查修订 |
| `investigate` | Implementation / Investigate | 实现缺陷调查 |
| `repair` | Implementation / Repair | 执行修复合同 |
| `reverify` | Implementation / Verify | 修复后完整验证 |
| `reaccept` | Implementation / Accept & Audit | 验收或审计驳回 |
| `return_to_design` | `targetWorkflow` 指向具体 Program 场景或 Requirement Design | 跨工作流回退 |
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

`createDesignChangeRequest` 把设计缺陷转换为标准 DCR。DCR 必须包含 `target` 和 `impacted_req_ids`：

- `target: requirement`：重开 Requirement Design；
- `target: program`：按 `program_scenario` 重开对应 Program 场景，列出所有受影响 REQ，随后运行 Program Assembly。

```text
Implementation Finding
  -> return_to_design(targetWorkflow)
  -> DCR 落盘
  -> implementation-manifest.status = waiting_design
  -> 工作流返回
  -> 主会话决定重开哪个工作流
  -> target workflow 消费 DCR
  -> 新 Program Manifest 或 Design Manifest
  -> Implementation 影响分析与重验证
```

DCR 包含来源工作流、来源局部阶段、Finding、证据、当前基线 Manifest 版本、target、`program_scenario`、受影响 REQ、影响范围和期望结果。

`revalidationScope` 根据变更领域给出最小重新验证局部阶段：

- `evidence → Accept & Audit`
- `contract/task → Build + Verify`
- `requirement/architecture → Build + Verify + Accept & Audit`

最终范围仍由工作流和 Reviewer 根据实际影响确认。

## 8. Checkpoint 与 Report

- 每次路由变化立即 `report`；
- DCR、RepairContract、Targeted 和 Verify 报告写正式路径；
- board 只是 report 的投影；
- return 区分 `complete`、`waiting_design`、`waiting_human`、`blocked`；
- 不把 `waiting_design` 或 `blocked` 写成完成。

## 9. 如何铺开到 L3

1. 每个工作流定义 `executePhase(phase, route)`；
2. 局部阶段只返回 `PhaseOutcome`，不自行决定跨工作流跳转；
3. 所有 Finding 先分类，再进入统一路由；
4. 设计缺陷按 target 分别走 Program Design 或 Requirement Design，普通实现缺陷走 Investigate/Repair；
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
