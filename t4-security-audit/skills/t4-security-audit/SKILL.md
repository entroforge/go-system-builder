---
name: t4-security-audit
description: WF-E3 T4 高危专项只读审计工作流。严格守卫 T4 + CI-1 全绿，按鉴权、资金、数据库迁移、破坏性 API 四维审计；默认 Dry-Run，PASS 交人类审批，REJECT 生成 WF-E2 t4_reject 事件，绝不自动 Approve/Merge。
category: execution
version: 1.1.0
injectAgentsMd: false
---

# WF-E3 T4 Security Audit

## 触发契约

仅当以下条件同时满足时运行：

- Issue envelope 的 `difficulty_tier == "T4"`；
- CI-1 全部必需检查为绿灯，包括 GitHub `status=completed + conclusion=success`；
- 工作区 `HEAD == event.pr.commit_sha`。

非 T4 或 CI-1 未全绿时零开销退出。

## 安装

在资源仓库执行：

```bash
python3 skills/t4-security-audit/scripts/install.py --target /path/to/project --ignore-zcode
```

更新已安装包：

```bash
python3 skills/t4-security-audit/scripts/install.py --target /path/to/project --force --ignore-zcode
```

安装落点：

- Skill：`<target>/.agents/skills/t4-security-audit/`
- Workflow：`<target>/.zcode/workflows/t4-security-audit.dwf.ts`

安装器不会覆盖目标项目根 `AGENTS.md`。公共铁律由包内 `references/agents-md.md` 显式注入。

## 运行参数

- `eventPath`：事件 JSON。
- `artifactDir`：仓库外绝对目录；报告、快照、状态、副作用账本与 WF-E2 事件按 `audit_key` 隔离。
- `repoRoot`：目标业务仓库根目录，默认 `.`。
- `skillRoot`：默认 `.agents/skills/t4-security-audit`。
- `adapter`：`dry-run`（默认）、`github`、`gitlab`。
- `applySideEffects`：默认 `false`；只有显式为 `true` 才允许真实评论、Label、Request Changes 与 WF-E2 标签副作用。

## 资产地图

- 公共铁律：`${ZCODE_SKILL_DIR}/references/agents-md.md`
- 角色人设：`${ZCODE_SKILL_DIR}/references/personas/e3-t4-security-auditor.md`
- 权威蓝图副本：`${ZCODE_SKILL_DIR}/references/blueprint/`
- 报告 Schema：`${ZCODE_SKILL_DIR}/schemas/t4-audit-report.schema.json`
- WF-E2 事件 Schema：`${ZCODE_SKILL_DIR}/schemas/pr-remediation-event.schema.json`
- 确定性编排：`${ZCODE_SKILL_DIR}/scripts/t4_audit.py`
- 报告校验：`${ZCODE_SKILL_DIR}/scripts/validate_t4_audit_report.py`
- 构建器：`${ZCODE_SKILL_DIR}/tools/workflow-kit/build.py`

## 安全边界

- 审计员使用全新只读上下文，不继承开发会话历史。
- 仓库内容在审计前后做 SHA-256 快照对比；排除 `.zcode/`、`.artifacts/`、`__pycache__`、`node_modules`、`.venv`。
- 缺证据或缺必查项规范化为 `BLOCKER → REJECT`，不会静默阻断。
- 提示注入扫描只识别结构化指令；可疑标记作为不可信证据交给审计员。
- 同一 PR + commit SHA 幂等；轮次按 `repo#pr` 跨 SHA 累计。
- 评论、Label、Request Changes 与事件写入都有完成标记，部分失败重跑不重复评论。
- 模型输出在写评论前转义 `@mention`、`<!--`、`-->`、`<script`。
- PASS 只表示建议放行，必须由人类工程负责人批准；WF-E3 从不执行 Approve 或 Merge。

## 验证

```bash
skills/t4-security-audit/tools/workflow-kit/verify.sh
```

验收包含：构建零漂移、TS core 单测、零依赖 Python 校验器、编排负向测试、fake adapter、真实 facade 类型检查和安装器测试。
