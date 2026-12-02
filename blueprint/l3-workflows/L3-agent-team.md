# L3 Agent Team 组织

## 1. Team 不是平台实体

ZCode 动态工作流中的 Team 是一组角色、责任和产物契约，不是需要预先创建的常驻队伍。工作流在需要时创建子 Agent，为其加载角色 persona，并交付一个边界明确的 Assignment。

一次 Team 协作由以下要素组成：

- **Role**：专业能力与工作边界；
- **Assignment**：本次具体责任、输入、输出和写范围；
- **Context**：独立子 Agent 会话；
- **Artifact**：可被下一责任消费的真实产物；
- **Review**：与作者分离的独立结论。

角色名称、启动顺序和 Agent 名称都不能单独标识责任；责任由 Assignment 决定。

## 2. 角色目录

| 角色 | 工作流 | 主要产物 | 独立性要求 |
| --- | --- | --- | --- |
| `solution-architect` | Program / Requirement Design | Project Charter、架构、共享契约、REQ 组合、REQ 设计、TASK、两类 Manifest | 不替 Reviewer 写结论 |
| `design-reviewer` | Program / Requirement Design | 项目级与 REQ 级设计审查答卷 | 未参与被审设计创作 |
| `contract-reviewer` | Program / Requirement Design | 共享契约与 REQ 契约审查答卷 | 未参与被审契约创作 |
| `document-verifier` | Program / Requirement Design | Program 审查与 Verify Design Package 两项独立审查 | 两个实例相互独立 |
| `readiness-verifier` | Requirement Design | 独立核对并签发 Readiness Decision | 不能是本 REQ 的 Architect 或设计作者 |
| `backend-builder` | Implementation | 后端实现、测试、Plan/Result | 不审自己的实现 |
| `frontend-builder` | Program / Implementation | 组件库交付、前端实现、测试、Plan/Result | 不审自己的实现 |
| `test-builder` | Program / Implementation | 组件库测试、测试基础设施、Targeted 复验 | Targeted 必须独立于修复作者 |
| `delivery-verifier` | Implementation | 符合性与完整性 Finding | 未参与实现 |
| `qa` | Implementation | 工程质量与风险 Finding | 未参与实现 |
| `e2e-tester` | Implementation | 真实行为证据 | 未参与实现 |
| `investigator` | Implementation | 因果模型与修复建议 | 对产品只读 |
| `release-auditor` | Implementation | 发布审计结论 | 不替人作发布决定 |

## 2.1 主会话的守门职责

守门分三层，只有一层是硬边界：

| 层 | 执行者 | 性质 | 作用 |
| --- | --- | --- | --- |
| 第一层 | 主会话 | persona 约束 | 以 Workflow Map 判断适用工作流和 Change Class，未就绪时不启动 Implementation |
| 第二层 | Implementation 脚本的 Readiness Gate phase | 脚本内硬检查 | 未就绪直接返回 `blocked`，不派发 Builder |
| 第三层 | Builder 接受 Assignment 时 | persona 约束 | 自检 TASK 是否在基线中、输入是否齐全 |

残余风险：主会话绕过工作流直接派 Agent 写代码的路径无法被脚本阻止。缓解：Verify 阶段的 Reviewer 检查实现是否有对应的 Implementation run，缺失则记录为流程 Finding。

主会话的职责边界：

- 以 Workflow Map 判断适用工作流和 Change Class，不能凭印象跳过；
- 在派发 Builder 前确认 Readiness Decision 有效且未 `stale`；
- 未就绪时返回精确前置工作流和缺失产物；
- 不替 Architect 补写设计，不替 Reviewer 补写结论，不替 Readiness Verifier 签发；
- 不把用户“先做一点”解释为绕过设计基线。

Builder 在接受 Assignment 时也必须自检：TASK 是否在基线中、角色/依赖/写范围是否一致、输入是否齐全。缺项时停止并返回主会话，不自行补文档或猜路径。

## 3. Assignment 契约

每个派发至少包含：

```ts
interface Assignment {
  /** 稳定且唯一的本次责任 ID。 */
  id: string;
  /** 角色定义路径。 */
  role: string;
  /** 本次责任，不是角色名称的重复。 */
  responsibility: string;
  /** 精确输入路径；传路径，不传整份文件内容。 */
  inputs: string[];
  /** 允许写入的正式产物和私有结果路径。 */
  outputs: string[];
  /** 明确禁止修改的锁定产物和他人输出。 */
  forbidden: string[];
  /** 依赖和其他 Assignment ID。 */
  dependsOn: string[];
  /** 完成条件与真实自检要求。 */
  doneWhen: string[];
}
```

工作流把 Assignment 的路径和约束写入 ask。子 Agent 自行读取材料，不要求主工作流把大文件内容塞进提示词。

## 4. Persona 加载

动态工作流的 `agent()` 不依赖平台 Team 配置。推荐模式是：

1. 工作流读取 `.zcode/agents/<role>.md`；
2. 以角色正文作为子 Agent 的 system persona；
3. 在 ask 中追加当前 Assignment 的精确路径、责任和边界；
4. 对 Reviewer 追加“独立审查、尝试反驳、不得修改被审对象”的约束。

角色文件提供稳定的专业边界，Assignment 提供本次具体事实。二者不能互相替代。

## 5. 独立性规则

- 实现者不能给自己的代码作独立 Verify 结论；
- Verify Design Package 的两个文档审查必须来自不同上下文；
- Repair 的 Targeted Verifier 不能是修复作者或集成者；
- Finding 的 Confirmer 不能是提出该 Finding 的 Reviewer；
- 修订后的最终审查使用未看过早期稿件的 Fresh Reviewer；
- 人保留需求价值、越权决策和发布授权。

## 6. 命名与缓存

子 Agent 名称对用户可见，也是 amend 缓存键。名称应稳定、唯一、可读，并包含责任 ID，例如：

- `设计·TASK-042`
- `后端构建·TASK-042-01`
- `Verify-r1·QA-MODULE-CODE`
- `Investigate-r1·HYP-03`
- `Repair-r1·修复·TASK-042-01`

同一责任的后续 ask 复用同一 Agent 以保留上下文；新一轮完整 Verify 使用带轮次的新 Reviewer，避免旧结论锚定。修订时保持名称和未变 ask 字节稳定，才能复用已完成工作。

## 7. Team Ledger

工作流不维护第二套平台执行状态，但会保存一份工程 Team Ledger，用于跨运行理解：

- Assignment ID、角色、责任和依赖；
- 输入输出路径；
- 作者、Reviewer、Confirmer 和最终结论；
- 状态、阻塞和下一责任。

Ledger 是产物索引，不是调度器，也不证明平台进程已经启动。
