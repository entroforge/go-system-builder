PYTHON ?= python3
NODE ?= node

.PHONY: verify ci-verify issue-delivery-verify agentic-issue-delivery-verify pr-remediation-verify t4-security-audit-verify mainline-incident-verify delivery-planner-verify execution-scripts-verify execution-ts-verify ui-system-verify verify-ui-system

# WF-E1 visible Skill package and generated workflow verification.
issue-delivery-verify:
	bash issue-delivery/skills/issue-delivery/tools/workflow-kit/verify.sh

# Backward-compatible target name.
agentic-issue-delivery-verify: issue-delivery-verify

# WF-E2 visible Skill package and generated workflow verification.
pr-remediation-verify:
	bash pr-remediation/skills/pr-remediation/tools/workflow-kit/verify.sh

# WF-E3 visible Skill package and generated workflow verification.
t4-security-audit-verify:
	bash t4-security-audit/skills/t4-security-audit/tools/workflow-kit/verify.sh

# WF-E4 visible Skill package and generated workflow verification.
mainline-incident-verify:
	bash mainline-incident/skills/mainline-incident/tools/workflow-kit/verify.sh

# UI design system visible Skill package, installer, workflow and R1-R7 audit.
ui-system-verify:
	bash agentic-ui-system/skills/ui-design-system/tools/workflow-kit/verify.sh

# Backward-compatible target name used during initial UI package rollout.
verify-ui-system: ui-system-verify

# Delivery planner deterministic gates.
delivery-planner-verify:
	$(PYTHON) agentic-delivery-planner/scripts/test_delivery_gates.py -v

# WF-E2 / WF-E3 / WF-E4 Python deterministic checks.
execution-scripts-verify:
	$(PYTHON) -B pr-remediation/skills/pr-remediation/tools/workflow-kit/build.py --check --output workflows/pr-remediation.dwf.ts
	$(PYTHON) -B pr-remediation/skills/pr-remediation/scripts/test_validate_pr_remediation.py -v
	$(PYTHON) -B pr-remediation/skills/pr-remediation/scripts/test_pr_remediation_dcr.py -v
	$(PYTHON) -B pr-remediation/skills/pr-remediation/scripts/test_runtime.py -v
	$(PYTHON) -B pr-remediation/skills/pr-remediation/scripts/test_install.py -v
	$(PYTHON) -B pr-remediation/skills/pr-remediation/scripts/test_audit_pr_remediation.py -v
	$(PYTHON) -B pr-remediation/skills/pr-remediation/scripts/audit_pr_remediation.py
	$(PYTHON) -B t4-security-audit/skills/t4-security-audit/tools/workflow-kit/build.py --check --output workflows/t4-security-audit.dwf.ts
	$(PYTHON) -B t4-security-audit/skills/t4-security-audit/scripts/test_validate_t4_audit_report.py -v
	$(PYTHON) -B t4-security-audit/skills/t4-security-audit/scripts/test_t4_audit.py -v
	$(PYTHON) -B t4-security-audit/skills/t4-security-audit/scripts/test_install.py -v
	$(PYTHON) -B t4-security-audit/skills/t4-security-audit/scripts/audit_workflow_design.py --workflow t4-security-audit/workflows/t4-security-audit.dwf.ts
	$(PYTHON) -B mainline-incident/skills/mainline-incident/tools/workflow-kit/build.py --check --output mainline-incident/workflows/mainline-incident.dwf.ts
	$(PYTHON) -B mainline-incident/skills/mainline-incident/scripts/test_validate_mainline_incident.py -v
	$(PYTHON) -B mainline-incident/skills/mainline-incident/scripts/test_audit_mainline_incident.py -v
	$(PYTHON) -B mainline-incident/skills/mainline-incident/scripts/test_write_mainline_incident_report.py -v
	$(PYTHON) -B mainline-incident/skills/mainline-incident/scripts/test_install.py -v
	$(PYTHON) -B mainline-incident/skills/mainline-incident/scripts/test_audit_workflow_design.py -v
	$(PYTHON) -B mainline-incident/skills/mainline-incident/scripts/audit_workflow_design.py --module-root mainline-incident
	$(PYTHON) -B -m unittest discover -s mainline-incident/skills/mainline-incident/tests -v

# WF-E2 / WF-E3 / WF-E4 TypeScript unit tests (requires Node >= 22.6).
execution-ts-verify:
	$(NODE) --experimental-strip-types --test pr-remediation/skills/pr-remediation/tools/workflow-kit/core.test.ts pr-remediation/skills/pr-remediation/tests/real-git.test.ts
	$(NODE) --experimental-strip-types --test t4-security-audit/skills/t4-security-audit/tools/workflow-kit/*.test.ts
	$(NODE) --experimental-strip-types --test mainline-incident/skills/mainline-incident/tools/workflow-kit/*.test.ts

# Default PR/main verification.
ci-verify: issue-delivery-verify ui-system-verify delivery-planner-verify execution-scripts-verify

verify: ci-verify
