---
name: http-api-design
description: Use when HTTP resources, methods, status codes, headers, pagination, idempotency, or HTTP error semantics change
category: best-practice
version: 2.0.0
---
# HTTP API Design

Locked endpoint paths, payloads, and error codes are owned by `docs_anchors` and `docs/01-foundation/shared-contracts/`. Do not silently invent breaking contract changes; escalate contract conflicts via DCR (`blocked::design`).

## Core Rules
1. **Explicit Resource & Method Semantics**: Match HTTP methods and status codes to RFC 9110 (`200`/`201`/`204` for success, `400`/`422` for validation/domain rejection, `401`/`403` for auth, `404` for missing/hidden resource, `409 Conflict` for optimistic-lock `version` or state conflicts). Never hide application errors inside `200 OK` unless explicitly mandated by `shared-contracts/`.
2. **Shared Error Envelope**: Validate boundary inputs before invoking domain logic and return the project's uniform error envelope with a stable machine-readable application error code.
3. **Idempotency & Concurrency**: Explicitly handle `Idempotency-Key` on retriable mutating endpoints and optimistic locking (`version` / `If-Match`) on concurrent state transitions.
4. **Deterministic Pagination & Filtering**: Always pair pagination (`cursor` or `limit`/`offset`) with a stable deterministic sort order (e.g., `(created_at DESC, id DESC)`) and enforce upper page-size bounds.
5. **Backward-Compatible Evolution (`breaking_api`)**: Additive optional fields are safe; removing fields, narrowing types, or changing semantics requires versioning/deprecation headers aligned with `shared-contracts/` and triggers T4 audit.

## Common Failure Modes
- Returning `500` or generic `400` instead of contract-specified `409 Conflict` / `422 Unprocessable Entity`.
- Offset pagination without a tie-breaker sort key causing duplicate or skipped rows across pages.
- Checking resource existence before authorization, leaking whether another tenant's ID exists.
- Mutating endpoints that are neither idempotent nor protected against concurrent double-submit.

## Verification Checklist
- Status codes, headers, and error codes match `docs_anchors` and `shared-contracts/`.
- Real HTTP+DB tests cover happy path, malformed payload (`400`/`422`), unauthorized (`401`/`403`), and concurrent version conflict (`409`) with `-race`.

## Primary Sources
- [RFC 9110 HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110)
