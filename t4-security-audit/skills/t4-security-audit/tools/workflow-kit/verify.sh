#!/usr/bin/env bash
set -euo pipefail

PACKAGE_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
RESOURCE_ROOT="$(cd "$PACKAGE_ROOT/../.." && pwd)"
cd "$RESOURCE_ROOT"
export PYTHONDONTWRITEBYTECODE=1

SMOKE_REPO="$(mktemp -d /tmp/wf-e3-smoke-repo.XXXXXX)"
CHECK_FILE="$(mktemp /tmp/wf-e3-typecheck.XXXXXX.ts)"
cleanup() {
  rm -rf "$SMOKE_REPO"
  rm -f "$CHECK_FILE"
}
trap cleanup EXIT

echo "[1/8] build --check"
python3 -B "$PACKAGE_ROOT/tools/workflow-kit/build.py" --check \
  --output "$RESOURCE_ROOT/workflows/t4-security-audit.dwf.ts"

echo "[2/8] TypeScript core tests"
node --experimental-strip-types --test "$PACKAGE_ROOT"/tools/workflow-kit/*.test.ts

echo "[3/8] zero-dependency report validator tests"
python3 -B "$PACKAGE_ROOT/scripts/test_validate_t4_audit_report.py" -v

echo "[4/8] orchestration, negative-path and adapter contract tests"
python3 -B "$PACKAGE_ROOT/scripts/test_t4_audit.py" -v

echo "[5/8] installer tests"
python3 -B "$PACKAGE_ROOT/scripts/test_install.py" -v

echo "[6/8] static package audit"
python3 -B "$PACKAGE_ROOT/scripts/audit_workflow_design.py" \
  --workflow "$RESOURCE_ROOT/workflows/t4-security-audit.dwf.ts"

echo "[7/8] report CLI smoke in an isolated repository"
for rel in \
  internal/agentauth/working.go \
  internal/agentauth/activation.go \
  internal/agentauth/blocked_test.go \
  internal/migration/templates.go \
  internal/migration/templates_test.go; do
  mkdir -p "$SMOKE_REPO/$(dirname "$rel")"
  printf 'package sample\n' > "$SMOKE_REPO/$rel"
done
python3 -B "$PACKAGE_ROOT/scripts/validate_t4_audit_report.py" \
  "$PACKAGE_ROOT/tests/workflows/t4-security-audit/fixtures/report-pass.json" \
  --event "$PACKAGE_ROOT/tests/workflows/t4-security-audit/fixtures/event-pass.json" \
  --repo-root "$SMOKE_REPO"
python3 -B "$PACKAGE_ROOT/scripts/validate_t4_audit_report.py" \
  "$PACKAGE_ROOT/tests/workflows/t4-security-audit/fixtures/report-missing-evidence.json" \
  --event "$PACKAGE_ROOT/tests/workflows/t4-security-audit/fixtures/event-reject.json" \
  --repo-root "$SMOKE_REPO"

echo "[8/8] strict typecheck with the real WF-E3 facade"
python3 -B - "$CHECK_FILE" "$RESOURCE_ROOT" "$PACKAGE_ROOT" <<'PY'
from pathlib import Path
import sys

check_file = Path(sys.argv[1])
resource_root = Path(sys.argv[2])
package_root = Path(sys.argv[3])
workflow = (resource_root / "workflows" / "t4-security-audit.dwf.ts").read_text(encoding="utf-8")
body = workflow[workflow.find("*/") + 2 :]
facade = (package_root / "tools" / "workflow-kit" / "facade.d.ts").read_text(encoding="utf-8")
check_file.write_text(
    facade + "\nasync function workflow() {\n" + body + "\n}\nvoid workflow;\n",
    encoding="utf-8",
)
PY
npx -y -p typescript tsc --noEmit --strict --target ES2022 --module ESNext \
  --lib ES2022 --skipLibCheck "$CHECK_FILE"

echo "WF-E3 VERIFY PASSED"
