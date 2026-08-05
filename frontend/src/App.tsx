import { useState } from 'react'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { AuthPanel } from './components/AuthPanel'
import { SearchOverlay } from './components/search/SearchOverlay'
import { Sidebar } from './components/Sidebar'
import { useAuth } from './context/AuthContext'
import { DashboardPage } from './pages/DashboardPage'
import { GraphPage } from './pages/GraphPage'
import { PRReviewPage } from './pages/PRReviewPage'
import { PrivacyPage } from './pages/PrivacyPage'
import { ResetPasswordPage } from './pages/ResetPasswordPage'
import { TermsPage } from './pages/TermsPage'
import { VerifyEmailPage } from './pages/VerifyEmailPage'

function AppShell() {
  const [collapsed, setCollapsed] = useState(false)
  const [searchOpen, setSearchOpen] = useState(false)

  return (
    <div className="min-h-screen bg-bg text-slate-100 flex">
      <Sidebar
        collapsed={collapsed}
        onToggle={() => setCollapsed((c) => !c)}
        onOpenSearch={() => setSearchOpen(true)}
      />
      <SearchOverlay open={searchOpen} onOpenChange={setSearchOpen} />
      <main
        className={`flex-1 p-8 flex flex-col transition-all duration-150 ${
          collapsed ? 'ml-16' : 'ml-60'
        }`}
      >
        <Routes>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/graph" element={<GraphPage />} />
          <Route path="/pr-review" element={<PRReviewPage />} />
        </Routes>
      </main>
    </div>
  )
}

function Gated() {
  const { user, token, loading } = useAuth()

  if (loading) {
    return (
      <div className="min-h-screen bg-bg text-slate-100 flex items-center justify-center">
        <div className="h-6 w-6 rounded-full border-2 border-cyan border-t-transparent animate-spin" />
      </div>
    )
  }

  if (!user || !token) {
    return (
      <div className="min-h-screen bg-bg text-slate-100 flex flex-col items-center justify-center p-8">
        <AuthPanel />
      </div>
    )
  }

  return <AppShell />
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        {/* Public routes reached from emailed links — must work whether or
            not the visitor is currently logged in. */}
        <Route path="/verify" element={<VerifyEmailPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route path="/terms" element={<TermsPage />} />
        <Route path="/privacy" element={<PrivacyPage />} />
        <Route path="/*" element={<Gated />} />
      </Routes>
    </BrowserRouter>
  )
}
