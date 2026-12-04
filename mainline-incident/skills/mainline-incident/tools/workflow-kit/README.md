# WF-E4 mainline-incident kit

本目录是 `skills/mainline-incident/` 内的自包含作者工具包。资源仓库的可见构建产物位于 `workflows/mainline-incident.dwf.ts`；安装后由 `install.py` 生成目标项目的 `.zcode/workflows/mainline-incident.dwf.ts`。

## 文件

- `core.ts`：纯 TypeScript 确定性核心。
- `core.test.ts`：Node 原生测试，包含 `tests/fixtures/cases.json` 的 stable fixture 定位。
- `body.ts`：薄编排正文，禁止顶层 `import` / `export`。
- `build.py`：内联 core 并生成可见 `.dwf.ts`，支持 `--check`。
- `facade.d.ts`：本地类型检查 facade。
- `verify.sh`：包内一键验收。

## 构建

```bash
python3 -B tools/workflow-kit/build.py \
  --output ../../workflows/mainline-incident.dwf.ts

python3 -B tools/workflow-kit/build.py \
  --check \
  --output ../../workflows/mainline-incident.dwf.ts
```

## 运行时路径

body 通过 `projectRoot` 与 `skillRoot` 全链路透传：

- `projectRoot`：目标项目根目录。
- `skillRoot`：默认 `.agents/skills/mainline-incident`。
- Persona：`<skillRoot>/references/personas/`。
- Schema：`<skillRoot>/schemas/`。
- 脚本：`<skillRoot>/scripts/`。
- 运行态：`.artifacts/mainline-incident/<incident_id>/`。

## 验证

```bash
tools/workflow-kit/verify.sh
```

覆盖 build 漂移、core/fixture、validator/audit/report writer、fake adapter、并发、真实临时 Git、安装器、静态设计审计和 P0 回归 guards。
