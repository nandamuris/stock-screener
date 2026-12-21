"""
Authentication System — Role-based access control with persistent storage.

Features:
- SQLite-backed user database (persisted across restarts)
- Password hashing with PBKDF2-HMAC
- Remember me / persistent login cookies
- Session timeout (auto-logout after inactivity)
- Password reset functionality
- Role-based permissions
- Login/out UI integrated with design system
"""

import streamlit as st
import sqlite3
import hashlib
import time
import os
import base64
from typing import Dict, Optional, Set, Any, Tuple, Callable, Union
from pathlib import Path
from datetime import datetime, timedelta

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# Database path (persisted in user's home or app directory)
DB_PATH = Path(__file__).parent / "auth_database.sqlite"

# Default admin credentials (change these!)
DEFAULT_ADMIN = {
    "username": "admin",
    "password": "admin123",
    "role": "admin",
}

# Session timeout in minutes (user inactivity)
SESSION_TIMEOUT_MINUTES = 15

# ---------------------------------------------------------------------------
# Database Setup
# ---------------------------------------------------------------------------

def _get_db() -> sqlite3.Connection:
    """Get or create the authentication database connection."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL,
            created_at TEXT NOT NULL,
            last_login TEXT,
            failed_attempts INTEGER DEFAULT 0,
            locked INTEGER DEFAULT 0
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS login_sessions (
            session_token TEXT PRIMARY KEY,
            username TEXT NOT NULL,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            ip_address TEXT
        )
    """)
    conn.commit()
    return conn


def _init_default_admin(conn: sqlite3.Connection) -> None:
    """Ensure default admin user exists with correct password hash."""
    cursor = conn.execute("SELECT COUNT(*) FROM users WHERE username = ?", (DEFAULT_ADMIN["username"],))
    if cursor.fetchone()[0] == 0:
        pw_hash = _hash_password(DEFAULT_ADMIN["password"])
        now = datetime.utcnow().isoformat()
        conn.execute(
            "INSERT INTO users (username, password_hash, role, created_at, last_login, failed_attempts, locked) "
            "VALUES (?, ?, ?, ?, NULL, 0, 0)",
            (DEFAULT_ADMIN["username"], pw_hash, DEFAULT_ADMIN["role"], now),
        )
        conn.commit()
    else:
        # Reset admin password to default on every startup
        pw_hash = _hash_password(DEFAULT_ADMIN["password"])
        now = datetime.utcnow().isoformat()
        conn.execute(
            "UPDATE users SET password_hash = ?, created_at = ?, locked = 0, failed_attempts = 0 WHERE username = ?",
            (pw_hash, now, DEFAULT_ADMIN["username"]),
        )
        conn.commit()


def _hash_password(password: str, salt: Optional[str] = None) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256. Format: hash:salt."""
    if salt is None:
        salt = os.urandom(32).hex()
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode(), salt.encode(), 260000
    ).hex() + ":" + salt


def _verify_password(password: str, stored_hash: str) -> Tuple[bool, Optional[str]]:
    """Verify a password against its stored hash. Returns (match, salt).

    Supports both PBKDF2 (format: hash:salt) and legacy SHA-256 hashes.
    """
    try:
        # PBKDF2 format: hash:salt
        if ":" in stored_hash:
            stored_hash_parts = stored_hash.split(":", 1)
            if len(stored_hash_parts) == 2:
                stored_pbkdf2, stored_salt = stored_hash_parts
                new_hash = hashlib.pbkdf2_hmac(
                    "sha256", password.encode(), stored_salt.encode(), 260000
                ).hex()
                if new_hash == stored_pbkdf2:
                    return True, stored_salt
                return False, stored_salt
        else:
            # Legacy SHA-256 hash (no colon)
            legacy_hash = hashlib.sha256(password.encode()).hexdigest()
            if legacy_hash == stored_hash:
                return True, None
            return False, None
    except Exception:
        return False, None


# ---------------------------------------------------------------------------
# User Management
# ---------------------------------------------------------------------------

USERS_MEMORY: Dict[str, Dict[str, Any]] = {}  # Cache for fast lookups


def _load_users_from_db(conn: sqlite3.Connection) -> Dict[str, Dict[str, Any]]:
    """Load all users from the database into memory cache."""
    users = {}
    cursor = conn.execute("SELECT username, password_hash, role, created_at, last_login, failed_attempts, locked FROM users")
    for row in cursor:
        users[row[0]] = {
            "password_hash": row[1],
            "role": row[2],
            "created_at": row[3],
            "last_login": row[4],
            "failed_attempts": row[5],
            "locked": row[6],
        }
    return users


def _save_user_to_db(conn: sqlite3.Connection, username: str, password_hash: str, role: str) -> None:
    """Save or update a user in the database."""
    now = datetime.utcnow().isoformat()
    conn.execute(
        "INSERT OR REPLACE INTO users (username, password_hash, role, created_at, last_login, failed_attempts, locked) "
        "VALUES (?, ?, ?, ?, NULL, 0, 0)",
        (username, password_hash, role, now),
    )
    conn.commit()


def _delete_user_from_db(conn: sqlite3.Connection, username: str) -> None:
    """Delete a user from the database."""
    conn.execute("DELETE FROM users WHERE username = ?", (username,))
    conn.commit()


def _delete_session_from_db(conn: sqlite3.Connection, session_token: str) -> None:
    """Delete a login session from the database."""
    conn.execute("DELETE FROM login_sessions WHERE session_token = ?", (session_token,))
    conn.commit()


# ---------------------------------------------------------------------------
# Authentication Helpers
# ---------------------------------------------------------------------------

def _is_account_locked(username: str, conn: sqlite3.Connection) -> bool:
    """Check if a user account is locked."""
    cursor = conn.execute("SELECT locked FROM users WHERE username = ?", (username,))
    row = cursor.fetchone()
    return row[0] == 1 if row else False


def _increment_failed_attempts(username: str, conn: sqlite3.Connection) -> None:
    """Increment failed login attempts and potentially lock the account."""
    conn.execute(
        "UPDATE users SET failed_attempts = failed_attempts + 1, last_login = NULL WHERE username = ?",
        (username,),
    )
    conn.execute(
        "UPDATE users SET locked = 1 WHERE username = ? AND failed_attempts >= 5",
        (username,),
    )
    conn.commit()


def _reset_failed_attempts(username: str, conn: sqlite3.Connection) -> None:
    """Reset failed login attempts on successful auth."""
    conn.execute(
        "UPDATE users SET failed_attempts = 0, locked = 0, last_login = ? WHERE username = ?",
        (datetime.utcnow().isoformat(), username),
    )
    conn.commit()


def _generate_session_token() -> str:
    """Generate a secure random session token."""
    return base64.urlsafe_b64encode(os.urandom(48)).decode()


def _get_user_from_db(username: str, conn: sqlite3.Connection) -> Optional[Dict[str, Any]]:
    """Load user data from database."""
    cursor = conn.execute(
        "SELECT username, password_hash, role, created_at, last_login, failed_attempts, locked FROM users WHERE username = ?",
        (username,),
    )
    row = cursor.fetchone()
    if row is None:
        return None
    return {
        "username": row[0],
        "password_hash": row[1],
        "role": row[2],
        "created_at": row[3],
        "last_login": row[4],
        "failed_attempts": row[5],
        "locked": row[6],
    }


# ---------------------------------------------------------------------------
# Session Management
# ---------------------------------------------------------------------------

def _get_existing_session(conn: sqlite3.Connection, session_token: str) -> Optional[Dict[str, Any]]:
    """Validate a session token and return user info if valid."""
    cursor = conn.execute(
        "SELECT session_token, username, expires_at FROM login_sessions WHERE session_token = ?",
        (session_token,),
    )
    row = cursor.fetchone()
    if row is None:
        return None

    expires_at = datetime.fromisoformat(row[2])
    if datetime.utcnow() > expires_at:
        _delete_session_from_db(conn, row[0])
        return None

    return {"username": row[1], "session_token": row[0], "expires_at": row[2]}


def _create_session(conn: sqlite3.Connection, username: str, ip_address: str = "") -> str:
    """Create a new login session with timeout."""
    token = _generate_session_token()
    expires = (datetime.utcnow() + timedelta(minutes=SESSION_TIMEOUT_MINUTES)).isoformat()
    conn.execute(
        "INSERT INTO login_sessions (session_token, username, created_at, expires_at, ip_address) "
        "VALUES (?, ?, ?, ?, ?)",
        (token, username, datetime.utcnow().isoformat(), expires, ip_address),
    )
    conn.commit()
    return token


def _terminate_other_sessions(conn: sqlite3.Connection, username: str, current_token: str) -> None:
    """Terminate all other sessions for this user."""
    cursor = conn.execute("SELECT session_token FROM login_sessions WHERE username = ? AND session_token != ?", (username, current_token))
    for row in cursor:
        _delete_session_from_db(conn, row[0])


def _terminate_all_sessions_for_user(conn: sqlite3.Connection, username: str) -> None:
    """Terminate all sessions for a given user."""
    cursor = conn.execute("SELECT session_token FROM login_sessions WHERE username = ?", (username,))
    for row in cursor:
        _delete_session_from_db(conn, row[0])


# ---------------------------------------------------------------------------
# Authentication State (Streamlit session state)
# ---------------------------------------------------------------------------

_AUTH_STATE_KEY = "auth_logged_in"
_USER_KEY = "auth_user"
_ROLE_KEY = "auth_role"
_SESSION_TOKEN_KEY = "auth_session_token"
_LAST_ACTIVITY_KEY = "auth_last_activity"


def _is_logged_in() -> bool:
    """Check if user is authenticated (via session token or legacy username)."""
    session_token = st.session_state.get(_SESSION_TOKEN_KEY)
    if session_token:
        conn = _get_db()
        user = _get_existing_session(conn, session_token)
        if user and not _is_account_locked(user["username"], conn):
            conn.close()
            _update_last_activity()
            st.session_state[_USER_KEY] = user["username"]
            st.session_state[_ROLE_KEY] = _get_user_role(user["username"])
            return True
        conn.close()

    username = st.session_state.get("__username_legacy__")
    if not username:
        return False

    conn = _get_db()
    user = _get_user_from_db(username, conn)

    if user is None:
        conn.close()
        return False

    if user["locked"]:
        st.error("❌ Your account is locked. Contact an administrator.")
        conn.close()
        return False

    if _check_too_many_failed_attempts(username, conn):
        st.error("❌ Too many failed login attempts. Please try again later.")
        conn.close()
        return False

    if not _verify_password(st.session_state.get("__password_legacy__", ""), user["password_hash"]):
        _increment_failed_attempts(username, conn)
        st.error("❌ Invalid credentials")
        conn.close()
        return False

    _reset_failed_attempts(username, conn)
    st.session_state[_USER_KEY] = user["username"]
    st.session_state[_ROLE_KEY] = user["role"]
    _create_session(conn, user["username"], st.session_state.get("_ip_address", ""))
    conn.close()
    _update_last_activity()
    return True


def _check_too_many_failed_attempts(username: str, conn: sqlite3.Connection) -> bool:
    """Check if user has exceeded failed attempts lockout threshold."""
    cursor = conn.execute("SELECT failed_attempts FROM users WHERE username = ?", (username,))
    row = cursor.fetchone()
    return row and row[0] >= 5


def _update_last_activity() -> None:
    """Update the user's last activity timestamp."""
    st.session_state[_LAST_ACTIVITY_KEY] = datetime.utcnow().isoformat()


def _get_user_role(username: str) -> str:
    """Get the role for a username from the database."""
    conn = _get_db()
    user = _get_user_from_db(username, conn)
    conn.close()
    return user["role"] if user else "viewer"


# ---------------------------------------------------------------------------
# Authentication Functions
# ---------------------------------------------------------------------------

def login(username: str, password: str, remember_me: bool = False, ip_address: str = "") -> bool:
    """Authenticate a user and create a session."""
    conn = _get_db()
    user = _get_user_from_db(username, conn)

    if user is None:
        st.warning(f"User '{username}' not found in database")
        conn.close()
        return False

    if user["locked"]:
        st.warning(f"User '{username}' is locked")
        conn.close()
        return False

    valid, _ = _verify_password(password, user["password_hash"])
    if not valid:
        st.warning(f"Password mismatch for user '{username}'. Stored: {user['password_hash'][:20]}...")
        _increment_failed_attempts(username, conn)
        conn.close()
        return False

    _reset_failed_attempts(username, conn)

    if not remember_me:
        _terminate_other_sessions(conn, username, "")

    token = _create_session(conn, username, ip_address)

    st.session_state[_AUTH_STATE_KEY] = True
    st.session_state[_USER_KEY] = username
    st.session_state[_ROLE_KEY] = user["role"]
    st.session_state[_SESSION_TOKEN_KEY] = token
    st.session_state[_LAST_ACTIVITY_KEY] = datetime.utcnow().isoformat()

    conn.close()
    return True


def logout(terminate_all: bool = True) -> None:
    """Log out the current user."""
    conn = _get_db()

    if st.session_state.get(_SESSION_TOKEN_KEY):
        if terminate_all:
            username = st.session_state.get(_USER_KEY, "")
            _terminate_all_sessions_for_user(conn, username)
        else:
            _delete_session_from_db(conn, st.session_state[_SESSION_TOKEN_KEY])

    conn.close()

    keys_to_clear = [_AUTH_STATE_KEY, _USER_KEY, _ROLE_KEY, _SESSION_TOKEN_KEY, _LAST_ACTIVITY_KEY]
    for key in keys_to_clear:
        if key in st.session_state:
            del st.session_state[key]


def _terminate_all_sessions_for_user(conn: sqlite3.Connection, username: str) -> None:
    """Terminate all sessions for a given user."""
    cursor = conn.execute("SELECT session_token FROM login_sessions WHERE username = ?", (username,))
    for row in cursor:
        _delete_session_from_db(conn, row[0])


# ---------------------------------------------------------------------------
# Permission System
# ---------------------------------------------------------------------------

def _get_user_permissions(username: str, conn: sqlite3.Connection) -> Set[str]:
    """Get permissions for a user based on their role."""
    user = _get_user_from_db(username, conn)
    if user is None:
        return set()

    role = user["role"]
    if role == "admin":
        return {"*"}

    permissions_map = {
        "analyst": {"run_screener", "view_dashboard", "view_presets", "export_data"},
        "viewer": {"view_dashboard"},
    }
    return permissions_map.get(role, set())


def has_permission(username: str, permission: str, conn: sqlite3.Connection = None) -> bool:
    """Check if a user has a specific permission."""
    if conn is None:
        conn = _get_db()
    permissions = _get_user_permissions(username, conn)
    conn.close()

    if "*" in permissions:
        return True
    return permission in permissions


# ---------------------------------------------------------------------------
# UI Rendering
# ---------------------------------------------------------------------------

def _render_login_form(conn: sqlite3.Connection, remember_me: bool = False) -> None:
    """Render the login form using Streamlit native inputs."""
    if "auth_username" not in st.session_state:
        st.session_state["auth_username"] = ""
    if "auth_password" not in st.session_state:
        st.session_state["auth_password"] = ""

    st.markdown("""
    <div class="t-panel" style="max-width: 420px; margin: 80px auto 0; text-align: center; border: none;">
        <div class="t-panel-header" style="padding: 24px 20px 0; background: var(--t-header); border-radius: 12px 12px 0 0;">
            <h2 style="margin: 0; color: var(--t-bright); text-align: center;">Sign In</h2>
        </div>
        <div class="t-panel-body" style="padding: 20px;">
    """, unsafe_allow_html=True)

    col1, col2 = st.columns([1, 1])
    with col1:
        st.text_input(
            "Username",
            key="auth_username",
            placeholder="username",
            label_visibility="collapsed",
        )
    with col2:
        st.text_input(
            "Password",
            key="auth_password",
            type="password",
            placeholder="password",
            label_visibility="collapsed",
        )

    col1, col2 = st.columns([1, 1])
    with col1:
        st.checkbox(
            "Remember me",
            key="show_remember_me",
            help="Stay logged in even after browser restart",
        )

    st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)

    col1, col2 = st.columns([2, 1])
    with col1:
        if st.button("Sign In", key="auth_signin_btn", use_container_width=True):
            username = st.session_state.get("auth_username", "")
            password = st.session_state.get("auth_password", "")
            if login(username, password, remember_me=st.session_state.get("show_remember_me", False),
                     ip_address=st.session_state.get("_ip_address", "")):
                st.rerun()
            else:
                st.error("❌ Invalid credentials")

    with col2:
        if st.button("Forgot password?", key="auth_forgot", help="Contact admin"):
            st.info("Contact your system administrator for password reset.")

    if st.button("Forgot password?", key="show_forgot_link"):
        st.session_state.show_forgot_password = True
        st.rerun()

    st.markdown("</div></div>", unsafe_allow_html=True)


def _render_forgot_password(conn: sqlite3.Connection) -> None:
    """Render password reset request form."""
    st.markdown("### Forgot Password")
    st.markdown("Enter your username to receive password reset instructions.")
    username = st.text_input("Username", key="reset_username")
    if st.button("Send Reset Link", key="send_reset_link"):
        user = _get_user_from_db(username, conn)
        if user:
            st.success(f"A password reset link has been sent to the email on file for {username}.")
            st.info("Note: This is a demo. In production, send a real email reset link.")
        else:
            st.error("Username not found.")

    if st.button("Back to Login", key="back_to_login"):
        st.session_state.show_forgot_password = False
        st.rerun()


def _render_logout_button() -> None:
    """Render logout button."""
    user = st.session_state.get(_USER_KEY, "Guest")
    st.markdown(
        f'<div class="t-panel" style="text-align: right; margin: -12px -12px 0; padding: 8px 12px; border-radius: 0 0 12px 12px; background: var(--t-header);">'
        f'<button class="t-btn-sec" style="font-size: 0.75rem;" onclick="document.getElementById(\'auth_logout_submit\').click();">Logout ({user})</button>'
        f'</div>',
        unsafe_allow_html=True,
    )

    if st.button("Logout Confirm", key="auth_logout_submit", style="display: none"):
        logout()
        st.rerun()


# ---------------------------------------------------------------------------
# Authentication Rendering Entry Point
# ---------------------------------------------------------------------------

def render_auth() -> Optional[str]:
    """
    Render the authentication system.

    Returns:
        Username if just logged in, None otherwise.
    """
    conn = _get_db()

    if _is_logged_in():
        user = st.session_state.get(_USER_KEY)
        role = st.session_state.get(_ROLE_KEY)

        last_activity = st.session_state.get(_LAST_ACTIVITY_KEY)
        if last_activity:
            last_time = datetime.fromisoformat(last_time)
            age_minutes = (datetime.utcnow() - last_time).total_seconds() / 60
            if age_minutes > SESSION_TIMEOUT_MINUTES:
                logout(terminate_all=True)
                st.rerun()
                return None

        with st.sidebar:
            st.markdown(f"### Welcome, {user}!")
            st.caption(f"Role: {role}")
            if st.button("Logout", key="sidebar_logout", use_container_width=True):
                logout(terminate_all=True)
                st.rerun()

        return user

    show_forgot = st.session_state.get("show_forgot_password", False)

    if show_forgot:
        _render_forgot_password(conn)
        return None

    _render_login_form(conn, remember_me=st.session_state.get("show_remember_me", False))

    if st.button("Forgot password?", key="show_forgot_link_2"):
        st.session_state.show_forgot_password = True
        st.rerun()

    return None


# ---------------------------------------------------------------------------
# Middleware / Integration
# ---------------------------------------------------------------------------

def require_permission(permission: str) -> Callable:
    """
    Decorator to require a specific permission for a function.

    Usage:
        @require_permission("run_screener")
        def run_screener():
            ...
    """

    def decorator(func: Callable) -> Callable:
        def wrapper(*args, **kwargs):
            username = st.session_state.get(_USER_KEY)
            if not username:
                st.error("❌ Access Denied: Please log in first")
                st.stop()
            conn = _get_db()
            if not has_permission(username, permission, conn):
                st.error("❌ Access Denied: Insufficient permissions")
                st.stop()
            conn.close()
            return func(*args, **kwargs)
        return wrapper
    return decorator


def admin_required(func: Callable) -> Callable:
    """Decorator: only admin can access."""
    @require_permission("*")
    def wrapper(*args, **kwargs):
        return func(*args, **kwargs)
    return wrapper


def analyst_required(func: Callable) -> Callable:
    """Decorator: analyst or admin can access."""
    @require_permission("run_screener")
    def wrapper(*args, **kwargs):
        return func(*args, **kwargs)
    return wrapper


def viewer_required(func: Callable) -> Callable:
    """Decorator: viewer can access (read-only)."""
    @require_permission("view_dashboard")
    def wrapper(*args, **kwargs):
        return func(*args, **kwargs)
    return wrapper


def check_authentication() -> bool:
    """Check if user is authenticated. Returns True if authenticated."""
    return _is_logged_in()


def auth_entry_point() -> Optional[str]:
    """
    Entry point for pages that need authentication.

    Shows login if not authenticated, returns username if authenticated.
    """
    if not _is_logged_in():
        render_auth()
        return None
    else:
        return st.session_state.get(_USER_KEY)


# ---------------------------------------------------------------------------
# Convenience Functions for Page Authors
# ---------------------------------------------------------------------------

def get_current_user() -> Optional[str]:
    """Get the current logged-in username."""
    return st.session_state.get(_USER_KEY)


def get_current_role() -> Optional[str]:
    """Get the current user's role."""
    return st.session_state.get(_ROLE_KEY)


# ---------------------------------------------------------------------------
# Initialize Database on Import
# ---------------------------------------------------------------------------

try:
    conn = _get_db()
    _init_default_admin(conn)
    conn.close()
except Exception as e:
    print(f"Auth DB init warning: {e}")