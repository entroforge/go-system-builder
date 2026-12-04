# Agentic UI System

一套独立于主业务研发体系之外、**像构建品牌生命体一样构建 UI 的分层分级工程系统**（默认技术栈：Vue 3 + TypeScript + Tailwind CSS / CSS Variables），基于 ZCode 原生动态工作流构建。

它融合了**品牌与美学系统方法论**（`U1 设计宪法 → U2 视觉语言与多维 Tokens → U3 组件与数字表面体验 → U4 免疫治理与演化` 四层本体、双轨对撞闭环、一核三投射、数字表面表达强度三级衰减、五态反黑产、五维正交验证与单变量对照修订、可逆度分级禁例与例外探针）以及**行业设计系统工程范式**（Atomic Design、W3C DTCG 多维主题、Governance as Code、SemVer API Compatibility Diff）。

在 `go-system-builder` 的 [L1–L4 总体蓝图](../blueprint/README.md) 中，本套件作为**设计层（`S1` 视觉基线锁定 / `S2` 组件与数字表面规范）的独立专精工作流**运行，同时承担两项职责：

1. **前置准备（`mode = bootstrap`）**：在业务子系统进入开发前，按 **三阶分级切片（`mvb` / `standard` / `scale`，其中 `mvb` = MVB「最小可用蓝图」）** 独立完成 U1 设计宪法与概念转化、U2 多维语义 Design Tokens 建模与编译、视觉样板确认（含去色明度与遮标家族感核验），以及首批核心基础组件库的构建、破坏性内容灌测与无障碍验证。
2. **循环迭代（`mode = iterate`）**：当子系统设计或执行层编码期触发 `return_to_ui_iterate`（组件缺口短说明、执行层回流的 `dcr/DCR-<plan_key>-<seq>.md` 或例外记录达到转正次数）时，按轻量快车道或完整车道增量运行。比对通过后仍更新 `ASSETS.md` 上的 `ui-spec` 和 `component-library` 两行，目录不变。

## 1. 资源目录与目标项目分离

本目录是**可见的 Skill / Workflow 资源仓**，不是 ZCode 运行工作区。资源仓只保存源包、方法论和生成物；真实项目通过安装器获得运行资源。

| 类别 | 资源仓位置 | 安装到目标项目的位置 |
| --- | --- | --- |
| Skill 源包 | `skills/ui-design-system/` | `<target>/.agents/skills/ui-design-system/` |
| 公共铁律 | `skills/ui-design-system/references/agents-md.md` | `<target>/.agents/skills/ui-design-system/references/agents-md.md` |
| 角色人设 | `skills/ui-design-system/references/personas/*.md` | `<target>/.agents/skills/ui-design-system/references/personas/` |
| 契约 Schema | `skills/ui-design-system/schemas/` | `<target>/.agents/skills/ui-design-system/schemas/` |
| 确定性脚本 | `skills/ui-design-system/scripts/` | `<target>/.agents/skills/ui-design-system/scripts/` |
| 工作流构建器 | `skills/ui-design-system/tools/workflow-kit/` | `<target>/.agents/skills/ui-design-system/tools/workflow-kit/` |
| 方法论蓝图 | `blueprint/` | `<target>/.agents/skills/ui-design-system/references/blueprint/` |
| 可见生成工作流 | `workflows/ui-design-system.dwf.ts` | `<target>/.zcode/workflows/ui-design-system.dwf.ts` |
| 本地 Vue 灌测夹具 | `sandbox/` | 不安装；保留在资源仓 |

**铁律**：具体项目的宪法、Tokens、组件源码、截图和审查记录只能写目标项目的 `ui-system/spec/` 与 `ui-system/components/`，严禁写回资源仓或 skill 包。资源仓不提供顶层 `AGENTS.md`，也不提供隐藏的 `.zcode/agents/` 或 `.zcode/workflows/` 交付目录。

## 2. 目录结构

```text
agentic-ui-system/
├── README.md
├── blueprint/                                   # 方法论唯一权威源（00~05）
├── skills/ui-design-system/
│   ├── SKILL.md                                # Skill 入口与触发契约
│   ├── references/
│   │   ├── agents-md.md                        # 显式注入的公共铁律
│   │   └── personas/*.md                       # 9 个专职角色，injectAgentsMd: false
│   ├── schemas/                                # 5 份契约 Schema
│   ├── scripts/
│   │   ├── install.py                          # 安装、蓝图合并与工作流生成
│   │   ├── test_install.py
│   │   ├── validate_ui_gates.py                # Gate 0~5
│   │   ├── token_compiler.py
│   │   ├── asset_board.py                      # 自包含 ASSETS.md 登记工具
│   │   ├── audit_workflow_design.py            # R1~R7 静态审计
│   │   └── test_ui_gates.py
│   └── tools/workflow-kit/
│       ├── core.ts / core.test.ts
│       ├── body.ts
│       ├── build.py
│       ├── facade.d.ts
│       └── verify.sh
├── workflows/
│   └── ui-design-system.dwf.ts                  # 可见的薄编排生成物
└── sandbox/                                     # 本地 Vue 3 灌测夹具，不参与安装
```

## 3. 安装到真实项目

在 `agentic-ui-system/` 模块根目录执行：

```bash
python3 -S -B skills/ui-design-system/scripts/install.py \
  --target /absolute/path/to/project \
  --ignore-zcode
```

参数：

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| `--target` | 是 | 真实目标项目根目录；禁止安装到资源仓自身 |
| `--force` | 否 | 覆盖已安装的 skill 与生成工作流 |
| `--ignore-zcode` | 否 | 在目标项目 `.gitignore` 追加 `/.zcode/` |

安装器依次完成：

1. 复制 `skills/ui-design-system/` 到 `<target>/.agents/skills/ui-design-system/`。
2. 将顶层 `blueprint/` 合并到安装后的 `references/blueprint/`。
3. 调用包内 `build.py --output <target>/.zcode/workflows/ui-design-system.dwf.ts`。
4. 可选更新目标项目 `.gitignore`。

安装器**不创建、不覆盖也不合并目标项目根 `AGENTS.md`**。公共铁律由工作流从 `${skillRoot}/references/agents-md.md` 读取，并与角色 Persona 拼接后显式注入；9 个角色全部设置 `injectAgentsMd: false`。

## 4. 运行工作流

使用 ZCode 打开 `<target>`，在工作流 Hub 选择 `ui-design-system`。工作流只接受 7 个结构化参数：

| 参数 | 类型 | 取值 / 默认 | 语义 |
| --- | --- | --- | --- |
| `mode` | 枚举 | `bootstrap` \| `iterate`（默认 `bootstrap`） | 运行模式；`iterate` 必须额外给 `baselineRef` |
| `tier` | 枚举 | `mvb` \| `standard` \| `scale`（默认 `standard`） | 分级切片；只裁剪检查范围，不裁剪门禁集合 |
| `requestPath` | 字符串（相对目标项目根） | **两种模式均必填** | 需求说明或组件缺口短说明，必须真实存在且不得逃逸目标项目 |
| `targetDir` | 字符串（相对工作区根） | 必填 | 目标项目根；所有产物与看板登记都指向它 |
| `components` | 字符串（逗号分隔） | 默认 `""` | 本次纳入范围的组件名；留空表示按 `tier` 全量 |
| `skillRoot` | 字符串（相对工作区根） | 默认 `.agents/skills/ui-design-system` | skill 资产根：`references/`、`schemas/`、`scripts/`、`tools/` 的加载位置；不得含 `..` |
| `baselineRef` | 字符串（Git ref 或快照目录） | 默认 `HEAD` | Gate 2-Diff 的比对基线；快照目录相对目标项目根 |

路径解析唯一口径：

```text
skillRoot      = .agents/skills/ui-design-system
specDir        = <targetDir>/ui-system/spec
componentsDir  = <targetDir>/ui-system/components
showcaseDir    = <specDir>/showcase
reviewNotesDir = <specDir>/review-notes
```

`skillRoot` 只决定运行时资产从哪里加载，**不参与产物路径计算**。目标项目内的资产根固定为 `ui-system/`；看板登记路径恒为 `ui-system/spec/` 与 `ui-system/components/`。

## 5. 门禁、证据等级与分级裁剪

| 门禁 | 校验对象 | 归属阶段 |
| --- | --- | --- |
| **Gate 0** | `00-design-constitution.json`（结构合法 + 空话词拦截 + 负向禁令 ≥ 3 条） | Phase 0（U1） |
| **Gate 1** | `01-verbal-glossary.json` + `tokens/*.tokens.json` + `dist/tokens/*`（DTCG、WCAG、编译零漂移） | Phase 1（U2） |
| **Gate 2** / **Gate 2-Diff** | `02-component-spec.json`（全状态矩阵、命名词表、Props 预算） | Phase 3 / Phase I0 |
| **Gate 3** | `src/components/**` + 运行态预览（净度、单测、三料灌测、`axe-core`） | Phase 5 |
| **Gate 4** | `exceptions.md` / `registry.json` / `retired-ledger.md` + 审查短说明 | Phase 7 |
| **Gate 5** | 目标项目根 `ASSETS.md` 两行 + 两个资产目录存在且非空 | Phase 7 收尾 |

- **证据等级口径**：`L-Complete` 表示逻辑与工程闭合；`E-Complete` 在 Gate 4 的盲审留痕、阻塞项清零、消费盲测与实证证据齐备后签发。当前发布范围固定为 `internal`。
- **分级裁剪只缩范围、不缩门禁**：`mvb` 检查 6 个核心组件；`standard` 覆盖 12–15 个生存基线槽位；`scale` 填满 15 槽位并追加 L4 表面壳。
- **未落地项不得宣称通过**：审查短说明必须如实列出实际执行的门禁子集和替代验收方式。

## 6. 返工、熔断与三类人工升级

| 环节 | 返工上限 | 熔断条件 | 人工介入方式 |
| --- | --- | --- | --- |
| **Phase 5**（Gate 3 失败） | **首次 + 3 次**（最多 4 次尝试） | 同一根因连续两轮未消除 | 返回 `exhausted` |
| **Phase 6**（盲审阻塞 Finding） | **首次 + 2 次**（最多 3 次尝试） | 同一根因连续两轮未消除 | 返回 `blocked`；R3 major 另需人工批准 |

UI 工作流保留三类原生 `Escalation`，禁止用 `hole()` 或其他替代审批手段跳过：

1. `ESC0-CONSTITUTION-DUAL-PROPOSAL`：宪法双竞争方案拍板。
2. `ESC2-STYLE-SHOWCASE-CONFIRMATION`：Style Showcase 视觉样板确认。
3. `ESCI0-BREAKING-CHANGE-APPROVAL`：R3 major 破坏性升版批准。

## 7. 自包含资产看板

工作流不依赖 monorepo 根 `tools/asset_board.py`。包内复制了同一工具，运行时固定调用：

```bash
python3 "${skillRoot}/scripts/asset_board.py" register \
  --project-root <targetDir> \
  --asset ui-spec \
  --summary "Design constitution, visual language, and tokens" \
  --path ui-system/spec/
```

`component-library` 行同理。两次调用退出码都必须为 0，随后由 Gate 5 复核两行、目录与证据文件。

## 8. 验证

一键验证：

```bash
bash skills/ui-design-system/tools/workflow-kit/verify.sh
```

或从仓库根执行：

```bash
make ui-system-verify
```

分别执行：

```bash
python3 -S -B skills/ui-design-system/scripts/test_ui_gates.py -v
python3 -S -B skills/ui-design-system/scripts/test_install.py -v
python3 -S -B skills/ui-design-system/tools/workflow-kit/build.py --check
python3 -S -B skills/ui-design-system/scripts/audit_workflow_design.py
node --experimental-strip-types --test skills/ui-design-system/tools/workflow-kit/core.test.ts
```

修改 `core.ts` 或 `body.ts` 后必须重建可见工作流：

```bash
python3 -S -B skills/ui-design-system/tools/workflow-kit/build.py
```

生成物位于 `workflows/ui-design-system.dwf.ts`。`build.py --check`、R1–R7 静态审计、Python 单测与 TS 单测全部通过才可交付。

## 9. 阅读顺序与当前状态

1. 先读 [公共铁律](skills/ui-design-system/references/agents-md.md)。
2. 再读 [blueprint/README.md](blueprint/README.md) 了解 U1–U4 分层地图。
3. 按 `00 → 01 → 02 → 03 → 04 → 05` 顺序阅读完整规范。

当前已完成可见 Skill 源包、9 个角色、5 份 Schema、确定性工具、安装器、R1–R7 审计与可见工作流。真实 `bootstrap (standard)` 与 `iterate` 的 M3 平台验收仍在进行中；未完成前不得宣称“Gate 0 ~ Gate 5 全绿”。
