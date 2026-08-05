import { Link } from 'react-router-dom'

export function PrivacyPage() {
  return (
    <div className="min-h-screen bg-bg text-slate-100 flex flex-col items-center p-8">
      <div className="w-full max-w-2xl space-y-6 py-8">
        <h1 className="text-2xl font-bold tracking-tight">Privacy Policy</h1>
        <p className="text-xs text-slate-500">Last updated: 2026-08-05</p>

        <p className="text-sm text-slate-300">
          CodeIntelli is a portfolio/demo project. This page describes what data it actually
          handles and where it goes — written to match the real behavior of the code, not
          boilerplate.
        </p>

        <section className="space-y-2">
          <h2 className="text-sm font-semibold text-slate-200">What we collect</h2>
          <ul className="list-disc list-inside text-sm text-slate-400 space-y-1">
            <li>
              <strong className="text-slate-300">Account data</strong>: your email address and a
              bcrypt hash of your password (never the password itself).
            </li>
            <li>
              <strong className="text-slate-300">Ingested code</strong>: file structure,
              functions, classes, imports, and call relationships from repositories you ingest,
              stored as a graph and as vector embeddings, scoped to your account.
            </li>
            <li>
              <strong className="text-slate-300">PR review input</strong>: a pull request's diff
              is read and sent to the AI providers below when you request a review. Not stored
              beyond the review request itself.
            </li>
            <li>
              <strong className="text-slate-300">Operational logs</strong>: structured request
              logs may include your user ID and the endpoints you called, for debugging and abuse
              prevention. They don't include your password or full request bodies.
            </li>
          </ul>
        </section>

        <section className="space-y-2">
          <h2 className="text-sm font-semibold text-slate-200">Third parties your data is sent to</h2>
          <ul className="list-disc list-inside text-sm text-slate-400 space-y-1">
            <li>
              <strong className="text-slate-300">Google Gemini</strong> — PR diffs, to generate
              review findings.
            </li>
            <li>
              <strong className="text-slate-300">Voyage AI</strong> — code chunks, to generate
              search embeddings.
            </li>
            <li>
              <strong className="text-slate-300">GitHub</strong> — repository and pull request
              content is fetched from GitHub's API.
            </li>
            <li>
              <strong className="text-slate-300">Resend</strong> (if configured on this
              deployment) — verification and password-reset emails. If not configured, those
              emails are written to server logs instead of sent.
            </li>
            <li>
              <strong className="text-slate-300">Sentry</strong> (if configured on this
              deployment) — error events and stack traces, for debugging.
            </li>
          </ul>
          <p className="text-sm text-slate-400">
            We do not sell your data, and don't share it beyond the providers above, which exist
            to make the product work.
          </p>
        </section>

        <section className="space-y-2">
          <h2 className="text-sm font-semibold text-slate-200">Data deletion</h2>
          <p className="text-sm text-slate-400">
            Deleting your account removes your account record, every ingestion job and embedding
            you own, and the shared code graph for any repository you were the last account to
            have ingested. This is immediate and not reversible.
          </p>
        </section>

        <section className="space-y-2">
          <h2 className="text-sm font-semibold text-slate-200">Cookies</h2>
          <p className="text-sm text-slate-400">
            A single refresh-session cookie (httpOnly, Secure in production) keeps you signed in
            across page reloads. No tracking or advertising cookies are used.
          </p>
        </section>

        <div className="flex gap-4 pt-2">
          <Link to="/terms" className="text-sm text-indigo hover:underline">
            Terms of Service
          </Link>
          <Link to="/" className="text-sm text-indigo hover:underline">
            Back to CodeIntelli
          </Link>
        </div>
      </div>
    </div>
  )
}
