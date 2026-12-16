import pandas as pd

# Define Sector & Industry mapping for S&P 500 / Hedge Fund watchlist
SECTOR_MAP = {
    # AI / Semiconductors
    'NVDA': ('Technology', 'AI / Semiconductors'),
    'AMD': ('Technology', 'AI / Semiconductors'),
    'AVGO': ('Technology', 'AI / Semiconductors'),
    'INTC': ('Technology', 'AI / Semiconductors'),
    'QCOM': ('Technology', 'AI / Semiconductors'),
    'TXN': ('Technology', 'AI / Semiconductors'),
    'MU': ('Technology', 'AI / Semiconductors'),
    'KLAC': ('Technology', 'AI / Semiconductors'),
    'LRCX': ('Technology', 'AI / Semiconductors'),
    'AMAT': ('Technology', 'AI / Semiconductors'),
    'MRVL': ('Technology', 'AI / Semiconductors'),
    'ADI': ('Technology', 'AI / Semiconductors'),
    'ON': ('Technology', 'AI / Semiconductors'),

    # Mega-Cap Tech / Cloud
    'AAPL': ('Technology', 'Consumer Tech'),
    'MSFT': ('Technology', 'Cloud & Enterprise'),
    'GOOGL': ('Communication', 'Search & Cloud'),
    'GOOG': ('Communication', 'Search & Cloud'),
    'AMZN': ('Consumer Cyclical', 'E-Commerce & Cloud'),
    'META': ('Communication', 'Social & Ads'),
    'TSLA': ('Automotive', 'EV / AI'),

    # Software / Cybersecurity
    'CRM': ('Technology', 'Software / SaaS'),
    'ADBE': ('Technology', 'Software / SaaS'),
    'NOW': ('Technology', 'Software / SaaS'),
    'PANW': ('Technology', 'Cybersecurity'),
    'FTNT': ('Technology', 'Cybersecurity'),
    'ORCL': ('Technology', 'Enterprise Software'),
    'IBM': ('Technology', 'Enterprise Tech'),

    # Retail & E-Commerce
    'WMT': ('Consumer Defensive', 'Retail'),
    'COST': ('Consumer Defensive', 'Retail'),
    'TGT': ('Consumer Defensive', 'Retail'),
    'HD': ('Consumer Cyclical', 'Home Improvement'),
    'LOW': ('Consumer Cyclical', 'Home Improvement'),
    'NKE': ('Consumer Cyclical', 'Apparel'),
    'SBUX': ('Consumer Cyclical', 'Restaurants'),
    'MCD': ('Consumer Cyclical', 'Restaurants'),
    'CMG': ('Consumer Cyclical', 'Restaurants'),
    'TJX': ('Consumer Cyclical', 'Retail'),
    'ROST': ('Consumer Cyclical', 'Retail'),

    # Banking & Financials
    'JPM': ('Financials', 'Banking'),
    'BAC': ('Financials', 'Banking'),
    'WFC': ('Financials', 'Banking'),
    'GS': ('Financials', 'Investment Banking'),
    'MS': ('Financials', 'Investment Banking'),
    'C': ('Financials', 'Banking'),
    'AXP': ('Financials', 'Credit / Cards'),
    'BLK': ('Financials', 'Asset Management'),
    'SCHW': ('Financials', 'Brokerage'),

    # Fintech & Payments
    'V': ('Financials', 'Payments'),
    'MA': ('Financials', 'Payments'),
    'PYPL': ('Financials', 'Fintech'),
    'SQ': ('Financials', 'Fintech'),
    'FIS': ('Financials', 'Fintech'),
    'FISV': ('Financials', 'Fintech'),

    # Healthcare / Pharma / Biotech
    'JNJ': ('Healthcare', 'Pharma'),
    'UNH': ('Healthcare', 'Health Insurance'),
    'LLY': ('Healthcare', 'Pharma / Obesity'),
    'ABBV': ('Healthcare', 'Pharma'),
    'MRK': ('Healthcare', 'Pharma'),
    'PFE': ('Healthcare', 'Pharma'),
    'ABT': ('Healthcare', 'Medical Devices'),
    'TMO': ('Healthcare', 'Life Sciences'),
    'DHR': ('Healthcare', 'Life Sciences'),
    'AMGN': ('Healthcare', 'Biotech'),
    'GILD': ('Healthcare', 'Biotech'),
    'VRTX': ('Healthcare', 'Biotech'),
    'REGN': ('Healthcare', 'Biotech'),
    'ISRG': ('Healthcare', 'Robotic Surgery'),
    'BSX': ('Healthcare', 'Medical Devices'),

    # Energy & Oil
    'XOM': ('Energy', 'Oil & Gas'),
    'CVX': ('Energy', 'Oil & Gas'),
    'COP': ('Energy', 'Oil & Gas'),
    'EOG': ('Energy', 'Oil & Gas'),
    'SLB': ('Energy', 'Oilfield Services'),
    'OXY': ('Energy', 'Oil & Gas'),
    'MPC': ('Energy', 'Refining'),
    'PSX': ('Energy', 'Refining'),
    'VLO': ('Energy', 'Refining'),

    # Aerospace & Defense
    'CAT': ('Industrials', 'Machinery'),
    'DE': ('Industrials', 'Agriculture'),
    'RTX': ('Industrials', 'Defense'),
    'LMT': ('Industrials', 'Defense'),
    'BA': ('Industrials', 'Aerospace'),
    'HON': ('Industrials', 'Conglomerate'),
    'GE': ('Industrials', 'Aerospace & Energy'),
    'UPS': ('Industrials', 'Logistics'),
    'FDX': ('Industrials', 'Logistics'),
    'NOC': ('Industrials', 'Defense'),
    'GD': ('Industrials', 'Defense'),

    # Media & Entertainment
    'NFLX': ('Communication', 'Streaming'),
    'DIS': ('Communication', 'Media / Parks'),
    'CMCSA': ('Communication', 'Telecom & Media'),
    'VZ': ('Communication', 'Telecom'),
    'T': ('Communication', 'Telecom'),
    'TMUS': ('Communication', 'Telecom'),

    # Consumer Staples
    'PG': ('Consumer Defensive', 'Household Products'),
    'KO': ('Consumer Defensive', 'Beverages'),
    'PEP': ('Consumer Defensive', 'Beverages & Snacks'),
    'PM': ('Consumer Defensive', 'Tobacco'),
    'MO': ('Consumer Defensive', 'Tobacco'),
    'CL': ('Consumer Defensive', 'Household'),
}

# Update finviz_pro_final.py to use this mapping
with open('finviz_pro_final.py', 'r') as f:
    content = f.read()

sector_patch = '''
# Map Sector & Industry
SECTOR_MAP = ''' + str(SECTOR_MAP) + '''

def get_sector(ticker):
    return SECTOR_MAP.get(ticker, ('Other', 'Other'))[0]

def get_industry(ticker):
    return SECTOR_MAP.get(ticker, ('Other', 'Other'))[1]

# Apply to DataFrame
if 'ticker' in df.columns:
    df['sector'] = df['ticker'].apply(get_sector)
    df['industry'] = df['ticker'].apply(get_industry)
'''

# Insert patch after df = load_all_data()
if 'df = load_all_data()' in content and 'df[\'sector\']' not in content:
    content = content.replace('df = load_all_data()', 'df = load_all_data()\n' + sector_patch)

# Update column display to include sector & industry
old_cols = "cols = ['ticker', 'current_price', 'phase', 'score', 'entry_quality', 'stop_loss', 'target', 'rr_ratio', 'signal', 'reasons']"
new_cols = "cols = ['ticker', 'sector', 'industry', 'current_price', 'phase', 'score', 'entry_quality', 'stop_loss', 'target', 'rr_ratio', 'signal', 'reasons']"

if old_cols in content:
    content = content.replace(old_cols, new_cols)

# Add Industry Grouping to Treemap
old_tree = "path=['phase_name','ticker']"
new_tree = "path=['sector','industry','ticker']"
if old_tree in content:
    content = content.replace(old_tree, new_tree)

# Write back
with open('finviz_pro_final.py', 'w') as f:
    f.write(content)

print("Sector & Industry grouping (AI, Retail, Tech, Fintech, etc.) added!")
