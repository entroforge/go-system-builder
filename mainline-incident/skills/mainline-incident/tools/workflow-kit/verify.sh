#!/usr/bin/env bash
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1

SKILL_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
MODULE_ROOT="$(cd "$SKILL_ROOT/../.." && pwd)"
cd "$SKILL_ROOT"

printf '\n== build / drift check ==\n'
python3 -B tools/workflow-kit/build.py \
  --check \
  --output "$MODULE_ROOT/workflows/mainline-incident.dwf.ts"

printf '\n== core unit tests (includes cases.json fixture) ==\n'
node --experimental-strip-types --test tools/workflow-kit/*.test.ts

printf '\n== validator / audit / report writer tests ==\n'
python3 -B scripts/test_validate_mainline_incident.py -v
python3 -B scripts/test_audit_mainline_incident.py -v
python3 -B scripts/test_write_mainline_incident_report.py -v

printf '\n== workflow tests (fake adapter, concurrency, real temp git) ==\n'
python3 -B -m unittest discover -s tests -v

printf '\n== install / static design audit ==\n'
python3 -B scripts/test_install.py -v
python3 -B scripts/test_audit_workflow_design.py -v
python3 -B scripts/audit_workflow_design.py --module-root "$MODULE_ROOT"
python3 -S scripts/validate_mainline_incident.py --help >/dev/null

printf '\n== static P0 regression guards ==\n'
rg -q 'culpritFinder\.ask<CulpritReport>' tools/workflow-kit/body.ts
rg -q 'responder\.ask<string>' tools/workflow-kit/body.ts
rg -q 'baseSha' tools/workflow-kit/core.ts
rg -q 'skillRoot' tools/workflow-kit/body.ts
rg -q 'projectRoot' tools/workflow-kit/body.ts
if rg -q "plan\['culprit_sha'\]" scripts/mainline_incident_adapter.py; then
  echo 'P0 regression: adapter still reads plan[culprit_sha]' >&2
  exit 1
fi
if rg -q 'checkout.*plan\["culpritSha"\]' scripts/mainline_incident_adapter.py; then
  echo 'P0 regression: revert branch still starts from culpritSha' >&2
  exit 1
fi
if rg -q '\.zcode/agents' tools/workflow-kit/body.ts; then
  echo 'Packaging regression: body still references hidden .zcode/agents' >&2
  exit 1
fi

printf '\nWF-E4 VERIFY PASSED\n'
