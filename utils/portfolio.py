"""
portfolio.py
------------
Simple portfolio simulation utilities:
    - Given an investment amount, purchase date, and ticker, compute the
      current value, profit/loss, and return percentage.
    - Support "what-if" comparisons across multiple stocks and/or
      alternate investment amounts / holding periods.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

import pandas as pd


@dataclass
class PortfolioResult:
    """Outcome of simulating a single historical investment."""

    ticker: str
    purchase_date: date
    investment_amount: float
    shares_purchased: float
    purchase_price: float
    current_price: float
    current_value: float
    profit_loss: float
    return_pct: float


def _nearest_trading_price(history: pd.DataFrame, target_date: date) -> tuple[pd.Timestamp, float]:
    """
    Find the closing price on or nearest-after the requested purchase date
    (markets are closed on weekends/holidays, so we snap forward).

    Returns:
        (actual_date_used, close_price)

    Raises:
        ValueError: if the target date is entirely outside the available history.
    """
    target_ts = pd.Timestamp(target_date)
    valid_dates = history.index[history.index >= target_ts]

    if len(valid_dates) == 0:
        raise ValueError(
            f"Purchase date {target_date} is after the available historical data range."
        )

    actual_date = valid_dates[0]
    return actual_date, float(history.loc[actual_date, "Close"])


def simulate_investment(
    history: pd.DataFrame,
    ticker: str,
    investment_amount: float,
    purchase_date: date,
) -> PortfolioResult:
    """
    Simulate a lump-sum investment made on `purchase_date`.

    Args:
        history: OHLCV DataFrame for the ticker (must cover purchase_date to present).
        ticker: Ticker symbol (for labeling only).
        investment_amount: Dollar amount invested at purchase.
        purchase_date: The date the (simulated) purchase was made.

    Returns:
        A PortfolioResult summarizing the outcome.
    """
    if investment_amount <= 0:
        raise ValueError("Investment amount must be positive.")

    actual_date, purchase_price = _nearest_trading_price(history, purchase_date)
    current_price = float(history["Close"].iloc[-1])

    shares = investment_amount / purchase_price
    current_value = shares * current_price
    profit_loss = current_value - investment_amount
    return_pct = (profit_loss / investment_amount) * 100

    return PortfolioResult(
        ticker=ticker,
        purchase_date=actual_date.date(),
        investment_amount=round(investment_amount, 2),
        shares_purchased=round(shares, 4),
        purchase_price=round(purchase_price, 2),
        current_price=round(current_price, 2),
        current_value=round(current_value, 2),
        profit_loss=round(profit_loss, 2),
        return_pct=round(return_pct, 2),
    )


def compare_scenarios(results: list[PortfolioResult]) -> pd.DataFrame:
    """
    Build a tidy comparison table from multiple PortfolioResult objects,
    useful for the "what-if" multi-stock / multi-scenario comparison view.

    Returns:
        A DataFrame sorted by return_pct descending.
    """
    rows = [
        {
            "Ticker": r.ticker,
            "Purchase Date": r.purchase_date,
            "Invested ($)": r.investment_amount,
            "Shares": r.shares_purchased,
            "Purchase Price ($)": r.purchase_price,
            "Current Price ($)": r.current_price,
            "Current Value ($)": r.current_value,
            "Profit/Loss ($)": r.profit_loss,
            "Return (%)": r.return_pct,
        }
        for r in results
    ]
    df = pd.DataFrame(rows).sort_values("Return (%)", ascending=False).reset_index(drop=True)
    return df
