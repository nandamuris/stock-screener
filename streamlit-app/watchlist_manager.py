"""
Watchlist Persistence Manager for Nandamuri Alpha Terminal
Supports multiple watchlists with localStorage persistence, import/export
"""
import streamlit as st
import json
import os
import pandas as pd
from datetime import datetime
from typing import Dict, List, Optional, Any

# localStorage key
WATCHLIST_STORAGE_KEY = "nandamuri_watchlists"
WATCHLIST_FILE = os.path.join(os.path.dirname(__file__), "watchlists.json")
DEFAULT_WATCHLIST_NAME = "Default"

def load_watchlists_from_file():
    """Load watchlists from JSON file"""
    if os.path.exists(WATCHLIST_FILE):
        try:
            with open(WATCHLIST_FILE, "r") as f:
                data = json.load(f)
                return data.get("watchlists", {DEFAULT_WATCHLIST_NAME: []}), data.get("active", DEFAULT_WATCHLIST_NAME)
        except Exception:
            pass
    return {DEFAULT_WATCHLIST_NAME: ["AAPL", "MSFT", "GOOGL", "AMZN", "NVDA"]}, DEFAULT_WATCHLIST_NAME

def save_watchlists_to_file(watchlists: Dict, active: str):
    """Save watchlists to JSON file"""
    try:
        data = {
            "watchlists": watchlists,
            "active": active,
            "updated": datetime.now().isoformat()
        }
        with open(WATCHLIST_FILE, "w") as f:
            json.dump(data, f, indent=2)
    except Exception as e:
        st.error(f"Error saving watchlists: {e}")

def init_watchlist_state():
    """Initialize watchlist state from file and session state"""
    if 'watchlists' not in st.session_state:
        wl, active = load_watchlists_from_file()
        st.session_state.watchlists = wl
        st.session_state.active_watchlist = active

    # Load from localStorage on first run if not already loaded from file
    if 'watchlists_loaded' not in st.session_state:
        load_watchlists_from_storage()
        st.session_state.watchlists_loaded = True

def load_watchlists_from_storage():
    """Load watchlists from localStorage via JavaScript"""
    # Use streamlit's ability to execute JS on load
    st.markdown("""
    <script>
    // Load watchlists from localStorage on page load
    const stored = localStorage.getItem('nandamuri_watchlists');
    if (stored) {
        try {
            const data = JSON.parse(stored);
            window.parent.postMessage({
                type: 'WATCHLISTS_LOADED',
                data: data
            }, '*');
        } catch (e) {
            console.error('Failed to parse watchlists:', e);
        }
    }
    </script>
    """, unsafe_allow_html=True)

def save_watchlists_to_storage(watchlists: Dict, active: str):
    """Save watchlists to localStorage via JavaScript AND to JSON file"""
    data = {
        'watchlists': watchlists,
        'active': active,
        'updated': datetime.now().isoformat()
    }
    # Save to file
    save_watchlists_to_file(watchlists, active)

    # Save to localStorage
    st.markdown(f"""
    <script>
    localStorage.setItem('nandamuri_watchlists', JSON.stringify({json.dumps(data)}));
    console.log('Watchlists saved to localStorage');
    </script>
    """, unsafe_allow_html=True)

def get_watchlist_names() -> List[str]:
    """Get list of watchlist names"""
    init_watchlist_state()
    return list(st.session_state.watchlists.keys())

def get_active_watchlist() -> str:
    """Get current active watchlist name"""
    init_watchlist_state()
    return st.session_state.active_watchlist

def get_watchlist_tickers(name: str = None) -> List[str]:
    """Get tickers for a watchlist"""
    init_watchlist_state()
    if name is None:
        name = st.session_state.active_watchlist
    return st.session_state.watchlists.get(name, [])

def set_active_watchlist(name: str):
    """Set active watchlist"""
    init_watchlist_state()
    if name in st.session_state.watchlists:
        st.session_state.active_watchlist = name
        save_watchlists_to_storage(st.session_state.watchlists, name)

def create_watchlist(name: str, tickers: List[str] = None):
    """Create new watchlist"""
    init_watchlist_state()
    if name not in st.session_state.watchlists:
        st.session_state.watchlists[name] = tickers or []
        save_watchlists_to_storage(st.session_state.watchlists, st.session_state.active_watchlist)

def delete_watchlist(name: str):
    """Delete watchlist"""
    init_watchlist_state()
    if name in st.session_state.watchlists and name != DEFAULT_WATCHLIST_NAME:
        del st.session_state.watchlists[name]
        if st.session_state.active_watchlist == name:
            st.session_state.active_watchlist = DEFAULT_WATCHLIST_NAME
        save_watchlists_to_storage(st.session_state.watchlists, st.session_state.active_watchlist)

def rename_watchlist(old_name: str, new_name: str):
    """Rename watchlist"""
    init_watchlist_state()
    if old_name in st.session_state.watchlists and new_name not in st.session_state.watchlists:
        st.session_state.watchlists[new_name] = st.session_state.watchlists.pop(old_name)
        if st.session_state.active_watchlist == old_name:
            st.session_state.active_watchlist = new_name
        save_watchlists_to_storage(st.session_state.watchlists, st.session_state.active_watchlist)

def add_tickers_to_watchlist(name: str, tickers: List[str]):
    """Add tickers to watchlist (deduplicated)"""
    init_watchlist_state()
    if name in st.session_state.watchlists:
        existing = set(st.session_state.watchlists[name])
        existing.update(t.upper() for t in tickers)
        st.session_state.watchlists[name] = sorted(list(existing))
        save_watchlists_to_storage(st.session_state.watchlists, st.session_state.active_watchlist)

def remove_tickers_from_watchlist(name: str, tickers: List[str]):
    """Remove tickers from watchlist"""
    init_watchlist_state()
    if name in st.session_state.watchlists:
        existing = set(st.session_state.watchlists[name])
        for t in tickers:
            existing.discard(t.upper())
        st.session_state.watchlists[name] = sorted(list(existing))
        save_watchlists_to_storage(st.session_state.watchlists, st.session_state.active_watchlist)

def clear_watchlist(name: str):
    """Clear all tickers from watchlist"""
    init_watchlist_state()
    if name in st.session_state.watchlists:
        st.session_state.watchlists[name] = []
        save_watchlists_to_storage(st.session_state.watchlists, st.session_state.active_watchlist)

def export_watchlists() -> str:
    """Export all watchlists as JSON string"""
    init_watchlist_state()
    data = {
        'watchlists': st.session_state.watchlists,
        'active': st.session_state.active_watchlist,
        'exported': datetime.now().isoformat(),
        'version': '1.0'
    }
    return json.dumps(data, indent=2)

def import_watchlists(json_str: str, merge: bool = False) -> bool:
    """Import watchlists from JSON string"""
    try:
        data = json.loads(json_str)
        if 'watchlists' not in data:
            return False

        init_watchlist_state()
        if merge:
            for name, tickers in data['watchlists'].items():
                if name in st.session_state.watchlists:
                    existing = set(st.session_state.watchlists[name])
                    existing.update(t.upper() for t in tickers)
                    st.session_state.watchlists[name] = sorted(list(existing))
                else:
                    st.session_state.watchlists[name] = sorted(t.upper() for t in tickers)
        else:
            st.session_state.watchlists = {k: sorted(t.upper() for t in v) for k, v in data['watchlists'].items()}

        active = data.get('active', DEFAULT_WATCHLIST_NAME)
        if active in st.session_state.watchlists:
            st.session_state.active_watchlist = active
        else:
            st.session_state.active_watchlist = DEFAULT_WATCHLIST_NAME

        save_watchlists_to_storage(st.session_state.watchlists, st.session_state.active_watchlist)
        return True
    except Exception:
        return False

def get_watchlist_stats(name: str) -> Dict:
    """Get statistics for a watchlist"""
    tickers = get_watchlist_tickers(name)
    return {
        'name': name,
        'count': len(tickers),
        'tickers': tickers
    }

def render_watchlist_manager(df: pd.DataFrame = None):
    """Render watchlist management UI in sidebar or expander"""
    init_watchlist_state()

    st.markdown("### 📋 Watchlist Manager")

    # Active watchlist selector
    names = get_watchlist_names()
    active = get_active_watchlist()

    col1, col2 = st.columns([3, 1])
    with col1:
        selected = st.selectbox(
            "Active Watchlist",
            names,
            index=names.index(active) if active in names else 0,
            key="watchlist_selector"
        )
        if selected != active:
            set_active_watchlist(selected)
            st.rerun()

    with col2:
        if st.button("➕ New", key="new_watchlist_btn", use_container_width=True):
            st.session_state.show_new_watchlist = True

    # Create new watchlist
    if st.session_state.get('show_new_watchlist', False):
        with st.form("new_watchlist_form"):
            new_name = st.text_input("Watchlist Name", placeholder="My Watchlist")
            col1, col2 = st.columns(2)
            with col1:
                if st.form_submit_button("Create", use_container_width=True):
                    if new_name and new_name not in get_watchlist_names():
                        create_watchlist(new_name)
                        st.session_state.show_new_watchlist = False
                        st.success(f"Created '{new_name}'")
                        st.rerun()
            with col2:
                if st.form_submit_button("Cancel", use_container_width=True):
                    st.session_state.show_new_watchlist = False
                    st.rerun()

    # Current watchlist tickers
    current_tickers = get_watchlist_tickers(active)

    if current_tickers:
        st.markdown(f"**{active}** ({len(current_tickers)} tickers)")

        # Display as editable tags
        ticker_text = ", ".join(current_tickers)
        new_tickers = st.text_area(
            "Tickers (comma-separated)",
            value=ticker_text,
            height=80,
            key=f"watchlist_tickers_{active}"
        )

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            if st.button("💾 Save", key=f"save_{active}", use_container_width=True):
                tickers = [t.strip().upper() for t in new_tickers.split(",") if t.strip()]
                st.session_state.watchlists[active] = sorted(list(set(tickers)))
                save_watchlists_to_storage(st.session_state.watchlists, active)
                st.success("Saved!")
                st.rerun()
        with col2:
            if st.button("🗑️ Clear", key=f"clear_{active}", use_container_width=True):
                clear_watchlist(active)
                st.rerun()
        with col3:
            if st.button("✏️ Rename", key=f"rename_{active}", use_container_width=True):
                st.session_state.rename_watchlist = active
                st.rerun()
        with col4:
            if st.button("🗑️ Delete", key=f"delete_{active}", use_container_width=True):
                if active != DEFAULT_WATCHLIST_NAME:
                    delete_watchlist(active)
                    st.rerun()
    else:
        st.info("Watchlist is empty. Add tickers below.")

        # Quick add from scan results
        if df is not None and 'ticker' in df.columns:
            buy_tickers = df[df['signal'] == '🟢 BUY']['ticker'].head(10).tolist()
            if buy_tickers:
                if st.button(f"➕ Add Top 10 BUY Signals", key="add_buy_signals"):
                    add_tickers_to_watchlist(active, buy_tickers)
                    st.success(f"Added {len(buy_tickers)} tickers")
                    st.rerun()

    # Rename dialog
    if st.session_state.get('rename_watchlist'):
        with st.form("rename_watchlist_form"):
            old_name = st.session_state.rename_watchlist
            new_name = st.text_input("New Name", value=old_name)
            col1, col2 = st.columns(2)
            with col1:
                if st.form_submit_button("Rename", use_container_width=True):
                    if new_name and new_name not in get_watchlist_names():
                        rename_watchlist(old_name, new_name)
                        st.session_state.rename_watchlist = None
                        st.success(f"Renamed to '{new_name}'")
                        st.rerun()
            with col2:
                if st.form_submit_button("Cancel", use_container_width=True):
                    st.session_state.rename_watchlist = None
                    st.rerun()

    # Import/Export
    with st.expander("📤 Import / Export"):
        col1, col2 = st.columns(2)
        with col1:
            if st.button("📥 Export JSON", use_container_width=True):
                json_str = export_watchlists()
                st.download_button(
                    "Download",
                    data=json_str,
                    file_name=f"watchlists_{datetime.now().strftime('%Y%m%d')}.json",
                    mime="application/json",
                    use_container_width=True
                )
        with col2:
            uploaded = st.file_uploader("Import JSON", type="json", key="watchlist_import")
            if uploaded:
                json_str = uploaded.read().decode()
                if import_watchlists(json_str, merge=True):
                    st.success("Imported successfully!")
                    st.rerun()
                else:
                    st.error("Invalid format")

    # Quick add from scan
    if df is not None and 'ticker' in df.columns:
        with st.expander("➕ Quick Add from Scan"):
            col1, col2 = st.columns(2)
            with col1:
                if st.button("Add All BUY Signals", use_container_width=True):
                    tickers = df[df['signal'] == '🟢 BUY']['ticker'].tolist()
                    add_tickers_to_watchlist(active, tickers)
                    st.success(f"Added {len(tickers)} BUY tickers")
                    st.rerun()
            with col2:
                if st.button("Add All SELL Signals", use_container_width=True):
                    tickers = df[df['signal'] == '🔴 SELL']['ticker'].tolist()
                    add_tickers_to_watchlist(active, tickers)
                    st.success(f"Added {len(tickers)} SELL tickers")
                    st.rerun()

# Auto-load from localStorage on module import
init_watchlist_state()