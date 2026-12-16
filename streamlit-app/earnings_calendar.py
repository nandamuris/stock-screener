"""
Earnings Calendar for Nandamuri Alpha Terminal
Fetches earnings data with estimates, revisions, and surprises
"""
import streamlit as st
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed
import json

# Cache duration: 4 hours for earnings data
EARNINGS_CACHE_TTL = 14400

@st.cache_data(ttl=EARNINGS_CACHE_TTL, show_spinner=False)
def fetch_earnings_calendar(days_ahead: int = 30, tickers: List[str] = None) -> List[Dict]:
    """
    Fetch earnings calendar for next N days
    Uses yfinance for basic data, supplements with estimates if available
    """
    earnings = []
    end_date = datetime.now() + timedelta(days=days_ahead)

    # Get tickers to check
    if tickers is None:
        # Use a default universe of major tickers
        tickers = [
            'AAPL', 'MSFT', 'NVDA', 'GOOGL', 'AMZN', 'META', 'TSLA', 'AVGO',
            'JPM', 'V', 'MA', 'UNH', 'JNJ', 'PG', 'XOM', 'CVX',
            'HD', 'KO', 'PEP', 'COST', 'WMT', 'DIS', 'NFLX', 'ADBE',
            'CRM', 'INTC', 'AMD', 'QCOM', 'TXN', 'AMAT', 'MU', 'LRCX',
            'BA', 'CAT', 'DE', 'HON', 'MMM', 'GE', 'RTX', 'LMT',
            'GS', 'MS', 'C', 'BAC', 'WFC', 'USB', 'PNC', 'TFC',
            'PFE', 'MRK', 'ABBV', 'TMO', 'DHR', 'BMY', 'AMGN', 'GILD',
            'VZ', 'T', 'TMUS', 'CHTR', 'CMCSA', 'DISH', 'SIRI',
            'ORCL', 'SAP', 'IBM', 'NOW', 'SNOW', 'PLTR', 'MDB', 'DDOG',
            'SHOP', 'SQ', 'PYPL', 'ADYEN', 'AFRM', 'UPST', 'SOFI', 'COIN'
        ]

    def fetch_ticker_earnings(ticker: str) -> Optional[Dict]:
        try:
            t = yf.Ticker(ticker)
            cal = t.calendar
            if cal is not None and not cal.empty:
                # yfinance calendar returns DataFrame with index as dates
                for date_str in cal.index:
                    try:
                        earn_date = pd.to_datetime(date_str)
                        if earn_date > datetime.now() and earn_date <= datetime.now() + timedelta(days=days_ahead):
                            row = cal.loc[date_str]
                            return {
                                'ticker': ticker,
                                'date': earn_date.strftime('%Y-%m-%d'),
                                'date_str': earn_date.strftime('%b %d'),
                                'time': row.get('Earnings Time', 'N/A'),
                                'eps_estimate': row.get('EPS Estimate', None),
                                'eps_actual': row.get('Reported EPS', None),
                                'surprise': row.get('Surprise(%)', None),
                                'revenue_estimate': row.get('Revenue Estimate', None),
                                'revenue_actual': row.get('Reported Revenue', None),
                                'market_cap': None  # Will fetch separately
                            }
                    except Exception:
                        continue
        except Exception:
            pass
        return None

    # Parallel fetch for speed
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {executor.submit(fetch_ticker_earnings, t): t for t in tickers}
        for future in as_completed(futures):
            result = future.result()
            if result:
                earnings.append(result)

    # Sort by date
    earnings.sort(key=lambda x: x['date'])
    return earnings

@st.cache_data(ttl=3600, show_spinner=False)
def fetch_earnings_details(ticker: str) -> Dict:
    """Fetch detailed earnings data for a specific ticker"""
    try:
        t = yf.Ticker(ticker)
        info = t.info

        # Get earnings history
        earnings_history = t.earnings_history
        if earnings_history is not None and not earnings_history.empty:
            history = earnings_history.to_dict('records')
        else:
            history = []

        return {
            'ticker': ticker,
            'next_earnings_date': info.get('earningsDate', [None])[0] if info.get('earningsDate') else None,
            'eps_estimate': info.get('forwardEps', None),
            'eps_current': info.get('trailingEps', None),
            'revenue_estimate': info.get('revenueEstimates', None),
            'target_price': info.get('targetMeanPrice', None),
            'recommendation': info.get('recommendationKey', None),
            'short_percent': info.get('shortPercentOfFloat', None),
            'earnings_history': history
        }
    except Exception:
        return {'ticker': ticker, 'error': 'Failed to fetch details'}

@st.cache_data(ttl=3600, show_spinner=False)
def fetch_earnings_surprises(tickers: List[str] = None) -> List[Dict]:
    """Fetch recent earnings surprises for tickers"""
    if tickers is None:
        return []

    surprises = []
    for ticker in tickers[:20]:  # Limit to 20 for speed
        try:
            t = yf.Ticker(ticker)
            earnings = t.earnings
            if earnings is not None and not earnings.empty:
                # Get last 4 quarters
                for _, row in earnings.tail(4).iterrows():
                    surprises.append({
                        'ticker': ticker,
                        'quarter': row.get('Quarter', 'N/A'),
                        'eps_estimate': row.get('EPS Estimate', None),
                        'eps_actual': row.get('Reported EPS', None),
                        'surprise_pct': row.get('Surprise(%)', None),
                        'revenue_estimate': row.get('Revenue Estimate', None),
                        'revenue_actual': row.get('Reported Revenue', None)
                    })
        except Exception:
            pass
    return surprises

def render_earnings_calendar(df: pd.DataFrame = None, days: int = 30):
    """Render earnings calendar UI"""
    st.markdown("### 📅 Earnings Calendar")

    # Filters
    col1, col2, col3 = st.columns([2, 1, 1])
    with col1:
        days_ahead = st.selectbox("Days Ahead", [7, 14, 30, 60, 90], index=2, key="earnings_days")
    with col2:
        filter_today = st.checkbox("Today Only", value=False, key="earnings_today")
    with col3:
        if st.button("🔄 Refresh", key="earnings_refresh"):
            st.cache_data.clear()
            st.rerun()

    # Fetch earnings
    with st.spinner(f"Fetching earnings for next {days_ahead} days..."):
        earnings = fetch_earnings_calendar(days_ahead)

    if filter_today:
        today_str = datetime.now().strftime('%Y-%m-%d')
        earnings = [e for e in earnings if e['date'] == today_str]

    if not earnings:
        st.info(f"No earnings scheduled for the next {days_ahead} days.")
        return

    # Group by date
    earnings_by_date = {}
    for e in earnings:
        date = e['date']
        if date not in earnings_by_date:
            earnings_by_date[date] = []
        earnings_by_date[date].append(e)

    # Display calendar
    for date_str, day_earnings in sorted(earnings_by_date.items()):
        earn_date = pd.to_datetime(date_str)
        date_display = earn_date.strftime('%a, %b %d')
        is_today = date_str == datetime.now().strftime('%Y-%m-%d')
        is_tomorrow = date_str == (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')

        badge = ""
        if is_today:
            badge = " <span class='badge badge-buy'>TODAY</span>"
        elif is_tomorrow:
            badge = " <span class='badge badge-hold'>TOMORROW</span>"

        st.markdown(f"""
        <div style="margin: 8px 0; padding: 8px; background: var(--t-bg-hover); border: 1px solid var(--t-border); border-radius: var(--radius-base);">
            <div style="font-weight: 600; color: var(--t-text-primary); display: flex; align-items: center; gap: 8px;">
                <span>{date_display}</span>{badge}
            </div>
        </div>
        """, unsafe_allow_html=True)

        # Earnings table for this day
        day_df = pd.DataFrame(day_earnings)
        display_cols = ['ticker', 'time', 'eps_estimate', 'eps_actual', 'surprise', 'revenue_estimate', 'revenue_actual']
        avail_cols = [c for c in display_cols if c in day_df.columns]

        if avail_cols:
            display_df = day_df[avail_cols].copy()
            display_df.columns = [c.replace('_', ' ').title() for c in avail_cols]

            # Format surprise
            if 'Surprise' in display_df.columns:
                display_df['Surprise'] = display_df['Surprise'].apply(
                    lambda x: f"{x:+.1f}%" if pd.notna(x) else "—"
                )

            # Format estimates
            for col in ['Eps Estimate', 'Eps Actual', 'Revenue Estimate', 'Revenue Actual']:
                if col in display_df.columns:
                    display_df[col] = display_df[col].apply(
                        lambda x: f"${x:,.2f}" if pd.notna(x) and isinstance(x, (int, float)) else "—"
                    )

            st.dataframe(
                display_df.style.map(
                    lambda x: 'color: var(--t-signal-buy); font-weight: 600' if isinstance(x, str) and x.startswith('+') else
                              ('color: var(--t-signal-sell); font-weight: 600' if isinstance(x, str) and x.startswith('-') else ''),
                    subset=['Surprise'] if 'Surprise' in display_df.columns else []
                ),
                width='stretch',
                hide_index=True,
                height=min(40 * len(display_df) + 38, 300)
            )

        st.markdown("<br>", unsafe_allow_html=True)

def render_earnings_sidebar(df: pd.DataFrame = None):
    """Render earnings summary in sidebar"""
    st.markdown("---")
    st.markdown("### 📅 Upcoming Earnings")

    # Get next 7 days
    earnings = fetch_earnings_calendar(7)

    if not earnings:
        st.info("No earnings this week")
        return

    # Show next 5
    for e in earnings[:5]:
        earn_date = pd.to_datetime(e['date'])
        date_str = earn_date.strftime('%m/%d')
        time_str = e.get('time', 'N/A')

        # Check if today
        is_today = e['date'] == datetime.now().strftime('%Y-%m-%d')
        color = "var(--t-signal-buy)" if is_today else "var(--t-text-secondary)"

        st.markdown(f"""
        <div style="padding: 4px 0; border-bottom: 1px solid var(--t-border);">
            <div style="display: flex; justify-content: space-between; align-items: center;">
                <span style="font-weight: 600; color: {color};">{e['ticker']}</span>
                <span style="font-size: 0.7rem; color: var(--t-text-muted);">{date_str} {time_str}</span>
            </div>
            <div style="font-size: 0.65rem; color: var(--t-text-muted);">
                Est: {e.get('eps_estimate', 'N/A')} | {'Surprise: ' + str(e['surprise']) + '%' if e.get('surprise') else '—'}
            </div>
        </div>
        """, unsafe_allow_html=True)

def render_earnings_details_modal(ticker: str):
    """Render detailed earnings info for a ticker"""
    details = fetch_earnings_details(ticker)

    if 'error' in details:
        st.error(f"Could not fetch details for {ticker}")
        return

    st.markdown(f"### 📊 {ticker} Earnings Details")

    col1, col2, col3 = st.columns(3)
    with col1:
        if details.get('next_earnings_date'):
            st.metric("Next Earnings", pd.to_datetime(details['next_earnings_date']).strftime('%b %d, %Y'))
        if details.get('eps_estimate'):
            st.metric("EPS Estimate", f"${details['eps_estimate']:.2f}")
    with col2:
        if details.get('target_price'):
            st.metric("Target Price", f"${details['target_price']:.2f}")
        if details.get('eps_current'):
            st.metric("Trailing EPS", f"${details['eps_current']:.2f}")
    with col3:
        if details.get('recommendation'):
            st.metric("Recommendation", details['recommendation'].title())
        if details.get('short_percent'):
            st.metric("Short %", f"{details['short_percent']*100:.1f}%")

    if details.get('earnings_history'):
        st.markdown("### 📈 Earnings History")
        hist_df = pd.DataFrame(details['earnings_history'])
        if not hist_df.empty:
            st.dataframe(hist_df, width='stretch', hide_index=True)

# Auto-register for sidebar
def register_earnings_sidebar(df: pd.DataFrame = None):
    """Call this in sidebar to add earnings"""
    if 'earnings_sidebar_shown' not in st.session_state:
        st.session_state.earnings_sidebar_shown = True
        render_earnings_sidebar(df)