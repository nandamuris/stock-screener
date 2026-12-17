"""
Time & Sales (Tape) Panel — Real-time Trade Flow
==================================================
Streaming trade tape with size/price/color coding and filtering.
"""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from datetime import datetime, timedelta
import random
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "src"))

from ticker_link import get_ticker_link


@dataclass
class Trade:
    """Single trade/print."""
    timestamp: datetime
    price: float
    size: int
    side: str  # 'buy', 'sell', 'unknown'
    condition: str = ''  # e.g., 'REG', 'FUT', 'OPR'
    exchange: str = ''
    trade_id: str = ''


@dataclass
class TapeData:
    """Collection of trades for tape display."""
    trades: List[Trade] = field(default_factory=list)
    ticker: str = ''
    last_update: datetime = field(default_factory=datetime.now)


class TapePanel:
    """Time & Sales streaming panel."""

    def __init__(self):
        self.max_trades = 500
        self.auto_scroll = True
        self.filters = {
            'min_size': 0,
            'side': 'all',  # 'all', 'buy', 'sell'
            'exchanges': 'all',
        }

    def fetch_tape(self, ticker: str, count: int = 200) -> List[Dict]:
        """Fetch recent trades (mock - replace with real feed)."""
        # In production: connect to Polygon, SIP, or broker WebSocket
        return self._generate_synthetic_tape(ticker, count)

    def _generate_synthetic_tape(self, ticker: str, count: int) -> List[Dict]:
        """Generate synthetic tape data for demo."""
        base_price = 150.0 + hash(ticker) % 200
        trades = []

        now = datetime.now()
        price = base_price

        for i in range(count):
            # Random walk
            change = random.uniform(-0.02, 0.02)
            price = round(price * (1 + change), 2)

            side = random.choice(['buy', 'sell', 'unknown'])
            size = random.randint(10, 5000) * 100
            time = datetime.now() - timedelta(seconds=count - i)
            exchange = random.choice(['NASDAQ', 'NYSE', 'ARCA', 'EDGX', 'BATS', 'IEX', 'MEMX'])
            condition = random.choice(['REG', '', 'FUT', 'OPR'])

            trades.append({
                'timestamp': time,
                'price': price,
                'size': size,
                'side': side,
                'condition': condition,
                'exchange': exchange,
                'trade_id': f"T{random.randint(100000, 999999)}",
            })

        return trades

    def render_tape(self, key_prefix: str = "tape") -> None:
        """Render the Time & Sales panel."""
        link = get_ticker_link()
        ticker = link.ticker

        st.markdown(f"### 📜 Time & Sales — {ticker}")

        # Controls
        c1, c2, c3, c4, c5 = st.columns(5)
        with c1:
            if st.button("🔄 Refresh", key=f"{key_prefix}_refresh"):
                st.rerun()
        with c2:
            self.auto_scroll = st.checkbox("Auto-scroll", value=self.auto_scroll, key=f"{key_prefix}_autoscroll")
        with c3:
            self.filters['min_size'] = st.number_input("Min Size", value=0, step=100, key=f"{key_prefix}_minsize")
        with c4:
            self.filters['side'] = st.selectbox("Side", ['all', 'buy', 'sell'], key=f"{key_prefix}_side")
        with c5:
            max_rows = st.selectbox("Rows", [50, 100, 200, 500], index=2, key=f"{key_prefix}_rows")

        # Fetch tape data
        with st.spinner("Loading tape..."):
            trades = self.fetch_tape(link.ticker, count=self.max_trades)

        # Apply filters
        filtered = []
        for t in trades:
            if t['size'] < self.filters['min_size']:
                continue
            if self.filters['side'] != 'all' and t['side'] != self.filters['side']:
                continue
            filtered.append(t)

        if not filtered:
            st.info("No trades match filters")
            return

        # Build display dataframe
        rows = []
        for t in reversed(filtered):  # Most recent first
            rows.append({
                'Time': t['timestamp'].strftime('%H:%M:%S.%f')[:-3],
                'Price': f"${t['price']:,.2f}",
                'Size': f"{t['size']:,}",
                'Side': t['side'].upper(),
                'Exch': t['exchange'],
                'Cond': t['condition'],
            })

        df = pd.DataFrame(rows)

        # Statistics row
        buy_vol = sum(t['size'] for t in filtered if t['side'] == 'buy')
        sell_vol = sum(t['size'] for t in filtered if t['side'] == 'sell')
        total_vol = buy_vol + sell_vol

        s1, s2, s3, s4 = st.columns(4)
        with s1:
            st.metric("Buy Vol", f"{buy_vol:,}")
        with s2:
            st.metric("Sell Vol", f"{sell_vol:,}")
        with s3:
            st.metric("Total", f"{total_vol:,}")
        with s4:
            imb = (buy_vol - sell_vol) / max(total_vol, 1) * 100
            st.metric("Imbalance", f"{imb:+.1f}%")

        # Render tape
        st.markdown("#### Tape")

        def style_side(val):
            if val == 'BUY':
                return 'color:#3FB950;font-weight:600'
            elif val == 'SELL':
                return 'color:#F85149;font-weight:600'
            return 'color:#FBB315;font-weight:600'

        styled = df.style.map(style_side, subset=['Side'])

        st.dataframe(
            styled,
            use_container_width=True,
            hide_index=True,
            height=400,
            key="tape_display",
        )

        # Volume profile of tape
        if len(filtered) > 10:
            self._render_tape_volume_profile(filtered)

    def _render_tape_volume_profile(self, trades: List[Dict]) -> None:
        """Render volume-at-price from tape."""
        if len(trades) < 10:
            return

        # Aggregate volume by price
        price_vol = {}
        for t in trades:
            p = t['price']
            price_vol[p] = price_vol.get(p, 0) + t['size']

        prices = sorted(price_vol.keys())
        volumes = [price_vol[p] for p in prices]

        fig = go.Figure(go.Bar(
            x=volumes,
            y=prices,
            orientation='h',
            marker_color='rgba(83, 155, 245, 0.3)',
            marker_line_color='#539BF5',
            marker_line_width=0.5,
            showlegend=False,
        ))

        fig.update_layout(
            template='plotly_dark',
            height=200,
            margin=dict(l=50, r=20, t=10, b=30),
            xaxis_title='Volume',
            yaxis_title='Price',
            showlegend=False,
        )

        st.plotly_chart(fig, use_container_width=True, config={'displayModeBar': False}, key="tape_vp")


def render_tape_panel(key_prefix: str = "tape") -> None:
    """Render tape panel with current linked ticker."""
    link = get_ticker_link()
    panel = TapePanel()
    panel.ticker = link.ticker
    panel.render_tape(key_prefix)