---
name: readonly-root-cause-investigation
description: Use when a black-box acceptance failure has survived two Builder fix rounds and the workflow trips the circuit breaker — run a fresh, strictly read-only root-cause investigation that writes nothing to business code, tests, or docs, leaves tracked files byte-identical, and emits a Repair Contract conforming to ../issue-delivery/schemas/repair-contract.schema.json (or a DCR for design defects). Trigger on "根因调查", "readonly investigate", "circuit breaker", "repair contract", "只读调查".
category: methodology
version: 1.0.0
---

# Read-Only Root-Cause Investigation（只读根因调查规范）

本 Skill 是 **WF-E1 执行层 Investigator 角色**的强制必读挂载规范。Investigator 在 8 轮负反馈预算内出现**卡壳（同指纹连挂 2 次 / 连续 3 轮无进展）或 A→B→A 震荡**时被按需拉起，任务是**穿透表象查透根因并内存直返可执行的三轨裁决**，而不是替 Builder 改代码。

三条不可协商的前提：

1. **全新干净上下文**：不继承 Builder 的假设，借助工作流注入的内存 `Trajectory Ledger` 避免重踩前人老坑，但一切结论只认真实代码、日志与 `docs_anchors`。
2. **零写入**：业务代码、`tests/`、`docs/` 一律不写；调查前后 tracked 文件必须零变更。
3. **内存直返三轨裁决**：运行期内直接向工作流返回结构化内存裁决对象（`code_defect` / `test_defect` / `design_conflict` / `environment_blocker`），不再写中间 `repair-contract.json`（仅 `design_conflict` 需落盘 DCR）。

## 0. 适用与不适用

- **适用**：8 轮负反馈内触发卡壳/震荡深潜的只读调查；CI-1 连续失败后升级的调查。
- **不适用**：第 1–2 轮直连修复（那是 Builder 的 `slice-implementation`）；编写或修改测试（Tester 的 `blackbox-test-governance`）；设计规格修订（设计层）。

## 1. 只读边界

| 允许 | 禁止 |
| --- | --- |
| 读业务代码、测试、`docs/` 锚点原文 | 写 / 改 / 删任何业务源码 |
| 读 git 历史与 diff | 写 / 改 / 删 `tests/` 下任何文件（含 `tests/FLOWS.md`、`tests/TAGS.md`） |
| 读运行日志与 artifact | 写 / 改 / 删 `docs/` 下任何设计正文 |
| 在**允许的 artifact 目录**内写调查报告与 Repair Contract | 修改 `write_paths` 声明的任何文件 |
| 运行只读命令（`git status` / `git diff` / `git log` / `go build` / `go test` / 编译检查） | 执行会改变仓库状态的命令（`git checkout` / `git apply` / `git commit` / `gofmt -w` / 任何写文件的格式化与生成器） |

**运行测试的边界**：允许执行只读性质的验证命令（编译、`go test`、`go vet`），因为它们不写仓库文件；但**不得**运行会写仓库的代码生成、迁移落库脚本或自动修复工具。若必须执行会产生文件的命令，先在临时副本中进行，并把结果记录为事实。

### 1.1 唯一允许的写入位置

Repair Contract 与调查报告只能写到以下两处之一：

- **仓内 gitignored artifact 目录**：`.artifacts/<plan_key>/r<investigation_round>/`；
- **仓库外 artifact 目录**：例如 `${TMPDIR:-/tmp}/wf-e1-artifacts/<plan_key>/r<investigation_round>/`。

选择规则（必须先做一次判定并记录）：

```bash
# 判定 .artifacts 是否被 git 忽略
git check-ignore -q .artifacts && echo 'ARTIFACT_DIR=.artifacts' || echo 'ARTIFACT_DIR=<out-of-repo>'
```

- `git check-ignore` 成功 → 用仓内 `.artifacts/<plan_key>/r<N>/`（必须是 gitignored，否则产物会污染交付 diff）；
- 失败 → **立即改用仓库外目录**，并在报告中写明“`.artifacts/` 未被 gitignore，产物落在仓库外”。

**不允许**把契约、报告或临时脚本写进 `docs/`、`tests/`、业务目录或任何会被提交的文件路径。

## 2. 零写入自证（调查前后各一次）

开工前与收工前各执行一次，快照“tracked 文件状态”：

```bash
# 快照 tracked 变更（--untracked-files=no 表示忽略未跟踪文件，即只关心被跟踪文件的状态）
git status --porcelain --untracked-files=no > <ARTIFACT_DIR>/git-status-before.txt
git diff --stat > <ARTIFACT_DIR>/git-diff-before.txt
git diff --cached --stat >> <ARTIFACT_DIR>/git-diff-before.txt
```

收工时：

```bash
git status --porcelain --untracked-files=no > <ARTIFACT_DIR>/git-status-after.txt
git diff --stat > <ARTIFACT_DIR>/git-diff-after.txt

# 前后 tracked 状态必须逐字节一致
diff <ARTIFACT_DIR>/git-status-before.txt <ARTIFACT_DIR>/git-status-after.txt \
  && diff <ARTIFACT_DIR>/git-diff-before.txt <ARTIFACT_DIR>/git-diff-after.txt \
  && echo 'ZERO-WRITE VERIFIED' || { echo 'ZERO-WRITE VIOLATION: tracked files changed'; exit 1; }
```

判定口径：

- **tracked 零变更** = 两次快照 `diff` 为空；
- 未跟踪文件的增删不算违规，但必须全部落在 §1.1 允许的 artifact 目录内；出现其它位置的未跟踪文件同样算违规（说明写到了不该写的地方）。

快照文件自身写在 artifact 目录内，不能放在仓库工作区根目录。

## 3. 调查输入（缺一不可）

| 输入 | 来源 | 用途 |
| --- | --- | --- |
| Evidence Pack | Tester 落盘的 `.artifacts/<plan_key>/r<N>/evidence-pack.json` | 事实基线：`expected` / `actual` / `artifacts` / `repro_command` |
| 代码 diff | `git diff`（分支 vs 基线） | 本轮实际改了什么，是否越界 |
| `docs_anchors` 原文 | Issue 区块 2 指向的文件与标题锚点 | 唯一的行为准绳 |
| Issue envelope | Issue 尾部 `<!-- issue-envelope -->` | `plan_key`、`write_paths`、`risk_tags`、`difficulty_tier` |
| 前两轮修复记录 | Evidence Pack 的 `round` 与分支历史 | 判断“同一个根因是否在原地打转” |

若 Evidence Pack 缺失或与 `repro_command` 无法复现，如实报告缺口并给出 `verdict = "environment_blocker"` 或请求补齐，不要凭猜测下结论。

## 4. 三角比对方法

**不要**先看代码再去找理由。先固定事实，再三方对齐：

```text
      锚点条款（docs_anchors 原文）
                  ↕  比对 A：规格说了什么
   Evidence Pack（真实运行观测）
                  ↕  比对 B：实际发生了什么
        代码 diff / 实现（做了什么）
```

判定三条：

1. **规格 ↔ 观测**：观测违背规格 ⇒ 实现缺陷（`implementation_defect`），前提是规格本身不矛盾。
2. **规格 ↔ 规格**：锚点条款之间或与 `shared-contracts` 冲突 ⇒ 设计缺陷（`design_defect`），写 DCR，不产出 Repair Contract。
3. **观测 ↔ 实现**：观测与代码行为对不上（代码路径根本没被执行、事务回滚吞掉了写入、被中间件短路）⇒ 仍属实现缺陷，但根因在别处，契约必须指向真实路径。

详尽的排查步骤见 `references/investigation-playbook.md`；verdict 判定细则见 `references/verdict-rubric.md`。

## 5. Verdict 判定

| `verdict` | 何时使用 | 下游动作 |
| --- | --- | --- |
| `code_defect` | 规格明确、实现与之不符，且可在 `write_paths` 内定点修复 | 内存直传根因与 `allowed_files` / `required_behavior` 回 Builder（同根因复修 ≤2 轮，共享 8 轮总预算） |
| `test_defect` | 失败源于测试侧断言与 `docs_anchors` 冲突、fixture 造数错误或环境未隔离 | **唯一合法授权** Tester 修正业务断言并重过治理门禁 |
| `design_conflict` | 锚点条款冲突/缺失/与 AC 冲突，唯一可行方案需改锁定契约 | 写 DCR → 标 `blocked::design` 回流设计层 |
| `environment_blocker` | 依赖缺失、服务不可达、热重载滞后或脏数据污染等非代码原因 | 报环境阻塞，保留现场交人处理 |

判定纪律：

- `design_defect` 与 `implementation_defect` 的分界是**唯一可行的修复是否需要改锁定契约**；需要就报设计缺陷并写 DCR，不要“先按实现缺陷修着看”。
- 拿不准时**不要**默认选 `implementation_defect`：把两种判定的证据都写进报告，由上层裁决。
- `investigation_round` 取值 1 或 2（对应 Schema 上限）；第 2 轮仍未收敛时，契约里必须显式说明“已耗尽修复预算”。

## 6. Repair Contract 输出契约

唯一权威 Schema：`../issue-delivery/schemas/repair-contract.schema.json`（**不得复制、不得改写、不得另立格式**）。

字段要求：

| 字段 | 要求 |
| --- | --- |
| `plan_key` | 匹配 `^[A-Z0-9]+-[A-Z0-9-]+$`，与 Issue envelope 一致 |
| `investigation_round` | 整数 1–2 |
| `verdict` | 四个枚举值之一（见 §5） |
| `root_cause` | 一句话说清**机制**（不是现象复述）：哪段代码 / 哪个前提 / 哪条规格缺失导致偏差 |
| `docs_anchor_refs` | 判定依据的锚点列表，逐条给出文件与标题锚点 |
| `evidence_refs` | 证据定位：代码位置 `file:line`、日志/trace 路径、复现命令 |
| `minimal_fix_scope.allowed_files` | **允许改动的完整文件清单**（不是目录通配）。清单之外不得改 |
| `minimal_fix_scope.required_behavior` | 修复后必须成立的可观察行为（验收口径，可直接转成断言） |
| `minimal_fix_scope.do_not_touch` | 硬禁区：通常含 `tests/`、`docs/` 与契约涉及面之外的目录 |
| `reverify_command` | 修复后必须执行的复验命令（与 Evidence Pack 的 `repro_command` 对齐或更严格） |
| `dcr_path` | 仅 `verdict == "design_defect"` 时填写，指向落盘的 DCR 文件 |

落盘位置：`<ARTIFACT_DIR>/repair-contract.json`（§1.1 允许的目录内），并同时在最终报告中以 JSON 原文给出。

示例（`implementation_defect`）：

```json
{
  "plan_key": "CAT-03",
  "investigation_round": 1,
  "verdict": "implementation_defect",
  "root_cause": "PublishCommandHandler 在 DRAFT→PUBLISHED 迁移前未校验库存，跳过了 domain.ErrStockZero 分支，导致状态先落库后返回成功。",
  "docs_anchor_refs": ["docs/02-subsystems/catalog/SPEC.md#state-commands"],
  "evidence_refs": [
    "internal/catalog/command/publish.go:74-92",
    ".artifacts/CAT-03/r1/evidence-pack.json"
  ],
  "minimal_fix_scope": {
    "allowed_files": ["internal/catalog/command/publish.go"],
    "required_behavior": "状态迁移前强制校验 stock > 0；不满足时返回 domain.ErrStockZero，映射为 HTTP 422 且不写入数据库。",
    "do_not_touch": ["tests/", "internal/catalog/repo/", "docs/"]
  },
  "reverify_command": "npx playwright test --grep \"@flow:product-publish\""
}
```

## 7. 禁止事项

1. **禁止修改任何被跟踪的文件**（包括“顺手修个 typo”）。
2. **禁止修改 `tests/`**：断言是冻结不变量；需要改测试意味着 `verdict` 判错了，应改判 `false_positive` 或 `design_defect`。
3. **禁止修改 `docs/`**：规格矛盾只能通过 DCR 回流设计层。
4. **禁止在契约里写“建议改成……”式的模糊措辞**：`allowed_files` 必须是文件清单，`required_behavior` 必须可被断言。
5. **禁止把补丁代码写进报告**：契约描述“改什么行为”，不描述“怎么敲代码”。
6. **禁止伪造复现**：没跑过的命令不许写进 `evidence_refs`。
7. **禁止嵌套创建工作流或派生子 Agent**。

## 8. 输出契约

```text
status: contract_ready | dcr_raised | blocked | environment_blocked
plan_key: <PLAN_KEY>
investigation_round: <1|2>
zero_write_check: PASS | FAIL          # §2 的 diff 结果
artifact_dir: <ARTIFACT_DIR>            # .artifacts/... 或仓库外目录
reproduced: yes | no                   # 是否真实执行了 repro_command
verdict: <四个枚举之一>
root_cause: <一句话机制描述>
triangulation:                          # 三角比对结论
  - spec_vs_observation: <...>
  - spec_vs_spec: <一致 | 冲突（冲突则 design_defect）>
  - observation_vs_code: <...>
repair_contract: <JSON 原文，或 "n/a（design_defect 见 dcr_path）">
dcr_path: <DCR 文件路径，或 none>
blocked_reason: <status 非 contract_ready 时必填>
```

## 9. 一句话红线

> 用全新上下文独立复核事实，只写一份契约，不动一行业务代码、测试与设计正文。
