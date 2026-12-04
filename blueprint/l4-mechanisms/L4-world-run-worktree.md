# L4 world.run 与 Git Worktree

## 1. world.run 职责

`world.run` 执行真实命令并返回：

```ts
interface WorldRunResult {
  exitCode: number;
  stdout: string;
  stderr: string;
}
```

非零退出码是正常结果，工作流读取它并决定下一步；只有 spawn 失败、超时或输出超限才 reject。

命令名必须是编译期字面量，动态路径、参数和轮次放入 args。工作流确认窗口会展示实际命令集合。

## 2. 检查分层

### 快速层

每轮修复或每个 TASK 的自检，运行时间短，用于驱动循环。例如项目已有的单元测试、类型检查或单文件检查。

### 强检查层

修复通过后或新一轮 Verify 前运行，覆盖受影响模块和整个项目，决定是否可以进入下一局部阶段。

### 最终验收层

Accept & Audit / Human Release 前运行项目文档中声称的最强检查，不能用快速层替代。

具体命令从目标仓库的 README、Makefile、`package.json`、`go.mod` 或 CI 配置中发现，不凭习惯硬编码。

## 3. 命令支持边界

工作流脚本通过固定命令字面量支持常见工具，例如：

- `git`
- `npm`
- `go`
- `make`
- `cargo`
- `python`

Manifest 只保存检查类型和参数，不保存任意 Shell 字符串。动态拼出未审核命令会绕过确认窗口，也不利于重放，因此首期不支持。

## 4. Git Worktree

ZCode 子 Agent 不承诺原生 worktree。实现工作流使用 `world.run("git", ...)` 显式管理：

1. 为 Builder 创建独立 worktree 和分支；
2. 子 Agent 在分配的 worktree 中读写和自检；
3. 工作流检查结果后串行集成；
4. 集成失败保留 checkpoint 和现场；
5. 成功后清理临时 worktree。

并行 Builder 的写入范围必须不相交。工作流不多个并发 merge 同一基线。

## 5. 失败与恢复

- 非零检查结果交回同一 Builder，附真实 stderr；
- 超时作为环境失败处理，不伪造通过；
- 合并冲突保留分支和结果，交主会话或 Architect 判断；
- 已完成集成不重复执行；
- 清理是资源后继，不撤销已接受的专业交付。

## 6. 首期不引入的内容

- 不提供自定义检查 CLI；
- 不使用 Hook 运行重型测试；
- 不维护第二套执行状态机；
- 不让子 Agent 的“测试通过”替代工作流亲自运行关键命令。
