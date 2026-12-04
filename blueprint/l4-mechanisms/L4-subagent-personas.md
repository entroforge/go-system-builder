# L4 Subagent Persona、Skill 挂载与跨会话直连

## 1. 角色与责任分离

角色文件定义稳定专业边界与必读 Skill，Assignment 定义本次具体责任。

### 1.1 角色文件的双重身份

`.zcode/agents/<role>.md` 同时服务两个消费者，结构必须分工明确：

| 部分 | 内容 | 消费者 |
| --- | --- | --- |
| frontmatter | `name`、`description`、`tools`、`disallowedTools` 等 | ZCode 平台的 subagent 定义 |
| 正文 | Mission、**必读挂载 Skill 清单**、读写边界、Forbidden Actions、Output Contract、Stop Conditions | 工作流 `agent()` 的 system persona |

动态工作流的 `agent()` 不能直接引用平台 subagent 定义，只能接受字符串 persona。工作流脚本读取角色文件后必须剥离 frontmatter，只把正文传入 `agent(name, persona)`。frontmatter 中的工具限制对工作流内创建的 Agent 不生效，因此正文必须重复声明关键边界。

### 1.2 创建子 Agent 的步骤

1. `files.read` 读取 `.zcode/agents/<role>.md`，剥离 frontmatter；
2. 将正文（含必读 Skill 挂载声明）作为 system persona；
3. 在 ask 中给出 Assignment 的精确路径、责任、写范围和完成条件；
4. 对设计层 Auditor/Reviewer 与执行层 Tester/Investigator 显式声明只读边界与独立上下文约束。

## 2. Skill 化治理与角色必读挂载（取代旧 `agent-protocol`）

过去将命名、目录、索引、防越界与测试策略堆在冗长的全局 `agent-protocol` 文档中，容易在长上下文里被 Agent 选择性忽略。现行机制要求：

- **规范全部拆解为高密度、单一职责的 Skill**：例如 `blackbox-test-governance`、`slice-implementation`、`readonly-root-cause-investigation` 等。
- **按角色抽象显式挂载为必读项**：每个角色文件在正文中声明其必须加载遵守的 Skill 列表，确保同职责的所有 Agent 遵循同一套工程约束。
- **软挂载配硬门禁**：Skill 中凡属机器可判定的规则（如禁工单号命名正则、`tests/FLOWS.md` 双向对齐、`write_paths` 目录白名单、禁删测/`.skip`），必须同步由 `world.run` 确定性脚本兜底拦截。

## 3. Assignment 最小结构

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

## 4. 读写边界与独立性

- **设计层**：作者写指定设计目录；独立 Auditor/Reviewer 严格只读（只输出报告或结构化结论），修订后终审使用全新上下文实例。
- **执行层**：
  - Builder 仅写 Issue 声明的 `write_paths` 业务目录与系统迁移，严禁修改 `tests/` 与 `docs/`；
  - E2E Tester 对业务代码只读，仅写 `tests/` 下的测试文件、夹具与 `tests/FLOWS.md`；
  - Investigator 全仓库只读，仅在 2 轮熔断时以全新干净上下文拉起；
  - 所有角色禁止嵌套创建工作流。

## 5. ZCode 跨会话直连协作边界（执行层 Builder ↔ Tester）

ZCode 支持不同会话之间直接对话。在执行层单 Issue 闭环中，允许 Builder 会话与 E2E Tester 会话在同一个 Worktree/分支内直连沟通，以保留双方完整上下文、加速定位与原地修复（维持 `1 Issue = 1 Branch = 1 PR`）。但直连必须遵守三条硬边界：

1. **权限硬隔离**：双方仅在各自写边界内操作，Tester 严禁在对话中被说服放宽或删减验收断言，Builder 严禁修改测试断言。
2. **结构化现场包驱动**：Tester 发起反馈必须附带 Fail-Fast 证据包（复现步骤、Trace/截图、控制台与失败 HTTP 报文、服务端时间窗日志、违背的 `AC-ID`）。
3. **2 轮熔断防乒乓**：针对同一失败连续 2 轮直连仍未通过时，Workflow 强制中止双人直连，拉起全新上下文的只读 Investigator 查透根因（若发现上游设计矛盾，立即中止并记录 DCR）。

## 6. 稳定命名

子 Agent 名称应稳定、唯一、可读，并包含版本或责任标识（支持 amend 缓存与独立性审计），例如：

- `跨子系统审计·v1.0.0`
- `交付拆单·v1.0.0`
- `计划审查-c1·v1.0.0`
- `切片实现·CAT-02`
- `黑盒验收·CAT-02`
- `根因调查-r1·CAT-02`

## 7. Escalation

每个子 Agent 都可以对超出授权的阻塞问题 escalation。Persona 必须明确：遇到不可能通过的检查、上游设计冲突或只有用户能裁决的业务取舍时，如实升级而不是伪造结论。详细流程见 [Escalation](L4-escalation-human-gate.md)。
