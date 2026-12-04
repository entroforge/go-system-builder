import assert from "node:assert/strict";
import test from "node:test";

import {
  MAX_DIRECT_ROUNDS,
  MAX_REPAIR_ROUNDS,
  MAX_STATIC_ROUNDS,
  deliveryBranch,
  dcrArtifactPath,
  failureFingerprint,
  formatAssignment,
  initialDeliveryState,
  isTerminal,
  scriptArgs,
  stripFrontmatter,
  transition,
  type DeliveryState,
} from "./issue-delivery-core.ts";

function passedPreflight(): DeliveryState {
  return transition(initialDeliveryState(), { type: "preflight_passed" });
}

function passedStatic(): DeliveryState {
  return transition(passedPreflight(), { type: "static_passed" });
}

test("stripFrontmatter 剥离 YAML frontmatter 并保留正文", () => {
  const raw = "---\nname: builder\ndescription: 开发\n---\n\n# 角色定位\n正文";
  assert.equal(stripFrontmatter(raw), "# 角色定位\n正文");
});

test("formatAssignment 覆盖责任、输入、输出、禁止与完成条件", () => {
  const text = formatAssignment({
    id: "BUILD-CAT-01",
    role: "builder",
    responsibility: "实现切片",
    inputs: ["issue-envelope.json"],
    outputs: ["internal/catalog/"],
    forbidden: ["禁写 tests/ 与 docs/"],
    doneWhen: ["静态底线通过"],
  });
  assert.match(text, /# Assignment: BUILD-CAT-01/);
  assert.match(text, /## Inputs/);
  assert.match(text, /禁写 tests/);
  assert.match(text, /静态底线通过/);
});

test("静态底线失败达到上限后进入 blocked", () => {
  let state = passedPreflight();
  for (let i = 0; i < MAX_STATIC_ROUNDS; i += 1) {
    state = transition(state, { type: "static_failed" });
    assert.equal(state.status, "running");
  }
  state = transition(state, { type: "static_failed" });
  assert.equal(state.status, "blocked");
  assert.equal(state.phase, "done");
});

test("同一失败两次直连后熔断到 investigate", () => {
  const fingerprint = failureFingerprint({
    ac_id: "AC-1",
    test_file: "tests/api/catalog/publish_test.go",
    test_name: "rejects zero stock",
    expected: "422",
    actual: "200",
  });
  let state = passedStatic();
  state = transition(state, { type: "tests_failed", fingerprint });
  assert.equal(state.phase, "test");
  state = transition(state, { type: "tests_failed", fingerprint });
  assert.equal(state.phase, "investigate");
  assert.equal(state.directRound, MAX_DIRECT_ROUNDS);
});

test("不同失败也受总直连轮数上限约束", () => {
  let state = passedStatic();
  state = transition(state, { type: "tests_failed", fingerprint: "failure-a" });
  state = transition(state, { type: "tests_failed", fingerprint: "failure-b" });
  assert.equal(state.phase, "investigate");
});

test("直连修复从 test 回到 build，静态通过后重新验收", () => {
  let state = passedStatic();
  state = transition(state, { type: "tests_failed", fingerprint: "failure-a" });
  state = transition(state, { type: "direct_repair_started" });
  assert.equal(state.phase, "build");
  state = transition(state, { type: "static_passed" });
  assert.equal(state.phase, "test");
});

test("Repair Contract 后最多修复两轮，仍失败转 blocked", () => {
  let state = passedStatic();
  state = transition(state, { type: "tests_failed", fingerprint: "same" });
  state = transition(state, { type: "tests_failed", fingerprint: "same" });
  state = transition(state, { type: "investigation_started" });
  state = transition(state, { type: "repair_contract_received" });
  assert.equal(state.phase, "build");
  state = transition(state, { type: "static_passed" });
  state = transition(state, { type: "tests_failed", fingerprint: "same" });
  assert.equal(state.phase, "build");
  state = transition(state, { type: "static_passed" });
  state = transition(state, { type: "tests_failed", fingerprint: "same" });
  assert.equal(state.phase, "build");
  state = transition(state, { type: "static_passed" });
  state = transition(state, { type: "tests_failed", fingerprint: "same" });
  assert.equal(state.status, "blocked");
  assert.equal(state.repairRound, MAX_REPAIR_ROUNDS + 1);
});

test("设计冲突从 test 或 investigate 均可逃逸", () => {
  const fromTest = transition(passedStatic(), { type: "design_conflict", reason: "规格矛盾" });
  assert.equal(fromTest.status, "blocked::design");

  let fromInvestigation = passedStatic();
  fromInvestigation = transition(fromInvestigation, { type: "tests_failed", fingerprint: "same" });
  fromInvestigation = transition(fromInvestigation, { type: "tests_failed", fingerprint: "same" });
  fromInvestigation = transition(fromInvestigation, { type: "design_conflict", reason: "规格矛盾" });
  assert.equal(fromInvestigation.status, "blocked::design");
});

test("只有 publish 阶段可进入 pr_opened，终态仍可登记槽位释放", () => {
  let state = passedStatic();
  state = transition(state, { type: "tests_passed" });
  assert.equal(state.phase, "publish");
  state = transition(state, { type: "pr_opened" });
  assert.equal(state.status, "pr_opened");
  assert.equal(isTerminal(state), true);
  state = transition(state, { type: "slot_released" });
  assert.equal(state.slotReleased, true);
});

test("人工红线进入 wait_human 且不可继续迁移", () => {
  const state = transition(passedStatic(), { type: "human_redline", reason: "删测红线" });
  assert.equal(state.status, "wait_human");
  assert.equal(isTerminal(state), true);
  assert.throws(() => transition(state, { type: "static_passed" }), /终态/);
  const released = transition(state, { type: "slot_released" });
  assert.equal(released.slotReleased, true);
});

test("分支名强制 plan_key 小写，DCR 落 gitignored artifact 区", () => {
  assert.equal(deliveryBranch("CAT-L1A-02"), "feat/cat-l1a-02-delivery");
  assert.equal(dcrArtifactPath(".artifacts/CAT-01"), ".artifacts/CAT-01/investigation/dcr.md");
});

test("scriptArgs 使用显式 skillRoot，安装后不依赖资源仓路径", () => {
  assert.deepEqual(
    scriptArgs(".agents/skills/issue-delivery", "load_issue.py", ["--project-root", "."]),
    [".agents/skills/issue-delivery/scripts/load_issue.py", "--project-root", "."],
  );
});

test("非法阶段迁移会被拒绝", () => {
  assert.throws(() => transition(initialDeliveryState(), { type: "pr_opened" }), /仅允许/);
  const done = transition(initialDeliveryState(), { type: "preflight_failed", reason: "bad claim" });
  assert.throws(() => transition(done, { type: "static_passed" }), /终态/);
});
