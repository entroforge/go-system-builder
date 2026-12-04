#!/usr/bin/env bash
set -euo pipefail

PACKAGE_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SKILLS_PARENT="$(dirname "$PACKAGE_ROOT")"
if [[ "$(basename "$SKILLS_PARENT")" == "skills" && "$(basename "$(dirname "$SKILLS_PARENT")")" != ".agents" && "$(basename "$(dirname "$SKILLS_PARENT")")" != ".zcode" ]]; then
  MODULE_ROOT="$(cd "$PACKAGE_ROOT/../.." && pwd)"
  REPO_ROOT="$(cd "$MODULE_ROOT/.." && pwd)"
else
  MODULE_ROOT="$(cd "$PACKAGE_ROOT/../../.." && pwd)"
  REPO_ROOT="$MODULE_ROOT"
fi

cd "$MODULE_ROOT"
export PYTHONDONTWRITEBYTECODE=1

TMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/wf-e1-verify.XXXXXX")"
trap 'rm -rf "$TMP_ROOT"' EXIT
WORKFLOW="$TMP_ROOT/issue-delivery.dwf.ts"

echo "[1/6] Python contract and installer tests"
if [[ -f "$REPO_ROOT/tools/test_validate_test_suite.py" ]]; then
  python3 -B "$REPO_ROOT/tools/test_validate_test_suite.py" -v
fi
python3 -B "$PACKAGE_ROOT/scripts/test_issue_delivery.py" -v
python3 -B "$PACKAGE_ROOT/scripts/test_workflow_audit.py" -v
python3 -B "$PACKAGE_ROOT/scripts/test_workflow_contract.py" -v
python3 -B "$PACKAGE_ROOT/scripts/test_install.py" -v

echo "[2/6] TypeScript core tests"
node --experimental-strip-types --test "$PACKAGE_ROOT/tools/workflow-kit/issue-delivery-core.test.ts"

echo "[3/6] build and drift check"
python3 -B "$PACKAGE_ROOT/tools/workflow-kit/build.py" --output "$WORKFLOW"
python3 -B "$PACKAGE_ROOT/tools/workflow-kit/build.py" --check --output "$WORKFLOW"

echo "[4/6] R1-R7 workflow design audit"
python3 -B "$PACKAGE_ROOT/scripts/audit_workflow_design.py" \
  --root "$PACKAGE_ROOT" \
  --workflow "$WORKFLOW" \
  --skip-build-check

echo "[5/6] temporary-target install smoke"
SMOKE_TARGET="$TMP_ROOT/target"
mkdir -p "$SMOKE_TARGET"
printf '# Target-owned instructions\n' > "$TMP_ROOT/AGENTS.expected.md"
cp "$TMP_ROOT/AGENTS.expected.md" "$SMOKE_TARGET/AGENTS.md"
python3 -B "$PACKAGE_ROOT/scripts/install.py" --target "$SMOKE_TARGET" --ignore-zcode

INSTALLED_SKILL="$SMOKE_TARGET/.agents/skills/issue-delivery"
INSTALLED_WORKFLOW="$SMOKE_TARGET/.zcode/workflows/issue-delivery.dwf.ts"
test -f "$INSTALLED_SKILL/SKILL.md"
test -f "$INSTALLED_SKILL/references/agents-md.md"
test -f "$INSTALLED_SKILL/tools/json_schema.py"
test -f "$INSTALLED_SKILL/tools/validate_test_suite.py"
test -f "$INSTALLED_WORKFLOW"
for sibling in blackbox-test-governance slice-implementation readonly-root-cause-investigation; do
  test -f "$SMOKE_TARGET/.agents/skills/$sibling/SKILL.md"
done
cmp -s "$TMP_ROOT/AGENTS.expected.md" "$SMOKE_TARGET/AGENTS.md"
[[ "$(grep -c '^/\.zcode/$' "$SMOKE_TARGET/.gitignore")" -eq 1 ]]
if find "$SMOKE_TARGET" -maxdepth 1 -name '.issue-delivery-install-*' -print | grep -q .; then
  echo "[ERROR] installer left staging files in the target" >&2
  exit 1
fi

echo "[6/6] installed workflow build check and audit"
python3 -B "$INSTALLED_SKILL/tools/workflow-kit/build.py" --check --output "$INSTALLED_WORKFLOW"
python3 -B "$INSTALLED_SKILL/scripts/audit_workflow_design.py" \
  --root "$INSTALLED_SKILL" \
  --workflow "$INSTALLED_WORKFLOW" \
  --skip-build-check

echo "WF-E1 VERIFY PASSED"
