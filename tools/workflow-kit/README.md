# Workflow Kit

L4 的动态工作流编排工具。它不是运行时 CLI，也不是 Hook，而是一套**作者阶段工具**：把路由、有界循环、阶段 Outcome 和 Design Change Request 封装成可内联代码片段，供 `.dwf.ts` 使用。

ZCode 动态工作流不支持 `import`、`export` 或嵌套工作流，因此本工具采用：

1. `route-core.ts`：可测试的纯 TypeScript 核心；
2. `build.mjs`：去掉 `export`，生成可内联的 `route-kit.ts`；
3. `body.ts`：工作流正文，只使用 facade 全局 API；
4. 生成后的 `.dwf.ts`：核心片段 + 正文，可交给 ZCode 编译器。

## 文件

```text
tools/workflow-kit/
  route-core.ts                 # 路由、循环计数、DCR、重验证范围
  route-kit.ts                  # 自动生成的内联片段
  facade.d.ts                   # 本地类型检查用的最小 facade
  build.mjs                     # 生成器
  test/route-core.test.ts       # Node 原生测试
  examples/route-loop.body.ts   # 工作流正文示例
  examples/route-loop.dwf.ts    # 生成的完整示例
  examples/demo-findings.json   # 示例输入
```

## 使用

修改正文后重新生成：

```bash
node tools/workflow-kit/build.mjs \
  tools/workflow-kit/examples/route-loop.body.ts \
  tools/workflow-kit/examples/route-loop.dwf.ts
```

校验生成物没有漂移：

```bash
node tools/workflow-kit/build.mjs \
  tools/workflow-kit/examples/route-loop.body.ts \
  tools/workflow-kit/examples/route-loop.dwf.ts \
  --check
```

运行核心测试：

```bash
node --experimental-strip-types --test tools/workflow-kit/test/route-core.test.ts
```

## 路由

`RouteKind` 覆盖：

- `continue`
- `revise`
- `investigate`
- `repair`
- `fresh_s7`
- `reaccept`
- `return_to_design`
- `wait_human`
- `blocked`
- `complete`

`routeForFinding` 根据 Finding 分类选择路由；`applyRoute` 推进对应循环计数并在超过上限时返回 `blocked`；`nextStage` 把路由映射到下一阶段。`program_defect` 与 `design_defect` 都进入 `return_to_design`，但分别按 `program_scenario` 指向具体 Program 场景工作流和 `requirement_design`。

## 跨工作流回退

`createDesignChangeRequest` 生成标准 DCR，包含 `target`、`program_scenario` 和 `impacted_req_ids`。实现工作流只需把 DCR 写入正式路径并返回 `waiting_design`，不直接调用设计工作流。`target: requirement` 重开单个 REQ 设计；`target: program` 按场景重开对应 Program 工作流，再运行 Program Assembly，并列出所有受影响 REQ。设计工作流消费 DCR 后生成新 Manifest，实现工作流再按 `revalidationScope` 重做受影响阶段。

## 边界

- Kit 不保存运行状态，状态由 ZCode journal 和正式产物表达；
- Kit 不直接调用 Agent、`world.run` 或 artifact，这些由工作流正文完成；
- Kit 不替代专业判断，只固定路由语义和循环上限；
- Kit 不是 runtime CLI，目标项目不需要安装或执行它。
