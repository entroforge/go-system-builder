---
name: typescript-type-safety
description: Use when TypeScript types, compiler configuration, type boundaries, or type-check failures change
category: best-practice
version: 1.0.0
---
# TypeScript Type Safety

Technical reference for TypeScript source and type boundaries. Externally visible API and component contracts remain authoritative in `docs_anchors` and `agentic-ui-system`.

## Core Rules
1. **Strict by Default**: Keep `strict: true` enabled; model mutually exclusive states with discriminated unions rather than bags of optional fields.
2. **Validate Untrusted Runtime Boundaries**: TypeScript types are erased at runtime — parse and validate API payloads, route params, query strings, and storage data before casting into trusted domain types.
3. **Avoid Unsound Escape Hatches**: Do not use `any`, broad `as` assertions, or `@ts-ignore` to silence boundary mismatches. If an escape hatch is unavoidable, use `@ts-expect-error` with an inline reason.
4. **Deterministic Type-Check Gate**: Ensure `tsc --noEmit` (or `vue-tsc --noEmit`) passes cleanly as part of the zero-token static baseline.

## Common Failure Modes
- Using `any` or `as TargetType` on raw HTTP JSON responses, hiding wire-shape mismatches until runtime.
- Encoding mutually exclusive UI/domain states as independent booleans (`isLoading`, `isError`, `data?`) allowing impossible states.
- Treating a passing `tsc` check as proof of runtime input validation.

## Verification Checklist
- `tsc --noEmit` / `vue-tsc --noEmit` exits `0` with zero suppressed boundary errors.
- Untrusted external inputs are validated or parsed at the boundary before entering typed state.

## Primary Sources
- [TypeScript strictness](https://www.typescriptlang.org/docs/handbook/2/basic-types.html)
- [Choosing compiler options](https://www.typescriptlang.org/docs/handbook/modules/guides/choosing-compiler-options)
