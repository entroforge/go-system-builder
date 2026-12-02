# L3 停顿与恢复

## 1. 停顿类型

| 类型 | 平台机制 | 适用场景 | 恢复方式 |
| --- | --- | --- | --- |
| 人工决策停顿 | Subagent escalation | REQ 锁定、修复审批、Human Release、阻塞性业务选择 | 主会话向人提问，`ResolveWorkflowQuestion` 回答 |
| 用户主动停止 | Workflow stopped | 用户暂停、改天继续、资源或成本控制 | `ResumeWorkflowRun` |
| Provider 停止 | Workflow stopped，reason=provider | 鉴权、额度、模型不可用 | 修复原因后 `ResumeWorkflowRun` |
| 进程中断 | Workflow stopped，reason=interrupted | ZCode 退出、机器重启 | `ResumeWorkflowRun` |
| 脚本错误 | Workflow errored | 类型错误、未捕获异常、artifact 失败 | 修改脚本后 `AmendWorkflow` |
| 拓扑未知 | Hole | 下一局部阶段结构必须由前序发现决定 | 主会话写 body，`FillWorkflowHole` |
| Readiness 失败 | Workflow 返回 `blocked` | 适用工作流、产物、基线或开工资格缺失 | 完成前置后重新运行 Readiness Gate |

人工审批使用 escalation，不使用 hole。

## 2. 人工闸口

需要人决定时，承担该责任的子 Agent escalation 到主会话。只有该子 Agent 暂停，其他独立工作继续。主会话：

1. 读取问题、证据和影响；
2. 使用 `AskUserQuestion` 或普通对话向人提问；
3. 得到明确决定后 `ResolveWorkflowQuestion`；
4. 子 Agent 的原 ask 返回决定文本并继续。

Persona 必须明确：遇到不可能通过的检查、相互冲突的指令或只有用户知道的事实时，升级而不是伪造结果。

### 2.1 Escalation 治理

escalation 没有超时，会无限等待。为避免长期挂起：

- 每个 escalation 带责任人、期望响应时间和影响范围；
- 主会话在期望时间后提醒用户；
- 人可以预先委托某类决定（例如低风险 RepairContract），委托记录在 Readiness Decision 或 Implementation Manifest 中，子 Agent 按委托继续；
- 沉默、超时和旧授权都不构成批准；
- 同一个 ask 最多三次 escalation，第四次要求子 Agent 自行判断并如实记录。

## 3. Hole 治理

hole 允许主会话在运行时编写后续工作流代码，等于拓扑可被模型动态改变。为防止它绕过蓝图定义的契约：

- hole 只用于拓扑未知，不用于跳过完成契约、Readiness Gate、审查或人工闸口；
- Readiness Gate 和 Human Release 之前不允许 hole；
- hole 的 body 必须仍满足所在工作流的完成契约：只能增加局部阶段，不能改变输出契约和覆盖关注点；
- 填充前主会话必须说明为什么不能预先写、影响哪些关注点、是否需要新的 Reviewer；
- 每次填充记录到 run 的 report 和对应 Manifest，作为审计轨迹；
- hole 不能出现在 fan-out callback 中。

## 4. 局部阶段 Checkpoint

每次局部阶段交接保存确定性产物：

- Requirement Design：REQ、设计、契约、TASK、审查报告、`design-manifest.json`；
- Implementation：TASK Result、集成记录、Verify 报告、Finding、RepairContract、Targeted 结果、Accept & Audit / Human Release 材料；
- 每个 Finding 一落地就 `report`；
- 每个局部阶段的关键产物使用 `artifact.file` 或 `artifact.markdown` 发布。

Checkpoint 是工程产物，不是自定义 Runtime。单次运行进度由 ZCode journal 管理。

## 5. Resume、Amend 与新 Run

| 操作 | 用途 | 是否保留缓存 |
| --- | --- | --- |
| `ResumeWorkflowRun` | 同一脚本的 stopped run | 是，重放 journal |
| `AmendWorkflow` | 修改脚本、prompt、模型或并发 | 导入未变步骤 |
| 新 Run | 新 REQ、工作流完成后的继续、需要重新读取外部世界 | 否，按 Manifest 接续 |

恢复前的检查清单：

1. 当前 run 是 stopped、errored 还是 waiting question；
2. 已发布 artifact 和正式文件是否完整；
3. 是否有未回答 escalation 或未填充 hole；
4. 是否需要改脚本，还是只需 resume；
5. 恢复后是否会产生重复派发、重复合并或重复报告；
6. 有副作用的世界状态是否与 journal 一致，见 [L4 Workflow Runtime](../l4-mechanisms/L4-workflow-runtime.md)；
7. 人工决定是否真实存在。

## 6. 缓存友好规则

- 子 Agent 名称包含稳定责任 ID；
- 同一修复轮的 Builder/Investigator 复用同一 Agent；
- 新一轮 Verify 使用带轮次的新 Reviewer；
- ask 传路径和结构化结果，不传整份文件；
- 轮次上限等可调常量放在控制流，不写进 ask；
- 不把 `run.id` 写入 ask、persona 或 `world.run` 参数；
- 中间 Finding 即时 `report`，不要只放在内存数组末尾返回。

## 7. 跨工作流恢复

Program Design 完成后，Requirement Design 通过 `program-manifest.json` 开始；Requirement Design 完成后，Implementation 通过 `design-manifest.json` 开始。Implementation 停止后，同一 run 直接 resume；如果已经结束并新建 run，则读取 `implementation-manifest.json` 和正式报告重建当前责任。

所有工作流不共享 journal，也不互相 resume。跨工作流恢复只读取 Manifest，不恢复其他工作流的 run。
