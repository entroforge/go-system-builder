# 02B-可视化建模与图表即代码（Diagram-as-Code）工具链规范

## 一、 为什么文字不够？引入“图表即代码”与“可执行模型”的核心价值

在复杂后台系统设计中，纯文字文档与传统画图存在三个天然缺陷：

- **难以直观呈现“逻辑闭包”与“并发边界”**：多层级嵌套依赖、正交状态机和跨端时序流转，用文字描述极易产生理解偏差。
- **传统画图工具（Visio/ProcessOn）极易腐化**：二进制图片无法做 Git Diff，业务一改图就过时，且 AI 无法直接读取和重构图片里的逻辑。
- **静态图无法阻止“框和线在撒谎”**：普通画图工具只能呈现结果，无法自动检测状态死锁、循环依赖或字段不变量冲突。

因此，本方法论全面引入 **Diagram-as-Code（图表即代码）** 与 **Executable Model-as-Code（可执行逻辑模型）** 双层工具链——**所有架构图、闭包图、状态机和页面线框均以纯文本代码形式存在**，既能随业务代码仓库一起做版本控制，又能通过编译、模拟与静态检查直接提升逻辑严密性。

---

## 二、 全链路工具链选型矩阵（按工作流阶段精准匹配）

单一工具无法通吃所有场景，我们采用 **“Mermaid 做全周期沟通主力，D2 / Salt 做静态排版补位，Stately XState / DBML / dependency-cruiser / Storybook 做逻辑验证升级”** 的组合策略：

| 所属工作流阶段 | 核心表达与验证诉求 | 沟通主力工具 | 逻辑验证与专项补位工具 | 选型理由 |
| :--- | :--- | :--- | :--- | :--- |
| **00 总纲与诊断期** | 范围拆解、演进排期、逻辑闭包与依赖防漂移 | **Mermaid** (`mindmap` / `gantt` / `flowchart`) | **D2**（深层闭包）<br>**Structurizr DSL**（单一模型多视图）<br>**dependency-cruiser**（CI 依赖门禁） | Mermaid 零门槛内联 Markdown；超过 3 层的同心闭包交由 D2；`dependency-cruiser` 扫描真实代码依赖，一旦违反单向闭包或出现循环依赖直接在 CI 报错拦截。 |
| **01A 对象与结构期** | 实体嵌套关系、数据表 ER、不变量压力测试 | **Mermaid** (`erDiagram` / `C4Context`) | **DBML (`dbdiagram.io`) + Zod**（契约同源）<br>**Alloy Analyzer**（核心不变量反例穷举） | DBML 比 Mermaid ER 更严谨，可直接导出 PostgreSQL DDL；Zod 同步驱动 L0 校验与 Mock；Alloy 用于资金/库存/权限的离线形式化反例发现。 |
| **01B 强流程与时间线** | 正交状态跃迁、Event Modeling 时序、并发锁 | **Mermaid** (`stateDiagram-v2` / `sequenceDiagram`) | **Stately / XState**（可执行状态图）<br>**Ilograph**（多视角动态链路透视） | 高敏核心链路（订单/退款/库存）用 XState 替代纯静态状态图，原生支持正交并行区、路径遍历模拟与自动化测试生成；Ilograph 支持同套架构按不同业务流动态切换视角。 |
| **01C / 02C 控盘与原型** | 动作聚类、角色时间线、线框与六态验收 | **Mermaid** (`quadrantChart` / `journey`) | **PlantUML Salt**（纯文本线框）<br>**Storybook + MSW**（六态交互矩阵） | Salt 在高保真前快速锁定 Ant Design 布局；Storybook + MSW 将“五态一冲突”固化为可点击的验收面板。 |

---

## 三、 Mermaid 全周期范式兵器库（不同时期的 7 种实战用法）

Mermaid 远不止画普通流程图。在后台设计的不同时期，灵活选用以下 7 种 Mermaid 图表范式，可以把抽象逻辑直接转化为团队共识：

### 1. 构思与裁剪期：`mindmap`（需求树与阶段边界切分）

**适用时机**：启动 00-总纲、界定 L1-a 做什么 vs 不做什么时，用思维导图一眼看清范围边界。

```mermaid
mindmap
  root((示例项目 L1-a 后台))
    商品模块 Catalog
      必做: SPU/SKU CRUD
      必做: 上下架与临时停用
      必做: 下单原子扣库存
      砍掉: 版本快照与关联推荐
    订单与退款 Commerce
      必做: 极简5态流转
      必做: 导出Excel供线下履约
      必做: 在线原路退款
      砍掉: 超时自动关单与差额退补
    客户与权限 Customer+Identity
      必做: 客户列表与脱敏手机号
      必做: 双角色RBAC与审计
      砍掉: 分销体系与Customer 360
```

### 2. 架构与闭包期：`flowchart` 嵌套 `subgraph`（轻量级逻辑闭包）

**适用时机**：在 Markdown 文档中快速传递“内层事实源、外层单向依赖”的闭包思想（2~3 层嵌套时 Mermaid 表现极佳）。

```mermaid
flowchart TB
    subgraph L2["闭包 4：L2 业财与观测域"]
        direction TB
        Finance["不可变会计分录"]
        subgraph L1a_Commerce["闭包 2：L1-a 交易承诺域"]
            direction TB
            Order["订单状态机与在线退款"]
            subgraph L1a_Catalog["闭包 1（内核）：商品 Item 事实源"]
                SPU["商品主档 SPU"] --> SKU["规格与原子库存 SKU"]
            end
        end
    end
    Order -.->|"下单扣减 / 取消回补"| SKU
    Finance -.->|"只读消费交易事件"| Order
```

### 3. 对象与底座期：`erDiagram`（从 ORCA 矩阵直出数据表关系）

**适用时机**：01A 阶段完成 NOM 嵌套对象矩阵后，用 ER 图锁定外键基数与核心字段（进入 DDL 落库阶段建议升级为 DBML）。

```mermaid
erDiagram
    CATALOG_CATEGORIES ||--o{ CATALOG_PRODUCTS : "包含 0..N"
    CATALOG_PRODUCTS ||--|{ CATALOG_SKUS : "强包含 1..N"
    CATALOG_PRODUCTS {
        bigint id PK
        varchar title
        varchar status "DRAFT|ON_SALE|PAUSED"
    }
    CATALOG_SKUS {
        bigint id PK
        varchar spec_name
        bigint price_cents
        int stock_qty "原子扣减 >= 0"
    }
```

### 4. 强流程与状态期：`stateDiagram-v2`（严密状态机与门禁）

**适用时机**：01B 阶段论证商品或订单生命周期，防止遗漏异常终态或非法跳转。

```mermaid
stateDiagram-v2
    [*] --> DRAFT : 新建商品
    DRAFT --> ON_SALE : 保存并上架 (校验>=1个SKU)
    ON_SALE --> PAUSED : 一键临时停用 (突发品控/缺货)
    PAUSED --> ON_SALE : 恢复售卖
    ON_SALE --> DRAFT : 下架
    PAUSED --> DRAFT : 下架
    DRAFT --> [*] : 物理删除 (仅超管且无历史订单)
```

### 5. 并发与防呆期：`sequenceDiagram`（Event Modeling 端到端时序）

**适用时机**：01B 阶段论证资金/库存敏感链路（如在线原路退款、并发防超退、幂等重试）。

```mermaid
sequenceDiagram
    actor Op as 运营/客服
    participant API as Backoffice API
    participant DB as PostgreSQL (行锁)
    participant Worker as Outbox Worker
    participant Pay as 第三方支付 API

    Op->>API: 发起原路退款 (amount, reason)
    API->>DB: BEGIN + SELECT order FOR UPDATE
    DB-->>API: 校验 0 < amount <= 可退余额
    API->>DB: 插入退款单(PROCESSING, 唯一refund_no) + 写Outbox
    API-->>Op: 返回"退款处理中"
    Worker->>Pay: 调用退款 API (out_refund_no = refund_no)
    Pay-->>API: 异步回调退款成功
    API->>DB: 更新退款单 SUCCEEDED + 累加已退金额
```

### 6. 布局推导期：`quadrantChart` + `journey`（可视化共性聚类与角色时间线）

**适用时机**：01C 阶段向团队论证“为什么这个按钮要放列表行内，那个操作要放独立编辑页”。

- 用 `quadrantChart`（四象限图）做动作聚类论证：

```mermaid
quadrantChart
    title L1-a 商品模块操作共性聚类矩阵
    x-axis "低输入负荷" --> "高输入负荷"
    y-axis "低操作频率" --> "高操作频率"
    quadrant-1 "需拆解或批量化"
    quadrant-2 "控盘类：列表行内直操 (Worklist)"
    quadrant-3 "高危类：强拦截弹窗"
    quadrant-4 "编辑类：左右分栏工作台 (Flat View)"
    "临时停用": [0.15, 0.85]
    "急调可售额": [0.20, 0.90]
    "上下架开关": [0.18, 0.75]
    "新建/配图预览": [0.85, 0.25]
    "物理删除商品": [0.25, 0.15]
```

- 用 `journey`（用户旅程图）验证运营真实一天的时间线痛点：

```mermaid
journey
    title 运营人员早8点至晚6点商品控盘旅程
    section 早晨盘货 (08:00)
      打开商品控盘台看售罄Tab: 5: 运营
      行内急调热销商品可售额: 5: 运营
    section 午间突发 (12:00)
      发现某商品品控异常一键临时停用: 4: 运营
    section 下午上新 (15:00)
      新建商品传缩略图与Banner: 4: 运营
      右侧模拟手机实时预览确认: 5: 运营
```

### 7. 演进排期期：`gantt`（阶段里程碑与垂直切片排期）

**适用时机**：00 总纲与 02A 收口阶段，把 L1-a → L1-b → L2 → L3 的交付节奏可视化。

```mermaid
gantt
    title 示例后台分阶段演进路线
    dateFormat YYYY-MM-DD
    section L1-a 极简基础商城
    商品模块 (Catalog)       :a1, 2026-12-01, 5d
    订单与退款 (Commerce)    :a2, after a1, 5d
    客户与权限 (Identity)    :a3, after a2, 4d
    section L1-b 预约与复杂履约
    预约排期与超时关单       :b1, after a3, 7d
    履约核销与差额退补       :b2, after b1, 7d
    批次登记与一键隔离       :b3, after b2, 5d
```

---

## 四、 专项补位范式：D2（深层闭包）与 PlantUML Salt（页面线框）

### 1. D2：当逻辑闭包超过 3 层时使用

Mermaid 的 `subgraph` 在 4~5 层嵌套时连线极易重叠；D2 用大括号 `{}` 原生表达深层容器，代码结构即闭包结构：

```d2
direction: right
L3_Governance: "闭包 5：L3 风控与自愈域" {
  L2_Finance: "闭包 4：L2 业财与指标域" {
    L1b_Fulfillment: "闭包 3：L1-b 履约与溯源域" {
      L1a_Commerce: "闭包 2：L1-a 交易与承诺域" {
        L1a_Catalog: "闭包 1（内核）：商品 Item 事实源" {
          SPU: "商品主档 (SPU)" { shape: sql_table }
          SKU: "规格与原子库存 (SKU)" { shape: sql_table }
          SPU -> SKU: "1..N 强包含"
        }
        Order: "订单与退款状态机"
      }
      Settlement: "履约核销与差额退补"
    }
    Ledger: "不可变会计分录"
  }
  RiskGate: "高危操作硬拦截闸门"
}
```

### 2. PlantUML Salt：用纯文本直接锁定后台页面布局

在画 Figma 高保真或生成可交互原型之前，用 Salt 把 01C 推导出的 SAP Fiori Floorplans（如 Worklist 控盘台）固化为纯文本线框，前后端零歧义对齐标准组件：

```plantuml
@startsalt
{+
  {/ <b>出售中 (12)</b> | 临时停用 (2) | 已售罄 (1) | 草稿 (3) }
  { "搜索商品名称/编码...    " | [搜索] | . | [+ 新建商品] | [分类管理] }
  {#
    商品信息 | 分类 | 价格区间 | 总可售额 | 状态控制 | 操作
    经典礼盒 A | 爆款分类 | ¥28~¥52 | " 50 " [改] | (X) 上架 | [临时停用] [编辑]
    标准单品 B | 常规分类 | ¥45.00  | "  0 " [改] | ( ) 停用 | [恢复售卖] [编辑]
  }
}
@endsalt
```

---

## 五、 逻辑验证型可视化升级（把“画图”升级为“逻辑引擎”）

为了防止模型停留在纸面，优先按**“低门槛高杠杆”**原则逐步引入以下 3 组可执行可视化工具：

1. **Stately / XState（升级 01B 状态机）**
   - **解决痛点**：Mermaid 状态图只能看不能跑，容易遗漏正交状态组合下的非法跃迁。
   - **落地方式**：用 XState 定义核心交易/退款正交状态机（如 `fulfillment` 与 `refund` 两个并行区），在 Stately Studio 中交互式步进模拟，并自动派生状态路径测试用例。
2. **DBML + Zod（升级 01A 数据模型与校验）**
   - **解决痛点**：ER 图、PostgreSQL DDL 与前端表单校验三处分家，极易漂移。
   - **落地方式**：以 `.dbml` 文件作为表结构与外键/索引可视化源头，一键导出 SQL DDL；以 Zod Schema 作为前后端 L0 契约源头，直接驱动原型表单校验与 Mock 数据生成。
3. **dependency-cruiser + Storybook/MSW（升级 00 闭包与 01C 多态验收）**
   - **解决痛点**：设计期画了单向闭包，写代码时却悄悄引入反向依赖；页面只做了理想态，异常态和 409 冲突无法验收。
   - **落地方式**：在 CI 中配置 `dependency-cruiser` 规则（如禁止 `catalog` 模块导入 `commerce`），用自动化依赖图守卫单向闭包；在 Storybook 中结合 MSW 挂载 6 态调试开关，实现原型级可视化验收。

---

## 六、 嵌入研发闭环的工程落地规范

1. **目录存放约定**：
   - 文档内联图（Mermaid）：直接写在 `docs/requirements/` 或 `docs/architecture/` 的 Markdown 文档内，GitHub / VS Code 原生渲染。
   - 独立建模文件（D2 / DBML / XState / Salt）：统一存放在 `docs/architecture/diagrams/<module>/` 下，按 `.d2`、`.dbml`、`.machine.ts`、`.puml` 命名。
2. **本地与 CI 防漂移**：
   - 本地开发在 VS Code 安装 Markdown Preview Mermaid Support、D2、DBML 与 PlantUML 插件，实现代码与图形双栏实时预览。
   - CI 流水线或 PR 评审时通过 CLI（`mmdc` / `d2` / `dependency-cruiser`）自动编译图表并校验依赖闭包，确保“文档、架构图与代码永远同步”。
3. **AI 协作指令标准**：
   - 后续每启动一个新模块（如 `03A-L1-a` 商品模块）的设计时，强制要求 AI 同步输出：**1 张 Mermaid 范围/状态/时序图 + 1 张四象限聚类图 + 1 张 Salt 页面线框**（高敏链路附 XState/DBML 片段），彻底告别纯文字空谈。
