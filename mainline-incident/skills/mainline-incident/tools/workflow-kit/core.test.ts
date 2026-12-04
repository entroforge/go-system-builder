import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import {
  buildRevertPlan,
  classifyDdl,
  classifyReproduction,
  deriveIncidentId,
  mergeBisectEvidence,
} from "./core.ts";

describe("WF-E4 core", () => {
  it("derives deterministic incident ids", () => {
    const a = deriveIncidentId("acme/app", "sha2", "TestAuth/500");
    const b = deriveIncidentId("acme/app", "sha2", "TestAuth/500");
    assert.equal(a, b);
    assert.match(a, /^e4-[0-9a-f]{8}-[0-9a-f]{8}$/);
  });

  it("classifies stable vs flaky reproduction", () => {
    const stable = classifyReproduction([
      { signature: "sig", passed: false, environmentHealthy: true, knownFlake: false },
      { signature: "sig", passed: false, environmentHealthy: true, knownFlake: false },
    ]);
    assert.equal(stable.classification, "stable_failure");
  });

  it("blocks irreversible DDL revert plans", () => {
    const ddl = classifyDdl([{ path: "migrations/002_drop.sql", content: "DROP TABLE users;" }]);
    assert.equal(ddl.classification, "irreversible");
    const plan = buildRevertPlan("e4-1", "sha1", "sha2", ddl);
    assert.equal(plan.allowed, false);
  });

  it("evaluates cases.json fixtures", () => {
    const casesPath = resolve(import.meta.dirname, "../../tests/fixtures/cases.json");
    const data = JSON.parse(readFileSync(casesPath, "utf8")) as {
      cases: Array<{
        name: string;
        lastGreenSha: string;
        failedMainSha: string;
        orderedShas: string[];
        observations: Array<{ sha: string; result: "pass" | "fail" | "flaky" }>;
        expectedCulpritSha: string | null;
        expectedConfidence: "confirmed" | "inconclusive";
      }>;
    };
    for (const c of data.cases) {
      const res = mergeBisectEvidence(c.orderedShas, c.observations, c.lastGreenSha, c.failedMainSha);
      assert.equal(res.culpritSha, c.expectedCulpritSha, c.name);
      assert.equal(res.confidence, c.expectedConfidence, c.name);
    }
  });
});
