---
name: gorm
description: Use when GORM models, queries, associations, transactions, or persistence behavior change
category: best-practice
version: 1.0.0
---
# GORM

Technical reference for GORM persistence. Schema and migration rules remain authoritative in `docs_anchors` and `skills/database-change/SKILL.md`.

## Core Rules
1. **Context & Scoped Queries**: Always pass `ctx` via `db.WithContext(ctx)`. Apply server-side tenant/ownership predicates before any user-supplied filters, and bound every list query with explicit `Order` + `Limit`.
2. **Strict Transaction Handle (`tx`)**: Wrap multi-write invariants in `db.Transaction(func(tx *gorm.DB) error { ... })` and use `tx` (never the outer `db`) for every statement inside the closure.
3. **Explicit Field Updates & Optimistic Locking**: Avoid accidental zero-value overwrites or mass-assignment from request structs; use explicit `Select(...)` / map updates and check `RowsAffected` for optimistic-lock (`version`) conflicts.
4. **No Accidental N+1 or Uncontrolled `AutoMigrate`**: Select or `Preload` only required columns/associations; never rely on `AutoMigrate` for destructive schema changes (use timestamped SQL migrations per `database-change`).

## Common Failure Modes
- Opening `db.Transaction(func(tx *gorm.DB) ...)` but accidentally calling `r.db` on one of the inner writes.
- Applying tenant/permission filtering after pagination or omitting `RowsAffected == 0` checks on `UPDATE ... WHERE version = ?`.
- Passing raw structs to `Updates(...)`, silently skipping zero values (`false`, `0`, `""`).
- Unbounded `Find(&list)` or eager `Preload` loops causing N+1 queries.

## Verification Checklist
- Multi-write operations are atomic under `tx` and rollback cleanly on error.
- List queries enforce tenant scoping, deterministic ordering, and max page size.
- Optimistic-lock updates detect `RowsAffected == 0` and map to `409 Conflict`.

## Primary Sources
- [GORM transactions](https://gorm.io/docs/transactions.html)
- [GORM context](https://gorm.io/docs/context.html)
