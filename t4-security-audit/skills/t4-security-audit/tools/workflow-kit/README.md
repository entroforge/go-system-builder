# WF-E3 Workflow Kit

本目录属于可见 skill 源包 `skills/t4-security-audit/`。资源仓的生成物位于 `workflows/t4-security-audit.dwf.ts`；安装后由 `scripts/install.py` 生成到目标项目 `.zcode/workflows/`。

## 文件职责

| 文件 | 职责 |
| --- | --- |
| `core.ts` | 纯 TypeScript：参数构造、receipt 解析、只读差异、审计提示词、路由结果与运行元数据 |
| `core.test.ts` | core 的 Node 单元测试 |
| `body.ts` | 薄编排正文；确定性门禁全部通过 `world.run` 执行，模型只做只读审计 |
| `build.py` | 将 core 内联进 body，生成无 `import/export` 的 `.dwf.ts`；支持 `--check` |
| `facade.d.ts` | 本 kit 的 ZCode facade 类型副本 |
| `verify.sh` | 构建、单测、安装器、静态审计、CLI smoke 与真实 facade 类型检查 |

## 运行时路径

`body.ts` 默认从以下位置读取资产：

```text
.agents/skills/t4-security-audit/references/agents-md.md
.agents/skills/t4-security-audit/references/personas/e3-t4-security-auditor.md
.agents/skills/t4-security-audit/scripts/t4_audit.py
.agents/skills/t4-security-audit/scripts/validate_t4_audit_report.py
```

可通过 `skillRoot` 覆盖；`repoRoot` 会透传到所有 Python 子命令。

## 构建与验收

```bash
python3 -B skills/t4-security-audit/tools/workflow-kit/build.py --check \
  --output workflows/t4-security-audit.dwf.ts
node --experimental-strip-types --test skills/t4-security-audit/tools/workflow-kit/*.test.ts
bash skills/t4-security-audit/tools/workflow-kit/verify.sh
```

测试只使用固定 fixture、临时 Git 仓库与 fake adapter，不执行真实平台副作用。
