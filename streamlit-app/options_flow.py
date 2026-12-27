"""
Unusual Options Flow — Nandamuri Alpha Terminal
=================================================

Scans a universe of tickers via yfinance options chains and flags unusual activity:
- Volume vs Open Interest spikes (vol/OI >> 1 = new positions/sweeps)
- Large absolute volume (heavy tape)
- Put/Call ratio anomalies per ticker
- In-the-money sweeps (aggressive directional bets)

Zero new dependencies — uses yfinance (already installed).
"""

from __future__ import annotations

import pandas as pd
import yfinance as yf


def fetch_options_flow(ticker: str) -> dict:
    """
    Fetch and summarize options flow for a single ticker across near-term expirations.

    Returns a dict with:
      - ticker, spot_price
      - total_call_vol, total_put_vol, total_call_oi, total_put_oi
      - put_call_ratio (volume), put_call_ratio (OI)
      - unusual_contracts: DataFrame of contracts flagged as unusual
      - expirations_scanned
    """
    try:
        t = yf.Ticker(ticker)
        expirations = t.options or []
        if not expirations:
            return {'ticker': ticker, 'error': 'No options available'}

        hist = t.history(period="1d")
        if hist.empty:
            return {'ticker': ticker, 'error': 'No price data'}
        spot = float(hist['Close'].iloc[-1])

        total_c_vol = total_p_vol = 0.0
        total_c_oi = total_p_oi = 0.0
        unusual = []
        scanned = 0

        # Scan up to 6 nearest expirations (front-month focus = most flow)
        for exp in expirations[:6]:
            try:
                oc = t.option_chain(exp)
                calls = oc.calls.copy()
                puts = oc.puts.copy()
                scanned += 1

                for df, right in ((calls, 'call'), (puts, 'put')):
                    if df.empty:
                        continue
                    df = df.copy()
                    df['right'] = right
                    df['expiration'] = exp
                    df['ticker'] = ticker
                    df['spot'] = spot
                    df['vol_oi_ratio'] = df['volume'] / df['open_interest'].replace(0, pd.NA)

                    c_vol = float(df['volume'].sum()) if 'volume' in df.columns else 0.0
                    c_oi = float(df['open_interest'].sum()) if 'open_interest' in df.columns else 0.0
                    if right == 'call':
                        total_c_vol += c_vol
                        total_c_oi += c_oi
                    else:
                        total_p_vol += c_vol
                        total_p_oi += c_oi

                    # Flag unusual contracts: high abs volume OR vol/OI > threshold with meaningful volume
                    threshold_vol = 50
                    threshold_vol_oi = 5.0
                    mask = (
                        (df['volume'].fillna(0) >= threshold_vol) |
                        ((df['vol_oi_ratio'] >= threshold_vol_oi) & (df['volume'].fillna(0) >= 10))
                    )
                    for _, row in df[mask].iterrows():
                        unusual.append({
                            'ticker': ticker,
                            'expiration': exp,
                            'right': right.upper(),
                            'strike': float(row['strike']),
                            'bid': float(row.get('bid', 0) or 0),
                            'ask': float(row.get('ask', 0) or 0),
                            'last': float(row.get('lastPrice', 0) or 0),
                            'volume': int(row.get('volume', 0) or 0),
                            'open_interest': int(row.get('open_interest', 0) or 0),
                            'vol_oi': float(row['vol_oi_ratio']) if pd.notna(row.get('vol_oi_ratio')) else 0.0,
                            'implied_vol': float(row.get('impliedVolatility', 0) or 0),
                            'in_the_money': bool(
                                (right == 'call' and row['strike'] < spot) or
                                (right == 'put' and row['strike'] > spot)
                            ),
                        })
            except Exception:
                continue

        pc_vol = (total_p_vol / total_c_vol) if total_c_vol > 0 else 0.0
        pc_oi = (total_p_oi / total_c_oi) if total_c_oi > 0 else 0.0

        unusual_df = pd.DataFrame(unusual)
        if not unusual_df.empty:
            unusual_df = unusual_df.sort_values('volume', ascending=False)

        return {
            'ticker': ticker,
            'spot_price': spot,
            'total_call_vol': int(total_c_vol),
            'total_put_vol': int(total_p_vol),
            'total_call_oi': int(total_c_oi),
            'total_put_oi': int(total_p_oi),
            'put_call_ratio_vol': round(pc_vol, 3),
            'put_call_ratio_oi': round(pc_oi, 3),
            'unusual_contracts': unusual_df,
            'expirations_scanned': scanned,
        }
    except Exception as e:
        return {'ticker': ticker, 'error': str(e)}


def scan_universe_flow(tickers, max_tickers=40, min_vol=25, min_vol_oi=3.0):
    """
    Scan a list of tickers for unusual options flow.

    Returns a summary DataFrame (one row per ticker with flow stats) and
    a combined DataFrame of all unusual contracts.
    """
    summaries = []
    all_unusual = []

    for tk in list(tickers)[:max_tickers]:
        res = fetch_options_flow(tk)
        if 'error' in res:
            continue
        summaries.append({
            'ticker': tk,
            'spot': round(res['spot_price'], 2),
            'call_vol': res['total_call_vol'],
            'put_vol': res['total_put_vol'],
            'call_oi': res['total_call_oi'],
            'put_oi': res['total_put_oi'],
            'pc_vol': res['put_call_ratio_vol'],
            'pc_oi': res['put_call_ratio_oi'],
            'unusual_count': len(res['unusual_contracts']),
            'expirations': res['expirations_scanned'],
        })
        uc = res['unusual_contracts']
        if isinstance(uc, pd.DataFrame) and not uc.empty:
            uc = uc[(uc['volume'] >= min_vol) & (uc['vol_oi'] >= min_vol_oi)]
            if not uc.empty:
                all_unusual.append(uc)

    summary_df = pd.DataFrame(summaries)
    if not summary_df.empty:
        summary_df = summary_df.sort_values('put_vol', ascending=False)

    if all_unusual:
        unusual_df = pd.concat(all_unusual, ignore_index=True).sort_values('volume', ascending=False)
    else:
        unusual_df = pd.DataFrame(columns=[
            'ticker', 'expiration', 'right', 'strike', 'bid', 'ask', 'last', 'volume',
            'open_interest', 'vol_oi', 'implied_vol', 'in_the_money'
        ])

    return summary_df, unusual_df


def render_options_flow(df_universe: pd.DataFrame) -> None:
    """Full render block for the '📈 Options Flow' page."""
    import streamlit as st
    import plotly.graph_objects as go

    st.markdown('<div class="section-title">Unusual Options Flow</div>', unsafe_allow_html=True)
    st.caption(
        "Scans yfinance options chains for unusual activity: heavy volume, "
        "volume >> open interest (new positions/sweeps), and put/call ratio spikes. "
        "Front-month expirations scanned first."
    )

    # Controls
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        max_tk = st.slider("Max tickers to scan", 10, 80, 40, 10, key="of_max_tk")
    with c2:
        min_vol = st.slider("Min contract volume", 0, 500, 25, 25, key="of_min_vol")
    with c3:
        min_voi = st.slider("Min vol/OI ratio", 0.0, 20.0, 3.0, 0.5, key="of_min_voi")
    with c4:
        scan_btn = st.button("🔍 Scan Flow", use_container_width=True, type="primary", key="of_scan")

    if 'of_summary' not in st.session_state or scan_btn:
        with st.spinner("Scanning options chains — this can take a moment..."):
            universe = (
                df_universe['ticker'].unique().tolist()
                if df_universe is not None and 'ticker' in df_universe.columns
                else []
            )
            summary_df, unusual_df = scan_universe_flow(
                universe, max_tickers=max_tk, min_vol=min_vol, min_vol_oi=min_voi
            )
            st.session_state['of_summary'] = summary_df
            st.session_state['of_unusual'] = unusual_df

    summary_df = st.session_state.get('of_summary', pd.DataFrame())
    unusual_df = st.session_state.get('of_unusual', pd.DataFrame())

    if summary_df.empty:
        st.info("No options data available. Click 'Scan Flow' to run the scan.")
        return

    # ---- Summary metrics ----
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.metric("Tickers scanned", int(len(summary_df)))
    with c2:
        st.metric("Total call volume", int(summary_df['call_vol'].sum()))
    with c3:
        st.metric("Total put volume", int(summary_df['put_vol'].sum()))
    with c4:
        agg_pc = (summary_df['put_vol'].sum() / summary_df['call_vol'].sum()) if summary_df['call_vol'].sum() > 0 else 0
        st.metric("Aggregate put/call (vol)", f"{agg_pc:.2f}")

    st.divider()

    # ---- Put/Call ratio bar chart ----
    st.markdown("#### Put/Call Volume Ratio by Ticker")
    pc_df = summary_df[summary_df['call_vol'] > 0].copy()
    if not pc_df.empty:
        pc_df = pc_df.sort_values('pc_vol', ascending=True).tail(25)
        colors = ['#f85149' if v > 1.2 else ('#3fb950' if v < 0.8 else '#8b949e') for v in pc_df['pc_vol']]
        fig = go.Figure(go.Bar(
            x=pc_df['pc_vol'],
            y=pc_df['ticker'],
            orientation='h',
            marker_color=colors,
            hovertemplate="%{y}: %{x:.2f}<extra></extra>",
        ))
        fig.add_vline(x=1.0, line_dash="dash", line_color="#8b949e", annotation_text="neutral (1.0)",
                      annotation_position="top left")
        fig.update_layout(
            height=420,
            margin=dict(l=60, r=20, t=10, b=40),
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
            font=dict(size=11, color="#adbac7"),
            xaxis_title="Put / Call volume ratio",
            yaxis=dict(autorange="reversed"),
            xaxis=dict(gridcolor="#30363d"),
        )
        st.plotly_chart(fig, use_container_width=True, key="of_pc_chart")

    st.divider()

    # ---- Ticker summary table ----
    st.markdown("#### Flow Summary by Ticker")
    disp = summary_df.copy()
    disp['pc_vol'] = disp['pc_vol'].round(2)
    disp['pc_oi'] = disp['pc_oi'].round(2)
    st.dataframe(
        disp,
        use_container_width=True,
        hide_index=True,
        column_config={
            'ticker': 'Ticker',
            'spot': st.column_config.NumberColumn('Spot', format="%.2f"),
            'call_vol': 'Call Vol',
            'put_vol': 'Put Vol',
            'call_oi': 'Call OI',
            'put_oi': 'Put OI',
            'pc_vol': 'P/C Vol',
            'pc_oi': 'P/C OI',
            'unusual_count': 'Unusual Contracts',
            'expirations': 'Exps',
        },
    )

    st.divider()

    # ---- Unusual contracts detail ----
    st.markdown("#### Unusual Contracts (vol ≥ filter, vol/OI ≥ filter)")
    if unusual_df.empty:
        st.info("No unusual contracts found with current filters.")
    else:
        tk_opts = unusual_df['ticker'].unique().tolist()
        sel = st.multiselect("Filter tickers", tk_opts, default=[], key="of_tk_filter")
        view = unusual_df if not sel else unusual_df[unusual_df['ticker'].isin(sel)]

        st.dataframe(
            view.head(100),
            use_container_width=True,
            hide_index=True,
            column_config={
                'ticker': 'Ticker',
                'expiration': 'Exp',
                'right': 'Type',
                'strike': st.column_config.NumberColumn('Strike', format="%.2f"),
                'bid': st.column_config.NumberColumn('Bid', format="%.2f"),
                'ask': st.column_config.NumberColumn('Ask', format="%.2f"),
                'last': st.column_config.NumberColumn('Last', format="%.2f"),
                'volume': 'Volume',
                'open_interest': 'OI',
                'vol_oi': st.column_config.NumberColumn('Vol/OI', format="%.2f"),
                'implied_vol': st.column_config.NumberColumn('IV', format="%.1f%%"),
                'in_the_money': 'ITM',
            },
        )
        st.caption(f"Showing top {min(len(view), 100)} of {len(view)} unusual contracts.")
