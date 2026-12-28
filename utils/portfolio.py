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
from datetime import date

import pandas as pd

from utils.format_id import tanggal

# The first price may be this many days after the chosen date (the Lebaran break is about 11).
MAX_GAP_DAYS = 14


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
        ValueError: if the history doesn't cover the target date. Snapping to a much
            later date would silently simulate a different investment.
    """
    target_ts = pd.Timestamp(target_date)
    valid_dates = history.index[history.index >= target_ts]

    if len(valid_dates) == 0:
        raise ValueError(
            f"Belum ada data harga pada atau setelah {tanggal(target_date)}. Pilih tanggal yang lebih awal."
        )

    actual_date = valid_dates[0]
    if (actual_date - target_ts).days > MAX_GAP_DAYS:
        raise ValueError(
            f"Data harga baru tersedia mulai {tanggal(actual_date)}, jadi pembelian pada "
            f"{tanggal(target_date)} tidak bisa disimulasikan."
        )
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
        investment_amount: Rupiah amount invested at purchase.
        purchase_date: The date the (simulated) purchase was made.

    Returns:
        A PortfolioResult summarizing the outcome.
    """
    if investment_amount <= 0:
        raise ValueError("Jumlah investasi harus lebih dari nol.")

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
            "Kode": r.ticker,
            "Tanggal Beli": r.purchase_date,
            "Modal (Rp)": r.investment_amount,
            "Lembar Saham": r.shares_purchased,
            "Harga Beli (Rp)": r.purchase_price,
            "Harga Sekarang (Rp)": r.current_price,
            "Nilai Sekarang (Rp)": r.current_value,
            "Untung/Rugi (Rp)": r.profit_loss,
            "Imbal Hasil (%)": r.return_pct,
        }
        for r in results
    ]
    df = pd.DataFrame(rows).sort_values("Imbal Hasil (%)", ascending=False).reset_index(drop=True)
    return df
