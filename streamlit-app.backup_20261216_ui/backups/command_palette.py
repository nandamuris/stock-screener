"""
Command Palette (Cmd+K) for Nandamuri Alpha Terminal
Fuzzy search for quick navigation: tickers, sections, actions, settings
"""
import streamlit as st
import json
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass
from typing import Callable

@dataclass
class Command:
    id: str
    title: str
    description: str
    category: str
    keywords: List[str]
    action: Callable
    icon: str = ""

class CommandPalette:
    def __init__(self):
        self.commands: List[Command] = []
        self.register_default_commands()

    def register(self, command: Command):
        self.commands.append(command)

    def register_default_commands(self):
        # Navigation commands
        self.register(Command(
            id="nav.watchlist",
            title="Go to Watchlist",
            description="Open main watchlist view",
            category="Navigation",
            keywords=["watchlist", "home", "main"],
            action=lambda: st.session_state.update({"active_section": "watchlist"}) or st.rerun(),
            icon="📋"
        ))
        self.register(Command(
            id="nav.pre_market",
            title="Pre-Market Scanner",
            description="Open pre-market scanner",
            category="Navigation",
            keywords=["premarket", "pre market", "gaps"],
            action=lambda: st.session_state.update({"active_section": "pre_market"}) or st.rerun(),
            icon="🌅"
        ))
        self.register(Command(
            id="nav.alerts",
            title="Alert System",
            description="Manage price and technical alerts",
            category="Navigation",
            keywords=["alert", "alarm", "notify"],
            action=lambda: st.session_state.update({"active_section": "alert_system"}) or st.rerun(),
            icon="🔔"
        ))
        self.register(Command(
            id="nav.earnings",
            title="Earnings Calendar",
            description="View upcoming earnings",
            category="Navigation",
            keywords=["earnings", "calendar", "estimates"],
            action=lambda: st.session_state.update({"active_section": "earnings_calendar"}) or st.rerun(),
            icon="📅"
        ))
        self.register(Command(
            id="nav.backtest",
            title="Walk-Forward Backtest",
            description="Run walk-forward backtests",
            category="Navigation",
            keywords=["backtest", "test", "simulation"],
            action=lambda: st.session_state.update({"active_section": "backtest_engine"}) or st.rerun(),
            icon="🧪"
        ))
        self.register(Command(
            id="nav.macro",
            title="Macro Regime Dashboard",
            description="View macro regime analysis",
            category="Navigation",
            keywords=["macro", "regime", "vix", "yield"],
            action=lambda: st.session_state.update({"active_section": "macro_regime"}) or st.rerun(),
            icon="🌍"
        ))

        # Ticker actions
        self.register(Command(
            id="ticker.chart",
            title="Open Chart",
            description="Open chart for ticker",
            category="Ticker",
            keywords=["chart", "graph", "technical"],
            action=lambda: None,  # Handled dynamically
            icon="📈"
        ))
        self.register(Command(
            id="ticker.add_watchlist",
            title="Add to Watchlist",
            description="Add ticker to active watchlist",
            category="Ticker",
            keywords=["watchlist", "add", "track"],
            action=lambda: None,  # Handled dynamically
            icon="➕"
        ))
        self.register(Command(
            id="ticker.options",
            title="Options Chain",
            description="View options chain for ticker",
            category="Ticker",
            keywords=["options", "chain", "greeks", "iv"],
            action=lambda: None,
            icon="📊"
        ))
        self.register(Command(
            id="ticker.alert",
            title="Create Alert",
            description="Create price/technical alert for ticker",
            category="Ticker",
            keywords=["alert", "alarm", "notify"],
            action=lambda: None,
            icon="🔔"
        ))
        self.register(Command(
            id="ticker.earnings",
            title="Earnings Details",
            description="View earnings details for ticker",
            category="Ticker",
            keywords=["earnings", "estimates", "surprise"],
            action=lambda: None,
            icon="📅"
        ))

        # Settings
        self.register(Command(
            id="settings.theme",
            title="Toggle Theme",
            description="Switch between dark/light theme",
            category="Settings",
            keywords=["theme", "dark", "light", "color"],
            action=lambda: st.session_state.update({"theme": "light" if st.session_state.get("theme") == "dark" else "dark"}) or st.rerun(),
            icon="🌙"
        ))
        self.register(Command(
            id="settings.live",
            title="Toggle Live Mode",
            description="Enable/disable live mode",
            category="Settings",
            keywords=["live", "realtime", "refresh"],
            action=lambda: st.session_state.update({"live_mode": not st.session_state.get("live_mode", False)}) or st.rerun(),
            icon="⚡"
        ))
        self.register(Command(
            id="settings.refresh",
            title="Refresh Data",
            description="Clear cache and refresh all data",
            category="Settings",
            keywords=["refresh", "reload", "update"],
            action=lambda: st.cache_data.clear() or st.rerun(),
            icon="🔄"
        ))

        # Quick actions
        self.register(Command(
            id="action.scan_buy",
            title="Scan for BUY Signals",
            description="Run scanner for BUY signals",
            category="Actions",
            keywords=["scan", "buy", "signal", "long"],
            action=lambda: st.session_state.update({"active_section": "watchlist"}) or st.rerun(),
            icon="🟢"
        ))
        self.register(Command(
            id="action.scan_sell",
            title="Scan for SELL Signals",
            description="Run scanner for SELL signals",
            category="Actions",
            keywords=["scan", "sell", "signal", "short"],
            action=lambda: st.session_state.update({"active_section": "watchlist"}) or st.rerun(),
            icon="🔴"
        ))
        self.register(Command(
            id="action.backtest",
            title="Run Backtest",
            description="Run walk-forward backtest on watchlist",
            category="Actions",
            keywords=["backtest", "test", "simulate"],
            action=lambda: st.session_state.update({"active_section": "backtest_engine"}) or st.rerun(),
            icon="🧪"
        ))
        self.register(Command(
            id="action.export",
            title="Export Watchlist/Results",
            description="Export current data to CSV/JSON",
            category="Actions",
            keywords=["export", "download", "csv", "json"],
            action=lambda: None,  # Handled by watchlist manager
            icon="📥"
        ))

    def search(self, query: str, max_results: int = 10) -> List[Dict]:
        """Fuzzy search commands"""
        if not query:
            return []

        query_lower = query.lower().strip()
        results = []

        for cmd in self.commands:
            score = 0
            # Exact match in title
            if query_lower in cmd.title.lower():
                score += 100
            # Prefix match
            if cmd.title.lower().startswith(query_lower):
                score += 50
            # Keyword match
            for kw in cmd.keywords:
                if query_lower in kw.lower():
                    score += 30
                    break
            # Category match
            if query_lower in cmd.category.lower():
                score += 10
            # Description match
            if query_lower in cmd.description.lower():
                score += 5

            if score > 0:
                results.append({
                    'command': cmd,
                    'score': score
                })

        # Sort by score descending
        results.sort(key=lambda x: -x['score'])
        return results[:max_results]

# Global instance
palette = CommandPalette()

def render_command_palette():
    """Render command palette UI"""
    st.markdown("""
    <style>
    .command-palette-overlay {
        position: fixed;
        top: 0; left: 0; right: 0; bottom: 0;
        background: rgba(0, 0, 0, 0.5);
        z-index: 9999;
        display: flex;
        align-items: flex-start;
        justify-content: center;
        padding-top: 10vh;
    }
    .command-palette {
        background: var(--t-bg-elevated);
        border: 1px solid var(--t-border);
        border-radius: var(--radius-lg);
        box-shadow: var(--shadow-xl);
        width: 100%;
        max-width: 640px;
        margin: 0 20px;
        overflow: hidden;
    }
    .command-palette-header {
        display: flex;
        align-items: center;
        gap: 12px;
        padding: 16px;
        border-bottom: 1px solid var(--t-border);
    }
    .command-palette-input {
        flex: 1;
        background: var(--t-bg);
        border: 1px solid var(--t-border);
        border-radius: var(--radius-base);
        padding: 12px 16px;
        font-size: 1rem;
        color: var(--t-text-primary);
        font-family: var(--font-mono);
        outline: none;
    }
    .command-palette-input:focus {
        border-color: var(--t-market-spy);
        box-shadow: 0 0 0 2px var(--t-market-spy)33;
    }
    .command-palette-shortcut {
        background: var(--t-bg);
        border: 1px solid var(--t-border);
        border-radius: var(--radius-sm);
        padding: 4px 8px;
        font-size: 0.7rem;
        color: var(--t-text-muted);
        font-family: var(--font-mono);
    }
    .command-palette-results {
        max-height: 50vh;
        overflow-y: auto;
    }
    .command-item {
        display: flex;
        align-items: center;
        gap: 12px;
        padding: 12px 16px;
        cursor: pointer;
        transition: background var(--transition-fast);
        border-bottom: 1px solid var(--t-border)1a;
    }
    .command-item:hover, .command-item.selected {
        background: var(--t-bg-hover);
    }
    .command-item-icon {
        font-size: 1.2rem;
        width: 32px;
        text-align: center;
    }
    .command-item-content {
        flex: 1;
    }
    .command-item-title {
        font-weight: 600;
        color: var(--t-text-primary);
        font-size: 0.9rem;
    }
    .command-item-description {
        font-size: 0.75rem;
        color: var(--t-text-muted);
        margin-top: 2px;
    }
    .command-item-category {
        background: var(--t-bg);
        border: 1px solid var(--t-border);
        border-radius: var(--radius-sm);
        padding: 2px 8px;
        font-size: 0.65rem;
        color: var(--t-text-muted);
        text-transform: uppercase;
        letter-spacing: 0.05em;
        font-family: var(--font-mono);
    }
    .command-palette-empty {
        padding: 32px;
        text-align: center;
        color: var(--t-text-muted);
    }
    .command-palette-footer {
        padding: 12px 16px;
        border-top: 1px solid var(--t-border);
        font-size: 0.7rem;
        color: var(--t-text-muted);
        font-family: var(--font-mono);
        display: flex;
        justify-content: space-between;
    }
    </style>
    """, unsafe_allow_html=True)

    # Initialize state
    if 'command_palette_open' not in st.session_state:
        st.session_state.command_palette_open = False
    if 'command_palette_query' not in st.session_state:
        st.session_state.command_palette_query = ""
    if 'command_palette_selected' not in st.session_state:
        st.session_state.command_palette_selected = 0

    # Toggle handler
    def toggle_palette():
        st.session_state.command_palette_open = not st.session_state.command_palette_open
        if st.session_state.command_palette_open:
            st.session_state.command_palette_query = ""
            st.session_state.command_palette_selected = 0

    # JavaScript for keyboard handling
    st.markdown("""
    <script>
    document.addEventListener('keydown', function(e) {
        // Cmd+K (Mac) or Ctrl+K (Windows/Linux)
        if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
            e.preventDefault();
            const btn = document.querySelector('button[key="cmd_palette_toggle"]');
            if (btn) btn.click();
        }
        // Escape to close
        if (e.key === 'Escape') {
            const overlay = document.querySelector('.command-palette-overlay');
            if (overlay) {
                const btn = document.querySelector('button[key="cmd_palette_close"]');
                if (btn) btn.click();
            }
        }
    });
    </script>
    """, unsafe_allow_html=True)

    # Toggle button (hidden, triggered by keyboard)
    if st.button("Toggle Palette", key="cmd_palette_toggle", help="Cmd+K to open"):
        st.session_state.command_palette_open = not st.session_state.command_palette_open
        if st.session_state.command_palette_open:
            st.session_state.command_palette_query = ""
            st.session_state.command_palette_selected = 0
        st.rerun()

    # Close button (for Escape key)
    if st.session_state.command_palette_open and st.button("Close", key="cmd_palette_close", help=""):
        st.session_state.command_palette_open = False
        st.rerun()

    if st.session_state.command_palette_open:
        # Input
        query = st.text_input(
            "",
            value=st.session_state.command_palette_query,
            placeholder="Type a command... (Cmd+K to open, Esc to close)",
            key="command_palette_input",
            label_visibility="collapsed",
            on_change=lambda: st.session_state.update({
                "command_palette_query": st.session_state.command_palette_input,
                "command_palette_selected": 0
            })
        )
        st.session_state.command_palette_query = query

        # Search results
        results = palette.search(query) if query else []

        # Render results
        st.markdown('<div class="command-palette-results">', unsafe_allow_html=True)

        if not query:
            st.markdown("""
            <div class="command-palette-empty">
                <div style="font-size: 1.5rem; margin-bottom: 8px;">⌘</div>
                <div style="font-weight: 600; margin-bottom: 4px;">Type to search commands</div>
                <div style="font-size: 0.8rem; color: var(--t-text-muted);">Navigation, tickers, actions, settings</div>
            </div>
            """, unsafe_allow_html=True)
        elif not results:
            st.markdown(f"""
            <div class="command-palette-empty">
                <div style="font-size: 1.5rem; margin-bottom: 8px;">🔍</div>
                <div style="font-weight: 600; margin-bottom: 4px;">No matches for "{query}"</div>
                <div style="font-size: 0.8rem; color: var(--t-text-muted);">Try different keywords</div>
            </div>
            """, unsafe_allow_html=True)
        else:
            for i, result in enumerate(results):
                cmd = result['command']
                is_selected = i == st.session_state.command_palette_selected
                selected_class = "selected" if is_selected else ""
                st.markdown(f"""
                <div class="command-item {selected_class}" data-index="{i}">
                    <span class="command-item-icon">{cmd.icon}</span>
                    <div class="command-item-content">
                        <div class="command-item-title">{cmd.title}</div>
                        <div class="command-item-description">{cmd.description}</div>
                    </div>
                    <span class="command-item-category">{cmd.category}</span>
                </div>
                """, unsafe_allow_html=True)

        st.markdown('</div>', unsafe_allow_html=True)

        # Footer
        st.markdown("""
        <div class="command-palette-footer">
            <span>↑↓ Navigate • Enter Execute • Esc Close</span>
            <span>⌘K Toggle</span>
        </div>
        """, unsafe_allow_html=True)

        # Handle keyboard navigation (Arrow keys, Enter)
        if st.button("Execute Selected", key="cmd_execute", help=""):
            results = palette.search(st.session_state.command_palette_query)
            if results:
                selected = results[st.session_state.command_palette_selected]
                selected['command'].action()
                st.session_state.command_palette_open = False
                st.rerun()

        # Navigation buttons (hidden, for keyboard)
        col1, col2, col3 = st.columns([1, 1, 1])
        with col1:
            if st.button("↑", key="cmd_up", help="Previous"):
                st.session_state.command_palette_selected = max(0, st.session_state.command_palette_selected - 1)
                st.rerun()
        with col2:
            if st.button("↓", key="cmd_down", help="Next"):
                results = palette.search(st.session_state.command_palette_query)
                st.session_state.command_palette_selected = min(len(results) - 1, st.session_state.command_palette_selected + 1)
                st.rerun()
        with col3:
            if st.button("Enter", key="cmd_enter", help="Execute"):
                results = palette.search(st.session_state.command_palette_query)
                if results:
                    selected = results[st.session_state.command_palette_selected]
                    selected['command'].action()
                    st.session_state.command_palette_open = False
                    st.rerun()

def register_command_palette_shortcut():
    """Add keyboard shortcut hint to sidebar"""
    st.markdown("""
    <div style="position: fixed; bottom: 20px; right: 20px; z-index: 1000;">
        <div style="background: var(--t-bg-elevated); border: 1px solid var(--t-border); border-radius: 8px; padding: 8px 12px; font-size: 0.65rem; font-family: var(--font-mono); color: var(--t-text-muted); display: flex; align-items: center; gap: 8px;">
            <span style="background: var(--t-bg); border: 1px solid var(--t-border); border-radius: 4px; padding: 2px 6px; font-family: var(--font-mono);">⌘K</span>
            <span>Open Command Palette</span>
        </div>
    </div>
    """, unsafe_allow_html=True)

def get_command_palette_instance():
    return palette