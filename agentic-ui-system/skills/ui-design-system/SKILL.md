---
name: ui-design-system
description: UI 设计系统双模式工程套件。当项目需要从零建立或增量迭代 Vue 3 + TypeScript 设计系统时使用；覆盖 U1 设计宪法、U2 多维 DTCG Tokens 与 Style Showcase、U3 组件契约/实现/独立测试、U4 盲审/消费盲测/治理台账，以及 Gate 0~5 确定性门禁。
when_to_use: 用户提到 UI 设计系统、设计宪法、Design Tokens、Style Showcase、组件库、无障碍灌测、UI 资产看板，或要求运行 ui-design-system 工作流时。
license: MIT
---

# UI Design System

本 skill 是 UI 设计系统工作流的唯一运行时资产包。蓝图、公共铁律、角色人设、Schema、门禁脚本、Token 编译器、资产看板工具和构建器都随 skill 分发；目标项目不需要在根目录另建 `blueprint/`、`schemas/`、`scripts/`、`tools/` 或 `.zcode/agents/`。

资源仓采用可见目录布局：`skills/ui-design-system/` 保存 skill 源包，`workflows/` 保存生成物，顶层 `blueprint/` 保存方法论唯一权威源。安装器会把顶层蓝图合并进 skill 的 `references/blueprint/`，因此安装后的资产地图以下文为准。

工作流不读取、不覆盖也不合并目标项目根 `AGENTS.md`。公共铁律由 `${skillRoot}/references/agents-md.md` 提供，工作流加载角色时显式拼接注入；目标项目的 `AGENTS.md` 继续独立维护。

## 资产地图

| 资产 | 路径 | 用途 |
| --- | --- | --- |
| Skill 入口 | `${skillRoot}/SKILL.md` | 触发契约与使用说明 |
| 公共铁律 | `${skillRoot}/references/agents-md.md` | 所有角色共享的 UI 规则与负向禁令 |
| 方法论蓝图 | `${skillRoot}/references/blueprint/` | U1–U4 与 05 工作流规范 |
| 角色人设 | `${skillRoot}/references/personas/*.md` | 9 类专职角色，全部 `injectAgentsMd: false` |
| JSON Schema | `${skillRoot}/schemas/*.schema.json` | Gate 0~4 的结构契约 |
| 确定性门禁 | `${skillRoot}/scripts/validate_ui_gates.py` | Gate 0~5 与消费仓棘轮 |
| Token 编译器 | `${skillRoot}/scripts/token_compiler.py` | 四维 DTCG 编译与 `--check` 零漂移 |
| 资产看板 | `${skillRoot}/scripts/asset_board.py` | skill 自包含的 `ASSETS.md` 登记工具 |
| 安装器 | `${skillRoot}/scripts/install.py` | 复制 skill、合并蓝图并生成工作流 |
| 工作流构建器 | `${skillRoot}/tools/workflow-kit/build.py` | 内联 `core.ts` 与 `body.ts` |
| 可见生成物 | `<resource>/workflows/ui-design-system.dwf.ts` | 资源仓中的薄编排入口 |

## 安装到真实项目

在 `agentic-ui-system/` 模块根目录执行：

```bash
python3 -S -B skills/ui-design-system/scripts/install.py \
  --target /absolute/path/to/project \
  --ignore-zcode
```

安装器只生成两类运行资源：

```text
<target>/.agents/skills/ui-design-system/
<target>/.zcode/workflows/ui-design-system.dwf.ts
```

更新已安装的 skill 时追加 `--force`。`--ignore-zcode` 只在目标项目 `.gitignore` 追加 `/.zcode/`；安装器不创建、不覆盖也不合并目标项目根 `AGENTS.md`。

## 运行工作流

1. 使用 ZCode 打开 `<target>`。
2. 在工作流 Hub 选择 `ui-design-system`。
3. 传入 `requestPath` 与 `targetDir`，按需指定 `mode`、`tier`、`components`、`baselineRef`。
4. 默认从 `.agents/skills/ui-design-system` 加载资产；安装到其他位置时传入 `skillRoot`。

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `mode` | `bootstrap` | `bootstrap` 全量建立；`iterate` 增量迭代 |
| `tier` | `standard` | `mvb` / `standard` / `scale`，只裁剪检查范围 |
| `requestPath` | 必填 | 相对目标项目根的需求说明或组件缺口短说明 |
| `targetDir` | 必填 | 目标项目根，产物写在其 `ui-system/` 下 |
| `components` | `""` | 逗号分隔组件清单；留空按 tier 展开 |
| `skillRoot` | `.agents/skills/ui-design-system` | skill 资产根，不得含 `..` |
| `baselineRef` | `HEAD` | `iterate` 的 Git ref 或快照目录 |

业务产出只写目标项目：

```text
<target>/ui-system/spec/
<target>/ui-system/components/
<target>/ASSETS.md
```

skill 目录是只读运行时资产，禁止把宪法 JSON、Tokens、组件源码、截图或审查记录写入 skill 包。

## 三类原生 Escalation

UI 工作流保留三个必经人工拍板点，禁止用 `hole()` 或其他替代审批手段跳过：

1. `ESC0-CONSTITUTION-DUAL-PROPOSAL`：U1 设计宪法双竞争方案拍板。
2. `ESC2-STYLE-SHOWCASE-CONFIRMATION`：U2 Style Showcase 视觉样板确认。
3. `ESCI0-BREAKING-CHANGE-APPROVAL`：`iterate` 的 R3 major 破坏性升版批准。

## 验证

在资源仓模块根目录执行一键验证：

```bash
bash skills/ui-design-system/tools/workflow-kit/verify.sh
```

或分别执行：

```bash
python3 -S -B skills/ui-design-system/scripts/test_ui_gates.py -v
python3 -S -B skills/ui-design-system/scripts/test_install.py -v
python3 -S -B skills/ui-design-system/tools/workflow-kit/build.py --check
python3 -S -B skills/ui-design-system/scripts/audit_workflow_design.py
node --experimental-strip-types --test skills/ui-design-system/tools/workflow-kit/core.test.ts
```

安装到目标项目后，使用目标项目中的 `.agents/skills/ui-design-system/` 运行同样的检查；审计时传入 `--workflow .zcode/workflows/ui-design-system.dwf.ts`，构建漂移检查时传入 `--output .zcode/workflows/ui-design-system.dwf.ts`。
