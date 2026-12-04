# Black-Box Test Tag Dictionary (`tests/TAGS.md`)

## 1. 子系统标签（`@sub:<subsystem>`）

| tag | subsystem | 说明 |
| --- | --- | --- |
| `@sub:catalog` | catalog | 商品目录子系统 |

## 2. 动线标签（`@flow:<flow>`）

合法值以 `tests/FLOWS.md` 的 `flow` 列为唯一事实源。

## 3. 验收标准追溯标签（`@ac:<plan_key>:<AC-ID>`）

格式正则：`^@ac:[A-Z0-9]+-[A-Z0-9-]+:[A-Za-z0-9_-]+$`。
