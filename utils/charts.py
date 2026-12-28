"""Grafik Plotly untuk semua halaman. Label dan angka mengikuti bahasa yang dipilih."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from utils.bahasa import t

# Tombol bawaan Plotly berbahasa Inggris, jadi disembunyikan.
PLOTLY_CONFIG = {"displayModeBar": False}


def _rapikan(fig: go.Figure, judul: str, tinggi: int, simbol: str | None = None) -> go.Figure:
    """Tata letak bersama. `simbol` (misalnya 'Rp') menandai sumbu Y sebagai harga."""
    fig.update_layout(
        title=judul,
        template="plotly_dark",
        height=tinggi,
        separators=t(",.", ".,"),  # tanda desimal, lalu tanda ribuan
        margin=dict(l=10, r=10, t=80, b=10),
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0),
        hovermode="x unified",
    )
    fig.update_xaxes(tickformat="%d/%m/%Y", hoverformat="%d/%m/%Y", nticks=7)
    if simbol:
        fig.update_yaxes(tickprefix=simbol, tickformat=",.0f", hoverformat=",.0f")
    else:
        fig.update_yaxes(hoverformat=",.2f")
    return fig


def _garis(x, y, nama: str, warna: str, tebal: float = 1.5, **lain) -> go.Scatter:
    return go.Scatter(x=x, y=y, mode="lines", name=nama, line=dict(color=warna, width=tebal), **lain)


def candlestick_with_moving_averages(df_with_ma: pd.DataFrame, nama: str, simbol: str = "Rp") -> go.Figure:
    """Candlestick dengan MA20 / MA50 / MA200."""
    x = df_with_ma.index
    fig = go.Figure(
        go.Candlestick(
            x=x,
            open=df_with_ma["Open"],
            high=df_with_ma["High"],
            low=df_with_ma["Low"],
            close=df_with_ma["Close"],
            name=t("Harga", "Price"),
            # Teks hover bawaan candlestick berbahasa Inggris, jadi harga penutupan memakai garis di bawah.
            hoverinfo="skip",
        )
    )
    fig.add_trace(_garis(x, df_with_ma["Close"], t("Penutupan", "Close"), "rgba(0,0,0,0)", showlegend=False))
    for kolom, warna in {"MA20": "#f39c12", "MA50": "#3498db", "MA200": "#9b59b6"}.items():
        fig.add_trace(_garis(x, df_with_ma[kolom], kolom, warna))
    fig.update_layout(xaxis_rangeslider_visible=False)
    return _rapikan(fig, t(f"Harga {nama} dan Rata-rata Bergerak", f"{nama} Price and Moving Averages"), 500, simbol)


def rsi_chart(rsi: pd.Series) -> go.Figure:
    fig = go.Figure(_garis(rsi.index, rsi, "RSI", "#2ecc71"))
    fig.add_hline(y=70, line_dash="dash", line_color="red", annotation_text=t("Jenuh beli", "Overbought"))
    fig.add_hline(y=30, line_dash="dash", line_color="#3498db", annotation_text=t("Jenuh jual", "Oversold"))
    return _rapikan(fig, "RSI (Relative Strength Index)", 300)


def macd_chart(macd_df: pd.DataFrame) -> go.Figure:
    x = macd_df.index
    fig = go.Figure([_garis(x, macd_df["MACD"], "MACD", "#3498db"), _garis(x, macd_df["Signal"], t("Sinyal", "Signal"), "#e67e22")])
    warna = ["#2ecc71" if v >= 0 else "#e74c3c" for v in macd_df["Histogram"]]
    fig.add_trace(go.Bar(x=x, y=macd_df["Histogram"], name="Histogram", marker_color=warna))
    return _rapikan(fig, "MACD", 300)


def bollinger_chart(close: pd.Series, bands: pd.DataFrame, simbol: str = "Rp") -> go.Figure:
    x = bands.index
    fig = go.Figure(
        [
            _garis(x, bands["Upper"], t("Pita atas", "Upper band"), "#7f8c8d", 1),
            _garis(
                x, bands["Lower"], t("Pita bawah", "Lower band"), "#7f8c8d", 1,
                fill="tonexty", fillcolor="rgba(127,140,141,0.15)",
            ),
            _garis(x, bands["Middle"], t("Tengah (MA20)", "Middle (MA20)"), "#f1c40f"),
            _garis(close.index, close, t("Penutupan", "Close"), "#ecf0f1"),
        ]
    )
    return _rapikan(fig, "Bollinger Bands", 350, simbol)


def atr_chart(atr: pd.Series, simbol: str = "Rp") -> go.Figure:
    fig = go.Figure(_garis(atr.index, atr, "ATR", "#e74c3c"))
    return _rapikan(fig, t("ATR (rata-rata rentang gerak harian)", "ATR (average daily range)"), 350, simbol)


def forecast_chart(history: pd.Series, forecast, nama: str) -> go.Figure:
    """Harga terakhir dan prediksi LSTM (`ForecastResult`) dengan rentang 90%."""
    x = list(forecast.forecast_dates)
    fig = go.Figure(_garis(history.index, history, t("Harga asli", "Actual price"), "#3498db"))
    fig.add_trace(
        go.Scatter(
            x=x,
            y=forecast.forecast_values,
            mode="lines+markers",
            name=t("Prediksi", "Forecast"),
            line=dict(color="#f39c12", dash="dash"),
        )
    )
    fig.add_trace(_garis(x, forecast.upper_band, t("Batas atas 90%", "90% upper bound"), "rgba(243,156,18,0.4)", 1))
    fig.add_trace(
        _garis(
            x, forecast.lower_band, t("Batas bawah 90%", "90% lower bound"), "rgba(243,156,18,0.4)", 1,
            fill="tonexty", fillcolor="rgba(243,156,18,0.2)",
        )
    )
    return _rapikan(fig, t(f"Prediksi Harga {nama} 7 Hari Bursa", f"{nama} 7-Trading-Day Price Forecast"), 450, "Rp")


def percent_bar_chart(values: dict[str, float], judul: str) -> go.Figure:
    """Grafik batang untuk nilai persen, misalnya {'Naik': 55.0}."""
    fig = go.Figure(
        go.Bar(
            x=list(values),
            y=list(values.values()),
            marker_color=["#2ecc71" if v >= 0 else "#e74c3c" for v in values.values()],
            texttemplate="%{y:,.1f}%",
            hoverinfo="skip",
        )
    )
    fig = _rapikan(fig, judul, 320)
    fig.update_layout(hovermode=False)
    fig.update_xaxes(type="category", tickformat=None)
    fig.update_yaxes(ticksuffix="%")
    return fig
