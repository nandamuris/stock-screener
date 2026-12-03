import { useState, useEffect } from 'react'
import { Card, CardContent, CardHeader, CardTitle } from '../components/ui/card'
import { Button } from '../components/ui/button'
import { formatPrice, formatPercent } from '../utils'

interface PaperTrade {
  ticker: string
  entry_price: number
  entry_date: string
  stop_loss: number
  target: number
  shares: number
  position_value: number
  risk_dollar: number
  signal_score: number
  phase: number
  entry_reason: string
  exit_price?: number
  exit_date?: string
  exit_reason?: string
  exit_type?: string
  status: string
  pnl_dollar?: number
  pnl_pct?: number
  r_multiple?: number
  max_adverse_excursion?: number
  max_favorable_excursion?: number
}

interface Performance {
  total_trades: number
  closed_trades: number
  open_trades: number
  win_rate_pct?: number
  total_pnl_dollar?: number
  total_r_multiple?: number
  avg_r_per_trade?: number
  avg_win_dollar?: number
  avg_loss_dollar?: number
  profit_factor?: number
  gross_profit?: number
  gross_loss?: number
  best_trade?: any
  worst_trade?: any
}

export default function Portfolio() {
  const [positions, setPositions] = useState<PaperTrade[]>([])
  const [closedTrades, setClosedTrades] = useState<PaperTrade[]>([])
  const [performance, setPerformance] = useState<Performance | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    // Fetch open paper trades
    fetch('http://localhost:8001/api/v1/paper-trading/open-trades')
      .then((r) => r.json())
      .then((data: any[]) => {
        setPositions(Array.isArray(data) ? data : [])
      })
      .catch((err) => {
        console.error('Failed to load paper trades:', err)
      })

    // Fetch all trades for closed history
    fetch('http://localhost:8001/api/v1/paper-trading/trades')
      .then((r) => r.json())
      .then((data: any[]) => {
        const all = Array.isArray(data) ? data : []
        setClosedTrades(all.filter((t) => t.status === 'closed'))
      })
      .catch((err) => {
        console.error('Failed to load all trades:', err)
      })

    // Fetch performance metrics
    fetch('http://localhost:8001/api/v1/paper-trading/performance')
      .then((r) => r.json())
      .then((data: Performance) => {
        setPerformance(data)
        setLoading(false)
      })
      .catch((err) => {
        console.error('Failed to load performance:', err)
        setLoading(false)
      })
  }, [])

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold">Portfolio & Paper Trading</h1>
          <p className="text-[#8a919c]">Track virtual trades, P&L, and performance metrics</p>
        </div>
        <Button>Add Position</Button>
      </div>

      {/* Performance Metrics Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Total Return</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-1">
            <div className="text-2xl font-bold">
              {performance?.total_pnl_dollar !== undefined ? (
                <span className={performance.total_pnl_dollar >= 0 ? 'tv-green' : 'tv-red'}>
                  {performance.total_pnl_dollar >= 0 ? '+' : ''}${performance.total_pnl_dollar.toFixed(2)}
                </span>
              ) : '--'}
            </div>
            <div className="text-xs text-[#8a919c]">All closed trades</div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Win Rate</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-1">
            <div className="text-2xl font-bold">
              {performance?.win_rate_pct !== undefined ? `${performance.win_rate_pct.toFixed(1)}%` : '--'}
            </div>
            <div className="text-xs text-[#8a919c]">
              {performance?.closed_trades || 0} closed trades
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Profit Factor</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-1">
            <div className="text-2xl font-bold">
              {performance?.profit_factor !== undefined ? performance.profit_factor.toFixed(2) : '--'}
            </div>
            <div className="text-xs text-[#8a919c]">Gross profit / gross loss</div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Avg R Multiple</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-1">
            <div className="text-2xl font-bold">
              {performance?.avg_r_per_trade !== undefined ? `${performance.avg_r_per_trade.toFixed(2)}R` : '--'}
            </div>
            <div className="text-xs text-[#8a919c]">Average R per trade</div>
          </CardContent>
        </Card>
      </div>

      {/* Open Positions */}
      <Card>
        <CardHeader>
          <CardTitle className="text-lg font-semibold">Open Paper Trades ({positions.length})</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead>
                <tr className="border-b border-[#383d47]">
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">Ticker</th>
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">Entry</th>
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">Stop Loss</th>
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">Target</th>
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">Shares</th>
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">Position $</th>
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">Risk $</th>
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">Score</th>
                </tr>
              </thead>
              <tbody>
                {loading ? (
                  <tr>
                    <td colSpan="8" className="py-10 text-center text-[#8a919c]">
                      Loading...
                    </td>
                  </tr>
                ) : positions.length === 0 ? (
                  <tr>
                    <td colSpan="8" className="py-10 text-center text-[#8a919c]">
                      No open paper trades found
                    </td>
                  </tr>
                ) : (
                  positions.map((p) => (
                    <tr
                      key={p.ticker + p.entry_date}
                      className="border-b border-[#383d47]/50 hover:bg-[#161a22]/50 transition-colors"
                    >
                      <td className="py-3 font-mono text-sm font-semibold">{p.ticker}</td>
                      <td className="py-3 text-sm font-mono">{formatPrice(p.entry_price)}</td>
                      <td className="py-3 text-sm font-mono">{formatPrice(p.stop_loss)}</td>
                      <td className="py-3 text-sm font-mono">{formatPrice(p.target)}</td>
                      <td className="py-3 text-sm font-mono">{p.shares}</td>
                      <td className="py-3 text-sm font-mono">${p.position_value.toLocaleString()}</td>
                      <td className="py-3 text-sm font-mono">${p.risk_dollar.toLocaleString()}</td>
                      <td className="py-3 text-sm font-mono">{p.signal_score}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      {/* Closed Trades History */}
      <Card>
        <CardHeader>
          <CardTitle className="text-lg font-semibold">Closed Trade History ({closedTrades.length})</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead>
                <tr className="border-b border-[#383d47]">
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">Ticker</th>
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">Entry</th>
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">Exit</th>
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">P&L $</th>
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">P&L %</th>
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">R</th>
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">Exit Type</th>
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">Exit Date</th>
                  <th className="pb-3 text-left text-xs font-medium text-[#8a919c]">Score</th>
                </tr>
              </thead>
              <tbody>
                {closedTrades.length === 0 ? (
                  <tr>
                    <td colSpan="9" className="py-10 text-center text-[#8a919c]">
                      No closed trades yet
                    </td>
                  </tr>
                ) : (
                  [...closedTrades].reverse().map((t) => {
                    const pnl = t.pnl_dollar || 0
                    const pnlPct = t.pnl_pct || 0
                    const r = t.r_multiple || 0
                    const pnlColor = pnl >= 0 ? 'tv-green' : 'tv-red'
                    return (
                      <tr
                        key={t.trade_id || t.ticker + t.exit_date}
                        className="border-b border-[#383d47]/50 hover:bg-[#161a22]/50 transition-colors"
                      >
                        <td className="py-3 font-mono text-sm font-semibold">{t.ticker}</td>
                        <td className="py-3 text-sm font-mono">{formatPrice(t.entry_price)}</td>
                        <td className="py-3 text-sm font-mono">{formatPrice(t.exit_price || 0)}</td>
                        <td className="py-3 text-sm font-mono">
                          <span className={pnlColor}>
                            {pnl >= 0 ? '+' : ''}${pnl.toFixed(2)}
                          </span>
                        </td>
                        <td className="py-3 text-sm font-mono">
                          <span className={pnlColor}>
                            {pnlPct >= 0 ? '+' : ''}{pnlPct.toFixed(2)}%
                          </span>
                        </td>
                        <td className="py-3 text-sm font-mono">{r >= 0 ? '+' : ''}{r.toFixed(2)}R</td>
                        <td className="py-3 text-sm font-mono capitalize">
                          {t.exit_type || t.exit_reason || 'signal'}
                        </td>
                        <td className="py-3 text-sm font-mono">{t.exit_date || '—'}</td>
                        <td className="py-3 text-sm font-mono">{t.signal_score}</td>
                      </tr>
                    )
                  })
                )}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      {/* Performance Details */}
      {performance && performance.closed_trades > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-lg font-semibold">Performance Summary</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="p-3 bg-[#161a22]/50 rounded">
                <div className="text-xs text-[#8a919c]">Total Closed Trades</div>
                <div className="text-lg font-mono">{performance.total_trades}</div>
              </div>
              <div className="p-3 bg-[#161a22]/50 rounded">
                <div className="text-xs text-[#8a919c]">Open Trades</div>
                <div className="text-lg font-mono">{performance.open_trades}</div>
              </div>
              <div className="p-3 bg-[#161a22]/50 rounded">
                <div className="text-xs text-[#8a919c]">Avg Win</div>
                <div className="text-lg font-mono tv-green">
                  +${performance.avg_win_dollar?.toFixed(2) || 0}
                </div>
              </div>
              <div className="p-3 bg-[#161a22]/50 rounded">
                <div className="text-xs text-[#8a919c]">Avg Loss</div>
                <div className="text-lg font-mono tv-red">
                  ${performance.avg_loss_dollar?.toFixed(2) || 0}
                </div>
              </div>
              <div className="p-3 bg-[#161a22]/50 rounded">
                <div className="text-xs text-[#8a919c]">Gross Profit</div>
                <div className="text-lg font-mono tv-green">
                  +${performance.gross_profit?.toFixed(2) || 0}
                </div>
              </div>
              <div className="p-3 bg-[#161a22]/50 rounded">
                <div className="text-xs text-[#8a919c]">Gross Loss</div>
                <div className="text-lg font-mono tv-red">
                  -${performance.gross_loss?.toFixed(2) || 0}
                </div>
              </div>
            </div>

            {performance.best_trade && performance.worst_trade && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="p-3 bg-[#161a22]/50 rounded">
                  <div className="text-xs text-[#8a919c]">Best Trade</div>
                  <div className="text-lg font-mono tv-green">
                    {performance.best_trade.ticker} (+${performance.best_trade.pnl_dollar?.toFixed(2)})
                  </div>
                  <div className="text-xs text-[#8a919c]">{performance.best_trade.r_multiple}R</div>
                </div>
                <div className="p-3 bg-[#161a22]/50 rounded">
                  <div className="text-xs text-[#8a919c]">Worst Trade</div>
                  <div className="text-lg font-mono tv-red">
                    {performance.worst_trade.ticker} ({performance.worst_trade.pnl_dollar?.toFixed(2)})
                  </div>
                  <div className="text-xs text-[#8a919c]">{performance.worst_trade.r_multiple}R</div>
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  )
}
