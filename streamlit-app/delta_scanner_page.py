"""
Delta Scanner Dashboard Page
=============================
Streamlit page showing scan history, status, and manual trigger.
"""
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "src"))

try:
    from nandamuri_shared.data.timescale_schema import (
        ScanMetadata, ScanSignal, TickerMetadata,
        ScanMetadataRepository, ScanSignalRepository, TickerMetadataRepository,
        create_engine_and_session
    )
    TIMESCALE_AVAILABLE = True
except Exception as e:
    TIMESCALE_AVAILABLE = False
    TIMESCALE_ERROR = str(e)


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


def render_delta_scanner_page(main_df: Optional[pd.DataFrame] = None, T: Optional[Dict] = None):
    T = T or _theme()

    st.markdown('<div class="section-title">🔄 Delta Scanner Pipeline</div>', unsafe_allow_html=True)
    st.caption("Incremental scan pipeline: fetches only new data, re-scores changed tickers, stores immutable signal history.")

    if not TIMESCALE_AVAILABLE:
        st.error(f"TimescaleDB not available: {TIMESCALE_ERROR}")
        st.info("Ensure TimescaleDB is running and DATABASE_URL is configured.")
        return

    # --- Database Connection ---
    try:
        engine, SessionLocal = create_engine_and_session()
        session = SessionLocal()
    except Exception as e:
        st.error(f"Database connection failed: {e}")
        return

    try:
        # Repositories
        scan_meta_repo = ScanMetadataRepository(session)
        signal_repo = ScanSignalRepository(session)
        ticker_repo = TickerMetadataRepository(session)

        # --- Manual Scan Trigger ---
        st.markdown("### 🚀 Trigger Manual Scan")
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            universe = st.selectbox("Universe", ["S&P 500 Top 25", "NASDAQ 100", "Custom"], key="ds_universe")
        with c2:
            min_score = st.slider("Min Signal Score", 40, 90, 60, key="ds_min_score")
        with c3:
            risk_pct = st.number_input("Risk/Trade (%)", 0.1, 5.0, 1.0, 0.1, key="ds_risk")
        with c4:
            if st.button("🚀 Run Delta Scan Now", type="primary", use_container_width=True, key="ds_run"):
                with st.spinner("Running delta scan..."):
                    result = run_delta_scan_sync(
                        universe=universe,
                        min_score=min_score,
                        risk_pct=risk_pct / 100
                    )
                    if result['status'] == 'success':
                        st.success(f"✅ Scan complete! {result['signals_generated']} signals, {result['new_bars_inserted']} new bars, {result['duration_ms']}ms")
                        st.rerun()
                    else:
                        st.error(f"Scan failed: {result.get('error_message', 'Unknown error')}")

        st.markdown("---")

        # --- Scan History ---
        st.markdown("### 📜 Scan History")
        scans = session.query(ScanMetadata).order_by(ScanMetadata.run_ts.desc()).limit(50).all()

        if scans:
            scan_df = pd.DataFrame([{
                'Run Time': s.run_ts.strftime('%Y-%m-%d %H:%M:%S'),
                'Universe': s.universe,
                'Tickers': s.tickers_scanned,
                'New Data': s.tickers_with_new_data,
                'New Bars': s.new_bars_inserted,
                'Signals': s.signals_generated,
                'BUY': s.buy_signals,
                'SELL': s.sell_signals,
                'Duration': f"{s.duration_ms}ms",
                'Status': s.status,
            } for s in scans])

            # Export buttons
            col1, col2, col3 = st.columns([1, 1, 8])
            with col1:
                csv = scan_df.to_csv(index=False).encode('utf-8')
                st.download_button(
                    label="📥 CSV",
                    data=csv,
                    file_name=f"scan_history_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                    mime="text/csv",
                    use_container_width=True
                )
            with col2:
                # Export detailed signals
                all_signals = []
                for s in scans:
                    signals = session.query(ScanSignal).filter(ScanSignal.scan_id == s.id).all()
                    for sig in signals:
                        all_signals.append({
                            'Scan Run Time': s.run_ts.strftime('%Y-%m-%d %H:%M:%S'),
                            'Ticker': sig.ticker,
                            'Signal': sig.signal,
                            'Score': sig.score,
                            'Entry': sig.entry_price,
                            'Stop': sig.stop_loss,
                            'Target': sig.target_price,
                            'MFE%': sig.mfe_pct,
                            'MAE%': sig.mae_pct,
                            'Outcome': sig.outcome,
                            'Exit Reason': sig.exit_reason,
                            'Return%': sig.return_pct,
                        })
                if all_signals:
                    detail_df = pd.DataFrame(all_signals)
                    csv_detail = detail_df.to_csv(index=False).encode('utf-8')
                    st.download_button(
                        label="📥 Detail",
                        data=csv_detail,
                        file_name=f"signal_details_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                        mime="text/csv",
                        use_container_width=True
                    )

            def _style_status(v):
                if v == 'success': return f'background:{T["green"]}2e;color:{T["green"]};font-weight:700'
                if v == 'running': return f'background:{T["blue"]}2e;color:{T["blue"]};font-weight:700'
                if v == 'failed': return f'background:{T["red"]}2e;color:{T["red"]};font-weight:700'
                return ''

            st.dataframe(
                scan_df.style.map(_style_status, subset=['Status']),
                use_container_width=True, hide_index=True,
                column_config={
                    'Run Time': st.column_config.DatetimeColumn('Run Time', format='YYYY-MM-DD HH:mm:ss'),
                }
            )

            # --- Latest Scan Details ---
            latest = scans[0]
            if latest.id:
                st.markdown("---")
                st.markdown(f"### 📊 Latest Scan Details (ID: {latest.id})")

                c1, c2, c3, c4 = st.columns(4)
                c1.metric("Tickers Scanned", latest.tickers_scanned)
                c2.metric("Tickers w/ New Data", latest.tickers_with_new_data)
                c3.metric("New Bars Inserted", latest.new_bars_inserted)
                c4.metric("Duration", f"{latest.duration_ms}ms")

                c1, c2, c4 = st.columns(3)
                c1.metric("Signals Generated", latest.signals_generated)
                c2.metric("BUY Signals", latest.buy_signals)
                c4.metric("SELL Signals", latest.sell_signals)

                # Latest signals
                signals = session.query(ScanSignal).filter(ScanSignal.scan_id == latest.id).order_by(ScanSignal.score.desc()).all()
                if signals:
                    st.markdown("#### 🎯 Generated Signals")
                    sig_df = pd.DataFrame([{
                        'Ticker': s.ticker,
                        'Signal': s.signal,
                        'Score': s.score,
                        'Entry': f"${s.entry_price:.2f}" if s.entry_price else "—",
                        'Stop': f"${s.stop_loss:.2f}" if s.stop_loss else "—",
                        'Target': f"${s.target_price:.2f}" if s.target_price else "—",
                        'Shares': f"{s.shares:,}" if s.shares else "—",
                        'Risk $': f"${s.risk_dollars:,.0f}" if s.risk_dollars else "—",
                        'Verdict': s.verdict,
                        'Grade': f"{s.grade} ({s.grade_points:.1f})" if s.grade else "—",
                        'MFE%': f"{s.mfe_pct:.2f}%" if s.mfe_pct is not None else "—",
                        'MAE%': f"{s.mae_pct:.2f}%" if s.mae_pct is not None else "—",
                        'Outcome': s.outcome or "—",
                        'Exit': s.exit_reason or "—",
                        'Return%': f"{s.return_pct:.2f}%" if s.return_pct is not None else "—",
                    } for s in signals])

                    def _sig_color(v):
                        if v == 'BUY': return f'color:{T["green"]};font-weight:700'
                        if v == 'SELL': return f'color:{T["red"]};font-weight:700'
                        return ''

                    def _verdict_color(v):
                        if 'STRONG' in str(v): return f'background:{T["green"]}2e;color:{T["green"]};font-weight:700'
                        if 'VETOED' in str(v): return f'background:{T["red"]}2e;color:{T["red"]};font-weight:700'
                        if 'VALID' in str(v): return f'color:{T["green"]};font-weight:700'
                        return ''

                    st.dataframe(
                        sig_df.style.map(_sig_color, subset=['Signal']).map(_verdict_color, subset=['Verdict']),
                        use_container_width=True, hide_index=True
                    )

        # --- Signal History by Ticker ---
        st.markdown("---")
        st.markdown("### 📈 Signal History by Ticker")

        ticker = st.text_input("Ticker", value="AAPL", key="ds_hist_ticker").upper()
        if st.button("Load History", key="ds_load_hist"):
            signals = session.query(ScanSignal).filter(
                ScanSignal.ticker == ticker
            ).order_by(ScanSignal.signal_ts.desc()).limit(50).all()

            if signals:
                hist_df = pd.DataFrame([{
                    'Date': s.signal_ts.strftime('%Y-%m-%d %H:%M'),
                    'Signal': s.signal,
                    'Score': s.score,
                    'Entry': f"${s.entry_price:.2f}" if s.entry_price else "—",
                    'Stop': f"${s.stop_loss:.2f}" if s.stop_loss else "—",
                    'Target': f"${s.target_price:.2f}" if s.target_price else "—",
                    'Shares': f"{s.shares:,}" if s.shares else "—",
                    'Risk $': f"${s.risk_dollars:,.0f}" if s.risk_dollars else "—",
                    'Verdict': s.verdict,
                    'Grade': f"{s.grade} ({s.grade_points:.1f})" if s.grade else "—",
                    'MFE%': f"{s.mfe_pct:.2f}%" if s.mfe_pct is not None else "—",
                    'MAE%': f"{s.mae_pct:.2f}%" if s.mae_pct is not None else "—",
                    'Outcome': s.outcome or "—",
                    'Exit': s.exit_reason or "—",
                    'Return%': f"{s.return_pct:.2f}%" if s.return_pct is not None else "—",
                } for s in signals])

                def _sig_color(v):
                    if v == 'BUY': return f'color:{T["green"]};font-weight:700'
                    if v == 'SELL': return f'color:{T["red"]};font-weight:700'
                    return ''

                st.dataframe(
                    hist_df.style.map(_sig_color, subset=['Signal']),
                    use_container_width=True, hide_index=True
                )

                # Signal score trend
                if len(signals) > 1:
                    scores = [s.score for s in signals[::-1]]
                    dates = [s.signal_ts for s in signals[::-1]]
                    fig = go.Figure(go.Scatter(
                        x=dates, y=scores, mode='lines+markers',
                        line=dict(color='#00d4aa', width=2),
                        marker=dict(size=8)
                    ))
                    fig.add_hline(y=60, line_dash="dash", line_color=T['yellow'], annotation_text="Min Score")
                    fig.update_layout(template='plotly_dark', height=300,
                                      paper_bgcolor='rgba(0,0,0,0)',
                                      title=f"{ticker} Signal Score History")
                    st.plotly_chart(fig, use_container_width=True, key=f"ds_score_hist_{ticker}")
            else:
                st.info(f"No signal history for {ticker}")

    finally:
        session.close()


def run_delta_scan_sync(universe: str = 'custom', min_score: int = 60, risk_pct: float = 0.01) -> Dict:
    """Synchronous wrapper for Streamlit button."""
    from shared.src.nandamuri_shared.data.delta_scanner import run_delta_scan, ScanConfig
    from shared.src.nandamuri_shared.data.timescale_schema import create_engine_and_session, init_timescaledb

    config = ScanConfig(
        universe=universe,
        min_score=min_score,
        risk_per_trade=risk_pct,
    )

    engine, SessionLocal = create_engine_and_session()
    init_timescaledb(engine)
    session = SessionLocal()

    try:
        from shared.src.nandamuri_shared.data.delta_scanner import DeltaScanner
        scanner = DeltaScanner(session, config)
        result = scanner.run_scan()
        return {
            'status': result.status,
            'scan_id': result.scan_id,
            'tickers_scanned': result.tickers_scanned,
            'tickers_with_new_data': result.tickers_with_new_data,
            'new_bars_inserted': result.new_bars_inserted,
            'signals_generated': result.signals_generated,
            'buy_signals': result.buy_signals,
            'sell_signals': result.sell_signals,
            'duration_ms': result.duration_ms,
            'error_message': result.error_message
        }
    except Exception as e:
        return {'status': 'failed', 'error_message': str(e)}
    finally:
        session.close()


# Router export
def render_delta_scanner_page_router(page: str, main_df: Optional[pd.DataFrame] = None, T: Optional[Dict] = None):
    render_delta_scanner_page(main_df, T)