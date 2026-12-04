---
name: gin
description: Use when Gin routes, handlers, middleware, request binding, recovery, or HTTP service behavior change
category: best-practice
version: 1.0.0
---
# Gin

Technical reference for Gin HTTP services. Locked route semantics and error codes remain authoritative in `docs_anchors` and `shared-contracts/`.

## Core Rules
1. **Thin Handlers**: Map each route to explicit middleware order, request binding/validation, and an application service call. Keep domain logic, DB transactions, and policy decisions out of handlers.
2. **Explicit Binding & Single Write**: Use `ShouldBind*` (never `Bind*`, which implicitly writes `400` and risks double writes). On binding/validation failure, write the shared error envelope once and `return` immediately.
3. **Propagate Request Context**: Pass `c.Request.Context()` to all downstream services, DB queries, and outbound HTTP calls so client disconnects and timeouts cancel work cleanly.
4. **Deliberate Middleware Order**: Register recovery, correlation/logging, authentication, and authorization in deterministic order before business handlers; never let panic recovery leak internal stack traces to clients.

## Common Failure Modes
- Using `c.BindJSON` and continuing execution after error, causing double-write responses.
- Registering a route group before auth/tenant middleware is attached.
- Passing `context.Background()` instead of `c.Request.Context()` into DB or RPC calls.
- Embedding GORM transactions or business invariants directly in HTTP handlers.

## Verification Checklist
- Route/middleware order ensures auth and correlation run before business handlers.
- Binding failures return the shared error envelope once without double writes.
- Panic recovery and auth denial (`401`/`403`) are verified via HTTP black-box tests.

## Primary Sources
- [Gin binding and validation](https://gin-gonic.com/en/docs/examples/binding-and-validation/)
- [Gin middleware](https://gin-gonic.com/en/docs/examples/using-middleware/)
