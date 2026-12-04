import assert from "node:assert/strict";
import test from "node:test";

import {
  buildGateArgs,
  deriveRouting,
  filterVerifiedReworkTargets,
} from "./admin-route-core.ts";

test("filterVerifiedReworkTargets 保留 spec-integrator 目标", () => {
  const targets = [
    { agent: "spec-integrator" as const, failedItems: [7], fixInstructions: "修复融合" },
  ];
  const confirmations = [{ itemNumber: 7, verdict: "verified" as const, evidence: "已复现" }];
  assert.deepEqual(filterVerifiedReworkTargets(targets, confirmations), targets);
});

test("filterVerifiedReworkTargets 合并同角色目标，避免子智能体重名", () => {
  const targets = [
    { agent: "flow-modeler" as const, failedItems: [7, 8], fixInstructions: "修复状态" },
    { agent: "flow-modeler" as const, failedItems: [9], fixInstructions: "补齐异常切片" },
    { agent: "ux-designer" as const, failedItems: [12], fixInstructions: "补 409" },
  ];
  const confirmations = [
    { itemNumber: 7, verdict: "verified" as const, evidence: "a" },
    { itemNumber: 9, verdict: "verified" as const, evidence: "b" },
    { itemNumber: 12, verdict: "verified" as const, evidence: "c" },
  ];
  assert.deepEqual(filterVerifiedReworkTargets(targets, confirmations), [
    {
      agent: "flow-modeler",
      failedItems: [7, 9],
      fixInstructions: "修复状态；补齐异常切片",
    },
    { agent: "ux-designer", failedItems: [12], fixInstructions: "补 409" },
  ]);
});

test("buildGateArgs 支持任意 DCR 路径与期望目标", () => {
  assert.deepEqual(
    buildGateArgs("dcr", "modules/m", "skills/admin-spec/scripts/validate_gates.py", {
      dcrFile: "docs/dcr/DCR-1.json",
      expectedTarget: "module",
      expectedModuleId: "m",
    }),
    [
      "skills/admin-spec/scripts/validate_gates.py",
      "--gate",
      "dcr",
      "--dir",
      "modules/m",
      "--dcr-file",
      "docs/dcr/DCR-1.json",
      "--expected-target",
      "module",
      "--expected-module-id",
      "m",
    ],
  );
});

test("deriveRouting 从 00-scope 路由表确定性推导启用的分线", () => {
  assert.deepEqual(
    deriveRouting({
      subScenarioRouting: [
        { routes: ["01A", "01C"] },
        { routes: ["01A"] },
      ],
    }),
    { run01A: true, run01B: false, run01C: true },
  );
});
