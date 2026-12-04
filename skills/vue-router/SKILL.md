---
name: vue-router
description: Use when Vue Router routes, navigation guards, route state, or page transitions change
category: best-practice
version: 1.0.0
---
# Vue Router

Technical reference for Vue Router configuration and navigation guards. Route topology and access control remain authoritative in `docs_anchors` and `SPEC.md`.

## Core Rules
1. **Minimal Guard Scope**: Use global/meta guards only for shared policies (auth, title, tenant check), `beforeEnter` for route-specific admission, and component leave guards for unsaved-change protection. Keep data fetching out of global guards.
2. **Single Deterministic Guard Outcome**: Every guard returns exactly one outcome (allow, cancel, or redirect), with an explicit loop-prevention check (e.g., never redirect to `/login` when already heading to `/login`).
3. **Validate Route Params & Deep Links**: Treat `route.params` and `route.query` as untrusted strings; parse/validate with safe defaults so page refresh and deep links recover cleanly.
4. **UI Guards Are Not Security**: Route guards improve UX only; every backing API endpoint must still enforce server-side authentication and authorization.

## Common Failure Modes
- Global navigation guards triggering heavy API data fetches or mutating unrelated stores.
- Redirecting unconditionally on auth failure without excluding the login/error route, causing infinite redirect loops.
- Assuming `route.params.id` is always a valid non-empty string or integer without validation.

## Verification Checklist
- Authenticated, unauthenticated, unauthorized, refresh/deep-link, and back/forward flows all behave deterministically without redirect loops.
- Navigation controls in E2E tests reach target views via real UI interactions, not only `page.goto()` jumps.

## Primary Sources
- [Vue Router navigation guards](https://router.vuejs.org/guide/advanced/navigation-guards.html)
- [Vue Router routes and navigation](https://router.vuejs.org/guide/essentials/navigation.html)
