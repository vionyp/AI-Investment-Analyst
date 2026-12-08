"""
recommendation.py
------------------
Combines technical indicators, the LSTM forecast, the trend classification,
and the risk score into a single Buy / Hold / Sell recommendation with a
transparent, rule-based explanation of how the score was derived.

DISCLAIMER: This recommendation is generated from a heuristic scoring
model over historical data and indicators. It is NOT financial advice and
does NOT guarantee future performance. Always do additional research and/or
consult a licensed financial advisor before making investment decisions.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from utils.risk import RiskMetrics
from utils.trend_classifier import TrendResult


@dataclass
class Recommendation:
    """Final recommendation output shown to the user."""

    action: str  # "BUY", "HOLD", or "SELL"
    score: float  # -100 (strong sell) to +100 (strong buy)
    reasons: list[str] = field(default_factory=list)


def _score_from_rsi(rsi_value: float) -> tuple[float, str]:
    """RSI-based signal contribution: oversold favors buy, overbought favors sell."""
    if rsi_value >= 70:
        return -15.0, f"RSI is {rsi_value:.1f}, indicating overbought conditions."
    if rsi_value <= 30:
        return 15.0, f"RSI is {rsi_value:.1f}, indicating oversold conditions."
    return 0.0, f"RSI is {rsi_value:.1f}, within a neutral range."


def _score_from_macd(macd_hist_last: float) -> tuple[float, str]:
    """MACD histogram sign as a momentum signal."""
    if macd_hist_last > 0:
        return 10.0, "MACD histogram is positive, suggesting bullish momentum."
    if macd_hist_last < 0:
        return -10.0, "MACD histogram is negative, suggesting bearish momentum."
    return 0.0, "MACD histogram is near zero, suggesting no clear momentum."


def _score_from_forecast(
    current_price: float, forecast_last: float, beats_baseline: bool = True
) -> tuple[float, str]:
    """
    Expected forecasted return over the horizon, scaled and capped.

    If the LSTM did not beat the naive "tomorrow = today" baseline on its
    held-out test set, it has shown no forecasting skill, so its signal is
    reported but given zero weight.
    """
    expected_return_pct = (forecast_last - current_price) / current_price * 100
    direction = "upside" if expected_return_pct >= 0 else "downside"
    if not beats_baseline:
        return 0.0, (
            f"LSTM forecast implies {abs(expected_return_pct):.2f}% {direction}, but it did not beat a "
            "naive 'tomorrow = today' baseline on held-out data, so it is given no weight."
        )
    contribution = max(min(expected_return_pct * 4, 25), -25)
    return contribution, f"LSTM forecast implies {abs(expected_return_pct):.2f}% {direction} over the forecast horizon."


def _score_from_trend(trend: TrendResult) -> tuple[float, str]:
    """Trend classifier contribution, weighted by model confidence."""
    weight = 25.0 * trend.confidence
    if trend.predicted_trend == "Bullish":
        return weight, f"Trend classifier predicts a Bullish regime (confidence {trend.confidence:.0%})."
    if trend.predicted_trend == "Bearish":
        return -weight, f"Trend classifier predicts a Bearish regime (confidence {trend.confidence:.0%})."
    return 0.0, f"Trend classifier predicts a Sideways regime (confidence {trend.confidence:.0%})."


def _risk_dampening(risk: RiskMetrics) -> tuple[float, str]:
    """
    High risk dampens conviction in either direction (pulls toward HOLD).

    Returns a multiplier in [0.5, 1.0] applied to the combined signal score,
    so a risky stock needs stronger evidence for BUY *and* for SELL. A
    subtracted penalty would instead push every risky stock toward SELL.
    """
    factor = 1 - (min(max(risk.risk_score, 0), 100) / 100) * 0.5
    effect = "tempers" if factor < 0.8 else "has a mild effect on"
    return factor, (
        f"Risk score is {risk.risk_score:.0f}/100, which {effect} conviction "
        f"(signal strength scaled to {factor:.0%})."
    )


def generate_recommendation(
    current_price: float,
    rsi_last: float,
    macd_hist_last: float,
    forecast_last_value: float,
    trend: TrendResult,
    risk: RiskMetrics,
    forecast_beats_baseline: bool = True,
) -> Recommendation:
    """
    Combine all signals into a final action recommendation.

    Args:
        current_price: Most recent closing price.
        rsi_last: Most recent RSI value.
        macd_hist_last: Most recent MACD histogram value.
        forecast_last_value: LSTM-forecasted price at the end of the horizon.
        trend: Output of the TrendClassifier.
        risk: Output of the risk analysis module.
        forecast_beats_baseline: Whether the LSTM beat the naive baseline
            out-of-sample; if not, its forecast gets zero weight.

    Returns:
        A Recommendation with action, aggregate score, and human-readable reasons.
    """
    reasons: list[str] = []
    total_score = 0.0

    for scorer, args in [
        (_score_from_rsi, (rsi_last,)),
        (_score_from_macd, (macd_hist_last,)),
        (_score_from_forecast, (current_price, forecast_last_value, forecast_beats_baseline)),
        (_score_from_trend, (trend,)),
    ]:
        contribution, reason = scorer(*args)
        total_score += contribution
        reasons.append(reason)

    factor, risk_reason = _risk_dampening(risk)
    total_score *= factor
    reasons.append(risk_reason)

    total_score = round(max(min(total_score, 100), -100), 1)

    if total_score >= 20:
        action = "BUY"
    elif total_score <= -20:
        action = "SELL"
    else:
        action = "HOLD"

    return Recommendation(action=action, score=total_score, reasons=reasons)
