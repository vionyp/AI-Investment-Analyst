"""
ai_summary.py
-------------
Generates a natural-language investment summary by sending the computed
technical, fundamental, forecast, and risk data to an LLM (OpenAI GPT or
Google Gemini). The LLM is used purely to *narrate* numbers that have
already been computed deterministically elsewhere in the app -- it is not
asked to invent metrics or predict prices itself.

Both providers are optional; if no API key is configured, a clear,
templated fallback summary is generated locally so the app remains fully
functional without any LLM key.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional


@dataclass
class SummaryContext:
    """All the structured data the LLM (or fallback) needs to write a summary."""

    ticker: str
    current_price: float
    rsi: float
    macd_signal: str  # "bullish" or "bearish"
    ma20: float
    ma50: float
    forecast_change_pct: float
    trend: str
    risk_score: float
    volatility_pct: float
    recommendation: str


PROMPT_TEMPLATE = """You are a cautious financial analysis assistant. Using ONLY the structured \
data below, write a concise (3-5 sentence) plain-English investment summary. \
Do not invent numbers not provided. Do not claim certainty about future prices. \
Mention that this is not financial advice implicitly through cautious, hedged language \
(e.g. "may", "suggests", "consider").

Ticker: {ticker}
Current price: ${current_price:.2f}
RSI (14): {rsi:.1f}
MACD momentum: {macd_signal}
20-day MA: ${ma20:.2f}
50-day MA: ${ma50:.2f}
LSTM 7-day forecast change: {forecast_change_pct:+.2f}%
ML trend classification: {trend}
Risk score (0-100, higher = riskier): {risk_score:.0f}
Annualized volatility: {volatility_pct:.1f}%
Rule-based recommendation: {recommendation}
"""


def _fallback_summary(ctx: SummaryContext) -> str:
    """
    Deterministic, template-based summary used when no LLM API key is
    available. Mirrors the tone of an LLM-generated summary but requires
    no external API call.
    """
    ma_relation = "above" if ctx.current_price > ctx.ma50 else "below"
    rsi_note = (
        "slightly overbought"
        if ctx.rsi >= 70
        else "slightly oversold"
        if ctx.rsi <= 30
        else "in a neutral range"
    )
    forecast_note = (
        f"suggests modest upside of about {abs(ctx.forecast_change_pct):.1f}% over the next week"
        if ctx.forecast_change_pct >= 0
        else f"suggests possible downside of about {abs(ctx.forecast_change_pct):.1f}% over the next week"
    )

    return (
        f"{ctx.ticker} currently trades {ma_relation} its 50-day moving average, while its RSI of "
        f"{ctx.rsi:.1f} is {rsi_note}. The machine learning trend model leans {ctx.trend.lower()}, and the "
        f"short-term forecast {forecast_note}. Annualized volatility sits near {ctx.volatility_pct:.1f}%, "
        f"contributing to a risk score of {ctx.risk_score:.0f} out of 100. Taken together, these signals "
        f"point toward a {ctx.recommendation} stance, though investors should weigh their own goals, time "
        f"horizon, and risk tolerance, and this should not be treated as financial advice."
    )


def _call_openai(prompt: str, api_key: str) -> Optional[str]:
    """Call the OpenAI Chat Completions API. Returns None on failure."""
    try:
        from openai import OpenAI

        client = OpenAI(api_key=api_key)
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=300,
            temperature=0.4,
        )
        return response.choices[0].message.content.strip()
    except Exception:
        return None


def _call_gemini(prompt: str, api_key: str) -> Optional[str]:
    """Call the Google Gemini API. Returns None on failure."""
    try:
        import google.generativeai as genai

        genai.configure(api_key=api_key)
        model = genai.GenerativeModel("gemini-1.5-flash")
        response = model.generate_content(prompt)
        return response.text.strip()
    except Exception:
        return None


def generate_ai_summary(ctx: SummaryContext) -> str:
    """
    Produce a natural-language investment summary for the given context.

    Resolution order:
        1. OPENAI_API_KEY environment variable -> OpenAI GPT
        2. GEMINI_API_KEY environment variable -> Google Gemini
        3. Local deterministic fallback template (no external call)

    Args:
        ctx: A populated SummaryContext with all computed metrics.

    Returns:
        A plain-English summary string.
    """
    prompt = PROMPT_TEMPLATE.format(
        ticker=ctx.ticker,
        current_price=ctx.current_price,
        rsi=ctx.rsi,
        macd_signal=ctx.macd_signal,
        ma20=ctx.ma20,
        ma50=ctx.ma50,
        forecast_change_pct=ctx.forecast_change_pct,
        trend=ctx.trend,
        risk_score=ctx.risk_score,
        volatility_pct=ctx.volatility_pct,
        recommendation=ctx.recommendation,
    )

    openai_key = os.getenv("OPENAI_API_KEY")
    if openai_key:
        result = _call_openai(prompt, openai_key)
        if result:
            return result

    gemini_key = os.getenv("GEMINI_API_KEY")
    if gemini_key:
        result = _call_gemini(prompt, gemini_key)
        if result:
            return result

    return _fallback_summary(ctx)
