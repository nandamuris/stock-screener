"""
Ticker Linking System — Global Ticker State Management
=======================================================
Centralized ticker state for cross-component synchronization.
All chart, DOM, tape, news, and analysis components subscribe to this.
"""

import streamlit as st
from typing import Optional, List, Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Any
import threading


@dataclass
class CrosshairState:
    """Crosshair synchronization state for linked charts."""
    timeframe: str = "1d"  # Active timeframe
    x: float = 0.0  # X coordinate (timestamp)
    y: float = 0.0  # Y coordinate (price)
    visible: bool = False
    hovered_bar: Dict = field(default_factory=dict)  # Bar data at crosshair


@dataclass
class TickerSnapshot:
    """Complete snapshot of a ticker's current state."""
    ticker: str
    price: float = 0.0
    change: float = 0.0
    change_pct: float = 0.0
    volume: int = 0
    avg_volume: int = 0
    bid: float = 0.0
    ask: float = 0.0
    bid_size: int = 0
    ask_size: int = 0
    high: float = 0.0
    low: float = 0.0
    open: float = 0.0
    prev_close: float = 0.0
    vwap: float = 0.0
    market_cap: float = 0.0
    shares_outstanding: int = 0
    timestamp: datetime = field(default_factory=datetime.now)
    # Extended data
    fundamentals: Dict = field(default_factory=dict)
    technicals: Dict = field(default_factory=dict)
    news: List[Dict] = field(default_factory=list)
    options_chain: Dict = field(default_factory=dict)
    level2: Dict = field(default_factory=dict)
    time_sales: List[Dict] = field(default_factory=list)
    # Crosshair sync
    crosshair: CrosshairState = field(default_factory=CrosshairState)


class TickerLink:
    """
    Global ticker state manager.
    All components subscribe to ticker changes via callbacks.
    """

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True

        # Core state
        self._ticker: str = "AAPL"
        self._snapshot: TickerSnapshot = TickerSnapshot(ticker="AAPL")
        self._watchlist: List[str] = [
            "AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "TSLA",
            "JPM", "V", "UNH", "JNJ", "PG", "HD", "MA", "AVGO"
        ]

        # Callbacks for reactive updates
        self._ticker_callbacks: List[Callable[[str], None]] = []
        self._snapshot_callbacks: List[Callable[[TickerSnapshot], None]] = []
        self._watchlist_callbacks: List[Callable[[List[str]], None]] = []
        self._crosshair_callbacks: List[Callable[[CrosshairState], None]] = []

        # Initialize from session state
        self._sync_from_session()

    def _sync_from_session(self):
        """Sync internal state from Streamlit session state."""
        if 'linked_ticker' in st.session_state:
            self._ticker = st.session_state['linked_ticker']
        if 'linked_watchlist' in st.session_state:
            self._watchlist = st.session_state['linked_watchlist']

    def _sync_to_session(self):
        """Sync internal state to Streamlit session state."""
        st.session_state['linked_ticker'] = self._ticker
        st.session_state['linked_watchlist'] = self._watchlist

    # ============================================================
    # TICKER MANAGEMENT
    # ============================================================

    @property
    def ticker(self) -> str:
        return self._ticker

    def set_ticker(self, ticker: str) -> None:
        """Set the active ticker and notify all subscribers."""
        ticker = ticker.upper().strip()
        if ticker == self._ticker:
            return

        self._ticker = ticker
        self._snapshot.ticker = ticker
        self._sync_to_session()

        # Notify callbacks
        for cb in self._ticker_callbacks:
            try:
                cb(ticker)
            except Exception:
                pass

    def add_to_watchlist(self, ticker: str) -> None:
        """Add ticker to watchlist."""
        ticker = ticker.upper().strip()
        if ticker not in self._watchlist:
            self._watchlist.append(ticker)
            self._sync_to_session()
            for cb in self._watchlist_callbacks:
                try:
                    cb(self._watchlist)
                except Exception:
                    pass

    def remove_from_watchlist(self, ticker: str) -> None:
        """Remove ticker from watchlist."""
        ticker = ticker.upper().strip()
        if ticker in self._watchlist:
            self._watchlist.remove(ticker)
            self._sync_to_session()
            for cb in self._watchlist_callbacks:
                try:
                    cb(self._watchlist)
                except Exception:
                    pass

    def set_watchlist(self, watchlist: List[str]) -> None:
        """Replace entire watchlist."""
        self._watchlist = [t.upper().strip() for t in watchlist]
        self._sync_to_session()
        for cb in self._watchlist_callbacks:
            try:
                cb(self._watchlist)
            except Exception:
                pass

    @property
    def watchlist(self) -> List[str]:
        return self._watchlist.copy()

    # ============================================================
    # SNAPSHOT MANAGEMENT
    # ============================================================

    @property
    def snapshot(self) -> TickerSnapshot:
        return self._snapshot

    def update_snapshot(self, **kwargs) -> None:
        """Update snapshot fields and notify subscribers."""
        for key, value in kwargs.items():
            if hasattr(self._snapshot, key):
                setattr(self._snapshot, key, value)
        self._snapshot.timestamp = datetime.now()
        for cb in self._snapshot_callbacks:
            try:
                cb(self._snapshot)
            except Exception:
                pass

    def update_from_quote(self, quote: Dict) -> None:
        """Update snapshot from a quote dictionary."""
        mapping = {
            'price': 'price',
            'change': 'change',
            'change_pct': 'change_pct',
            'volume': 'volume',
            'avg_volume': 'avg_volume',
            'bid': 'bid',
            'ask': 'ask',
            'bid_size': 'bid_size',
            'ask_size': 'ask_size',
            'high': 'high',
            'low': 'low',
            'open': 'open',
            'prev_close': 'prev_close',
            'vwap': 'vwap',
            'market_cap': 'market_cap',
            'shares_outstanding': 'shares_outstanding',
        }
        updates = {}
        for src_key, dst_key in mapping.items():
            if src_key in quote and quote[src_key] is not None:
                updates[dst_key] = quote[src_key]
        if updates:
            self.update_snapshot(**updates)

    # ============================================================
    # CALLBACK REGISTRATION
    # ============================================================

    def on_ticker_change(self, callback: Callable[[str], None]) -> Callable[[], None]:
        """Register callback for ticker changes. Returns unsubscribe function."""
        self._ticker_callbacks.append(callback)
        return lambda: self._ticker_callbacks.remove(callback)

    def on_snapshot_change(self, callback: Callable[[TickerSnapshot], None]) -> Callable[[], None]:
        """Register callback for snapshot updates. Returns unsubscribe function."""
        self._snapshot_callbacks.append(callback)
        return lambda: self._snapshot_callbacks.remove(callback)

    def on_watchlist_change(self, callback: Callable[[List[str]], None]) -> Callable[[], None]:
        """Register callback for watchlist changes. Returns unsubscribe function."""
        self._watchlist_callbacks.append(callback)
        return lambda: self._watchlist_callbacks.remove(callback)

    def on_crosshair_change(self, callback: Callable[[CrosshairState], None]) -> Callable[[], None]:
        """Register callback for crosshair updates. Returns unsubscribe function."""
        self._crosshair_callbacks.append(callback)
        return lambda: self._crosshair_callbacks.remove(callback)

    def update_crosshair(self, timeframe: str, x: float, y: float, visible: bool = True, hovered_bar: Dict = None) -> None:
        """Update crosshair state and notify subscribers."""
        self._snapshot.crosshair.timeframe = timeframe
        self._snapshot.crosshair.x = x
        self._snapshot.crosshair.y = y
        self._snapshot.crosshair.visible = visible
        if hovered_bar:
            self._snapshot.crosshair.hovered_bar = hovered_bar

        for cb in self._crosshair_callbacks:
            try:
                cb(self._snapshot.crosshair)
            except Exception:
                pass


# Global singleton instance
_ticker_link: Optional['TickerLink'] = None


def get_ticker_link() -> 'TickerLink':
    """Get or create global TickerLink instance."""
    global _ticker_link
    if _ticker_link is None:
        _ticker_link = TickerLink()
    return _ticker_link


# ============================================================
# REACTIVE COMPONENT HELPERS
# ============================================================

def use_ticker_link() -> TickerLink:
    """Streamlit-compatible hook to get ticker link instance."""
    return get_ticker_link()


def render_ticker_selector(
    key: str = "ticker_selector",
    label: str = "Ticker",
    width: str = "200px",
) -> str:
    """Render a ticker selector that updates global ticker link."""
    link = get_ticker_link()
    current = link.ticker

    # Custom input with autocomplete
    ticker = st.text_input(
        label,
        value=current,
        key=key,
        placeholder="Enter ticker (e.g., AAPL)",
        help="Type a ticker symbol and press Enter",
        label_visibility="collapsed" if not label else "visible",
    )

    if ticker and ticker.upper() != current:
        get_ticker_link().set_ticker(ticker)

    return ticker.upper()


def render_watchlist_manager(
    key: str = "watchlist_manager",
    max_visible: int = 10,
) -> None:
    """Render watchlist manager with add/remove/reorder."""
    link = get_ticker_link()
    watchlist = link.watchlist

    st.markdown("### 👁️ Watchlist")

    # Add new
    col1, col2 = st.columns([3, 1])
    with col1:
        new_ticker = st.text_input(
            "Add ticker",
            placeholder="e.g., GOOGL",
            key=f"{key}_add",
            label_visibility="collapsed",
        )
    with col2:
        if st.button("➕ Add", key=f"{key}_add_btn", use_container_width=True):
            if new_ticker:
                link.add_to_watchlist(new_ticker)
                st.rerun()

    # Display watchlist with drag handles (simplified)
    for i, tk in enumerate(watchlist[:max_visible]):
        cols = st.columns([1, 4, 1, 1, 1])
        with cols[0]:
            st.write(f"{i+1}.")
        with cols[1]:
            if st.button(tk, key=f"{key}_wl_{tk}", use_container_width=True):
                get_ticker_link().set_ticker(tk)
        with cols[2]:
            st.caption(f"${link.snapshot.price:,.2f}" if link.snapshot.ticker == tk else "")
        with cols[3]:
            if st.button("⬆️", key=f"{key}_up_{tk}", disabled=i==0, help="Move up"):
                watchlist[i], watchlist[i-1] = watchlist[i-1], watchlist[i]
                link.set_watchlist(watchlist)
                st.rerun()
        with cols[4]:
            if st.button("🗑️", key=f"{key}_del_{tk}", help="Remove"):
                link.remove_from_watchlist(tk)
                st.rerun()

    if len(watchlist) > max_visible:
        st.caption(f"... and {len(watchlist) - max_visible} more")


# ============================================================
# STREAMLIT INTEGRATION HELPERS
# ============================================================

def init_ticker_link_state() -> None:
    """Initialize ticker link state in session state."""
    if 'linked_ticker' not in st.session_state:
        st.session_state['linked_ticker'] = "AAPL"
    if 'linked_watchlist' not in st.session_state:
        st.session_state['linked_watchlist'] = [
            "AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "TSLA",
            "JPM", "V", "UNH", "JNJ", "PG", "HD", "MA", "AVGO"
        ]


def render_ticker_header() -> None:
    """Render a compact ticker header with price and quick actions."""
    link = get_ticker_link()
    snap = link.snapshot

    cols = st.columns([2, 2, 2, 2, 1, 1])
    with cols[0]:
        st.markdown(f"""
        <div style="font-size:1.2rem;font-weight:700;font-family:var(--font-mono);">
            {link.ticker}
        </div>
        """, unsafe_allow_html=True)
    with cols[1]:
        color = "#3FB950" if snap.change >= 0 else "#F85149"
        st.markdown(f"""
        <div style="font-size:1.1rem;font-weight:600;font-family:var(--font-mono);color:{color};">
            {snap.price:,.2f} <span style="font-size:0.85rem;">({snap.change_pct:+.2f}%)</span>
        </div>
        """, unsafe_allow_html=True)
    with cols[2]:
        st.metric("Vol", f"{snap.volume/1e6:.1f}M" if snap.volume else "—")
    with cols[3]:
        st.metric("VWAP", f"${snap.vwap:.2f}" if snap.vwap else "—")
    with cols[4]:
        if st.button("📈", key="open_chart", help="Open Chart Drawer", use_container_width=True):
            get_ticker_link().on_ticker_change(lambda t: None)  # trigger rerun
            st.session_state['show_chart'] = True
            st.rerun()
    with cols[5]:
        if st.button("📊", key="open_dom", help="Open DOM", use_container_width=True):
            st.session_state['show_dom'] = True
            st.rerun()