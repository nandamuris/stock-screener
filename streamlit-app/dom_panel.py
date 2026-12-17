"""
DOM / Level 2 Panel — Order Book Visualization
================================================
Level 2 order book heatmap, depth chart, and liquidity analysis.
"""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from typing import Optional, Dict, List
from dataclasses import dataclass, field
from typing import Dict, List, Optional
import sys
from pathlib import Path
import random
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "src"))

from ticker_link import get_ticker_link


@dataclass
class Level2Quote:
    """Single Level 2 quote."""
    price: float
    size: int
    market_maker: str
    side: str  # 'bid' or 'ask'
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class OrderBook:
    """Level 2 order book snapshot."""
    ticker: str
    bids: List[Dict] = field(default_factory=list)  # [{price, size, mm}]
    asks: List[Dict] = field(default_factory=list)
    timestamp: datetime = field(default_factory=datetime.now)
    spread: float = 0.0
    spread_pct: float = 0.0
    total_bid_volume: int = 0
    total_ask_volume: int = 0


class DOMPanel:
    """Level 2 DOM Panel with heatmap and depth chart."""

    def __init__(self):
        self.order_book: Optional[OrderBook] = None
        self.ticker: str = "AAPL"

    def fetch_level2(self, ticker: str) -> Optional[OrderBook]:
        """Fetch Level 2 data (mock for now - replace with real feed)."""
        # In production, connect to Polygon, IBKR, or other Level 2 feed
        # For now, generate synthetic order book
        return self._generate_synthetic_book(ticker)

    def _generate_synthetic_book(self, ticker: str) -> OrderBook:
        """Generate synthetic Level 2 data for demo."""
        base_price = 150.0 + hash(ticker) % 200  # Deterministic but varied
        spread = base_price * 0.0002  # 2 bps spread

        bids = []
        asks = []

        # Generate bid levels (below mid)
        for i in range(10):
            price = round(base_price - spread/2 - i * base_price * 0.0005, 2)
            size = random.randint(100, 10000) * 100
            mm = random.choice(['ARCA', 'NASDAQ', 'NYSE', 'EDGX', 'BATS', 'IEX'])
            bids.append({'price': price, 'size': size, 'mm': mm})

        # Generate ask levels (above mid)
        for i in range(10):
            price = round(base_price + spread/2 + i * base_price * 0.0005, 2)
            size = random.randint(100, 10000) * 100
            mm = random.choice(['ARCA', 'NASDAQ', 'NYSE', 'EDGX', 'BATS', 'IEX'])
            asks.append({'price': price, 'size': size, 'mm': mm})

        spread_val = asks[0]['price'] - bids[0]['price']
        mid = (asks[0]['price'] + bids[0]['price']) / 2
        spread_pct = (spread_val / mid) * 100

        return OrderBook(
            ticker=self.ticker,
            bids=bids,
            asks=asks,
            spread=spread_val,
            spread_pct=spread_pct,
            total_bid_volume=sum(b['size'] for b in bids),
            total_ask_volume=sum(a['size'] for a in asks),
        )

    def render_dom_panel(self, key_prefix: str = "dom") -> None:
        """Render the full DOM panel."""
        link = get_ticker_link()
        ticker = link.ticker

        st.markdown(f"### 📊 Level 2 — {ticker}")

        # Fetch order book
        if st.button("🔄 Refresh", key=f"{key_prefix}_refresh"):
            st.rerun()

        with st.spinner("Loading Level 2..."):
            book = self.fetch_level2(ticker)

        if not book:
            st.error("Failed to load Level 2 data")
            return

        # Summary metrics
        s1, s2, s3, s4 = st.columns(4)
        with s1:
            st.metric("Spread", f"${book.spread:.4f}", f"{book.spread_pct:.3f}%")
        with s2:
            st.metric("Bid Vol", f"{book.total_bid_volume:,}")
        with s3:
            st.metric("Ask Vol", f"{book.total_ask_volume:,}")
        with s4:
            imb = (book.total_bid_volume - book.total_ask_volume) / max(book.total_bid_volume + book.total_ask_volume, 1) * 100
            st.metric("Imbalance", f"{imb:+.1f}%")

        # Depth chart
        self._render_depth_chart(book, key_prefix)

        # Level 2 table
        self._render_level2_table(book, key_prefix)

        # Liquidity heatmap
        self._render_liquidity_heatmap(book, key_prefix)

    def _render_depth_chart(self, book: OrderBook, key_prefix: str) -> None:
        """Render order book depth chart."""
        fig = go.Figure()

        # Cumulative bid volume (from best bid down)
        bid_prices = [b['price'] for b in book.bids]
        bid_sizes = [b['size'] for b in book.bids]
        cum_bid = np.cumsum(bid_sizes[::-1])[::-1]

        # Cumulative ask volume (from best ask up)
        ask_prices = [a['price'] for a in book.asks]
        ask_sizes = [a['size'] for a in book.asks]
        cum_ask = np.cumsum(ask_sizes)

        fig.add_trace(go.Scatter(
            x=bid_prices, y=cum_bid,
            fill='tozeroy', mode='lines',
            line=dict(color='#3FB950', width=2),
            fillcolor='rgba(63, 185, 80, 0.15)',
            name='Bids',
            hovertemplate='Price: $%{x:.2f}<br>Cum Vol: %{y:,}<extra></extra>'
        ))

        fig.add_trace(go.Scatter(
            x=ask_prices, y=cum_ask,
            fill='tozeroy', mode='lines',
            line=dict(color='#F85149', width=2),
            fillcolor='rgba(248, 81, 73, 0.15)',
            name='Asks',
            hovertemplate='Price: $%{x:.2f}<br>Cum Vol: %{y:,}<extra></extra>'
        ))

        # Mid price line
        mid = (book.bids[0]['price'] + book.asks[0]['price']) / 2
        fig.add_vline(x=mid, line_dash='dash', line_color='#FBB315', opacity=0.5)

        fig.update_layout(
            template='plotly_dark',
            height=300,
            margin=dict(l=50, r=20, t=10, b=30),
            xaxis_title='Price',
            yaxis_title='Cumulative Volume',
            showlegend=True,
            hovermode='x unified',
            dragmode='zoom',
        )

        st.plotly_chart(fig, use_container_width=True, config={'displayModeBar': False}, key=f"{key_prefix}_depth")

    def _render_level2_table(self, book: OrderBook, key_prefix: str) -> None:
        """Render Level 2 table with heatmap coloring."""
        st.markdown("#### Level 2 Quotes")

        # Prepare data
        max_bid_size = max(b['size'] for b in book.bids) if book.bids else 1
        max_ask_size = max(a['size'] for a in book.asks) if book.asks else 1

        rows = []
        for i in range(max(len(book.bids), len(book.asks))):
            row = {}

            # Bid side
            if i < len(book.bids):
                b = book.bids[i]
                row['Bid Size'] = f"{b['size']:,}"
                row['Bid Price'] = f"${b['price']:.2f}"
                row['Bid MM'] = b['mm']
            else:
                row['Bid Size'] = ''
                row['Bid Price'] = ''
                row['Bid MM'] = ''

            # Ask side
            if i < len(book.asks):
                a = book.asks[i]
                row['Ask Price'] = f"${a['price']:.2f}"
                row['Ask Size'] = f"{a['size']:,}"
                row['Ask MM'] = a['mm']
            else:
                row['Ask Price'] = ''
                row['Ask Size'] = ''
                row['Ask MM'] = ''

            rows.append(row)

        df = pd.DataFrame(rows)

        # Style with heatmap
        def style_bid_size(val):
            if not val: return ''
            try:
                v = int(val.replace(',', ''))
                intensity = min(v / max([int(b['size'].replace(',', '')) for b in [{'size': b['size']} for b in book.bids]] or [1]), 1.0)
                return f'background:rgba(63,185,80,{0.1+0.3*intensity});color:#3FB950;font-weight:600'
            except: return ''

        def style_ask_size(val):
            if not val: return ''
            try:
                v = int(val.replace(',', ''))
                intensity = min(v / max([int(a['size'].replace(',', '')) for a in [{'size': a['size']} for a in book.asks]] or [1]), 1.0)
                return f'background:rgba(248,81,73,{0.1+0.3*intensity});color:#F85149;font-weight:600'
            except: return ''

        styled = df.style.format({
            'Bid Size': lambda x: f"{int(x.replace(',','')):,}" if x else '',
            'Ask Size': lambda x: f"{int(x.replace(',','')):,}" if x else '',
        }).map(style_bid_size, subset=['Bid Size']).map(style_ask_size, subset=['Ask Size'])

        st.dataframe(styled, use_container_width=True, hide_index=True, key=f"{key_prefix}_l2table")

    def _render_liquidity_heatmap(self, book: OrderBook, key_prefix: str) -> None:
        """Render liquidity heatmap across price levels."""
        # Combine bid/ask for heatmap
        prices = []
        volumes = []
        sides = []

        for b in book.bids:
            prices.append(b['price'])
            volumes.append(b['size'])
            sides.append('Bid')

        for a in book.asks:
            prices.append(a['price'])
            volumes.append(a['size'])
            sides.append('Ask')

        if not prices:
            return

        # Create heatmap
        fig = go.Figure(go.Heatmap(
            x=prices,
            y=['Volume'] * len(prices),
            z=[volumes],
            colorscale=[
                [0, 'rgba(63,185,80,0.1)'],
                [0.5, 'rgba(63,185,80,0.5)'],
                [1, 'rgba(63,185,80,1)'],
            ],
            showscale=False,
            hovertemplate='Price: $%{x:.2f}<br>Volume: %{z:,}<extra></extra>',
        ))

        fig.update_layout(
            template='plotly_dark',
            height=120,
            margin=dict(l=50, r=20, t=10, b=30),
            xaxis_title='Price',
            yaxis=dict(showticklabels=False),
            showlegend=False,
        )

        st.plotly_chart(fig, use_container_width=True, config={'displayModeBar': False}, key=f"{key_prefix}_heatmap")


def render_dom_panel(key_prefix: str = "dom") -> None:
    """Render DOM panel with current linked ticker."""
    link = get_ticker_link()
    panel = DOMPanel()
    panel.ticker = link.ticker
    panel.render_dom_panel(key_prefix)