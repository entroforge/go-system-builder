# 01-视觉风格与 Tokens 规范

## 一、 反“空话风格”铁律

AI 在做 UI 设计时最容易陷入两种失效模式：一是用“现代、简约、科技感、大气”等无法验证的形容词敷衍风格定义；二是直接照搬某个现成组件库的默认蓝色与圆角，导致所有项目长得一模一样。

为根治这两类问题，本规范规定：**视觉风格必须先收敛为结构化的 `00-style-brief.json`（含可量化决策与负向禁令），再编译为三层 W3C DTCG Design Tokens，并通过纯脚本数学校验与真实渲染样板验收。**

---

## 二、 Style Brief（`00-style-brief.json`）规范

在 `bootstrap` 模式的 Phase 0，必须产出经人工确认的风格定界文件，核心字段包括：

| 维度 | 必须给出的具体决策（禁止空词） | 示例 |
| --- | --- | --- |
| **产品气质与密度** | 明确目标场景与默认信息密度（`compact` / `comfortable` / `spacious`） | 运营中台高密度数据工作台，默认 `compact`（表头 36px、行高 40px） |
| **色彩策略** | 中性色倾向（冷灰 / 暖灰 / 纯灰）、主强调色色相与使用面积上限、语义状态色映射 | 冷灰 Slate 基底，克制靛蓝主色（单屏高饱和面积 < 10%），清晰区分 success/warning/danger/info |
| **排版层级** | 字体栈（含等宽数字 `tabular-nums` 要求）、基础字号与缩放比、标题/正文/辅助信息字重梯度 | 无衬线 UI 字体 + 等宽数字用于金额与 ID，14px 基准、1.25 阶梯 |
| **形状与层次** | 圆角体系（锐利 2–4px / 温和 6–8px / 圆润 12px+）、层次表达方式（1px 边框优先 vs 阴影优先） | 1px 细边框为主层级，浮层使用低扩散阴影，常规控件统一 `6px` 圆角 |
| **主题支持** | 明确是否首期支持 `light` / `dark` 双主题及默认主题 | 首期支持 `light` + `dark`，通过 `data-theme="dark"` 或 `.dark` 切换 |
| **负向视觉禁令** | 至少 3 条可执行、可审计的“明确不做”规则 | 禁止使用渐变按钮；禁止大面积高饱和卡片背景；禁止在组件源码中直接写裸 hex/rgb |

**人工确认规则**：如果业务方未给出明确视觉方向，Agent 不得追问“你喜欢什么颜色”，而应基于产品定位提出 **2 套在密度、色彩倾向与层次表达上存在实质差异的方案**（附推荐项与取舍理由），通过 `Escalation` 请人拍板。

---

## 三、 三层 W3C DTCG Design Tokens 架构

所有设计变量统一采用 **W3C Design Tokens Community Group (DTCG)** JSON 格式，严格划分为三层，禁止跨层乱引：

```text
Layer 1: Primitive Tokens（基础色板与物理刻度）
   ↓  （仅允许 Semantic 层引用，严禁组件源码直接消费）
Layer 2: Semantic Tokens（语义角色与主题映射）
   ↓  （组件默认消费层，随 Light / Dark 主题切换值）
Layer 3: Component Tokens（少量高频组件专属覆写，按需定义）
```

### 1. 各层职责与命名约定

| 层级 | 文件路径 | 职责与命名示例 | 消费边界 |
| --- | --- | --- | --- |
| **Primitive** | `tokens/primitive.tokens.json` | 原始色阶、字号、间距、圆角、字重、时长物理值。例：`color.slate.900`、`space.4`（`16px`）、`radius.md`（`6px`） | **仅允许在 Semantic 层被引用**；组件代码中直接引用 Primitive 视为门禁违规 |
| **Semantic** | `tokens/semantic.light.tokens.json`<br>`tokens/semantic.dark.tokens.json` | 按界面用途命名，解耦视觉颜色与业务语义。例：`bg.canvas`、`bg.surface`、`bg.subtle`、`fg.primary`、`fg.muted`、`border.default`、`accent.primary`、`status.danger.bg`、`status.danger.fg` | **组件与业务页面的唯一合法默认消费层** |
| **Component** | `tokens/component.tokens.json` | 仅用于需要跨页面保持精细一致的组件局部变量（如 `table.header.bg`、`input.focus.ring`、`modal.backdrop`） | 仅在对应组件内部使用，避免过度膨胀 |

### 2. 必须覆盖的最小 Token 类别

- **色彩（Color）**：`bg.*`（画布/表面/浮层/悬停/禁用）、`fg.*`（主文本/次文本/占位符/反色文本）、`border.*`（默认/弱化/强调/聚焦）、`accent.*`（主色/悬停/按下/浅底）、`status.*`（`success` / `warning` / `danger` / `info` 各自的 `bg`、`fg`、`border`）。
- **排版（Typography）**：`font.family.sans`、`font.family.mono`、`font.size.*`（`xs` 到 `2xl`）、`font.lineHeight.*`、`font.weight.*`。
- **空间与布局（Spacing & Layout）**：以 `4px` 为基准步进的间距刻度、容器内边距语义、面板间距。
- **形状与层次（Radius & Elevation）**：`radius.sm / md / lg / full`、`shadow.sm / md / lg`、`zIndex.dropdown / sticky / modal / toast`。
- **动效（Motion）**：`duration.fast`（`120ms`）、`duration.normal`（`200ms`）、`easing.standard`，并强制尊重 `prefers-reduced-motion`。

---

## 四、 WCAG 2.1 数学对比度硬门禁（Gate 1）

色彩可读性不靠人眼目测或大模型口头保证，必须由确定性脚本直接解析 `tokens/semantic.*.tokens.json` 的最终 RGB 值，按 WCAG 2.1 相对亮度公式计算对比度：

1. **常规正文配对**（如 `fg.primary` / `fg.secondary` 置于 `bg.canvas` / `bg.surface` / `bg.subtle`）：对比度 **≥ 4.5:1**（WCAG AA）。
2. **反色主按钮配对**（`accent.primary.fg` 置于 `accent.primary.bg` / `accent.primary.hover`）：对比度 **≥ 4.5:1**。
3. **语义状态配对**（`status.*.fg` 置于 `status.*.bg`）：对比度 **≥ 4.5:1**。
4. **UI 控件边界与图标配对**（`border.default`、`border.focus`、`fg.muted` 置于 `bg.surface`）：对比度 **≥ 3.0:1**。
5. **双主题全覆盖**：若声明支持 `dark` 主题，Light 与 Dark 两套 Semantic Tokens 必须分别全量通过上述阈值。

---

## 五、 Tailwind CSS + CSS Variables 工程编译契约

为同时兼顾 Tailwind 的开发效率与 CSS Variables 的运行时零开销换肤能力，Token 编译器（`scripts/token_compiler.py`）负责从 JSON 单一事实源自动生成三份产物（严禁手改生成产物）：

### 1. `dist/tokens/tokens.css`（运行时语义变量源）

- 在 `:root`（默认 Light）与 `[data-theme="dark"], .dark` 下分别输出全部 Semantic & Component CSS Variables（前缀统一为 `--ui-*`，如 `--ui-bg-surface`、`--ui-fg-primary`、`--ui-accent-primary`、`--ui-radius-md`）。
- 不把原始 Primitive 色阶暴露给组件默认样式类，减少误用面。

### 2. `dist/tokens/tailwind-theme.css`（Tailwind v4 `@theme` 映射，或兼容 Tailwind v3 preset）

将语义 CSS Variables 映射为 Tailwind 工具类，使 Vue 3 组件可以直接书写语义化类名，同时天然支持主题切换：

```css
/* 由 token_compiler.py 自动生成，禁止手动编辑 */
@theme inline {
  --color-canvas: var(--ui-bg-canvas);
  --color-surface: var(--ui-bg-surface);
  --color-fg-primary: var(--ui-fg-primary);
  --color-fg-muted: var(--ui-fg-muted);
  --color-border-default: var(--ui-border-default);
  --color-accent: var(--ui-accent-primary);
  --color-danger-bg: var(--ui-status-danger-bg);
  --color-danger-fg: var(--ui-status-danger-fg);
  --radius-control: var(--ui-radius-md);
}
```

### 3. `dist/tokens/tokens.ts`（TypeScript 常量与类型）

导出强类型的 Token Key 联合类型与只读映射，供图表库、动态样式或测试脚本安全引用。

---

## 六、 视觉样板页（Style Showcase）验收

在 `bootstrap` 模式下，Tokens 编译通过后、批量编写组件前，必须先渲染一页最小化的 **Style Showcase**（展示色板与对比度值、字号排版阶梯、表单控件与按钮组合、微型数据表格、四类状态提示、Light/Dark 切换），经浏览器截图后通过 `Escalation` 交人确认视觉气质。**风格样板未经确认，不得进入大批量组件实现阶段。**
