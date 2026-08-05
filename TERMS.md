# Terms of Service

**Last updated: 2026-08-05**

CodeIntelli is a portfolio/demo project, not a commercial service. These
terms exist so anyone using a deployed instance knows what they're agreeing
to — they are not reviewed by a lawyer and should not be treated as a
substitute for real legal advice if this project is ever operated
commercially.

## What this service does

CodeIntelli ingests public GitHub repositories you point it at, builds a
code graph and semantic search index from them, and can review pull
requests using AI agents. You interact with it through an account you
register with an email and password.

## Your account

- You're responsible for keeping your password confidential.
- You may delete your account at any time (`DELETE /api/auth/me`, or the
  equivalent UI action), which permanently removes your ingested jobs and
  embeddings, and the shared code graph for any repository you were the
  last person to have ingested.
- We may lock an account temporarily after repeated failed login attempts,
  as an anti-brute-force measure.

## Acceptable use

- Only ingest repositories you have the right to ingest (public repos, or
  private repos you own or are authorized to access, if that feature is
  enabled on this deployment).
- Don't use this service to attack, scan, or abuse GitHub, Google Gemini,
  Voyage AI, or any other third-party service it integrates with.
- Don't attempt to circumvent rate limits, quotas, or lockouts.

## No warranty

This service is provided "as is," with no guarantee of uptime, accuracy of
AI-generated PR review findings, or fitness for any particular purpose. AI
findings are best-effort and can be wrong — don't treat them as a
substitute for human code review on anything that matters.

## Changes

Since this is a demo project, these terms may change without formal notice.
Continued use after a change means you accept the updated terms.

See also: [Privacy Policy](./PRIVACY.md).
