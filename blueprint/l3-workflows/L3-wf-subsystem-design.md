# L3 Workflow：子系统整体设计（以 `agentic-admin-spec` 为范本）

本蓝图定义设计层业务子系统整体设计工作流的完整理念、分级路由、阶段编排、契约与门禁体系，以及面向其他业务域的扩展接入范式。本文以已落地的后台业务域套件 **`agentic-admin-spec`** 为标准范本；详细运行脚本与 Schema 实现参见 [后台子系统工作流蓝图](../../agentic-admin-spec/blueprint/03-动态工作流架构：ZCode%20编排蓝图与落地计划/03A-ZCode%20动态工作流总体架构与阶段编排规范.md)。

## 1. 定位与设计理念

### 1.1 解决什么问题

按零散单点需求边想边设计，极易导致同一子系统内数据表反复推倒、状态机前后矛盾、页面信息架构碎片化，以及前端与后端对异常边界理解不一致。子系统整体设计工作流以**单个完整业务子系统（Bounded Context）**为单位，在写第一行业务代码之前，把领域对象、状态流转、接口与数据表契约、交互布局和极端态原型一次推理透彻并经独立审计锁定，为下游拆单与并行编码提供零歧义的单一事实源。

### 1.2 核心设计理念

1. **设计看全局，交付切台阶**：虽然以整个子系统为单位建模，但通过演进台阶（`L1-a → L1-b → L2 → L3`）与显式编号的 `outOfScopeList` 严格切出当前波次的最小可行闭环（行走骨架），既保架构前瞻性，又不陷入大而全的无限期设计。
2. **因果串行锁词表，无依赖线并发推导**：先由 `01A`（OOUX/ORCA）锁定全子系统唯一的对象、属性与权限词表，再并行推进 `01B`（强流程与正交状态机）与 `01C`（Fiori Floorplans 与五态一冲突交互），从根源消灭前后端与流程间的命名漂移。
3. **口径灰区保守留痕，不中断卡死**：在非阻断性的需求口径灰区（如边界容错默认值），遵循资金/库存安全与最小闭环原则采用保守默认假设并显式写入 `resolution` 与 `SPEC.md` 风险节，保障流水线全自动跑通的同时让所有假设透明可审。
4. **机器判可判定，独立三层审语义**：每个建模阶段后紧跟零 Token 确定性门禁（Gate 0–4 + Gate jtbd）清零结构与约束漏洞；融合后由只读审计员执行 16 条跨文档一致性审计，阻塞项经独立 `Confirmer` 证据复现剔除误报，修订后由从未看过初稿的 `Fresh Final Reviewer` 独立终审。
5. **零上下文原型盲测**：当开启交互原型产出时，由不读 `SPEC.md` 与契约的独立盲测员以真实用户任务卡（JTBD）验证“3 步可达”、空态/错态/冲突态覆盖与界面无技术黑话。

## 2. 输入、输出与边界

| 维度 | 具体内容 |
| --- | --- |
| **前置输入** | 1. `ASSETS.md` 中的 `foundation` 基线（Context Map、`shared-contracts/`）与 `ui-spec` / `component-library`<br>2. 目标子系统整体业务需求、演进台阶（`L1-a ~ L3`）与变更分级（`Class A / B / C`）<br>3. 可选：上游回流的 DCR（`target: subsystem` 或 `Class C` 要求的 `target: foundation`） |
| **正式产出** | 位于 `docs/02-subsystems/<subsystem-id>/`：<br>1. 中间结构契约：`00-scope.json`、`01A-orca.json`、`01B-flow.json`、`01C-ux.json`、`audit-report.json`<br>2. 权威融合规格：`SPEC.md`（DDL / API / 状态机 / 权限 / 页面规则 / 业务约束，含稳定标题锚点）与 `diagrams/`（DBML / Mermaid 等 Diagram-as-Code 源码）<br>3. 独立审查结论：`REVIEW.md`（记录初审、复核、终审与 Readiness 结论）<br>4. 可选：`prototype/`（六态可交互原型、边界 `seed-data.json` 与 `jtbd-blind-test.json` 盲测报告）<br>5. 根目录 `ASSETS.md` 中登记的 `<subsystem>-spec` 资产行 |
| **明确不做（边界）** | 不修改公共基线或 UI 组件库（发现缺口写 DCR 或 UI 迭代说明）；不直接往托管平台发 Issue（由下游 `agentic-delivery-planner` 统一跨子系统审计并拆单提单）；不编写业务实现代码 |

## 3. 变更分级分流与端到端阶段编排

### 3.1 Class A / B / C 入口分流

- **Class A（局部修正）**：不改变领域模型、状态机、API/DDL 或权限语义的轻量修正 → 走快速通道：起草轻量 `change-brief.json` → 独立 `change-brief-reviewer` 确认分级 → 两阶段 Readiness 签发退出；若确认触及契约则强制升级为 Class B/C。
- **Class B（子系统新建或演进）**：走完整 Stage 0 → Stage 5b 设计流水线。
- **Class C（公共基线破坏性变更）**：强制校验已获批的 `target: foundation` DCR，缺失直接熔断；通过后按完整流水线重设受影响子系统。

### 3.2 Class B / C 完整阶段状态机

```mermaid
flowchart TB
    S0["Stage 0: 定界与行走骨架（scope-router）<br/>产出 00-scope.json + Gate 0（零环/不做清单）"] --> LOCK{"人工确认演进范围<br/>（人类闸口 #2）"}
    LOCK -->|"修订"| S0
    LOCK -->|"锁定"| S1A["Stage 1a: OOUX/ORCA 建模（ooux-architect）<br/>产出 01A-orca.json + .dbml + Gate 1A"]
    S1A --> PAR(("Stage 1b 并发推导"))

    subgraph STAGE1B["并行建模（共享 01A 唯一词表）"]
        direction LR
        S1B["流程与正交状态机（flow-modeler）<br/>01B-flow.json + Gate 1B"]
        S1C["控盘交互与线框（ux-designer）<br/>01C-ux.json + Gate 1C"]
    end

    PAR --> S1B
    PAR --> S1C
    S1B --> S2["Stage 2: 四层融合（spec-integrator）<br/>产出 SPEC.md + diagrams/ + 登记 ASSETS.md"]
    S1C --> S2
    S2 --> S3["Stage 3: 16 条独立审计（completeness-auditor，只读）<br/>产出 audit-report.json + Gate 3"]
    S3 --> AUD{"overallStatus == PASS ?"}
    AUD -->|"FAIL（≤2 轮返工）"| CONF["Confirmer 只读复现阻塞 Finding<br/>剔除误报 → 并行定向修复对应角色"]
    CONF --> S2
    AUD -->|"超限"| BLK(["熔断返回 blocked 交人裁决"])
    AUD -->|"PASS"| FRESH["Fresh Final Reviewer（全新上下文终审）<br/>签发 REVIEW.md"]
    FRESH -->|"FAIL"| BLK
    FRESH -->|"PASS"| R4["Stage 4: 两阶段 Readiness 签发<br/>确定性基线一致计算 + 独立 Verifier 结论"]
    R4 --> PROTO{"开启原型产出 ?"}
    PROTO -->|"否"| DONE(["完成交付，登记 ASSETS.md 供下游消费"])
    PROTO -->|"是"| S5["Stage 5: 六态交互原型（prototype-builder）<br/>seed-data.json + 六态 Harness + Gate 4"]
    S5 --> S5B["Stage 5b: 零上下文 JTBD 盲测（prototype-jtbd-tester）<br/>3 步可达/D6/D7 验证 + Gate jtbd（失败最多回修 1 轮）"]
    S5B --> DONE
```

## 4. 核心机制、角色矩阵与确定性门禁

### 4.1 专职角色与权限隔离

| 角色 | 所属阶段 | 唯一可写产物 | 独立性约束 |
| --- | --- | --- | --- |
| `scope-router` | Stage 0 | `00-scope.json` | 明确演进台阶、单向逻辑闭包与 `outOfScopeList` |
| `ooux-architect` | Stage 1a | `01A-orca.json`、`.dbml` | 锁定全子系统唯一对象/属性/权限词表与 DB 约束 |
| `flow-modeler` | Stage 1b | `01B-flow.json` | 强引用 `01A` 词表；覆盖持久化/派生状态、高敏命令四维异常与恢复策略 |
| `ux-designer` | Stage 1b | `01C-ux.json`、线框 | 严守一级导航、破坏性操作容器合规与五态一冲突 |
| `spec-integrator` | Stage 2 | `SPEC.md`、`diagrams/`、`ASSETS.md` 对应行 | 四层融合，不替审计员签发结论 |
| `completeness-auditor` | Stage 3 | 常规审写 `audit-report.json`；Fresh 终审另写 `REVIEW.md` | **只读被审产物**；终审必须使用全新独立上下文 |
| `confirmer` | Stage 3 | 复核结论 | **只读全新上下文**，仅复现阻塞 Finding 证据，不修复、不静默删除误报 |
| `readiness-verifier` | Stage 4 | `REVIEW.md` 中 `readiness_status` | 核对确定性计算结果与审查独立性，作者不自证 |
| `prototype-builder` | Stage 5 | `prototype/` | 消费 `ui-spec` 组件白名单，构建六态 Harness 与边界 Seed Data |
| `prototype-jtbd-tester` | Stage 5b | `prototype/jtbd-blind-test.json` | **零上下文隔离**（禁止读取 `SPEC.md` 与契约），纯按用户视角盲测 |

### 4.2 零 Token 确定性门禁体系（Gate 0 – Gate 4 + Gate jtbd）

| 门禁 | 确定性拦截逻辑 |
| --- | --- |
| **Gate 0** | Schema 校验、模块依赖拓扑零环、内核出度为 0 且入度最高、编号化 `outOfScopeList` 与 `mandatoryConcepts` 非空 |
| **Gate 1A** | 金额/库存/唯一标识/状态字段 `L2_db_constraint` 非空、`READ_LIST` 声明行级权限 `rowScope`、`WRITE` 具备四类反例 |
| **Gate 1B** | 持久化状态必绑写入命令、派生状态具计算公式、高敏命令覆盖四维故障切片、对象名与 `01A` 100% 一致、所有口径灰区均 `RESOLVED` |
| **Gate 1C** | 一级导航仅绑一等对象、破坏性操作容器合规、七项界面状态齐全、`mandatoryConcepts` 逐条挂账、单屏无重复事实与零技术黑话 |
| **Gate 3** | 16 条审计完整覆盖、每条均有具体取证（禁空泛占位）、`N/A` 必附四字段依据、`overallStatus` 与 `reworkTargets` 严格自洽 |
| **Gate 4** | 边界 Seed Data 覆盖四类极端样本、源码包含 `ideal / emptyFirstUse / emptyNoMatch / loading / error / conflict409` 六态、反偷懒扫描（`AL-01~04`）与覆盖率公开 |
| **Gate jtbd** | 零上下文隔离声明、每条任务卡 3 步可达（`clicksToReach <= 3`）、操作反馈闭环与无整页复刻取证 |

## 5. 交付结果、质量预期与新业务域扩展

### 5.1 交付预期与下游交接

- **单子系统零内部矛盾**：`SPEC.md` 中的 DDL、API、状态机、权限规则与界面五态完全同源，所有核心条款具备稳定 Markdown 锚点（如 `#state-commands`）；
- **支持局部 DCR 增量重跑**：当执行期发现单个子系统局部规格缺陷并写入 `target: subsystem` DCR 时，工作流按 `impact_scope` 仅重跑受影响阶段，再重新执行融合、16 条审计与 Readiness 签发，不推倒无关阶段；
- **上板移交下游**：收尾调用 `tools/asset_board.py register` 将 `<subsystem>-spec` 登记至 `ASSETS.md`，供 **[L3 交付规划与提单工作流](L3-wf-delivery-planner.md)** 进行跨子系统 C1–C8 一致性审计与拆单。

### 5.2 面向其他业务域的扩展接入范式

后台中台域由 `agentic-admin-spec` 承载；未来面向 C 端前台、纯后端服务或数据管道等其他业务域建设新设计工作流时，只需满足 L2 定义的**五条新设计工作流接入协议**（独立目录零运行态耦合、产出可锚定 `SPEC.md` 与 `outOfScopeList`、自带确定性门禁与独立只读审查、显式声明外部契约依赖、收尾登记 `ASSETS.md`），即可与 `agentic-admin-spec` 平级并存并无缝汇入 `agentic-delivery-planner`。

## 6. 理论依据与业界实践支撑

本工作流的“行走骨架定界 → OOUX 锁词表 → Event Modeling ∥ Floorplans 并发推导”链路，整合了软件工程与企业级交互领域四套成熟方法论：

- **行走骨架（Walking Skeleton）**：[Alistair Cockburn 提出的 Walking Skeleton 模式](https://wiki.c2.com/?WalkingSkeleton)主张先以极薄的端到端切片贯通主要架构组件，再让架构与业务功能并行演进。Stage 0 通过 `00-scope.json` 的演进台阶（`L1-a → L3`）与编号化 `outOfScopeList` 严格落实这一思想，既看清子系统全局，又拒绝一次设计所有远期需求。
- **面向对象用户体验（OOUX / ORCA）**：由 [Sophia Prater 创立的 OOUX 与 ORCA 方法论](https://ooux.com/people/sophiavprater)强调在画页面与写流程之前，先对齐系统的核心对象、关系、操作与属性。本工作流坚持 `01A → (01B ∥ 01C)` 的因果顺序，正是用 OOUX 先锁死唯一领域词表，消除后续流程建模与界面设计之间的语义漂移。
- **事件建模（Event Modeling）**：[Adam Dymitruk 提出的 Event Modeling 方法](https://eventmodeling.org/)通过时间线上的状态变化与信息流蓝图描述系统，专门解决复杂系统随规模增长导致返工成本陡增的问题。Stage 1b 的强流程与正交状态机推导（`01B-flow.json`）据此把命令、持久化状态、派生状态与四维异常前置定死，大幅压缩实现期返工。
- **企业级楼层平面图（SAP Fiori Floorplans）**：[SAP Fiori 设计体系的 Floorplans 规范](https://www.sap.com/design-system/fiori-design-web/v1-71/page-types/floorplan-overview)将高频后台页面抽象为标准化的整页布局模板（如 Dynamic Page 与 Flexible Column Layout），明确不同业务场景下的控件结构与交互容器。Stage 1b/1c 借鉴这一范式建立容器定量路由与五态一冲突规范，彻底消除后台页面的临场发挥与风格割裂。
