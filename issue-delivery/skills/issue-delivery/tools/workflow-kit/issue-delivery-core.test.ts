import assert from "node:assert/strict";
import test from "node:test";

import {
  MAX_BLACKBOX_ROUNDS,
  MAX_CLARIFY_TURNS,
  MAX_POST_INVESTIGATOR_SAME_ROOT,
  MAX_STATIC_ROUNDS,
  STALL_NO_PROGRESS_ROUNDS,
  STALL_SAME_FINGERPRINT,
  deliveryBranch,
  dcrArtifactPath,
  failureFingerprint,
  formatAssignment,
  initialDeliveryState,
  isTerminal,
  renderTrajectoryLedger,
  scriptArgs,
  stripFrontmatter,
  tailLines,
  transition,
  type DeliveryState,
} from "./issue-delivery-core.ts";

function passedPreflight(): DeliveryState {
  return transition(initialDeliveryState(), { type: "preflight_passed" });
}

function passedStatic(): DeliveryState {
  return transition(passedPreflight(), { type: "static_passed" });
}

test("核心预算常量对齐 8 轮零文件交接架构", () => {
  assert.equal(MAX_STATIC_ROUNDS, 2);
  assert.equal(MAX_BLACKBOX_ROUNDS, 8);
  assert.equal(STALL_SAME_FINGERPRINT, 2);
  assert.equal(STALL_NO_PROGRESS_ROUNDS, 3);
  assert.equal(MAX_POST_INVESTIGATOR_SAME_ROOT, 2);
  assert.equal(MAX_CLARIFY_TURNS, 2);
});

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

test("静态底线失败独立计次，不消耗 8 轮黑盒预算", () => {
  let state = passedPreflight();
  for (let i = 0; i < MAX_STATIC_ROUNDS; i += 1) {
    state = transition(state, { type: "static_failed" });
    assert.equal(state.status, "running");
    assert.equal(state.blackboxRound, 0);
  }
  state = transition(state, { type: "static_failed" });
  assert.equal(state.status, "blocked");
  assert.equal(state.phase, "done");
});

test("同一失败指纹连续 2 轮触发 investigate", () => {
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
  assert.equal(state.sameFailureCount, STALL_SAME_FINGERPRINT);
});

test("连续 3 轮无收敛进展触发 investigate", () => {
  let state = passedStatic();
  state = transition(state, { type: "tests_failed", fingerprint: "f1", madeProgress: false });
  assert.equal(state.phase, "test");
  state = transition(state, { type: "tests_failed", fingerprint: "f2", madeProgress: false });
  assert.equal(state.phase, "test");
  state = transition(state, { type: "tests_failed", fingerprint: "f3", madeProgress: false });
  assert.equal(state.phase, "investigate");
  assert.equal(state.noProgressRounds, STALL_NO_PROGRESS_ROUNDS);
});

test("A→B→A 震荡立即触发 investigate", () => {
  let state = passedStatic();
  state = transition(state, { type: "tests_failed", fingerprint: "err-A", madeProgress: true });
  assert.equal(state.phase, "test");
  state = transition(state, { type: "tests_failed", fingerprint: "err-B", madeProgress: true });
  assert.equal(state.phase, "test");
  state = transition(state, { type: "tests_failed", fingerprint: "err-A", madeProgress: false });
  assert.equal(state.phase, "investigate");
});

test("有持续进展的不同失败可运行到第 8 轮上限后转 blocked", () => {
  let state = passedStatic();
  for (let i = 1; i < MAX_BLACKBOX_ROUNDS; i += 1) {
    state = transition(state, {
      type: "tests_failed",
      fingerprint: `unique-err-${i}`,
      madeProgress: true,
    });
    assert.equal(state.phase, "test");
    assert.equal(state.status, "running");
    state = transition(state, { type: "direct_repair_started" });
    state = transition(state, { type: "static_passed" });
  }
  state = transition(state, {
    type: "tests_failed",
    fingerprint: `unique-err-${MAX_BLACKBOX_ROUNDS}`,
    madeProgress: true,
  });
  assert.equal(state.status, "blocked");
  assert.equal(state.phase, "done");
  assert.equal(state.blackboxRound, MAX_BLACKBOX_ROUNDS);
});

test("Investigator 裁决 code_defect 后同根因连挂 2 轮转 blocked", () => {
  let state = passedStatic();
  state = transition(state, { type: "tests_failed", fingerprint: "same" });
  state = transition(state, { type: "tests_failed", fingerprint: "same" });
  assert.equal(state.phase, "investigate");
  state = transition(state, { type: "investigation_started" });
  state = transition(state, {
    type: "investigation_verdict",
    verdict: "code_defect",
    rootCauseKey: "catalog.stock_guard",
  });
  assert.equal(state.phase, "build");
  assert.equal(state.authorizedTestFix, false);

  state = transition(state, { type: "static_passed" });
  state = transition(state, { type: "tests_failed", fingerprint: "same", madeProgress: false });
  assert.equal(state.status, "running");
  state = transition(state, { type: "direct_repair_started" });
  state = transition(state, { type: "static_passed" });
  state = transition(state, { type: "tests_failed", fingerprint: "same", madeProgress: false });
  assert.equal(state.status, "blocked");
  assert.equal(state.postInvestigatorSameRootCount, MAX_POST_INVESTIGATOR_SAME_ROOT);
});

test("Investigator 裁决 test_defect 授权 Tester 回到 test 阶段修正断言", () => {
  let state = passedStatic();
  state = transition(state, { type: "tests_failed", fingerprint: "wrong-assert" });
  state = transition(state, { type: "tests_failed", fingerprint: "wrong-assert" });
  state = transition(state, { type: "investigation_started" });
  state = transition(state, {
    type: "investigation_verdict",
    verdict: "test_defect",
    rootCauseKey: "test.outdated_status_code",
  });
  assert.equal(state.phase, "test");
  assert.equal(state.authorizedTestFix, true);
  state = transition(state, { type: "tests_passed" });
  assert.equal(state.phase, "publish");
  assert.equal(state.authorizedTestFix, false);
});

test("Investigator 裁决 design_conflict 与 environment_blocker 分别进入对应终态", () => {
  let s1 = passedStatic();
  s1 = transition(s1, { type: "tests_failed", fingerprint: "same" });
  s1 = transition(s1, { type: "tests_failed", fingerprint: "same" });
  s1 = transition(s1, { type: "investigation_started" });
  s1 = transition(s1, {
    type: "investigation_verdict",
    verdict: "design_conflict",
    rootCauseKey: "spec.conflict",
    reason: "锚点冲突",
  });
  assert.equal(s1.status, "blocked::design");

  let s2 = passedStatic();
  s2 = transition(s2, { type: "tests_failed", fingerprint: "same" });
  s2 = transition(s2, { type: "tests_failed", fingerprint: "same" });
  s2 = transition(s2, { type: "investigation_started" });
  s2 = transition(s2, {
    type: "investigation_verdict",
    verdict: "environment_blocker",
    rootCauseKey: "env.db_down",
    reason: "DB 不可达",
  });
  assert.equal(s2.status, "blocked");
});

test("tailLines 与 renderTrajectoryLedger 正确格式化日志尾部和轨迹表", () => {
  const raw = Array.from({ length: 80 }, (_, idx) => `line-${idx + 1}`).join("\n");
  const tailed = tailLines(raw, 50);
  assert.equal(tailed.split("\n").length, 50);
  assert.match(tailed, /^line-31/);
  assert.match(tailed, /line-80$/);

  const table = renderTrajectoryLedger([
    { round: 1, phase: "Phase 2", fingerprint: "fp-1", summary: "AC-1 failed | status 500" },
  ]);
  assert.match(table, /\| 轮次 \| 阶段 \| 指纹 \/ 裁决 \| 摘要 \|/);
  assert.match(table, /status 500/);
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
