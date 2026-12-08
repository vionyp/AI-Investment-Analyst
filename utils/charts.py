"""
charts.py
---------
Builds all interactive Plotly figures used by the Streamlit UI:
    - Candlestick chart with moving average overlays
    - RSI chart with overbought/oversold zones
    - MACD chart with histogram
    - Bollinger Bands chart
    - ATR chart
    - LSTM forecast chart (actual vs predicted, with confidence band)

Keeping chart construction separate from app.py keeps the UI layer thin
and makes each chart independently testable / reusable.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots


def candlestick_with_moving_averages(df_with_ma: pd.DataFrame, ticker: str) -> go.Figure:
    """Interactive candlestick chart overlaid with MA20 / MA50 / MA200."""
    fig = go.Figure()

    fig.add_trace(
        go.Candlestick(
            x=df_with_ma.index,
            open=df_with_ma["Open"],
            high=df_with_ma["High"],
            low=df_with_ma["Low"],
            close=df_with_ma["Close"],
            name="Price",
        )
    )

    ma_colors = {"MA20": "#f39c12", "MA50": "#3498db", "MA200": "#9b59b6"}
    for ma_col, color in ma_colors.items():
        if ma_col in df_with_ma.columns:
            fig.add_trace(
                go.Scatter(
                    x=df_with_ma.index,
                    y=df_with_ma[ma_col],
                    mode="lines",
                    name=ma_col,
                    line=dict(width=1.5, color=color),
                )
            )

    fig.update_layout(
        title=f"{ticker} Price with Moving Averages",
        xaxis_title="Date",
        yaxis_title="Price (USD)",
        xaxis_rangeslider_visible=False,
        template="plotly_dark",
        height=500,
        legend=dict(orientation="h", y=1.02, x=0),
    )
    return fig


def rsi_chart(rsi: pd.Series) -> go.Figure:
    """RSI line chart with shaded overbought (>70) / oversold (<30) zones."""
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=rsi.index, y=rsi, mode="lines", name="RSI", line=dict(color="#2ecc71")))
    fig.add_hline(y=70, line_dash="dash", line_color="red", annotation_text="Overbought")
    fig.add_hline(y=30, line_dash="dash", line_color="blue", annotation_text="Oversold")
    fig.update_layout(
        title="Relative Strength Index (RSI)",
        yaxis_title="RSI",
        template="plotly_dark",
        height=300,
    )
    return fig


def macd_chart(macd_df: pd.DataFrame) -> go.Figure:
    """MACD line, signal line, and histogram."""
    fig = make_subplots(specs=[[{"secondary_y": False}]])
    fig.add_trace(go.Scatter(x=macd_df.index, y=macd_df["MACD"], name="MACD", line=dict(color="#3498db")))
    fig.add_trace(go.Scatter(x=macd_df.index, y=macd_df["Signal"], name="Signal", line=dict(color="#e67e22")))

    colors = ["#2ecc71" if v >= 0 else "#e74c3c" for v in macd_df["Histogram"]]
    fig.add_trace(go.Bar(x=macd_df.index, y=macd_df["Histogram"], name="Histogram", marker_color=colors))

    fig.update_layout(title="MACD", template="plotly_dark", height=300)
    return fig


def bollinger_chart(close: pd.Series, bands: pd.DataFrame) -> go.Figure:
    """Price series with upper/middle/lower Bollinger Bands."""
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=bands.index, y=bands["Upper"], name="Upper Band", line=dict(color="#7f8c8d", width=1)))
    fig.add_trace(
        go.Scatter(
            x=bands.index,
            y=bands["Lower"],
            name="Lower Band",
            line=dict(color="#7f8c8d", width=1),
            fill="tonexty",
            fillcolor="rgba(127,140,141,0.15)",
        )
    )
    fig.add_trace(go.Scatter(x=bands.index, y=bands["Middle"], name="Middle (SMA20)", line=dict(color="#f1c40f")))
    fig.add_trace(go.Scatter(x=close.index, y=close, name="Close", line=dict(color="#ecf0f1", width=1.5)))

    fig.update_layout(title="Bollinger Bands", template="plotly_dark", height=350)
    return fig


def atr_chart(atr: pd.Series) -> go.Figure:
    """Average True Range volatility chart."""
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=atr.index, y=atr, mode="lines", name="ATR", line=dict(color="#e74c3c")))
    fig.update_layout(title="Average True Range (ATR)", yaxis_title="ATR", template="plotly_dark", height=300)
    return fig


def forecast_chart(
    history: pd.Series,
    forecast_dates: pd.DatetimeIndex,
    forecast_values,
    lower_band=None,
    upper_band=None,
    ticker: str = "",
) -> go.Figure:
    """
    Plot recent actual prices alongside the forecasted future prices.

    Args:
        history: Recent actual close-price series (already trimmed to a
            reasonable lookback window for readability).
        forecast_dates: Dates for the forecasted points.
        forecast_values: Predicted close prices.
        lower_band / upper_band: Optional confidence interval bounds.
        ticker: Ticker symbol for the chart title.
    """
    fig = go.Figure()

    fig.add_trace(
        go.Scatter(x=history.index, y=history, mode="lines", name="Actual", line=dict(color="#3498db"))
    )
    fig.add_trace(
        go.Scatter(
            x=forecast_dates,
            y=forecast_values,
            mode="lines+markers",
            name="Forecast",
            line=dict(color="#f39c12", dash="dash"),
        )
    )

    if lower_band is not None and upper_band is not None:
        fig.add_trace(
            go.Scatter(
                x=list(forecast_dates) + list(forecast_dates)[::-1],
                y=list(upper_band) + list(lower_band)[::-1],
                fill="toself",
                fillcolor="rgba(243,156,18,0.2)",
                line=dict(color="rgba(255,255,255,0)"),
                name="Confidence Interval",
                showlegend=True,
            )
        )

    fig.update_layout(
        title=f"{ticker} 7-Day Price Forecast",
        xaxis_title="Date",
        yaxis_title="Price (USD)",
        template="plotly_dark",
        height=450,
    )
    return fig
