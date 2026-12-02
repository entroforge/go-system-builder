# L4 Subagent Persona 与 Assignment

## 1. 角色与责任分离

角色文件定义稳定专业边界，Assignment 定义本次具体责任。

### 1.1 角色文件的双重身份

`.zcode/agents/<role>.md` 同时服务两个消费者，结构必须分工明确：

| 部分 | 内容 | 消费者 |
| --- | --- | --- |
| frontmatter | `name`、`description`、`tools`、`disallowedTools` 等 | ZCode 平台的 subagent 定义 |
| 正文 | Mission、边界、Forbidden Actions、Output Contract、Stop Conditions | 工作流 `agent()` 的 system persona |

动态工作流的 `agent()` 不能直接引用平台 subagent 定义，只能接受字符串 persona。工作流脚本读取角色文件后必须剥离 frontmatter，只把正文传入 `agent(name, persona)`。frontmatter 中的工具限制对工作流内创建的 Agent 不生效，因此正文必须重复声明关键边界。

### 1.2 创建子 Agent 的步骤

1. `files.read` 读取 `.zcode/agents/<role>.md`，剥离 frontmatter；
2. 将正文作为 system persona；
3. 在 ask 中给出 Assignment 的精确路径、责任、写范围和完成条件；
4. 对 Reviewer、Investigator、Auditor、Readiness Verifier 追加独立审查约束。

角色名称不能替代责任，Agent 名称也不能证明某个问卷或产物属于该 Agent。

## 2. Assignment 最小结构

```ts
interface Assignment {
  id: string;
  role: string;
  responsibility: string;
  inputs: string[];
  outputs: string[];
  forbidden: string[];
  dependsOn: string[];
  doneWhen: string[];
}
```

Ask 只传路径和结构化事实。子 Agent 使用自己的 Read、Bash 等工具读取材料，避免主工作流重复携带大文件。

## 3. 工具边界

动态工作流的子 Agent 默认共享平台工具能力，角色文件中的权限说明首先是一种工程契约。首期不依赖 Hook 做路径硬拦截，因此 persona 和 Assignment 必须明确：

- Builder 只能写分配给自己的 worktree 和私有产物；
- Reviewer 只能写审查答卷，不能修改被审对象；
- Investigator 对产品只读；
- Release Auditor 不修改产品代码，也不执行发布；
- 所有角色不能嵌套创建 Agent 或工作流。

后续若实际运行证明软约束不足，再评估引入 Hook 或工具 ACL，不在首期预先增加机制。

## 4. 独立性

- Verify Design Package 的两个 Document Verifier 必须是不同上下文；
- Verify Reviewer 不能参与实现；
- Finding Confirmer 不能是原 Reviewer；
- Repair Targeted Verifier 不能是修复作者；
- Readiness Verifier 不能是本 REQ 的 Architect 或任何设计作者；
- 修订后的最终审查使用 Fresh Reviewer。

独立性记录在 Manifest 的 `reviewer_assignment` 字段，供 Readiness Verifier 和后续审计核对。

独立性由工作流派发拓扑和 persona 共同保证，不依赖平台 Team 名称。

## 5. 命名

名称应稳定、唯一、用户可读，并包含责任 ID。例如：

- `设计·REQ-042`
- `后端构建·TASK-042-01`
- `Verify-r1·QA-MODULE-CODE`
- `Investigate-r1·HYP-03`
- `Repair-r1·修复·TASK-042-01`

稳定名称支持 amend 缓存；轮次和 item ID 防止重名。

## 6. Escalation

每个子 Agent 都可以对阻塞问题 escalation。Persona 必须明确：遇到不可能通过的检查、冲突指令或只有用户知道的事实时，升级而不是伪造结论。详细流程见 [Escalation](L4-escalation-human-gate.md)。
