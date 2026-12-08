"""
data_loader.py
--------------
Handles all interaction with the Yahoo Finance API (via yfinance).

Responsible for:
    - Downloading historical OHLCV price data for a given ticker.
    - Retrieving fundamental / company-profile data (market cap, PE ratio, etc).
    - Basic data validation and cleaning.

All functions are cached with Streamlit's cache decorators at the call site
(app.py) rather than here, so this module stays framework-agnostic and easy
to unit test.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import pandas as pd
import yfinance as yf


@dataclass
class CompanyProfile:
    """Lightweight container for fundamental / snapshot data about a company."""

    ticker: str
    long_name: str
    sector: str
    industry: str
    current_price: Optional[float]
    market_cap: Optional[float]
    pe_ratio: Optional[float]
    dividend_yield: Optional[float]
    fifty_two_week_high: Optional[float]
    fifty_two_week_low: Optional[float]
    volume: Optional[int]
    summary: str


class DataLoader:
    """Fetches and lightly cleans market data for a single ticker symbol."""

    def __init__(self, ticker: str, period: str = "2y", interval: str = "1d") -> None:
        """
        Args:
            ticker: Stock ticker symbol, e.g. "AAPL".
            period: How far back to fetch history (yfinance period string).
            interval: Bar interval, e.g. "1d" for daily bars.
        """
        self.ticker = ticker.strip().upper()
        self.period = period
        self.interval = interval
        self._yf_ticker = yf.Ticker(self.ticker)

    def fetch_history(self) -> pd.DataFrame:
        """
        Download historical OHLCV data.

        Returns:
            A DataFrame indexed by date with columns:
            ['Open', 'High', 'Low', 'Close', 'Volume'].

        Raises:
            ValueError: if no data was returned (e.g. invalid ticker).
        """
        df = self._yf_ticker.history(period=self.period, interval=self.interval)

        if df.empty:
            raise ValueError(
                f"No historical data found for ticker '{self.ticker}'. "
                "Please check the symbol and try again."
            )

        df = df.dropna(subset=["Open", "High", "Low", "Close"])
        df.index = pd.to_datetime(df.index).tz_localize(None)
        return df

    def fetch_profile(self) -> CompanyProfile:
        """
        Retrieve fundamental / snapshot data for the ticker.

        Returns:
            A CompanyProfile dataclass with best-effort values. Missing
            fields degrade gracefully to None rather than raising, since
            not all tickers (e.g. ETFs) expose every field.
        """
        info = {}
        try:
            info = self._yf_ticker.info or {}
        except Exception:
            # yfinance occasionally fails to fetch `.info` for illiquid
            # tickers; we still want the app to function with partial data.
            info = {}

        return CompanyProfile(
            ticker=self.ticker,
            long_name=info.get("longName", self.ticker),
            sector=info.get("sector", "N/A"),
            industry=info.get("industry", "N/A"),
            current_price=info.get("currentPrice") or info.get("regularMarketPrice"),
            market_cap=info.get("marketCap"),
            pe_ratio=info.get("trailingPE"),
            dividend_yield=info.get("dividendYield"),
            fifty_two_week_high=info.get("fiftyTwoWeekHigh"),
            fifty_two_week_low=info.get("fiftyTwoWeekLow"),
            volume=info.get("volume") or info.get("regularMarketVolume"),
            summary=info.get("longBusinessSummary", "No company description available."),
        )


def validate_ticker(ticker: str) -> bool:
    """
    Quick sanity check that a ticker string is plausible before hitting the API.

    Args:
        ticker: Raw user input.

    Returns:
        True if the string looks like a plausible ticker symbol.
    """
    ticker = ticker.strip()
    return bool(ticker) and ticker.replace(".", "").replace("-", "").isalnum() and len(ticker) <= 10
