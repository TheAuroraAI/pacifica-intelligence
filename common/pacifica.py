"""Pacifica API client — public endpoints (no auth required)."""

import requests
from typing import Optional
from .constants import BASE_URL


def _get(path: str, params: dict = None):
    r = requests.get(f"{BASE_URL}{path}", params=params, timeout=10)
    r.raise_for_status()
    resp = r.json()
    # All endpoints wrap response in {success, data, error, code}
    if isinstance(resp, dict) and "data" in resp:
        return resp["data"]
    return resp


def get_info() -> dict:
    """All markets: funding rates, tick sizes, max leverage."""
    return _get("/info")


def get_trades(symbol: str, limit: int = 100) -> list:
    """Recent trades for a symbol."""
    return _get("/trades", {"symbol": symbol, "limit": limit})


def get_book(symbol: str) -> dict:
    """Order book (bids + asks) for a symbol."""
    return _get("/book", {"symbol": symbol})


def get_kline(symbol: str, interval: str = "1h", start_time: Optional[int] = None, end_time: Optional[int] = None) -> list:
    """OHLCV candles. Times in milliseconds. start/end_time are required by the API."""
    import time as _time
    et = end_time or int(_time.time() * 1000)
    # Default look-back: 100 candles of the given interval
    interval_ms = {"1m": 60_000, "5m": 300_000, "15m": 900_000, "1h": 3_600_000, "4h": 14_400_000, "1d": 86_400_000}
    st = start_time or (et - 100 * interval_ms.get(interval, 3_600_000))
    params = {"symbol": symbol, "interval": interval, "start_time": st, "end_time": et}
    return _get("/kline", params)


def get_leaderboard(limit: int = 100) -> list:
    """Top traders by PnL, volume, equity."""
    return _get("/leaderboard", {"limit": limit})


def get_funding_rates() -> dict:
    """Extract current and next funding rates from /info response."""
    markets = get_info()
    if not isinstance(markets, list):
        return {}
    rates = {}
    for market in markets:
        symbol = market.get("symbol", "")
        rates[symbol] = {
            "current": float(market.get("funding_rate", 0) or 0),
            "next": float(market.get("next_funding_rate", 0) or 0),
            "next_time": market.get("next_funding_time", 0),
            "mark_price": float(market.get("mark_price", 0) or 0),
        }
    return rates
