"""
indicators.py
-------------
Computes standard technical analysis indicators from OHLCV price data.

Indicators implemented:
    - Simple Moving Averages (MA20, MA50, MA200)
    - Exponential Moving Average (EMA)
    - Relative Strength Index (RSI)
    - MACD (Moving Average Convergence Divergence)
    - Bollinger Bands
    - Average True Range (ATR)

Each function takes and returns pandas Series/DataFrames so they can be
composed freely and plotted independently.
"""

from __future__ import annotations

import pandas as pd


def add_moving_averages(df: pd.DataFrame, windows: tuple[int, ...] = (20, 50, 200)) -> pd.DataFrame:
    """Add simple moving average columns (e.g. MA20, MA50, MA200) to df."""
    out = df.copy()
    for window in windows:
        out[f"MA{window}"] = out["Close"].rolling(window=window, min_periods=1).mean()
    return out


def compute_ema(series: pd.Series, span: int = 20) -> pd.Series:
    """Exponential moving average with the given span."""
    return series.ewm(span=span, adjust=False).mean()


def compute_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """
    Relative Strength Index.

    RSI = 100 - (100 / (1 + RS)), where RS is the ratio of average gains
    to average losses over `period` bars. Values range 0-100; conventionally
    >70 is considered overbought and <30 oversold.
    """
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.rolling(window=period, min_periods=period).mean()
    avg_loss = loss.rolling(window=period, min_periods=period).mean()

    rs = avg_gain / avg_loss.replace(0, 1e-10)
    rsi = 100 - (100 / (1 + rs))
    return rsi.fillna(50)  # neutral default before enough data accumulates


def compute_macd(
    series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9
) -> pd.DataFrame:
    """
    MACD indicator.

    Returns a DataFrame with columns: MACD, Signal, Histogram.
    """
    ema_fast = compute_ema(series, span=fast)
    ema_slow = compute_ema(series, span=slow)
    macd_line = ema_fast - ema_slow
    signal_line = compute_ema(macd_line, span=signal)
    histogram = macd_line - signal_line

    return pd.DataFrame(
        {"MACD": macd_line, "Signal": signal_line, "Histogram": histogram}
    )


def compute_bollinger_bands(
    series: pd.Series, window: int = 20, num_std: float = 2.0
) -> pd.DataFrame:
    """
    Bollinger Bands: a moving average with upper/lower bands at
    +/- `num_std` standard deviations.

    Returns a DataFrame with columns: Middle, Upper, Lower.
    """
    middle = series.rolling(window=window, min_periods=1).mean()
    std = series.rolling(window=window, min_periods=1).std().fillna(0)

    return pd.DataFrame(
        {
            "Middle": middle,
            "Upper": middle + num_std * std,
            "Lower": middle - num_std * std,
        }
    )


def compute_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """
    Average True Range: a volatility measure based on the greatest of:
        - current high minus current low
        - abs(current high minus previous close)
        - abs(current low minus previous close)
    """
    high, low, close = df["High"], df["Low"], df["Close"]
    prev_close = close.shift(1)

    tr = pd.concat(
        [
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)

    return tr.rolling(window=period, min_periods=1).mean()


def compute_all_indicators(df: pd.DataFrame) -> dict[str, pd.DataFrame | pd.Series]:
    """
    Convenience function computing every indicator at once.

    Returns:
        A dict keyed by indicator name for easy lookup in the UI layer:
        {
            "moving_averages": DataFrame with MA20/MA50/MA200 merged into price df,
            "rsi": Series,
            "macd": DataFrame,
            "bollinger": DataFrame,
            "atr": Series,
        }
    """
    return {
        "moving_averages": add_moving_averages(df),
        "rsi": compute_rsi(df["Close"]),
        "macd": compute_macd(df["Close"]),
        "bollinger": compute_bollinger_bands(df["Close"]),
        "atr": compute_atr(df),
    }
