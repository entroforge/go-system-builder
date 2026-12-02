# L4 Workflow Completion、Readiness 与漂移

## 1. 目的

本篇定义工作流何时算完成、谁有权签发 Readiness、基线变化如何传播、多个 REQ 并发时如何协调。S0–S11 的关注点映射以 [L2 权威关注点表](../l2-workflows/README.md#3-权威关注点表)为唯一来源，本篇不重复定义。

本篇只定义蓝图设计，不规定具体 Schema、CLI、Hook 或命令实现。

## 2. Workflow Completion Contract

每个工作流必须按 [L2 工作流声明模板](../l2-workflows/README.md#5-工作流声明模板)声明完成契约。工作流是否完成由契约判断，不由主会话印象或文件存在性判断。

Workflow Map 是所有工作流声明的汇总视图，持有：

| 字段 | 含义 |
| --- | --- |
| `id` | 稳定工作流标识 |
| `applicability` | `always` / `project.has_ui` / `per REQ` / `only after readiness` |
| `depends_on` | 必须完成的前置工作流 |
| `inputs` / `outputs` | 精确位置和用途 |
| `covers` | 覆盖的 S 标签 |
| `done_when` | 完成条件 |
| `evidence` | 完成证据类型 |
| `change_class` | 适用的变更级别 |
| `next` | 正常后继 |

Workflow Map 的物理载体是实现决策，不在蓝图阶段指定。

## 3. Readiness 两阶段签发

Readiness Decision 不是 Architect 手写的状态，而是两阶段产物。

### 3.1 阶段一：确定性计算

由工作流脚本内的确定性逻辑执行，不涉及模型判断。输入：

- Workflow Map；
- 各前置工作流的 Manifest 及版本；
- 当前 REQ 的 Change Class；
- 产物存在性和版本一致性；
- L2 权威关注点表中该 Change Class 要求覆盖的 S 标签及其证据；
- 未处置 blocker。

输出是一份派生结果：`ready` / `not_ready` / `blocked` / `stale`，以及精确缺口列表。

### 3.2 阶段二：独立签发

由 `Readiness Verifier` 执行。它是独立上下文，不能是本 REQ 的 Architect 或任何设计作者。它不重做计算，只核对：

- 计算输入是否真实（产物存在、版本一致、审查报告确实由独立 Reviewer 产出）；
- 覆盖证据是否对应真实产物，而非空壳；
- blocker 是否如实列出；
- Change Class 是否与实际影响范围一致。

核对通过则签发，不通过则拒绝并返回精确缺口。

### 3.3 职责分离

| 角色 | 在 Readiness 中的职责 | 不能做 |
| --- | --- | --- |
| Solution Architect | 提供输入：Design Manifest、产物、Change Class 建议 | 参与计算或签发 |
| 确定性计算 | 派生结果 | 做专业判断 |
| Readiness Verifier | 核对并签发 | 修改设计、补写产物 |
| 主会话 | 消费已签发的 Decision | 自行判定就绪 |

### 3.4 Decision 内容

签发的 Readiness Decision 至少记录：

- 当前 REQ 和 Change Class；
- 消费的 Program Manifest、Design Manifest 或 Change Brief 的版本；
- 前置工作流完成状态；
- 覆盖的 S 标签及证据路径；
- TASK、检查 profile、人工决定；
- 计算规则版本、签发者 Assignment ID；
- blockers；
- 状态：`ready` / `not_ready` / `blocked` / `waiting_human` / `stale` / `superseded`。

## 4. 变更级别与 Readiness

不同 Change Class 的 Readiness 检查不同的工作流组合和关注点：

| Change Class | 必须完成的前置工作流 | 必须覆盖的 S 标签 |
| --- | --- | --- |
| A 局部修正 | [Change Brief 工作流](../l2-workflows/L2-change-brief.md) | S1（引用现有 REQ）、S3（引用现有契约）、S6、S7、S10 |
| B 受限功能 | Program Assembly、Requirement Design | S1–S11 |
| C 基线变更 | 相关 Program 场景、Program Assembly、Requirement Design | S0–S11 |

分级错误是流程 Finding。Class A 的 Change Brief 若在 Implementation 中被发现改变了契约或共享基线，必须停止并升级为 Class B 或 C。

## 5. 漂移传播

### 5.1 版本链

每个 Manifest 记录它消费的上游版本：

- Scenario Manifest 记录输入场景的版本；
- Program Manifest 记录全部场景版本；
- Design Manifest 记录 Program Manifest 版本；
- Implementation Manifest 记录 Design Manifest 或 Change Brief 版本，以及 Program Manifest 版本；
- Readiness Decision 记录全部消费版本；
- 每个 Manifest 记录 `workflow_version`，即产出它的工作流脚本版本。

### 5.2 受影响判定

上游升版时，由 Program Assembly 的 Compute Impact 阶段计算受影响 REQ：

- 直接引用了变更场景产物的 REQ；
- `write_paths` 与变更范围重叠的 REQ；
- 依赖这些 REQ 的其他 REQ。

### 5.3 失效与重签

受影响 REQ 的 Readiness Decision 标记 `stale`。Implementation 的 Readiness Gate 拒绝 `stale` 的 Decision。重新签发前，受影响 REQ 必须重新运行 Requirement Design 的受影响局部阶段。

工作流脚本升版（amend 改变了控制流或 prompt）时，产出的 Manifest 记录新 `workflow_version`；已有 Manifest 不自动失效，但 Readiness Verifier 核对时必须确认版本差异不影响当前基线。

## 6. 多 REQ 并发

多个 REQ 同时处于 Requirement Design 或 Implementation 时：

- REQ Portfolio 为每个 REQ 声明预期 `write_paths`；
- Readiness Gate 检查其他活跃 REQ 的 Implementation Manifest，`write_paths` 重叠的 REQ 必须串行化，或由 Architect 合并为一个 REQ；
- 一个 REQ 的 Build 不修改另一个活跃 REQ 已锁定的产物；
- 共享契约变更通过 DCR `target: program` 回退，由 Assembly 统一计算受影响 REQ，而不是由单个 REQ 自行通知。

## 7. 前置输入查找顺序

1. Workflow Map：确认当前工作流、Change Class 和前置；
2. 项目事实：`docs/project.yaml` 与项目地图；
3. Program Manifest 及场景产物；
4. Design Manifest 或 Change Brief；
5. Readiness Decision；
6. TASK 文件。

缺失处理：返回 Workflow Map 指定的前置工作流；不猜相邻路径；不创建空占位文件；不用旧版本冒充当前基线；不把“文件存在”当作“工作流完成”。

## 8. 就绪目录

Readiness Decision 签发时，Class B/C 的目标项目至少应具有：

```text
docs/
  project.yaml
  project-map.md
  handoff/
    program-manifest.json
    design-manifest.json
    readiness-decision.json
    program/
      scenarios/
        charter.json
        architecture.json
        ui-design-system.json          # 适用时
        prototypes.json                # 适用时
        shared-contracts.json
        req-portfolio.json
  requirements/
    REQ-<id>.md
  architecture/
  design/
  dev/
    contracts/
    tasks/
      index-REQ-<id>.md
  reports/
    review/
      verify-design-spec-consistency.json
      verify-design-task-executability.json
```

Class A 只需：现有 REQ 和契约、`change-brief.json`、`readiness-decision.json`。

目录形态是设计目标，不表示当前已经实现。

## 9. 例外

例外不能是口头“先做一点”。必须存在正式例外记录，至少包含：REQ 和适用范围、跳过的工作流或关注点、原因、批准人、风险、证据路径。没有正式例外记录时，Readiness Verifier 不得签发。

## 10. 非目标

- 不规定具体文件格式或 Schema；
- 不引入 CLI、Hook 或自定义状态机；
- 不自动批准工作流；
- 不替代专业审查；
- 不把 Readiness 当作发布授权；
- 不恢复 S0–S11 全局阶段游标。
