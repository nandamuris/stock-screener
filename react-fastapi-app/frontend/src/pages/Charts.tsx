import { useState, useEffect, useRef, useCallback } from 'react'
import {
  createChart,
  ColorType,
  IChartApi,
  ISeriesApi,
  SeriesMarker,
  CrosshairMode,
} from 'lightweight-charts'
import {
  Search,
  RefreshCw,
  Maximize,
  Crosshair,
  CheckCircle,
  AlertCircle,
  Settings,
  Eye,
  EyeOff,
  ChevronDown,
  ChartBarIncreasing,
  ChartCandlestick,
  ChartLine,
  AreaChart,
  BarChart2,
  LayoutDashboard,
  ChevronUp,
  Minus,
  Square,
  Type,
  ArrowUpRight,
  ArrowDownRight,
  Eraser,
  Undo2,
  Redo2,
  Magnet,
  Ruler,
  Text,
  Shapes,
  TrendingUp,
  TrendingDown,
} from 'lucide-react'
import { Card, CardContent, CardHeader, CardTitle } from '../components/ui/card'
import { Button } from '../components/ui/button'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../components/ui/select'
import { Checkbox } from '../components/ui/checkbox'
import { Separator } from '../components/ui/separator'
import { API_BASE_URL } from '../utils'

interface SignalMarker {
  time: string
  position: 'aboveBar' | 'belowBar'
  color: string
  shape: 'circle' | 'arrowDown' | 'arrowUp' | 'flag'
  text: string
}

type ChartType = 'Candlestick' | 'Bar' | 'Line' | 'Area' | 'HollowCandles' | 'HeikinAshi'
type Timeframe = '1D' | '1W' | '1M' | '3M' | '6M' | 'YTD' | '1Y' | '5Y' | 'ALL'

interface IndicatorConfig {
  sma: { enabled: boolean; periods: number[]; colors: string[] }
  ema: { enabled: boolean; periods: number[]; colors: string[] }
  bollinger: { enabled: boolean; period: number; mult: number; color: string }
  vwap: { enabled: boolean; color: string }
  rsi: { enabled: boolean; period: number; overbought: number; oversold: number }
  macd: { enabled: boolean; fast: number; slow: number; signal: number }
  volume: { enabled: boolean }
}

const DEFAULT_INDICATORS: IndicatorConfig = {
  sma: { enabled: true, periods: [20, 50, 200], colors: ['#ff6b6b', '#4ecdc4', '#ffe66d'] },
  ema: { enabled: false, periods: [9, 21, 50], colors: ['#ff9f1c', '#6bcb77', '#4d96ff'] },
  bollinger: { enabled: false, period: 20, mult: 2, color: '#a855f7' },
  vwap: { enabled: false, color: '#ffffff' },
  rsi: { enabled: false, period: 14, overbought: 70, oversold: 30 },
  macd: { enabled: false, fast: 12, slow: 26, signal: 9 },
  volume: { enabled: true },
}

const TIMEFRAMES: { value: Timeframe; label: string; days: number; interval?: string; intraday?: boolean }[] = [
  // Intraday
  { value: '1m', label: '1m', days: 1, interval: '1m', intraday: true },
  { value: '5m', label: '5m', days: 1, interval: '5m', intraday: true },
  { value: '15m', label: '15m', days: 1, interval: '15m', intraday: true },
  { value: '30m', label: '30m', days: 1, interval: '30m', intraday: true },
  { value: '1h', label: '1h', days: 1, interval: '1h', intraday: true },
  // Daily
  { value: '1D', label: '1D', days: 1, interval: '1d' },
  { value: '1W', label: '1W', days: 7, interval: '1d' },
  { value: '1M', label: '1M', days: 30, interval: '1d' },
  { value: '3M', label: '3M', days: 90, interval: '1d' },
  { value: '6M', label: '6M', days: 180, interval: '1d' },
  { value: 'YTD', label: 'YTD', days: 0, interval: '1d' }, // special
  { value: '1Y', label: '1Y', days: 365, interval: '1d' },
  { value: '5Y', label: '5Y', days: 1825, interval: '1d' },
  { value: 'ALL', label: 'ALL', days: 0, interval: '1d' }, // special
]

const CHART_TYPES: { value: ChartType; label: string; icon: any }[] = [
  { value: 'Candlestick', label: 'Candles', icon: ChartCandlestick },
  { value: 'HollowCandles', label: 'Hollow', icon: ChartCandlestick },
  { value: 'HeikinAshi', label: 'Heikin', icon: ChartCandlestick },
  { value: 'Bar', label: 'Bars', icon: BarChart2 },
  { value: 'Line', label: 'Line', icon: ChartLine },
  { value: 'Area', label: 'Area', icon: AreaChart },
]

export default function Charts() {
  const [ticker, setTicker] = useState('AAPL')
  const [chart, setChart] = useState<any>(null)
  const [mainSeries, setMainSeries] = useState<any>(null)
  const [volumeSeries, setVolumeSeries] = useState<any>(null)
  const [loading, setLoading] = useState(false)
  const [signals, setSignals] = useState<any[]>([])
  const [timeframe, setTimeframe] = useState<Timeframe>('1D')
  const [chartType, setChartType] = useState<ChartType>('Candlestick')
  const [showIndicators, setShowIndicators] = useState(true)
  const [indicators, setIndicators] = useState<IndicatorConfig>(DEFAULT_INDICATORS)
  const [showVolume, setShowVolume] = useState(true)
  const [showSignals, setShowSignals] = useState(true)
  const [crosshairMode, setCrosshairMode] = useState<CrosshairMode>(CrosshairMode.Normal)
  const [showGrid, setShowGrid] = useState(true)
  const [scaleMode, setScaleMode] = useState<'regular' | 'log' | 'percentage'>('regular')
  const [theme, setTheme] = useState<'dark' | 'light'>('dark')
  const [indicatorPanelOpen, setIndicatorPanelOpen] = useState(false)
  const [drawings, setDrawings] = useState<any[]>([])
  const [drawingTool, setDrawingTool] = useState<string | null>(null)
  const [drawingStart, setDrawingStart] = useState<{ time: string; price: number } | null>(null)
  const [magnetMode, setMagnetMode] = useState(false)

  const chartContainerRef = useRef<HTMLDivElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const chartRef = useRef<any>(null)
  const mainSeriesRef = useRef<any>(null)
  const volumeSeriesRef = useRef<any>(null)
  const indicatorSeriesRefs = useRef<any[]>([])

  // ---- Chart initialization ----
  useEffect(() => {
    if (!chartContainerRef.current) return

    const chartInstance = createChart(chartContainerRef.current, {
      layout: {
        background: { type: ColorType.Solid, color: theme === 'dark' ? '#0e1117' : '#ffffff' },
        textColor: theme === 'dark' ? '#d1d4dc' : '#1e222d',
        fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
        fontSize: 11,
      },
      grid: {
        vertLines: { color: theme === 'dark' ? '#2a2e39' : '#e8ecf1', visible: showGrid },
        horzLines: { color: theme === 'dark' ? '#2a2e39' : '#e8ecf1', visible: showGrid },
      },
      width: chartContainerRef.current.clientWidth,
      height: 500,
      rightPriceScale: {
        borderColor: theme === 'dark' ? '#2a2e39' : '#e8ecf1',
        scaleMargins: { top: 0.1, bottom: 0.1 },
        mode: scaleMode === 'log' ? 1 : scaleMode === 'percentage' ? 2 : 0,
      },
      timeScale: {
        borderColor: theme === 'dark' ? '#2a2e39' : '#e8ecf1',
        timeVisible: true,
        secondsVisible: false,
        fixLeftEdge: true,
        fixRightEdge: true,
      },
      crosshair: {
        mode: crosshairMode,
        vertLine: {
          color: theme === 'dark' ? '#787b86' : '#9598a1',
          style: 1,
          width: 1,
          labelBackgroundColor: '#4c525e',
        },
        horzLine: {
          color: theme === 'dark' ? '#787b86' : '#9598a1',
          style: 1,
          width: 1,
          labelBackgroundColor: '#4c525e',
        },
      },
      handleScale: {
        axisPressedMouseMove: {
          time: true,
          price: true,
        },
        axisDoubleClickReset: true,
      },
      handleScroll: {
        horzTouchDrag: true,
        vertTouchDrag: true,
        mouseWheel: true,
        pressedMouseMove: true,
      },
      localization: {
        locale: 'en-US',
        dateFormat: 'MMM dd, yyyy',
      },
    })

    chartRef.current = chartInstance

    // Main price series - use addCandlestickSeries for v4 API
    const mainSeriesInstance = chartInstance.addCandlestickSeries({
      upColor: '#2ecc71',
      downColor: '#e74c3c',
      borderUpColor: '#2ecc71',
      borderDownColor: '#e74c3c',
      wickUpColor: '#2ecc71',
      wickDownColor: '#e74c3c',
      lastValueVisible: true,
      priceLineVisible: true,
      priceLineWidth: 1,
      priceLineColor: '#ffffff',
      priceFormat: {
        type: 'price',
        precision: 2,
        minMove: 0.01,
      },
    })

    mainSeriesRef.current = mainSeriesInstance
    setMainSeries(mainSeriesInstance)

    // Volume series (separate pane)
    const volumeSeriesInstance = chartInstance.addHistogramSeries({
      color: '#26a69a',
      colorFunction: (open: number, close: number) => close >= open ? '#2ecc71' : '#e74c3c',
      priceFormat: {
        type: 'volume',
        precision: 0,
      },
      priceScaleId: 'volume',
      base: 0,
    })
    volumeSeriesRef.current = volumeSeriesInstance
    setVolumeSeries(volumeSeriesInstance)

    // Configure volume price scale
    chartInstance.priceScale('volume').applyOptions({
      scaleMargins: { top: 0.7, bottom: 0 },
      visible: showVolume,
      borderVisible: false,
    })

    // Main price scale
    chartInstance.priceScale('right').applyOptions({
      visible: true,
      borderVisible: true,
    })

    chartRef.current = chartInstance
    setChart(chartInstance)

    // Load initial data
    loadCandleData(ticker, timeframe)

    // Crosshair sync for crosshair mode
    const handleCrosshairMove = (param: any) => {
      if (param.time) {
        // Could sync with other charts here
      }
    }
    chartInstance.subscribeCrosshairMove(handleCrosshairMove)

    // Canvas rendering for drawings
    const renderDrawings = () => {
      const canvas = canvasRef.current
      const chart = chartRef.current
      if (!canvas || !chart) return

      const ctx = canvas.getContext('2d')
      if (!ctx) return

      const dpr = window.devicePixelRatio || 1
      const rect = chartContainerRef.current?.getBoundingClientRect()
      if (!rect) return

      // Set canvas size
      canvas.width = rect.width * dpr
      canvas.height = rect.height * dpr
      canvas.style.width = rect.width + 'px'
      canvas.style.height = rect.height + 'px'
      ctx.scale(dpr, dpr)

      ctx.clearRect(0, 0, rect.width, rect.height)

      if (!chartRef.current) return

      const timeScale = chart.timeScale()
      const priceScale = chart.priceScale('right')

      drawings.forEach(drawing => {
        const startX = timeScale.timeToCoordinate(drawing.startTime)
        const startY = chart.priceScale('right').priceToCoordinate(drawing.startPrice)
        const endX = timeScale.timeToCoordinate(drawing.endTime)
        const endY = chart.priceScale('right').priceToCoordinate(drawing.endPrice)

        if (startX === null || startY === null || endX === null || endY === null) return

        ctx.strokeStyle = drawing.color || '#2ecc71'
        ctx.lineWidth = drawing.lineWidth || 2
        ctx.setLineDash(drawing.lineStyle === 2 ? [5, 5] : drawing.lineStyle === 1 ? [10, 5] : [])

        ctx.beginPath()

        switch (drawing.type) {
          case 'trendline':
            ctx.moveTo(startX, startY)
            ctx.lineTo(endX, endY)
            ctx.stroke()
            break
          case 'horizontal':
            ctx.moveTo(0, startY)
            ctx.lineTo(rect.width, startY)
            ctx.stroke()
            break
          case 'vertical':
            ctx.moveTo(startX, 0)
            ctx.lineTo(startX, rect.height)
            ctx.stroke()
            break
          case 'rectangle':
            ctx.strokeRect(
              Math.min(startX, endX),
              Math.min(startY, endY),
              Math.abs(endX - startX),
              Math.abs(endY - startY)
            )
            break
          case 'arrow_up':
          case 'arrow_down':
            ctx.moveTo(startX, startY)
            ctx.lineTo(endX, endY)
            ctx.stroke()
            // Arrowhead
            const angle = Math.atan2(endY - startY, endX - startX)
            const headlen = 10
            ctx.beginPath()
            ctx.moveTo(endX, endY)
            ctx.lineTo(endX - headlen * Math.cos(angle - Math.PI / 6), endY - headlen * Math.sin(angle - Math.PI / 6))
            ctx.moveTo(endX, endY)
            ctx.lineTo(endX - headlen * Math.cos(angle + Math.PI / 6), endY - headlen * Math.sin(angle + Math.PI / 6))
            ctx.stroke()
            break
          case 'channel':
            // Draw two parallel lines
            const slope = (endY - startY) / (endX - startX)
            const perpDist = 50 // pixels
            const perpX = perpDist / Math.sqrt(1 + slope * slope)
            const perpY = slope * perpX
            ctx.moveTo(startX, startY)
            ctx.lineTo(endX, endY)
            ctx.stroke()
            ctx.beginPath()
            ctx.moveTo(startX + perpX, startY + perpY)
            ctx.lineTo(endX + perpX, endY + perpY)
            ctx.stroke()
            break
        }

        // Draw text if present
        if (drawing.text) {
          ctx.fillStyle = drawing.color || '#2ecc71'
          ctx.font = `${drawing.fontSize || 12}px Arial`
          ctx.fillText(drawing.text, (startX + endX) / 2, (startY + endY) / 2)
        }
      })
    }

    // Re-render drawings when data/chart changes
    renderDrawings()

    // Handle resize
    const handleResize = () => {
      if (chartContainerRef.current) {
        chartInstance.applyOptions({
          width: chartContainerRef.current.clientWidth,
          height: chartContainerRef.current.clientHeight,
        })
      }
      renderDrawings()
    }
    window.addEventListener('resize', handleResize)

    return () => {
      chartInstance.unsubscribeCrosshairMove(handleCrosshairMove)
      window.removeEventListener('resize', handleResize)
      chartInstance.remove()
    }
  }, [theme, showGrid, showVolume, scaleMode, crosshairMode, drawings, chartType])

  // ---- Data loading ----
  const loadCandleData = useCallback(async (ticker: string, tf: Timeframe) => {
    if (!mainSeriesRef.current) return
    setLoading(true)
    try {
      const tfConfig = TIMEFRAMES.find(t => t.value === tf)
      const days = tfConfig?.days || 252
      const interval = tfConfig?.interval || '1d'
      const isIntraday = tfConfig?.intraday || false

      // For intraday, use appropriate endpoint
      let url = `${API_BASE_URL}/api/v1/charts/${ticker}/candles?timeframe=${interval}&days=${days}`
      if (isIntraday) {
        url = `${API_BASE_URL}/api/v1/charts/${ticker}/candles?timeframe=${interval}&days=${days}&intraday=true`
      }

      const res = await fetch(url)
      const data = await res.json()

      if (mainSeriesRef.current && data.data) {
        const candleData = data.data.map((d: any) => ({
          time: d.date,
          open: d.open,
          high: d.high,
          low: d.low,
          close: d.close,
        }))
        mainSeriesRef.current.setData(candleData)
      }

      // Volume data
      if (volumeSeriesRef.current && data.data) {
        const volumeData = data.data.map((d: any) => ({
          time: d.date,
          value: d.volume || 0,
          color: d.close >= d.open ? '#2ecc71' : '#e74c3c',
        }))
        volumeSeriesRef.current.setData(volumeData)
      }

      // Load signals (historical and current)
      await loadSignals(ticker)
    } catch (err) {
      console.error('Failed to load chart data:', err)
    } finally {
      setLoading(false)
    }
  }, [])

  const loadSignals = useCallback(async (ticker: string) => {
    try {
      // Fetch both open and historical (closed) signals
      const res = await fetch(
        `${API_BASE_URL}/api/v1/screener/signals?ticker=${ticker}&limit=200`
      )
      const data = await res.json()

      // Open signals - bright markers
      const openMarkers = data
        .filter((s: any) => s.status === 'open')
        .map((s: any) => ({
          time: s.signal_date,
          position: s.signal_type === 'buy' ? 'belowBar' : 'aboveBar',
          color: s.signal_type === 'buy' ? '#2ecc71' : '#e74c3c',
          shape: s.signal_type === 'buy' ? 'arrowUp' : 'arrowDown',
          text: `${s.signal_type.toUpperCase()} ${s.score}`,
        }))

      // Closed signals - dimmer markers with outcome
      const closedMarkers = data
        .filter((s: any) => s.status === 'closed')
        .map((s: any) => ({
          time: s.signal_date,
          position: s.signal_type === 'buy' ? 'belowBar' : 'aboveBar',
          color: s.signal_type === 'buy' ? '#27ae60' : '#c0392b', // dimmer colors
          shape: s.signal_type === 'buy' ? 'arrowUp' : 'arrowDown',
          text: `${s.signal_type.toUpperCase()} ${s.score} (${s.return_pct ? s.return_pct.toFixed(1) + '%' : 'closed'})`,
        }))

      const allMarkers = [...openMarkers, ...closedMarkers]

      if (mainSeriesRef.current && showSignals) {
        mainSeriesRef.current.setMarkers(allMarkers)
      }
    } catch (err) {
      console.error('Failed to load signals:', err)
    }
  }, [showSignals])

  // Load data when ticker or timeframe changes
  useEffect(() => {
    if (mainSeriesRef.current) {
      loadCandleData(ticker, timeframe)
    }
  }, [ticker, timeframe])

  // ---- Chart type switching ----
  const switchChartType = useCallback((type: ChartType) => {
    if (!chartRef.current || !mainSeriesRef.current) return

    // Remove old series
    chartRef.current.removeSeries(mainSeriesRef.current)

    // Add new series using v4 API
    let newSeries: any
    const seriesOptions: any = {
      upColor: '#2ecc71',
      downColor: '#e74c3c',
      borderUpColor: '#2ecc71',
      borderDownColor: '#e74c3c',
      wickUpColor: '#2ecc71',
      wickDownColor: '#e74c3c',
      lastValueVisible: true,
      priceLineVisible: true,
    }

    if (type === 'Line') {
      newSeries = chartRef.current.addLineSeries({ ...seriesOptions, color: '#2962ff', lineWidth: 2 })
    } else if (type === 'Area') {
      newSeries = chartRef.current.addAreaSeries({
        ...seriesOptions,
        topColor: 'rgba(46, 204, 113, 0.4)',
        bottomColor: 'rgba(231, 76, 60, 0)',
        lineColor: '#2962ff',
        lineWidth: 2,
      })
    } else if (type === 'Bar') {
      newSeries = chartRef.current.addBarSeries(seriesOptions)
    } else if (type === 'HollowCandles') {
      newSeries = chartRef.current.addHollowCandlestickSeries(seriesOptions)
    } else if (type === 'HeikinAshi') {
      newSeries = chartRef.current.addHeikinAshiSeries(seriesOptions)
    } else {
      newSeries = chartRef.current.addCandlestickSeries(seriesOptions)
    }

    mainSeriesRef.current = newSeries

    // Reload data
    loadCandleData(ticker, timeframe)
    setChartType(type)
  }, [ticker, timeframe])

  // ---- Indicator calculations ----
  const calculateSMA = (data: any[], period: number) => {
    const result: any[] = []
    for (let i = 0; i < data.length; i++) {
      if (i >= period - 1) {
        const sum = data.slice(i - period + 1, i + 1).reduce((sum, d) => sum + d.close, 0)
        result.push({ time: data[i].time, value: sum / period })
      }
    }
    return result
  }

  const calculateEMA = (data: any[], period: number) => {
    const result: any[] = []
    const k = 2 / (period + 1)
    let ema = data[0]?.close
    for (let i = 0; i < data.length; i++) {
      if (i === 0) ema = data[i].close
      else ema = data[i].close * k + ema * (1 - k)
      result.push({ time: data[i].time, value: ema })
    }
    return result
  }

  const calculateBollinger = (data: any[], period: number, mult: number) => {
    const upper: any[] = []
    const lower: any[] = []
    const basis: any[] = []
    for (let i = 0; i < data.length; i++) {
      if (i >= period - 1) {
        const slice = data.slice(i - period + 1, i + 1)
        const sum = slice.reduce((s, d) => s + d.close, 0)
        const mean = sum / period
        const variance = slice.reduce((s, d) => s + Math.pow(d.close - mean, 2), 0) / period
        const std = Math.sqrt(variance)
        basis.push({ time: data[i].time, value: mean })
        upper.push({ time: data[i].time, value: mean + mult * std })
        lower.push({ time: data[i].time, value: mean - mult * std })
      }
    }
    return { upper, basis, lower }
  }

  const calculateVWAP = (data: any[]) => {
    let cumVolume = 0
    let cumPV = 0
    return data.map(d => {
      cumVolume += d.volume || 0
      cumPV += (d.close * (d.volume || 0))
      return { time: d.time, value: cumVolume > 0 ? cumPV / cumVolume : d.close }
    })
  }

  const updateIndicators = useCallback((newIndicators: IndicatorConfig) => {
    setIndicators(newIndicators)
    // Remove old indicator series
    indicatorSeriesRefs.current.forEach(s => chartRef.current?.removeSeries(s))
    indicatorSeriesRefs.current = []

    if (!chartRef.current || !mainSeriesRef.current) return

    // Get main series data for calculations
    const mainData = mainSeriesRef.current._data || []

    // SMA
    if (newIndicators.sma.enabled) {
      newIndicators.sma.periods.forEach((period, idx) => {
        const smaData = calculateSMA(mainData, period)
        const smaSeries = chartRef.current!.addLineSeries({
          color: newIndicators.sma.colors[idx],
          lineWidth: 1.5,
          priceScaleId: 'right',
          lastValueVisible: false,
        })
        smaSeries.setData(smaData)
        indicatorSeriesRefs.current.push(smaSeries)
      })
    }

    // EMA
    if (newIndicators.ema.enabled) {
      newIndicators.ema.periods.forEach((period, idx) => {
        const emaData = calculateEMA(mainData, period)
        const emaSeries = chartRef.current!.addLineSeries({
          color: newIndicators.ema.colors[idx],
          lineWidth: 1.5,
          priceScaleId: 'right',
          lastValueVisible: false,
        })
        emaSeries.setData(emaData)
        indicatorSeriesRefs.current.push(emaSeries)
      })
    }

    // Bollinger Bands
    if (newIndicators.bollinger.enabled) {
      const { upper, basis, lower } = calculateBollinger(mainData, newIndicators.bollinger.period, newIndicators.bollinger.mult)
      const upperSeries = chartRef.current!.addLineSeries({ color: newIndicators.bollinger.color, lineWidth: 1, lineStyle: 2 })
      const basisSeries = chartRef.current!.addLineSeries({ color: newIndicators.bollinger.color, lineWidth: 1 })
      const lowerSeries = chartRef.current!.addLineSeries({ color: newIndicators.bollinger.color, lineWidth: 1, lineStyle: 2 })
      upperSeries.setData(upper)
      basisSeries.setData(basis)
      lowerSeries.setData(lower)
      indicatorSeriesRefs.current.push(upperSeries, basisSeries, lowerSeries)
    }

    // VWAP
    if (newIndicators.vwap.enabled) {
      const vwapData = calculateVWAP(mainSeriesRef.current._data || [])
      const vwapSeries = chartRef.current!.addLineSeries({ color: newIndicators.vwap.color, lineWidth: 2 })
      vwapSeries.setData(vwapData)
      indicatorSeriesRefs.current.push(vwapSeries)
    }
  }, [])

  // ---- Drawings (with history for undo/redo) ----
  const [drawingHistory, setDrawingHistory] = useState<any[][]>([])
  const [historyIndex, setHistoryIndex] = useState(-1)

  const saveToHistory = useCallback(() => {
    const newHistory = drawingHistory.slice(0, historyIndex + 1)
    newHistory.push([...drawings])
    setDrawingHistory(newHistory)
    setHistoryIndex(newHistory.length - 1)
  }, [drawingHistory, historyIndex, drawings])

  const addDrawing = useCallback((drawing: any) => {
    setDrawings(prev => [...prev, { ...drawing, id: Date.now() }])
  }, [])

  const removeDrawing = useCallback((id: number) => {
    setDrawings(prev => prev.filter(d => d.id !== id))
  }, [])

  const clearDrawings = useCallback(() => {
    setDrawings([])
  }, [])

  const handleUndo = useCallback(() => {
    if (historyIndex > 0) {
      const newIndex = historyIndex - 1
      setDrawings([...drawingHistory[newIndex]])
      setHistoryIndex(newIndex)
    }
  }, [drawingHistory, historyIndex])

  const handleRedo = useCallback(() => {
    if (historyIndex < drawingHistory.length - 1) {
      const newIndex = historyIndex + 1
      setDrawings([...drawingHistory[newIndex]])
      setHistoryIndex(newIndex)
    }
  }, [drawingHistory, historyIndex])

  const saveDrawingToHistory = useCallback(() => {
    saveToHistory()
  }, [saveToHistory])

  // ---- Mouse interaction for drawing ----
  const [isDrawing, setIsDrawing] = useState(false)
  const [currentDrawing, setCurrentDrawing] = useState<any>(null)

  const handleMouseDown = useCallback((e: React.MouseEvent) => {
    if (!drawingTool || !chartRef.current || !mainSeriesRef.current) return

    const chart = chartRef.current
    const coords = chart.chartWidget().contentBox()
    const x = e.clientX - coords.left
    const y = e.clientY - coords.top

    const timeScale = chart.timeScale()
    const priceScale = chart.priceScale('right')

    const time = timeScale.coordinateToTime(x)
    const price = priceScale.coordinateToLogical(y)

    if (!time || price === null) return

    const timeStr = typeof time === 'object' ? time.businessDay || time.timestamp : time

    setIsDrawing(true)
    setDrawingStart({ time: timeStr, price })

    // Create initial drawing
    const newDrawing = {
      id: Date.now(),
      type: drawingTool,
      startTime: timeStr,
      startPrice: price,
      endTime: timeStr,
      endPrice: price,
      color: '#2ecc71',
      lineWidth: 2,
      lineStyle: 0,
      text: '',
      fontSize: 12,
    }

    setCurrentDrawing(newDrawing)
    setIsDrawing(true)
  }, [drawingTool])

  const handleMouseMove = useCallback((e: React.MouseEvent) => {
    if (!isDrawing || !drawingStart || !chartRef.current || !mainSeriesRef.current) return

    const chart = chartRef.current
    const coords = chart.chartWidget().contentBox()
    const x = e.clientX - coords.left
    const y = e.clientY - coords.top

    const timeScale = chart.timeScale()
    const priceScale = chart.priceScale('right')

    const time = timeScale.coordinateToTime(x)
    const price = priceScale.coordinateToLogical(y)

    if (!time || price === null) return

    const timeStr = typeof time === 'object' ? time.businessDay || time.timestamp : time

    // Update current drawing
    setCurrentDrawing(prev => {
      if (!prev) return prev
      return {
        ...prev,
        endTime: typeof time === 'object' ? time.businessDay || time.timestamp : time,
        endPrice: price,
      }
    })
  }, [])

  const handleMouseUp = useCallback(() => {
    if (!isDrawing || !currentDrawing || !chartRef.current) return

    // Add completed drawing to list
    setDrawings(prev => [...prev, { ...currentDrawing, id: Date.now() }])
    setIsDrawing(false)
    setCurrentDrawing(null)
    setDrawingStart(null)
    setDrawingTool(null) // Reset tool after drawing
  }, [])

  // Attach mouse events to chart container
  useEffect(() => {
    const container = chartContainerRef.current
    if (!container) return

    container.addEventListener('mousedown', handleMouseDown)
    window.addEventListener('mousemove', handleMouseMove)
    window.addEventListener('mouseup', handleMouseUp)

    return () => {
      container.removeEventListener('mousedown', handleMouseDown)
      window.removeEventListener('mousemove', handleMouseMove)
      window.removeEventListener('mouseup', handleMouseUp)
    }
  }, [handleMouseDown, handleMouseMove, handleMouseUp])

  // ---- Timeframe change ----
  const handleTimeframeChange = useCallback((tf: Timeframe) => {
    setTimeframe(tf)
  }, [])

  // ---- Theme toggle ----
  const toggleTheme = useCallback(() => {
    setTheme(prev => prev === 'dark' ? 'light' : 'dark')
  }, [])

  // ---- Scale mode ----
  const setScale = useCallback((mode: 'regular' | 'log' | 'percentage') => {
    setScaleMode(mode)
    if (chartRef.current) {
      chartRef.current.priceScale('right').applyOptions({
        mode: mode === 'log' ? 1 : mode === 'percentage' ? 2 : 0,
      })
    }
  }, [])

  // ---- Toolbar components ----
  const TimeframeSelector = () => (
    <div className="flex items-center gap-1">
      {TIMEFRAMES.map(tf => (
        <button
          key={tf.value}
          onClick={() => handleTimeframeChange(tf.value)}
          className={`px-3 py-1.5 text-xs rounded transition-all ${
            timeframe === tf.value
              ? 'bg-[#2ecc71] text-white'
              : 'text-[#8a919c] hover:text-white hover:bg-[#2a2e39]'
          }`}
        >
          {tf.label}
        </button>
      ))}
    </div>
  )

  const ChartTypeSelector = () => (
    <Select value={chartType} onValueChange={switchChartType}>
      <SelectTrigger className="w-36 h-8 text-xs">
        <SelectValue placeholder="Chart Type" />
      </SelectTrigger>
      <SelectContent>
        {CHART_TYPES.map(ct => (
          <SelectItem key={ct.value} value={ct.value}>
            <div className="flex items-center gap-2">
              <ct.icon className="w-4 h-4" />
              <span>{ct.label}</span>
            </div>
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )

  const IndicatorPanel = () => (
    <div className="absolute right-0 top-full mt-2 w-72 bg-[#161a22] border border-[#383d47] rounded-lg p-4 shadow-xl z-50">
      <div className="flex items-center justify-between mb-4">
        <h4 className="font-medium text-sm">Indicators</h4>
        <button onClick={() => setIndicatorPanelOpen(false)} className="text-[#8a919c] hover:text-white">
          ✕
        </button>
      </div>
      <div className="space-y-3">
        {Object.entries(indicators).map(([key, config]) => (
          <div key={key} className="border-t border-[#383d47] pt-3" style={{ borderTop: key === 'sma' ? 'none' : undefined }}>
            <label className="flex items-center gap-2 cursor-pointer">
              <Checkbox
                checked={config.enabled}
                onCheckedChange={checked => setIndicators(prev => ({
                  ...prev,
                  [key]: { ...prev[key as keyof IndicatorConfig], enabled: checked }
                }))}
              />
              <span className="text-xs font-medium capitalize">{key === 'sma' ? 'SMA' : key === 'ema' ? 'EMA' : key === 'bollinger' ? 'Bollinger' : key === 'vwap' ? 'VWAP' : key === 'rsi' ? 'RSI' : key === 'macd' ? 'MACD' : 'Volume'}</span>
            </label>
          </div>
        ))}
      </div>
    </div>
  )

  return (
    <div className="flex flex-col h-full bg-[#0e1117]">
      {/* Top Toolbar */}
      <div className="flex items-center justify-between gap-4 p-3 border-b border-[#383d47] bg-[#161a22] flex-wrap">
        {/* Left: Symbol search, timeframe, chart type */}
        <div className="flex items-center gap-3 flex-1 min-w-0">
          <div className="relative flex-1 max-w-xs">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#8a919c]" />
            <input
              type="text"
              placeholder="Enter ticker (e.g., AAPL)"
              value={ticker}
              onChange={(e) => setTicker(e.target.value.toUpperCase())}
              className="pl-9 pr-4 py-2 rounded bg-[#0e1117] border border-[#383d47] text-[#d1d4dc] focus:border-[#2ecc71] w-full text-sm"
            />
          </div>

          <TimeframeSelector />

          <Separator className="h-6" orientation="vertical" />

          <ChartTypeSelector />

          <Separator className="h-6" orientation="vertical" />

          <div className="flex items-center gap-2">
            <label className="flex items-center gap-1.5 cursor-pointer text-xs text-[#8a919c] hover:text-white">
              <Checkbox checked={showVolume} onCheckedChange={setShowVolume} />
              <span>Volume</span>
            </label>
            <label className="flex items-center gap-1.5 cursor-pointer text-xs text-[#8a919c] hover:text-white">
              <Checkbox checked={showSignals} onCheckedChange={setShowSignals} />
              <span>Signals</span>
            </label>
          </div>

          <Separator className="h-6" orientation="vertical" />

          <Button variant="outline" size="sm" onClick={() => setIndicatorPanelOpen(!indicatorPanelOpen)}>
            <LayoutDashboard className="w-4 h-4 mr-1" /> Indicators
          </Button>

        </div>

        {/* Right: Settings, theme, fullscreen */}
        <div className="flex items-center gap-2">
          <div className="flex items-center gap-1">
            <Select value={scaleMode} onValueChange={setScale}>
              <SelectTrigger className="w-28 h-8 text-xs">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="regular">Regular</SelectItem>
                <SelectItem value="log">Log</SelectItem>
                <SelectItem value="percentage">%</SelectItem>
              </SelectContent>
            </Select>

            <Button variant="ghost" size="sm" onClick={toggleTheme} title="Toggle theme">
              {theme === 'dark' ? '☀️' : '🌙'}
            </Button>

            <Button variant="ghost" size="sm" onClick={() => setCrosshairMode(
              crosshairMode === CrosshairMode.Normal ? CrosshairMode.Magnet : CrosshairMode.Normal
            )} title="Crosshair mode">
              <Crosshair className="w-4 h-4" />
            </Button>

            <Button variant="ghost" size="sm" onClick={() => {
              if (chartContainerRef.current?.requestFullscreen) {
                chartContainerRef.current.requestFullscreen()
              }
            }} title="Fullscreen">
              <Maximize className="w-4 h-4" />
            </Button>

            <Button variant="ghost" size="sm" onClick={() => setShowGrid(!showGrid)} title="Toggle grid">
              <LayoutDashboard className="w-4 h-4" />
            </Button>

            <Button variant="ghost" size="sm" onClick={() => setMagnetMode(!magnetMode)} title="Magnet mode">
              <Magnet className="w-4 h-4" />
            </Button>
          </div>
        </div>
      </div>

      {/* Drawing Toolbar */}
      <div className="flex items-center gap-2 p-2 border-b border-[#383d47] bg-[#161a22] flex-wrap">
        <div className="flex items-center gap-1">
          <span className="text-xs text-[#8a919c]">Draw:</span>
          <Separator className="h-5" orientation="vertical" />

          {/* Drawing Tools */}
          <button
            onClick={() => setDrawingTool('trendline')}
            className={`p-2 rounded text-xs transition-colors ${drawingTool === 'trendline' ? 'bg-[#2ecc71] text-white' : 'text-[#8a919c] hover:text-white hover:bg-[#2a2e39]'}`}
            title="Trend Line (T)"
          >
            <TrendingUp className="w-4 h-4" />
          </button>
          <button
            onClick={() => setDrawingTool('horizontal')}
            className={`p-2 rounded text-xs transition-colors ${drawingTool === 'horizontal' ? 'bg-[#2ecc71] text-white' : 'text-[#8a919c] hover:text-white hover:bg-[#2a2e39]'}`}
            title="Horizontal Line (H)"
          >
            <Minus className="w-4 h-4" />
          </button>
          <button
            onClick={() => setDrawingTool('vertical')}
            className={`p-2 rounded text-xs transition-colors ${drawingTool === 'vertical' ? 'bg-[#2ecc71] text-white' : 'text-[#8a919c] hover:text-white hover:bg-[#2a2e39]'}`}
            title="Vertical Line (V)"
          >
            <Ruler className="w-4 h-4" />
          </button>
          <button
            onClick={() => setDrawingTool('rectangle')}
            className={`p-2 rounded text-xs transition-colors ${drawingTool === 'rectangle' ? 'bg-[#2ecc71] text-white' : 'text-[#8a919c] hover:text-white hover:bg-[#2a2e39]'}`}
            title="Rectangle (R)"
          >
            <Square className="w-4 h-4" />
          </button>
          <button
            onClick={() => setDrawingTool('text')}
            className={`p-2 rounded text-xs transition-colors ${drawingTool === 'text' ? 'bg-[#2ecc71] text-white' : 'text-[#8a919c] hover:text-white hover:bg-[#2a2e39]'}`}
            title="Text (T)"
          >
            <Type className="w-4 h-4" />
          </button>
          <button
            onClick={() => setDrawingTool('arrow_up')}
            className={`p-2 rounded text-xs transition-colors ${drawingTool === 'arrow_up' ? 'bg-[#2ecc71] text-white' : 'text-[#8a919c] hover:text-white hover:bg-[#2a2e39]'}`}
            title="Up Arrow"
          >
            <ArrowUpRight className="w-4 h-4" />
          </button>
          <button
            onClick={() => setDrawingTool('arrow_down')}
            className={`p-2 rounded text-xs transition-colors ${drawingTool === 'arrow_down' ? 'bg-[#2ecc71] text-white' : 'text-[#8a919c] hover:text-white hover:bg-[#2a2e39]'}`}
            title="Down Arrow"
          >
            <ArrowDownRight className="w-4 h-4" />
          </button>
          <button
            onClick={() => setDrawingTool('channel')}
            className={`p-2 rounded text-xs transition-colors ${drawingTool === 'channel' ? 'bg-[#2ecc71] text-white' : 'text-[#8a919c] hover:text-white hover:bg-[#2a2e39]'}`}
            title="Parallel Channel"
          >
            <Shapes className="w-4 h-4" />
          </button>
          <button
            onClick={() => setDrawingTool('fibonacci')}
            className={`p-2 rounded text-xs transition-colors ${drawingTool === 'fibonacci' ? 'bg-[#2ecc71] text-white' : 'text-[#8a919c] hover:text-white hover:bg-[#2a2e39]'}`}
            title="Fibonacci Retracement"
          >
            <TrendingDown className="w-4 h-4" />
          </button>
          <Separator className="h-5" orientation="vertical" />

          {/* Actions */}
          <button
            onClick={() => setDrawingTool(null)}
            className={`p-2 rounded text-xs transition-colors ${!drawingTool ? 'bg-[#2ecc71] text-white' : 'text-[#8a919c] hover:text-white hover:bg-[#2a2e39]'}`}
            title="Select/Cursor (Esc)"
          >
            <Magnet className="w-4 h-4" />
            <span className="ml-1">Cursor</span>
          </button>
          <Separator className="h-5" orientation="vertical" />

          <button
            onClick={handleUndo}
            className="p-2 rounded text-xs text-[#8a919c] hover:text-white hover:bg-[#2a2e39]"
            title="Undo (Ctrl+Z)"
          >
            <Undo2 className="w-4 h-4" />
          </button>
          <button
            onClick={handleRedo}
            className="p-2 rounded text-xs text-[#8a919c] hover:text-white hover:bg-[#2a2e39]"
            title="Redo (Ctrl+Y)"
          >
            <Redo2 className="w-4 h-4" />
          </button>
          <button
            onClick={clearDrawings}
            className="p-2 rounded text-xs text-[#8a919c] hover:text-white hover:bg-[#2a2e39]"
            title="Clear All Drawings"
          >
            <Eraser className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Indicator Panel */}
      {indicatorPanelOpen && <IndicatorPanel />}

      {/* Chart Area */}
      <div
        ref={chartContainerRef}
        className="flex-1 relative bg-[#0e1117] overflow-hidden"
        style={{ height: 'calc(100vh - 160px)', minHeight: 400 }}
      >
        {/* Canvas overlay for drawings */}
        <canvas
          ref={canvasRef}
          className="absolute inset-0 pointer-events-none"
          style={{ width: '100%', height: '100%' }}
        />
        {loading && (
          <div className="absolute inset-0 flex items-center justify-center bg-[#0e1117]/90 z-10">
            <div className="w-8 h-8 border-4 border-[#383d47] border-t-[#2ecc71] rounded-full animate-spin"></div>
          </div>
        )}
      </div>

      {/* Bottom Status Bar */}
      <div className="h-10 border-t border-[#383d47] bg-[#161a22] flex items-center justify-between px-4 text-xs text-[#8a919c]">
        <div className="flex items-center gap-4">
          <span className="font-mono text-white text-sm">{ticker}</span>
          <span className="px-2 py-0.5 rounded bg-[#2a2e39]">{timeframe}</span>
          <span className="px-2 py-0.5 rounded bg-[#2a2e39] capitalize">{chartType.toLowerCase()}</span>
          <span>Last: —</span>
        </div>
        <div className="flex items-center gap-4">
          {signals.map((s, i) => (
            <span key={i} className={`flex items-center gap-1 px-2 py-0.5 rounded text-xs ${s.color === '#2ecc71' ? 'text-green-400' : 'text-red-400'}`}>
              {s.shape === 'arrowUp' ? <CheckCircle className="w-3 h-3" /> : <AlertCircle className="w-3 h-3" />}
              {s.text}
            </span>
          ))}
          <div className="flex items-center gap-1">
            <Crosshair className="w-3 h-3" />
            <span>Crosshair</span>
          </div>
        </div>
      </div>
    </div>
  )
}