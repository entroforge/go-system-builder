# Agentic UI System

一套独立于主业务研发体系之外的 **UI 设计系统与组件库工程蓝图（Vue 3 + TypeScript + Tailwind CSS / CSS Variables）**，基于 ZCode 原生动态工作流构建。

它同时承担两项职责：
1. **前置准备（Bootstrap）**：在业务需求开发启动前，独立完成视觉方向定界、三层语义 Design Tokens 建模与编译、视觉样板确认以及首批核心基础组件库的构建与验证。
2. **循环迭代（Iterate）**：在后续原型推导或业务开发过程中发现组件缺口、变体扩展或样式微调时，以增量模式独立运行，通过自动化 API / Token 兼容性比对、渲染与无障碍门禁验证后发布新版 `ui-system-manifest.json`。

## 仓库目标结构

```text
agentic-ui-system/
├── README.md                                  # 本文件：项目定位、目录说明与阅读入口
├── AGENTS.md                                  # （后续落地）ZCode 工作区全局指令与 UI 负向禁令
├── blueprint/                                 # 权威方法论与架构蓝图（当前已产出）
│   ├── README.md                              # 蓝图总索引与维护约定
│   ├── 00-总纲与双模式架构.md                   # 独立定位、双模式生命周期、版本与交接边界
│   ├── 01-视觉风格与Tokens规范.md               # Style Brief、三层 DTCG Tokens、WCAG 对比度与 Tailwind 映射
│   ├── 02-Vue3组件架构与状态矩阵规范.md          # Vue 3 + TS 组件分层、API 契约、状态矩阵与 A11y 规范
│   └── 03-ZCode动态工作流与门禁规范.md           # .dwf.ts 双模式编排、子智能体矩阵、Gate 0~4 与落地路线
├── schemas/                                   # （后续落地）JSON Schema 契约（style-brief / tokens / catalog / manifest / request）
├── scripts/                                   # （后续落地）零依赖确定性门禁校验与 Token 编译器
├── tools/workflow-kit/                        # （后续落地）纯 TS 路由核心与 .dwf.ts 内联构建器
└── .zcode/
    ├── agents/                                # （后续落地）专职子智能体 Persona
    └── workflows/
        └── ui-design-system.dwf.ts            # （后续落地）双模式 ZCode 原生动态工作流
```

## 阅读顺序

1. 先读 [blueprint/README.md](blueprint/README.md) 了解蓝图结构与边界约定。
2. 按 `00 → 01 → 02 → 03` 顺序阅读，依次建立**体系外双模式定位 → 视觉与 Tokens 工程规则 → Vue 3 组件规范 → ZCode 工作流与硬门禁**的完整共识。

## 当前状态

- 已完成：`blueprint/` 完整设计蓝图（`00` ~ `03`）。
- 待落地：`AGENTS.md`、`schemas/`、`scripts/`、`.zcode/agents/` 与 `.zcode/workflows/ui-design-system.dwf.ts`（详见 `blueprint/03-ZCode动态工作流与门禁规范.md` 末尾的分阶段落地路线图）。
