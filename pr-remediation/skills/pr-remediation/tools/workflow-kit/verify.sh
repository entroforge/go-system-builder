#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
PACKAGE="$ROOT/skills/pr-remediation"
cd "$ROOT"

echo "== build drift check =="
python3 -B -S "$PACKAGE/tools/workflow-kit/build.py" --check \
  --output workflows/pr-remediation.dwf.ts

echo "== core unit tests =="
node --experimental-strip-types --test "$PACKAGE/tools/workflow-kit/core.test.ts"

echo "== real git integration tests (local bare remotes only) =="
node --experimental-strip-types --test "$PACKAGE/tests/real-git.test.ts"

echo "== event/result validator tests =="
python3 -B -S "$PACKAGE/scripts/test_validate_pr_remediation.py" -v

echo "== DCR tests =="
python3 -B -S "$PACKAGE/scripts/test_pr_remediation_dcr.py" -v

echo "== runtime tests =="
python3 -B -S "$PACKAGE/scripts/test_runtime.py" -v

echo "== install tests =="
python3 -B -S "$PACKAGE/scripts/test_install.py" -v

echo "== audit tests =="
python3 -B -S "$PACKAGE/scripts/test_audit_pr_remediation.py" -v

echo "== static audit =="
python3 -B -S "$PACKAGE/scripts/audit_pr_remediation.py"

echo "WF-E2 verification passed."
