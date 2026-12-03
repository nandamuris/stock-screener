import sqlite3
import os
import requests

# 1. Setup database with mock data
db_path = os.path.join(os.path.dirname(__file__), 'data', 'stock_screener.db')
os.makedirs(os.path.dirname(db_path), exist_ok=True)

conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# Create tables
cursor.execute("""
    CREATE TABLE IF NOT EXISTS stocks (
        ticker TEXT PRIMARY KEY,
        name TEXT
    )
""")
cursor.execute("""
    CREATE TABLE IF NOT EXISTS fundamentals (
        ticker TEXT PRIMARY KEY,
        pe_ratio REAL,
        pb_ratio REAL,
        market_cap REAL,
        revenue_growth REAL,
        eps_growth REAL,
        debt_to_equity REAL,
        roe REAL,
        profit_margin REAL
    )
""")

# Insert mock data for 10 stocks
mock_stocks = [
    ("AAPL", "Apple Inc.", 28.5, 45.2, 3000000000000, 0.08, 0.12, 1.5, 0.45, 0.25),
    ("MSFT", "Microsoft Corp.", 32.1, 12.8, 2500000000000, 0.10, 0.15, 0.8, 0.38, 0.32),
    ("GOOGL", "Alphabet Inc.", 22.4, 6.2, 1800000000000, 0.15, 0.18, 0.05, 0.28, 0.22),
    ("AMZN", "Amazon.com Inc.", 45.6, 9.8, 1500000000000, 0.12, 0.20, 1.2, 0.15, 0.05),
    ("META", "Meta Platforms", 20.3, 4.5, 800000000000, 0.18, 0.22, 0.1, 0.35, 0.28),
    ("NVDA", "NVIDIA Corp.", 55.2, 35.8, 2200000000000, 0.25, 0.30, 0.3, 0.65, 0.48),
    ("TSLA", "Tesla Inc.", 75.4, 18.2, 750000000000, 0.20, 0.25, 1.8, 0.18, 0.12),
    ("JPM", "JPMorgan Chase", 12.5, 1.8, 500000000000, 0.05, 0.08, 2.5, 0.15, 0.30),
    ("V", "Visa Inc.", 30.2, 14.5, 550000000000, 0.10, 0.14, 0.6, 0.40, 0.52),
    ("JNJ", "Johnson & Johnson", 18.8, 6.5, 450000000000, 0.03, 0.05, 0.4, 0.28, 0.22),
]

for ticker, name, pe, pb, mcap, rev_g, eps_g, de, roe, pm in mock_stocks:
    cursor.execute("INSERT OR REPLACE INTO stocks (ticker, name) VALUES (?, ?)", (ticker, name))
    cursor.execute("""
        INSERT OR REPLACE INTO fundamentals 
        (ticker, pe_ratio, pb_ratio, market_cap, revenue_growth, eps_growth, debt_to_equity, roe, profit_margin)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (ticker, pe, pb, mcap, rev_g, eps_g, de, roe, pm))

conn.commit()

# 2. Read and send alerts via DIRECT ntfy API
cursor.execute("SELECT ticker, name FROM stocks")
stocks = cursor.fetchall()

topic = 'stock-screener'
url = f'https://ntfy.sh/{topic}'
headers = {
    'Title': 'Stock Screener Alert',
    'Tags': 'warning',
}

sent = 0
for ticker, name in stocks:
    cursor.execute("SELECT * FROM fundamentals WHERE ticker=?", (ticker,))
    row = cursor.fetchone()
    
    if row:
        cursor.execute("PRAGMA table_info(fundamentals)")
        columns = [col[1] for col in cursor.fetchall()]
        
        # Build message
        msg_parts = [f"📊 {ticker} ({name}) Fundamentals"]
        for col, val in zip(columns, row):
            if val is not None and col != 'ticker':
                if isinstance(val, float):
                    if 'growth' in col or 'ratio' in col:
                        val = f"{val:.2f}"
                    elif 'margin' in col or 'roe' in col:
                        val = f"{val:.2%}"
                msg_parts.append(f"{col}: {val}")
        
        message = " | ".join(msg_parts)
        
        # Direct ntfy API call (bypassing broken method)
        response = requests.post(url, data=message, headers={
            'Title': f'{ticker} Fundamentals',
            'Tags': 'warning',
        }, timeout=10)
        
        if response.status_code == 200:
            print(f"✅ NTFY sent for {ticker}")
        else:
            print(f"❌ Failed for {ticker}: {response.status_code}")

conn.close()
print("\nDone! Check your ntfy app.")
