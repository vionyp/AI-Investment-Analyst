"""
Pengambilan data dari Yahoo Finance (lewat yfinance).

Modul ini tidak bergantung pada Streamlit. Cache dipasang di `utils/tampilan.py`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Optional

import pandas as pd
import yfinance as yf


class DataTidakDitemukan(ValueError):
    """Yahoo tidak punya data harga untuk simbol ini."""


class GagalMengambilData(ValueError):
    """Yahoo tidak bisa dihubungi atau sedang membatasi permintaan."""


@dataclass
class CompanyProfile:
    """Data ringkas perusahaan. Isi yang tidak tersedia bernilai None."""

    long_name: Optional[str]
    sector: Optional[str]
    current_price: Optional[float]
    market_cap: Optional[float]
    pe_ratio: Optional[float]
    dividend_yield: Optional[float]  # sudah dalam persen: 6.07 berarti 6,07%
    fifty_two_week_high: Optional[float]
    fifty_two_week_low: Optional[float]
    summary: Optional[str]


class DataLoader:
    """Mengambil dan merapikan data satu simbol Yahoo, misalnya 'BBCA.JK'."""

    def __init__(self, symbol: str) -> None:
        self.symbol = symbol
        self._yf_ticker = yf.Ticker(symbol)

    def fetch_history(self, period: str = "2y", start: date | None = None) -> pd.DataFrame:
        """
        Harga harian: Open, High, Low, Close, Volume (disesuaikan dividen dan stock split).

        `start` dipakai sebagai pengganti `period` kalau diisi.

        Raises:
            DataTidakDitemukan, GagalMengambilData
        """
        rentang = {"start": start.isoformat()} if start else {"period": period}
        try:
            df = self._yf_ticker.history(interval="1d", **rentang)
        except Exception as error:
            raise GagalMengambilData(type(error).__name__) from error

        if df is None or df.empty:
            raise DataTidakDitemukan(self.symbol)

        df = df.dropna(subset=["Open", "High", "Low", "Close"])
        df = df[df["Close"] > 0]
        if df.empty:
            raise DataTidakDitemukan(self.symbol)
        df.index = pd.to_datetime(df.index).tz_localize(None)
        return df

    def fetch_profile(self) -> CompanyProfile:
        """
        Data ringkas perusahaan.

        Raises:
            GagalMengambilData: kalau Yahoo gagal menjawab. Halaman tetap bisa jalan tanpanya.
        """
        try:
            info = self._yf_ticker.info or {}
        except Exception as error:
            raise GagalMengambilData(type(error).__name__) from error

        return CompanyProfile(
            long_name=info.get("longName"),
            sector=info.get("sector"),
            current_price=info.get("currentPrice") or info.get("regularMarketPrice"),
            market_cap=info.get("marketCap"),
            pe_ratio=info.get("trailingPE"),
            # yfinance sudah memberikan persen, jadi jangan dikali 100 lagi.
            dividend_yield=info.get("dividendYield"),
            fifty_two_week_high=info.get("fiftyTwoWeekHigh"),
            fifty_two_week_low=info.get("fiftyTwoWeekLow"),
            summary=info.get("longBusinessSummary"),
        )
