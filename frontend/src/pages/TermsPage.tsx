import { Link } from 'react-router-dom'

export function TermsPage() {
  return (
    <div className="min-h-screen bg-bg text-slate-100 flex flex-col items-center p-8">
      <div className="w-full max-w-2xl space-y-6 py-8">
        <h1 className="text-2xl font-bold tracking-tight">Terms of Service</h1>
        <p className="text-xs text-slate-500">Last updated: 2026-08-05</p>

        <p className="text-sm text-slate-300">
          CodeIntelli is a portfolio/demo project, not a commercial service. These terms exist so
          anyone using a deployed instance knows what they're agreeing to — they are not reviewed
          by a lawyer and should not be treated as a substitute for real legal advice if this
          project is ever operated commercially.
        </p>

        <section className="space-y-2">
          <h2 className="text-sm font-semibold text-slate-200">What this service does</h2>
          <p className="text-sm text-slate-400">
            CodeIntelli ingests public GitHub repositories you point it at, builds a code graph
            and semantic search index from them, and can review pull requests using AI agents.
            You interact with it through an account you register with an email and password.
          </p>
        </section>

        <section className="space-y-2">
          <h2 className="text-sm font-semibold text-slate-200">Your account</h2>
          <ul className="list-disc list-inside text-sm text-slate-400 space-y-1">
            <li>You're responsible for keeping your password confidential.</li>
            <li>
              You may delete your account at any time, which permanently removes your ingested
              jobs and embeddings, and the shared code graph for any repository you were the last
              person to have ingested.
            </li>
            <li>
              We may lock an account temporarily after repeated failed login attempts, as an
              anti-brute-force measure.
            </li>
          </ul>
        </section>

        <section className="space-y-2">
          <h2 className="text-sm font-semibold text-slate-200">Acceptable use</h2>
          <ul className="list-disc list-inside text-sm text-slate-400 space-y-1">
            <li>
              Only ingest repositories you have the right to ingest (public repos, or private
              repos you own or are authorized to access, if that feature is enabled on this
              deployment).
            </li>
            <li>
              Don't use this service to attack, scan, or abuse GitHub, Google Gemini, Voyage AI,
              or any other third-party service it integrates with.
            </li>
            <li>Don't attempt to circumvent rate limits, quotas, or lockouts.</li>
          </ul>
        </section>

        <section className="space-y-2">
          <h2 className="text-sm font-semibold text-slate-200">No warranty</h2>
          <p className="text-sm text-slate-400">
            This service is provided "as is," with no guarantee of uptime, accuracy of
            AI-generated PR review findings, or fitness for any particular purpose. AI findings
            are best-effort and can be wrong — don't treat them as a substitute for human code
            review on anything that matters.
          </p>
        </section>

        <section className="space-y-2">
          <h2 className="text-sm font-semibold text-slate-200">Changes</h2>
          <p className="text-sm text-slate-400">
            Since this is a demo project, these terms may change without formal notice. Continued
            use after a change means you accept the updated terms.
          </p>
        </section>

        <div className="flex gap-4 pt-2">
          <Link to="/privacy" className="text-sm text-indigo hover:underline">
            Privacy Policy
          </Link>
          <Link to="/" className="text-sm text-indigo hover:underline">
            Back to CodeIntelli
          </Link>
        </div>
      </div>
    </div>
  )
}
