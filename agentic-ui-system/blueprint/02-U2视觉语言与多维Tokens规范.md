# 02-U2 视觉语言与多维 Tokens 规范

> **本体层定位（U2：五官、皮肤与外显编码层）**：承接 [U1 设计宪法](01-U1设计宪法与概念转化规范.md) 的立场与「一核三投射」机制，将抽象原则编码为**受众 0.1 秒可感知、1 秒可归属、3 秒可读懂、且跨主题/跨接触面/跨代码零漂移**的视觉语言与多维 W3C DTCG Design Tokens 资产。

---

## 一、 U2 核心架构：双轨有向无环图（DAG）与局部子系统闭包

一套可靠的 UI 视觉语言不是“设计师单向画色卡”，而是**受众感知侧的三大认知闭包（`P-C1 ~ P-C3`）**与**工程推导侧的五大子系统闭包（`D-S1 ~ D-S5`）**耦合而成的双轨系统。

> **局部闭合铁律**：每个工程子系统（语言词典、明暗与色彩、字体语域、图形与图标、联合模数）必须在内部完成自检闭合，才允许输出 Token 或资产汇入下游组件库；上游未闭合严禁强行进入 U3 批量编码。

```mermaid
flowchart TD
    subgraph ENG["工程推导侧：五大子系统闭包 (D-S1 ~ D-S5)"]
        DS1["D-S1 界面语言与状态词典闭包<br/>零修辞实词 + 前后台同词 Glossary"]
        DS2["D-S2 先黑白明度后赋色与材质动效闭包<br/>三档去色灰度稿 → 60-30-10 → WCAG 2.1"]
        DS3["D-S3 字体语域四项绑定与回退闭包<br/>字段+字号档+配对+系统Fallback+中西配平"]
        DS4["D-S4 图标/图形权限分离与微缩精修闭包<br/>签名禁装图 / 16px 光学清晰 / 线宽阶梯"]
        DS5["D-S5 相对模数网格与四维 Token 编译闭包<br/>Primitive → Semantic(4D) → Component → CSS/Tailwind/TS"]
        DS1 --> DS2 & DS3 & DS4
        DS2 --> DS3 & DS5
        DS3 & DS4 --> DS5
    end

    subgraph PERC["受众感知侧：三大认知闭包 (P-C1 ~ P-C3)"]
        PC1["P-C1 前注意物理场与格式塔闭包 (0–1s)<br/>明度先于色相 · 图底分离 · 视觉分区"]
        PC2["P-C2 双路径归属与家族记忆闭包 (1–3s)<br/>完整签名 vs 遮标 DBA（色/框/字同现）"]
        PC3["P-C3 三次取得语义与契约一致性闭包 (3s+)<br/>独立理解 vs 视觉姿态 vs 按钮真实后果"]
        PC1 --> PC2 --> PC3
    end

    DS2 <==>|"去色明度与对比度验真"| PC1
    DS3 & DS4 <==>|"遮标家族感与字级语域验真"| PC2
    DS1 & DS5 <==>|"零解释独立读懂与长文验真"| PC3
```

---

## 二、 五大工程子系统闭包的硬规则

### 1. 闭包 `D-S1`：界面语言与状态词典（`01-verbal-glossary.json`）
视觉排版必须基于真实界面文本，而非短英文占位符：
- **零修辞按钮实词化**：操作按钮必须绑定具体动作与对象（如 `提交审批`、`暂不删除`），禁止含糊的“确定/好的”制造误操作。
- **前后台状态词典锁死**：所有状态标签（如 `待确认`、`处理中`、`已驳回`、`结果未知`）必须在 U2 统一登记为 `01-verbal-glossary.json`，严禁同一状态在不同组件中出现多种说法或颜色映射。
- **冲突场景收敛档**：涉及金额、权限、不可逆删除与报错文案时，自动切入零修辞收敛档。

### 2. 闭包 `D-S2`：先黑白明度（Value）、后色彩角色、材质诚实与动效阻尼
- **先去色灰度、后赋色相**：在填色前先用三档去色灰度稿验证背景（`bg.canvas`）、容器（`bg.surface`）、主文本（`fg.primary`）、次文本（`fg.muted`）与主操作区仅靠明度差即可清晰分离。若去色后层次坍塌，必须退回重拉明度差，绝不能靠高饱和色相硬撑。
- **60-30-10 色彩面积配额与语义分离**：60% 中性画布/表面基底、30% 结构层次与次级表面、≤ 10% 主强调色与语义状态色（`success` / `warning` / `danger` / `info`）。
- **材质诚实与动效阻尼**：严禁把屏幕上的伪立体贴图吹嘘为物理触感；动效严格区分微反馈（`duration.fast = 120ms`）与浮层过渡（`duration.normal = 200ms`），并强制尊重 `prefers-reduced-motion`（减弱动态时退化为瞬间显隐或淡入淡出）。

### 3. 闭包 `D-S3`：字体语域四项绑定、中西文配平与故障回退
同一款字体在不同字号下呈现的视觉性格完全不同（大标题的字形构造性格在 12px 辅助信息中会退化为像素密度）。因此每个排版角色必须声明**语域四项绑定**：
1. **字段与角色名**（如 `heading.page`、`body.default`、`code.mono`、`data.numeric`）；
2. **字号档与行高/字重**（含金额、ID、表格数字强制启用 `font-variant-numeric: tabular-nums`）；
3. **中西文配对与基线/字重子集配平**（从完整字库筛选有限字重子集如 `400 / 500 / 600`，校准中英混排视觉字高与密度）；
4. **缺字/无授权系统回退链（Fallback）**：明确网络字体加载失败或本地环境缺失时的系统替代字体栈，确保回退后段落不爆行、层级不散架。

### 4. 闭包 `D-S4`：图形/图标权限分离与微缩光学精修
- **同源图形权限分离**：品牌签名/主标（Logo）严禁充当图片容器或被裁切；独立辅助图形/底纹须明确可出现区域与退让条件（详见 U3 表达强度三级衰减）。
- **微缩尺度阶梯与光学补偿**：图标按 `16px / 20px / 24px` 统一网格与线宽（如 `1.5px`），`16px` 微缩版本须消除过密交接粘连；标志最小尺寸须标明测量方向与像素底线，并配套单色/反白变体。

### 5. 闭包 `D-S5`：相对模数网格与跨画幅参数存法
- **绝对值 vs 相对模数**：仅对固定小构件（如 1px 边框、图标盒）使用绝对值；页面网格、容器内边距与留白节奏采用基于 `4px` 基准步进的相对刻度（`space.1 ~ space.16`）与响应式断点列数（移动端 `4 列` / 平板 `8 列` / 桌面 `12 列`），保证画幅缩放时视觉关系持续成立。

---

## 三、 三层 × 四维正交 W3C DTCG Design Tokens 架构

遵循 Nathan Curtis 的“Options（物理选项）与 Decisions（语义决策）”分离原则（[The incomplete history of Design Tokens](https://www.designsystemscollective.com/the-incomplete-history-of-design-tokens-61581c573e5d)）与 [W3C DTCG 规范](https://atomize.tools/blog/figma-design-system-best-practices/)，全部设计变量采用 JSON 单一事实源，划分为**三层结构**并支持**四维正交主题矩阵**（[Multi-brand theming](https://www.pegasusdesignsystem.com/blog/multi-brand-theming)）：

```text
Layer 1: Primitive Tokens（物理色阶与基础刻度 —— Options）
   ↓  仅允许被 Semantic 层引用；组件源码直接消费 Primitive 视为 Gate 3 硬违规
Layer 2: Semantic Tokens（按四维正交映射的语义角色 —— Decisions）
   ├── 维度 1：Brand（S-1 单品牌默认 / S-2~S-4 多品牌覆写）
   ├── 维度 2：Mode（light / dark / high-contrast）
   ├── 维度 3：Intensity（expressive / transitional / productive 表达强度）
   └── 维度 4：Density（compact / comfortable / spacious 空间密度）
   ↓  组件与业务页面的唯一合法默认消费层
Layer 3: Component Tokens（少量高频组件专属约束变量）
   └── 不仅存颜色，更存结构防错约束（如 --ui-card-min-height: auto 防长文截断、--ui-btn-reject-contrast-min: 4.5）
```

> **维度命名说明**：四维正交矩阵为 `Brand × Intensity × Mode × Density`。**`Intensity`（表达强度）不叫 `Surface`**——`surface` 在本系统**唯一指接触面**（`marketing` / `portal` / `workspace`），见 [03 规范命名唯一义词表](03-U3Vue3组件架构与表面体验规范.md)。原 `semantic.surface.tokens.json` 与 `data-surface` 属性随之更名为 `semantic.intensity.tokens.json` 与 `data-intensity`。

### 1. 文件目录与消费边界

> **路径基准**：下表路径均**相对规范目录 `ui-system/spec/`**，唯一路径表见 [05 规范 §6.1](05-ZCode动态工作流与门禁规范.md)；组件库目录不保留第二份 Token 源文件与编译产物。

| 层级 | 文件路径 | 职责与命名示例 | 消费边界 |
| --- | --- | --- | --- |
| **Primitive** | `tokens/primitive.tokens.json` | 原始色阶、字号、4px 步进间距、圆角、字重、时长物理值。例：`color.slate.900`、`space.4`（`16px`）、`radius.md`（`6px`） | **仅允许在 Semantic 层引用**；禁止组件或业务页直接调用 |
| **Semantic (Mode)** | `tokens/semantic.light.tokens.json`<br>`tokens/semantic.dark.tokens.json` | 界面用途语义映射。例：`bg.canvas`、`bg.surface`、`bg.subtle`、`fg.primary`、`fg.muted`、`border.default`、`border.focus`、`accent.primary.bg`、`status.danger.bg`、`status.danger.fg`、`status.unknown.bg` | **组件与页面的唯一合法默认消费层** |
| **Semantic (Intensity & Density)** | `tokens/semantic.intensity.tokens.json`<br>`tokens/semantic.density.tokens.json` | 按 `expressive / transitional / productive` 映射装饰强度与字号阶梯；按 `compact / comfortable / spacious` 映射控件高度、表格行高与内边距 | 通过容器属性 `data-intensity` / `data-density` 局部或全局生效 |
| **Semantic (Brand，Scale 级可选)** | `tokens/brands/<brand-id>.tokens.json` | 仅在 `S-2 ~ S-4` 多品牌耦合时存在，覆写 `accent.*` 或特定品牌语义角色 | 严禁修改组件结构与可访问性对比度底线 |
| **Component** | `tokens/component.tokens.json` | 高频组件专属变量与工程约束。例：`table.header.bg`、`input.focus.ring`、`modal.backdrop`、`card.content.minHeight` | 仅在对应组件内部消费，避免过度膨胀 |

### 2. 必须覆盖的最小 Token 类别
- **色彩（Color）**：`bg.*`（画布/表面/浮层/悬停/禁用）、`fg.*`（主文本/次文本/占位符/反色文本）、`border.*`（默认/弱化/强调/聚焦）、`accent.*`（主色/悬停/按下/浅底）、`status.*`（`success` / `warning` / `danger` / `info` / `unknown` 各自的 `bg`、`fg`、`border`）。
- **排版（Typography）**：`font.family.sans`、`font.family.mono`、`font.size.*`（`xs` ~ `2xl`）、`font.lineHeight.*`、`font.weight.*`。
- **空间与布局（Spacing & Layout）**：4px 步进间距刻度、密度驱动控件高度（如 `control.height.sm / md / lg`）、面板内边距。
- **形状与层次（Radius & Elevation）**：`radius.sm / md / lg / full`、`shadow.sm / md / lg`、`zIndex.dropdown / sticky / modal / toast`。
- **动效（Motion）**：`duration.fast`（`120ms`）、`duration.normal`（`200ms`）、`easing.standard`。

---

## 四、 WCAG 2.1 数学对比度与去色明度硬门禁（Gate 1）

色彩可读性绝不依赖人眼目测或大模型口头保证，由确定性脚本直接解析 `tokens/semantic.*.tokens.json` 的最终 RGB 值，按 WCAG 2.1 相对亮度公式全量验算：

1. **常规正文配对**（`fg.primary` / `fg.secondary` 置于 `bg.canvas` / `bg.surface` / `bg.subtle`）：对比度 **≥ 4.5:1**（WCAG AA）。
2. **反色主按钮配对**（`accent.primary.fg` 置于 `accent.primary.bg` / `accent.primary.hover`）：对比度 **≥ 4.5:1**。
3. **语义状态配对**（`status.*.fg` 置于 `status.*.bg`，含 `unknown` 未知态）：对比度 **≥ 4.5:1**。
4. **UI 控件边界、焦点环与图标配对**（`border.default`、`border.focus`、`fg.muted` 置于 `bg.surface`）：对比度 **≥ 3.0:1**。
5. **去色明度层级检验**：相邻层级表面（如 `bg.canvas` 与 `bg.surface`）若依赖面色而非 1px 边框区分，须保证最小相对亮度差；若采用 `1px-border-first` 策略，则 `border.default` 对两侧背景的对比度须达标。
6. **全主题全品牌矩阵校验**：若声明支持 `dark` 主题或多品牌覆写，所有主题与品牌组合必须全量通过上述阈值。

---

## 五、 Tailwind CSS + CSS Variables 单源工程编译契约

Token 编译器（`scripts/token_compiler.py`）从 `tokens/*.tokens.json` 单一事实源确定性生成三份产物（严禁手改生成文件）：

1. **`dist/tokens/tokens.css`（运行时多维语义变量源）**：
   - 在 `:root`（默认 Light + 默认密度）与 `[data-theme="dark"], .dark`、`[data-density="compact"]`、`[data-intensity="productive"]` 下分别输出全部 `--ui-*` CSS Variables；
   - 不向组件默认样式类暴露原始 Primitive 色阶，从源头杜绝误用。
2. **`dist/tokens/tailwind-theme.css`（Tailwind v4 `@theme inline` 映射，或兼容 v3 preset）**：
   - **默认色板分级锁死策略**：`mvb` 期保留 Tailwind 默认工具类避免早期探索卡顿（仅靠静态检查拦硬编码 `#hex`）；进入 `standard` / `scale` 期且 Semantic Token 覆盖完备后，在 `@theme` 中启用 `--color-*: initial;` 清空默认色板（或仅对业务目录开启 Lint 强约束），切断模型的 `bg-blue-500` 通用样式先验。
     - **验收归属**：编译侧（`token_compiler.py` 在 `standard`/`scale` 期确定性输出 `--color-*: initial;`）由 **Gate 1** 覆盖；消费侧"禁默认色板类（`bg-blue-500` 等）"的静态拦截属 **M2/M3**，本轮无确定性门禁承载（见 [05 规范 §5.1 规则归属表](05-ZCode动态工作流与门禁规范.md)），本轮 `done_when` **不计**消费侧拦截。
   ```css
   /* 由 token_compiler.py 自动生成，禁止手动编辑 */
   @theme inline {
     /* standard / scale 期启用：--color-*: initial; */
     --color-canvas: var(--ui-bg-canvas);
     --color-surface: var(--ui-bg-surface);
     --color-fg-primary: var(--ui-fg-primary);
     --color-fg-muted: var(--ui-fg-muted);
     --color-border-default: var(--ui-border-default);
     --color-accent: var(--ui-accent-primary-bg);
     --color-danger-bg: var(--ui-status-danger-bg);
     --color-danger-fg: var(--ui-status-danger-fg);
     --color-unknown-bg: var(--ui-status-unknown-bg);
     --color-unknown-fg: var(--ui-status-unknown-fg);
     --radius-control: var(--ui-radius-md);
   }
   ```
3. **`dist/tokens/tokens.ts`（TypeScript 常量与联合类型）**：
   导出强类型的 Token Key 联合类型、主题/密度枚举与只读映射，供图表库、动态样式与自动化脚本安全引用。

---

## 六、 视觉样板页（Style Showcase）与双轨初验

在 `bootstrap` 模式下，Tokens 编译通过后、批量编写组件前，必须先渲染一页最小化的 **Style Showcase**，包含：
- 色板与脚本计算出的真实 WCAG 对比度数值；
- **一键去色灰度预览切换**（核验 `P-C1` 0.1 秒明暗层级）；
- 字号排版阶梯（含中英混排与 `tabular-nums` 等宽数字）；
- 按钮与表单控件组合、微型高密度数据表、五类状态提示（含 `unknown` 未知态）；
- Light/Dark 与密度切换，以及**遮标识别视图**（隐藏项目名与 Logo，核验 `P-C2` 凭配色、边框与排版节奏是否具备家族归属感）。

样板页经 Playwright 截图后通过原生 `Escalation` 交人确认。**Style Showcase 未获确认，严禁进入 U3 大批量组件实现阶段。**
