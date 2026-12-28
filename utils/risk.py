"""
risk.py
-------
Computes risk and return statistics for a price series:
    - Annualized volatility
    - Maximum drawdown
    - Sharpe ratio
    - Annualized return
    - A composite 0-100 risk score

These are standard, well-documented formulas from quantitative finance;
none of this constitutes financial advice, and results should be read as
descriptive statistics rather than predictions.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

TRADING_DAYS_PER_YEAR = 252


@dataclass
class RiskMetrics:
    """Container for a bundle of computed risk/return statistics."""

    annual_return_pct: float
    annual_volatility_pct: float
    sharpe_ratio: float
    max_drawdown_pct: float
    risk_score: float  # 0 (low risk) - 100 (high risk)


def compute_daily_returns(close: pd.Series) -> pd.Series:
    """Simple daily percentage returns."""
    return close.pct_change().dropna()


def compute_annualized_return(close: pd.Series, periods_per_year: int = TRADING_DAYS_PER_YEAR) -> float:
    """
    Annualized return based on the total compounded return over the
    observed period, scaled to a 1-year horizon.
    """
    total_return = close.iloc[-1] / close.iloc[0] - 1
    n_days = len(close)
    years = max(n_days / periods_per_year, 1e-6)
    annualized = (1 + total_return) ** (1 / years) - 1
    return float(annualized * 100)


def compute_annualized_volatility(returns: pd.Series, periods_per_year: int = TRADING_DAYS_PER_YEAR) -> float:
    """Annualized volatility = daily std dev * sqrt(trading days per year)."""
    return float(returns.std() * np.sqrt(periods_per_year) * 100)


def compute_sharpe_ratio(
    returns: pd.Series, risk_free_rate: float = 0.02, periods_per_year: int = TRADING_DAYS_PER_YEAR
) -> float:
    """
    Sharpe ratio: excess return per unit of volatility.

    Args:
        returns: Daily simple returns.
        risk_free_rate: Annual risk-free rate assumption (default 2%).
    """
    excess_daily_rf = risk_free_rate / periods_per_year
    excess_returns = returns - excess_daily_rf
    std = excess_returns.std()
    if std == 0 or np.isnan(std):
        return 0.0
    sharpe = (excess_returns.mean() / std) * np.sqrt(periods_per_year)
    return float(sharpe)


def compute_max_drawdown(close: pd.Series) -> float:
    """
    Maximum drawdown: the largest peak-to-trough percentage decline
    observed over the series.
    """
    cumulative_max = close.cummax()
    drawdown = (close - cumulative_max) / cumulative_max
    return float(drawdown.min() * 100)


def compute_risk_score(volatility_pct: float, max_drawdown_pct: float, sharpe: float) -> float:
    """
    Combine volatility, drawdown, and Sharpe ratio into a single 0-100
    risk score (higher = riskier). This is a heuristic blend, not a
    statistically validated risk model:

        - Volatility contributes up to 50 points (normalized against 80% vol as "very high").
        - Drawdown severity contributes up to 35 points (normalized against -70% as "very severe").
        - A poor/negative Sharpe ratio adds up to 15 points.
    """
    vol_component = min(volatility_pct / 80, 1.0) * 50
    drawdown_component = min(abs(max_drawdown_pct) / 70, 1.0) * 35
    sharpe_penalty = max(0.0, (1 - sharpe)) if sharpe < 1 else 0.0
    sharpe_component = min(sharpe_penalty / 2, 1.0) * 15

    score = vol_component + drawdown_component + sharpe_component
    return float(round(min(max(score, 0), 100), 1))


def analyze_risk(close: pd.Series, periods_per_year: int = TRADING_DAYS_PER_YEAR) -> RiskMetrics:
    """
    Run the full risk analysis pipeline on a close-price series.

    `periods_per_year` is 252 for stocks and 365 for crypto, which trades every day.

    Returns:
        A populated RiskMetrics dataclass.
    """
    returns = compute_daily_returns(close)

    annual_return = compute_annualized_return(close, periods_per_year)
    volatility = compute_annualized_volatility(returns, periods_per_year)
    sharpe = compute_sharpe_ratio(returns, periods_per_year=periods_per_year)
    max_dd = compute_max_drawdown(close)
    risk_score = compute_risk_score(volatility, max_dd, sharpe)

    return RiskMetrics(
        annual_return_pct=round(annual_return, 2),
        annual_volatility_pct=round(volatility, 2),
        sharpe_ratio=round(sharpe, 2),
        max_drawdown_pct=round(max_dd, 2),
        risk_score=risk_score,
    )
