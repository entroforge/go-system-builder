---
name: admin-spec
description: 后台系统模块设计方法论与可执行资产包。当用户需要把业务需求推导为可审计的工程规格、TASK DAG、独立审查结论或六态可交互原型时使用；支持 Class A 局部修正与 Class B/C 完整模块设计。
when_to_use: 用户提到后台模块设计、工程规格、ORCA、Event Modeling、Fiori Floorplan、Readiness、六态原型，或要求运行 admin-module-design 工作流时。
license: MIT
---

# Admin Spec

本 skill 是后台模块设计流水线的唯一运行时资产包。蓝图、Schema、角色人设、门禁脚本和构建工具都随 skill 分发；目标项目不需要在根目录另建 `blueprint/`、`schemas/`、`scripts/` 或 `.zcode/agents/`。

资源仓采用纯目录布局：`skills/admin-spec/` 保存 skill 源包，`workflows/` 保存生成物，顶层 `blueprint/` 保存方法论唯一权威源。安装器会把顶层蓝图合并进 skill 的 `references/blueprint/`，因此安装后的资产地图以下文为准。

本 skill 不读取、不覆盖也不合并目标项目根 `AGENTS.md`。公共铁律由 `${ZCODE_SKILL_DIR}/references/agents-md.md` 提供，工作流加载角色时显式注入；目标项目的 `AGENTS.md` 继续独立维护，资源仓本身不提供 `AGENTS.md`。

## 资产地图

- 公共铁律：`${ZCODE_SKILL_DIR}/references/agents-md.md`
- 方法论蓝图：`${ZCODE_SKILL_DIR}/references/blueprint/`
- 角色人设：`${ZCODE_SKILL_DIR}/references/personas/`
- JSON Schema：`${ZCODE_SKILL_DIR}/schemas/`
- 确定性门禁：`${ZCODE_SKILL_DIR}/scripts/validate_gates.py`
- 资产看板工具：`${ZCODE_SKILL_DIR}/scripts/asset_board.py`
- 工作流构建器：`${ZCODE_SKILL_DIR}/tools/workflow-kit/build.py`

## 两种使用方式

### 1. 动态工作流（推荐）

先把 skill 安装到目标项目：

```bash
python3 "${ZCODE_SKILL_DIR}/scripts/install.py" --target /path/to/project --ignore-zcode
```

安装器只生成两类文件：

```text
<target>/.agents/skills/admin-spec/
<target>/.zcode/workflows/admin-module-design.dwf.ts
```

更新已安装的 skill 时追加 `--force`。

然后在 ZCode 中打开 `<target>`，运行 `admin-module-design`。工作流默认从 `.agents/skills/admin-spec` 读取资产；如安装到其他位置，传入 `skillRoot` 参数。

### 2. 手动分阶段执行

先读公共铁律，再按阶段读取对应蓝图、Schema 和角色人设。每个阶段产出后必须运行对应门禁，例如：

```bash
python3 "${ZCODE_SKILL_DIR}/scripts/validate_gates.py" --gate 0 --dir modules/<module-id>
python3 "${ZCODE_SKILL_DIR}/scripts/validate_gates.py" --gate all --dir modules/<module-id>
```

## 产出边界

所有业务产出只写目标项目：

```text
modules/<module-id>/
ASSETS.md
```

skill 目录是只读运行时资产，禁止把模块 JSON、SPEC、审查结论或原型写入 skill 包。

## 阶段契约

1. Class A：Change Brief → 独立分级确认 → Readiness Decision。
2. Class B/C：00 定界 → 01A/01B/01C 分线 → SPEC 与 TASK DAG 融合 → 16 条交叉审查 → Confirmer 复核 → Fresh Final Reviewer → 两阶段 Readiness → 可选六态原型与零上下文 JTBD 盲测。
3. 所有可由机器判定的规则都由 `scripts/validate_gates.py` 裁决（含 Gate 0~4 覆盖率公开与 Gate `jtbd`）；模型结论不能替代门禁退出码。
4. 模糊口径采用最保守的最小闭环与资金/库存安全默认策略，并写入契约 `resolution` 与 SPEC 风险章节；禁止裸 `N/A` 与空泛取证。
5. 跨工作流交接只使用项目根 `ASSETS.md` 与模块目录。

## 验证

```bash
python3 "${ZCODE_SKILL_DIR}/scripts/test_gates.py" -v
python3 "${ZCODE_SKILL_DIR}/scripts/test_workflow_audit.py" -v
python3 "${ZCODE_SKILL_DIR}/scripts/audit_workflow_design.py"
python3 "${ZCODE_SKILL_DIR}/tools/workflow-kit/build.py" --check
node --experimental-strip-types --test "${ZCODE_SKILL_DIR}/tools/workflow-kit/admin-route-core.test.ts"
```
