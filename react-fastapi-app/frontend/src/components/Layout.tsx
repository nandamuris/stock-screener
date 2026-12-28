import { useState } from 'react'
import { Outlet, Link } from 'react-router-dom'
import {
  LayoutDashboard,
  BarChart3,
  List,
  Settings,
  Watch,
  Activity,
  ShieldAlert,
  Menu,
  X,
  ArrowLeft,
} from 'lucide-react'
import { cn } from '../utils'

const navItems = [
  { name: 'Dashboard', href: '/', icon: LayoutDashboard },
  { name: 'Screener', href: '/screener', icon: BarChart3 },
  { name: 'Charts', href: '/charts', icon: Activity },
  { name: 'Signals', href: '/signals', icon: List },
  { name: 'Portfolio', href: '/portfolio', icon: ShieldAlert },
  { name: 'Watchlist', href: '/watchlist', icon: Watch },
  { name: 'Settings', href: '/settings', icon: Settings },
]

export default function Layout() {
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  return (
    <div className="flex h-screen bg-terminal-bg text-terminal-text">
      {/* Sidebar */}
      <aside
        className={cn(
          'fixed inset-y-0 left-0 z-20 w-64 bg-terminal-card border-r border-terminal-border transform transition-transform duration-300',
          sidebarOpen ? 'translate-x-0' : '-translate-x-full',
          'lg:relative lg:translate-x-0 lg:z-0 lg:!translate-x-0',
        )}
      >
        <div className="flex h-16 items-center justify-between px-4">
          <Link to="/" className="flex items-center gap-2">
            <div className="w-8 h-8 rounded bg-gradient-to-br from-terminal-green to-terminal-blue flex items-center justify-center">
              <span className="text-white font-bold text-sm">SS</span>
            </div>
            <span className="font-semibold text-lg hidden lg:inline">Stock Screener</span>
          </Link>
          <button
            onClick={() => setSidebarOpen(false)}
            className="lg:hidden p-2 text-terminal-muted hover:text-white"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <nav className="mt-4 px-3 space-y-1">
          {navItems.map((item) => {
            const Icon = item.icon
            return (
              <Link
                key={item.name}
                to={item.href}
                className={cn(
                  'flex items-center gap-3 px-3 py-2.5 rounded-md text-sm font-medium transition-colors',
                  'text-terminal-muted hover:bg-terminal-header hover:text-white',
                )}
              >
                <Icon className="w-4 h-4" />
                {item.name}
              </Link>
            )
          })}
        </nav>

        <div className="absolute bottom-0 w-full p-3 border-t border-terminal-border">
          <p className="text-xs text-terminal-muted px-3">v1.0.0 • Local</p>
          <p className="text-xs text-terminal-muted px-3 mt-1">
            Data: Yahoo Finance
          </p>
        </div>
      </aside>

      {/* Mobile overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-10 bg-black/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Main content */}
      <main className="flex-1 overflow-hidden relative">
        {/* Top bar */}
        <header className="h-16 border-b border-terminal-border bg-terminal-card/80 backdrop-blur flex items-center justify-between px-4 sticky top-0 z-10">
          <div className="flex items-center gap-4">
            <button
              onClick={() => setSidebarOpen(!sidebarOpen)}
              className="lg:hidden p-2 text-terminal-muted hover:text-white"
            >
              <Menu className="w-5 h-5" />
            </button>
            <h1 className="text-lg font-semibold tracking-tight">
              {document.title.split(' - ')[0]}
            </h1>
          </div>

          <div className="flex items-center gap-3">
            <div className="hidden lg:flex items-center gap-2 px-3 py-1 rounded bg-terminal-header border border-terminal-border">
              <span className="text-xs text-terminal-muted">Market</span>
              <span className="text-xs font-medium terminal-green">● Live</span>
            </div>
            <button className="p-2 text-terminal-muted hover:text-white hover:bg-terminal-header rounded">
              <Activity className="w-5 h-5" />
            </button>
            <button className="p-2 text-terminal-muted hover:text-white hover:bg-terminal-header rounded">
              <ShieldAlert className="w-5 h-5" />
            </button>
          </div>
        </header>

        {/* Page content */}
        <div className="flex-1 overflow-y-auto p-4">
          <Outlet />
        </div>
      </main>
    </div>
  )
}