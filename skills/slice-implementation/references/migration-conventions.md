# 数据库迁移规范（时间戳前缀 + Expand-and-Contract）

本文件是 `skills/slice-implementation/SKILL.md` 的展开参考，适用于 `risk_tags` 含 `data_migration`，或任何需要 DDL 变更的切片。

## 1. 为什么用时间戳前缀

并发 WF-E1 会同时开多条分支。若迁移文件用连续序号（`001_init.sql`、`002_add_price.sql`），两条并发分支都会创建 `003_xxx.sql`，合并时互相覆盖或产生同名冲突。

**约定**：迁移文件名一律为

```text
<YYYYMMDDHHMMSS>_<snake_case_description>.sql
```

- 时间戳精确到秒，取 UTC；
- 后半段用 snake_case 描述意图（如 `add_product_stock`、`backfill_order_status`）；
- 同一分支内多次迁移也要用不同时间戳，不要复用或手改序号。

自检（列出本次新增迁移并校验命名）：

```bash
git diff --name-only --diff-filter=A "$(git merge-base HEAD origin/main)"...HEAD \
  | grep -E '(^|/)migrations/.*\.sql$' \
  | grep -vE '/[0-9]{14}_[a-z0-9_]+\.sql$' \
  && echo 'VIOLATION: migration filename is not <YYYYMMDDHHMMSS>_<snake_case>.sql'
```

## 2. Expand-and-Contract 三步

任何**不向后兼容**的 Schema 变更（删列、改名、改类型、删表、加非空约束）必须拆成三步，且三步分属不同的 PR / Issue：

| 阶段 | 动作 | 兼容性 | 谁来做 |
| --- | --- | --- | --- |
| **Expand（扩展）** | 新增新列/新表/新索引；旧列保留；新代码双写或只读旧列 | 旧代码完全可用 | 本切片 |
| **Migrate（迁移）** | 回填历史数据（可独立重跑的回填脚本）；切换读取到新列 | 旧代码仍可用 | 本切片或紧随其后的数据切片 |
| **Contract（收缩）** | 删除旧列/旧表/旧索引、去掉双写 | 仅在确认无旧代码残留后 | **后续独立切片** |

规则：

1. **禁止在一个 PR 里同时出现 Expand 与 Contract**；收缩阶段必须等所有读取旧列的分支合入后再单独发起。
2. **Expand 阶段必须可安全回滚**：回滚应用代码后旧 Schema 仍然可用，不丢数据。
3. **重命名 = 删列 + 加列**：走 Expand（加新列并双写）→ Migrate（回填）→ Contract（删旧列）三步，禁止原地 `RENAME COLUMN`。
4. **大表变更**：避免长时间全表锁；提供可重跑的回填脚本与明确的回滚/补偿方案。
5. **不可逆脚本**（`DROP COLUMN` / `DROP TABLE` / 不可逆数据转换）只在 Contract 阶段出现，并需在 PR 中标注不可逆点。

## 3. 与 `risk_tags` 的联动

| 风险标签 | 追加要求 |
| --- | --- |
| `data_migration` | 必须存在迁移文件；必须遵循三步；必须提供回滚说明 |
| `concurrency` | 迁移脚本不得在长事务里改大表；与代码双写/锁顺序要一致 |
| `breaking_api` | API 侧同样按 Expand-and-Contract：新字段可选 → 双写 → 必填 → 废弃旧字段 |

## 4. 与代码改动的顺序

同一分支内 Expand 迁移与实现代码的先后顺序按部署期安全来定：

- **先 Expand 后改代码**：迁移先上线，旧代码仍兼容；新代码在旧 Schema 上也能跑（读旧列时走兼容分支）。
- **收缩永远单独一批**：Contract 阶段的 PR 不夹带其它业务变更，便于独立回滚与审计。

## 5. 自查清单

- [ ] 所有新增迁移文件名为 `<YYYYMMDDHHMMSS>_<snake_case>.sql`
- [ ] 没有同一 PR 内的 Expand + Contract
- [ ] 回填脚本可重跑（幂等），且不依赖应用层代码
- [ ] PR 描述写明：本次处于哪个阶段、回滚方式、后续 Contract 的前置条件
- [ ] 迁移涉及 `write_paths` 之外的目录时，已按 DCR / 范围变更流程上报，而不是自行写入
