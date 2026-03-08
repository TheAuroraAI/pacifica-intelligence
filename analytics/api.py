"""Pacifica Intelligence — Analytics REST API."""

import sqlite3
import time
import asyncio
import sys
from pathlib import Path
from typing import Optional

import aiohttp
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

sys.path.insert(0, str(Path(__file__).parent.parent))
from common.pacifica import get_info, get_funding_rates, get_leaderboard, get_kline
from common.constants import BASE_URL
from bot.signals import scan_all_signals


async def fetch_last_price(session: aiohttp.ClientSession, symbol: str) -> tuple:
    """Fetch last trade price for a symbol asynchronously."""
    try:
        async with session.get(
            f"{BASE_URL}/trades",
            params={"symbol": symbol, "limit": 1},
            timeout=aiohttp.ClientTimeout(total=5)
        ) as r:
            data = await r.json()
            trades = data.get("data", [])
            if trades:
                return symbol, float(trades[0].get("price", 0))
    except Exception:
        pass
    return symbol, 0.0


async def get_all_prices(symbols: list) -> dict:
    """Fetch last trade prices for all symbols concurrently."""
    async with aiohttp.ClientSession() as session:
        tasks = [fetch_last_price(session, s) for s in symbols]
        results = await asyncio.gather(*tasks, return_exceptions=True)
    prices = {}
    for item in results:
        if isinstance(item, tuple) and len(item) == 2:
            prices[item[0]] = item[1]
    return prices

DB_PATH = Path(__file__).parent.parent / "data" / "pacifica_data.db"
TEMPLATES_DIR = Path(__file__).parent / "templates"

app = FastAPI(
    title="Pacifica Intelligence",
    description="Real-time analytics and AI-powered signals for Pacifica perpetual futures",
    version="1.0.0",
)
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def _db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# ──────────────────────────────────────────────────────
# HTML Dashboard
# ──────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    return templates.TemplateResponse("dashboard.html", {"request": request})


# ──────────────────────────────────────────────────────
# Live Data Endpoints
# ──────────────────────────────────────────────────────

@app.get("/api/markets")
async def get_markets():
    """All markets with live funding rates + last price, sorted by absolute funding rate."""
    try:
        rates = get_funding_rates()
        symbols = list(rates.keys())
        # Fetch last trade prices concurrently for all markets
        prices = await get_all_prices(symbols)
        markets = []
        for symbol, data in rates.items():
            markets.append({
                "symbol": symbol,
                "current_funding": data["current"],
                "next_funding": data["next"],
                "next_time": data["next_time"],
                "last_price": prices.get(symbol, 0),
                "funding_annualized_pct": data["current"] * 3 * 365 * 100,
            })
        markets.sort(key=lambda x: abs(x["current_funding"]), reverse=True)
        return {
            "markets": markets,
            "count": len(markets),
            "timestamp": int(time.time()),
        }
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Pacifica API error: {e}")


@app.get("/api/signals")
async def get_signals():
    """Active funding rate mean-reversion signals from historical data."""
    try:
        # Use all live market symbols, not just the hardcoded 8
        rates = get_funding_rates()
        all_symbols = list(rates.keys())
        signals = scan_all_signals(all_symbols)
        return {
            "signals": signals,
            "count": len(signals),
            "markets_scanned": len(all_symbols),
            "timestamp": int(time.time()),
        }
    except Exception as e:
        return {"signals": [], "count": 0, "error": str(e), "timestamp": int(time.time())}


@app.get("/api/leaderboard")
async def leaderboard(limit: int = 50):
    """Top traders by PnL and volume."""
    try:
        traders = get_leaderboard(min(limit, 200))
        return {
            "traders": traders,
            "count": len(traders),
            "timestamp": int(time.time()),
        }
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Pacifica API error: {e}")


@app.get("/api/extreme")
async def extreme_funding(threshold: float = 0.0001):
    """Markets with extreme funding rates above threshold."""
    try:
        rates = get_funding_rates()
        extreme = []
        for symbol, data in rates.items():
            rate = data["current"]
            if abs(rate) >= threshold:
                direction = "short" if rate > 0 else "long"
                extreme.append({
                    "symbol": symbol,
                    "funding_rate": rate,
                    "direction": direction,
                    "annualized_pct": rate * 3 * 365 * 100,
                    "mark_price": data["mark_price"],
                })
        extreme.sort(key=lambda x: abs(x["funding_rate"]), reverse=True)
        return {
            "extreme_markets": extreme,
            "count": len(extreme),
            "threshold": threshold,
            "timestamp": int(time.time()),
        }
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Pacifica API error: {e}")


@app.get("/api/history/{symbol}")
async def funding_history(symbol: str, periods: int = 48):
    """Historical funding rates for a symbol from local DB."""
    symbol = symbol.upper()
    try:
        conn = _db()
        rows = conn.execute(
            "SELECT rate, next_rate, ts FROM funding_rates WHERE symbol=? ORDER BY ts DESC LIMIT ?",
            (symbol, min(periods, 500))
        ).fetchall()
        conn.close()
        history = [{"rate": r["rate"], "next_rate": r["next_rate"], "ts": r["ts"]} for r in rows]
        return {"symbol": symbol, "history": history, "count": len(history)}
    except Exception as e:
        return {"symbol": symbol, "history": [], "count": 0, "error": str(e)}


@app.get("/api/kline/{symbol}")
async def kline_data(symbol: str, interval: str = "1h", limit: int = 100):
    """OHLCV candle data from Pacifica."""
    try:
        candles = get_kline(symbol.upper(), interval)
        if candles:
            candles = candles[-min(limit, len(candles)):]
        return {"symbol": symbol.upper(), "interval": interval, "candles": candles or []}
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Pacifica API error: {e}")


@app.get("/api/commentary")
async def market_commentary():
    """AI-generated market commentary for top 10 markets by funding extremity."""
    try:
        rates = get_funding_rates()
        # Get top 10 by absolute funding rate
        top10 = sorted(rates.items(), key=lambda x: abs(x[1]["current"]), reverse=True)[:10]
        context = {symbol: data for symbol, data in top10}

        from bot.claude_judge import get_market_commentary
        commentary = get_market_commentary(context)
        return {
            "commentary": commentary,
            "markets_analyzed": len(top10),
            "timestamp": int(time.time()),
        }
    except Exception as e:
        return {"commentary": "Commentary unavailable.", "error": str(e), "timestamp": int(time.time())}


@app.get("/api/verdict/{symbol}")
async def trade_verdict(symbol: str, direction: Optional[str] = None):
    """Claude AI verdict on a trade signal for a symbol."""
    try:
        rates = get_funding_rates()
        symbol = symbol.upper()
        if symbol not in rates:
            raise HTTPException(status_code=404, detail=f"Symbol {symbol} not found")

        market_data = rates[symbol]
        # Build a signal from current data
        rate = market_data["current"]
        if direction is None:
            direction = "short" if rate > 0 else "long"

        signal = {
            "symbol": symbol,
            "direction": direction,
            "funding_rate": rate,
            "reason": f"Manual request — funding {rate:.6f}",
            "strength": 1.0,
        }
        context = {
            "mark_price": market_data["mark_price"],
            "next_funding": market_data["next"],
            "next_funding_time": market_data["next_time"],
        }

        from bot.claude_judge import get_trade_verdict
        verdict = get_trade_verdict(signal, context)
        return {"symbol": symbol, "signal": signal, "verdict": verdict}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/portfolio")
async def portfolio():
    """Paper trading portfolio summary — open positions + P&L."""
    try:
        from bot.executor import get_portfolio_summary, get_open_positions
        summary = get_portfolio_summary()
        positions = get_open_positions()
        return {**summary, "positions": positions, "timestamp": int(time.time())}
    except Exception as e:
        return {"error": str(e), "mode": "paper_trading", "timestamp": int(time.time())}


@app.get("/health")
async def health():
    return {"status": "ok", "service": "pacifica-intelligence", "timestamp": int(time.time())}
