# mainline-incident (WF-E4)

WF-E4 主干事件响应的可见、可安装执行层 Skill 包。权威方法论仍以仓库根 `blueprint/l3-workflows/L3-wf-mainline-incident.md` 为准；本包的 `references/blueprint/` 为安装包内参考副本。

## 目录

```text
workflows/
└── mainline-incident.dwf.ts          # 可见构建产物

skills/mainline-incident/
├── README.md
├── SKILL.md
├── references/
│   ├── agents-md.md
│   ├── blueprint/
│   │   └── L3-wf-mainline-incident.md
│   └── personas/
│       ├── e4-culprit-finder.md
│       └── e4-mainline-responder.md
├── schemas/
├── scripts/
├── tests/
└── tools/workflow-kit/
```

## 安装

```bash
python3 skills/mainline-incident/scripts/install.py \
  --target /path/to/target-project
```

可选：

```bash
--force          # 覆盖已安装的同名 Skill
--ignore-zcode   # 向目标项目 .gitignore 追加 /.zcode/
```

安装器会：

1. 拒绝安装到资源仓库自身。
2. 复制 Skill（含 `references/blueprint/`）到 `<target>/.agents/skills/mainline-incident/`。
3. 调用包内 `build.py` 生成 `<target>/.zcode/workflows/mainline-incident.dwf.ts`。
4. 不覆盖目标项目自有 `AGENTS.md`。

## 开发验证

```bash
skills/mainline-incident/tools/workflow-kit/verify.sh
```

## 默认安全边界

- `applyApproved=false`：只生成计划、报告和证据。
- 真实外部写操作必须显式批准并通过审批台账校验。
- 不可逆或未知 DDL 进入 `wait_human`。
- 运行态只写 `.artifacts/mainline-incident/<incident_id>/` 或显式 `artifactDir`。
