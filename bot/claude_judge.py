"""Claude-powered trade verdict system."""

import anthropic
import json
from typing import Optional


def get_trade_verdict(signal: dict, market_context: dict) -> dict:
    """
    Use Claude to evaluate a trading signal and provide:
    - GO / NO-GO / WAIT decision
    - Reasoning
    - Risk level (1-5)
    - Suggested position size (% of capital)
    """
    client = anthropic.Anthropic()

    prompt = f"""You are a quantitative trading analyst evaluating a perpetual futures trade signal.

**Signal:**
- Market: {signal.get('symbol')} perpetual futures
- Direction: {signal.get('direction')}
- Funding rate: {signal.get('funding_rate', 0):.6f} per 8h
- Signal reason: {signal.get('reason', 'N/A')}
- Signal strength: {signal.get('strength', 1):.2f}x

**Market context:**
{json.dumps(market_context, indent=2)}

**Your task:**
Evaluate this funding rate mean-reversion trade. Consider:
1. Is the funding rate deviation significant enough?
2. Does price action support the direction?
3. What are the key risks?
4. What's the appropriate position size given uncertainty?

Respond in JSON:
{{
  "decision": "GO" | "NO-GO" | "WAIT",
  "confidence": 0-100,
  "risk_level": 1-5,
  "position_size_pct": 0-5,
  "reasoning": "2-3 sentence explanation",
  "key_risks": ["risk1", "risk2"],
  "stop_loss_pct": 0.5-3.0
}}"""

    message = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=512,
        messages=[{"role": "user", "content": prompt}]
    )

    try:
        text = message.content[0].text
        # Extract JSON from response
        start = text.find("{")
        end = text.rfind("}") + 1
        return json.loads(text[start:end])
    except Exception:
        return {
            "decision": "NO-GO",
            "confidence": 0,
            "risk_level": 5,
            "position_size_pct": 0,
            "reasoning": "Failed to parse Claude response.",
            "key_risks": ["parsing_error"],
            "stop_loss_pct": 1.0
        }


def get_market_commentary(markets_data: dict) -> str:
    """Generate hourly AI market summary."""
    client = anthropic.Anthropic()

    prompt = f"""You are a crypto derivatives market analyst. Write a concise 3-4 sentence market commentary for Pacifica perpetual futures.

Market data:
{json.dumps(markets_data, indent=2)}

Focus on: which markets have extreme funding rates, notable price action, and 1-2 trading opportunities. Be specific with numbers. No fluff."""

    message = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=256,
        messages=[{"role": "user", "content": prompt}]
    )
    return message.content[0].text
