"""FastAPI application entry point.

Stock Screener Backend - TradingView-like interactive dashboard API.
"""

import logging
from contextlib import asynccontextmanager
from typing import Optional
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from core.config import settings
from core.database import init_db, close_db, get_db
# from src.screening.sell_engine import create_sell_engine
from src.screening.buy_trigger import create_buy_trigger_engine
from nandamuri_shared.screening.signal_engine import score_buy_signal
from nandamuri_shared.screening.phase_indicators import classify_phase, calculate_relative_strength
import pandas as pd
import json
from pathlib import Path

# Paper trading tracker
PAPER_TRADES_FILE = Path(__file__).parent.parent / "data" / "paper_trading" / "paper_trades.json"

def load_paper_trades() -> list:
    """Load paper trades from JSON file."""
    if not PAPER_TRADES_FILE.exists():
        return []
    try:
        with open(PAPER_TRADES_FILE, 'r') as f:
            return json.load(f)
    except Exception:
        return []

def load_signal_performance() -> list:
    """Load signal performance data."""
    perf_file = Path(__file__).parent.parent / "data" / "signal_performance" / "signal_performance.json"
    if not perf_file.exists():
        return []
    try:
        with open(perf_file, 'r') as f:
            return json.load(f)
    except Exception:
        return []

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL, logging.INFO),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# WebSocket connection manager for real-time updates
class ConnectionManager:
    """Manages WebSocket connections for real-time updates."""

    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(f"WebSocket connected: {len(self.active_connections)} active")

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
        logger.info(f"WebSocket disconnected: {len(self.active_connections)} active")

    async def broadcast(self, message: dict):
        """Broadcast a message to all connected clients."""
        disconnected = []
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception:
                disconnected.append(connection)
        for conn in disconnected:
            self.disconnect(conn)

    async def send_personal(self, websocket: WebSocket, message: dict):
        """Send a message to a specific client."""
        try:
            await websocket.send_json(message)
        except Exception:
            self.disconnect(websocket)


manager = ConnectionManager()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan - startup and shutdown."""
    logger.info("Starting Stock Screener Backend...")

    # Initialize database
    await init_db()
    logger.info("Database initialized")

    yield

    # Shutdown
    logger.info("Shutting down...")
    await close_db()
    logger.info("Backend shutdown complete")


app = FastAPI(
    title="Stock Screener",
    description="TradingView-like interactive stock screening dashboard",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Trusted host middleware
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["localhost", "127.0.0.1", "*.local", "*"]
)


# ============================================================================
# HEALTH CHECK
# ============================================================================
@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
    }


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "health": "/health",
    }


# ============================================================================
# WEBSOCKET - Real-time updates
# ============================================================================
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time price and signal updates."""
    await manager.connect(websocket)
    try:
        while True:
            # Keep connection alive - client can send ping
            data = await websocket.receive_text()
            if data == "ping":
                await manager.send_personal(websocket, {"type": "pong"})
    except WebSocketDisconnect:
        manager.disconnect(websocket)


# ============================================================================
# MARKET DATA
# ============================================================================
@app.get("/api/v1/market/overview")
async def market_overview(db=Depends(get_db)):
    """Get market overview - SPY, VIX, breadth."""
    from sqlalchemy import select, func
    from models.sql import MarketBreadth

    # Get latest breadth
    result = await db.execute(
        select(MarketBreadth).order_by(MarketBreadth.date.desc()).limit(1)
    )
    breadth = result.scalar_one_or_none()

    if not breadth:
        return {"error": "No market breadth data available"}

    return {
        "date": breadth.date.isoformat(),
        "spy_close": float(breadth.spy_close) if breadth.spy_close else 0,
        "spy_change_pct": float(breadth.spy_change_pct) if breadth.spy_change_pct else 0,
        "advancers": breadth.advancers,
        "decliners": breadth.decliners,
        "unchanged": breadth.unchanged,
        "new_highs_52w": breadth.new_highs_52w,
        "new_lows_52w": breadth.new_lows_52w,
        "phase2_pct": float(breadth.phase2_pct) if breadth.phase2_pct else 0,
        "uptrend_ratio": float(breadth.uptrend_ratio) if breadth.uptrend_ratio else 0,
        "vix_close": float(breadth.vix_close) if breadth.vix_close else 0,
    }


@app.get("/api/v1/market/breadth")
async def market_breadth(days: int = 30, db=Depends(get_db)):
    """Get historical market breadth data."""
    from sqlalchemy import select, desc
    from models.sql import MarketBreadth
    from datetime import datetime, timedelta

    start_date = datetime.utcnow().date() - timedelta(days=days)
    result = await db.execute(
        select(MarketBreadth)
        .where(MarketBreadth.date >= start_date)
        .order_by(desc(MarketBreadth.date))
    )

    rows = result.scalars().all()
    return [
        {
            "date": row.date.isoformat(),
            "spy_close": float(row.spy_close) if row.spy_close else 0,
            "advancers": row.advancers,
            "decliners": row.decliners,
            "new_highs_52w": row.new_highs_52w,
            "new_lows_52w": row.new_lows_52w,
            "phase2_pct": float(row.phase2_pct) if row.phase2_pct else 0,
            "uptrend_ratio": float(row.uptrend_ratio) if row.uptrend_ratio else 0,
        }
        for row in rows
    ]


# ============================================================================
# STOCKS
# ============================================================================
@app.get("/api/v1/stocks")
async def list_stocks(limit: int = 100, offset: int = 0, db=Depends(get_db)):
    """List all stocks in the database."""
    from sqlalchemy import select
    from models.sql import Stock

    result = await db.execute(
        select(Stock).where(Stock.is_active == True)
        .offset(offset).limit(limit)
    )
    stocks = result.scalars().all()

    return [
        {
            "id": s.id,
            "ticker": s.ticker,
            "name": s.name,
            "sector": s.sector,
            "industry": s.industry,
            "exchange": s.exchange,
            "is_active": s.is_active,
        }
        for s in stocks
    ]


@app.get("/api/v1/stocks/{ticker}")
async def get_stock(ticker: str, db=Depends(get_db)):
    """Get a single stock by ticker."""
    from sqlalchemy import select
    from models.sql import Stock

    result = await db.execute(
        select(Stock).where(Stock.ticker == ticker.upper())
    )
    stock = result.scalar_one_or_none()

    if not stock:
        raise HTTPException(status_code=404, detail=f"Stock {ticker} not found")

    return {
        "id": stock.id,
        "ticker": stock.ticker,
        "name": stock.name,
        "sector": stock.sector,
        "industry": stock.industry,
        "exchange": stock.exchange,
        "is_active": stock.is_active,
    }


# ============================================================================
# SCREENER
# ============================================================================
@app.post("/api/v1/screener/screen")
async def run_screen(db=Depends(get_db)):
    """Run the screening engine and return signals."""
    from sqlalchemy import select, desc
    from models.sql import Signal, Stock

    # Get latest signals
    result = await db.execute(
        select(Signal, Stock)
        .join(Stock, Signal.stock_id == Stock.id)
        .order_by(desc(Signal.signal_date), desc(Signal.score))
        .limit(settings.SCREENING_TOP_N)
    )

    rows = result.all()
    return [
        {
            "id": signal.id,
            "ticker": stock.ticker,
            "signal_type": signal.signal_type,
            "score": signal.score,
            "phase": signal.phase,
            "entry_price": float(signal.entry_price) if signal.entry_price else 0,
            "stop_loss": float(signal.stop_loss) if signal.stop_loss else 0,
            "target_price": float(signal.target_price) if signal.target_price else 0,
            "risk_reward": float(signal.risk_reward) if signal.risk_reward else 0,
            "signal_date": signal.signal_date.isoformat(),
            "status": signal.status,
        }
        for signal, stock in rows
    ]


@app.get("/api/v1/screener/signals")
async def get_signals(
    signal_type: Optional[str] = None,
    min_score: int = 0,
    limit: int = 100,
    ticker: Optional[str] = None,
    db=Depends(get_db),
):
    """Get signals with optional filtering."""
    from sqlalchemy import select, desc
    from models.sql import Signal, Stock

    query = select(Signal, Stock).join(Stock, Signal.stock_id == Stock.id)

    if signal_type:
        query = query.where(Signal.signal_type == signal_type)
    if min_score > 0:
        query = query.where(Signal.score >= min_score)
    if ticker:
        query = query.where(Stock.ticker == ticker.upper())

    query = query.order_by(desc(Signal.score)).limit(limit)

    result = await db.execute(query)
    rows = result.all()

    return [
        {
            "id": signal.id,
            "ticker": stock.ticker,
            "signal_type": signal.signal_type,
            "score": signal.score,
            "phase": signal.phase,
            "entry_price": float(signal.entry_price) if signal.entry_price else 0,
            "stop_loss": float(signal.stop_loss) if signal.stop_loss else 0,
            "target_price": float(signal.target_price) if signal.target_price else 0,
            "signal_date": signal.signal_date.isoformat(),
            "status": signal.status,
        }
        for signal, stock in rows
    ]


# ============================================================================
# CHARTS - Price data
# ============================================================================
@app.get("/api/v1/charts/{ticker}/candles")
async def get_candles(
    ticker: str,
    timeframe: str = "1D",
    days: int = 252,
    db=Depends(get_db),
):
    """Get OHLCV candle data for charting."""
    from sqlalchemy import select, and_
    from models.sql import Stock, PriceHistory
    from datetime import datetime, timedelta

    # Get stock
    stock_result = await db.execute(
        select(Stock).where(Stock.ticker == ticker.upper())
    )
    stock = stock_result.scalar_one_or_none()
    if not stock:
        raise HTTPException(status_code=404, detail=f"Stock {ticker} not found")

    # Get price history
    start_date = datetime.utcnow().date() - timedelta(days=days)
    result = await db.execute(
        select(PriceHistory)
        .where(
            PriceHistory.stock_id == stock.id,
            PriceHistory.date >= start_date,
        )
        .order_by(PriceHistory.date)
    )
    rows = result.scalars().all()

    return {
        "ticker": ticker.upper(),
        "timeframe": timeframe,
        "data": [
            {
                "date": row.date.isoformat(),
                "open": float(row.open) if row.open else 0,
                "high": float(row.high) if row.high else 0,
                "low": float(row.low) if row.low else 0,
                "close": float(row.close) if row.close else 0,
                "volume": row.volume if row.volume else 0,
            }
            for row in rows
        ],
    }


# ============================================================================
# SIGNALS - History & Performance
# ============================================================================
@app.get("/api/v1/signals/history")
async def signal_history(
    limit: int = 100,
    status: Optional[str] = None,
    db=Depends(get_db),
):
    """Get signal history with outcomes."""
    from sqlalchemy import select, desc
    from models.sql import Signal, Stock

    query = select(Signal, Stock).join(Stock, Signal.stock_id == Stock.id)

    if status:
        query = query.where(Signal.status == status)

    query = query.order_by(desc(Signal.created_at)).limit(limit)

    result = await db.execute(query)
    rows = result.all()

    return [
        {
            "id": signal.id,
            "ticker": stock.ticker,
            "signal_type": signal.signal_type,
            "score": signal.score,
            "phase": signal.phase,
            "entry_price": float(signal.entry_price) if signal.entry_price else 0,
            "stop_loss": float(signal.stop_loss) if signal.stop_loss else 0,
            "target_price": float(signal.target_price) if signal.target_price else 0,
            "signal_date": signal.signal_date.isoformat(),
            "status": signal.status,
            "return_pct": float(signal.return_pct) if signal.return_pct else None,
            "max_favorable_pct": float(signal.max_favorable_pct) if signal.max_favorable_pct else None,
            "max_adverse_pct": float(signal.max_adverse_pct) if signal.max_adverse_pct else None,
            "acknowledged": signal.acknowledged,
        }
        for signal, stock in rows
    ]


@app.get("/api/v1/signals/performance")
async def signal_performance(db=Depends(get_db)):
    """Get signal performance analytics."""
    from sqlalchemy import select, func
    from models.sql import Signal

    # Win rate by score bucket
    # This is a simplified version - full analytics would use more complex queries
    total_signals = await db.execute(select(func.count(Signal.id)))
    total = total_signals.scalar() or 0

    closed_signals = await db.execute(
        select(func.count(Signal.id)).where(Signal.status == 'closed')
    )
    closed = closed_signals.scalar() or 0

    winning = await db.execute(
        select(func.count(Signal.id)).where(
            Signal.status == 'closed',
            Signal.return_pct > 0,
        )
    )
    wins = winning.scalar() or 0

    win_rate = (wins / closed * 100) if closed > 0 else 0

    return {
        "total_signals": total,
        "closed_signals": closed,
        "open_signals": total - closed,
        "winning_signals": wins,
        "win_rate_pct": round(win_rate, 2),
    }


# ============================================================================
# PORTFOLIO
# ============================================================================
@app.get("/api/v1/portfolio/positions")
async def get_positions(db=Depends(get_db)):
    """Get all portfolio positions."""
    from sqlalchemy import select
    from models.sql import Position, Stock

    result = await db.execute(
        select(Position, Stock).join(Stock, Position.stock_id == Stock.id)
        .where(Position.is_open == True)
    )
    rows = result.all()

    return [
        {
            "id": pos.id,
            "ticker": stock.ticker,
            "quantity": float(pos.quantity),
            "avg_entry_price": float(pos.avg_entry_price),
            "entry_date": pos.entry_date.isoformat(),
            "stop_loss": float(pos.stop_loss) if pos.stop_loss else None,
            "target_price": float(pos.target_price) if pos.target_price else None,
            "position_type": pos.position_type,
            "strategy_tag": pos.strategy_tag,
            "is_open": pos.is_open,
        }
        for pos, stock in rows
    ]


# ============================================================================
# PAPER TRADING - Track virtual trades
# ============================================================================
@app.get("/api/v1/paper-trading/trades")
async def get_paper_trades(status: Optional[str] = None):
    """Get paper trading trades."""
    trades = load_paper_trades()
    if status:
        trades = [t for t in trades if t.get('status') == status]
    return trades


@app.get("/api/v1/paper-trading/performance")
async def get_paper_trading_performance():
    """Get paper trading performance metrics."""
    trades = load_paper_trades()
    closed = [t for t in trades if t.get('status') == 'closed']
    open_trades = [t for t in trades if t.get('status') == 'open']

    if not closed:
        return {
            "total_trades": len(trades),
            "closed_trades": 0,
            "open_trades": len(open_trades),
            "message": "No closed trades yet"
        }

    wins = [t for t in closed if t.get('pnl_dollar', 0) > 0]
    losses = [t for t in closed if t.get('pnl_dollar', 0) < 0]
    total_pnl = sum(t.get('pnl_dollar', 0) or 0 for t in closed)
    total_r = sum(t.get('r_multiple', 0) or 0 for t in closed if t.get('r_multiple') is not None)

    win_rate = (len(wins) / len(closed) * 100) if closed else 0
    avg_win = sum(t.get('pnl_dollar', 0) for t in wins) / len(wins) if wins else 0
    avg_loss = sum(t.get('pnl_dollar', 0) for t in losses) / len(losses) if losses else 0
    avg_r = total_r / len(closed) if closed else 0

    gross_profit = sum(t.get('pnl_dollar', 0) for t in wins) if wins else 0
    gross_loss = abs(sum(t.get('pnl_dollar', 0) for t in losses)) if losses else 0
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else 0

    best = max(closed, key=lambda t: t.get('pnl_dollar', 0) or 0) if closed else None
    worst = min(closed, key=lambda t: t.get('pnl_dollar', 0) or 0) if closed else None

    return {
        "total_trades": len(closed),
        "closed_trades": len(closed),
        "open_trades": len(open_trades),
        "win_rate_pct": round(win_rate, 2),
        "total_pnl_dollar": round(total_pnl, 2),
        "total_r_multiple": round(total_r, 2),
        "avg_r_per_trade": round(total_r / len(closed), 2) if closed else 0,
        "avg_win_dollar": round(avg_win, 2),
        "avg_loss_dollar": round(avg_loss, 2),
        "profit_factor": round(profit_factor, 2),
        "gross_profit": round(gross_profit, 2),
        "gross_loss": round(gross_loss, 2),
        "best_trade": {
            "ticker": best.get('ticker'),
            "pnl_dollar": best.get('pnl_dollar'),
            "pnl_pct": best.get('pnl_pct'),
            "r_multiple": best.get('r_multiple'),
        } if best else None,
        "worst_trade": {
            "ticker": worst.get('ticker'),
            "pnl_dollar": worst.get('pnl_dollar'),
            "pnl_pct": worst.get('pnl_pct'),
            "r_multiple": worst.get('r_multiple'),
        } if worst else None,
    }


@app.get("/api/v1/paper-trading/open-trades")
async def get_open_paper_trades():
    """Get all open paper trades."""
    trades = load_paper_trades()
    return [t for t in trades if t.get('status') == 'open']


# ============================================================================
# SELL ENGINE - State-Tracked Exit Rules
# ============================================================================
@app.get("/api/v1/sell/exit-signals")
async def get_exit_signals(db=Depends(get_db)):
    """Get all sell exit signals for open positions using the state-tracked sell engine."""
    # from screening.sell_engine import create_sell_engine
    from models.sql import Stock

    sell_engine = create_sell_engine(db)

    # Get all open positions
    result = await db.execute(
        "SELECT DISTINCT s.ticker FROM positions p JOIN stocks s ON p.stock_id = s.id WHERE p.is_open = TRUE"
    )
    tickers = [row[0] for row in result.fetchall()]

    all_actions = []
    for ticker in tickers:
        actions = sell_engine.analyze_exit_rules(ticker)
        for action in actions:
            all_actions.append({
                "ticker": action.ticker,
                "action": action.action,
                "price": action.price,
                "shares": action.shares,
                "reason": action.reason,
                "details": action.details,
            })

    return all_actions


@app.post("/api/v1/sell/exit-signals/{ticker}")
async def get_exit_signal_for_ticker(ticker: str, db=Depends(get_db)):
    """Get sell exit signals for a specific ticker."""
    # from screening.sell_engine import create_sell_engine

    sell_engine = create_sell_engine(db)
    actions = sell_engine.analyze_exit_rules(ticker)

    return [
        {
            "ticker": action.ticker,
            "action": action.action,
            "price": action.price,
            "shares": action.shares,
            "reason": action.reason,
            "details": action.details,
        }
        for action in actions
    ]


# ============================================================================
# BUY TRIGGER - Mechanical Entry Signal Generation
# ============================================================================
@app.post("/api/v1/buy/generate-triggers")
async def generate_buy_triggers(db=Depends(get_db)):
    """Generate mechanical BUY_NOW triggers for all watchlist stocks."""
    from screening.buy_trigger import create_buy_trigger_engine
    from models.sql import Stock, Signal
    from screening.signal_engine import score_buy_signal

    engine = create_buy_trigger_engine(db)

    # Get all active stocks
    result = await db.execute(select(Stock).where(Stock.is_active == True))
    stocks = result.scalars().all()

    all_triggers = []
    for stock in stocks:
        ticker = stock.ticker
        try:
            # Get price data
            price_result = await db.execute(
                select(PriceHistory)
                .where(PriceHistory.stock_id == stock.id)
                .order_by(PriceHistory.date.desc())
                .limit(252)
            )
            price_rows = price_result.scalars().all()

            if len(price_rows) < 200:
                continue

            price_data = pd.DataFrame([
                {
                    "date": row.date,
                    "open": float(row.open),
                    "high": float(row.high),
                    "low": float(row.low),
                    "close": float(row.close),
                    "volume": int(row.volume),
                }
                for row in price_rows
            ]).set_index("date").sort_index()

            current_price = float(price_data["close"].iloc[-1])

            # Simple phase check - only process Phase 2
            phase_info = classify_phase(price_data, current_price)
            if phase_info.get("phase") != 2:
                continue

            # Score buy signal
            rs_series = calculate_relative_strength(
                price_data["close"],
                price_data["close"],
                period=63
            )

            buy_signal = score_buy_signal(
                ticker=ticker,
                price_data=price_data,
                current_price=current_price,
                phase_info=phase_info,
                rs_series=rs_series,
                fundamentals=None,
                vcp_data=None,
            )

            if buy_signal.get("is_buy"):
                trigger = engine.generate_buy_trigger(
                    ticker=ticker,
                    price_data=price_data,
                    current_price=current_price,
                    phase_info=phase_info,
                    rs_series=rs_series,
                    fundamentals=None,
                    vcp_data=None,
                )

                if trigger:
                    all_triggers.append({
                        "ticker": trigger.ticker,
                        "action": trigger.action,
                        "entry_price": trigger.entry_price,
                        "stop_loss": trigger.stop_loss,
                        "target_price": trigger.target_price,
                        "shares": trigger.shares,
                        "score": trigger.score,
                        "pivot_price": trigger.pivot_price,
                        "max_chase_price": trigger.max_chase_price,
                        "reason": trigger.reason,
                        "details": trigger.details,
                    })
        except Exception as e:
            logger.error(f"Error processing {ticker}: {e}")
            continue

    return {
        "triggers": all_triggers,
        "total_triggered": len(all_triggers),
        "account_equity": engine.account_equity,
    }


@app.get("/api/v1/buy/portfolio-health")
async def get_portfolio_health(db=Depends(get_db)):
    """Get portfolio health metrics including open positions and heat."""
    from screening.buy_trigger import create_buy_trigger_engine

    engine = create_buy_trigger_engine(db)

    open_count = engine._get_position_count()
    total_heat = engine._get_total_portfolio_heat()
    max_risk_dollars = engine.account_equity * 0.05

    return {
        "open_positions": open_count,
        "max_positions": 8,
        "total_heat_dollars": round(total_heat, 2),
        "max_heat_dollars": round(max_risk_dollars, 2),
        "heat_pct": round((total_heat / engine.account_equity) * 100, 2),
        "account_equity": engine.account_equity,
        "can_open_new": open_count < 8 and total_heat < max_risk_dollars,
    }


# ============================================================================
# WATCHLIST
# ============================================================================
@app.get("/api/v1/watchlist")
async def get_watchlists(db=Depends(get_db)):
    """Get all watchlists."""
    from sqlalchemy import select
    from models.sql import Watchlist, WatchlistItem, Stock

    result = await db.execute(select(Watchlist))
    watchlists = result.scalars().all()

    output = []
    for wl in watchlists:
        items_result = await db.execute(
            select(WatchlistItem, Stock)
            .join(Stock, WatchlistItem.stock_id == Stock.id)
            .where(WatchlistItem.watchlist_id == wl.id)
        )
        items = items_result.all()

        output.append({
            "id": wl.id,
            "name": wl.name,
            "description": wl.description,
            "is_default": wl.is_default,
            "items": [
                {
                    "id": item.id,
                    "ticker": stock.ticker,
                    "notes": item.notes,
                    "alert_price": float(item.alert_price) if item.alert_price else None,
                    "alert_type": item.alert_type,
                }
                for item, stock in items
            ],
        })

    return output


@app.post("/api/v1/watchlist/default")
async def create_default_watchlist(db=Depends(get_db)):
    """Create or get default watchlist with all active stocks."""
    from sqlalchemy import select
    from models.sql import Watchlist, WatchlistItem, Stock
    from datetime import datetime

    # Check if default watchlist exists
    result = await db.execute(select(Watchlist).where(Watchlist.is_default == True))
    default_wl = result.scalar_one_or_none()

    if default_wl:
        return {"id": default_wl.id, "name": default_wl.name, "message": "Default watchlist already exists"}

    # Create default watchlist
    default_wl = Watchlist(
        name="All Stocks",
        description="All active stocks in the database",
        is_default=True,
        created_at=datetime.utcnow(),
    )
    db.add(default_wl)
    await db.flush()

    # Add all active stocks
    result = await db.execute(select(Stock).where(Stock.is_active == True))
    stocks = result.scalars().all()

    for stock in stocks:
        item = WatchlistItem(
            watchlist_id=default_wl.id,
            stock_id=stock.id,
            added_at=datetime.utcnow(),
        )
        db.add(item)

    await db.commit()
    return {"id": default_wl.id, "name": default_wl.name, "count": len(stocks), "message": "Default watchlist created"}


# ============================================================================
# BACKTEST
# ============================================================================
@app.post("/api/v1/backtest/run")
async def run_backtest(db=Depends(get_db)):
    """Run a backtest (placeholder - full implementation in workers)."""
    return {
        "message": "Backtest endpoint - implementation in workers module",
        "status": "pending",
    }


# ============================================================================
# WEBHOOK - ntfy test
# ============================================================================
@app.post("/api/v1/notifications/test")
async def test_notification():
    """Send a test ntfy notification."""
    import requests

    try:
        response = requests.post(
            f"{settings.NTFY_SERVER}/{settings.NTFY_TOPIC}",
            data="🧪 Test message from Stock Screener backend".encode('utf-8'),
            headers={
                "Title": "Stock Screener Test",
                "Priority": str(settings.NTFY_PRIORITY),
                "Tags": settings.NTFY_TAGS,
            },
            timeout=10,
        )
        return {"success": response.status_code == 200, "status_code": response.status_code}
    except Exception as e:
        logger.error(f"Test notification failed: {e}")
        return {"success": False, "error": str(e)}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)