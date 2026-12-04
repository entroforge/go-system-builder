---
name: pinia
description: Use when Pinia stores, shared client state, state actions, or persistence behavior change
category: best-practice
version: 1.0.0
---
# Pinia

Technical reference for Vue 3 Pinia stores. Server API contracts remain authoritative over server-side truth.

## Core Rules
1. **Separate State Lifecycles**: Keep server-fetched cache, cross-view client UI state, transient form state, and durable user preferences clearly separated — never turn a store into a stale permanent mirror of server truth.
2. **Explicit Actions & Reactive Consumption**: Mutate shared state through named store actions; always destructure reactive state/getters with `storeToRefs(store)` so reactivity is preserved.
3. **Mandatory Reset & Tenant/Session Invalidation**: Explicitly reset store state on logout, auth expiry, or tenant switch so data never leaks across user sessions.
4. **Clean Persistence Boundaries**: Never persist secrets, tokens, router instances, or request-scoped objects into client storage plugins.

## Common Failure Modes
- Destructuring `const { items } = useCatalogStore()` without `storeToRefs`, silently breaking UI reactivity.
- Failing to clear cached store data on logout or tenant switch, leaking previous user state.
- Duplicating server state in Pinia without invalidation after mutations, causing stale views after writes.

## Verification Checklist
- Store consumers preserve reactivity (`storeToRefs` or direct property access).
- Logout and tenant-switch flows reset all user/tenant-scoped stores cleanly.

## Primary Sources
- [Pinia core concepts](https://pinia.vuejs.org/core-concepts/)
