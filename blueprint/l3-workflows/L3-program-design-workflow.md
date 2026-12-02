# L3 Program Design 场景套件

## 1. 定位

Program Design 不是单个大工作流，而是一组可独立运行、按依赖组合的场景工作流。每个场景有独立完成契约、产物和审查；Program Assembly 负责跨场景汇总和 Program Manifest 发布。

各场景的入口、局部阶段和出口见 [L2 工作流目录](../l2-workflows/README.md)。本篇定义共同编排、团队和回退规则。

## 2. 场景 DAG

```text
Program Charter
  -> Architecture Baseline
  -> UI Design System
  -> Shared Contracts
  -> Prototype Design（依赖 Charter + UI + Architecture）
  -> REQ Portfolio（依赖全部前置场景）
  -> Program Assembly（汇总全部场景）
```

场景可以独立重跑。例如 UI 风格或组件库变化只需重跑 UI Design System，然后运行 Program Assembly；不需要重跑 Architecture 或 Shared Contracts，除非影响分析证明它们受影响。

## 3. 团队

| 角色 | 参与场景 |
| --- | --- |
| `solution-architect` | Charter、Architecture、Shared Contracts、REQ Portfolio、Assembly |
| `design-reviewer` | UI Design System、Prototype、Assembly |
| `contract-reviewer` | Architecture、Shared Contracts、Assembly |
| `document-verifier` | 所有场景的独立审查与 Assembly 一致性审查 |
| `frontend-builder` / `test-builder` | 明确授权时的组件库代码与测试 |

团队不是常驻实体。每个场景工作流按 Assignment 创建独立子 Agent，角色 persona 和边界保持稳定。

## 4. 共同编排规则

- 每个场景只写自己的场景 Manifest 和正式产物；
- 场景 Manifest 记录输入版本、审查状态、产物路径和残留风险；
- Program Assembly 是 `program-manifest.json` 的唯一写入者；
- 场景之间不共享 run、journal 或会话；
- 跨场景冲突由 Assembly 列出，主会话决定修订顺序；
- 人工决定通过 escalation，不自动批准项目基线。

Workflow Map 声明每个场景的适用性和前置关系。适用场景必须完成；不适用场景必须由 Program Assembly 记录原因。主会话不能因为某个场景“看起来不必要”而跳过它。

## 5. 场景 Manifest

每个场景只写自己的场景 Manifest 和正式产物。Manifest 的结构、版本和引用关系由 [L4 Handoff Manifest](../l4-mechanisms/L4-handoff-manifest.md) 定义，本层不重复。

## 6. 跨场景审查

Assembly 不只做文件存在检查，还要验证：

- Charter 目标是否被 Architecture、UI、Prototype、Shared Contracts 和 REQ Portfolio 覆盖；
- UI 组件是否与 Architecture 和 Shared Contracts 一致；
- Prototype 是否使用已批准 UI 基线；
- REQ 组合是否覆盖 Charter 且依赖成立；
- 场景之间是否存在重复定义或冲突。

阻塞 Finding 按 `program_scenario` 退回对应场景；跨场景冲突由 Assembly 保留证据并交主会话协调。

## 7. DCR 与场景回退

实现工作流或 Requirement Design 提交 `target: program` 的 DCR 时，必须附加 `program_scenario`：

- `charter`
- `architecture`
- `ui-design-system`
- `prototypes`
- `shared-contracts`
- `req-portfolio`
- `assembly`

工作流只重开对应场景，然后重新运行 Program Assembly。Assembly 的 Compute Impact 阶段列出所有受影响 REQ，这些 REQ 的 Readiness Decision 标记 `stale`，必须重新签发后才能继续 Implementation。漂移传播规则见 [L4 Workflow Completion](../l4-mechanisms/L4-workflow-completion.md)。

## 8. 完成契约

每个场景的完成条件见各自的 L2 声明。套件整体完成条件见 [L2 Program Assembly](../l2-workflows/L2-program-assembly.md)。

## 9. 出口

Program Assembly 生成 `docs/handoff/program-manifest.json`，状态为 `ready_for_requirement_design`。随后每个 REQ 分别进入 [Requirement Design](L3-requirement-design-workflow.md)。

Program Design 场景套件不实现业务 REQ，也不直接启动 Implementation。
