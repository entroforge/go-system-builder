---
name: structured-logging
description: Use when application logging, Go slog schemas, trace correlation, redaction, or Evidence Pack server log diagnostics change
category: best-practice
version: 2.0.0
---
# Structured Logging

Structured logging conventions for observable backend services and black-box Failure Evidence Pack diagnostics. Security/PII classification rules remain authoritative in `docs/01-foundation/shared-contracts/`.

## Core Rules
1. **Structured JSON with Consistent Fields**: Use Go `log/slog` (JSON handler) with stable snake_case keys (`ts`, `level`, `msg`, `trace_id`, `request_id`, `subsystem`, `actor_id`, `status`, `latency_ms`, `err_code`). Avoid unstructured string interpolation.
2. **Context-Derived Logger & Correlation**: Inject a request-scoped logger with `trace_id` / `request_id` at the HTTP/job entry middleware and propagate it via `context.Context` across handlers, services, and DB calls.
3. **Time-Window Diagnosability (Evidence Pack Friendly)**: Emit ISO-8601 UTC timestamps and include HTTP method, route template, status code, and domain error code on non-2xx responses so E2E Tester and Investigator can slice exact `server_log_window` excerpts cleanly.
4. **Strict Redaction at the Logging Boundary**: Never log raw request/response bodies containing passwords, JWTs, API keys, payment credentials, or unredacted PII. Use typed redacting wrappers or explicit allowlists.
5. **Meaningful Levels**: `INFO` for lifecycle and request summaries, `WARN` for expected client/business rejections or recoverable retries, `ERROR` for unexpected server failures (always paired with returned errors/metrics, never as a silent sink).

## Common Failure Modes
- Logging full `Authorization` headers, cookies, JWTs, or raw struct dumps containing secrets.
- Inconsistent field names (`reqId` vs `request_id`) breaking log filtering during incident triage.
- Swallowing errors with `slog.Error(...)` without returning or surfacing the failure.

## Verification Checklist
- Request entry middleware attaches `trace_id`/`request_id` and logs UTC ISO-8601 JSON entries.
- Failure paths emit structured error codes without leaking secrets, tokens, or PII.

## Primary Sources
- [Go `log/slog`](https://pkg.go.dev/log/slog)
