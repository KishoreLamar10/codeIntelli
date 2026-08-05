# Privacy Policy

**Last updated: 2026-08-05**

CodeIntelli is a portfolio/demo project. This document describes what data
it actually handles and where it goes — written to match the real behavior
of the code, not boilerplate.

## What we collect

- **Account data**: your email address and a bcrypt hash of your password
  (never the password itself). Stored in this deployment's PostgreSQL
  database.
- **Ingested code**: when you ingest a GitHub repository, its file
  structure, functions, classes, imports, and call relationships are parsed
  and stored as a graph (Neo4j) and as vector embeddings of code chunks
  (PostgreSQL/pgvector), scoped to your account.
- **PR review input**: when you request a PR review, that pull request's
  diff is read and sent to the AI providers below for analysis. It is not
  stored beyond the review request itself.
- **Operational logs**: request logs (structured JSON) may include your
  user ID and the endpoints you called, for debugging and abuse
  prevention (rate limiting, lockout). They don't include your password
  or full request bodies.

## Third parties your data is sent to

- **Google Gemini** — pull request diffs are sent to Gemini's API to
  generate the security/quality/dependency-impact findings shown in PR
  review. Subject to Google's own data handling terms.
- **Voyage AI** — code chunks from ingested repositories are sent to
  Voyage AI's API to generate the embeddings that power semantic search.
- **GitHub** — repository and pull request content is fetched from
  GitHub's public API (or with a token, if this deployment supports
  private-repo access).
- **Resend** (only if this deployment has it configured) — verification
  and password-reset emails are sent through Resend. If not configured,
  those emails are written to server logs instead of actually being sent.
- **Sentry** (only if this deployment has it configured) — error events
  and stack traces are sent to Sentry for debugging. PII scrubbing is
  enabled on our end, but stack traces can incidentally contain fragments
  of application state; we don't guarantee they're always PII-free.

We do not sell your data, and we do not share it with anyone beyond the
providers listed above, which exist to make the product work.

## Data deletion

Deleting your account (`DELETE /api/auth/me`) removes your account record,
every ingestion job and embedding you own, and the shared code graph for
any repository you were the last account to have ingested. This is
immediate and not reversible.

## Cookies

A single `refresh_token` cookie (httpOnly, Secure in production) is used to
keep you signed in across page reloads. No tracking or advertising cookies
are used.

See also: [Terms of Service](./TERMS.md).
