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
    <div className="flex h-screen bg-[#0e1117] text-[#d1d4dc]">
      {/* Sidebar */}
      <aside
        className={cn(
          'fixed inset-y-0 left-0 z-20 w-64 bg-[#161a22] border-r border-[#383d47] transform transition-transform duration-300',
          sidebarOpen ? 'translate-x-0' : '-translate-x-full',
          'lg:relative lg:translate-x-0 lg:z-0 lg:!translate-x-0',
        )}
      >
        <div className="flex h-16 items-center justify-between px-4">
          <Link to="/" className="flex items-center gap-2">
            <div className="w-8 h-8 rounded bg-gradient-to-br from-[#2ecc71] to-[#3498db] flex items-center justify-center">
              <span className="text-white font-bold text-sm">SS</span>
            </div>
            <span className="font-semibold text-lg hidden lg:inline">Stock Screener</span>
          </Link>
          <button
            onClick={() => setSidebarOpen(false)}
            className="lg:hidden p-2 text-[#8a919c] hover:text-white"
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
                  'text-[#8a919c] hover:bg-[#1e222d] hover:text-white',
                )}
              >
                <Icon className="w-4 h-4" />
                {item.name}
              </Link>
            )
          })}
        </nav>

        <div className="absolute bottom-0 w-full p-3 border-t border-[#383d47]">
          <p className="text-xs text-[#5b626e] px-3">v1.0.0 • Local</p>
          <p className="text-xs text-[#5b626e] px-3 mt-1">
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
        <header className="h-16 border-b border-[#383d47] bg-[#161a22]/80 backdrop-blur flex items-center justify-between px-4 sticky top-0 z-10">
          <div className="flex items-center gap-4">
            <button
              onClick={() => setSidebarOpen(!sidebarOpen)}
              className="lg:hidden p-2 text-[#8a919c] hover:text-white"
            >
              <Menu className="w-5 h-5" />
            </button>
            <h1 className="text-lg font-semibold tracking-tight">
              {document.title.split(' - ')[0]}
            </h1>
          </div>

          <div className="flex items-center gap-3">
            <div className="hidden lg:flex items-center gap-2 px-3 py-1 rounded bg-[#1e222d] border border-[#383d47]">
              <span className="text-xs text-[#8a919c]">Market</span>
              <span className="text-xs font-medium tv-green">● Live</span>
            </div>
            <button className="p-2 text-[#8a919c] hover:text-white hover:bg-[#1e222d] rounded">
              <Activity className="w-5 h-5" />
            </button>
            <button className="p-2 text-[#8a919c] hover:text-white hover:bg-[#1e222d] rounded">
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