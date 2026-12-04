---
name: database-change
description: Use when schemas, SQL migrations, persisted formats, indexes, transactions, or data integrity rules change (aligned with WF-E1 & WF-E3 data_migration governance)
category: best-practice
version: 2.0.0
---
# Database Change

Schema and migration semantics are owned by the Issue's `docs_anchors` and `SPEC.md`. Do not invent undocumented schema changes; if locked design conflicts with safe migration mechanics, emit a DCR (`blocked::design`).

## Core Rules
1. **Timestamp-Prefixed Migrations**: Name all migration files with UTC timestamps (e.g., `20261203120000_add_product_version.sql`), never sequential integers, to prevent numbering collisions across concurrent PR branches.
2. **Expand-and-Contract (Parallel Change)**: Break incompatible schema changes (column rename, type narrowing, column/table drop) into three backward-compatible releases:
   - **Expand**: Add the new column/table nullable or with safe defaults; dual-write in application code.
   - **Migrate**: Backfill existing rows idempotently in bounded batches; switch readers once verified.
   - **Contract**: Remove deprecated columns/tables only in a later dedicated PR after old code is fully retired (note: Contraction commits are non-reversible and trigger human escalation on rollback).
3. **Lock & Performance Safety**: Avoid long full-table locks on hot tables (use `CREATE INDEX CONCURRENTLY` / online DDL where supported); validate query plans and index coverage for new filter/sort predicates.
4. **Transactional & Integrity Invariants**: Enforce monetary, inventory, uniqueness, and state invariants at the database constraint layer (unique indexes, `CHECK`, optimistic `version` columns), not only in application memory.
5. **Reversible & Isolated Verification**: Test every migration against an isolated slot database (`app_slot_<SLOT_ID>`), verifying forward apply, backward compatibility with existing code, and documented rollback/compensation steps.

## Common Failure Modes
- Sequential migration numbers (`0012_*.sql`) colliding when two parallel PRs merge via Merge Queue.
- Dropping or renaming a column in the same PR as application code changes, breaking zero-downtime rollout or making `git revert` unsafe.
- Relying on ORM `AutoMigrate` for destructive production changes or treating application fallback as data rollback.
- Adding `NOT NULL` without a default on populated tables, causing lock stalls or migration failure.

## Verification Checklist
- Migration filename uses UTC timestamp prefix and applies cleanly on a fresh slot DB.
- No destructive drop/rename mixed into an Expand PR; rollback or compensation procedure is documented for `data_migration` T4 audits.
- Real HTTP+DB black-box tests verify constraints, optimistic-lock conflicts (`409`), and persistence across restarts.

## Primary Sources
- [Martin Fowler — Parallel Change (Expand and Contract)](https://martinfowler.com/bliki/ParallelChange.html)
