# Black-Box Test Flows Index (`tests/FLOWS.md`)

> 本文件是全仓黑盒测试的轻量化能力总览看板，与自描述目录树（`tests/e2e/<sub>/<object>-<capability>.spec.ts`、`tests/api/<sub>/<object>_<capability>_test.go`）保持 100% 双向一致。E2E Tester 修改或新增测试前先定位目标能力文件：属于既有能力的新规则或正反向分支，在对应文件中直接追加 `test(...)`；仅新增独立闭合用户能力时新建语义化文件并同步登记。

| flow | subsystem | covers | file |
| --- | --- | --- | --- |
| product-create | catalog | 商品创建表单：合法填报提交保存、非法字段/空值拒绝、重复 SKU 冲突拒绝 | tests/e2e/catalog/product-create.spec.ts |
| product-publish | catalog | 商品上架/下架闭环：合法上架刷新持久化、库存为 0 拒绝提示、下架恢复草稿 | tests/e2e/catalog/product-publish.spec.ts |
| product-publish-api | catalog | 商品上架/下架后端契约：并发乐观锁 409、越权 403、非法状态跃迁与 `-race` 校验 | tests/api/catalog/product_publish_test.go |
| product-search | catalog | 商品列表筛选、分页与关键词搜索 | tests/e2e/catalog/product-search.spec.ts |
| order-checkout | catalog,order | 跨子系统黄金主线：商品上架 → 创建订单 → 扣减库存 → 支付完成 | tests/e2e/journeys/order-checkout.spec.ts |
