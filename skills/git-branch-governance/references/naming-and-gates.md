# Git Branch Naming, Reverse-Lookup & Gate Snippets

本参考手册配套 `skills/git-branch-governance/SKILL.md`，提供可直接复制执行的正则、派生函数、查重与反推命令。

## 1. 规范正反例对照

| 场景 | 合法分支名 | 对应 Worktree | 反例（严禁） |
| --- | --- | --- | --- |
| 规划切片 `#42`（`CAT-03`，上架能力） | `feat/i42-cat-03-product-publish` | `../.worktrees/i42-cat-03` | `feat/cat-03-delivery`（缺 Issue 主键）、`CAT-03`（无前缀） |
| 临时 Bug `#108`（`sub::order`，重复回调） | `fix/i108-order-duplicate-payment` | `../.worktrees/i108-order` | `fix/bug-108`（缺子系统与能力语义）、`hotfix/pay`（缺 Issue 号） |
| 文档/DCR `#116`（`sub::catalog`） | `docs/i116-catalog-stock-spec` | `../.worktrees/i116-catalog` | `docs/update`（不可定位） |
| 工程基建 `#120`（无子系统标签） | `chore/i120-core-ci-playwright-shard` | `../.worktrees/i120-core` | `ci/shard`（非受控前缀且缺 Issue 号） |

## 2. 确定性派生与校验（Python 片段）

```python
import re

ALLOWED_TYPES = {"feat", "fix", "refactor", "docs", "chore"}
BRANCH_RE = re.compile(
    r"^(?P<type>feat|fix|refactor|docs|chore)/i(?P<issue_id>[1-9][0-9]*)-(?P<rest>[a-z0-9]+(?:-[a-z0-9]+)*)$"
)
MAX_BRANCH_LEN = 64


def derive_branch(issue_id: int, scope: str, slug: str, change_type: str = "feat") -> str:
    t = change_type.strip().lower()
    if t not in ALLOWED_TYPES:
        raise ValueError(f"unsupported branch type: {change_type}")
    clean_scope = re.sub(r"[^a-z0-9]+", "-", scope.strip().lower()).strip("-") or "core"
    clean_slug = re.sub(r"[^a-z0-9]+", "-", slug.strip().lower()).strip("-")[:32].rstrip("-")
    prefix = f"{t}/i{issue_id}-{clean_scope}"
    branch = f"{prefix}-{clean_slug}" if clean_slug else prefix
    if len(branch) > MAX_BRANCH_LEN:
        branch = branch[:MAX_BRANCH_LEN].rstrip("-")
    if not BRANCH_RE.fullmatch(branch):
        raise ValueError(f"derived branch violates governance regex: {branch}")
    return branch


def parse_branch(branch: str) -> dict[str, str]:
    m = BRANCH_RE.fullmatch(branch.strip())
    if not m or len(branch.strip()) > MAX_BRANCH_LEN:
        raise ValueError(f"invalid branch name: {branch}")
    return {
        "type": m.group("type"),
        "issue_id": m.group("issue_id"),
        "rest": m.group("rest"),
    }
```

## 3. 建前唯一性查重与安全创建（Shell 模板）

```bash
ISSUE_ID=42
BRANCH="feat/i42-cat-03-product-publish"
WORKTREE="../.worktrees/i42-cat-03"

# 1) 查远端是否已有该 Issue 的分支（Git Ref 唯一性锁）
EXISTING=$(git ls-remote --heads origin "*/i${ISSUE_ID}-*" | awk '{print $2}' | sed 's|refs/heads/||')

git fetch origin main

if [ -n "$EXISTING" ]; then
  echo "REUSE existing remote branch: $EXISTING"
  git fetch origin "$EXISTING"
  git worktree add "$WORKTREE" "$EXISTING"
else
  echo "CREATE new branch from origin/main: $BRANCH"
  git worktree add -b "$BRANCH" "$WORKTREE" origin/main
fi
```

## 4. 安全回收 Worktree（脏现场永不强删）

```bash
WORKTREE="../.worktrees/i42-cat-03"

if [ -d "$WORKTREE" ]; then
  if [ -n "$(git -C "$WORKTREE" status --porcelain)" ]; then
    echo "PRESERVE dirty worktree: $WORKTREE"
  else
    git worktree remove "$WORKTREE"
  fi
fi
```
