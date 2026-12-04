---
name: jwt-authentication
description: Use when JWT issuance, validation, claims, token transport, key rotation, or authentication middleware change
category: best-practice
version: 1.0.0
---
# JWT Authentication

Technical reference for JWT authentication. Identity policies, issuer/audience rules, and revocation lifecycles remain authoritative in `docs_anchors` and `docs/01-foundation/shared-contracts/`.

## Core Rules
1. **Pin Algorithms & Trusted Keys**: Select allowed signing algorithms and keys strictly from server configuration — never trust the `alg` or `kid` header alone to prevent algorithm/key confusion.
2. **Validate All Registered Claims**: Verify signature, `exp` (with bounded clock skew), `nbf`, `iss`, `aud`, and token type (`access` vs `refresh`) before constructing a minimal authenticated principal.
3. **Separate Authentication from Authorization**: A valid JWT proves identity only; pass the verified principal into Casbin and server-side tenant/ownership checks rather than trusting JWT role claims alone.
4. **Safe Key Rotation & Revocation**: Support overlapping key IDs during rotation and enforce explicit refresh-token rotation/revocation on logout. Never log raw JWTs or signing secrets.

## Common Failure Modes
- Accepting header-selected `alg` (`none` or RS256→HS256 confusion) or skipping `iss`/`aud`/`exp` validation.
- Treating a valid JWT or embedded role claim as final authorization without server-side ownership/tenant checks.
- Logging `Authorization` headers or storing refresh secrets in plaintext.

## Verification Checklist
- Black-box HTTP tests verify malformed, expired, wrong-algorithm, wrong-issuer/audience, and revoked tokens all return `401`.
- No raw tokens or signing keys appear in structured logs or error responses.

## Primary Sources
- [RFC 8725 JSON Web Token Best Current Practices](https://datatracker.ietf.org/doc/html/rfc8725)
- [RFC 7519 JSON Web Token](https://www.rfc-editor.org/rfc/rfc7519)
