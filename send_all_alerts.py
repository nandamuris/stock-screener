import sqlite3
import os
from src.notifications.email_notifier import EmailNotifier

# 1. Database Connection
db_path = os.path.join(os.path.dirname(__file__), 'data', 'stock_screener.db')
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# 2. Find Tickers (looks for a table with 'ticker' column)
cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = [t[0] for t in cursor.fetchall()]
ticker_table = next((t for t in tables if t != 'fundamentals'), tables[0])

cursor.execute(f"SELECT ticker FROM {ticker_table}")
tickers = [row[0] for row in cursor.fetchall()]
print(f"Found {len(tickers)} stocks in database ({ticker_table})")

# 3. Initialize Notifier
n = EmailNotifier()
sent_count = 0

# 4. Iterate and Send
for ticker in tickers:
    try:
        # Get fundamental data (assuming table name is 'fundamentals')
        cursor.execute("SELECT * FROM fundamentals WHERE ticker=?", (ticker,))
        row = cursor.fetchone()
        
        if row:
            cursor.execute("PRAGMA table_info(fundamentals)")
            columns = [col[1] for col in cursor.fetchall()]
            
            # Format message with all available fundamentals
            msg_parts = [f"📊 {ticker} Fundamentals"]
            for col, val in zip(columns, row):
                if val is not None:
                    msg_parts.append(f"{col}: {val}")
            
            message = " | ".join(msg_parts)
            
            # Send via ntfy (which we confirmed works)
            if n.send_ntfy(message):
                sent_count += 1
                print(f"✅ NTFY sent for {ticker}")
        else:
            print(f"⚠️ No fundamentals data for {ticker}")
            
    except Exception as e:
        print(f"❌ Error for {ticker}: {e}")

conn.close()
print(f"\nSent {sent_count} alerts!")
