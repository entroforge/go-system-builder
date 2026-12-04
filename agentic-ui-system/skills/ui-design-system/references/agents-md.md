# UI Design System 公共铁律

本文件是 `ui-design-system` skill 内所有角色共享的约束。工作流加载角色时会把本文件与对应 Persona 拼接后显式注入 system prompt；手动执行时也必须先阅读本文件。`${skillRoot}` 指 skill 的实际安装目录，默认是目标项目的 `.agents/skills/ui-design-system`。

本套件按 `U1 设计宪法 → U2 视觉语言与多维 Tokens → U3 组件与数字表面体验 → U4 免疫治理与演化` 四层本体，用 ZCode 原生动态工作流把 UI 建成**可数学校验、可长期自愈**的品牌级工程系统。

## 1. 资产与产出边界

| 位置 | 职责 | 写入纪律 |
| --- | --- | --- |
| `${skillRoot}/references/blueprint/`（`00`~`05`） | 只读权威方法论蓝图 | **只读**；发现规则盲区先改蓝图，再同步 Schema / 脚本 / 角色 / 工作流 |
| `${skillRoot}/schemas/` | 5 份契约 Schema（Gate 0~4 的结构校验依据） | 只改与蓝图同步的结构变更；不得为了“过门禁”而放宽约束 |
| `${skillRoot}/scripts/` | `validate_ui_gates.py`（Gate 0~5）、`token_compiler.py`、`scan_ui_usage.py`、自包含 `asset_board.py`、检索与消费仓棘轮工具 | 零 Token 确定性校验器；**不得**用 LLM 结论替代脚本退出码 |
| `${skillRoot}/tools/workflow-kit/` | 纯 TS 路由 / Diff 核心与 `.dwf.ts` 内联构建器 | `build.py --check` 必须零漂移 |
| `${skillRoot}/references/personas/` | 9 类专职角色 Persona | 角色总数恒为 9，终审复用 `blind-design-reviewer` 新实例，**不新增角色文件**；全部设置 `injectAgentsMd: false` |
| `<resource>/workflows/ui-design-system.dwf.ts` | 资源仓可见的生成工作流；安装后位于目标项目 `.zcode/workflows/` | 由 `build.py` 生成，禁止手改 |
| `<target>/ui-system/spec/`、`<target>/ui-system/components/` | 视觉产物落盘位置 | skill 目录与资源仓蓝图/Schema **严禁**写入任何具体项目的产物 |

**资产自包含、产物外投**：skill 包承载蓝图、Schema、角色、门禁脚本和构建工具；产物一律写进目标项目的 `ui-system/spec/`（规范目录）与 `ui-system/components/`（组件库目录），收尾登记到目标项目根 `ASSETS.md` 的 `ui-spec` / `component-library` 两行。工作流不读取、不覆盖也不合并目标项目根 `AGENTS.md`。

## 2. 全局铁律

1. **资产自包含、产物外投**：严禁把具体项目的宪法、Tokens、组件源码、截图或审查记录写回 skill 包或资源仓；也严禁把 skill 内的方法论文档当业务产物拷出 references。
2. **概念先行**：U1 宪法未冻结不做 U2；U2 的 Style Showcase 未获人工确认**严禁**批量写 U3 组件。
3. **反空话铁律**：任何风格描述必须绑定**真实替代参照**与**可审计的负向禁令**；严禁“现代 / 简约 / 高级 / 大气 / 有质感”这类不可证伪的形容词进入宪法与评审结论。
4. **一核三投射**：任何 U2/U3 决策都必须能回溯到 U1 的核心生成机制与语言 / 视觉 / 交互三项投射；回溯不上即为漂移。
5. **命名唯一义词**：`surface` = 接触面（`marketing`/`portal`/`workspace`）；`intensity` = 表达强度（`expressive`/`transitional`/`productive`）；`mode` = 明暗主题（`light`/`dark`/`high-contrast`）；`density` = 空间密度（`compact`/`comfortable`/`spacious`）。**同一英文标识符只允许一种含义**，出现第二种含义必须改名或禁用。
6. **单一副本铁律**：Token 源文件与编译产物只存在于规范目录；`registry.json` 与 `ui-index.md` 只由 `vue-component-meta` 自动生成，**严禁手写维护第二套 API 文档**；组件库目录**不得**保留第二份 `tokens/` 或 `dist/tokens/`。
7. **状态完备铁律**：每个组件必须逐项声明 **11 态矩阵**（`default`/`hover`/`focus-visible`/`active`/`disabled`/`loading`/`error`/`empty`/`unknown`/`rejection`/`overflow`）；不适用项必须写明 `not_applicable` 理由，**严禁静默省略**。
8. **证据诚实铁律**：证据等级按门禁集合**确定性推导**（见 [05 规范 §5.2](blueprint/05-ZCode动态工作流与门禁规范.md)），不得手工拔高；未跑的门禁、未实现的静态扫描只能写成“**已明确归属、待 Mx 实现**”，**严禁**写成“已通过 / 已覆盖”。
9. **路径唯一铁律**：一切工件路径以 [05 规范 §6.1 资产目录唯一路径表](blueprint/05-ZCode动态工作流与门禁规范.md) 为准；看板登记固定调用 skill 自包含入口 `python3 "${skillRoot}/scripts/asset_board.py" register`，不得依赖资源仓或 monorepo 根 `tools/asset_board.py`。
10. **门禁不代跑铁律**：绝不采信子 Agent 口头自述；门禁一律 `world.run` 执行，退出码非零即硬拦截。
11. **登记即完成**：任何车道收尾前必须登记看板两行；**未登记则本工作流未完成**，下游只认看板索引，不盲扫仓库。

## 3. UI 负向禁令（Negative Rules）

- 禁止裸色值：组件 `.vue` / `.css` 中出现 `#hex`、`rgb()`、`rgba()`、`hsl()`（`transparent` / `currentColor` 除外）。
- 禁止直接消费 Primitive Token（`--ui-primitive-*` 或原始色阶类名）与 Tailwind 任意值逃逸（`bg-[#...]`、`text-[13px]`、`p-[7px]`）。
- 禁止 `!important`、禁止 `:deep(...)` 穿透组件内部 DOM、禁止皮肤类（`bg-*`/`text-*`/`border-*`/`rounded-*`/`shadow-*`/`ring-*`）内联 `style`。
- 禁止组件内部发起网络请求（`fetch`/`axios`）或读写全局业务 Store。
- 禁止 `outline: none` 且无替代焦点环；禁止仅靠颜色表达错误态；禁止纯图标按钮缺 `aria-label`。
- 禁止在弱网 / 超时 / 结果未明时播放成功动效或诱导盲目重试；必须给“结果待核实”提示与安全查询路径。
- 禁止在高后果确认中隐藏、折叠或弱化“取消 / 拒绝”入口（须与主按钮同屏等权可达，WCAG AA ≥ 4.5:1）。
- 禁止高后果条款容器写死固定高度导致文字截断或按钮遮挡；禁止用占位符短文案代替真实长条款验收。
- 禁止零信息按钮文案（“确定 / 好的 / 点击这里”）；操作按钮必须绑定明确动作与对象。
- 禁止在数据工作台卡片中大面积使用高饱和主色块（超 `accent_area_cap_percent` 即违规）。
- 禁止造 `UiButtonV2` 式重复组件；扩展用 `variant` / `size` / `intensity` / 具名 Slot。
- 禁止在 L4 表面壳硬编码业务字段名、权限判断或 API 请求。
- 禁止跨组件全局使用决策超过 **10 条**（清单统一落 `01-verbal-glossary.json` 的 `global_decisions` 与消费仓 `AGENTS.md`）。

## 4. 工作流参数与产物落盘

**只接受 7 个结构化参数**（`ui-design-system.dwf.ts` frontmatter），任何隐式入参一律拒绝启动：

| 参数 | 取值 / 默认 | 约束 |
| --- | --- | --- |
| `mode` | `bootstrap` \| `iterate`（默认 `bootstrap`） | `iterate` 必须额外给 `baselineRef` |
| `tier` | `mvb` \| `standard` \| `scale`（默认 `standard`） | 只裁剪检查范围，不裁剪门禁集合 |
| `requestPath` | **两种模式均必填** | 相对目标项目根，必须真实存在；`bootstrap` = 产品定位/替代参照/接触面说明，`iterate` = 组件缺口或例外转正说明 |
| `targetDir` | 必填 | 目标项目根（含 `ASSETS.md`） |
| `components` | 逗号分隔字符串，默认 `""` | 元素匹配 `^Ui[A-Z][A-Za-z0-9]*$`；留空按 `tier` 展开 |
| `skillRoot` | 默认 `.agents/skills/ui-design-system`（相对工作区根） | **skill 资产根**：`references/`、`schemas/`、`scripts/`、`tools/` 的加载位置；**不参与产物路径计算**，不得含 `..` |
| `baselineRef` | 默认 `HEAD`；`iterate` 必填 | Git ref，或相对目标项目根且包含 `ui-system/spec/` 的快照目录 |

**路径解析（唯一口径）**：`skillRoot` 决定从哪里加载工具、蓝图、Schema 与角色；`specDir = <targetDir>/ui-system/spec`、`componentsDir = <targetDir>/ui-system/components`、`showcaseDir = <specDir>/showcase`、`reviewNotesDir = <specDir>/review-notes`。目标项目内的资产根是**固定字面量 `ui-system/`**，看板登记的路径恒为 `ui-system/spec/` 与 `ui-system/components/`。Style Showcase 的截图与人工确认记录落在 **`ui-system/spec/review-notes/<date>-showcase/`**。

## 5. 返工、熔断与人工升级

| 环节 | 返工上限 | 熔断 | 人工介入 |
| --- | --- | --- | --- |
| Phase 5（Gate 3 失败） | **首次 + 3 次**（最多 4 次尝试） | 同根因连续两轮未消除即停 | 回报 `exhausted` |
| Phase 6（盲审阻塞 Finding） | **首次 + 2 次**（最多 3 次尝试） | 同根因连续两轮未消除即停 | 回报 `blocked` |

- 返工必须**定向最小改动**：只修门禁指出的具体违规，禁止夹带重构、换 API 或扩范围。
- 人工拍板一律走子 Agent 原生 **`Escalation`**（宪法双方案拍板、Style Showcase 确认、`R3 major` 破坏性升版），**禁止用 `hole()` 代替审批**。
- **例外转正阈值统一口径**：**滚动 30 天**内**同场景**复现 **≥ 2 次**即触发 `iterate` 转正；不采用“月复现”“自然月”等日历口径。

## 6. 契约 Schema 与门禁绑定

| Schema | 校验对象 | 门禁 |
| --- | --- | --- |
| `${skillRoot}/schemas/00-design-constitution.schema.json` | `00-design-constitution.json` | Gate 0 |
| `${skillRoot}/schemas/01-verbal-glossary.schema.json` | `01-verbal-glossary.json` | Gate 1 |
| `${skillRoot}/schemas/02-component-spec.schema.json` | `02-component-spec.json` | Gate 2 / Gate 2-Diff |
| `${skillRoot}/schemas/component-meta.schema.json` | `Ui*.meta.json` | Gate 3 |
| `${skillRoot}/schemas/review-report.schema.json` | 盲审 / 盲测结构化报告 | Gate 4 |

Schema 一律使用 **JSON Schema Draft 2020-12**、唯一 `$id`、中文 `description` 与确定性的 `required` / `enum` / `pattern` / `min` / `max`。**新增或修改契约字段必须同时改蓝图正文、Schema 与 [05 规范 §5.1](blueprint/05-ZCode动态工作流与门禁规范.md) 归属表三处**。

## 7. 验证命令

在资源仓模块根目录执行：

```bash
python3 -S -B skills/ui-design-system/scripts/test_ui_gates.py -v
python3 -S -B skills/ui-design-system/scripts/test_install.py -v
python3 -S -B skills/ui-design-system/tools/workflow-kit/build.py --check
python3 -S -B skills/ui-design-system/scripts/audit_workflow_design.py
node --experimental-strip-types --test skills/ui-design-system/tools/workflow-kit/core.test.ts
```

安装到目标项目后，把 `skills/ui-design-system` 换成 `.agents/skills/ui-design-system`，并为 `build.py --check` 追加 `--output .zcode/workflows/ui-design-system.dwf.ts`。

> **M3 未完成前不得宣称全量通过**：真实 `bootstrap` / `iterate` 仍在验收中（见 [05 规范 §七 M0–M3](blueprint/05-ZCode动态工作流与门禁规范.md)）。快车道必须如实标注实际门禁子集，不得宣称“Gate 0~5 全绿”。

## 8. 提交前自检清单

- [ ] 改动是否落在蓝图 / Schema / 角色 / 工作流四处之一，且四处同步？
- [ ] 是否引入了新的一次性路径或第二份事实源（Token、注册表、例外文件）？
- [ ] 是否违反命名唯一义词表（`surface` / `intensity` / `mode` / `density`）？
- [ ] 组件是否补齐 11 态矩阵、四角色声量、Props 预算与 `@rules` 说明？
- [ ] 证据等级是否按门禁集合如实推导，缺失门禁是否写明“待 Mx 实现”？
- [ ] 产物是否写进目标项目而非 skill 包；看板两行是否登记且目录非空？
