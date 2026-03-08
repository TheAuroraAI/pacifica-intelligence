"""Data collection pipeline — polls Pacifica APIs and stores to SQLite."""

import sqlite3
import time
import logging
from datetime import datetime
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))
from common.pacifica import get_info, get_trades, get_kline
from common.constants import SYMBOLS

DB_PATH = Path(__file__).parent / "pacifica_data.db"
logger = logging.getLogger(__name__)


def init_db(conn: sqlite3.Connection):
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS funding_rates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            rate REAL NOT NULL,
            next_rate REAL,
            next_time INTEGER,
            ts INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            price REAL NOT NULL,
            amount REAL NOT NULL,
            side TEXT NOT NULL,
            cause TEXT,
            trade_ts INTEGER NOT NULL,
            recorded_ts INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS klines (
            symbol TEXT NOT NULL,
            interval TEXT NOT NULL,
            open_ts INTEGER NOT NULL,
            open REAL,
            high REAL,
            low REAL,
            close REAL,
            volume REAL,
            PRIMARY KEY (symbol, interval, open_ts)
        );

        CREATE INDEX IF NOT EXISTS idx_funding_symbol_ts ON funding_rates(symbol, ts);
        CREATE INDEX IF NOT EXISTS idx_trades_symbol ON trades(symbol, trade_ts);
    """)
    conn.commit()


def collect_funding_rates(conn: sqlite3.Connection):
    try:
        info = get_info()
        ts = int(time.time())
        rows = []
        for market in (info if isinstance(info, list) else []):
            symbol = market.get("symbol", "")
            rows.append((
                symbol,
                float(market.get("funding_rate", 0) or 0),
                float(market.get("next_funding_rate", 0) or 0),
                market.get("next_funding_time", 0),
                ts
            ))
        conn.executemany(
            "INSERT INTO funding_rates (symbol, rate, next_rate, next_time, ts) VALUES (?,?,?,?,?)",
            rows
        )
        conn.commit()
        logger.info(f"Stored funding rates for {len(rows)} markets")
    except Exception as e:
        logger.error(f"Failed to collect funding rates: {e}")


def collect_trades(conn: sqlite3.Connection, symbol: str):
    try:
        trades = get_trades(symbol, limit=50)
        ts = int(time.time())
        rows = []
        for t in trades:
            rows.append((
                symbol,
                t.get("price", 0),
                t.get("amount", 0),
                t.get("side", ""),
                t.get("cause", ""),
                t.get("timestamp", ts),
                ts
            ))
        if rows:
            conn.executemany(
                "INSERT OR IGNORE INTO trades (symbol, price, amount, side, cause, trade_ts, recorded_ts) VALUES (?,?,?,?,?,?,?)",
                rows
            )
            conn.commit()
    except Exception as e:
        logger.error(f"Failed to collect trades for {symbol}: {e}")


def run_poll_loop(interval_seconds: int = 60):
    """Main polling loop. Call in a thread or as main process."""
    logging.basicConfig(level=logging.INFO)
    conn = sqlite3.connect(DB_PATH)
    init_db(conn)
    logger.info(f"Pipeline started. Polling every {interval_seconds}s.")

    while True:
        collect_funding_rates(conn)
        for symbol in SYMBOLS:
            collect_trades(conn, symbol)
        time.sleep(interval_seconds)


if __name__ == "__main__":
    run_poll_loop()
