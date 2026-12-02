# L2 Implementation 工作流

## 1. 目的

消费设计交付包或 Change Brief，完成代码实现、独立验证、缺陷调查与修复、验收审计和人工发布决定。不重新解释需求，不修补设计契约。

## 2. 适用性

`only after readiness`。所有 Change Class 都必须通过 Implementation；Class A 的审查深度按 [L2 索引第 4 节](README.md#4-变更分级)简化。

## 3. 前置工作流

[Requirement Design](L2-requirement-design-workflow.md)（Class B/C）或 [Change Brief](L2-change-brief.md)（Class A）。

## 4. 输入

- Design Manifest 或 Change Brief；
- Program Manifest 版本引用；
- 有效且未 `stale` 的 Readiness Decision；
- 完整 TASK、契约、验收和检查 profile。

## 5. 输出

- 代码、测试、集成记录；
- Verify、Investigate、Repair、Accept & Audit 报告；
- `docs/handoff/implementation-manifest.json`；
- Human Release 处置记录。

## 6. 覆盖关注点

S6、S7、S8、S9、S10、S11。

## 7. 完成条件

工作流在以下任一结果出现时完成：

- `release_authorized`：人明确批准发布；
- `deferred`：人明确搁置；
- `rejected`：人驳回缺陷或验收；
- `aborted`：人明确中止；
- `waiting_design`：DCR 已提交，等待新设计基线；
- `blocked`：循环耗尽或环境不足。

`waiting_design` 和 `blocked` 是真实结束状态，不写成完成交付。

## 8. 完成证据

- 实现和测试产物；
- 独立 Verify 结论；
- Accept & Audit 报告；
- 人工处置记录；
- Implementation Manifest。

## 9. 审查要求

- Builder 自检不等于独立验证；
- Verify 的 Reviewer 独立于实现者；
- Finding 由独立 Confirmer 复核，Triage 统一去重定级；
- Repair 的 Targeted Verifier 独立于修复作者；
- Targeted 通过不生成干净轮，必须重新执行完整 Verify；
- Release Auditor 独立审查发布风险，不替人作发布决定。

## 10. 局部阶段

| 局部阶段 | 覆盖标签 | 产物 |
| --- | --- | --- |
| Readiness Gate | — | Readiness 核对结果 |
| Build | S6 | 代码、测试、Plan/Result、集成记录 |
| Verify | S7 | 独立验证报告、干净轮或 Finding |
| Investigate | S8 | 因果模型、RepairContract |
| Repair | S9 | 修复实现、Targeted 结果 |
| Accept & Audit | S10 | ACC、发布审计、残留风险 |
| Human Release | S11 | 明确处置和授权记录 |

编排细节见 [L3 Implementation](../l3-workflows/L3-implementation-workflow.md)。

## 11. 返工路由

Implementation 的返工路由、DCR 跨工作流回退和循环上限统一见 [L3 Rework Routing](../l3-workflows/L3-rework-routing.md)。

## 12. 后继

无后继工作流。发布授权是终点，不是实际发布动作。
