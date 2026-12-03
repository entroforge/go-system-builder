# Agentic UI System

一套独立于主业务研发体系之外、**像构建品牌生命体一样构建 UI 的分层分级工程系统（默认技术栈：Vue 3 + TypeScript + Tailwind CSS / CSS Variables）**，基于 ZCode 原生动态工作流构建。

它融合了**品牌与美学系统方法论**（`U1 设计宪法 → U2 视觉语言与多维 Tokens → U3 组件与数字表面体验 → U4 免疫治理与演化` 四层本体、双轨对撞闭环、一核三投射、数字表面表达强度三级衰减、五态反黑产与例外探针）以及**行业设计系统工程范式**（Atomic Design、W3C DTCG 多维主题、Governance as Code、SemVer API Compatibility Diff）。

它同时承担两项职责：
1. **前置准备（`mode = bootstrap`）**：在业务需求开发启动前，按 **三阶分级切片（`mvb` / `standard` / `scale`，其中 `mvb` = MVB「最小可用蓝图」）** 独立完成 U1 设计宪法与概念转化、U2 多维语义 Design Tokens 建模与编译、视觉样板确认（含去色明度与遮标家族感核验），以及首批核心基础组件库的构建、破坏性内容灌测与无障碍验证。
2. **循环迭代（`mode = iterate`）**：下游在组件库目录留下一份组件缺口短说明，或例外记录达到转正次数时，以增量模式独立运行。比对通过后仍更新 `ASSETS.md` 上的 `ui-spec` 和 `component-library` 两行，目录不变。

## 仓库目标结构

```text
agentic-ui-system/
├── README.md                                        # 本文件：项目定位、目录说明与阅读入口
├── AGENTS.md                                        # （后续落地）ZCode 工作区全局指令与 UI 负向禁令
├── blueprint/                                       # 权威方法论与分层架构蓝图（当前已产出 00~05）
│   ├── README.md                                    # 蓝图总索引、U1–U4 分层地图与维护约定
│   ├── 00-总纲与双模式架构.md                         # UI 系统本体 U1–U4、三条认知轨迹、双模式与三阶分级切片
│   ├── 01-U1设计宪法与概念转化规范.md                 # U1：定位取舍、不做清单、一核三投射与接触面耦合光谱
│   ├── 02-U2视觉语言与多维Tokens规范.md               # U2：双轨 DAG 闭包、四维 DTCG Tokens、WCAG 门禁与编译契约
│   ├── 03-U3Vue3组件架构与表面体验规范.md             # U3：L0–L4 五层谱系、四大建设范式、Agent-Native 布局、cn() 三段式、五态反黑产与灌测
│   ├── 04-U4治理演化与资产台账规范.md                 # U4：六态退役机、3 行例外探针、0/1/2 阶检索、僵尸统计与六维回流
│   └── 05-ZCode动态工作流与门禁规范.md                # .dwf.ts 编排、9 类子智能体（含 ui-librarian）、Gate 0~5、规则归属表、唯一路径表与 M0–M3 路线
├── schemas/                                         # （后续落地）规范目录内部使用的结构约定；不对资产看板做 JSON 校验
├── scripts/                                         # （后续落地）确定性门禁校验器（Gate 0~5）、Token 编译器与 AST 僵尸普查脚本
├── tools/workflow-kit/                              # （后续落地）纯 TS 路由/Diff 核心与 .dwf.ts 内联构建器
└── .zcode/
    ├── agents/                                      # （后续落地）9 个专职子智能体 Persona（含盲审、复现与驻守顾问 ui-librarian；盲审终审复用 blind-design-reviewer 新实例）
    └── workflows/
        └── ui-design-system.dwf.ts                  # （后续落地）双模式 × 三阶切片 ZCode 原生动态工作流
```

## 阅读顺序

1. 先读 [blueprint/README.md](blueprint/README.md) 了解 **U1 → U4 四层本体地图** 与蓝图维护边界。
2. 按 `00 → 01 → 02 → 03 → 04 → 05` 顺序阅读，依次建立**分层系统总纲与双模式定位 → U1 设计宪法与概念桥 → U2 视觉语言与多维 Tokens → U3 Vue 3 组件与表面体验 → U4 治理演化与证据分级 → ZCode 工作流与硬门禁**的完整共识。

## 当前状态

- 已完成：`blueprint/` 完整分层设计蓝图（`00` ~ `05`）。
- 待落地：`AGENTS.md`、`schemas/`、`scripts/`、`.zcode/agents/` 与 `.zcode/workflows/ui-design-system.dwf.ts`（详见 [05-ZCode动态工作流与门禁规范.md](blueprint/05-ZCode动态工作流与门禁规范.md) 末尾的 M0–M3 落地路线图）。
