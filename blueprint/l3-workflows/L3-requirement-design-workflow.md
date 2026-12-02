# L3 Requirement Design 工作流编排

工作流声明、完成条件和审查要求见 [L2 Requirement Design](../l2-workflows/L2-requirement-design-workflow.md)。本篇只定义编排。

## 1. 团队

| 角色 | 职责 |
| --- | --- |
| `solution-architect` | 需求、设计、契约、任务 DAG 和交付包；提供 Readiness 输入 |
| `design-reviewer` | 独立审查设计、场景和 UI 使用方式 |
| `contract-reviewer` | 独立审查 FE/BE/SYNC/shared-model 契约 |
| `document-verifier` × 2 | 规格一致性与任务可执行性审查 |
| `readiness-verifier` | 独立核对并签发 Readiness Decision |

## 2. 输入边界

工作流不自动决定业务价值，不把未知项写成 `N/A`，不因文档齐全而推断设计正确。需求锁定、需求变更和超出授权的决定通过 escalation 交给主会话。

## 3. 局部阶段编排

### Frame Requirement

Architect 输出需求目标、非目标、范围、验收、未知和风险。Reviewer 检查需求是否可验证、是否与项目事实冲突、是否把未决定事项伪装成事实。需要锁定或启动授权时 escalation。

**出口：** REQ 被人明确锁定。

### Shape Design

Architect 输出架构、模型、数据流、状态、ADR、场景、用例和 UI 使用方式，引用而不复制项目级基线。Design Reviewer 独立阅读需求和真实仓库，尝试指出不可实现、不一致或缺少验证路径的部分。Finding 经 Confirmer 复核后回到 Architect 修订，修订后由 Fresh Reviewer 复审。

**出口：** 设计审查通过。

### Fix Contracts

Architect 输出 FE/BE/SYNC/shared-model 契约、错误语义、兼容性和追溯关系。Contract Reviewer 独立检查不同端是否对同一对象有不同解释，契约是否覆盖异常和边界，任务是否能从契约直接派生。

**出口：** 契约审查通过。

### Plan Tasks

Architect 输出 TASK，每个 TASK 至少包含：唯一 ID、目标和非目标、输入契约与路径、写范围、禁止修改的锁定产物、Done、自检、独立验证、依赖、检查 profile。任务按真实写入冲突和依赖组织。

**出口：** TASK 完整、无环、可执行。

### Verify Design Package

两个 Document Verifier 并行：

1. `DV-SPEC-CONSISTENCY`：需求、设计、契约、任务和验收是否一致、完整、可追溯；
2. `DV-TASK-EXECUTABILITY`：任务输入、依赖、写权限、自检、独立验证是否可执行。

每个 Verifier 只写自己的答卷。阻塞 Finding 经 Confirmer 复核，Architect 修订后由 Fresh Reviewer 复审。

**出口：** 两路审查通过，Architect 写入 Design Manifest。

### Issue Readiness

Readiness Verifier 核对 Design Manifest、场景产物、覆盖证据和 blocker，签发 Readiness Decision。Architect 不参与计算和签发。机制见 [L4 Workflow Completion](../l4-mechanisms/L4-workflow-completion.md)。

**出口：** Readiness Decision 状态为 `ready`，或返回精确缺口。

## 4. 消费 DCR

`target: requirement` 的 DCR 由本工作流消费：

1. 核对来源局部阶段、Finding、证据和当前 Design Manifest 版本；
2. 路由到 Frame Requirement、Shape Design、Fix Contracts 或 Plan Tasks；
3. 只修订受影响局部阶段，但重新完成 Verify Design Package 和 Issue Readiness；
4. 生成新 Design Manifest，记录 `supersedes` 和 `change_request_id`；
5. 保留旧 Manifest 和历史证据。

`target: program` 的 DCR 转交对应 Program 场景和 Program Assembly。

## 5. 返工路由

见 [L3 Rework Routing](L3-rework-routing.md)。Requirement Design 不启动 Builder，不修改实现代码，也不承担发布决定。
