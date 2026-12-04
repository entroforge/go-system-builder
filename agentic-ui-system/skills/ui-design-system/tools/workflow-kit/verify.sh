#!/usr/bin/env bash
set -euo pipefail

MODULE_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
SKILL_ROOT="$MODULE_ROOT/skills/ui-design-system"
cd "$MODULE_ROOT"

echo "== UI gate and tool tests =="
python3 -S -B "$SKILL_ROOT/scripts/test_ui_gates.py" -v

echo "== installer tests =="
python3 -S -B "$SKILL_ROOT/scripts/test_install.py" -v

echo "== workflow build drift check =="
python3 -S -B "$SKILL_ROOT/tools/workflow-kit/build.py" --check

echo "== workflow design audit (R1-R7) =="
python3 -S -B "$SKILL_ROOT/scripts/audit_workflow_design.py"

echo "== workflow core tests =="
node --experimental-strip-types --test "$SKILL_ROOT/tools/workflow-kit/core.test.ts"

echo "UI design system verification passed."
