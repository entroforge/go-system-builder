# L4 交叉审查（设计层主战与执行层 T4 专项审计）

## 1. 定位与适用边界

交叉审查通过**独立只读上下文**消除单一作者的认知盲区，使语义级质量判断既有专业深度，也有可复核的事实证据。

本规范精确限定于两类需要高强度语义背书的场景：
- **设计层全链路（主战场）**：`agentic-ui-system`、`agentic-admin-spec`、`agentic-delivery-planner` 等设计工作流的领域建模、状态机、契约与拆单质量无法单靠编译器验证，且缺陷会在下游放大到多条 Issue，因此设计层默认执行本规范的独立交叉审查拓扑。
- **执行层 T4 高危变更（按需专项闸口）**：执行层常规 T1–T3 切片由 [L3 WF-E1 单 Issue 切片交付](../l3-workflows/L3-wf-issue-delivery.md) 与 [WF-E3 T4 专项审计](../l3-workflows/L3-wf-t4-audit.md) 的两层黑盒测试与零 Token 静态底线把关；仅当 `issue-envelope.difficulty_tier == "T4"`（涉及资金/支付、认证鉴权、不可逆 DDL 迁移或破坏性 API）时，在 PR 合并前按需启用本规范的只读专项安全/迁移审计。

## 2. 基本审查拓扑

```text
Author -> 真实产物（规格 / 组件 / 计划 / T4 变更）
  -> Deterministic Gate（world.run 先清零可机验错误）
  -> Reviewer（独立只读上下文，尝试反驳）
       -> Finding（结构化定位与证据）
            -> Confirmer（全新只读上下文，仅复核证据；高风险深度启用）
                 -> verified / unconfirmed
            -> Triage（统一尺度去重、定级）
  -> Author 修订
  -> Fresh Final Reviewer（未见早期稿件的全新上下文终审）
```

### 各角色职责边界

| 角色 | 核心职责 | 严格禁止 |
| --- | --- | --- |
| **Author** | 交付真实产物并先通过 `world.run` 确定性门禁；根据 Triage 后的阻塞 Finding 完成修订 | 不自写独立审查结论；不借修订悄悄缩减原始规格范围 |
| **Reviewer** | 直接阅读仓库真实产物与 `ASSETS.md` 上游来源，主动寻找破坏一致性、契约完整性或可执行性的缺陷 | 严格只读，不修改被审文件；不基于口头摘要签发通过 |
| **Confirmer** | 在独立上下文中仅依据 Finding 证据执行只读复核，输出 `verified` 或 `unconfirmed` | 不修复代码或文档；不静默删除无法复核的 Finding |
| **Triage** | 对多路 Reviewer 的 Finding 统一尺度去重、定级（`BLOCKER` / `MAJOR` / `MINOR`）并确定进入修订的清单 | 不替代 Confirmer 做事实复核 |
| **Fresh Final Reviewer** | 在修订循环结束后，以完全未看过早期稿件的全新上下文审查终稿，回答“最终版本还会坏在哪里、还缺什么” | 不复用初审 Reviewer 的会话历史，避免被早期意见锚定 |

## 3. 结构化审查载荷（Finding / Confirmation / Triage）

审查结论必须落盘为结构化 JSON/Markdown，供下游修订与审计追溯：

```json
{
  "finding_id": "AUD-001",
  "severity": "BLOCKER",
  "category": "contract_mismatch",
  "location": "docs/02-subsystems/order/SPEC.md#checkout-api",
  "upstream_ref": "docs/01-foundation/shared-contracts/error-codes.md#conflict-409",
  "evidence": "Checkout API declares HTTP 400 on version conflict, contradicting shared contract HTTP 409.",
  "impact": "Downstream builder and black-box tests will assert conflicting status codes.",
  "required_action": "Align checkout conflict response to HTTP 409 with error code VERSION_CONFLICT."
}
```

- `Confirmer` 输出 `{ "finding_id", "status": "verified" | "unconfirmed", "verification_note" }`；
- `Triage` 输出最终去重列表与 `gate_verdict: "PASS" | "REVISE" | "BLOCKED"`；只要存在任意已确认的 `BLOCKER`，`gate_verdict` 必须为 `REVISE` 或 `BLOCKED`。

## 4. 并行流水线编排

独立子系统规格、独立文档模块可以并行审查。每个 `BLOCKER` Finding 的复核在对应 Reviewer 返回后立即触发，无需等待全部 Reviewer 结束，仅在全局 Triage 去重前设置汇聚点（barrier）：

```ts
const reviewed = await Promise.all(
  items.map(async (item) => {
    const review = await agent(`reviewer·${item.id}`).ask<Review>(assignment(item));
    return Promise.all(
      review.findings
        .filter((f) => f.severity === "BLOCKER")
        .map((finding, index) =>
          agent(`confirmer·${item.id}-${index}`).ask<Confirmation>(finding),
        ),
    );
  }),
);
```

## 5. 各工作流的具体审查落点

### 5.1 设计层各专精工作流

| 工作流 | 审查内容与独立性要求 |
| --- | --- |
| **`agentic-ui-system`** | 独立 Reviewer 审查视觉语言一致性、三层 DTCG Tokens 引用合规与组件交互契约，阻断缺失状态与硬编码样式 |
| **`agentic-admin-spec`** | 独立审计员执行 16 条跨文档一致性审计（领域模型、状态机、API/DDL、六态原型对齐），阻塞 Finding 回流对应设计阶段 |
| **`agentic-delivery-planner`** | Phase 1 由只读 `delivery-auditor` 执行 C1–C8 跨子系统一致性审计；Phase 3 在拆单通过 Gate 1/2 后，拉起**全新上下文的 `delivery-auditor`** 独立终审计划可执行性与切分粒度 |

### 5.2 执行层 T4 高危专项审计清单

当执行层 Issue 带有 `difficulty_tier == "T4"` 时，在 PR CI 全绿后、人工合并前，由全新只读会话 `t4-audit·<plan_key>` 针对 `risk_tags` 执行专项审计并输出核查报告：

| `risk_tags` | 必查专项条目 |
| --- | --- |
| **`security_auth`** | 鉴权中间件是否全路径覆盖、是否存在水平/垂直越权（IDOR）、敏感字段是否脱敏、密钥与令牌是否零硬编码 |
| **`payment_money`** | 金额计算是否使用精确数值类型（禁浮点）、扣款/退款是否具备幂等键与状态机防重入、事务边界是否原子一致 |
| **`data_migration`** | DDL 是否可安全回滚或具备向后兼容双写窗口、大表变更是否避免长时锁表、迁移脚本是否已在空库与存量样本库实测 |
| **`breaking_api`** | 是否存在未声明的破坏性字段删除/改型、版本号与弃用策略是否对齐 `shared-contracts`、受影响消费方是否已列明 |

## 6. 审查深度分级与硬约束

审查层数按变更分级匹配成本（详见 [L4 Governance 成本分级](L4-governance.md#5-成本)）：
- **Class A 局部修正**：单层受影响范围复核；
- **Class B 子系统演进**：独立 Reviewer + 修订后 Fresh Final Reviewer 终审；
- **Class C 公共基线破坏性变更**：完整 Reviewer + Confirmer + Triage + Fresh Final Reviewer，并强制经人工批准。

### 硬边界
- 确定性脚本（Schema、DAG、锚点存在性、写路径白名单、测试命名正则）一律先由 `world.run` 执行，不用 Reviewer 替代机器校验；
- 修订循环严格有界（默认上限 **2 轮**），超限立即收敛返回未决 Finding 交人裁决；
- 永远不向 `ask` 塞入整份大文件正文，只传精确路径由 Reviewer 自行读取。
## 7. 理论依据与业界实践支撑

本机制在设计层与执行层 T4 高危闸口坚持独立只读交叉审查与 Fresh Final Reviewer 终审，核心依据来自两项工程共识：

- **Evaluator-Optimizer 闭环与多视角独立性**：[Anthropic《Building Effective AI Agents》](https://www.anthropic.com/research/building-effective-agents)指出，将生成者（Author）与评估者（Evaluator/Reviewer）拆分为独立调用，在存在明确评判标准时能持续带来可度量的质量提升；而将不同审查关注点拆给多个独立视角（Voting / Sectioning）则能显著提高高风险场景的检出置信度。本规范进一步引入只读 `Confirmer` 复核证据、以及未见过初稿的 `Fresh Final Reviewer` 做终审，专门消除原审查员被自己历史意见锚定的认知偏差。
- **确定性检查先于语义审查**：遵循 [Claude Code 最佳实践关于确定性规则下沉的建议](https://code.claude.com/docs/en/best-practices)，所有可机验规则（Schema、DAG、锚点、写白名单、命名正则）全部先由 `world.run` 零 Token 脚本拦截，让高成本的独立 LLM 审查聚焦于机器无法判定的领域语义一致性与 T4 安全/资金/迁移风险。
