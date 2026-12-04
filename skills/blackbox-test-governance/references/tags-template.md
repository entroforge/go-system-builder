# Black-Box Test Tag Dictionary (`tests/TAGS.md`)

> 本文件定义全仓合法的黑盒测试标签枚举，由 `tools/validate_test_suite.py` 强制校核，防止标签拼写漂移导致 CI 漏测。

## 1. 子系统标签（`@sub:<subsystem>`）

| tag | subsystem | 说明 |
| --- | --- | --- |
| `@sub:catalog` | catalog | 商品目录子系统（含关联跨子系统黄金动线） |
| `@sub:order` | order | 订单交易子系统（含关联跨子系统黄金动线） |
| `@sub:iam` | iam | 身份认证与权限子系统 |

## 2. 动线标签（`@flow:<flow>`）

合法值以 `tests/FLOWS.md` 的 `flow` 列为唯一事实源，无需在本文件重复枚举。

## 3. 验收标准追溯标签（`@ac:<plan_key>:<AC-ID>`）

格式正则：`^@ac:[A-Z0-9]+-[A-Z0-9-]+:[A-Za-z0-9_-]+$`（例如 `@ac:CAT-03:AC-1` 或 `@ac:CAT-L1A-02:AC-1`）。
