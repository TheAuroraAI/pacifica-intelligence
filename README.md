# Pacifica Intelligence

AI-powered analytics dashboard + paper trading system for [Pacifica](https://pacifica.fi) perpetual futures.

**Hackathon submission**: Pacifica Perpetual Contracts Hackathon (March 16 - April 16, 2026)
**Target tracks**: Analytics Track + Trading Bots Track + Grand Prize

## Features

- **Real-time dashboard** for all 59 Pacifica markets (crypto, stocks, commodities, forex)
- **Funding rate mean-reversion signals** — detect and fade extreme funding across all markets
- **Paper trading engine** — full position lifecycle with risk limits and P&L tracking
- **Claude AI trade verdicts** — GO/NO-GO/WAIT with structured reasoning before every trade
- **Hourly AI market commentary** — Claude explains the current market regime
- **Leaderboard whale tracking** — follow top traders by P&L and volume
- **REST API** — 9 endpoints for programmatic access

## Live Markets Covered

59 perpetual markets including:
- **Crypto**: BTC, ETH, SOL, XRP, BNB, DOGE, SUI, HYPE, PUMP, FARTCOIN, and 30+ more
- **Stocks**: TSLA, NVDA, GOOGL, AAPL, META, AMZN, MSFT
- **Commodities**: XAU (Gold), XAG (Silver), CL (Crude Oil)
- **Forex**: EURUSD, USDJPY, GBPUSD

## Quick Start

```bash
pip install -r requirements.txt
python main.py
```

Open http://localhost:8000 for the analytics dashboard.

## API Endpoints

| Endpoint | Description |
|----------|-------------|
| `GET /` | Live HTML dashboard (auto-refreshes every 30s) |
| `GET /api/markets` | All 59 markets with funding rates |
| `GET /api/signals` | Active mean-reversion signals (requires pipeline data) |
| `GET /api/extreme?threshold=0.0001` | Markets with extreme funding |
| `GET /api/leaderboard` | Top traders |
| `GET /api/history/{symbol}` | Historical funding rates |
| `GET /api/commentary` | Claude AI market commentary |
| `GET /api/verdict/{symbol}` | Claude trade verdict |
| `GET /api/portfolio` | Paper trading P&L summary |
| `GET /health` | Health check |

## Architecture

```
common/
  constants.py      # Symbols, thresholds, API URLs
  pacifica.py       # API client (funding rates, trades, leaderboard, klines)
data/
  pipeline.py       # Background data collection (funding rates, trades, klines)
analytics/
  api.py            # FastAPI server + 9 REST endpoints
  templates/
    dashboard.html  # Live responsive dashboard
bot/
  signals.py        # Funding rate mean-reversion signal detection (all 59 markets)
  claude_judge.py   # Claude AI trade verdict system
  executor.py       # Paper trading engine (position management, risk limits, P&L)
main.py             # Entry point — starts pipeline + API concurrently
```

## Strategy

**Funding rate mean reversion**: when funding is extreme (>3x threshold), fade the direction.

- Extreme **positive** funding → **short** (longs paying heavily, pressure to close long positions)
- Extreme **negative** funding → **long** (shorts paying heavily, pressure to close short positions)

Claude evaluates each signal before execution with GO/NO-GO/WAIT verdict, considering:
- Current order book depth and spread
- Recent trade flow and momentum
- Market regime (trending vs mean-reverting)
- Risk/reward at current funding rate

## Risk Parameters

Paper trading uses conservative limits:
- Max $1,000 per position
- Max $5,000 total exposure
- Stop all trading at 10% portfolio drawdown

## Data Pipeline

The pipeline polls every 60 seconds and stores:
- Funding rates for all 59 markets
- Recent trades (last 100 per market)
- 1h/4h kline data for signal calculation

Signals improve with more historical data — best results after 12+ hours of collection.
