"""
Trade Journal — Log every signal you act on, build your own expectancy stats.
=============================================================================
Self-contained SQLite journal (zero external dependencies). Log entry/exit,
track MAE/MFE, compute win rate, profit factor, expectancy per trade.

Professional traders don't trade off signals — they trade off verified
expectancy. This journal gives you the data to know if your edge is real.
"""

import sqlite3
import pandas as pd
import streamlit as st
from typing import Optional, Dict, Any, List
from datetime import datetime, date, timedelta
from pathlib import Path


# ---------------------------------------------------------------------------
# SQLite storage (zero dependencies, works immediately)
# ---------------------------------------------------------------------------
_DB_PATH = Path("data/trade_journal.sqlite")


def _get_conn() -> sqlite3.Connection:
    """Get a SQLite connection, creating the DB file if needed."""
    _DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(_DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_journal() -> None:
    """Initialize the trades table if it doesn't exist."""
    conn = _get_conn()
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT NOT NULL,
                entry_date TEXT,
                exit_date TEXT,
                entry_price REAL,
                exit_price REAL,
                shares INTEGER,
                direction TEXT,           -- LONG / SHORT
                strategy TEXT,
                setup TEXT,               -- e.g. 'Breakout', 'Pullback', 'EOD'
                trailing_stop_pct REAL,   -- Trailing stop % used (e.g. 1.0 for 1%)
                earnings_date TEXT,       -- Earnings date (YYYY-MM-DD) if known
                pnl REAL,
                pnl_pct REAL,
                mae REAL,                 -- Max Adverse Excursion ($)
                mfe REAL,                 -- Max Favorable Excursion ($)
                mae_pct REAL,
                mfe_pct REAL,
                notes TEXT,
                signal_score REAL,        -- Signal score at entry (from Market Pulse)
                signal_rr REAL,           -- Signal R:R at entry
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
    finally:
        conn.close()


def add_trade(
    ticker: str,
    entry_date: str,
    exit_date: Optional[str],
    entry_price: float,
    exit_price: float,
    shares: int,
    direction: str,          # LONG / SHORT
    strategy: str = "",
    setup: str = "",
    notes: str = "",
    signal_score: Optional[float] = None,
    signal_rr: Optional[float] = None,
) -> Optional[int]:
    """Add a trade to the journal. Returns the generated trade ID."""
    conn = _get_conn()
    try:
        # P&L calculation
        if direction == "LONG":
            pnl = (exit_price - entry_price) * shares
        else:
            pnl = (entry_price - exit_price) * shares
        pnl_pct = (pnl / (entry_price * shares)) * 100 if entry_price * shares > 0 else 0

        # MAE / MFE — if no exit yet, use current prices for unrealized
        mae = -abs(pnl) if pnl < 0 else 0.0   # placeholder; updated on exit
        mfe = abs(pnl) if pnl > 0 else 0.0

        cur = conn.cursor()
        cur.execute("""
            INSERT INTO trades (
                ticker, entry_date, exit_date, entry_price, exit_price,
                shares, direction, strategy, setup, pnl, pnl_pct,
                mae, mfe, mae_pct, mfe_pct, notes, signal_score, signal_rr
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            ticker.upper(), entry_date, exit_date, entry_price, exit_price,
            shares, direction.upper(), strategy, setup, pnl, pnl_pct,
            mae, mfe, mae / (entry_price * shares) * 100 if entry_price * shares > 0 else 0,
            mfe / (entry_price * shares) * 100 if entry_price * shares > 0 else 0,
            notes, signal_score, signal_rr,
        ))
        trade_id = cur.lastrowid
        conn.commit()
        return trade_id
    except Exception as e:
        st.error(f"Error adding trade: {e}")
        return None
    finally:
        conn.close()


def update_trade_exit(
    trade_id: int,
    exit_date: str,
    exit_price: float,
    mae: Optional[float] = None,
    mfe: Optional[float] = None,
    notes: Optional[str] = None,
) -> bool:
    """Update an open trade with exit data and excursion metrics."""
    conn = _get_conn()
    try:
        # Fetch original trade
        row = conn.execute("SELECT * FROM trades WHERE id = ?", (trade_id,)).fetchone()
        if row is None:
            return False

        entry_price = row["entry_price"]
        shares = row["shares"]
        direction = row["direction"]

        # P&L
        if direction == "LONG":
            pnl = (exit_price - entry_price) * shares
        else:
            pnl = (entry_price - exit_price) * shares
        pnl_pct = (pnl / (entry_price * shares)) * 100 if entry_price * shares > 0 else 0

        # MAE/MFE defaults
        if mae is None:
            mae = pnl if pnl < 0 else 0.0
        if mfe is None:
            mfe = pnl if pnl > 0 else 0.0

        mae_pct = (mae / (entry_price * shares)) * 100 if entry_price * shares > 0 else 0
        mfe_pct = (mfe / (entry_price * shares)) * 100 if entry_price * shares > 0 else 0

        notes_val = notes if notes is not None else row["notes"]

        conn.execute("""
            UPDATE trades
            SET exit_date = ?, exit_price = ?, pnl = ?, pnl_pct = ?,
                mae = ?, mfe = ?, mae_pct = ?, mfe_pct = ?, notes = ?
            WHERE id = ?
        """, (exit_date, exit_price, pnl, pnl_pct, mae, mfe, mae_pct, mfe_pct, notes_val, trade_id))
        conn.commit()
        return True
    except Exception as e:
        st.error(f"Error updating trade: {e}")
        return False
    finally:
        conn.close()


def get_trades(open_only: bool = False, closed_only: bool = False) -> pd.DataFrame:
    """Get all trades as a DataFrame."""
    conn = _get_conn()
    try:
        query = "SELECT * FROM trades"
        params = []
        if open_only and not closed_only:
            query += " WHERE exit_date IS NULL OR exit_date = ''"
        elif closed_only and not open_only:
            query += " WHERE exit_date IS NOT NULL AND exit_date != ''"
        query += " ORDER BY entry_date DESC"
        df = pd.read_sql_query(query, conn, params=params)
        if df.empty:
            return df
        # Normalize types
        for col in ["entry_price", "exit_price", "pnl", "pnl_pct", "mae", "mfe", "mae_pct", "mfe_pct", "signal_score", "signal_rr"]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")
        for col in ["shares"]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)
        return df
    except Exception as e:
        st.error(f"Error reading trades: {e}")
        return pd.DataFrame()
    finally:
        conn.close()


def delete_trade(trade_id: int) -> bool:
    """Delete a trade by ID."""
    conn = _get_conn()
    try:
        conn.execute("DELETE FROM trades WHERE id = ?", (trade_id,))
        conn.commit()
        return True
    except Exception as e:
        st.error(f"Error deleting trade: {e}")
        return False
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Expectancy analytics
# ---------------------------------------------------------------------------
def compute_expectancy(df: pd.DataFrame) -> Dict[str, Any]:
    """Compute trading expectancy statistics from closed trades."""
    if df is None or df.empty:
        return {}

    closed = df[df["exit_price"].notna()].copy()
    if closed.empty:
        return {"status": "no_closed_trades"}

    wins = closed[closed["pnl"] > 0]
    losses = closed[closed["pnl"] < 0]
    breakeven = closed[closed["pnl"] == 0]

    total_trades = len(closed)
    win_count = len(wins)
    loss_count = len(losses)
    win_rate = (win_count / total_trades * 100) if total_trades > 0 else 0

    avg_win = wins["pnl"].mean() if win_count > 0 else 0
    avg_loss = losses["pnl"].mean() if loss_count > 0 else 0  # negative
    avg_win_pct = wins["pnl_pct"].mean() if win_count > 0 else 0
    avg_loss_pct = losses["pnl_pct"].mean() if loss_count > 0 else 0  # negative

    gross_profit = wins["pnl"].sum() if win_count > 0 else 0
    gross_loss = abs(losses["pnl"].sum()) if loss_count > 0 else 0
    profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else float("inf") if gross_profit > 0 else 0

    # Expectancy per trade = (win_rate × avg_win) - ((1 - win_rate) × |avg_loss|)
    expectancy = (win_rate / 100 * avg_win) - ((1 - win_rate / 100) * abs(avg_loss)) if total_trades > 0 else 0
    expectancy_pct = (win_rate / 100 * avg_win_pct) - ((1 - win_rate / 100) * abs(avg_loss_pct)) if total_trades > 0 else 0

    total_pnl = closed["pnl"].sum()
    total_pnl_pct = (total_pnl / (closed["entry_price"] * closed["shares"]).sum() * 100) if (closed["entry_price"] * closed["shares"]).sum() > 0 else 0

    # MAE/MFE analysis
    avg_mae = closed["mae"].mean() if "mae" in closed.columns else 0
    avg_mfe = closed["mfe"].mean() if "mfe" in closed.columns else 0
    mae_mfe_ratio = (abs(avg_mae) / avg_mfe) if avg_mfe > 0 else 0

    # Best / worst
    best_trade = closed.loc[closed["pnl"].idxmax()] if not closed.empty else None
    worst_trade = closed.loc[closed["pnl"].idxmin()] if not closed.empty else None

    # R:R analysis (if signal_rr recorded)
    avg_signal_rr = closed["signal_rr"].mean() if "signal_rr" in closed.columns and closed["signal_rr"].notna().any() else None

    return {
        "status": "ok",
        "total_trades": total_trades,
        "win_count": win_count,
        "loss_count": loss_count,
        "breakeven_count": len(breakeven),
        "win_rate": win_rate,
        "avg_win": avg_win,
        "avg_loss": avg_loss,
        "avg_win_pct": avg_win_pct,
        "avg_loss_pct": avg_loss_pct,
        "gross_profit": gross_profit,
        "gross_loss": gross_loss,
        "profit_factor": profit_factor,
        "expectancy": expectancy,
        "expectancy_pct": expectancy_pct,
        "total_pnl": total_pnl,
        "total_pnl_pct": total_pnl_pct,
        "avg_mae": avg_mae,
        "avg_mfe": avg_mfe,
        "mae_mfe_ratio": mae_mfe_ratio,
        "best_ticker": best_trade["ticker"] if best_trade is not None else None,
        "best_pnl": best_trade["pnl"] if best_trade is not None else 0,
        "worst_ticker": worst_trade["ticker"] if worst_trade is not None else None,
        "worst_pnl": worst_trade["pnl"] if worst_trade is not None else 0,
        "avg_signal_rr": avg_signal_rr,
    }


# ---------------------------------------------------------------------------
# Streamlit renderer
# ---------------------------------------------------------------------------
def render_trade_journal(main_df: Optional[pd.DataFrame] = None, T: Optional[Dict] = None) -> None:
    """Render the Trade Journal page.

    Args:
        main_df: Screener DataFrame (used to pre-fill signal data when logging)
        T: Theme dict
    """
    T = T or {
        "green": "#3FB950", "red": "#F85149", "yellow": "#DBAB09", "blue": "#539BF5",
        "bg": "#0B0E14", "card": "#151B26", "header": "#1C2330",
        "border": "#2A3340", "text": "#E5E7EB", "bright": "#F9FAFB",
        "font-sans": "Inter, -apple-system, sans-serif",
        "font-mono": "SFMono-Regular, Consolas, monospace",
    }

    # Initialize DB
    init_journal()

    st.markdown('<div class="section-title">📓 Trade Journal</div>', unsafe_allow_html=True)
    st.caption("Log every trade you take. Expectancy stats tell you if your edge is real.")

    # ---- Tabs: Log Trade | Review Stats | Open Positions ----
    tab_log, tab_stats, tab_open = st.tabs(["📝 Log Trade", "📊 Expectancy Stats", "📈 Open Positions"])

    # ==================== LOG TRADE TAB ====================
    with tab_log:
        st.markdown("### Record a New Trade")

        # Pre-fill from Market Pulse selection if available
        default_ticker = st.session_state.get("journal_ticker", "")
        default_score = st.session_state.get("journal_score", None)
        default_rr = st.session_state.get("journal_rr", None)

        c1, c2, c3 = st.columns(3)
        with c1:
            ticker = st.text_input("Ticker", value=default_ticker, key="tj_ticker").upper()
        with c2:
            direction = st.selectbox("Direction", ["LONG", "SHORT"], key="tj_direction")
        with c3:
            strategy = st.selectbox(
                "Strategy / Setup",
                ["", "Breakout", "Pullback", "EOD", "Momentum", "Mean Reversion", "Earnings", "Other"],
                key="tj_strategy",
            )

        c4, c5, c6 = st.columns(3)
        with c4:
            entry_date = st.date_input("Entry Date", value=date.today(), key="tj_entry_date")
        with c5:
            entry_price = st.number_input("Entry Price ($)", min_value=0.01, step=0.01, key="tj_entry_price")
        with c6:
            shares = st.number_input("Shares", min_value=1, step=1, key="tj_shares")

        c7, c8, c9 = st.columns(3)
        with c7:
            exit_date = st.date_input("Exit Date (leave open if position still held)", value=None, key="tj_exit_date")
        with c8:
            exit_price = st.number_input("Exit Price ($)", min_value=0.01, step=0.01, value=0.0, key="tj_exit_price")
        with c9:
            signal_score = st.number_input("Signal Score (optional)", min_value=0.0, max_value=100.0, step=1.0, value=0.0, key="tj_score")

        c10, c11, c12 = st.columns(3)
        with c10:
            signal_rr = st.number_input("Signal R:R (optional)", min_value=0.0, step=0.1, value=0.0, key="tj_rr")
        with c11:
            mae = st.number_input("MAE ($) — worst drawdown during trade", min_value=0.0, step=0.01, value=0.0, key="tj_mae")
        with c12:
            mfe = st.number_input("MFE ($) — best rally during trade", min_value=0.0, step=0.01, value=0.0, key="tj_mfe")

        notes = st.text_area("Notes", key="tj_notes", placeholder="Setup context, market conditions, what went right/wrong...")

        col_save, col_clear = st.columns([1, 1])
        with col_save:
            if st.button("💾 Save Trade", type="primary", key="tj_save"):
                if not ticker or entry_price <= 0 or shares <= 0:
                    st.error("Ticker, entry price, and shares are required.")
                else:
                    ed = entry_date.isoformat() if isinstance(entry_date, date) else str(entry_date)
                    xd = exit_date.isoformat() if isinstance(exit_date, date) else (str(exit_date) if exit_date else None)
                    xp = exit_price if exit_price and exit_price > 0 else None

                    trade_id = add_trade(
                        ticker=ticker,
                        entry_date=ed,
                        exit_date=xd,
                        entry_price=entry_price,
                        exit_price=xp if xp else entry_price,  # placeholder if open
                        shares=int(shares),
                        direction=direction,
                        strategy=strategy,
                        notes=notes,
                        signal_score=signal_score if signal_score > 0 else None,
                        signal_rr=signal_rr if signal_rr > 0 else None,
                    )
                    if trade_id:
                        st.success(f"Trade #{trade_id} saved: {ticker} {direction} {shares} shares")
                        # Clear form
                        for k in ["tj_ticker", "tj_entry_price", "tj_shares", "tj_exit_price", "tj_score", "tj_rr", "tj_mae", "tj_mfe", "tj_notes"]:
                            if k in st.session_state:
                                if k in ("tj_entry_price", "tj_exit_price", "tj_score", "tj_rr", "tj_mae", "tj_mfe"):
                                    st.session_state[k] = 0.0
                                elif k in ("tj_shares",):
                                    st.session_state[k] = 1
                                else:
                                    st.session_state[k] = ""
                        st.rerun()
        with col_clear:
            if st.button("🗑️ Clear Form", key="tj_clear"):
                for k in list(st.session_state.keys()):
                    if k.startswith("tj_"):
                        del st.session_state[k]
                st.rerun()

    # ==================== EXPECTANCY STATS TAB ====================
    with tab_stats:
        st.markdown("### Expectancy Statistics")

        df = get_trades(closed_only=True)
        stats = compute_expectancy(df)

        if stats.get("status") == "no_closed_trades" or df.empty:
            st.info("No closed trades yet. Log some trades and close them out to see expectancy stats.")
        else:
            # Top-level metrics
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Total Trades", stats["total_trades"])
            c2.metric("Win Rate", f"{stats['win_rate']:.1f}%")
            c3.metric("Profit Factor", f"{stats['profit_factor']:.2f}")
            c4.metric("Expectancy / Trade", f"${stats['expectancy']:,.2f}")

            c5, c6, c7, c8 = st.columns(4)
            c5.metric("Avg Win", f"${stats['avg_win']:,.2f} ({stats['avg_win_pct']:.1f}%)")
            c6.metric("Avg Loss", f"${stats['avg_loss']:,.2f} ({stats['avg_loss_pct']:.1f}%)")
            c7.metric("Total P&L", f"${stats['total_pnl']:,.2f} ({stats['total_pnl_pct']:.1f}%)")
            c8.metric("Best Trade", f"{stats['best_ticker']} +${stats['best_pnl']:,.0f}")

            # MAE/MFE
            st.markdown("---")
            st.markdown("#### Trade Quality (MAE / MFE)")
            c9, c10, c11 = st.columns(3)
            c9.metric("Avg MAE ($)", f"${abs(stats['avg_mae']):,.2f}")
            c10.metric("Avg MFE ($)", f"${stats['avg_mfe']:,.2f}")
            c11.metric("MAE / MFE Ratio", f"{stats['mae_mfe_ratio']:.2f}")

            if stats.get("avg_signal_rr"):
                st.caption(f"Avg signal R:R at entry: {stats['avg_signal_rr']:.2f} · Your realized expectancy: ${stats['expectancy']:.2f}/trade")

            # Expectancy health check
            st.markdown("---")
            st.markdown("#### Edge Assessment")
            if stats["profit_factor"] > 1.5 and stats["win_rate"] > 40:
                st.success("✅ Positive edge — profit factor > 1.5 and win rate > 40%.")
            elif stats["profit_factor"] > 1.0:
                st.warning("⚠️ Marginal edge — profit factor > 1.0 but below 1.5. Review losses.")
            else:
                st.error("❌ Negative edge — profit factor ≤ 1.0. Do not scale size until fixed.")

            st.caption(
                f"Expectancy = (Win Rate × Avg Win) − ((1 − Win Rate) × |Avg Loss|) "
                f"= ({stats['win_rate']:.0f}% × ${stats['avg_win']:,.2f}) − "
                f"({100 - stats['win_rate']:.0f}% × ${abs(stats['avg_loss']):,.2f}) "
                f"= ${stats['expectancy']:,.2f} per trade"
            )

        # ---- Trade history table ----
        st.markdown("---")
        st.markdown("#### Trade History")

        df_all = get_trades()
        if df_all.empty:
            st.info("No trades logged yet.")
        else:
            display_cols = ["id", "ticker", "direction", "entry_date", "exit_date",
                          "entry_price", "exit_price", "shares", "pnl", "pnl_pct",
                          "strategy", "setup", "signal_score", "signal_rr", "notes"]
            available_cols = [c for c in display_cols if c in df_all.columns]
            st.dataframe(
                df_all[available_cols],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "pnl": st.column_config.NumberColumn("P&L ($)", format="$%.2f"),
                    "pnl_pct": st.column_config.NumberColumn("P&L %", format="%.2f%%"),
                    "entry_price": st.column_config.NumberColumn("Entry ($)", format="$%.2f"),
                    "exit_price": st.column_config.NumberColumn("Exit ($)", format="$%.2f"),
                    "signal_score": st.column_config.NumberColumn("Score", format="%.0f"),
                    "signal_rr": st.column_config.NumberColumn("R:R", format="%.2f"),
                },
            )

            # Edit / delete section
            st.markdown("---")
            st.markdown("#### Edit / Close a Trade")
            trade_options = df_all[df_all["exit_price"].isna() | (df_all["exit_price"] == 0)]
            if not trade_options.empty:
                edit_id = st.selectbox("Select open trade to update", options=trade_options["id"].tolist(), key="tj_edit_id")
                if edit_id:
                    trade_row = df_all[df_all["id"] == edit_id].iloc[0]
                    ec1, ec2, ec3 = st.columns(3)
                    with ec1:
                        new_exit_price = st.number_input("Exit Price ($)", min_value=0.01, step=0.01, value=float(trade_row["entry_price"]), key="tj_edit_exit")
                    with ec2:
                        new_exit_date = st.date_input("Exit Date", value=date.today(), key="tj_edit_exit_date")
                    with ec3:
                        new_mae = st.number_input("MAE ($)", min_value=0.0, step=0.01, value=float(trade_row["mae"]) if pd.notna(trade_row["mae"]) else 0.0, key="tj_edit_mae")
                    ec4, ec5 = st.columns(2)
                    with ec4:
                        new_mfe = st.number_input("MFE ($)", min_value=0.0, step=0.01, value=float(trade_row["mfe"]) if pd.notna(trade_row["mfe"]) else 0.0, key="tj_edit_mfe")
                    with ec5:
                        edit_notes = st.text_input("Update Notes", value=str(trade_row["notes"]) if pd.notna(trade_row["notes"]) else "", key="tj_edit_notes")

                    if st.button("💾 Update Trade Exit", key="tj_update_exit"):
                        xd = new_exit_date.isoformat() if isinstance(new_exit_date, date) else str(new_exit_date)
                        success = update_trade_exit(
                            trade_id=int(edit_id),
                            exit_date=xd,
                            exit_price=new_exit_price,
                            mae=new_mae if new_mae > 0 else None,
                            mfe=new_mfe if new_mfe > 0 else None,
                            notes=edit_notes if edit_notes else None,
                        )
                        if success:
                            st.success(f"Trade #{edit_id} updated.")
                            st.rerun()
            else:
                st.info("No open trades to update.")

            # Delete
            st.markdown("---")
            del_id = st.number_input("Delete trade ID", min_value=1, step=1, key="tj_del_id")
            if st.button("🗑️ Delete Trade", key="tj_delete"):
                if delete_trade(int(del_id)):
                    st.success(f"Trade #{del_id} deleted.")
                    st.rerun()

    # ==================== OPEN POSITIONS TAB ====================
    with tab_open:
        st.markdown("### Open Positions")
        df_open = get_trades(open_only=True)
        if df_open.empty:
            st.info("No open positions.")
        else:
            display_cols = ["id", "ticker", "direction", "entry_date", "entry_price", "shares", "strategy", "setup", "notes"]
            available_cols = [c for c in display_cols if c in df_open.columns]
            st.dataframe(
                df_open[available_cols],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "entry_price": st.column_config.NumberColumn("Entry ($)", format="$%.2f"),
                    "signal_score": st.column_config.NumberColumn("Score", format="%.0f"),
                },
            )
            st.caption("Use the Review Stats tab to close out positions when exited.")


# Router export
def render_trade_journal_router(page: str, main_df: Optional[pd.DataFrame] = None, T: Optional[Dict] = None):
    render_trade_journal(main_df, T)
