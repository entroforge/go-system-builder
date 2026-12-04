# L4 Artifact 与 Report

## 1. 两种交付通道

### Report

`report()` 发布运行中的中间结果，具有以下特点：

- 即时到达用户和完成通知；
- 运行失败或停止时仍保留；
- resume 不会重复发布已记录项；
- 可路由到 dashboard preset。

适合：Finding、轮次结果、TASK 状态、审查结论和阻塞。

### Artifact

`artifact.*` 发布用户长期保留的交付物：

- `artifact.file` 发布仓库文件；
- `artifact.markdown` 发布工作流生成的 Markdown；
- `artifact.board`、`metrics`、`chart`、`table` 声明可视化看板；
- 每个 run 应有一个主要交付物，使用 `primary: true`。

适合：设计包、实现报告、审查报告、修复报告、验收和发布决策包。

## 2. 失败 salvaging

Finding 一确认就 `report`，不要只累积到数组末尾。局部阶段产物一旦落盘就发布 artifact。这样即使后续步骤失败，用户仍能获得已完成工作的交付物。

## 3. 看板设计

Bug 循环推荐使用 board：

```text
found -> confirmed -> investigating -> repairing
      -> targeted_verified -> reverify_pending -> closed
```

看板状态只是同一批 report 数据的投影，不创建第二套状态机。轮次和 open Finding 数量可用 metrics 展示。

## 4. 避免重复

- 不把同一报告同时作为 return 和 artifact 全文重复；
- 不为仓库中用户本来就会打开的文件再发布一张冗余卡片；
- 不为运行极短、无人观察的任务增加 dashboard；
- 多个 artifact 只保留真正不同、用户会分别打开的交付物。

## 5. 最终交接

工作流 return 使用紧凑结构：

```ts
interface WorkflowReport {
  conclusion: string;
  findings: Finding[];
  verified: string[];
  notCovered: string[];
}
```

return 告诉主 Agent 发生了什么、验证了什么、还有什么未知；artifact 是用户保留的完整交付物。

## 6. Run Summary

每个 run 结束时汇总一份 Run Summary artifact，记录各局部阶段的完成状态、子 Agent 调用、循环轮次、Finding 和停顿原因。它是评测的输入，结构见 [L4 Governance](L4-governance.md)。
