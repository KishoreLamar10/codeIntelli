import { NavLink } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'

const NAV_ITEMS = [
  { to: '/', label: 'Dashboard', icon: '⌂' },
  { to: '/graph', label: 'Graph', icon: '◈' },
  { to: '/pr-review', label: 'PR Review', icon: '⎇' },
]

export function Sidebar({
  collapsed,
  onToggle,
  onOpenSearch,
}: {
  collapsed: boolean
  onToggle: () => void
  onOpenSearch: () => void
}) {
  const { user, logout } = useAuth()

  return (
    <aside
      className={`fixed left-0 top-0 h-full bg-surface border-r border-border flex flex-col transition-all duration-150 ${
        collapsed ? 'w-16' : 'w-60'
      }`}
    >
      <div className="p-4 flex items-center justify-between">
        {!collapsed && (
          <span className="text-sm font-bold tracking-tight">
            Code<span className="text-indigo">Intelli</span>
          </span>
        )}
        <button
          onClick={onToggle}
          className="text-slate-500 hover:text-slate-200 text-sm ml-auto"
          aria-label="Toggle sidebar"
        >
          {collapsed ? '»' : '«'}
        </button>
      </div>

      <div className="px-2 pb-2">
        <button
          onClick={onOpenSearch}
          className="w-full flex items-center gap-3 px-3 py-2 rounded-md text-sm font-medium text-slate-400 hover:text-slate-200 hover:bg-bg border border-border"
        >
          <span className="text-base w-5 text-center">⌕</span>
          {!collapsed && (
            <span className="flex-1 text-left">
              Search <span className="text-slate-600 text-xs">⌘K</span>
            </span>
          )}
        </button>
      </div>

      <nav className="flex-1 px-2 space-y-1">
        {NAV_ITEMS.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to === '/'}
            className={({ isActive }) =>
              `flex items-center gap-3 px-3 py-2 rounded-md text-sm font-medium transition-colors ${
                isActive ? 'bg-indigo/20 text-indigo' : 'text-slate-400 hover:text-slate-200 hover:bg-bg'
              }`
            }
          >
            <span className="text-base w-5 text-center">{item.icon}</span>
            {!collapsed && item.label}
          </NavLink>
        ))}
      </nav>

      <div className="p-3 border-t border-border">
        {!collapsed && user && (
          <p className="text-xs text-slate-500 font-mono truncate mb-1">{user.email}</p>
        )}
        <button
          onClick={() => logout()}
          className="text-xs text-slate-500 hover:text-slate-200 underline underline-offset-2"
        >
          {collapsed ? '⏻' : 'Log out'}
        </button>
      </div>
    </aside>
  )
}
