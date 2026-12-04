---
name: mainline-incident
description: WF-E4 主干事件响应工作流。CI-2 确认 main 持续失败后，执行稳定复现、Flake-aware 肇事定位、不可逆 DDL 人工闸口、Revert-First、缺陷 Issue 闭环、幂等副作用与槽位释放。
---

# WF-E4 Mainline Incident

## 触发条件

- `ci2_failed`：CI-2 已排除已知 Flake / Runner 抖动，确认 `main` 持续失败。
- `revert_pr_merged`：平台确认 Revert PR 已通过 CI-1 并合并，进入缺陷 Issue 闭环。

## 运行入口

安装后由 ZCode 加载目标项目的 `.zcode/workflows/mainline-incident.dwf.ts`。资源仓库中的可见构建产物为 `workflows/mainline-incident.dwf.ts`。

## 必读参数

- `projectRoot`：目标项目根目录。
- `skillRoot`：默认 `.agents/skills/mainline-incident`。
- `incidentPath`：CI-2 事件 JSON。
- `applyApproved`：默认 `false`。
- `approvalRef`：审批台账引用；真实外部写操作必须同时显式批准并通过 scope/action 校验。

## 安全边界

- 默认 Dry-Run，只生成计划、报告与证据。
- 严禁直推 `main`，严禁 roll-forward 修改业务代码。
- 不可逆或未知 DDL 必须进入 `wait_human`。
- 子 Agent 不执行 Git/平台副作用；所有确定性操作由包内脚本执行。
- 业务运行态只写 `.artifacts/mainline-incident/<incident_id>/` 或显式 `artifactDir`。

## 包内资源

- `references/personas/`：肇事定位与事故叙述角色。
- `schemas/`：CI-2 输入、culprit report、incident report。
- `scripts/`：适配器、校验、审计、确定性报告落盘与安装器。
- `tools/workflow-kit/`：core/body/build/facade/verify。
- `tests/`：fake adapter、固定 fixture、并发与真实临时 Git 测试。
