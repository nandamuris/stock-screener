import { useState, useEffect } from 'react'
import {
  Activity,
  TrendingUp,
  TrendingDown,
  BarChart3,
  PieChart,
  Clock,
  AlertCircle,
  CheckCircle2,
  RefreshCw,
} from 'lucide-react'
import { Card, CardContent, CardHeader, CardTitle } from '../components/ui/card'
import { Button } from '../components/ui/button'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../components/ui/select'
import { formatPrice, formatPercent, formatLargeNumber, getScoreColor, API_BASE_URL } from '../utils'

export default function Dashboard() {
  const [stats, setStats] = useState({
    totalBuys: 0,
    totalSells: 0,
    winRate: 0,
    totalSignals: 0,
  })
  const [recentSignals, setRecentSignals] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const [signalsLoading, setSignalsLoading] = useState(false)
  const [currentPage, setCurrentPage] = useState(1)
  const [pageSize, setPageSize] = useState(25)

  useEffect(() => {
    // Fetch dashboard stats from API
    fetch(`${API_BASE_URL}/api/v1/signals/performance`)
      .then((r) => r.json())
      .then((data) => {
        setStats({
          totalBuys: data.total_signals || 0,
          totalSells: data.closed_signals || 0,
          winRate: data.win_rate_pct || 0,
          totalSignals: data.total_signals || 0,
        })
        setLoading(false)
      })
      .catch((err) => {
        console.error('Failed to load stats:', err)
        setLoading(false)
      })
  }, [])

  useEffect(() => {
    // Fetch recent signals from API
    setSignalsLoading(true)
    fetch(`${API_BASE_URL}/api/v1/screener/signals?limit=200&min_score=70`)
      .then((r) => r.json())
      .then((data) => {
        const signals = Array.isArray(data) ? data : []
        setRecentSignals(
          signals.map((s: any) => ({
            ticker: s.ticker,
            type: s.signal_type === 'buy' ? 'BUY' : 'SELL',
            score: s.score,
            price: s.entry_price || 0,
            phase: s.phase || 2,
            time: s.signal_date ? new Date(s.signal_date).toLocaleDateString() : '',
          }))
        )
        setSignalsLoading(false)
      })
      .catch((err) => {
        console.error('Failed to load signals:', err)
        setSignalsLoading(false)
      })
  }, [])

  // Pagination
  const totalPages = Math.ceil(recentSignals.length / pageSize)
  const paginated = recentSignals.slice((currentPage - 1) * pageSize, currentPage * pageSize)

  const goToPage = (page: number) => {
    setCurrentPage(Math.max(1, Math.min(page, totalPages)))
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold">Market Overview</h1>
          <p className="text-terminal-muted">Real-time signal dashboard</p>
        </div>
        <div className="flex gap-2">
          <button className="px-4 py-2 rounded bg-terminal-header border border-terminal-border hover:bg-[#242a33] flex items-center gap-2">
            <Clock className="w-4 h-4" />
            <span className="text-sm">Refresh</span>
          </button>
          <button className="px-4 py-2 rounded bg-terminal-green/10 border border-terminal-green/30 text-terminal-green hover:bg-terminal-green/20 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4" />
            <span className="text-sm">All Clear</span>
          </button>
        </div>
      </div>

      {/* Stats Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm">Total Signals</CardTitle>
            <BarChart3 className="h-4 w-4 text-terminal-muted" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{stats.totalSignals}</div>
            <p className="text-xs text-terminal-muted">All time</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm">Buy Signals</CardTitle>
            <TrendingUp className="h-4 w-4 tv-green" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold tv-green">{stats.totalBuys}</div>
            <p className="text-xs text-terminal-muted">Active opportunities</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm">Sell Signals</CardTitle>
            <TrendingDown className="h-4 w-4 tv-red" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold tv-red">{stats.totalSells}</div>
            <p className="text-xs text-terminal-muted">Risk management</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm">Win Rate</CardTitle>
            <PieChart className="h-4 w-4 text-terminal-blue" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{stats.winRate}%</div>
            <p className="text-xs text-terminal-muted">Signal accuracy</p>
          </CardContent>
        </Card>
      </div>

      {/* Recent Signals Table */}
      <Card>
        <CardHeader>
          <CardTitle className="text-lg font-semibold">Recent Signals</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Button
                onClick={() => {
                  fetch('http://localhost:8001/api/v1/screener/signals?limit=200&min_score=70')
                    .then((r) => r.json())
                    .then((data) => {
                      const signals = Array.isArray(data) ? data : []
                      setRecentSignals(
                        signals.map((s: any) => ({
                          ticker: s.ticker,
                          type: s.signal_type === 'buy' ? 'BUY' : 'SELL',
                          score: s.score,
                          price: s.entry_price || 0,
                          phase: s.phase || 2,
                          time: s.signal_date ? new Date(s.signal_date).toLocaleDateString() : '',
                        }))
                      )
                    })
                }}
                size="sm"
              >
                <RefreshCw className="w-4 h-4 mr-1" /> Refresh
              </Button>
              <span className="text-xs text-terminal-muted">{recentSignals.length} signals</span>
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead>
                <tr className="border-b border-terminal-border">
                  <th className="pb-3 text-left text-xs font-medium text-terminal-muted">Ticker</th>
                  <th className="pb-3 text-left text-xs font-medium text-terminal-muted">Type</th>
                  <th className="pb-3 text-left text-xs font-medium text-terminal-muted">Score</th>
                  <th className="pb-3 text-left text-xs font-medium text-terminal-muted">Price</th>
                  <th className="pb-3 text-left text-xs font-medium text-terminal-muted">Phase</th>
                  <th className="pb-3 text-left text-xs font-medium text-terminal-muted">Time</th>
                </tr>
              </thead>
              <tbody>
                {signalsLoading ? (
                  <tr>
                    <td colSpan="6" className="py-10 text-center text-terminal-muted">
                      Loading signals...
                    </td>
                  </tr>
                ) : recentSignals.length === 0 ? (
                  <tr>
                    <td colSpan="6" className="py-10 text-center text-terminal-muted">
                      No signals found
                    </td>
                  </tr>
                ) : (
                  paginated.map((signal, idx) => (
                    <tr key={`${signal.ticker}-${signal.time}-${idx}`} className="border-b border-terminal-border/50 hover:bg-terminal-card/50 transition-colors">
                      <td className="py-3 font-mono text-sm font-semibold">{signal.ticker}</td>
                      <td className="py-3 text-sm">
                        {signal.type === 'BUY' ? (
                          <span className="tv-green font-medium">BUY</span>
                        ) : (
                          <span className="tv-red font-medium">SELL</span>
                        )}
                      </td>
                      <td className="py-3 text-sm">
                        <span className={getScoreColor(signal.score)}>{signal.score}</span>
                      </td>
                      <td className="py-3 text-sm font-mono">{formatPrice(signal.price)}</td>
                      <td className="py-3 text-sm text-terminal-muted">Phase {signal.phase}</td>
                      <td className="py-3 text-sm text-terminal-muted">{signal.time}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

            {/* Numbered Pagination */}
            {totalPages > 1 && (
              <div className="flex items-center justify-between mt-4 pt-4 border-t border-terminal-border">
                <div className="flex items-center gap-2">
                  <span className="text-xs text-terminal-muted">
                    Page {currentPage} of {totalPages} ({recentSignals.length} signals)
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
                  {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((p) => {
                    if (p > totalPages) return null
                    if ((p > 3 && p < totalPages - 2) && (p !== Math.floor(totalPages / 2))) return null
                    return (
                      <Button
                        key={p}
                        variant={currentPage === p ? 'default' : 'outline'}
                        size="sm"
                        onClick={() => goToPage(p)}
                        className={`w-8 h-8 text-xs ${currentPage === p ? 'bg-terminal-green/20 text-terminal-green border-terminal-green' : ''}`}
                      >
                        {p}
                      </Button>
                    )
                  })}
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
            {loading && (
              <div className="flex items-center justify-center py-20">
                <div className="flex flex-col items-center gap-2">
                  <div className="w-8 h-8 border-4 border-terminal-border border-t-[#2ecc71] rounded-full animate-spin"></div>
                  <p className="text-terminal-muted text-sm">Loading data...</p>
                </div>
              </div>
            )}
          </CardContent>
        </Card>
    </div>
  )
}
