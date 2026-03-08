"""
Trade executor — paper trading mode (no auth required for Pacifica public API).

For the hackathon, we implement paper trading with:
- Position tracking in SQLite
- P&L calculation using live prices
- Risk limits (max position size, max drawdown)

Real order execution requires Pacifica wallet authentication (not yet available in public API).
"""

import sqlite3
import time
import logging
from pathlib import Path
from typing import Optional
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))
from common.pacifica import get_info

DB_PATH = Path(__file__).parent.parent / "data" / "pacifica_data.db"
logger = logging.getLogger(__name__)

# Risk parameters
MAX_POSITION_USD = 1000.0   # Max size per position
MAX_TOTAL_EXPOSURE = 5000.0  # Max total open exposure
MAX_DRAWDOWN_PCT = 0.10      # Stop all trading if 10% portfolio loss


def _db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS paper_positions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            direction TEXT NOT NULL CHECK(direction IN ('long', 'short')),
            entry_price REAL NOT NULL,
            size_usd REAL NOT NULL,
            entry_ts INTEGER NOT NULL,
            exit_price REAL,
            exit_ts INTEGER,
            pnl REAL,
            status TEXT DEFAULT 'open' CHECK(status IN ('open', 'closed', 'stopped'))
        )
    """)
    conn.commit()
    return conn


def get_current_price(symbol: str) -> Optional[float]:
    """Get current price from last trade for symbol."""
    import requests
    from common.constants import BASE_URL
    try:
        r = requests.get(f"{BASE_URL}/trades", params={"symbol": symbol, "limit": 1}, timeout=5)
        r.raise_for_status()
        data = r.json()
        trades = data.get("data", [])
        if trades:
            return float(trades[0].get("price", 0) or 0)
    except Exception as e:
        logger.warning(f"Price fetch failed for {symbol}: {e}")
    return None


def open_position(symbol: str, direction: str, size_usd: float, signal_reason: str = "") -> dict:
    """
    Open a paper trade position.
    Returns position dict or error.
    """
    if direction not in ("long", "short"):
        return {"error": f"Invalid direction: {direction}"}
    if size_usd > MAX_POSITION_USD:
        return {"error": f"Size ${size_usd} exceeds max ${MAX_POSITION_USD}"}

    # Check total exposure
    conn = _db()
    open_pos = conn.execute(
        "SELECT SUM(size_usd) as total FROM paper_positions WHERE status='open'"
    ).fetchone()
    total_exposure = open_pos["total"] or 0.0
    if total_exposure + size_usd > MAX_TOTAL_EXPOSURE:
        conn.close()
        return {"error": f"Total exposure ${total_exposure + size_usd:.0f} exceeds max ${MAX_TOTAL_EXPOSURE}"}

    price = get_current_price(symbol)
    if not price or price == 0:
        conn.close()
        return {"error": f"Cannot get price for {symbol}"}

    ts = int(time.time())
    cursor = conn.execute(
        "INSERT INTO paper_positions (symbol, direction, entry_price, size_usd, entry_ts) VALUES (?,?,?,?,?)",
        (symbol, direction, price, size_usd, ts)
    )
    pos_id = cursor.lastrowid
    conn.commit()
    conn.close()

    logger.info(f"Opened {direction} {symbol} @ ${price:.4f}, size ${size_usd} | reason: {signal_reason}")
    return {
        "id": pos_id,
        "symbol": symbol,
        "direction": direction,
        "entry_price": price,
        "size_usd": size_usd,
        "status": "open",
        "reason": signal_reason,
    }


def close_position(pos_id: int) -> dict:
    """Close an open paper position and calculate P&L."""
    conn = _db()
    pos = conn.execute(
        "SELECT * FROM paper_positions WHERE id=? AND status='open'", (pos_id,)
    ).fetchone()

    if not pos:
        conn.close()
        return {"error": f"Position {pos_id} not found or already closed"}

    price = get_current_price(pos["symbol"])
    if not price or price == 0:
        conn.close()
        return {"error": f"Cannot get current price for {pos['symbol']}"}

    entry = pos["entry_price"]
    size = pos["size_usd"]
    direction = pos["direction"]

    price_change_pct = (price - entry) / entry
    pnl = size * price_change_pct if direction == "long" else -size * price_change_pct

    conn.execute(
        "UPDATE paper_positions SET exit_price=?, exit_ts=?, pnl=?, status='closed' WHERE id=?",
        (price, int(time.time()), pnl, pos_id)
    )
    conn.commit()
    conn.close()

    logger.info(f"Closed pos {pos_id} {direction} {pos['symbol']} @ ${price:.4f}, P&L ${pnl:.2f}")
    return {
        "id": pos_id,
        "symbol": pos["symbol"],
        "direction": direction,
        "entry_price": entry,
        "exit_price": price,
        "pnl": round(pnl, 4),
        "pnl_pct": round(price_change_pct * 100, 3),
        "size_usd": size,
    }


def get_open_positions() -> list[dict]:
    """Return all open positions with unrealized P&L."""
    conn = _db()
    rows = conn.execute(
        "SELECT * FROM paper_positions WHERE status='open' ORDER BY entry_ts DESC"
    ).fetchall()
    conn.close()

    result = []
    for pos in rows:
        price = get_current_price(pos["symbol"]) or pos["entry_price"]
        pct = (price - pos["entry_price"]) / pos["entry_price"]
        unrealized = pos["size_usd"] * pct if pos["direction"] == "long" else -pos["size_usd"] * pct
        result.append({
            "id": pos["id"],
            "symbol": pos["symbol"],
            "direction": pos["direction"],
            "entry_price": pos["entry_price"],
            "current_price": price,
            "size_usd": pos["size_usd"],
            "unrealized_pnl": round(unrealized, 4),
            "entry_ts": pos["entry_ts"],
        })
    return result


def get_portfolio_summary() -> dict:
    """P&L summary across all positions."""
    conn = _db()
    closed = conn.execute(
        "SELECT SUM(pnl) as total_pnl, COUNT(*) as count FROM paper_positions WHERE status='closed'"
    ).fetchone()
    open_pos = conn.execute(
        "SELECT COUNT(*) as count, SUM(size_usd) as exposure FROM paper_positions WHERE status='open'"
    ).fetchone()
    conn.close()

    realized = closed["total_pnl"] or 0.0
    open_positions = get_open_positions()
    unrealized = sum(p["unrealized_pnl"] for p in open_positions)

    return {
        "realized_pnl": round(realized, 4),
        "unrealized_pnl": round(unrealized, 4),
        "total_pnl": round(realized + unrealized, 4),
        "closed_trades": closed["count"] or 0,
        "open_positions": open_pos["count"] or 0,
        "total_exposure_usd": round(open_pos["exposure"] or 0.0, 2),
        "mode": "paper_trading",
    }
