import { useState, useEffect } from 'react'
import {
  Search,
  Filter,
  Download,
  Plus,
  TrendingUp,
  TrendingDown,
  RefreshCw,
  Check,
  CheckSquare,
  Square,
  Eye,
  PlusSquare,
  Menu,
  X,
  Star,
  MinusSquare,
} from 'lucide-react'
import { Card, CardContent, CardHeader, CardTitle } from '../components/ui/card'
import { Button } from '../components/ui/button'
import { Input } from '../components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../components/ui/select'
import { formatPrice, formatPercent, getScoreColor, API_BASE_URL } from '../utils'

interface SignalRow {
  ticker: string
  signal_type: string
  score: number
  entry_price: number
  stop_loss: number
  target_price: number
  signal_date: string
}

export default function Screener() {
  const [signals, setSignals] = useState<SignalRow[]>([])
  const [loading, setLoading] = useState(true)
  const [filterType, setFilterType] = useState('all')
  const [minScore, setMinScore] = useState(70)
  const [search, setSearch] = useState('')
  const [selectedTickers, setSelectedTickers] = useState<Set<string>>(new Set())
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [currentPage, setCurrentPage] = useState(1)
  const [pageSize, setPageSize] = useState(25)

  useEffect(() => {
    loadSignals()
  }, [])

  async function loadSignals() {
    try {
      const res = await fetch(
        `${API_BASE_URL}/api/v1/screener/signals?min_score=${minScore}&limit=100`
      )
      const data = await res.json()
      setSignals(Array.isArray(data) ? data : [])
    } catch (err) {
      console.error('Failed to load signals:', err)
      // Demo data if API not running
      setSignals([
        { ticker: 'AAPL', signal_type: 'buy', score: 88, entry_price: 224.50, stop_loss: 212.00, target_price: 255.00, signal_date: new Date().toISOString() },
        { ticker: 'NVDA', signal_type: 'buy', score: 85, entry_price: 138.20, stop_loss: 128.00, target_price: 165.00, signal_date: new Date().toISOString() },
        { ticker: 'TSLA', signal_type: 'sell', score: 82, entry_price: 245.30, stop_loss: 252.00, target_price: 220.00, signal_date: new Date().toISOString() },
        { ticker: 'MSFT', signal_type: 'buy', score: 81, entry_price: 418.50, stop_loss: 395.00, target_price: 480.00, signal_date: new Date().toISOString() },
        { ticker: 'AMD', signal_type: 'sell', score: 78, entry_price: 156.40, stop_loss: 162.00, target_price: 140.00, signal_date: new Date().toISOString() },
      ])
    } finally {
      setLoading(false)
    }
  }

  const filtered = signals.filter((s) => {
    const matchType = filterType === 'all' || s.signal_type === filterType
    const matchScore = s.score >= minScore
    const matchSearch = s.ticker.toLowerCase().includes(search.toLowerCase())
    return matchType && matchScore && matchSearch
  })

  // Pagination
  const totalPages = Math.ceil(filtered.length / pageSize)
  const paginated = filtered.slice((currentPage - 1) * pageSize, currentPage * pageSize)

  const goToPage = (page: number) => {
    setCurrentPage(Math.max(1, Math.min(page, totalPages)))
  }

  const allSelected = filtered.length > 0 && filtered.every(s => selectedTickers.has(s.ticker))
  const someSelected = filtered.some(s => selectedTickers.has(s.ticker))

  const toggleSelectAll = () => {
    if (allSelected) {
      setSelectedTickers(prev => {
        const next = new Set(prev)
        filtered.forEach(s => next.delete(s.ticker))
        return next
      })
    } else {
      setSelectedTickers(prev => {
        const next = new Set(prev)
        filtered.forEach(s => next.add(s.ticker))
        return next
      })
    }
  }

  const toggleTicker = (ticker: string) => {
    setSelectedTickers(prev => {
      const next = new Set(prev)
      if (next.has(ticker)) next.delete(ticker)
      else next.add(ticker)
      return next
    })
  }

  const handleAddToWatchlist = async () => {
    if (selectedTickers.size === 0) return
    try {
      const res = await fetch('http://localhost:8001/api/v1/watchlist/default', { method: 'POST' })
      const wl = await res.json()
      if (wl.id) {
        for (const ticker of selectedTickers) {
          await fetch(`http://localhost:8001/api/v1/watchlist/${wl.id}/items`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ ticker: ticker.toUpperCase() })
          })
        }
      }
      setSelectedTickers(new Set())
      setSidebarOpen(false)
    } catch (err) {
      console.error('Failed to add to watchlist:', err)
    }
  }

  const handleViewCharts = (ticker: string) => {
    window.open(`/charts/${ticker}`, '_blank')
  }

  const handleOpenSidebar = () => setSidebarOpen(true)
  const handleCloseSidebar = () => setSidebarOpen(false)

  // Render selected ticker item
  function renderSelectedItem(ticker: string) {
    const signal = filtered.find(s => s.ticker === ticker)
    const badgeClass = signal
      ? signal.signal_type === 'buy'
        ? 'bg-[#2ecc71]/20'
        : 'bg-terminal-red/20 text-terminal-red'
      : 'bg-[#383d47]/50 text-terminal-muted'
    const badgeText = signal ? `${signal.signal_type.toUpperCase()} ${signal.score}` : '—'

    return (
      <div key={ticker} className="flex items-center justify-between p-2 bg-terminal-header rounded border border-terminal-border/50">
        <div className="flex items-center gap-2">
          <span className="font-mono font-semibold text-sm">{ticker}</span>
          <span className={`text-xs px-1.5 py-0.5 rounded ${badgeClass}`}>
            {badgeText}
          </span>
        </div>
        <div className="flex items-center gap-1">
          <button
            onClick={() => handleViewCharts(ticker)}
            className="p-1.5 text-terminal-muted hover:text-white hover:bg-[#2ecc71]/10 rounded"
            title="Open Chart"
          >
            <Eye className="w-4 h-4" />
          </button>
          <button
            onClick={() => toggleTicker(ticker)}
            className="p-1.5 text-terminal-muted hover:text-red-400 hover:bg-[#e74c3c]/10 rounded"
            title="Remove"
          >
            <X className="w-3 h-3" />
          </button>
        </div>
      </div>
    )
  }

  // Render signal row
  function renderSignalRow(s: SignalRow, idx: number) {
    const rr = s.target_price && s.stop_loss
      ? ((s.target_price - s.entry_price) / (s.entry_price - s.stop_loss)).toFixed(1)
      : '—'
    const isSelected = selectedTickers.has(s.ticker)
    const scoreClass = getScoreClass(s.score)

    return (
      <tr
        key={`${s.ticker}-${s.signal_date}-${idx}`}
        className={`border-b border-terminal-border/50 hover:bg-terminal-card/50 transition-colors group ${isSelected ? 'bg-[#2ecc71]/5' : ''}`}
        onClick={() => toggleTicker(s.ticker)}
        style={{ cursor: 'pointer' }}
      >
        <td className="py-3 px-3">
          <input
            type="checkbox"
            checked={isSelected}
            onChange={(e) => {
              e.stopPropagation()
              toggleTicker(s.ticker)
            }}
            className="w-4 h-4 rounded border-terminal-border bg-terminal-card text-terminal-green focus:ring-[#2ecc71] cursor-pointer"
          />
        </td>
        <td className="py-3 font-mono text-sm font-semibold">{s.ticker}</td>
        <td className="py-3 text-sm">
          {s.signal_type === 'buy' ? (
            <span className="flex items-center gap-1 tv-green">
              <TrendingUp className="w-3 h-3" />
              BUY
            </span>
          ) : (
            <span className="flex items-center gap-1 tv-red">
              <TrendingDown className="w-3 h-3" />
              SELL
            </span>
          )}
        </td>
        <td className="py-3 text-sm font-mono">
          <span className={scoreClass}>{s.score}</span>
        </td>
        <td className="py-3 text-sm font-mono">{formatPrice(s.entry_price)}</td>
        <td className="py-3 text-sm font-mono">{formatPrice(s.stop_loss)}</td>
        <td className="py-3 text-sm font-mono">{formatPrice(s.target_price)}</td>
        <td className="py-3 text-sm font-mono text-terminal-muted">{rr}</td>
        <td className="py-3 text-sm text-terminal-muted">
          {new Date(s.signal_date).toLocaleDateString()}
        </td>
      </tr>
    )
  }

  return (
    <div className="relative space-y-6">
      {/* Sidebar overlay for mobile */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/50 lg:hidden"
          onClick={handleCloseSidebar}
        />
      )}

      {/* Action Sidebar */}
      <aside
        className={`
          fixed inset-y-0 right-0 z-50 w-72 bg-terminal-card border-l border-terminal-border
          transform transition-transform duration-300 lg:relative lg:translate-x-0
          ${sidebarOpen || selectedTickers.size > 0 ? 'translate-x-0' : 'translate-x-full'}
        `}
      >
        <div className="flex h-full flex-col">
          {/* Header */}
          <div className="flex items-center justify-between p-4 border-b border-terminal-border">
            <div className="flex items-center gap-2">
              <CheckSquare className="w-5 h-5 tv-green" />
              <h3 className="font-semibold">Selection ({selectedTickers.size})</h3>
            </div>
            <button
              onClick={handleCloseSidebar}
              className="p-1 text-terminal-muted hover:text-white"
            >
              <X className="w-5 h-5" />
            </button>
          </div>

          {/* Selected list */}
          <div className="flex-1 overflow-y-auto p-4 space-y-2">
            {selectedTickers.size === 0 ? (
              <p className="text-terminal-muted text-sm text-center py-8">
                Click rows to select tickers
              </p>
            ) : (
              Array.from(selectedTickers).map(renderSelectedItem)
            )}
          </div>

          {/* Actions */}
          {selectedTickers.size > 0 && (
            <div className="p-4 border-t border-terminal-border space-y-2">
              <Button
                className="w-full"
                onClick={handleAddToWatchlist}
                disabled={selectedTickers.size === 0}
              >
                <PlusSquare className="w-4 h-4 mr-2" />
                Add {selectedTickers.size} to Watchlist
              </Button>
              <Button
                variant="outline"
                className="w-full"
                onClick={() => {
                  setSelectedTickers(new Set())
                  setSidebarOpen(false)
                }}
              >
                <X className="w-4 h-4 mr-2" />
                Clear Selection
              </Button>
            </div>
          )}
        </div>
      </aside>

      {/* Main content */}
      <div className="space-y-6 lg:pr-0">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold">Stock Screener</h1>
            <p className="text-terminal-muted">Filter and analyze trading signals</p>
          </div>
          <div className="flex items-center gap-2">
            <Button onClick={loadSignals} size="sm">
              <RefreshCw className="w-4 h-4 mr-1" /> Refresh
            </Button>
            <Button
              onClick={() => {}}
              variant="outline"
              size="sm"
            >
              <Download className="w-4 h-4 mr-1" /> Export CSV
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={handleOpenSidebar}
              className={selectedTickers.size > 0 ? 'bg-[#2ecc71]/10 border-[#2ecc71]/30 text-terminal-green' : ''}
            >
              <Menu className="w-4 h-4 mr-1" />
              Selection ({selectedTickers.size})
            </Button>
          </div>
        </div>

        {/* Filters */}
        <Card>
          <CardContent className="p-4">
            <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
              <div className="relative">
                <Search className="absolute left-3 top-3 h-4 w-4 text-terminal-muted" />
                <Input
                  placeholder="Search ticker..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  className="pl-9 bg-terminal-card"
                />
              </div>
              <Select
                value={filterType}
                onValueChange={setFilterType}
              >
                <SelectTrigger className="w-full">
                  <SelectValue placeholder="Type" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All</SelectItem>
                  <SelectItem value="buy">Buy</SelectItem>
                  <SelectItem value="sell">Sell</SelectItem>
                </SelectContent>
              </Select>
              <Select
                value={minScore.toString()}
                onValueChange={(v) => setMinScore(Number(v))}
              >
                <SelectTrigger className="w-full">
                  <SelectValue placeholder="Min Score" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="70">70+</SelectItem>
                  <SelectItem value="75">75+</SelectItem>
                  <SelectItem value="80">80+</SelectItem>
                  <SelectItem value="85">85+</SelectItem>
                  <SelectItem value="90">90+</SelectItem>
                </SelectContent>
              </Select>
              <div className="flex items-end">
                <span className="text-xs text-terminal-muted mr-2">Min Score:</span>
                <span className="text-lg font-mono font-bold">{minScore}</span>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Signals Table */}
        <Card>
          <CardHeader>
            <CardTitle className="text-lg font-semibold flex items-center justify-between">
              Signals ({filtered.length})
              <div className="flex items-center gap-3 text-xs text-terminal-muted">
                <label className="flex items-center gap-1.5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={allSelected}
                    onChange={toggleSelectAll}
                    className="w-4 h-4 rounded border-terminal-border bg-terminal-card text-terminal-green focus:ring-[#2ecc71]"
                    disabled={filtered.length === 0}
                  />
                  <span>Select All</span>
                </label>
                {someSelected && (
                  <span className="px-2 py-0.5 bg-[#2ecc71]/20 rounded">
                    {selectedTickers.size} selected
                  </span>
                )}
              </div>
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full text-left">
                <thead>
                  <tr className="border-b border-terminal-border">
                    <th className="pb-3 text-left text-xs font-medium text-terminal-muted w-10">
                      <input
                        type="checkbox"
                        checked={allSelected}
                        onChange={toggleSelectAll}
                        className="w-4 h-4 rounded border-terminal-border bg-terminal-card text-terminal-green focus:ring-[#2ecc71]"
                        disabled={filtered.length === 0}
                        aria-label="Select all"
                      />
                    </th>
                    <th className="pb-3 text-left text-xs font-medium text-terminal-muted">Ticker</th>
                    <th className="pb-3 text-left text-xs font-medium text-terminal-muted">Type</th>
                    <th className="pb-3 text-left text-xs font-medium text-terminal-muted">Score</th>
                    <th className="pb-3 text-left text-xs font-medium text-terminal-muted">Entry</th>
                    <th className="pb-3 text-left text-xs font-medium text-terminal-muted">Stop Loss</th>
                    <th className="pb-3 text-left text-xs font-medium text-terminal-muted">Target</th>
                    <th className="pb-3 text-left text-xs font-medium text-terminal-muted">R/R</th>
                    <th className="pb-3 text-left text-xs font-medium text-terminal-muted">Date</th>
                  </tr>
                </thead>
                <tbody>
                  {loading ? (
                    <tr>
                      <td colSpan="9" className="py-10 text-center text-terminal-muted">
                        Loading signals...
                      </td>
                    </tr>
                  ) : filtered.length === 0 ? (
                    <tr>
                      <td colSpan="9" className="py-10 text-center text-terminal-muted">
                        No signals match your filters
                      </td>
                    </tr>
                  ) : (
                    paginated.map(renderSignalRow)
                  )}
                </tbody>
              </table>
            </div>

            {/* Pagination */}
            {totalPages > 1 && (
              <div className="flex items-center justify-between mt-4 pt-4 border-t border-terminal-border">
                <div className="flex items-center gap-2">
                  <span className="text-xs text-terminal-muted">
                    Page {currentPage} of {totalPages} ({filtered.length} signals)
                  </span>
                  <Select
                    value={pageSize.toString()}
                    onValueChange={(v) => { setPageSize(Number(v)); setCurrentPage(1); }}
                  >
                    <SelectTrigger className="w-24 h-8 text-xs">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="10">10</SelectItem>
                      <SelectItem value="25">25</SelectItem>
                      <SelectItem value="50">50</SelectItem>
                      <SelectItem value="100">100</SelectItem>
                    </SelectContent>
                  </Select>
                  <span className="text-xs text-terminal-muted">per page</span>
                </div>
                <div className="flex items-center gap-1">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => goToPage(currentPage - 1)}
                    disabled={currentPage === 1}
                  >
                    <span className="text-xs">Prev</span>
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => goToPage(currentPage + 1)}
                    disabled={currentPage === totalPages}
                  >
                    <span className="text-xs">Next</span>
                  </Button>
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}

function getScoreClass(score: number): string {
  if (score >= 85) return 'tv-green font-medium'
  if (score >= 75) return 'tv-green font-medium'
  if (score >= 70) return 'tv-yellow font-medium'
  return 'tv-red font-medium'
}