import { useState, useEffect } from 'react'
import {
  Activity,
  Clock,
  AlertCircle,
  CheckCircle2,
  RefreshCw,
  TrendingUp,
  TrendingDown,
} from 'lucide-react'
import { Card, CardContent, CardHeader, CardTitle } from '../components/ui/card'
import { Button } from '../components/ui/button'
import { Input } from '../components/ui/input'
import { formatPrice, formatPercent, getScoreColor, API_BASE_URL } from '../utils'

interface SignalHistory {
  id: number
  ticker: string
  signal_type: string
  score: number
  entry_price: number
  stop_loss: number
  target_price: number
  signal_date: string
  status: string
  return_pct: number | null
  acknowledged: boolean
}

export default function Signals() {
  const [signals, setSignals] = useState<SignalHistory[]>([])
  const [loading, setLoading] = useState(true)
  const [statusFilter, setStatusFilter] = useState('all')

  useEffect(() => {
    loadSignals()
  }, [])

  async function loadSignals() {
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/signals/history?limit=100`)
      const data = await res.json()
      setSignals(Array.isArray(data) ? data : [])
    } catch (err) {
      console.error('Failed to load signal history:', err)
      // Demo data
      setSignals([
        {
          id: 1, ticker: 'AAPL', signal_type: 'buy', score: 88,
          entry_price: 224.50, stop_loss: 212.00, target_price: 255.00,
          signal_date: new Date().toISOString(), status: 'open',
          return_pct: null, acknowledged: false,
        },
        {
          id: 2, ticker: 'NVDA', signal_type: 'buy', score: 85,
          entry_price: 138.20, stop_loss: 128.00, target_price: 165.00,
          signal_date: new Date(Date.now() - 86400000).toISOString(),
          status: 'closed', return_pct: 12.5, acknowledged: true,
        },
        {
          id: 3, ticker: 'TSLA', signal_type: 'sell', score: 82,
          entry_price: 245.30, stop_loss: 252.00, target_price: 220.00,
          signal_date: new Date(Date.now() - 172800000).toISOString(),
          status: 'open', return_pct: null, acknowledged: false,
        },
      ])
    } finally {
      setLoading(false)
    }
  }

  const filtered = signals.filter((s) =>
    statusFilter === 'all' || s.status === statusFilter
  )

  const statusFilters: [string, string][] = [
    ['all', 'All'],
    ['open', 'Open'],
    ['closed', 'Closed'],
  ]

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold">Signal History</h1>
          <p className="text-[#8a919c]">Track signal performance and outcomes</p>
        </div>
        <Button onClick={loadSignals} size="sm">
          <RefreshCw className="w-4 h-4 mr-1" /> Refresh
        </Button>
      </div>

      {/* Status Filter */}
      <div className="flex gap-2">
        {statusFilters.map(([value, label]) => (
          <Button
            key={value}
            onClick={() => setStatusFilter(value)}
            variant={statusFilter === value ? 'default' : 'outline'}
            size="sm"
          >
            {label}
          </Button>
        ))}
      </div>

      {/* Table */}
      <Card>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead>
                <tr className="border-b border-[#383d47]">
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">Ticker</th>
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">Type</th>
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">Score</th>
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">Entry</th>
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">Stop</th>
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">Target</th>
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">Return</th>
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">Status</th>
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">Date</th>
                </tr>
              </thead>
              <tbody>
                {loading ? (
                  <tr>
                    <td colSpan="9" className="py-10 text-center text-[#8a919c]">
                      Loading signals...
                    </td>
                  </tr>
                ) : filtered.length === 0 ? (
                  <tr>
                    <td colSpan="9" className="py-10 text-center text-[#8a919c]">
                      No signals found
                    </td>
                  </tr>
                ) : (
                  filtered.map((s) => {
                    const returnColor =
                      s.return_pct !== null && s.return_pct > 0 ? 'tv-green' : 'tv-red'
                    return (
                      <tr
                        key={s.id}
                        className="border-b border-[#383d47]/50 hover:bg-[#161a22]/50 transition-colors"
                      >
                        <td className="py-3 font-mono text-sm font-semibold">{s.ticker}</td>
                        <td className="py-3 text-sm">
                          {s.signal_type === 'buy' ? (
                            <span className="tv-green">BUY</span>
                          ) : (
                            <span className="tv-red">SELL</span>
                          )}
                        </td>
                        <td className="py-3 text-sm font-mono">
                          <span className={getScoreColor(s.score)}>{s.score}</span>
                        </td>
                        <td className="py-3 text-sm font-mono">{formatPrice(s.entry_price)}</td>
                        <td className="py-3 text-sm font-mono">{formatPrice(s.stop_loss)}</td>
                        <td className="py-3 text-sm font-mono">{formatPrice(s.target_price)}</td>
                        <td className="py-3 text-sm font-mono">
                          {s.return_pct !== null ? (
                            <span className={returnColor}>
                              {s.return_pct > 0 ? '+' : ''}{s.return_pct.toFixed(2)}%
                            </span>
                          ) : (
                            <span className="text-[#8a919c]">—</span>
                          )}
                        </td>
                        <td className="py-3 text-sm">
                          {s.status === 'open' ? (
                            <span className="tv-yellow">OPEN</span>
                          ) : (
                            <span className="tv-green">CLOSED</span>
                          )}
                        </td>
                        <td className="py-3 text-sm text-[#8a919c] font-mono">
                          {new Date(s.signal_date).toLocaleDateString()}
                        </td>
                      </tr>
                    )
                  })
                )}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      {/* Performance Summary */}
      <Card>
        <CardHeader>
          <CardTitle className="text-lg font-semibold">Performance Summary</CardTitle>
        </CardHeader>
        <CardContent className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <div className="p-4 bg-[#161a22] rounded-lg border border-[#383d47]">
            <div className="text-xs text-[#8a919c] mb-1">Total Signals</div>
            <div className="text-2xl font-bold">{signals.length}</div>
          </div>
          <div className="p-4 bg-[#161a22] rounded-lg border border-[#383d47]">
            <div className="text-xs text-[#8a919c] mb-1">Open Signals</div>
            <div className="text-2xl font-bold tv-yellow">
              {signals.filter((s) => s.status === 'open').length}
            </div>
          </div>
          <div className="p-4 bg-[#161a22] rounded-lg border border-[#383d47]">
            <div className="text-xs text-[#8a919c] mb-1">Closed Signals</div>
            <div className="text-2xl font-bold tv-green">
              {signals.filter((s) => s.status === 'closed').length}
            </div>
          </div>
          <div className="p-4 bg-[#161a22] rounded-lg border border-[#383d47]">
            <div className="text-xs text-[#8a919c] mb-1">Win Rate</div>
            <div className="text-2xl font-bold tv-blue">
              {signals.length > 0
                ? (
                  signals.filter(
                    (s) => s.return_pct !== null && s.return_pct > 0
                  ).length /
                  signals.filter((s) => s.return_pct !== null).length
                ) * 100
                : 0
              }.0%
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}