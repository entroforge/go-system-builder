# Vibe Coding Documentation System

Reusable documentation scaffolding for AI/Agent-assisted software delivery.

## Entry Points

1. `AGENTS-template.md`: project-local `AGENTS.md` source — Layer 1 entry (Main-session Driver). Step 0 checks Project Design Foundation before the first `UI impact=changed` REQ.
2. `loop-template.md`: project-local `.claude/loop.md` source — Layer 2 Wake-up Prompt.
3. `settings.json`: Hook registration — Layer 3 guardrail enforcement.
4. `docs/control/agent-protocol.md`: authoritative Main Spine (S0-S11 stage contracts).
5. `docs/README.md`: setup and usage order.
6. `docs/project-map-template.md`: template for project facts, stage, PM todo, and gates.
7. `docs/requirements/REQ-template.md`: requirement template.
8. `docs/rules/design-foundation.md` and `skills/design-foundation/SKILL.md`: F0–F6 before locking UI-changing REQs.
9. `docs/guides/getting-started.md`: main-session onboarding.

## Documentation and Installation

Start with the [documentation index](docs/README.md) and [document map](docs/DOCUMENT-MAP.md).
The [framework index](blueprint/README.md) separates L1 principles, L2 lifecycle,
L3 dynamic workflows, and L4 ZCode-native mechanisms.
Root `blueprint/` documents the template itself; it is separate from target-project
`docs/` and is excluded from release packages.

Follow the [installation guide](docs/guides/install.md) to install a release into a new empty project.
Existing projects retain their matching release; this layout does not support overlay upgrades.

## Repository Boundary

This repository stores reusable templates, rules, and reference material only.

See [packaging/README.md](packaging/README.md) for source and release boundaries,
[docs/guides/install.md](docs/guides/install.md) for installation, and
[docs/workspace-integration.md](docs/workspace-integration.md) for Main/Worker behavior.

Project-instance files such as `AGENTS.md`, `docs/project-map.md`, `docs/requirements/REQ-*.md`, requirement indexes, and reports are local to each target project and must not be committed back to this template repository.

## Core Gates

- No bound REQ, no requirement work (the machine-enforced gate; the PM todo block was removed from the REQ template).
- No stage check, no next stage.
- No locked requirement, no design lock, contract lock, task split, Builder dispatch, or feature branch.
- No UI Design Package Gate, no FE/BE/SYNC contract lock for UI-impacting requirements.
- No `loop-harness req bind` on a human-locked REQ, no Engineering Loop and no contract lock, formal task split, Agent Team, Builder dispatch, or implementation branch.
- Engineering Loop binding and Claude `/loop` are independent lifetimes. `/loop` only delivers the Layer 2 Wake-up Prompt; `req bind` supplies engineering authorization, so no separate `/goal` is required.
- No locked contract, no Builder execution.
- Native subagents work from an explicit professional responsibility and its original inputs; no generic read-back or activation handshake is required.
- Implementation requires the accepted document-verification baseline; explicit domain approvals and frozen legacy recovery retain their own conditions.
- No Delivery Verifier, QA, and E2E Browser evidence, no loop completion.
- No clean full-depth Delivery + QA + E2E review round, no release audit.
- An accepted S7 Finding enters S8 investigation directly; an InvestigationCase and an approved repair Contract establish the subsequent S9 repair responsibility.
- No human release approval, no squash merge to `master/main`.
