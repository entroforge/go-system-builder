---
name: casbin-authorization
description: Use when Casbin models, policies, enforcement points, roles, or authorization decisions change
category: best-practice
version: 1.0.0
---
# Casbin Authorization

Technical reference for Casbin RBAC/ABAC enforcement. Permission matrices remain authoritative in `docs_anchors` and `docs/01-foundation/shared-contracts/`.

## Core Rules
1. **Default Deny & Server-Side Enforcement**: Place `Enforce(sub, dom, obj, act)` after verified authentication and before any resource read, mutation, or side effect. Never rely on UI control hiding.
2. **Explicit Multi-Tenant Domains**: Always include explicit tenant/domain (`dom`) in the request tuple for multi-tenant resources; never encode ownership inside a flat role name.
3. **Combine Policy with Ownership Checks**: Casbin grants action capability (`can edit order`), while domain queries still enforce object-level ownership/tenant predicates to prevent IDOR.
4. **Deterministic Matchers & Safe Policy Reload**: Keep matcher expressions simple and auditable; ensure policy mutations persist atomically, refresh caches/enforcers cleanly across instances, and emit audit logs.

## Common Failure Modes
- Enforcing Casbin on UI navigation while leaving the backing API endpoint unprotected.
- Omitting tenant/domain in the enforcement tuple, allowing cross-tenant role bleed.
- Using role checks as a substitute for object-level ownership validation.
- Updating policy rows in DB without triggering enforcer reload or invalidation.

## Verification Checklist
- Protected endpoints enforce authn → Casbin authz → object/tenant ownership in order.
- Real HTTP+DB black-box tests verify allow, deny (`403`), and cross-tenant rejection.

## Primary Sources
- [Casbin documentation](https://casbin.org/docs/overview)
