"""Halaman Bitcoin: harga, indikator teknikal, dan risiko. Tanpa prediksi dan rekomendasi."""

from __future__ import annotations

import streamlit as st

from utils.charts import atr_chart, bollinger_chart, candlestick_with_moving_averages, macd_chart, rsi_chart
from utils.data_loader import DataTidakDitemukan, GagalMengambilData
from utils.format_id import angka, persen, rupiah, tanggal, uang, uang_ringkas
from utils.indicators import compute_all_indicators
from utils.risk import analyze_risk
from utils.tampilan import PERIODE, PESAN_GANGGUAN, ambil_harga, siapkan_halaman, tampilkan_grafik

# Yahoo Finance tidak punya harga Bitcoin dalam rupiah, jadi rupiahnya dihitung dari kurs USD/IDR.
SIMBOL_BITCOIN = "BTC-USD"
SIMBOL_KURS = "IDR=X"
DOLAR = "US$"

siapkan_halaman("Bitcoin | Analis Saham Indonesia", "🪙")

periode = st.sidebar.selectbox(
    "Rentang data", options=list(PERIODE), index=2, format_func=PERIODE.get, key="periode_bitcoin"
)

st.title("🪙 Bitcoin")

riwayat = satu_tahun = kurs = None
with st.spinner("Mengambil data Bitcoin..."):
    try:
        riwayat = ambil_harga(SIMBOL_BITCOIN, periode)
        satu_tahun = ambil_harga(SIMBOL_BITCOIN, "1y")
        kurs = float(ambil_harga(SIMBOL_KURS, "6mo")["Close"].iloc[-1])
    except (DataTidakDitemukan, GagalMengambilData):
        pass  # tanpa kurs, halaman tetap jalan dalam dolar

# st.stop() di dalam spinner membuat spinnernya berputar terus, jadi dicek di luar.
if riwayat is None or satu_tahun is None:
    st.error(PESAN_GANGGUAN)
    st.stop()

penutupan = riwayat["Close"]
harga = float(penutupan.iloc[-1])
perubahan = (harga / float(penutupan.iloc[-2]) - 1) * 100

k1, k2, k3, k4 = st.columns(4)
k1.metric("Harga (Rupiah)", uang_ringkas(harga * kurs) if kurs else "–")
k2.metric("Harga (Dolar AS)", uang(harga, DOLAR), f"{persen(perubahan, tanda=True)} dari hari sebelumnya")
k3.metric("Tertinggi 1 Tahun", uang(float(satu_tahun["High"].max()), DOLAR))
k4.metric("Terendah 1 Tahun", uang(float(satu_tahun["Low"].min()), DOLAR))
st.caption(
    f"Data sampai {tanggal(riwayat.index[-1])}. "
    + (f"Rupiah dihitung dengan kurs {rupiah(kurs)} per dolar AS. " if kurs else "Kurs rupiah sedang tidak tersedia. ")
    + "Grafik memakai dolar AS karena itu harga acuan Bitcoin. Sumber: Yahoo Finance, bisa terlambat."
)

indikator = compute_all_indicators(riwayat)
tab_grafik, tab_indikator, tab_risiko = st.tabs(["Grafik Harga", "Indikator Teknikal", "Analisis Risiko"])

with tab_grafik:
    tampilkan_grafik(candlestick_with_moving_averages(indikator["moving_averages"], "Bitcoin", DOLAR))

with tab_indikator:
    kiri, kanan = st.columns(2)
    with kiri:
        tampilkan_grafik(rsi_chart(indikator["rsi"]))
        tampilkan_grafik(bollinger_chart(penutupan, indikator["bollinger"], DOLAR))
    with kanan:
        tampilkan_grafik(macd_chart(indikator["macd"]))
        tampilkan_grafik(atr_chart(indikator["atr"], DOLAR))

with tab_risiko:
    risiko = analyze_risk(penutupan, periods_per_year=365)  # Bitcoin diperdagangkan setiap hari
    for kolom, (label, nilai) in zip(
        st.columns(5),
        [
            ("Imbal Hasil Tahunan", persen(risiko.annual_return_pct)),
            ("Volatilitas Tahunan", persen(risiko.annual_volatility_pct)),
            ("Rasio Sharpe", angka(risiko.sharpe_ratio)),
            ("Penurunan Terdalam", persen(risiko.max_drawdown_pct)),
            ("Skor Risiko", f"{angka(risiko.risk_score, 0)}/100"),
        ],
    ):
        kolom.metric(label, nilai)
    st.progress(min(risiko.risk_score / 100, 1.0))
    st.caption(
        f"Rentang data: {PERIODE[periode].lower()}, dalam dolar AS. Makin tinggi skornya, makin berisiko."
    )

st.info(
    "Halaman ini tidak memberi prediksi atau rekomendasi beli/jual, karena model di aplikasi ini dibuat untuk "
    "saham. Harga Bitcoin bisa berubah sangat tajam, dan perdagangannya berjalan 24 jam."
)
