# L4 Escalation 与人工闸口

## 1. 用途

Escalation 是子 Agent 在运行中向主会话提出阻塞问题的原生机制。它适合只有用户或运行所有者才能回答的实时决策，例如：

- 子系统演进范围锁定或上游设计冲突（DCR）裁决；
- 公共基线（Class C）破坏性变更确认；
- 两个业务方向无法从现有基线判断；
- 检查不可能通过，继续重试没有意义；
- T4 高危变更的合并与发布授权。

Escalation 不用于普通技术选择，也不用于代替可判定的 `world.run` 检查。对于可离线审阅的批量外部写操作（例如 `agentic-delivery-planner` 的远端提单），优先采用 **Terraform 式 Plan / Apply**（工作流在 Plan 阶段产出预览后干净退出，人工审阅满意后再执行单行零 Token `--apply` 命令），避免让工作流会话长期挂起等待。

## 2. 流程

1. 子 Agent 在 ask 中 escalation，附上问题、证据和影响；
2. 只有该子 Agent 暂停，其他独立工作继续；
3. 主会话收到通知，读取 run 和 pending question；
4. 主会话向用户提问；
5. 得到明确决定后调用 `ResolveWorkflowQuestion`；
6. 决定文本成为该子 Agent ask 的结果，工作流继续。

如果通知未到达，可通过 `GetWorkflowRun` 的 `pendingQuestions` 检查。

## 3. 人工闸口规则

- 草稿、沉默、Agent 建议和旧授权都不构成新决定；
- 同一决定不重复索取确认；
- 不把 Git 身份或文件元数据当作人工授权；
- 发布授权只记录决定，不自动执行发布；
- 需要改变脚本本身时使用 amend，不用 escalation 回答。

## 4. Persona 要求

角色 persona 必须明确：

> 如果检查不可能通过、指令相互矛盾，或决定超出你的授权，escalate 并如实说明，不要伪造结果或绕过检查。

同一个 ask 最多三次 escalation；第四次会作为普通结果要求子 Agent 自行判断。因此主会话必须及时处理问题，不能长期挂起。escalation 的责任人、期望响应时间和委托规则见 [L3 停顿恢复](L4-pause-resume.md#21-escalation-治理)。

## 5. 与 Hole 的区别

| 机制 | 缺少的是什么 |
| --- | --- |
| Escalation | 只有用户能提供的答案或决定 |
| Hole | 主 Agent 根据前序发现编写的后续工作流代码 |

人工审批使用 escalation（或 Plan/Apply 离线审阅）；hole 只用于真正未知的工作流拓扑。
