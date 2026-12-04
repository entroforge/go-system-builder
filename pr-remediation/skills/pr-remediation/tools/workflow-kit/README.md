# WF-E2 Workflow Kit

- `core.ts`：纯 TypeScript 状态机，零 I/O。
- `body.ts`：薄编排正文，只调用 `python3 -S scripts/pr_remediation_runtime.py`、Agent 与 ZCode facade。
- `build.py`：将 core + body 生成到可见 `workflows/pr-remediation.dwf.ts`。
- `verify.sh`：包内完整验收。

```bash
python3 -S skills/pr-remediation/tools/workflow-kit/build.py \
  --output workflows/pr-remediation.dwf.ts

python3 -S skills/pr-remediation/tools/workflow-kit/build.py \
  --check \
  --output workflows/pr-remediation.dwf.ts

skills/pr-remediation/tools/workflow-kit/verify.sh
```
