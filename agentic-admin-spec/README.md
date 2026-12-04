# Agentic Admin Spec

一套**后台系统设计方法论与 ZCode Skill/Workflow 资源目录**，将“原始业务需求 → 工程规格书 → 可交互原型”转化为确定性、可审计、低熵的多智能体流水线。

本项目只承载三类资源：

- `skills/`：可安装的 skill 源包
- `workflows/`：生成出的薄编排入口
- `blueprint/`：方法论与架构规范唯一权威源

**本项目不是 ZCode 运行工作区**，因此不包含 `.agents/` 或 `.zcode/`。实际使用时，通过安装器把资源落到真实项目；目标项目才承担 ZCode 运行目录与业务产出。

## 1. 资源清单与安装落点

| 资源目录/文件 | 作用 | 安装到目标项目的位置 |
| :--- | :--- | :--- |
| `skills/admin-spec/` | skill 源包，包含角色、Schema、门禁、构建工具 | `<target>/.agents/skills/admin-spec/` |
| `skills/admin-spec/SKILL.md` | skill 入口与触发说明 | `<target>/.agents/skills/admin-spec/SKILL.md` |
| `skills/admin-spec/references/personas/` | 11 个专职角色人设 | `<target>/.agents/skills/admin-spec/references/personas/` |
| `skills/admin-spec/references/agents-md.md` | 所有角色共享的公共铁律 | `<target>/.agents/skills/admin-spec/references/agents-md.md` |
| `skills/admin-spec/schemas/` | 模块契约与历史兼容 JSON Schema | `<target>/.agents/skills/admin-spec/schemas/` |
| `skills/admin-spec/scripts/` | 门禁、资产看板、安装器与测试 | `<target>/.agents/skills/admin-spec/scripts/` |
| `skills/admin-spec/tools/workflow-kit/` | TS 核心、facade、构建器与测试 | `<target>/.agents/skills/admin-spec/tools/workflow-kit/` |
| `blueprint/` | 方法论唯一权威源（00 ~ 03C） | `<target>/.agents/skills/admin-spec/references/blueprint/` |
| `workflows/admin-module-design.dwf.ts` | 生成出的薄编排入口 | `<target>/.zcode/workflows/admin-module-design.dwf.ts` |

安装器会自动完成以上映射，**不要手工把 `blueprint/`、`schemas/`、`scripts/` 复制到目标项目根目录**。

## 2. 目录结构

```text
.
├── README.md
├── LICENSE
├── .gitignore
├── blueprint/                         # 方法论唯一权威源
├── skills/admin-spec/
│   ├── SKILL.md
│   ├── references/
│   │   ├── agents-md.md
│   │   └── personas/*.md             # 11 个专职角色
│   ├── schemas/**                    # 模块契约与历史兼容 Schema
│   ├── scripts/
│   │   ├── validate_gates.py
│   │   ├── json_schema.py
│   │   ├── asset_board.py
│   │   ├── audit_workflow_design.py
│   │   ├── install.py
│   │   └── test_*.py
│   └── tools/workflow-kit/           # TS 核心、Node 测试、facade 与构建器
└── workflows/
    └── admin-module-design.dwf.ts     # 生成出的薄编排入口
```

## 3. 安装到真实项目

### 3.1 前置要求

- Python 3.9+：运行安装器与确定性门禁。
- ZCode：在目标项目中加载 skill 与动态工作流。
- Node 20+：仅开发验证时需要，用于运行 TS 单测与类型检查。

### 3.2 首次安装

在本资源仓库根目录执行：

```bash
python3 skills/admin-spec/scripts/install.py \
  --target /absolute/path/to/project \
  --ignore-zcode
```

例如安装到本机 `system` 项目：

```bash
python3 skills/admin-spec/scripts/install.py \
  --target /Users/lisonghao/code/system \
  --ignore-zcode
```

参数说明：

| 参数 | 必填 | 说明 |
| :--- | :---: | :--- |
| `--target` | 是 | 真实项目根目录；必须是绝对路径或可解析路径 |
| `--ignore-zcode` | 否 | 在目标项目 `.gitignore` 追加 `/.zcode/` |
| `--force` | 否 | 覆盖已安装的 skill 与工作流；更新时使用 |

安装器会依次完成：

1. 将 `skills/admin-spec/` 复制到 `<target>/.agents/skills/admin-spec/`。
2. 将顶层 `blueprint/` 合并到 `<target>/.agents/skills/admin-spec/references/blueprint/`。
3. 调用 skill 内构建器，生成 `<target>/.zcode/workflows/admin-module-design.dwf.ts`。
4. 可选更新目标项目 `.gitignore`。

安装完成后，目标项目只新增以下两处运行资源：

```text
<target>/.agents/skills/admin-spec/
<target>/.zcode/workflows/admin-module-design.dwf.ts
```

目标项目根目录**不会**出现散落的 `blueprint/`、`schemas/`、`scripts/`、`tools/` 或 `.zcode/agents/`，也不会修改目标项目已有的 `AGENTS.md`。

### 3.3 规则如何装载

admin-spec 不依赖目标项目根 `AGENTS.md`：

- 公共铁律位于 `skills/admin-spec/references/agents-md.md`，安装后进入 `<target>/.agents/skills/admin-spec/references/agents-md.md`。
- 工作流 `loadPersona()` 读取公共铁律与对应角色人设，剥离 frontmatter 后注入每个子智能体的 system prompt。
- 所有角色均设置 `injectAgentsMd: false`，不会自动继承目标项目指令。
- 目标项目自己的 `AGENTS.md` 继续由目标项目维护，admin-spec 不覆盖、不合并、也不替换。资源仓本身不提供 `AGENTS.md`，避免与目标项目指令体系冲突。

### 3.4 在 ZCode 中运行

1. 使用 ZCode 打开 `<target>`，确保它是 primary workspace root。
2. 在工作流 Hub 选择 `admin-module-design`。
3. 按提示传入 `moduleId`、`stage`、`changeClass`、`requirement` 等参数。
4. 业务产物只写入：

```text
<target>/modules/<module-id>/
<target>/ASSETS.md
```

工作流默认从 `.agents/skills/admin-spec` 读取资产；如果手工把 skill 安装到其他位置，可传入 `skillRoot` 参数。

### 3.5 更新已安装资源

资源仓发生更新后，在资源仓库根目录执行：

```bash
python3 skills/admin-spec/scripts/install.py \
  --target /absolute/path/to/project \
  --ignore-zcode \
  --force
```

`--force` 只覆盖已安装的 skill 与生成工作流，不删除或修改目标项目的 `modules/`、`ASSETS.md` 和业务代码。

### 3.6 卸载

删除目标项目中以下两处即可：

```text
<target>/.agents/skills/admin-spec/
<target>/.zcode/workflows/admin-module-design.dwf.ts
```

不要删除 `<target>/modules/` 与 `<target>/ASSETS.md`，它们是业务产出，不属于 skill 运行资源。

## 4. 安装后验证

在目标项目根目录执行：

```bash
python3 .agents/skills/admin-spec/scripts/audit_workflow_design.py \
  --workflow .zcode/workflows/admin-module-design.dwf.ts

python3 .agents/skills/admin-spec/scripts/test_gates.py -v
python3 .agents/skills/admin-spec/scripts/test_workflow_audit.py -v
python3 .agents/skills/admin-spec/tools/workflow-kit/build.py --check \
  --output .zcode/workflows/admin-module-design.dwf.ts
```

预期结果：

- `WORKFLOW DESIGN AUDIT PASSED (R1~R5 all green)`
- `WORKFLOW CHECK PASSED`
- 所有单元测试通过

## 5. 资源仓库开发验证

在资源仓库根目录执行：

```bash
python3 skills/admin-spec/scripts/test_gates.py -v
python3 skills/admin-spec/scripts/test_workflow_audit.py -v
python3 skills/admin-spec/scripts/audit_workflow_design.py
python3 skills/admin-spec/tools/workflow-kit/build.py --check
node --experimental-strip-types --test skills/admin-spec/tools/workflow-kit/admin-route-core.test.ts
```

修改 `skills/admin-spec/tools/workflow-kit/admin-module-design.body.ts` 或 `admin-route-core.ts` 后，必须重新生成工作流：

```bash
python3 skills/admin-spec/tools/workflow-kit/build.py
```

生成物位于 `workflows/admin-module-design.dwf.ts`。

## 6. 手动运行门禁

```bash
python3 skills/admin-spec/scripts/validate_gates.py \
  --gate all \
  --dir modules/<module-id>
```

安装到目标项目后，命令改为：

```bash
python3 .agents/skills/admin-spec/scripts/validate_gates.py \
  --gate all \
  --dir modules/<module-id>
```

## 7. 常见问题

### 为什么资源仓库没有 `.zcode/`？

因为它是资源目录，不是运行工作区。`.agents/skills/` 与 `.zcode/workflows/` 是目标项目的安装落点，由安装器按需生成。

### 为什么 `blueprint/` 既要放在资源仓顶层，又要安装进 skill？

资源仓顶层 `blueprint/` 是方法论唯一权威源，便于独立维护和跨仓库引用；安装时把它合并进 skill，保证目标项目运行时资产自包含。

### 可以直接复制 `skills/admin-spec/` 到目标项目吗？

不建议。直接复制会遗漏顶层 `blueprint/`，导致工作流和角色找不到方法论文档。请使用 `install.py`。

### 资源仓会提供 `AGENTS.md` 吗？

不会。admin-spec 的运行时规则在 `skills/admin-spec/references/agents-md.md`，由工作流显式注入子智能体；目标项目只维护自己的 `AGENTS.md`，不会被覆盖或合并。

### 安装器会修改业务代码吗？

不会。安装器只生成 skill、工作流和可选 `.gitignore` 规则；业务代码与 `modules/` 产出不受影响。
