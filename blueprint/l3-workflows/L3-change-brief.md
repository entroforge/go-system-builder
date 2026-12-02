# L3 Change Brief 工作流编排

工作流声明、完成条件和审查要求见 [L2 Change Brief](../l2-workflows/L2-change-brief.md)。本篇只定义编排。

## 1. 团队

| 角色 | 职责 |
| --- | --- |
| `solution-architect` | 起草 Change Brief，提供 Readiness 输入 |
| `document-verifier` | 独立确认分级和影响范围 |
| `readiness-verifier` | 独立核对并签发 Readiness Decision |

## 2. 局部阶段编排

### Frame Change

Architect 读取 Program Manifest 和引用的 REQ、契约，输出变更目标、原因、受影响关注点、影响范围、`write_paths`、验证方式和回滚。只引用现有需求和契约，不新定义。

**出口：** Change Brief 草稿落盘。

### Classify Change

独立 Document Verifier 核对：

- 变更是否真的不改变需求语义、契约、架构或共享基线；
- 影响范围和 `write_paths` 是否完整；
- `write_paths` 是否与其他活跃 REQ 重叠；
- 分级是否应为 A。

认定为 B 或 C 时，不签发，转 Requirement Design。

**出口：** 分级确认，或转 Requirement Design。

### Issue Readiness

Readiness Verifier 核对 Change Brief、分级确认和 Program Manifest 版本，签发 Readiness Decision。Architect 不参与计算和签发。机制见 [L4 Workflow Completion](../l4-mechanisms/L4-workflow-completion.md)。

**出口：** Readiness Decision 状态为 `ready`，或返回精确缺口。

## 3. 返工路由

见 [L2 Change Brief 返工路由](../l2-workflows/L2-change-brief.md#11-返工路由)。Change Brief 不启动 Builder，不修改实现代码。

## 4. 升级

Implementation 中若发现变更实际改变了契约或共享基线，Implementation 返回 `blocked` 并说明升级原因。主会话按 B 或 C 重新进入 Requirement Design，Change Brief 标记 `superseded`。
