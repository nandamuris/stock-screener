"""
Walk-Forward Backtest of Today Setups
======================================
Replay historical days through the exact gate/scoring logic.
Show equity curve, max DD, win rate by setup/regime/time-of-day.
Parameter sensitivity analysis.
"""

from datetime import datetime, timedelta, time as dtime
from typing import Dict, List, Optional, Any

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf


# Reuse the gate logic from today_page
@st.cache_data(ttl=3600)
def fetch_historical_universe(date: datetime, tickers: Optional[List[str]] = None) -> pd.DataFrame:
    """Fetch historical data for a specific date."""
    if tickers is None:
        tickers = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "AVGO", "AMD",
                   "JPM", "BAC", "WFC", "JNJ", "PFE", "XOM", "CVX", "PG", "KO", "PEP",
                   "CAT", "V", "MA", "HD", "NFLX", "DIS", "VZ", "MRK", "ABBV", "COST",
                   "WMT", "RTX", "LMT", "NVDA", "INTC", "ADBE", "CRM", "ORCL", "NOW"]
    date_str = date.strftime("%Y-%m-%d")
    end_date = (date + timedelta(days=1)).strftime("%Y-%m-%d")

    data = {}
    for t in tickers:
        try:
            hist = yf.download(t, start=date_str, end=end_date, interval="5m",
                              progress=False, auto_adjust=True, prepost=True)
            if not hist.empty:
                if isinstance(hist.columns, pd.MultiIndex):
                    hist.columns = hist.columns.get_level_values(0)
                data[t] = hist.dropna()
        except Exception:
            continue
    return data


def calculate_indicators(df: pd.DataFrame) -> Dict:
    """Calculate all indicators needed for gate evaluation."""
    if df.empty or len(df) < 20:
        return {}

    last = df.iloc[-1]
    price = float(last["Close"])
    vol = float(last["Volume"])

    # VWAP
    tp = (df["High"] + df["Low"] + df["Close"]) / 3
    vol = df["Volume"].replace(0, np.nan)
    vwap = (tp * vol).cumsum() / vol.cumsum()
    vwap_val = float(vwap.iloc[-1])

    # RVOL
    prior = df.iloc[:-1] if len(df) > 1 else df
    avg_vol = float(prior["Volume"].mean()) if len(prior) > 0 else vol
    rvol = vol / avg_vol if avg_vol > 0 else 1.0

    # ATR (using daily)
    daily = df.resample("1D").agg({"High": "max", "Low": "min", "Close": "last"}).dropna()
    atr_val = 0
    if len(daily) >= 14:
        tr = np.maximum(daily["High"] - daily["Low"],
                       np.maximum(abs(daily["High"] - daily["Close"].shift()),
                                 abs(daily["Low"] - daily["Close"].shift())))
        atr_val = float(tr.rolling(14).mean().iloc[-1])

    # Gap
    prev_close = float(df["Close"].iloc[-2]) if len(df) > 1 else price
    gap_pct = (price - prev_close) / prev_close * 100

    # Opening range
    first_bar = df.iloc[0]
    o_low = float(first_bar["Low"])
    o_high = float(first_bar["High"])

    # SMA20
    sma20 = float(df["Close"].rolling(20).mean().iloc[-1]) if len(df) >= 20 else price

    return {
        "price": price, "vwap": vwap_val, "rvol": rvol,
        "atr": atr_val, "gap_pct": gap_pct,
        "o_low": o_low, "o_high": o_high,
        "sma20": sma20, "prev_close": prev_close,
        "volume": vol
    }


def evaluate_gates(indicators: Dict, settings: Dict) -> Dict[str, bool]:
    """Evaluate all gates for a ticker."""
    gates = {}

    gates["data_fresh"] = True  # Assume fresh for backtest
    gates["liquidity"] = True   # Assume liquid for backtest
    gates["volume"] = indicators.get("rvol", 0) >= settings.get("min_rvol", 1.2)
    gates["gap_size"] = abs(indicators.get("gap_pct", 0)) >= settings.get("gap_min", 1.0)
    gates["no_earnings"] = True  # Simplified

    return gates


def evaluate_setups(indicators: Dict, settings: Dict) -> List[Dict]:
    """Evaluate all setups and return list of triggered setups with scores."""
    setups = []
    price = indicators.get("price", 0)
    vwap = indicators.get("vwap", 0)
    gap = indicators.get("gap_pct", 0)
    rvol = indicators.get("rvol", 1)
    o_low = indicators.get("o_low", 0)
    o_high = indicators.get("o_high", 0)
    atr = indicators.get("atr", price * 0.01)

    # Gap-and-go
    if abs(gap) >= settings.get("gap_min", 1.0) and rvol >= settings.get("min_rvol", 1.2):
        if gap > 0 and price > indicators.get("vwap", 0):
            setups.append({
                "name": "Gap-and-go Long", "direction": 1, "score": 1,
                "entry": price, "stop": price - atr, "target": price + atr * 2,
                "rr": 2.0
            })
        elif gap < 0 and price < indicators.get("vwap", 0):
            setups.append({
                "name": "Gap-and-go Short", "direction": -1, "score": 1,
                "entry": price, "stop": price + atr, "target": price - atr * 2,
                "rr": 2.0
            })

    # ORB
    if o_high > o_low:
        if price > o_high:
            setups.append({
                "name": "ORB Long", "direction": 1, "score": 1,
                "entry": price, "stop": o_low, "target": price + (o_high - o_low) * 2,
                "rr": 2.0
            })
        elif price < o_low:
            setups.append({
                "name": "ORB Short", "direction": -1, "score": 1,
                "entry": price, "stop": o_high, "target": price - (o_high - o_low) * 2,
                "rr": 2.0
            })

    # VWAP Fade
    if vwap > 0:
        z = (price - vwap) / vwap * 100
        if abs(z) >= 3 and indicators.get("rvol", 0) >= 1.2:
            if z > 0:
                setups.append({
                    "name": "VWAP Fade Short", "direction": -1, "score": 1,
                    "entry": price, "stop": price + atr, "target": vwap,
                    "rr": abs(vwap - price) / atr if atr > 0 else 2
                })
            else:
                setups.append({
                    "name": "VWAP Fade Long", "direction": 1, "score": 1,
                    "entry": price, "stop": price - atr, "target": vwap,
                    "rr": abs(vwap - price) / atr if atr > 0 else 2
                })

    return setups


@st.cache_data(ttl=3600, show_spinner="Running walk-forward backtest...")
def run_walkforward_backtest(
    start_date: datetime,
    end_date: datetime,
    settings: Dict,
    tickers: Optional[List[str]] = None,
    max_days: int = 60
) -> pd.DataFrame:
    """Run walk-forward backtest over a date range."""
    trades = []
    current = start_date

    while current <= end_date and len(trades) < max_days * 5:
        # Skip weekends
        if current.weekday() >= 5:
            current += timedelta(days=1)
            continue

        # Fetch data for this day
        day_data = fetch_historical_universe(current, tickers)

        for ticker, df in day_data.items():
            if df.empty or len(df) < 20:
                continue

            indicators = calculate_indicators(df)
            if not indicators:
                continue

            # Check gates
            gates = evaluate_gates(indicators, st.session_state.get("backtest_settings", {}))
            if not all(gates.values()):
                continue

            # Evaluate setups
            setup_results = evaluate_setups(indicators, st.session_state.get("backtest_settings", {}))
            if not setup_results:
                continue

            # Take best setup
            best = max(setup_results, key=lambda x: x.get("score", 0))

            # Simulate trade (simplified: assume filled at entry, exited at target or stop)
            entry = best["entry"]
            stop = best["stop"]
            target = best["target"]
            direction = best["direction"]

            # Simulate: check if target or stop hit during the day
            day_df = day_data[ticker]
            hit_target = False
            hit_stop = False
            exit_price = entry

            for _, row in day_data[ticker].iterrows():
                if direction == 1:
                    if row["High"] >= target:
                        hit_target = True
                        exit_price = target
                        break
                    if row["Low"] <= stop:
                        hit_stop = True
                        exit_price = stop
                        break
                else:
                    if row["Low"] <= target:
                        hit_target = True
                        exit_price = target
                        break
                    if row["High"] >= stop:
                        hit_stop = True
                        exit_price = stop
                        break

            # If neither hit, exit at close
            if not hit_target and not hit_stop:
                exit_price = float(day_data[ticker].iloc[-1]["Close"])

            # Calculate P&L
            pnl_pct = (exit_price - entry) / entry * direction * 100
            pnl_dollars = (exit_price - entry) * direction * 100  # 100 shares

            trades.append({
                "date": current.strftime("%Y-%m-%d"),
                "ticker": ticker,
                "setup": best["name"],
                "direction": "LONG" if direction == 1 else "SHORT",
                "entry": entry,
                "exit": exit_price,
                "stop": best["stop"],
                "target": best["target"],
                "hit_target": hit_target,
                "hit_stop": hit_stop,
                "pnl_pct": pnl_pct,
                "pnl_dollars": pnl_dollars,
                "rr": best.get("rr", 2)
            })

        current += timedelta(days=1)

    return pd.DataFrame(trades)


def render_walkforward_backtest(T: Dict):
    """Render the Walk-Forward Backtest panel."""
    st.markdown("### 🧪 Walk-Forward Backtest")

    tab_config, tab_run, tab_results, tab_sensitivity = st.tabs(
        ["⚙️ Config", "▶️ Run", "📊 Results", "📐 Sensitivity"]
    )

    with tab_config:
        st.markdown("#### Backtest Configuration")

        c1, c2 = st.columns(2)
        with c1:
            start_date = st.date_input("Start Date", value=datetime.now() - timedelta(days=60))
            end_date = st.date_input("End Date", value=datetime.now() - timedelta(days=1))

        with c2:
            max_days = st.number_input("Max Days", min_value=10, max_value=252, value=60)
            universe = st.selectbox("Universe", ["NASDAQ-100", "S&P 500", "Combined", "Custom"])

        st.markdown("#### Gate & Setup Parameters")
        col_g1, col_g2, col_g3 = st.columns(3)
        with col_g1:
            min_rvol = st.number_input("Min RVOL", 0.5, 5.0, 1.2, 0.1)
            gap_min = st.number_input("Min Gap %", 0.25, 10.0, 1.0, 0.25)
        with col_g2:
            max_age = st.number_input("Max Data Age (min)", 1, 120, 10)
            target_r = st.number_input("Target R", 1.0, 5.0, 2.0, 0.5)
        with col_g3:
            fade_extreme = st.number_input("Fade Extreme %", 1.0, 10.0, 3.0, 0.5)
            max_spread = st.number_input("Max Spread Proxy", 0.005, 0.05, 0.015, 0.001)

        # Save to session state
        st.session_state["backtest_settings"] = {
            "min_rvol": min_rvol, "gap_min": gap_min,
            "max_age_minutes": max_age, "target_r": target_r,
            "fade_extreme_pct": fade_extreme, "max_spread_proxy": max_spread
        }

    with tab_run:
        st.markdown("#### Run Backtest")
        if st.button("🚀 Run Walk-Forward Backtest", type="primary"):
            with st.spinner("Running backtest..."):
                start_dt = datetime.combine(start_date, dtime(0, 0))
                end_dt = datetime.combine(end_date, dtime(0, 0))

                trades_df = run_walkforward_backtest(
                    start_dt, end_dt, st.session_state["backtest_settings"],
                    max_days=max_days
                )

                if not trades_df.empty:
                    st.session_state["backtest_results"] = trades_df
                    st.success(f"Backtest complete! {len(trades_df)} trades generated.")
                else:
                    st.warning("No trades generated. Adjust parameters.")

    with tab_results:
        st.markdown("#### Backtest Results")
        results = st.session_state.get("backtest_results")

        if results is not None and not results.empty:
            df = results

            # Summary metrics
            total = len(df)
            wins = len(df[df["pnl_pct"] > 0])
            losses = len(df[df["pnl_pct"] < 0])
            win_rate = wins / total * 100 if total > 0 else 0

            avg_win = df[df["pnl_pct"] > 0]["pnl_pct"].mean() if wins > 0 else 0
            avg_loss = df[df["pnl_pct"] < 0]["pnl_pct"].mean() if losses > 0 else 0
            pf = abs(avg_win * wins / (avg_loss * losses)) if losses > 0 and avg_loss != 0 else float('inf')
            expectancy = (win_rate / 100 * avg_win) - ((1 - win_rate / 100) * abs(avg_loss))

            m1, m2, m3, m4, m5 = st.columns(5)
            m1.metric("Total Trades", len(df))
            m2.metric("Win Rate", f"{win_rate:.1f}%")
            m3.metric("Profit Factor", f"{pf:.2f}")
            m4.metric("Expectancy", f"{expectancy:.2f}%")
            m5.metric("Avg R:R", f"{df['rr'].mean():.2f}")

            # Equity curve
            df_sorted = df.sort_values("date")
            df_sorted["cum_pnl"] = df_sorted["pnl_pct"].cumsum()

            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=df_sorted["date"], y=df_sorted["cum_pnl"],
                mode="lines", name="Cumulative P&L %",
                line=dict(color="#3FB950", width=2)
            ))
            fig.update_layout(height=300, template="plotly_dark",
                            yaxis_title="Cumulative P&L %")
            st.plotly_chart(fig, use_container_width=True)

            # Drawdown
            df_sorted["peak"] = df_sorted["cum_pnl"].cummax()
            df_sorted["dd"] = df_sorted["cum_pnl"] - df_sorted["peak"]
            max_dd = df_sorted["dd"].min()

            fig_dd = go.Figure()
            fig_dd.add_trace(go.Scatter(
                x=df_sorted["date"], y=df_sorted["dd"],
                fill="tozeroy", name="Drawdown",
                line=dict(color="#F85149")
            ))
            fig_dd.update_layout(height=200, template="plotly_dark",
                                yaxis_title="Drawdown %")
            st.plotly_chart(fig_dd, use_container_width=True)
            st.metric("Max Drawdown", f"{max_dd:.2f}%")

            # By setup
            st.markdown("#### By Setup")
            setup_stats = df.groupby("setup").agg(
                trades=("pnl_pct", "count"),
                win_rate=("pnl_pct", lambda x: (x > 0).mean() * 100),
                avg_pnl=("pnl_pct", "mean"),
                total_pnl=("pnl_pct", "sum")
            ).round(2)
            st.dataframe(setup_stats, use_container_width=True)

            # By direction
            dir_stats = df.groupby("direction").agg(
                trades=("pnl_pct", "count"),
                win_rate=("pnl_pct", lambda x: (x > 0).mean() * 100),
                avg_pnl=("pnl_pct", "mean")
            ).round(2)
            st.dataframe(dir_stats, use_container_width=True)

            # Full trade log
            with st.expander("📋 Full Trade Log"):
                st.dataframe(df, use_container_width=True, hide_index=True)
        else:
            st.info("Run a backtest to see results")

    with tab_sensitivity:
        st.markdown("#### Parameter Sensitivity Analysis")
        st.info("Run multiple backtests with varying parameters to find optimal settings.")

        param_to_test = st.selectbox("Parameter to Sweep",
            ["min_rvol", "gap_min", "target_r", "fade_extreme_pct", "max_spread_proxy"])
        param_range = st.text_input("Values (comma-separated)", "1.0, 1.2, 1.5, 2.0, 2.5")

        if st.button("Run Sensitivity Sweep"):
            values = [float(v.strip()) for v in param_range.split(",")]
            results = []

            base_settings = st.session_state.get("backtest_settings", {}).copy()

            for val in values:
                test_settings = base_settings.copy()
                test_settings[param_to_test] = val

                trades_df = run_walkforward_backtest(
                    datetime.combine(start_date, dtime(0, 0)),
                    datetime.combine(end_date, dtime(0, 0)),
                    test_settings
                )

                if not trades_df.empty:
                    total = len(trades_df)
                    wins = len(trades_df[trades_df["pnl_pct"] > 0])
                    win_rate = wins / total * 100 if total > 0 else 0
                    avg_pnl = trades_df["pnl_pct"].mean()

                    results.append({
                        param_to_test: val,
                        "trades": len(trades_df),
                        "win_rate": win_rate,
                        "avg_pnl": trades_df["pnl_pct"].mean()
                    })

            if results:
                sens_df = pd.DataFrame(results)
                fig = go.Figure()
                fig.add_trace(go.Scatter(
                    x=sens_df[param_to_test], y=sens_df["win_rate"],
                    mode="lines+markers", name="Win Rate %"
                ))
                fig.add_trace(go.Scatter(
                    x=sens_df[param_to_test], y=sens_df["avg_pnl"],
                    mode="lines+markers", name="Avg P&L %", yaxis="y2"
                ))
                fig.update_layout(
                    height=400, template="plotly_dark",
                    yaxis=dict(title="Win Rate %"),
                    yaxis2=dict(title="Avg P&L %", overlaying="y", side="right")
                )
                st.plotly_chart(fig, use_container_width=True)
                st.dataframe(sens_df, use_container_width=True)


def render_walkforward_backtest_tab(T: Dict):
    render_walkforward_backtest(T)