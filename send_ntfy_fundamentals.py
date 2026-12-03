import sqlite3
import os
from src.notifications.email_notifier import EmailNotifier

# Connect to the database
db_path = os.path.join(os.path.dirname(__file__), 'data', 'stock_screener.db')
if not os.path.exists(db_path):
    db_path = '/Users/srinivasnandamuri/stock-screener/data/stock_screener.db'

print(f"Connecting to database: {db_path}")
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# List all tables
cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = cursor.fetchall()
print(f"Tables found: {[t[0] for t in tables]}")

# Get tickers
tickers = []
for table in tables:
    tname = table[0]
    try:
        cursor.execute(f"SELECT ticker FROM {tname} LIMIT 5")
        rows = cursor.fetchall()
        if rows:
            tickers = [row[0] for row in rows]
            print(f"Found tickers in table '{tname}': {tickers[:5]}")
            break
    except:
        continue

if not tickers:
    cursor.execute("SELECT ticker FROM fundamentals LIMIT 10")
    tickers = [row[0] for row in cursor.fetchall()]
    print(f"Found tickers in fundamentals: {tickers[:5]}")

# Send ntfy notifications
from src.notifications.email_notifier import EmailNotifier
n = EmailNotifier()

sent_count = 0
for ticker in tickers:
    try:
        cursor.execute("SELECT * FROM fundamentals WHERE ticker=?", (ticker,))
        row = cursor.fetchone()
        if row:
            cursor.execute("PRAGMA table_info(fundamentals)")
            columns = [col[1] for col in cursor.fetchall()]
            msg_parts = [f"📊 {ticker} Fundamentals"]
            for col, val in zip(columns, row):
                if val is not None:
                    msg_parts.append(f"{col}: {val}")
            message = " | ".join(msg_parts)
            result = n.send_ntfy(message)
            sent_count += 1
            print(f"✅ NTFY sent for {ticker}")
        else:
            print(f"⚠️ No fundamentals data for {ticker}")
    except Exception as e:
        print(f"❌ Error for {ticker}: {e}")

conn.close()
print(f"\nSent {sent_count} ntfy notifications to your iPhone!")
