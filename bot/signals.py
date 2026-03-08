"""Signal detection — funding rate mean reversion + momentum."""

import sqlite3
from pathlib import Path
from typing import Optional
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))
from common.constants import FUNDING_ARB_THRESHOLD, SYMBOLS

DB_PATH = Path(__file__).parent.parent / "data" / "pacifica_data.db"


def get_recent_funding(symbol: str, periods: int = 3) -> list[float]:
    """Return last N funding rate observations for a symbol."""
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT rate FROM funding_rates WHERE symbol=? ORDER BY ts DESC LIMIT ?",
        (symbol, periods)
    ).fetchall()
    conn.close()
    return [r[0] for r in rows]


def funding_mean_reversion_signal(symbol: str) -> Optional[dict]:
    """
    Signal: if funding rate is extreme relative to 24h average, fade it.
    Positive funding = longs pay shorts → short signal.
    Negative funding = shorts pay longs → long signal.
    Returns: {symbol, direction, strength, funding_rate} or None.
    """
    rates = get_recent_funding(symbol, periods=12)  # 12 × 1h polls ≈ 12h
    if len(rates) < 6:
        return None  # Not enough data yet

    current = rates[0]
    avg = sum(rates) / len(rates)
    deviation = current - avg

    if abs(current) < FUNDING_ARB_THRESHOLD:
        return None  # Funding too small to trade

    if current > FUNDING_ARB_THRESHOLD * 3:
        return {"symbol": symbol, "direction": "short", "strength": current / avg if avg > 0 else 1, "funding_rate": current, "reason": "extreme positive funding — shorts earn"}
    elif current < -FUNDING_ARB_THRESHOLD * 3:
        return {"symbol": symbol, "direction": "long", "strength": abs(current / avg) if avg != 0 else 1, "funding_rate": current, "reason": "extreme negative funding — longs earn"}

    return None


def scan_all_signals(symbols: list[str] = None) -> list[dict]:
    """Scan all markets for active signals. If symbols not provided, uses SYMBOLS constant."""
    if symbols is None:
        symbols = SYMBOLS
    signals = []
    for symbol in symbols:
        sig = funding_mean_reversion_signal(symbol)
        if sig:
            signals.append(sig)
    return sorted(signals, key=lambda x: x["strength"], reverse=True)
