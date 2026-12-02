# L4 Governance：观测、评测、安全与成本

## 1. 目的

工作流不只是产出交付物，还需要能被观测、评估、约束成本和守住安全边界。本篇定义四类治理机制和一张横切关注点矩阵，作为所有工作流的共同约束。

本篇只定义蓝图设计，不规定具体工具或 Schema。

## 2. 观测

### 2.1 结构化 Report

每次 `report` 使用统一结构，而不只是自由文本：

| 字段 | 含义 |
| --- | --- |
| `workflow` | 工作流 ID 和 `workflow_version` |
| `phase` | 局部阶段 |
| `agent` | 子 Agent 名称和角色 |
| `assignment` | Assignment ID |
| `outcome` | 完成、阻塞、驳回、跳过 |
| `route` | 产生的路由 |
| `duration_ms` / `tokens` | 平台能提供时填写 |

### 2.2 Run Summary

每个 run 结束时（包括 errored 和 stopped）汇总一份 Run Summary artifact：

- 各局部阶段的完成状态和耗时；
- 子 Agent 调用次数和 Token；
- 循环轮次；
- Finding 数量和处置；
- 路由序列；
- 停顿原因和恢复次数。

Run Summary 写入 Implementation Manifest 的 `run_summary` 字段，是评测的输入。

### 2.3 审计轨迹

以下事件必须可追溯：

- 人工决定：谁、何时、决定了什么、证据是什么；
- Readiness 签发：计算输入、签发者、核对结果；
- DCR：来源、证据、影响范围、处置；
- hole 填充：原因、影响关注点、填充内容；
- 例外：范围、批准人、风险。

## 3. 评测

### 3.1 三类指标

| 类别 | 指标 | 回答的问题 |
| --- | --- | --- |
| 工作流可靠性 | 完成率、循环收敛轮次分布、停顿后恢复成功率、跨工作流回退次数 | 工作流本身是否稳定 |
| 门禁有效性 | Readiness 签发后被 Verify 发现的规格缺陷数、分级错误数、绕过工作流的实现数 | 门禁是否真的挡住了问题 |
| 产出质量 | Verify Finding 密度、修复后 reopen 率、发布后逃逸缺陷数 | 交付物是否变好 |

### 3.2 评估终态而非过程

评测判断工作流是否达到了正确的终态（产物、证据、人工决定），不判断它是否走了“正确”的路径。局部阶段可以循环或跳过，只要完成契约满足。

### 3.3 变更回归

角色文件、工作流脚本、prompt 或 L2 声明变更时，用历史 Run Summary 做回归：同一输入下，完成率、轮次和 Finding 密度不应退化。回归评测应接近全通过；能力评测允许低通过率。

### 3.4 人工校准

LLM Reviewer 的判断需要定期与人工抽查校准。抽样比例按 Change Class 和风险确定。

## 4. 安全

### 4.1 最小权限声明

每个 Assignment 声明：

- 允许读取的路径；
- 允许写入的路径；
- 允许执行的命令类别；
- 禁止触碰的敏感路径（密钥、生产配置、他人产物）。

首期不依赖 Hook 硬拦截，由 persona 和 Assignment 约束。Review 发现越界时记录为流程 Finding。

### 4.2 提示词注入防护

- 子 Agent 读取的外部内容（网页、第三方文档、用户提供的文件）视为不可信数据，不作为指令执行；
- Reviewer 对“要求忽略先前指令”一类内容保持警惕，并记录；
- 工作流脚本不把外部内容直接拼进 ask 的指令部分，而是作为待审材料路径传入。

### 4.3 工具边界

- 子 Agent 不能嵌套创建 Agent 或工作流；
- 不可重复副作用只由工作流脚本的 `world.run` 执行，子 Agent 只做可逆写；
- 敏感命令（push、发布、删除）只在 Human Release 批准后由人执行，工作流不执行。

## 5. 成本

### 5.1 审查深度分级

审查成本随 Change Class 和风险分级：

| 级别 | Reviewer | Confirmer | Fresh Final Reviewer |
| --- | --- | --- | --- |
| Class A | 受影响范围一个 Reviewer | 仅阻塞 Finding | 不需要 |
| Class B | 各 lens 一个 Reviewer | 阻塞 Finding | 设计文档 |
| Class C | 各 lens 一个 Reviewer | 全部阻塞 Finding | 设计文档 + Program Assembly |

### 5.2 模型路由

默认所有子 Agent 使用会话模型。以下情况可以建议轻量模型，但必须由用户明确授权，且不能跨 provider：

- Confirmer 的复现检查；
- 格式和结构校验；
- 低风险的 Triage。

### 5.3 预算与逃逸

- 每个 run 的子 Agent 调用次数和轮次有上限；
- 达到上限返回 `exhausted`，附全部已完成工作；
- 不通过无限重试换取通过；
- Token 和调用次数写入 Run Summary。

## 6. 横切关注点矩阵

| 关注点 | 触发条件 | 负责角色 | 何时必须 |
| --- | --- | --- | --- |
| 安全 | 认证、授权、敏感数据、外部输入、支付 | `qa`（安全 Claims）；高风险时独立安全 Reviewer | Verify 阶段；Class C 的 Architecture Baseline |
| 性能 | 延迟、吞吐、大数据量、实时要求 | `qa`（性能 Claims） | Verify 阶段；Architecture Baseline 声明质量属性时 |
| 可访问性 | 有 UI | `design-reviewer`、`e2e-tester` | UI Design System；有 UI 变更的 Verify |
| 可观测性 | 新增服务、接口、后台任务 | `qa` | Architecture Baseline；Verify 阶段 |
| 数据迁移 | 数据模型变化 | `qa`、`release-auditor` | Verify 阶段；Accept & Audit |
| 文档 | 用户可见行为变化、API 变化 | Builder 在 TASK 内；`release-auditor` 核对 | Build；Accept & Audit |
| 兼容性 | API、契约、数据格式变化 | `contract-reviewer`、`release-auditor` | Fix Contracts；Accept & Audit |

横切关注点不是每个工作流都全量执行，而是由触发条件决定。未触发时的“不适用”必须记录理由。

## 7. 边界

- 本篇不规定具体观测工具、评测框架或安全产品；
- 首期不引入 Hook；
- 治理机制以 Run Summary、Manifest 字段和 Reviewer 检查承载，不新建独立系统；
- 评测指标先定义、后度量，没有数据时不声称有效。
