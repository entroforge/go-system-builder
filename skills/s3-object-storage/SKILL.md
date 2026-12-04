---
name: s3-object-storage
description: Use when S3-compatible object storage, SigV4 presigned URLs, object keys, uploads, downloads, or retention behavior change
category: best-practice
version: 1.0.0
---
# S3 Object Storage

Technical reference for S3-compatible storage (including RustFS deployments). Data classification, tenancy boundaries, and retention policies remain authoritative in `docs_anchors` and `shared-contracts/`.

## Core Rules
1. **Enforce AWS SigV4 Only**: Configure the client and presigner explicitly for **SigV4** (`X-Amz-Algorithm=AWS4-HMAC-SHA256`). Never fall back to SigV2.
2. **Server-Generated Tenant-Scoped Keys**: Generate unguessable object keys server-side scoped by tenant/resource identity; never let client-supplied paths determine bucket keys.
3. **Authorize Before Presigning & Bind Exact Headers**: Check server-side resource authorization before generating a presigned URL, and bind exact HTTP method, bucket/key, short expiry, host, and required `Content-Type` / checksum / `x-amz-*` headers.
4. **Two-Phase Upload Commit & Orphan Cleanup**: Validate upload intent and confirm object existence/integrity before committing final metadata; define explicit retry, deletion, and orphan-cleanup paths.

## Common Failure Modes
- Client-provided keys allowing cross-tenant overwrite or read.
- Committing a DB record before upload completion with no orphan-cleanup mechanism.
- Mismatched endpoint, region, or path/virtual-host addressing style between presigning and browser execution causing `SignatureDoesNotMatch`.
- Client omitting or altering a signed `Content-Type`, checksum, or `x-amz-*` header after presigning, or SDK silently falling back to SigV2.

## Verification Checklist
- Presigned URLs carry `X-Amz-Algorithm=AWS4-HMAC-SHA256`, bounded expiry, and exact method/key/header bindings.
- Integration tests against the S3/RustFS endpoint verify happy-path upload/download plus rejection on cross-tenant access, mutated headers/keys, and expired URLs.

## Primary Sources
- [Amazon S3 security best practices](https://docs.aws.amazon.com/AmazonS3/latest/userguide/security-best-practices.html)
- [AWS SigV4 query-string authentication](https://docs.aws.amazon.com/AmazonS3/latest/developerguide/sigv4-query-string-auth.html)
- [RustFS S3 compatibility](https://docs.rustfs.com/features/s3-compatibility/)
