# L3 交叉审查

## 1. 目的

交叉审查用独立上下文降低作者盲区。它不是增加一个“看一眼”的步骤，而是让作者、Reviewer、Confirmer 和 Triage 承担不同责任，使结论既有专业判断，也有可复核证据。

## 2. 基本拓扑

```text
Author -> Draft/Implementation
  -> Reviewer（独立上下文，尝试反驳）
       -> Finding
            -> Confirmer（新上下文，仅复现证据）
                 -> verified / unconfirmed
            -> Triage（统一尺度去重、定级）
  -> Author 修订
  -> Fresh Final Reviewer（未见早期稿件）
```

### Author

负责真实产物和自检，不写独立结论，不因 Reviewer 提出意见而缩小原始要求。

### Reviewer

- 阅读真实产物和来源，不只看作者摘要；
- 目标是发现会破坏需求、正确性、可维护性或可验证性的具体问题；
- 不修改被审对象；
- Finding 必须包含位置、问题、证据和影响。

### Confirmer

- 是未参与创作的新上下文；
- 只根据 Finding 的证据独立复现；
- 可以运行只读检查，不修复；
- 无法复现的 Finding 保留并标记 `unconfirmed`，不静默删除。

### Triage

一个共享上下文对全部 Finding 使用统一尺度，负责去重、定级和决定哪些进入修复。Triage 是校准判断，不替代 Confirmer 的复现。

### Fresh Final Reviewer

修订循环结束后，由未看过早期稿件的 Reviewer 做最终审查。它只回答“最终版本还会坏在哪里、还缺什么”，避免原 Reviewer 被自己的历史意见锚定。

## 3. 并行与流水线

独立文件、TASK、Claim 可以并行审查。每个 Finding 的确认应在该 Reviewer 返回后立即开始，而不是等待所有 Reviewer：

```ts
const reviewed = await Promise.all(
  items.map(async (item) => {
    const review = await agent(`reviewer-${item.id}`).ask<Review>(assignment(item));
    return Promise.all(
      review.findings.map((finding, index) =>
        agent(`confirmer-${item.id}-${index}`).ask<Confirmation>(finding),
      ),
    );
  }),
);
```

只有需要跨文件去重、全局排序或汇总时才设置最终 barrier。

## 4. 在设计工作流中的应用

- Program Design：Design Reviewer 审查 UI Foundation、Tokens、组件库和交互范式；Contract Reviewer 审查共享模型与平台契约；Document Verifier 审查 Program Manifest 和 REQ 组合；
- Requirement Design：Design Reviewer 审查 REQ 级架构、场景和 UI 使用方式；Contract Reviewer 审查 FE/BE/SYNC 契约；两个 Document Verifier 在 Verify Design Package 并行覆盖规格一致性和任务可执行性；完成前必须确认 Readiness Decision 完整；
- 阻塞 Finding 经 Confirmer 复核后回到对应规划层；Program 基线问题不进入单 REQ 修补。

## 5. 在实现工作流中的应用

- Verify：Delivery、QA、E2E 三类 lens 并行；
- 每个 Finding 独立确认，Triage 去重定级；
- Investigate：Investigator 的因果结论由 Fresh Confirmer 复核；
- Repair：Targeted Verifier 独立于修复作者；
- 新一轮 Verify 使用新的 Reviewer 上下文，不复用旧干净轮结论。

## 6. 审查深度

审查层数不是固定的。Reviewer、Confirmer、Fresh Final Reviewer 的使用深度按 Change Class 决定，见 [L4 Governance 审查深度分级](../l4-mechanisms/L4-governance.md#5-成本)。Class A 可以只用一个受影响范围的 Reviewer；Class C 的设计文档需要完整三层。

## 7. 边界与反模式

- 不让 Reviewer 同时承担作者职责；
- 不把 Reviewer 的“通过”当作真实测试结果；可判定检查使用 `world.run`；
- 不为每个产物叠加 Reviewer、Confirmer、Triage 和 Final Reviewer 四层重复成本；按风险选择必要机制；
- 不把未复现 Finding 直接删除；
- 不让修订循环无限进行；耗尽后返回未收敛结论；
- 不在 ask 中塞入大文件内容，传路径让 Reviewer 自己读取。
