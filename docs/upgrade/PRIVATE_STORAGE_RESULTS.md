# Private document storage checkpoint

1 December 2026. This adds durable file storage support; it does not complete
hosted background execution or the full document ingestion workflow.

## Implemented

- Optional Supabase document adapter; local storage remains the default for
  compatibility until explicitly selected.
- Upload checks that the bucket is private, stores a random UUID object name,
  and returns an opaque `supabase://` reference instead of a public download URL.
- Staff/tenant/permission checks precede API-proxied downloads, with attachment,
  no-store and nosniff headers. No secret or signed object URL goes to the browser.
- Fixed-host HTTPS requests, certificate verification, no redirects, 20-second
  storage request timeouts, fixed bucket names and validated object references.
- Parser input uses private temporary files that are removed on exit/error.
- Worker resolves configured storage instead of assuming a local filesystem path.
- Duplicate delivery skips already-processing/completed documents. Retry replaces
  old vectors/chunks in the transaction instead of accumulating duplicates.
- Provider errors are reported without storing raw error messages in document
  records/logs. Upload reading stops at the 50 MB limit plus one byte.

## Verified

Live Supabase: synthetic upload, authenticated byte-for-byte read, anonymous read
denial, parser temporary-file cleanup and synthetic object deletion all passed.
The live check exercised the adapter directly, not the hosted documents API.

Backend: **260 passed, 1 skipped**. Tests cover remote references/traversal,
public-bucket rejection, explicit storage failures, local containment, temporary
cleanup, retry replacement, duplicate completed delivery, and existing staff/
tenant download authorization. Ruff and Black passed.

## Required hosted activation

In Render → SupportDesk → Environment, add/update server-side values:

```dotenv
DOCUMENT_STORAGE_PROVIDER=supabase
SUPABASE_URL=<same project URL as local .env>
SUPABASE_SECRET_KEY=<same backend secret key as local .env>
SUPABASE_STORAGE_BUCKET=supportdesk-documents
```

Save and redeploy. These are backend secrets; do not put the secret key in Vercel
or any `NEXT_PUBLIC_` variable. Any future document worker must receive the same
storage configuration. No new paid worker is required by this adapter change.

Do not switch providers with existing files without a migration plan: legacy
local file references are not automatically copied to Supabase or served by the
Supabase adapter. Existing files lost from ephemeral host disk cannot be recovered
by this change. Private bucket contents are not made public.

## Remaining work and limits

Hosted document upload/download after Render configuration is still unverified.
The existing Celery dispatch still requires a functioning executor; saving a file
does not prove parsing/embedding completes. A free-compatible durable job runner
is still needed. A process crash can leave a PROCESSING document requiring recovery.
Storage/database writes are not a distributed transaction, so failed database
commits after object upload can leave orphan objects pending reconciliation.
The adapter validates sizes after downloading; it does not yet stream large files.
Object deletion and database deletion also need durable reconciliation on failure.
The change does not migrate avatar storage or implement file-content malware scanning.
