---
name: security-review
description: Use when authentication, authorization, payment/money flows, trust boundaries, secrets, or sensitive data handling change (aligned with WF-E3 t4-security-audit)
category: best-practice
version: 2.0.0
---
# Security Review

Security audit guidance for both Builder self-checks and read-only WF-E3 (`t4-security-audit`) reviews. Threat boundaries and permission matrices are authoritative in `docs_anchors` and `docs/01-foundation/shared-contracts/`. When acting as an auditor, remain strictly read-only and cite exact `file:line` evidence for every finding.

## Core Audit & Implementation Rules
1. **Route & Middleware Coverage (`security_auth`)**: Verify every new or modified route explicitly mounts authentication and authorization middleware; ensure no unintended public endpoint or middleware ordering gap exposes handlers before identity is established.
2. **Object-Level & Tenant Isolation (IDOR Prevention)**: Enforce server-side tenant and resource ownership predicates on every read and write. Never rely on UI hiding, client-supplied user/tenant IDs, or role names alone.
3. **Money & High-Risk State Invariants (`payment_money`)**:
   - Represent amounts and rates as exact integers (minor units/cents) or fixed-point decimals — never IEEE-754 floats.
   - Require idempotency keys and row-level/optimistic locks on charge, refund, and balance transitions.
   - Keep ledger entries and business state transitions inside the same atomic DB transaction.
4. **Secrets & Sensitive Data Redaction**: Zero hardcoded credentials, signing keys, or tokens. Redact passwords, JWTs, API keys, and PII from logs, traces, and HTTP error responses.
5. **Fail-Closed & Input Boundaries**: Validate untrusted input at the HTTP/RPC boundary before side effects; default to deny on missing policy, invalid tokens, or unknown roles.

## Common Failure Modes
- Checking authorization after fetching or mutating a resource, or omitting `tenant_id` in `WHERE` clauses.
- Returning `200` or leaking stack traces/SQL errors on unauthorized or malformed requests.
- Missing negative black-box tests proving `401`/`403` rejection for unauthenticated and cross-tenant callers.
- Using `float64` for currency or executing payment side effects outside the DB transaction boundary without idempotency.

## Verification Checklist
- Every mutating and sensitive read endpoint has explicit auth middleware + object/tenant ownership checks.
- Real HTTP+DB black-box tests verify both allowed and rejected (`401`/`403`) paths, including cross-tenant access attempts.
- Logs and error envelopes contain zero leaked secrets, tokens, or raw internal errors.
- For WF-E3 audits: every `PASS`/`REJECT` item cites exact `file:line` evidence without modifying any repository file.
