import yaml

# Static S&P 500 list (yfinance compatible - dots converted to dashes)
sp500 = [
    "AAPL","MSFT","NVDA","GOOGL","AMZN","META","BRK-B","LLY","AVGO","TSLA",
    "JPM","V","UNH","XOM","MA","HD","PG","COST","JNJ","WMT",
    "ABBV","BAC","CVX","MRK","KO","PEP","TMO","ACN","CSCO","ADBE",
    "MCD","CRM","LIN","ABT","AMD","DHR","VZ","NFLX","TXN","NEE",
    "WFC","PM","BMY","RTX","HON","QCOM","UNP","SPGI","LOW","INTU",
    "IBM","GS","CAT","BLK","GE","AXP","PLD","ISRG","MDT","SYK",
    "ADI","AMGN","BKNG","T","VRTX","GILD","ADP","MDLZ","CB","REGN",
    "SO","C","PGR","CI","DUK","ZTS","EQIX","MO","TMUS","CL",
    "SHW","LRCX","MMC","PYPL","SLB","ICE","EL","APD","MU","NOW",
    "FCX","EOG","BSX","AON","ITW","PNC","WM","CME","NOC","ECL",
    "FIS","GD","APH","HUM","MAR","ORCL","AJG","SNPS","ROST","MSI",
    "CDNS","TRV","FTNT","PSX","MPC","NSC","ADSK","CTAS","OXY","MCK",
    "AZO","PCAR","MCO","KLAC","MNST","MCHP","CSX","CARR","PH","PAYX",
    "TT","AEP","DG","KMB","WELL","EXC","AFL","FDX","CHTR","SRE",
    "TDG","ROK","PSA","LULU","KMI","O","MPWR","IDXX","CTSH","DLR",
    "MSCI","CTVA","TEL","HLT","SPG","SYF","BK","GM","DXCM","FISV",
    "CBRE","GIS","HCA","EW","KDP","ANET","RMD","VLO","FAST","ODFL",
    "DHI","IR","ON","WMB","NXPI","WDAY","D","COF","STZ",
    "YUM","MRVL","KHC","PPG","MTD","WTW","LEN","MTB","AME","DVN",
    "K","CPRT","ETN","VICI","TTWO","FANG","MLM",
    "BKR","LHX","EXPE","ALGN","A","IQV","NDAQ","CEG","CPB","PAYC",
    "DOV","KEYS","URI","CMI","XYL","BIIB","WEC","AOS","TSCO","HPE",
    "CAH","VRSK","CF","AVB","TROW","ES","JCI","EFX","SBAC","ARE",
    "GRMN","ENPH","PTC","HOLX","ALLE","MKC","DXC","EPAM","PKG","J",
    "IPG","RCL","UAL","LUV","DAL","AAL","CCL","NCLH","MGM",
    "WYNN","LVS","HLT","MAR","CZR","BYD"
]

# Deduplicate
sp500 = list(dict.fromkeys(sp500))
print(f"Using {len(sp500)} S&P 500 tickers")

# Load existing config
with open('config.yaml', 'r') as f:
    config = yaml.safe_load(f)

# Replace stock_universe
config['stock_universe'] = sp500

# Save
with open('config.yaml', 'w') as f:
    yaml.dump(config, f, default_flow_style=False, sort_keys=False)

print("Updated config.yaml with S&P 500")
