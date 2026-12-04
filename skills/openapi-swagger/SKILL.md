---
name: openapi-swagger
description: Use when OpenAPI or Swagger specifications, generated clients, API documentation, or schema publication change
category: best-practice
version: 1.0.0
---
# OpenAPI and Swagger

Technical reference for OpenAPI/Swagger specifications and generated artifacts. Locked API semantics remain authoritative in `docs_anchors` and `SPEC.md`.

## Core Rules
1. **Single Source, Zero Hand-Edited Drift**: Treat the OpenAPI spec (or authoritative contract generator) as the single source for generated types/clients; never hand-edit generated output files.
2. **Explicit Schemas & Error Variants**: Model every operation's parameters, request body, success responses, and shared error responses (`400`/`401`/`403`/`404`/`409`/`422`) with explicit `required`, `nullable`, and `operationId` definitions.
3. **Intentional Component Reuse**: Reuse `$ref` schema components only when fields share identical domain semantics; avoid coupling unrelated endpoints through generic DTOs.
4. **Validate & Check Drift**: Validate OAS syntax/references and verify generated artifacts stay in sync with runtime HTTP behavior via contract/black-box tests.

## Common Failure Modes
- Hand-editing generated TypeScript/Go client files so the next codegen run overwrites fixes or silently drifts from the server.
- Assuming OpenAPI `format` (e.g., `uuid`, `email`, `date-time`) automatically enforces runtime validation without server-side validators.
- Documenting only `200 OK` and omitting `401`/`403`/`409`/`422` error envelopes.

## Verification Checklist
- OpenAPI document validates cleanly with zero broken `$ref` pointers and matches runtime HTTP responses.
- Generated client/server artifacts show zero uncommitted drift after regeneration.

## Primary Sources
- [OpenAPI Specification](https://spec.openapis.org/oas/latest.html)
