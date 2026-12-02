# 03-ZCode 动态工作流与门禁规范

## 一、 L2 工作流完成契约声明

为保证与 `go-system-builder`、`agentic-admin-spec` 或任意外部项目无缝衔接，本工作流声明如下完成契约：

| 声明项 | 规范定义 |
| --- | --- |
| **工作流标识** | `ui-design-system` |
| **运行模式** | `mode: "bootstrap" \| "iterate"` |
| **目的** | 独立建立或增量迭代项目的视觉风格、三层 Design Tokens 与 Vue 3 + TypeScript + Tailwind/CSS Vars 组件库；不编写具体业务页面，不替代业务架构与业务 E2E |
| **输入** | `bootstrap`：产品定位/视觉约束、技术栈配置；`iterate`：当前 `ui-system-manifest.json`、`component-catalog.json` 与本次 `component-request.json`（或外部 DCR） |
| **输出** | `00-style-brief.json`、`tokens/*.tokens.json`、`dist/tokens/*`、Vue 3 组件源码与测试、Playwright 视觉/A11y 报告、`handoff/component-catalog.json`、`handoff/ui-system-manifest.json` |
| **覆盖关注点** | `S2`（UI 风格、Tokens 与组件规范）、`S6`（可运行组件包与单元测试）、`S7`（浏览器渲染、视觉截图与 A11y 独立验证） |
| **完成条件（`done_when`）** | 风格方向/样板（`bootstrap`）或破坏性变更（`iterate`）经人明确确认；Gate 0~4 确定性门禁全绿；Typecheck + Vitest + Playwright + `axe-core` 全通过；独立 `design-reviewer` 审查通过（阻塞项经 `confirmer` 复现并清零）；`ui-system-manifest.json` 版本链完整 |
| **后继消费方** | 外部主体系（`Program Assembly` / `Implementation`）或原型推导工作流（`agentic-admin-spec`） |

---

## 二、 ZCode 原生 `.dwf.ts` 运行时契约与 `workflow-kit` 模式

与 `agentic-admin-spec` 保持一致的 ZCode 原生工程约束：

1. **三层运行时载体**：
   - `AGENTS.md`：全局 UI 铁律与负向禁令（禁裸色值、禁跳过 A11y、禁在组件内写业务请求）；
   - `.zcode/agents/*.md`：专职子智能体双重身份文件（脚本运行时通过 `files.read()` 读取并剥离 frontmatter 后注入 `agent(name, { system })`）；
   - `.zcode/workflows/ui-design-system.dwf.ts`：通过 `tools/workflow-kit/build.py` 将可单测的纯 TS 路由/Diff 核心与工作流正文内联拼装，禁止手写散落重复逻辑，CI 使用 `--check` 保证零漂移。
2. **ZCode `.dwf.ts` 硬语法要求**：
   - 首行必须包含 `/* zcode-workflow ... */` frontmatter，声明 `mode`、`requestPath`、`targetDir`、`components` 等结构化参数；
   - 使用顶层 `await` + 最终 `return`；使用 `phase()`、`agent()`、`ask<T>()`、`world.run()`（命令名须为编译期字面量，如 `"python3"`、`"pnpm"`、`"npx"`、`"git"`）、`files.*`；
   - `report(item, artifactId?)` 为同步调用（不加 `await`）；`await artifact.file(id, path, { title, description, primary })` 采用三参形式，单次运行至多一个 `primary: true`；
   - 人工拍板一律走原生 **`Escalation`**，不使用 `hole()` 替代审批。

---

## 三、 双模式端到端编排拓扑

```mermaid
flowchart TB
    PRE["Phase Preflight: 读取参数与现有 Manifest / Request"] --> SPLIT{"mode?"}

    SPLIT -->|"bootstrap"| P0["Phase 0: Style Brief 与负向禁令<br/>(brand-strategist + Gate 0)"]
    P0 -.->|"风格方案二选一 / 方向拍板"| ESC0(["原生 Escalation"])
    ESC0 -.-> P0
    P0 --> P1["Phase 1: 三层 DTCG Tokens + 编译 + WCAG 校验<br/>(token-architect + Gate 1)"]
    P1 --> P2["Phase 2: 最小 Style Showcase 渲染与确认<br/>(ui-system-architect + Playwright 截图)"]
    P2 -.->|"视觉样板人工确认"| ESC1(["原生 Escalation"])
    ESC1 -.-> P2
    P2 --> P3

    SPLIT -->|"iterate"| I0["Phase I0: 增量需求解析与兼容性定级<br/>(ui-system-architect + Gate 2-Diff)"]
    I0 -.->|"存在 Breaking Change (major)"| ESC2(["原生 Escalation<br/>人工批准破坏性升版"])
    ESC2 -.-> I0
    I0 -->|"若涉及 Tokens 调整"| P1
    I0 -->|"仅组件新增/修改"| P3

    P3["Phase 3: 组件 API 契约与全状态矩阵<br/>(ui-system-architect + Gate 2)"] --> P4["Phase 4: 按组件并行实现与独立测试<br/>(component-builder ∥ test-builder)"]
    P4 --> P5["Phase 5: 确定性净度、单测、渲染与 A11y 门禁<br/>(world.run: Gate 3)"]
    P5 -->|"失败定向返工 (≤3轮)"| P4
    P5 --> P6["Phase 6: 独立交叉审查<br/>(design-reviewer → confirmer 复现 → 定向修复 ≤2轮 → fresh-reviewer)"]
    P6 --> P7["Phase 7: 生成 Catalog 与发布 Manifest<br/>(Gate 4 → ui-system-manifest.json + component-catalog.json)"]
```

### 关键编排规则

1. **有界循环与防死磕**：
   - Phase 5（构建/单测/A11y 失败）定向返工上限 **3 轮**；
   - Phase 6（独立设计审查阻塞 Finding）修订上限 **2 轮**；
   - 超过上限或同一根因连续两轮未消除，立即停止循环，保留现场证据与失败报告返回 `exhausted` / `blocked`，交由人工介入。
2. **按组件并行与写范围隔离**：
   - Phase 4 中多个相互独立的组件（如 `UiButton`、`UiInput`、`UiBadge`）可并发派发 `component-builder`（每个 Assignment 严格限定只写自己组件目录 `src/components/<Name>/`），避免写冲突；
   - 公共桶文件（`src/index.ts`、`handoff/component-catalog.json`）在并行批次完成后由串行收口步骤统一更新。
3. **测试与实现分离**：
   - `component-builder` 只写组件源码与预览故事（`.stories.ts` / showcase 示例）；
   - `test-builder` 在独立上下文中依据 `01-component-spec.json` 的状态矩阵和键盘交互契约编写 Vitest 单测与 Playwright A11y/视觉断言，防止“按自己的实现凑测试”。

---

## 四、 专职子智能体矩阵（`.zcode/agents/`）

| 角色文件 | 负责阶段 | 核心职责 | 写范围与独立性要求 |
| --- | --- | --- | --- |
| `brand-strategist.md` | Phase 0 | 提炼视觉定位、密度基调、双方案对比与负向禁令 | 只写 `00-style-brief.json`；方向未定必须 `Escalation` |
| `token-architect.md` | Phase 1 | 维护 W3C DTCG 三层 Tokens（含 Light/Dark），根据 WCAG 报错微调色阶 | 只写 `tokens/*.tokens.json`，不手改 `dist/tokens/*` |
| `ui-system-architect.md` | Phase 2 / I0 / 3 | 规划组件分层、设计 Vue 3 Props/Events/Slots 与全状态矩阵、分析迭代影响面 | 只写 `01-component-spec.json` 与 Showcase 壳 |
| `component-builder.md` | Phase 4 | 按契约实现 Vue 3 + TS + Tailwind/CSS Vars 组件与预览示例 | 仅限本次 Assignment 指定的组件目录 |
| `test-builder.md` | Phase 4 | 按契约编写 Vitest 单元测试与 Playwright 渲染/键盘/A11y 用例 | **独立于 `component-builder`**，只写测试文件 |
| `design-reviewer.md` | Phase 6 | 独立审查视觉一致性、组件 API 易用性、状态完整度与截图效果 | **严格只读**源码与 Tokens，只输出审查报告 |
| `confirmer.md` | Phase 6 | 仅针对阻塞级 Finding 独立复现证据（标注 `verified` / `unconfirmed`） | 新上下文，不修复代码、不静默删除 Finding |

> 修订完成后，由未看过早期稿件的新实例 `design-reviewer`（带轮次命名，如 `设计终审·fresh`）做最终核验，并在 Manifest 中记录 `reviewer_assignment`。

---

## 五、 确定性硬门禁规格（Gate 0 ~ Gate 4）

所有确定性检查通过 `world.run` 执行，退出码非零即拦截，不采信子 Agent 的口头自述：

### Gate 0：Style Brief 定界尺（`scripts/validate_ui_gates.py --gate 0`）
- 校验 `00-style-brief.json` 符合 JSON Schema；
- 校验目标端、密度、主题列表与前端栈非空；
- 校验 `negativeRules` 不少于 3 条且不含纯空泛词黑名单。

### Gate 1：Tokens 完整性与 WCAG 对比度尺（`--gate 1` + `token_compiler.py`）
- 校验 `primitive` / `semantic` / `component` 符合 W3C DTCG 结构；
- 校验所有 `{token.ref}` 引用存在且无环，且 Semantic 层不出现裸写未登记色值；
- **数学计算 WCAG 2.1 对比度**：遍历所有预设文本/背景与控件/背景配对（同时覆盖 Light 与 Dark），低于 4.5:1（正文/按钮/状态）或 3.0:1（边框/图标）直接报错并输出当前比值；
- 确定性编译 `dist/tokens/tokens.css`、`dist/tokens/tailwind-theme.css` 与 `dist/tokens/tokens.ts`。

### Gate 2：组件契约与 API Compatibility Diff 尺（`--gate 2`）
- 校验 `01-component-spec.json` 中每个组件包含 Props、Events、Slots、ARIA 角色与完整状态矩阵；
- 校验每个组件的 `forbidden` 与 `not_applicable` 均附带明确理由；
- **`iterate` 模式专属（`--gate 2-diff`）**：将新契约与当前已发布 `handoff/component-catalog.json` 比对，自动输出 `diff-report.json`（标明 `patch` / `minor` / `major` 及具体 breaking 项）。

### Gate 3：源码净度、单测与真实浏览器渲染/A11y 尺（`--gate 3` + `pnpm`）
1. **样式净度静态扫描**：扫描 `src/components/**/*.{vue,css}`，发现裸 `#hex`、`rgb()`、`hsl()`、Tailwind 任意值逃逸（如 `bg-[#...]`）或 `!important` 立即失败；
2. **代码边界扫描**：扫描组件源码，禁止直接出现 `fetch(`、`axios` 或业务 Store 导入；
3. **编译与单元测试**：`world.run("pnpm", ["typecheck"])` 与 `world.run("pnpm", ["test:unit"])`；
4. **真实渲染与无障碍检查**：启动组件预览服务，运行 Playwright 校验全部新增/变更组件在 Desktop + Mobile 与 Light + Dark 下的渲染（断言零 Console Error / Page Error），执行 **`axe-core`** 断言零 `critical` / `serious` 违规，并保存截图至 `reports/visual/`。

### Gate 4：发布 Manifest 一致性尺（`--gate 4`）
- 校验 `handoff/ui-system-manifest.json` 与 `handoff/component-catalog.json` 符合 Schema；
- 校验版本链（`version` 符合 SemVer，`iterate` 模式下 `supersedes` 正确指向上一版且版本号递增）；
- 校验 Manifest 中引用的 Tokens、组件导出路径、Playwright/A11y 报告与 `reviewer_assignment` 真实存在。

---

## 六、 核心交接契约结构

### 1. `handoff/ui-system-manifest.json`（对外唯一版本事实源）

```json
{
  "schema_version": "1.0",
  "workflow_version": "1",
  "mode": "iterate",
  "version": "1.1.0",
  "change_level": "minor",
  "supersedes": "1.0.0",
  "request_id": "CR-2026-003",
  "stack": {
    "framework": "vue3",
    "language": "typescript",
    "styling": "tailwind-css-vars"
  },
  "tokens": {
    "dtcg_dir": "tokens/",
    "css_entry": "dist/tokens/tokens.css",
    "tailwind_theme": "dist/tokens/tailwind-theme.css",
    "ts_entry": "dist/tokens/tokens.ts"
  },
  "catalog_path": "handoff/component-catalog.json",
  "package_entry": "src/index.ts",
  "changed_components": ["UiDateRangePicker"],
  "breaking_changes": [],
  "affected_components": [],
  "verification": {
    "gates_passed": ["gate-1", "gate-2", "gate-2-diff", "gate-3", "gate-4"],
    "a11y_report": "reports/a11y/v1.1.0.json",
    "visual_evidence_dir": "reports/visual/v1.1.0/",
    "reviewer_assignment": "设计终审·fresh·v1.1.0"
  },
  "status": "published"
}
```

### 2. `handoff/component-request.json`（下游触发循环迭代的输入）

```json
{
  "schema_version": "1.0",
  "request_id": "CR-2026-003",
  "source": "agentic-admin-spec/modules/03A-L1a-catalog",
  "type": "add_component",
  "summary": "运营筛选区需要支持快捷区间（近7天/近30天）的日期范围选择器",
  "target_components": ["UiDateRangePicker"],
  "required_states": ["default", "hover", "focus-visible", "disabled", "error"],
  "constraints": ["支持键盘日期导航", "遵循 compact 密度与语义 Tokens"]
}
```

---

## 七、 分阶段落地路线图（M0 → M3）

| 里程碑 | 交付目标 | 验收标准 |
| --- | --- | --- |
| **M0：契约与底座** | 编写 `AGENTS.md` 与 5 份 JSON Schema（`style-brief`、`component-spec`、`component-request`、`component-catalog`、`ui-system-manifest`） | Schema 自测通过，示例 JSON 校验无误 |
| **M1：确定性门禁与编译器** | 实现 `scripts/token_compiler.py` 与 `scripts/validate_ui_gates.py`（Gate 0~4，含 WCAG 2.1 对比度、裸色扫描、API Diff）及单元测试 | `python3 scripts/test_ui_gates.py -v` 全绿，能准确拦截低对比度、裸 hex 与 Breaking Props |
| **M2：Vue 3 预览沙盒与 ZCode 工作流** | 搭建最小 Vue 3 + Vite + Tailwind + Vitest + Playwright/`axe-core` 工程骨架；编写 7 个 `.zcode/agents/*.md` 与 `tools/workflow-kit` 构建 `ui-design-system.dwf.ts` | `build.py --check` 零漂移；门禁脚本可端到端驱动真实 Vue 3 组件校验 |
| **M3：双模式实战验收** | 在 ZCode 平台真实运行一次 `bootstrap`（交付首批核心组件 `v1.0.0`）与一次 `iterate`（消费 `CR` 增量新增 1 个组件 `v1.1.0` + 模拟 1 次 Breaking Change 触发 `Escalation`） | 两轮真实运行均产出完整 Manifest、截图与零违规 A11y 报告 |
