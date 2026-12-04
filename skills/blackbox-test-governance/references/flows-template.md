# Black-Box Test Flows Index (`tests/FLOWS.md`)

> 本文件是全仓黑盒测试的唯一动线索引。E2E Tester 编写任何测试前必须先查表：属于已有动线的新规则或分支，强制在对应文件中追加 `test(...)`；仅新增独立闭合用户目标时新建语义化文件并同步登记。

| flow | subsystem | covers | file |
| --- | --- | --- | --- |
| product-publish | catalog | 商品草稿创建、编辑、上架、下架及库存/状态冲突拒绝 | tests/e2e/catalog/product-publish.spec.ts |
| product-search | catalog | 商品列表筛选、分页与关键词搜索 | tests/e2e/catalog/product-search.spec.ts |
| product-concurrency | catalog | 商品并发更新乐观锁 409 冲突与事务一致性 | tests/api/catalog/product_concurrency_test.go |
| order-checkout | catalog,order | 跨子系统黄金主线：商品上架 → 创建订单 → 扣减库存 → 支付完成 | tests/e2e/journeys/order-checkout.spec.ts |
