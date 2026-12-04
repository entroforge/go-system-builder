# L4 Workflow Runtime

## 1. 职责

ZCode Workflow Runtime 负责动态工作流的 run 生命周期，包括编译、后台运行、停止、恢复、修订、缓存和重放。项目不维护第二套运行状态机。

一次 run 的终态只有：

- `completed`：脚本正常返回；
- `errored`：脚本自身失败，必须修改后 amend；
- `stopped`：可恢复的停止，原因包括 user、model、interrupted、provider；
- `superseded`：被 amend 替代，不可恢复。

## 2. Journal 与重放

Runtime 记录工作流步骤、子 Agent ask、世界读取和命令结果。Resume 重放已记录步骤，而不是重新执行全部工作。

这意味着：

- 已完成的子 Agent 调用不重复付费；
- 已记录的 `files.*`、`git.*` 和 `world.run` 结果按 journal 重放；
- 外部文件在停止期间发生变化时，应使用新 run 或 amend，而不是假设 resume 会重新读取；
- 中间结果必须及时 `report`，否则运行失败后只能从 journal 和产物重建。

## 3. 副作用分级与幂等

Journal 重放只保证“已记录的结果不重跑”，不保证副作用只发生一次。进程可能在命令执行后、结果记录前崩溃。工作流脚本必须把每类操作按副作用分级处理。

| 级别 | 操作 | 风险 | 处理 |
| --- | --- | --- | --- |
| 只读 | `files.*`、`git.status`、`git.log`、`git.diff`、测试、构建、lint | 无或幂等 | 直接重放或重跑 |
| 可逆写 | 子 Agent 写文件到 worktree、生成报告 | 可通过 git 恢复 | 允许重跑，重跑前清理上一次产物 |
| 不可重复 | `git worktree add`、`git merge`、`git commit`、`git push`、删除分支 | 重复执行会破坏状态 | 必须幂等化 |

### 3.1 幂等化规则

- **确定性幂等键**：用 REQ、TASK、轮次等输入派生的 ID，不用 `run.id` 或时间戳；
- **先检查再执行**：不可重复操作前先查询世界状态（`git worktree list`、`git log`、`git branch`），已done 则跳过；
- **完成标记**：操作后立即写入可查询的标记（Implementation Manifest 的 TASK 状态、git commit）；
- **移出循环**：不可重复操作放在单一顺序路径，不放在可重试的循环体内；
- **缺失当作未知**：恢复时若找不到完成标记，先查询实际状态，不假设未执行。

### 3.2 恢复检查

Resume 前确认有副作用的世界状态与 journal 一致。不一致时按未知处理：查询实际状态，决定跳过、重做或交人。

## 4. Resume、Amend、新 Run

| 操作 | 用途 | 是否保留缓存 |
| --- | --- | --- |
| `ResumeWorkflowRun` | 同一脚本的 stopped run | 是，重放 journal |
| `AmendWorkflow` | 修改脚本、prompt、模型或并发 | 导入未变步骤 |
| 新 Run | 新 REQ、工作流完成后的继续、需要重新读取外部世界 | 否，按 Manifest 接续 |

amend 时保持子 Agent 名称和未变 ask 字节稳定，才能命中缓存。调整轮次上限等控制流常量，不要把它们写进 ask 文本。amend 改变控制流或 prompt 时，产出的 Manifest 记录新 `workflow_version`。

## 5. 子 Agent 缓存

- 子 Agent 名称是缓存身份，必须在 run 内唯一；
- 同一责任的后续 ask 复用同一 Agent，保留上下文；
- 独立 item 使用包含 item ID 的新名称；
- 新一轮完整验证使用带轮次的新 Reviewer，避免旧结论锚定；
- 匿名 Agent 合法，但无法在 amend 中复用。

## 6. 世界读取与命令

`files.*`、`git.*` 和 `world.run` 结果会被记录。工作流脚本不能直接使用 `fs`、`process`、`fetch`、`Date.now` 或 `Math.random`；需要确定性 ID 时使用输入中的 REQ、TASK、Finding 和轮次。

`world.run` 的命令名必须是编译期字面量，动态值放入 args。非零退出码是正常返回值，不是异常。

## 7. Phase、Report 与 Artifact

- `phase()` 标记工作流局部阶段，每个阶段至少包含一个 ask 或 world.run；
- `report()` 立即发布中间结果，失败时也能保留；
- `artifact.*` 发布用户保留的交付物；
- 最终 return 是给主 Agent 的紧凑交接，不重复 artifact 的全部内容。

## 8. 会话启动与审批边界

Agent 侧 `CreateSession` 创建的是 Desktop 可见会话，但工具只暴露 `project`、`prompt`、`model` 等参数，不暴露 `mode` / `permissionMode`；未传模式时由 app-control 回退为 `build`。

因此本项目采用以下默认约定：

- 继续使用 `CreateSession` 的默认模式，不切换为 yolo，也不使用 CLI headless 绕行；
- 工作流首次启动或遇到权限确认时，由用户直接审批；
- 审批后工作流按原形态继续执行，不把权限配置写进 skill、persona 或工作流脚本；
- 不把 `CreateSession` 描述为可预设权限的无人值守入口。

官方权限说明见[安全操作确认](https://zcode.z.ai/cn/docs/safety-confirm)。Desktop UI 的项目默认模式继承只适用于 UI/client 创建的会话，不改变上述 Agent 工具边界。

动态工作流的子 Agent 权限在**工作流启动时**从父会话派生：`plan` 会归一化为 `build`，其余模式直接继承；`agent()` 的 persona 参数只支持 `system`、`model`、`budget`，不支持单独设置权限模式。因此，当 `CreateSession` 以默认 `build` 模式启动后，工作流内的子 Agent 也会是 `build`，执行写文件或命令时继续请求审批。

若希望子 Agent 不再逐次审批，必须先把**父会话**切换为 `guarded` 或 `yolo`，再启动新的工作流 run。已经启动的 run 使用启动时记录的 `subagentPermissionMode`，随后切换父会话模式不会自动改写该 run。

推荐操作流程：

1. 用户在目标项目的 Desktop UI 中创建会话，并选择“自主模式”或“完全访问”；
2. 用户把该会话 ID 交给 orchestrator；
3. orchestrator 使用 `SendToSession` 将工作流指令发送到该会话，而不是再用 `CreateSession` 新建默认 `build` 会话；
4. 工作流在该会话内启动，子 Agent 继承用户预设的权限模式。

## 9. 作者约束

- 不嵌套工作流；
- 不在 fan-out callback 中放置 hole；
- 不创建无名循环；
- 不把整份文件内容塞进 prompt；
- 不让子 Agent 代替可判定的 `world.run` 检查；
- 不为未知拓扑提前猜测，必要时使用 tail hole；
- 不可重复副作用必须幂等化。
