# L3 Workflow（WF-E3）：T4 高危专项只读审计

本蓝图定义执行层按需触发的高危守门工作流——**T4 专项只读审计（`t4-security-audit` / WF-E3）**的设计理念、触发条件、只读审计状态机、四类高危风险检查清单与人工合并闸口交接规范。

## 1. 定位与设计理念

### 1.1 解决什么问题

对于常规 T1–T3 业务切片，静态底线加上两层真实黑盒测试已经足以提供高置信度质量保障；但对于极少数涉及**认证鉴权、资金支付、不可逆数据库迁移或破坏性 API** 的高危切片（`difficulty_tier == "T4"`），黑盒功能用例跑绿并不必然排除隐蔽的越权漏洞（IDOR）、并发扣款重入、大表锁表停机或无法回滚的 DDL 风险。这类高危变更必须在合并前引入**完全独立于开发会话的只读专项安全/迁移审计**，并向人类审批者提供可直接拍板的事实核查报告。

### 1.2 核心设计理念

1. **严格按需，T1–T3 零开销**：仅当 `issue-envelope.difficulty_tier == "T4"` 且平台原生 **CI-1 全绿** 后才触发，常规切片完全跳过，避免拖慢日常吞吐。
2. **上下文彻底隔离 + 全仓库只读**：拉起全新会话 `t4-audit·<plan_key>`，不继承 WF-E1 Builder 或 WF-E2 修复会话的任何历史假设；全程只读，严禁修改代码或测试。
3. **只做专业背书，绝不替人类签发合并批准**：审计结论以结构化 PR Review 评论发表；审计通过只代表“建议放行”，最终合并授权（人类闸口 #7）必须由人类工程负责人亲自点击 PR Approve。

## 2. 输入、输出与边界

| 维度 | 具体内容 |
| --- | --- |
| **触发事件** | PR 关联 Issue 的 `issue-envelope.difficulty_tier == "T4"`，且平台 **CI-1** 全部必需检查均已绿灯 |
| **前置输入** | 1. PR 完整 `git diff`（`base..HEAD`）、关联 Issue 的 `docs_anchors` 与 `risk_tags` 列表<br>2. 相关 `migrations/` SQL 脚本、鉴权/中间件配置、支付/状态机代码与黑盒测试覆盖清单<br>3. CI-1 全量黑盒测试通过报告 |
| **正式产出** | 1. 落盘并发表至 PR 的结构化 **T4 专项审计报告**（逐条列出检查项、精确代码行号证据、风险定级与 `PASS` / `REJECT` 结论）<br>2. 若 `PASS`：给 PR 打标 `t4-audit-passed` 并通知人类进入 **人类闸口 #7（PR Approval）**<br>3. 若 `REJECT`：在 PR 发起 `Request Changes` 并附带精确阻塞项清单，自动唤醒 **[WF-E2](L3-wf-pr-remediation.md)** 在原分支原地修复 |
| **明确不做（边界）** | 不修改任何仓库文件；不替代人类执行 PR Approve 或 Merge；不对非 T4 切片启动 |

## 3. 阶段编排与状态机

```mermaid
flowchart TB
    TRIG(["触发条件满足<br/>difficulty_tier == T4 且 CI-1 全绿"]) --> P0["Phase 0: 只读上下文初始化<br/>拉起全新只读会话 t4-audit·<plan_key>，读取 PR Diff、risk_tags 与 docs_anchors"]
    P0 --> P1["Phase 1: 按 risk_tags 执行四维专项深审<br/>security_auth / payment_money / data_migration / breaking_api"]
    P1 --> G["只读沙盒校验（git status 零写入）<br/>+ 审计报告结构完整性校核"]
    G --> DEC{"存在 BLOCKER 风险 ?"}
    DEC -->|"是（REJECT）"| REJ["发表 PR Request Changes 审计报告<br/>自动唤醒 WF-E2 原地修复（修复重过 CI-1 后重跑 WF-E3）"]
    DEC -->|"否（PASS）"| PASS["发表 PR 专项审计通过报告<br/>打标 t4-audit-passed → 移交人类闸口 #7（PR Approval）"]
```

## 4. 四类 `risk_tags` 专项深审清单

`t4-audit·<plan_key>` 依据 `issue-envelope.risk_tags` 逐项核查真实代码与 SQL，每条结论必须附带精确文件路径与行号证据（禁止空泛“看起来安全”）：

| `risk_tags` | 必查专项条目（任一缺失即 `BLOCKER`） |
| --- | --- |
| **`security_auth`** | 1. 所有新增/变更路由均显式挂载鉴权与权限中间件，无遗漏公开端点<br>2. 对象级访问强制校验租户/归属关系，无水平或垂直越权（IDOR）<br>3. 密码、令牌、密钥零硬编码，日志与错误响应对敏感字段脱敏<br>4. 具备对应 `401`/`403` 越权拒绝的黑盒实证用例 |
| **`payment_money`** | 1. 金额与费率一律使用精确整型（分）或定点数，严禁浮点数运算<br>2. 扣款、退款、状态变更接口具备幂等键与防重入锁/乐观锁保护<br>3. 账务流水与业务状态变更处于同一原子事务边界内，异常路径无资金悬挂 |
| **`data_migration`** | 1. 迁移文件采用时间戳前缀，杜绝并发编号冲突<br>2. 破坏性列改名、删列、改型严格遵循 **Expand-and-Contract（扩展-迁移-收缩）**三步兼容演进，不一次性破坏在线旧代码<br>3. 大表索引与字段变更避免长时间全表锁，提供明确的回滚方案或补偿脚本并在样本库实测 |
| **`breaking_api`** | 1. 无未声明的破坏性字段删除、类型变更或语义反转<br>2. 版本号、弃用头与过渡期契约完全对齐 `docs/01-foundation/shared-contracts/`<br>3. 已完整列明受影响消费方清单及升级窗口 |

## 5. 交付结果、质量预期与上下游交接

- **交付预期**：人类审批者在 PR 界面只需花 2 分钟审阅结构化审计结论、关键 Diff 定位与回滚确认即可安全拍板，大幅压缩高危变更的认知负荷。
- **上下游交接**：
  - 上游承接平台 **CI-1** 绿灯事件；
  - 审计 `REJECT` 时唤醒 **[WF-E2](L3-wf-pr-remediation.md)** 原地修复（上限 2 轮，超限标 `blocked` 交人裁决）；
  - 审计 `PASS` 后由人类点击 PR Approve，经 Merge Queue 合入主干并触发 **CI-2** 关闭 Issue、解锁下游 `ready_frontier`。

## 6. 理论依据与业界实践支撑

- **数据库 Parallel Change（Expand-and-Contract）**：[Martin Fowler《Parallel Change》](https://martinfowler.com/bliki/ParallelChange.html)与[数据库零停机演进实践](https://medium.com/@jasminfluri/expand-and-contract-method-for-database-changes-414d236f236f)明确了不可逆 Schema 变更必须拆分为兼容扩展、双写迁移、安全收缩三步，是 `data_migration` 专项审计的核心判定准绳。
- **AI 审阅只发表 Comment、不替代人类 Required Approval**：[GitHub Copilot Code Review 权限边界实践](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/use-code-review)默认将自动化审阅限定为非审批性意见，保留人类对高危合并的最终授权；同时遵循 [Anthropic《Building Effective AI Agents》](https://www.anthropic.com/research/building-effective-agents)的独立只读评估者原则，确保 T4 审计不受开发上下文锚定。
