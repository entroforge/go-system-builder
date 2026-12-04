---
name: slice-implementation
description: Use when implementing or minimally repairing one issue slice from a 5-block Issue body plus its hidden issue-envelope — enforcing the write_paths whitelist, forbidding any write to tests/ and docs/, timestamped migrations with Expand-and-Contract, testability-only requests, minimal-fix discipline, and DCR recognition. Trigger on "implement this issue", "slice implementation", "按 docs_anchors 实现", "修复这个切片", "Builder 编码", or any Builder-role assignment in an issue-delivery workflow.
category: methodology
version: 1.0.0
---

# Slice Implementation（切片实现规范）

本 Skill 是 **WF-E1 执行层 Builder 角色**的强制必读挂载规范。它约束“把一条标准 Issue 变成一个可机验的切片”这一件事：读什么、能写什么、怎么写、什么时候必须停手。

规范全部拆解为可判定的硬约束（写路径白名单、禁写 `tests/` 与 `docs/`、迁移时间戳、Expand-and-Contract 顺序），凡属机器可判定的部分都由外层零 Token 门禁兜底拦截；本 Skill 负责让 Agent **一次做对**，而不是靠门禁反复打回。

## 0. 适用与不适用

- **适用**：Builder 在隔离 Worktree 中执行一条 Issue 的首次实现，或按 Evidence Pack / Repair Contract 做第 1–2 轮原地修复。
- **不适用**：编写或修改黑盒测试（归 E2E Tester，见 `skills/blackbox-test-governance/SKILL.md`）；根因调查与 Repair Contract 产出（归 Investigator，见 `skills/readonly-root-cause-investigation/SKILL.md`）；设计规格撰写与修订（归设计层，执行层只能写 DCR）。

## 1. 动手前必读

1. Issue 正文的 **5 个可见区块**（目标与切片边界 / 权威设计锚点 / 代码边界 / 依赖与关联 / 可机验验收标准）与尾部 **隐藏 `<!-- issue-envelope -->`** 载荷；字段语义见 `references/issue-contract.md`。
2. `../issue-delivery/schemas/issue-envelope.schema.json`：envelope 的机器可读契约（`plan_key`、`write_paths`、`difficulty_tier`、`risk_tags`、`human_gates` 等）。
3. Issue 区块 2 列出的**每一个** `docs_anchors`：文件与标题锚点必须物理存在，不存在即为 Phase 0 阻塞项，不要靠猜测补设计。
4. `references/migration-conventions.md`：当 `risk_tags` 含 `data_migration` 或需要 DDL 变更时必读。
5. `references/repair-and-dcr.md`：修复轮与 DCR 判定表。

## 2. 写边界：白名单只有一条，越界即失败

**唯一可写集合 = Issue envelope 的 `write_paths`（含 Issue 区块 3 复述的允许写入路径）。**

| 允许 | 禁止 |
| --- | --- |
| `write_paths` 声明的目录/文件 | `tests/` 下的任何文件（测试、夹具、`tests/FLOWS.md`、`tests/TAGS.md`） |
| Issue 明确声明的迁移目录（如 `migrations/`） | `docs/` 下任何锁定设计正文 |
| — | `write_paths` 之外的任何业务目录、其他子系统目录、共享契约目录 |

理由很直接：验收断言属于 Tester，锁定规格属于设计层。Builder 触碰这两处，等于单方面改掉判卷标准与考题，任何“通过”都不再可信。

实现期用下面的确定性检查自证边界（先写清单，再比对前缀）：

```bash
# 1) 生成本次改动清单（基线按实际分支调整）
git diff --name-only "$(git merge-base HEAD origin/main)"...HEAD > /tmp/wf-e1-changed.txt

# 2) 把 Issue 的 write_paths 逐行写入 /tmp/wf-e1-write-paths.txt（一行一个路径）
# 3) 前缀白名单比对，越界即退出码 1
python3 - <<'PY'
import pathlib, sys
wp = [l.strip() for l in pathlib.Path('/tmp/wf-e1-write-paths.txt').read_text().splitlines() if l.strip()]
changed = [l.strip() for l in pathlib.Path('/tmp/wf-e1-changed.txt').read_text().splitlines() if l.strip()]
bad = [f for f in changed if not any(f == w or f.startswith(w.rstrip('/') + '/') for w in wp)]
for f in bad:
    print('OUT-OF-SCOPE:', f)
sys.exit(1 if bad else 0)
PY

# 4) 禁写区一票否决（与上面的白名单并列，不可替代）
grep -E '^(tests|docs)/' /tmp/wf-e1-changed.txt && echo 'VIOLATION: touched tests/ or docs/' && exit 1
```

`write_paths` 是**前缀**授权（`internal/catalog/` 覆盖其下全部文件），不是精确文件清单；一旦实现需要写白名单之外的文件，**不要顺手扩写**，按 §6 处理。

## 3. 实现流程

### Step 0 — 建立事实基线（不猜设计）

读 Issue 区块 1/2/3/5，逐条把 `docs_anchors` 的对应条款抄成一份“本切片必须满足的约束清单”。任何一条约束在锚点原文里找不到对应条款，**不要用经验补齐**，按 §6 升级。

### Step 1 — 定位既有实现与复用点

先找同类实现（同一子系统的既有 command / service / repo 层），确认本次是新增还是扩展。禁止为了“看起来干净”重排无关文件：PR diff 只应包含本切片必需的改动。

### Step 2 — 写实现

- 行为严格对齐锚点条款：状态机前置条件、错误码、HTTP 映射、并发语义（乐观锁 `version` → `409`）、权限边界，逐条对应；
- 复用既有组件，缺公共 UI 组件时按 `return_to_ui_iterate` 回流，不在本切片自造一套；
- 不引入 Issue 未声明的新依赖、新配置项、新对外接口。

### Step 3 — 数据库迁移（需要 DDL 时）

必读 `references/migration-conventions.md`。三条底线：

1. **文件名时间戳前缀** `YYYYMMDDHHMMSS_<snake_case_name>.sql`，杜绝并发 PR 连续编号撞车；
2. **不兼容变更一律 Expand-and-Contract 三步**（扩展 → 迁移 → 收缩），禁止一次性删列/改型/删表；
3. **可安全回滚**：Expand 阶段的代码回滚对旧 Schema 完全兼容。

### Step 4 — 可测试性契约（只加观测点，不改语义）

黑盒验收要求“真实入口 + 真实落库 + 可定位”。当 Tester 提出可测试性补位请求时：

| 允许 | 拒绝 |
| --- | --- |
| 补 `data-testid` / `aria-label` 等**可观测标识** | 放宽或删除任何验收断言 |
| 暴露只读的诊断字段、稳定的错误码 | 为“方便测试”新增业务分支或旁路开关 |
| 让已存在的分支可被稳定触发（如把隐式默认值显式化） | 改写 `docs_anchors` 规定的业务行为 |

原则：**可测试性请求只解决“看不见”，不解决“不对”**。收到要求改业务行为的请求，按 §6 走 DCR。

### Step 5 — 静态底线（本地必须全绿）

```bash
go build ./...                       # 或目标子集
go vet ./...
tsc --noEmit                         # 前端切片
# 仓库既有 Linter 命令（以目标项目 Makefile / CI 配置为准）
```

外层门禁会跑 `write_paths` 白名单与迁移时间戳校验；本地自查能省掉一整轮往返。

### Step 6 — 复验与移交

按区块 5 的每条 AC 绑定的验证命令逐条执行（或至少执行与本切片相关的子集），确认命令真实可运行、退出码为 `0`。**不要**用 `go test` 冒充 `verify_type == "e2e"` 的 AC。

## 4. 修复轮：原地最小修复与轮内短澄清

修复轮由外层工作流在内存中直接透传两类输入，二者的共同纪律是**只改该改的**：

| 输入（内存直传） | 允许改动的集合 | 依据 |
| --- | --- | --- |
| 失败诊断（Tester 直连，共享 8 轮总预算） | 违背该条 AC 所涉及的 `write_paths` 实现路径 | `expected` / `actual` / `raw_error_tail` 与 `repro_command` |
| 根因裁决（Investigator 深潜直传） | `allowed_files` | `root_cause` / `required_behavior` / `do_not_touch` |

修复轮的纪律：

1. **善用轮内短澄清（≤2 次/轮）**：若复现前置条件不清、缺 `data-testid` 或怀疑测试夹具数据不对，先在当前轮次内向 Tester 提问澄清，**不要盲改代码再跑整套测试**；但严禁请求或诱导 Tester 放宽任何业务断言；
2. 禁止重构、重命名、移动与本次失败无关的文件（会淹没 diff、扩大回归面）；
3. 禁止修改 `tests/` 去迁就实现（仅当只读 Investigator 独立裁决 `verdict = "test_defect"` 时由 Tester 修正）；
4. 禁止把 `do_not_touch` 列出的文件写进去；
5. **预算与复测**：每次改动后的静态编译/Vet/Lint 失败就地自修（≤2 次，不消耗 8 轮黑盒预算）；通过后优先由 L1 秒测挂掉的 `repro_command`，转绿再过 L2 整能力文件回归。

出现同指纹连挂 2 次、连续 3 轮无进展或 A→B→A 震荡时，外层会拉起全新只读 Investigator；Builder 此时停止盲改，等待内存直传的根因裁决。

## 5. DCR 识别：什么情况下必须停手

出现下列任一情形，**立即停止编码**，不要“绕过去先跑通”：

1. `docs_anchors` 两条条款互相矛盾（如状态机前置条件与错误码表冲突）；
2. 锚点要求的接口/字段/交互规则在文档中缺失，无法在不猜测业务语义的前提下实现；
3. Issue 的 AC 与锚点规格直接冲突；
4. 唯一可行方案必须修改已锁定的领域模型、共享契约或公共 UI 基线；
5. 锚点引用的文件或标题锚点不存在。

处置流程（详见 `references/repair-and-dcr.md`）：

1. 写下事实证据（复现命令、失败输出、代码位置、冲突的两条锚点原文）；
2. 落盘 DCR：`docs/<target-asset-dir>/dcr/DCR-<plan_key>-<seq>.md`，字段按 `dcr_id` / `source_plan_key` / `target` / `change_class` / `conflicting_anchors` / `factual_evidence` / `proposed_resolution` 填写；
3. 把 Issue 标为 `blocked::design`，停止实现并上报；
4. **不要**替设计层越权定稿：只描述冲突与期望澄清方向。

## 6. 停止条件与升级

遇到下列情况，如实升级而不是硬凑一个“通过”的结论：

- 需要修改 `write_paths` 之外的业务文件 → 报告越界原因，由调度层决定加挂 `independent_review` 或改写 Issue；
- 缺少公共复用 UI 组件 → `return_to_ui_iterate`；
- 上游规格矛盾或缺失 → 写 DCR，标 `blocked::design`；
- 验证命令本身在环境里跑不通 → 报 `environment_blocker`，不要伪造通过。

## 7. 输出契约

完成一轮实现或修复后，输出：

```text
status: implemented | repaired | blocked | blocked::design
plan_key: <PLAN_KEY>
branch: feat/<plan_key>-<slug>
changed_files:            # 全部落在 write_paths 内
  - <path>
docs_anchors_applied:     # 逐条对应区块 2 的锚点
  - <anchor> → <落地位置 file:line>
ac_results:               # 逐条对应区块 5 的 AC
  - AC-1 [unit] PASS — go test -run TestXxx ./internal/... (exit 0)
static_baseline:          # go build / go vet / tsc / linter 的真实退出码
migration_files:          # 文件名 + Expand/Contract 阶段标记（无则写 none）
testability_changes:      # 实际补的可观测标识（无则写 none）
notes:                    # 越界原因、阻塞项、待澄清点
```

原则：**没有真实跑过的命令不许写 PASS**。写“未运行”比写“通过”安全得多。

## 8. 一句话红线

> 只在 `write_paths` 内实现锚点规定的行为，不碰 `tests/` 与 `docs/`，不把可测试性变成业务让步；需要越界、需要改规格、需要猜测设计时，停下来升级。
