"""
Ticker 360° Panel — One-Glance Company Intelligence
=====================================================
Pulls together for a single ticker:
  - Company profile (name, sector, industry, market cap, CEO, description, website)
  - Analyst consensus (price target mean/median/high/low, rating distribution)
  - Short interest (% float shorted, shares short, days to cover)
  - Upcoming earnings (date, estimates, historical surprises)
  - Recent insider trades (Form 4 buys/sells)

Data sources (graceful fallbacks):
  - FMP (via shared/nandamuri_shared/data) when FMP_API_KEY set
  - yfinance info / analyst / earnings_calendar / insider / short interest
  - data_provider (professional bars for context)
"""
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "src"))

try:
    from nandamuri_shared.data.fetcher import YahooFinanceFetcher
    SHARED_FETCHER_AVAILABLE = True
except Exception:
    SHARED_FETCHER_AVAILABLE = False

try:
    from nandamuri_shared.data.fmp_analyst_fetcher import FMPAnalystFetcher
    FMP_ANALYST_AVAILABLE = True
except Exception:
    FMP_ANALYST_AVAILABLE = False

try:
    import yfinance as yf
    YF_AVAILABLE = True
except Exception:
    YF_AVAILABLE = False


def _theme() -> Dict:
    t = st.session_state.get("T") or {}
    defaults = {
        "bg": "#1c2128", "card": "#22272e", "header": "#2d333b",
        "border": "#444c56", "text": "#adbac7", "bright": "#cdd9e1",
        "green": "#3fb950", "red": "#f85149", "blue": "#539bf5",
        "yellow": "#dbab09", "purple": "#a371f7", "cyan": "#39c5cf",
        "plotly": "plotly_dark", "grid": "#444c56",
    }
    defaults.update({k: v for k, v in t.items() if k in defaults})
    return defaults


@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_yf_profile(ticker: str) -> Dict:
    """Company profile, market cap, description, analyst targets, short interest."""
    out = {
        "name": ticker, "sector": "—", "industry": "—", "market_cap": None,
        "description": "", "website": "", "ceo": "—", "employees": None,
        "pe_ratio": None, "dividend_yield": None, "beta": None,
        "target_mean": None, "target_high": None, "target_low": None,
        "target_median": None, "recommendation": "—", "num_analysts": None,
        "short_pct_float": None, "short_shares": None, "days_to_cover": None,
        "shares_outstanding": None,
    }
    if not YF_AVAILABLE:
        return out
    try:
        info = yf.Ticker(ticker).info or {}
        out.update({
            "name": info.get("longName") or info.get("shortName") or ticker,
            "sector": info.get("sector", "—"),
            "industry": info.get("industry", "—"),
            "market_cap": info.get("marketCap"),
            "description": (info.get("longBusinessSummary") or "")[:600],
            "website": info.get("website", ""),
            "ceo": "—",
            "employees": info.get("fullTimeEmployees"),
            "pe_ratio": info.get("trailingPE"),
            "dividend_yield": (info.get("dividendYield") or 0) * 100 if info.get("dividendYield") else None,
            "beta": info.get("beta"),
            "target_mean": info.get("targetMeanPrice"),
            "target_high": info.get("targetHighPrice"),
            "target_low": info.get("targetLowPrice"),
            "target_median": info.get("targetMedianPrice"),
            "recommendation": info.get("recommendationKey", "—"),
            "num_analysts": info.get("numberOfAnalystOpinions"),
            "short_pct_float": (info.get("shortPercentOfFloat") or 0) * 100 if info.get("shortPercentOfFloat") else None,
            "short_shares": info.get("sharesShort"),
            "days_to_cover": info.get("shortRatio"),
            "shares_outstanding": info.get("sharesOutstanding"),
        })
        # CEO from officers if available
        for off in (info.get("companyOfficers") or []):
            title = (off.get("title") or "").lower()
            if "chief executive" in title or title == "ceo":
                out["ceo"] = off.get("name", "—")
                break
    except Exception:
        pass
    return out


@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_earnings(ticker: str) -> Dict:
    """Next earnings date + historical surprises."""
    out = {"next_date": None, "eps_estimate": None, "revenue_estimate": None,
           "history": pd.DataFrame()}
    if not YF_AVAILABLE:
        return out
    try:
        t = yf.Ticker(ticker)
        cal = getattr(t, "earnings_calendar", None)
        if cal is not None and not cal.empty:
            # Future rows first
            now = pd.Timestamp.now(tz=getattr(cal.index, "tz", None))
            future = cal[cal.index >= now.normalize()] if hasattr(cal.index, "normalize") else cal
            row = (future.iloc[0] if not future.empty else cal.iloc[-1])
            out["next_date"] = str(row.name)[:10] if hasattr(row, "name") else None
            out["eps_estimate"] = row.get("EPS Estimate")
            out["revenue_estimate"] = row.get("Revenue Estimate")
        hist = getattr(t, "earnings_history", None)
        if hist is not None and not hist.empty:
            out["history"] = hist.tail(8).copy()
    except Exception:
        pass
    return out


@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_insider(ticker: str) -> pd.DataFrame:
    """Recent insider transactions (Form 4)."""
    if not YF_AVAILABLE:
        return pd.DataFrame()
    try:
        df = yf.Ticker(ticker).insider_transactions
        if df is None or df.empty:
            return pd.DataFrame()
        df = df.sort_values("Start Date", ascending=False).head(10)
        cols = [c for c in ["Start Date", "Insider", "Position", "Transaction", "Shares", "Value"] if c in df.columns]
        return df[cols].copy()
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_analyst_ratings(ticker: str) -> pd.DataFrame:
    """Recent analyst upgrades/downgrades/initations."""
    if not YF_AVAILABLE:
        return pd.DataFrame()
    try:
        df = yf.Ticker(ticker).upgrades_downgrades
        if df is None or df.empty:
            return pd.DataFrame()
        df = df.sort_values(df.columns[0], ascending=False).head(8)
        return df.copy()
    except Exception:
        return pd.DataFrame()


def _fmt_money(v) -> str:
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "—"
    try:
        v = float(v)
    except Exception:
        return "—"
    if abs(v) >= 1e12:
        return f"${v/1e12:.2f}T"
    if abs(v) >= 1e9:
        return f"${v/1e9:.1f}B"
    if abs(v) >= 1e6:
        return f"${v/1e6:.0f}M"
    return f"${v:,.0f}"


def _fmt_pct(v, digits=1) -> str:
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "—"
    try:
        return f"{float(v):.{digits}f}%"
    except Exception:
        return "—"


def render_ticker_360(main_df: pd.DataFrame = None, T: Dict = None,
                      preselected: Optional[str] = None):
    """Render the Ticker 360° intelligence panel."""
    T = T or _theme()
    st.markdown('<div class="section-title">🔭 Ticker 360° — Company Intelligence</div>', unsafe_allow_html=True)
    st.caption("One-glance panel: profile, analyst consensus, short interest, earnings, and insider activity.")

    # Ticker selector
    tickers = []
    if main_df is not None and isinstance(main_df, pd.DataFrame) and not main_df.empty and 'ticker' in main_df.columns:
        tickers = sorted(main_df['ticker'].dropna().unique().tolist())

    c1, c2 = st.columns([1, 3])
    with c1:
        ticker = st.text_input("Ticker", value=(preselected or (tickers[0] if tickers else "AAPL")),
                               key="t360_ticker").upper().strip() or "AAPL"
    with c2:
        if tickers:
            ticker = st.selectbox("Or pick from screener", tickers,
                                  index=tickers.index(ticker) if ticker in tickers else 0,
                                  key="t360_select")
    st.markdown("---")

    with st.spinner(f"Loading {ticker} intelligence…"):
        profile = _fetch_yf_profile(ticker)
        earnings = _fetch_earnings(ticker)
        insider = _fetch_insider(ticker)
        ratings = _fetch_analyst_ratings(ticker)

    # --- Header: name + key stats ---
    st.markdown(f"### {profile['name']} ({ticker})")
    st.caption(f"{profile['sector']} · {profile['industry']} · {_fmt_money(profile['market_cap'])} market cap")

    h1, h2, h3, h4, h5, h6 = st.columns(6)
    h1.metric("Price Target (Mean)", f"${profile['target_mean']:.2f}" if profile['target_mean'] else "—")
    h2.metric("Analyst Rec.", (profile['recommendation'] or "—").replace("_", " ").title())
    h3.metric("Analysts", str(profile['num_analysts'] or "—"))
    h4.metric("P/E (TTM)", f"{profile['pe_ratio']:.1f}x" if profile['pe_ratio'] else "—")
    h5.metric("Div Yield", _fmt_pct(profile['dividend_yield'], 2))
    h6.metric("Beta", f"{profile['beta']:.2f}" if profile['beta'] else "—")

    # --- Two-column: Profile | Analyst targets ---
    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("### 🏢 Company Profile")
        st.markdown(f"**Sector:** {profile['sector']} · **Industry:** {profile['industry']}")
        st.markdown(f"**CEO:** {profile['ceo']}")
        if profile['employees']:
            st.markdown(f"**Employees:** {profile['employees']:,}")
        if profile['website']:
            st.markdown(f"**Website:** [{profile['website']}]({profile['website']})")
        if profile['description']:
            st.info(profile['description'])

    with col_b:
        st.markdown("### 🎯 Analyst Consensus")
        if profile['target_mean']:
            # Target range bar
            low = profile['target_low'] or profile['target_mean'] * 0.8
            high = profile['target_high'] or profile['target_mean'] * 1.2
            mean = profile['target_mean']
            median = profile['target_median'] or mean
            fig = go.Figure()
            fig.add_trace(go.Bar(
                x=[low, high], y=["Target Range"], orientation="h",
                marker_color=T["blue"], width=0.4,
                hovertemplate=f"Low ${low:.2f}<br>High ${high:.2f}<extra></extra>"
            ))
            fig.add_vline(x=mean, line_color=T["green"], line_width=3,
                          annotation_text=f"Mean ${mean:.2f}", annotation_font_color=T["green"])
            fig.add_vline(x=median, line_color=T["yellow"], line_width=2, line_dash="dash",
                          annotation_text=f"Median ${median:.2f}", annotation_font_color=T["yellow"])
            fig.update_layout(template=T["plotly"], height=220,
                              paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                              font=dict(color=T["text"], size=11),
                              xaxis_title="Price Target ($)", yaxis_title="",
                              title="Analyst Price Target Range")
            st.plotly_chart(fig, use_container_width=True, key=f"t360_target_{ticker}")
            st.caption(f"Range: ${low:.2f} – ${high:.2f} · Mean ${mean:.2f} · Median ${median:.2f}")
        else:
            st.info("No analyst price targets available.")

        if not ratings.empty:
            st.markdown("**Recent rating changes**")
            st.dataframe(ratings.head(5), use_container_width=True, hide_index=True)

    # --- Short interest + Earnings ---
    col_c, col_d = st.columns(2)
    with col_c:
        st.markdown("### 📊 Short Interest")
        s1, s2, s3 = st.columns(3)
        s1.metric("% Float Short", _fmt_pct(profile['short_pct_float'], 1))
        s2.metric("Shares Short", f"{profile['short_shares']:,}" if profile['short_shares'] else "—")
        s3.metric("Days to Cover", f"{profile['days_to_cover']:.1f}" if profile['days_to_cover'] else "—")
        pct = profile['short_pct_float'] or 0
        if pct >= 20:
            st.error("Heavy short interest — squeeze risk (and bearish consensus).")
        elif pct >= 10:
            st.warning("Elevated short interest — watch for covering rallies.")
        elif pct > 0:
            st.success("Normal short interest levels.")

    with col_d:
        st.markdown("### 📅 Earnings")
        if earnings['next_date']:
            st.markdown(f"**Next earnings:** {earnings['next_date']}")
            if earnings['eps_estimate'] is not None:
                st.caption(f"EPS estimate: {earnings['eps_estimate']} · Revenue est: {earnings['revenue_estimate']}")
            try:
                d = datetime.strptime(earnings['next_date'], "%Y-%m-%d")
                days_away = (d - datetime.now()).days
                if 0 <= days_away <= 7:
                    st.warning(f"⚠️ Earnings in {days_away} day(s) — binary event risk.")
            except Exception:
                pass
        else:
            st.caption("Next earnings date not available.")
        hist = earnings.get('history')
        if hist is not None and isinstance(hist, pd.DataFrame) and not hist.empty:
            st.markdown("**Recent earnings history**")
            st.dataframe(hist, use_container_width=True, hide_index=True)

    # --- Insider activity ---
    st.markdown("### 👤 Recent Insider Activity (Form 4)")
    if not insider.empty:
        st.dataframe(insider, use_container_width=True, hide_index=True)
        # Summarise buys vs sells by share count if columns present
        try:
            txn = insider['Transaction'].astype(str).str.lower() if 'Transaction' in insider.columns else pd.Series(dtype=str)
            buys = insider[txn.str.contains('buy|purchase', na=False)]
            sells = insider[txn.str.contains('sell|sale|dispose', na=False)]
            if 'Shares' in insider.columns:
                b_sh = pd.to_numeric(buys['Shares'], errors='coerce').sum()
                s_sh = pd.to_numeric(sells['Shares'], errors='coerce').sum()
                st.caption(f"Insider net (shown): {b_sh - s_sh:,.0f} shares  "
                           f"(buys {b_sh:,.0f} vs sells {s_sh:,.0f})")
        except Exception:
            pass
    else:
        st.caption("No recent insider transactions found.")


# Router export (supports both 2-arg and 3-arg dashboard call styles)
def render_ticker_360_router(*args, **kwargs):
    main_df, T = None, None
    if len(args) == 3:
        _, main_df, T = args
    elif len(args) == 2:
        a, b = args
        if isinstance(a, dict) and 'bg' in a and 'green' in a:
            T, main_df = a, b
        elif isinstance(b, dict) and 'bg' in b and 'green' in b:
            main_df, T = a, b
        else:
            main_df, T = a, b
    else:
        main_df = kwargs.get('main_df')
        T = kwargs.get('T')
    render_ticker_360(main_df, T)