# L3 Implementation 工作流编排

工作流声明、完成条件和审查要求见 [L2 Implementation](../l2-workflows/L2-implementation-workflow.md)。本篇只定义编排。

## 1. 团队

| 角色 | 职责 |
| --- | --- |
| `backend-builder` / `frontend-builder` / `test-builder` | Build / Repair 实现、测试和自检 |
| `delivery-verifier` | Verify 需求、规格、模块完整性和集成风险 |
| `qa` | Verify 代码质量、单元/集成、安全、性能、可靠性 |
| `e2e-tester` | Verify 用户流、浏览器、API、命令和状态证据 |
| `investigator` | Investigate 只读根因调查 |
| `release-auditor` | Accept & Audit 发布架构、迁移、回滚和运维审计 |

## 2. 输入

- Design Manifest（Class B/C）或 Change Brief（Class A）；
- Program Manifest 版本引用；
- 有效且未 `stale` 的 Readiness Decision；
- 完整 TASK、契约、验收和检查 profile。

输入缺失或漂移时停止并返回具体缺口，不猜测路径，不把旧 Manifest 当作当前基线。

## 3. 局部阶段编排

### Readiness Gate

这是 Implementation 的第一个 phase，也是整套设计中唯一的硬边界：

1. 读取 Workflow Map，确定适用工作流和 Change Class；
2. 读取 Readiness Decision，核对 Program/Design Manifest 版本和 `stale` 状态；
3. 检查工作流完成、关注点覆盖、TASK、检查和人工决定；
4. 有效且无 blocker 才派发 Builder；
5. 否则返回 `blocked` 和精确前置清单。

**守门的残余风险。** 主会话在派发前执行同一判断，Builder 接受 Assignment 时再次自检，但这两层是 persona 约束，不是硬拦截。主会话绕过工作流直接派 Agent 写代码的路径无法被脚本阻止。缓解手段是 Verify 阶段的 Reviewer 检查实现是否有对应的 Implementation run；缺失则记录为流程 Finding。若实际运行证明软约束不足，再评估引入 Hook，不在首期预先增加机制。

### Build

按 TASK 依赖分层，创建独立 worktree，派发 Builder，收集 Plan/Result，执行项目检查并串行集成。副作用操作按 [L4 Workflow Runtime](../l4-mechanisms/L4-workflow-runtime.md) 的幂等规则执行。

**出口：** 当前批次交付、集成和检查完成；设计不可实现时提交 DCR。

### Verify

按 Claim/lens 派发 Delivery、QA、E2E Reviewer。Finding 立即 report，由独立 Confirmer 复核，Triage 去重定级。Class A 只覆盖受影响范围。

**出口：** 干净轮，或已验证 Finding 集合。

### Investigate

按疑似根因分组派发 Investigator，验证竞争假设，输出因果模型、影响范围、检测缺口和修复建议。Fresh Confirmer 复核关键结论。

**出口：** 经有效批准的 RepairContract，或 DCR / 人工决定。

### Repair

Builder 按 RepairContract 修复并自检；集成后由独立 Test Builder 做 Targeted 复验。

**出口：** Targeted 通过后进入新一轮 Verify；失败回 Investigate / Repair。

### Accept & Audit

复用当前干净轮证据，完成需求验收、迁移、回滚、运维和发布架构审计。Release Auditor 独立审查。Class A 简化为变更验收。

**出口：** 验收、审计结论和发布决策包。

### Human Release

通过 escalation 请求人批准、搁置、驳回或中止。工作流不自动 merge、push、tag、部署或发布。

**出口：** 明确人工处置。

## 4. 多 REQ 并发

多个 REQ 同时进入 Implementation 时：

- 每个 REQ 的 TASK 声明 `write_paths`；
- Readiness Gate 检查其他活跃 REQ 的 Implementation Manifest，`write_paths` 重叠的 REQ 必须串行化或合并；
- 共享契约变更通过 DCR `target: program` 回退，Program Assembly 列出受影响 REQ，这些 REQ 的 Readiness Decision 标记 `stale`。

## 5. 返工与跨工作流回退

Implementation 的返工路由、DCR 跨工作流回退和循环上限统一见 [L3 Rework Routing](L3-rework-routing.md)。跨工作流回退依赖人在环：Implementation 返回 `waiting_design` 后，由主会话决定何时重开设计工作流。
