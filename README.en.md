# Go System Builder

A multi-workflow software design and delivery framework for human-agent collaboration, structured around strict decoupling between the **Design Layer** and the **Execution Layer**:

- **Design Layer (S0–S5)**: Specialized domain workflows produce authoritative specs under `docs/`, register outputs on the root `ASSETS.md` board, and publish platform-agnostic Issues via a Terraform-style Plan/Apply pipeline.
- **Execution Layer (S6–S11)**: Driven by platform-agnostic **Issue + PR/MR + CI/CD** with four short-lived event-driven ZCode workflows (WF-E1 to WF-E4) and two native CI pipelines, combining ephemeral slot isolation, two-tier black-box testing, 2-round read-only root-cause circuit breaking, and mandatory Skill mounting.

## Architecture Blueprints (L1–L4)

Start from [blueprint/README.md](blueprint/README.md):
- [L1 Design Principles](blueprint/l1-principles/L1-design-principles.md)
- [L2 Macro Architecture](blueprint/l2-workflows/README.md) ([Design Layer](blueprint/l2-workflows/L2-design-layer.md) / [Execution Layer](blueprint/l2-workflows/L2-execution-layer.md))
- [L3 Concrete Workflows](blueprint/l3-workflows/README.md)
- [L4 Cross-Cutting Mechanisms & Platform Primitives](blueprint/l4-mechanisms/README.md)

## Design Layer Specialized Suites (`agentic-*/`)

| Suite | Layer | Scope | Entry |
| --- | --- | --- | --- |
| **UI Design System** | Design (S1/S2) | Visual language, 4D W3C DTCG Tokens, Vue 3 component library (`bootstrap` / `iterate`) | [agentic-ui-system](agentic-ui-system/README.md) |
| **Admin Subsystem Spec** | Design (S2/S3) | Full-subsystem design (OOUX/ORCA, Event Modeling, Floorplans, 6-state prototype, 16-item audit, JTBD blind test) | [agentic-admin-spec](agentic-admin-spec/README.md) |
| **Delivery Planner** | Design (S4/S5) | Terraform-style Plan/Apply, C1–C8 audit, Steel Thread/SPIDR slicing, deterministic T1–T4 derivation, zero-token idempotent publishing | [agentic-delivery-planner](agentic-delivery-planner/README.md) |

## Execution Layer Standalone Workflow Modules (`<name>/skills/<name>/` + `<name>/workflows/<name>.dwf.ts`)

| Workflow | Layer | Scope | Skill Package | Generated Workflow |
| --- | --- | --- | --- | --- |
| **WF-E1 Issue Delivery** | Execution (S6–S9) | Ephemeral slot hot environment, Builder ↔ Tester direct dialogue, 2-round Investigator circuit breaker, single PR delivery | [issue-delivery/skills/issue-delivery](issue-delivery/skills/issue-delivery/README.md) | [issue-delivery/workflows/issue-delivery.dwf.ts](issue-delivery/workflows/issue-delivery.dwf.ts) |
| **WF-E2 PR Remediation** | Execution (S8–S9) | PR/MR failure triage, DCR recording, 2-round read-only root-cause circuit breaker, idempotent push, slot release | [pr-remediation/skills/pr-remediation](pr-remediation/skills/pr-remediation/README.md) | [pr-remediation/workflows/pr-remediation.dwf.ts](pr-remediation/workflows/pr-remediation.dwf.ts) |
| **WF-E3 T4 Security Audit** | Execution (S10) | Read-only snapshot audit for T4 changes, prompt-injection defense, Pass/Reject routing, WF-E2 handoff | [t4-security-audit/skills/t4-security-audit](t4-security-audit/skills/t4-security-audit/SKILL.md) | [t4-security-audit/workflows/t4-security-audit.dwf.ts](t4-security-audit/workflows/t4-security-audit.dwf.ts) |
| **WF-E4 Mainline Incident** | Execution (S11) | CI-2 persistent failure reproduction, flake-aware culprit localization, irreversible DDL human gate, Revert-First, defect closure | [mainline-incident/skills/mainline-incident](mainline-incident/skills/mainline-incident/README.md) | [mainline-incident/workflows/mainline-incident.dwf.ts](mainline-incident/workflows/mainline-incident.dwf.ts) |

## Repository Layout

- `blueprint/`: Current L1–L4 architecture blueprints and governance rules.
- `agentic-ui-system/`, `agentic-admin-spec/`, `agentic-delivery-planner/`: Standalone Design Layer workflow suites.
- `issue-delivery/`, `pr-remediation/`, `t4-security-audit/`, `mainline-incident/`: Standalone Execution Layer workflow modules, each containing `skills/<name>/` and `workflows/<name>.dwf.ts`.
- `skills/`: Mandatory execution governance skills (`slice-implementation`, `blackbox-test-governance`, `readonly-root-cause-investigation`) and general engineering reference skills.
- `tools/`: Shared deterministic tooling (`asset_board.py`, `json_schema.py`, `validate_test_suite.py`, `workflow-kit/`).
