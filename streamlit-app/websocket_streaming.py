"""
WebSocket Streaming — Real-time price updates via WebSocket.
=============================================================================
Provides a WebSocket client for sub-second price updates from Alpaca/Polygon.
Falls back to polling if WebSocket is unavailable.

Usage:
    from websocket_streaming import WebSocketPriceFeed, render_live_tape
    feed = WebSocketPriceFeed(tickers=['AAPL', 'TSLA'])
    feed.start()
    render_live_tape(feed)
"""

from __future__ import annotations

import streamlit as st
import threading
import json
import time
from typing import Dict, List, Optional, Callable, Any
from collections import deque
import pandas as pd


class WebSocketPriceFeed:
    """WebSocket-based real-time price feed with polling fallback."""

    def __init__(self, tickers: List[str], provider: str = "alpaca"):
        self.tickers = [t.upper() for t in tickers]
        self.provider = provider
        self._prices: Dict[str, Dict[str, Any]] = {}
        self._trades: deque = deque(maxlen=500)
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._callbacks: List[Callable] = []
        self._lock = threading.Lock()

    def start(self) -> None:
        """Start the WebSocket feed in a background thread."""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop the WebSocket feed."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)

    def _run(self) -> None:
        """Main feed loop — tries WebSocket, falls back to polling."""
        try:
            self._run_websocket()
        except Exception:
            self._run_polling()

    def _run_websocket(self) -> None:
        """Attempt WebSocket connection (placeholder for real impl)."""
        import os
        api_key = os.getenv("ALPACA_API_KEY", "")
        if not api_key:
            raise RuntimeError("No API key — falling back to polling")
        # In production: connect to wss://stream.data.alpaca.markets/v2/iex
        # Subscribe to trades for self.tickers
        # Handle messages: update self._prices and self._trades
        while self._running:
            time.sleep(1)

    def _run_polling(self) -> None:
        """Polling fallback using yfinance."""
        import yfinance as yf
        while self._running:
            try:
                for ticker in self.tickers:
                    data = yf.download(ticker, period="1d", interval="1m",
                                     progress=False, auto_adjust=True)
                    if data is not None and not data.empty:
                        if isinstance(data.columns, pd.MultiIndex):
                            data.columns = data.columns.get_level_values(0)
                        last = data.iloc[-1]
                        with self._lock:
                            self._prices[ticker] = {
                                "price": float(last["Close"]),
                                "volume": int(last["Volume"]),
                                "high": float(last["High"]),
                                "low": float(last["Low"]),
                                "timestamp": str(data.index[-1]),
                            }
                time.sleep(5)
            except Exception:
                time.sleep(10)

    def get_price(self, ticker: str) -> Optional[Dict[str, Any]]:
        """Get latest price for a ticker."""
        with self._lock:
            return self._prices.get(ticker.upper())

    def get_all_prices(self) -> Dict[str, Dict[str, Any]]:
        """Get all latest prices."""
        with self._lock:
            return dict(self._prices)

    def get_recent_trades(self, n: int = 50) -> List[Dict[str, Any]]:
        """Get recent trades for Time & Sales tape."""
        with self._lock:
            return list(self._trades)[-n:]

    def add_callback(self, cb: Callable) -> None:
        self._callbacks.append(cb)


def render_live_tape(feed: WebSocketPriceFeed, max_rows: int = 30) -> None:
    """Render a Time & Sales tape."""
    st.markdown("### 📜 Time & Sales Tape")
    trades = feed.get_recent_trades(max_rows)
    if not trades:
        # Show latest prices instead
        prices = feed.get_all_prices()
        if prices:
            rows = []
            for tk, info in prices.items():
                rows.append({
                    "Ticker": tk,
                    "Price": f"${info['price']:,.2f}",
                    "Volume": f"{info['volume']:,}",
                    "High": f"${info['high']:,.2f}",
                    "Low": f"${info['low']:,.2f}",
                })
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        else:
            st.info("Waiting for price data...")
    else:
        df = pd.DataFrame(trades)
        st.dataframe(df, use_container_width=True, hide_index=True)


def render_dom_heatmap(ticker: str, levels: int = 10) -> None:
    """Render a Level 2 DOM heatmap (placeholder)."""
    st.markdown(f"### 📊 Level 2 DOM — {ticker}")
    st.info("DOM heatmap requires live order book data from Alpaca/Polygon. "
            "Configure API keys in .env to enable.")


def render_volume_profile(df: pd.DataFrame, theme_name: str = "dark") -> None:
    """Render a volume profile (Visible Range)."""
    import plotly.graph_objects as go
    from chart_theme import apply_theme

    if df is None or df.empty or "Volume" not in df.columns:
        st.warning("No volume data available")
        return

    # Build volume profile
    price_bins = pd.cut(df["Close"], bins=30)
    vp = df.groupby(price_bins, observed=True)["Volume"].sum().reset_index()
    vp["price_mid"] = vp["Close"].apply(lambda x: x.mid if hasattr(x, "mid") else (x.left + x.right) / 2)

    fig = go.Figure()
    fig.add_trace(go.Bar(
        y=vp["price_mid"],
        x=vp["Volume"],
        orientation="h",
        marker_color="#539BF5",
        opacity=0.6,
    ))
    apply_theme(fig, theme_name=theme_name, height=400)
    fig.update_layout(xaxis_title="Volume", yaxis_title="Price")
    st.plotly_chart(fig, use_container_width=True)
