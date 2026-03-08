"""Pacifica protocol constants."""

BASE_URL = "https://api.pacifica.fi/api/v1"
WS_URL = "wss://ws.pacifica.fi/ws"

SYMBOLS = ["ETH", "BTC", "SOL", "XRP", "HYPE", "DOGE", "PUMP", "FARTCOIN"]

INTERVALS = ["1m", "5m", "15m", "1h", "4h", "1d"]

# Funding rates paid every 8h — arb signal threshold
FUNDING_ARB_THRESHOLD = 0.0001  # 0.01% per 8h

# Whale detection: OI > this in USD
WHALE_OI_THRESHOLD = 100_000
