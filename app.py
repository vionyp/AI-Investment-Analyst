"""
Analis Saham Indonesia: titik masuk aplikasi, sekaligus halaman utama (analisis satu saham BEI).

Jalankan dengan:
    streamlit run app.py

Aplikasi ini untuk edukasi. Bukan nasihat investasi.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta

import pandas as pd
import streamlit as st

from utils.ai_summary import SummaryContext, SummaryResult, generate_ai_summary
from utils.akun import baca_kunci, pengguna
from utils.bahasa import bahasa, t
from utils.charts import (
    atr_chart,
    bollinger_chart,
    candlestick_with_moving_averages,
    forecast_chart,
    macd_chart,
    percent_bar_chart,
    rsi_chart,
)
from utils.data_loader import CompanyProfile, DataTidakDitemukan, GagalMengambilData
from utils.format_id import KOSONG, angka, persen, rupiah, tanggal, uang_ringkas
from utils.indicators import compute_all_indicators
from utils.portfolio import compare_scenarios, simulate_investment
from utils.prediksi import PrediksiGagal, latih_dan_prediksi
from utils.recommendation import SKOR_MAKSIMAL, generate_recommendation, label_rekomendasi
from utils.risk import analyze_risk
from utils.saham_idx import SAHAM_POPULER, label_saham, nama_sektor, normalisasi_kode, simbol_yahoo
from utils.tampilan import (
    SATU_JAM,
    ambil_harga,
    ambil_harga_sejak,
    ambil_profil,
    label_periode,
    pesan_gangguan,
    pilih_periode,
    siapkan_halaman,
    tampilkan_grafik,
)
from utils.trend_classifier import TrendClassifier, TrendResult, label_tren

logger = logging.getLogger(__name__)

MIN_HARI = 30  # di bawah ini, indikator dan risikonya tidak bermakna


# --------------------------------------------------------------------------
# Perhitungan berat. Disimpan di cache supaya tidak diulang setiap ada klik.
# --------------------------------------------------------------------------
@st.cache_data(ttl=6 * SATU_JAM, max_entries=100, show_spinner=False)
def hitung_prediksi(harga_penutupan: pd.Series):
    return latih_dan_prediksi(harga_penutupan)


@st.cache_data(ttl=6 * SATU_JAM, max_entries=100, show_spinner=False)
def hitung_tren(riwayat: pd.DataFrame) -> TrendResult:
    return TrendClassifier(horizon=5).fit_predict(riwayat)


class _RingkasanGagal(Exception):
    """Membawa hasil template keluar dari cache, supaya kegagalan AI tidak ikut tersimpan."""

    def __init__(self, hasil: SummaryResult) -> None:
        self.hasil = hasil


@st.cache_data(ttl=6 * SATU_JAM, max_entries=200, show_spinner=False)
def _ringkasan_tersimpan(konteks: SummaryContext, _kunci: dict) -> SummaryResult:
    hasil = generate_ai_summary(konteks, _kunci)
    if hasil.source == "template":
        raise _RingkasanGagal(hasil)
    return hasil


def buat_ringkasan(konteks: SummaryContext) -> SummaryResult:
    kunci = {"OpenAI": baca_kunci("OPENAI_API_KEY"), "Google Gemini": baca_kunci("GEMINI_API_KEY")}
    try:
        return _ringkasan_tersimpan(konteks, kunci)
    except _RingkasanGagal as gagal:
        return gagal.hasil


def pesan_gagal(kode: str, error: Exception) -> str:
    # Saham populer pasti ada, jadi data kosong berarti gangguan, bukan salah ketik.
    if isinstance(error, DataTidakDitemukan) and kode not in SAHAM_POPULER:
        return t(
            f"Data saham **{kode}** tidak ditemukan. Periksa lagi kodenya. "
            "Bisa juga saham ini baru tercatat atau sudah tidak diperdagangkan di BEI.",
            f"No data was found for **{kode}**. Please check the code. "
            "The stock may also be newly listed or no longer traded on the IDX.",
        )
    return pesan_gangguan()


# --------------------------------------------------------------------------
# Menu samping
# --------------------------------------------------------------------------
siapkan_halaman(("Analis Saham Indonesia", "Indonesian Stock Analyst"), "📈")

with st.sidebar.form("pilih_saham"):
    pilihan = st.selectbox(
        t("Kode saham", "Stock code"),
        options=list(SAHAM_POPULER),
        format_func=label_saham,
        accept_new_options=True,
        placeholder=t("Pilih atau ketik kode", "Pick or type a code"),
        help=t(
            "Pilih dari daftar, atau ketik kode saham BEI lain lalu tekan Enter. Contoh: BBCA.",
            "Pick from the list, or type another IDX stock code and press Enter. Example: BBCA.",
        ),
        key="pilih_kode",
    )
    periode = pilih_periode("periode_saham")
    if st.form_submit_button(t("Analisis", "Analyze"), type="primary", width="stretch"):
        st.session_state.analisis = (pilihan, periode)

if "analisis" not in st.session_state:
    st.title(t("📈 Analis Saham Indonesia", "📈 Indonesian Stock Analyst"))
    st.markdown(
        t(
            """
Lihat grafik, indikator teknikal, prediksi jangka pendek, dan risiko saham
Bursa Efek Indonesia di satu tempat.

**Cara pakai:** pilih atau ketik kode saham di menu samping (misalnya BBCA, TLKM, atau ASII),
lalu klik **Analisis**. Di HP, buka menu samping lewat tombol **»** di kiri atas.
            """,
            """
See charts, technical indicators, short-term forecasts, and risk for stocks on the
Indonesia Stock Exchange (IDX) in one place.

**How to use:** pick or type a stock code in the sidebar (for example BBCA, TLKM, or ASII),
then click **Analyze**. On a phone, open the sidebar with the **»** button at the top left.
            """,
        )
    )
    if pengguna():  # setelah login, Streamlit selalu kembali ke halaman ini
        st.page_link(
            "pages/saham_saya.py",
            label=t("Lanjut ke Saham Saya untuk mengatur notifikasi", "Go to My Stocks to set up alerts"),
            icon="🔔",
        )
    st.page_link("pages/kebijakan_privasi.py", label=t("Kebijakan Privasi", "Privacy Policy"), icon="🔒")
    st.stop()

teks_kode, periode = st.session_state.analisis
try:
    kode = normalisasi_kode(teks_kode)
except ValueError as error:
    st.error(str(error))
    st.stop()

# --------------------------------------------------------------------------
# Ambil data
# --------------------------------------------------------------------------
simbol = simbol_yahoo(kode)
profil = CompanyProfile(*[None] * 9)
riwayat = gagal = None
with st.spinner(t(f"Mengambil data {kode}...", f"Loading {kode} data...")):
    try:
        riwayat = ambil_harga(simbol, periode)
        profil = ambil_profil(simbol)
    except DataTidakDitemukan as error:
        gagal = error
    except GagalMengambilData as error:
        # Kalau hanya profilnya yang gagal, halaman tetap jalan tanpa profil.
        gagal = error if riwayat is None else None

# st.stop() di dalam spinner membuat spinnernya berputar terus, jadi dicek di luar.
if gagal:
    st.error(pesan_gagal(kode, gagal))
    st.stop()

if len(riwayat) < MIN_HARI:
    st.warning(
        t(
            f"Data harga **{kode}** baru {len(riwayat)} hari bursa, belum cukup untuk dianalisis "
            f"(minimal {MIN_HARI}). Coba rentang data yang lebih panjang, atau pilih saham lain.",
            f"**{kode}** has only {len(riwayat)} trading days of price data, not enough to analyze "
            f"(minimum {MIN_HARI}). Try a longer data range, or pick another stock.",
        )
    )
    st.stop()

penutupan = riwayat["Close"]
harga_terakhir = float(penutupan.iloc[-1])
harga_tampil = profil.current_price or harga_terakhir
indikator = compute_all_indicators(riwayat)
risiko = analyze_risk(penutupan)

# --------------------------------------------------------------------------
# Ringkasan atas
# --------------------------------------------------------------------------
st.title(f"{profil.long_name or SAHAM_POPULER.get(kode, kode)} ({kode})")
st.caption(
    t(
        f"Sektor: {nama_sektor(profil.sector) or KOSONG} · Data sampai {tanggal(riwayat.index[-1])} · "
        "Sumber: Yahoo Finance, bisa terlambat",
        f"Sector: {nama_sektor(profil.sector) or KOSONG} · Data up to {tanggal(riwayat.index[-1])} · "
        "Source: Yahoo Finance, may be delayed",
    )
)

for kolom, (label, nilai) in zip(
    st.columns(3) + st.columns(3),  # dua baris, supaya angkanya tidak terpotong
    [
        (t("Harga", "Price"), rupiah(harga_tampil)),
        (t("Kapitalisasi Pasar", "Market Cap"), uang_ringkas(profil.market_cap)),
        (t("Rasio P/E", "P/E Ratio"), angka(profil.pe_ratio)),
        (t("Imbal Dividen", "Dividend Yield"), persen(profil.dividend_yield)),
        (t("Tertinggi 52 Minggu", "52-Week High"), rupiah(profil.fifty_two_week_high)),
        (t("Terendah 52 Minggu", "52-Week Low"), rupiah(profil.fifty_two_week_low)),
    ],
):
    kolom.metric(label, nilai)

if profil.summary:
    with st.expander(
        t("Profil perusahaan (teks asli Yahoo Finance, berbahasa Inggris)", "Company profile (from Yahoo Finance)")
    ):
        st.write(profil.summary)


# --------------------------------------------------------------------------
# Sinyal gabungan, dipakai tab Prediksi, Ringkasan AI, dan Rekomendasi
# --------------------------------------------------------------------------
def ambil_prediksi():
    """Hasil LSTM, atau None (dengan pesan di layar) kalau tidak bisa dihitung."""
    with st.spinner(
        t(
            "Melatih model prediksi. Untuk saham yang baru dibuka, ini bisa memakan waktu sekitar semenit...",
            "Training the forecast model. For a newly opened stock, this can take about a minute...",
        )
    ):
        try:
            return hitung_prediksi(penutupan)
        except ValueError:
            st.warning(t("Prediksi LSTM belum bisa dibuat.", "The LSTM forecast cannot be made yet.") + f" {PESAN_DATA_KURANG}")
        except PrediksiGagal as error:
            logger.warning("Prediksi LSTM gagal: %s", error)
            st.warning(
                t(
                    "Model prediksi sedang tidak bisa dijalankan. Coba lagi beberapa menit lagi.",
                    "The forecast model cannot run right now. Please try again in a few minutes.",
                )
            )
    return None


def ambil_tren() -> TrendResult | None:
    with st.spinner(t("Melatih model tren...", "Training the trend model...")):
        try:
            return hitung_tren(riwayat)
        except ValueError:
            return None


def buat_rekomendasi(prediksi, tren: TrendResult):
    return generate_recommendation(
        current_price=harga_terakhir,
        rsi_last=float(indikator["rsi"].iloc[-1]),
        macd_hist_last=float(indikator["macd"]["Histogram"].iloc[-1]),
        forecast_last_value=float(prediksi.forecast_values[-1]) if prediksi else None,
        trend=tren,
        risk=risiko,
        forecast_beats_baseline=bool(prediksi and prediksi.beats_baseline),
    )


PESAN_DATA_KURANG = t(
    "Data harga pada rentang ini belum cukup untuk melatih model. "
    "Pilih **Rentang data** yang lebih panjang di menu samping, misalnya 2 tahun.",
    "There is not enough price data in this range to train the model. "
    "Pick a longer **Data range** in the sidebar, for example 2 years.",
)

NAMA_TAB = [
    ("Grafik Harga", "Price Chart"),
    ("Indikator Teknikal", "Technical Indicators"),
    ("Prediksi Harga", "Price Forecast"),
    ("Arah Tren", "Trend Direction"),
    ("Analisis Risiko", "Risk Analysis"),
    ("Ringkasan AI", "AI Summary"),
    ("Rekomendasi", "Recommendation"),
    ("Simulasi Investasi", "Investment Simulation"),
]
# Tab yang sedang dibuka diingat lewat namanya, jadi namanya ikut diganti saat bahasanya diganti.
for nama in NAMA_TAB:
    if st.session_state.get("tab_saham") in nama and st.session_state.tab_saham != t(*nama):
        st.session_state.tab_saham = t(*nama)

# on_change="rerun" membuat tab.open bisa dipakai, jadi model hanya dilatih saat tabnya dibuka.
tab_grafik, tab_indikator, tab_prediksi, tab_tren, tab_risiko, tab_ai, tab_rekomendasi, tab_simulasi = st.tabs(
    [t(*nama) for nama in NAMA_TAB],
    on_change="rerun",
    key="tab_saham",
)

if tab_grafik.open:
    with tab_grafik:
        tampilkan_grafik(candlestick_with_moving_averages(indikator["moving_averages"], kode))
        st.caption(
            t(
                "Harga masa lalu sudah disesuaikan dengan dividen dan stock split, jadi bisa sedikit berbeda "
                "dari harga di aplikasi sekuritas.",
                "Past prices are adjusted for dividends and stock splits, so they may differ slightly from the prices "
                "in your brokerage app.",
            )
        )

if tab_indikator.open:
    with tab_indikator:
        kiri, kanan = st.columns(2)
        with kiri:
            tampilkan_grafik(rsi_chart(indikator["rsi"]))
            tampilkan_grafik(bollinger_chart(penutupan, indikator["bollinger"]))
        with kanan:
            tampilkan_grafik(macd_chart(indikator["macd"]))
            tampilkan_grafik(atr_chart(indikator["atr"]))

if tab_prediksi.open:
    with tab_prediksi:
        st.info(
            t(
                "Prediksi ini dibuat model LSTM yang dilatih hanya dari riwayat harga saham ini. Model tidak tahu "
                "berita, laporan keuangan, atau gejolak pasar.",
                "This forecast comes from an LSTM model trained only on this stock's price history. The model knows "
                "nothing about news, financial reports, or market shocks.",
            )
        )
        prediksi = ambil_prediksi()
        if prediksi:
            tampilkan_grafik(forecast_chart(penutupan.iloc[-90:], prediksi, kode))
            st.caption(
                t(
                    "Libur bursa tidak diperhitungkan, jadi tanggal prediksi bisa bergeser.",
                    "Market holidays are not taken into account, so the forecast dates may shift.",
                )
            )

            st.subheader(t("Seberapa akurat modelnya?", "How accurate is the model?"))
            st.caption(
                t(
                    f"Kesalahan prediksi satu hari ke depan pada {prediksi.n_test_days} hari bursa terakhir yang tidak "
                    "dipakai saat melatih, dibandingkan dengan tebakan sederhana “harga besok = harga hari ini”. "
                    "Makin kecil makin baik.",
                    f"One-day-ahead errors on the last {prediksi.n_test_days} trading days, which were not used for "
                    "training, compared with the simple guess “tomorrow's price = today's price”. Lower is better.",
                )
            )
            vs_tebakan = t("vs tebakan", "vs guess")
            k1, k2, k3, k4 = st.columns(4)
            k1.metric(
                t("MAE (rata-rata meleset)", "MAE (average miss)"),
                rupiah(prediksi.mae, 2),
                f"{rupiah(prediksi.mae - prediksi.baseline_mae, 2, tanda=True)} {vs_tebakan}",
                delta_color="inverse",
            )
            k2.metric(
                "RMSE",
                rupiah(prediksi.rmse, 2),
                f"{rupiah(prediksi.rmse - prediksi.baseline_rmse, 2, tanda=True)} {vs_tebakan}",
                delta_color="inverse",
            )
            k3.metric(
                t("MAPE (meleset dalam persen)", "MAPE (miss in percent)"),
                persen(prediksi.mape),
                f"{angka(prediksi.mape - prediksi.baseline_mape, 2, tanda=True)} {t('poin', 'points')} {vs_tebakan}",
                delta_color="inverse",
            )
            k4.metric(t("Arah naik/turun yang benar", "Correct up/down direction"), persen(prediksi.directional_accuracy, 1))
            if prediksi.beats_baseline:
                st.success(
                    t(
                        "Pada data uji, LSTM lebih baik dari tebakan sederhana.",
                        "On test data, the LSTM did better than the simple guess.",
                    )
                )
            else:
                st.warning(
                    t(
                        "Pada data uji, LSTM **tidak** lebih baik dari tebakan sederhana. Artinya prediksi untuk saham "
                        "ini belum bisa diandalkan, dan tidak dihitung di tab Rekomendasi.",
                        "On test data, the LSTM did **not** do better than the simple guess. The forecast for this stock "
                        "is not reliable yet, and is not counted in the Recommendation tab.",
                    )
                )

            with st.expander(t("Batasan model", "Model limitations")):
                st.markdown(
                    t(
                        """
- **Data yang dipakai:** hanya imbal hasil harian saham ini.
- **Cara diuji:** sekitar 20% hari terakhir disisihkan dan tidak dipakai saat melatih.
  Setelah diuji, model dilatih ulang dengan semua data untuk membuat prediksi.
- **Rentang 90%:** dihitung dari kesalahan model pada data uji, dan makin lebar untuk hari yang makin jauh.
- **Yang tidak terlihat oleh model:** berita, laporan keuangan, kondisi ekonomi, dan sentimen pasar.
                        """,
                        """
- **Data used:** only this stock's daily returns.
- **How it is tested:** about 20% of the most recent days are held out and not used for training.
  After testing, the model is retrained on all data to make the forecast.
- **90% range:** based on the model's errors on test data, and wider for days further ahead.
- **What the model cannot see:** news, financial reports, economic conditions, and market sentiment.
                        """,
                    )
                )

if tab_tren.open:
    with tab_tren:
        tren = ambil_tren()
        if tren is None:
            st.warning(PESAN_DATA_KURANG)
        else:
            st.metric(
                t("Perkiraan arah 5 hari bursa ke depan", "Expected direction over the next 5 trading days"),
                label_tren(tren.predicted_trend),
            )
            st.caption(t("Keyakinan model", "Model confidence") + f": {persen(tren.confidence * 100, 0)}")
            peluang = {label_tren(nama): nilai * 100 for nama, nilai in tren.class_probabilities.items()}
            tampilkan_grafik(percent_bar_chart(peluang, t("Peluang Setiap Arah", "Probability of Each Direction")))
            st.caption(
                t(
                    f"Akurasi pada data uji: {persen(tren.train_accuracy * 100, 1)}. "
                    "“Naik” berarti lebih dari +2%, “Turun” berarti di bawah -2%, dan “Mendatar” di antaranya.",
                    f"Accuracy on test data: {persen(tren.train_accuracy * 100, 1)}. "
                    "“Up” means more than +2%, “Down” means below -2%, and “Sideways” is in between.",
                )
            )

if tab_risiko.open:
    with tab_risiko:
        for kolom, (label, nilai) in zip(
            st.columns(5),
            [
                (t("Imbal Hasil Tahunan", "Annual Return"), persen(risiko.annual_return_pct)),
                (t("Volatilitas Tahunan", "Annual Volatility"), persen(risiko.annual_volatility_pct)),
                (t("Rasio Sharpe", "Sharpe Ratio"), angka(risiko.sharpe_ratio)),
                (t("Penurunan Terdalam", "Maximum Drawdown"), persen(risiko.max_drawdown_pct)),
                (t("Skor Risiko", "Risk Score"), f"{angka(risiko.risk_score, 0)}/100"),
            ],
        ):
            kolom.metric(label, nilai)
        st.progress(min(risiko.risk_score / 100, 1.0))
        st.caption(
            t(
                f"Rentang data: {label_periode(periode).lower()}. Makin tinggi skornya, makin berisiko. "
                "Rasio Sharpe memakai asumsi suku bunga bebas risiko 2% per tahun.",
                f"Data range: {label_periode(periode).lower()}. A higher score means higher risk. "
                "The Sharpe ratio assumes a risk-free rate of 2% per year.",
            )
        )

if tab_ai.open or tab_rekomendasi.open:
    with tab_ai if tab_ai.open else tab_rekomendasi:
        tren = ambil_tren()
        if tren is None:
            st.warning(PESAN_DATA_KURANG)
        else:
            prediksi = ambil_prediksi()
            rekomendasi = buat_rekomendasi(prediksi, tren)

            if tab_ai.open:
                perubahan = None
                if prediksi and prediksi.beats_baseline:
                    perubahan = float((prediksi.forecast_values[-1] - harga_terakhir) / harga_terakhir * 100)
                konteks = SummaryContext(
                    ticker=kode,
                    current_price=harga_tampil,
                    rsi=float(indikator["rsi"].iloc[-1]),
                    macd_signal="naik" if indikator["macd"]["Histogram"].iloc[-1] > 0 else "turun",
                    ma20=float(indikator["moving_averages"]["MA20"].iloc[-1]),
                    ma50=float(indikator["moving_averages"]["MA50"].iloc[-1]),
                    forecast_change_pct=perubahan,
                    trend=tren.predicted_trend,
                    risk_score=risiko.risk_score,
                    volatility_pct=risiko.annual_volatility_pct,
                    recommendation=rekomendasi.action,
                    bahasa=bahasa(),
                )
                with st.spinner(t("Menulis ringkasan...", "Writing the summary...")):
                    ringkasan = buat_ringkasan(konteks)
                if ringkasan.source != "template":
                    st.caption(
                        t(
                            f"Ditulis oleh {ringkasan.source} dari angka yang dihitung aplikasi ini.",
                            f"Written by {ringkasan.source} from numbers calculated by this app.",
                        )
                    )
                elif ringkasan.failed:
                    st.warning(
                        t(
                            f"Layanan AI ({', '.join(ringkasan.failed)}) sedang tidak bisa dipakai. "
                            "Teks di bawah ini **ringkasan template**, bukan tulisan AI.",
                            f"The AI service ({', '.join(ringkasan.failed)}) is unavailable right now. "
                            "The text below is a **template summary**, not written by AI.",
                        )
                    )
                else:
                    st.info(
                        t(
                            "Teks di bawah ini **ringkasan template**, bukan tulisan AI, karena layanan AI tidak "
                            "diaktifkan.",
                            "The text below is a **template summary**, not written by AI, because no AI service is "
                            "enabled.",
                        )
                    )
                st.markdown(f"> {ringkasan.text}")
            else:
                warna = {"BELI": "green", "TAHAN": "orange", "JUAL": "red"}[rekomendasi.action]
                st.markdown(f"## :{warna}[{label_rekomendasi(rekomendasi.action)}]")
                st.markdown(
                    t(
                        f"Skor **{angka(rekomendasi.score, 1, tanda=True)}** dari rentang -{SKOR_MAKSIMAL} sampai "
                        f"+{SKOR_MAKSIMAL}. BELI mulai dari +20, JUAL mulai dari -20, dan di antaranya TAHAN.",
                        f"Score **{angka(rekomendasi.score, 1, tanda=True)}** on a scale from -{SKOR_MAKSIMAL} to "
                        f"+{SKOR_MAKSIMAL}. BUY starts at +20, SELL starts at -20, and HOLD is in between.",
                    )
                )
                st.write(t("**Alasannya:**", "**Reasons:**"))
                for alasan in rekomendasi.reasons:
                    st.markdown(f"- {alasan}")
                st.caption(
                    t(
                        "Rekomendasi ini hasil rumus sederhana dari data historis. Bukan nasihat investasi.",
                        "This recommendation comes from a simple formula on historical data. Not financial advice.",
                    )
                )

# Selalu dijalankan supaya isian tidak hilang saat pindah tab. Data baru diambil saat tombolnya diklik.
with tab_simulasi:
    hari_ini = date.today()
    st.subheader(t(f"Kalau dulu beli {kode}", f"What if you had bought {kode}?"))
    awal_data = riwayat.index[0].date()
    tanggal_awal = max(awal_data, hari_ini - timedelta(days=365))
    k1, k2 = st.columns(2)
    modal = k1.number_input(
        t("Modal (Rp)", "Amount invested (Rp)"), min_value=10_000, value=10_000_000, step=1_000_000, key="modal"
    )
    tanggal_beli = k2.date_input(
        t("Tanggal beli", "Purchase date"),
        value=tanggal_awal,
        min_value=awal_data,
        max_value=hari_ini,
        format="DD/MM/YYYY",
        key=f"tanggal_beli_{kode}_{periode}",
    )
    st.caption(t("Modal", "Amount invested") + f": {rupiah(modal)}")

    if st.button(t("Hitung simulasi", "Run simulation")):
        try:
            hasil = simulate_investment(riwayat, kode, modal, tanggal_beli)
        except ValueError as error:
            st.warning(str(error))
        else:
            k1, k2, k3 = st.columns(3)
            k1.metric(t("Nilai Sekarang", "Current Value"), rupiah(hasil.current_value))
            k2.metric(t("Untung / Rugi", "Profit / Loss"), rupiah(hasil.profit_loss), persen(hasil.return_pct, tanda=True))
            k3.metric(
                t("Jumlah Saham", "Number of Shares"), f"{angka(hasil.shares_purchased)} " + t("lembar", "shares")
            )
            st.caption(
                t("Dihitung dari harga penutupan", "Calculated from the closing price on")
                + f" {tanggal(hasil.purchase_date)}."
            )

    st.divider()
    st.subheader(t("Bandingkan beberapa saham", "Compare several stocks"))
    kode_banding = st.multiselect(
        t("Kode saham", "Stock codes"),
        options=list(SAHAM_POPULER),
        default=["BBCA", "TLKM", "ASII"],
        format_func=label_saham,
        accept_new_options=True,
        max_selections=8,
        placeholder=t("Pilih atau ketik kode", "Pick or type a code"),
        key="kode_banding",
    )
    k1, k2 = st.columns(2)
    modal_banding = k1.number_input(
        t("Modal per saham (Rp)", "Amount per stock (Rp)"),
        min_value=10_000,
        value=10_000_000,
        step=1_000_000,
        key="modal_banding",
    )
    tanggal_banding = k2.date_input(
        t("Tanggal beli", "Purchase date"),
        value=hari_ini - timedelta(days=365),
        min_value=date(2000, 1, 1),
        max_value=hari_ini,
        format="DD/MM/YYYY",
        key="tanggal_banding",
    )
    st.caption(t("Modal per saham", "Amount per stock") + f": {rupiah(modal_banding)}")

    if st.button(t("Bandingkan", "Compare")):
        daftar_hasil = []
        sudah = set()
        with st.spinner(t("Mengambil data...", "Loading data...")):
            for teks in kode_banding:
                try:
                    k = normalisasi_kode(teks)
                    if k in sudah:
                        continue
                    sudah.add(k)
                    # Data diambil sejak tanggal beli, tidak bergantung pada rentang di menu samping.
                    data = ambil_harga_sejak(simbol_yahoo(k), tanggal_banding)
                    daftar_hasil.append(simulate_investment(data, k, modal_banding, tanggal_banding))
                except (DataTidakDitemukan, GagalMengambilData) as error:
                    st.warning(pesan_gagal(k, error))
                except ValueError as error:
                    st.warning(f"{label_saham(teks)}: {error}")

        if daftar_hasil:
            tabel = compare_scenarios(daftar_hasil)
            imbal_hasil = t("Imbal Hasil (%)", "Return (%)")
            st.dataframe(
                tabel.style.format(
                    {
                        t("Tanggal Beli", "Purchase Date"): tanggal,
                        t("Lembar Saham", "Shares"): angka,
                        imbal_hasil: lambda v: angka(v, 2, tanda=True),
                        **{kolom: lambda v: angka(v, 0) for kolom in tabel.columns if "(Rp)" in kolom},
                    }
                ),
                hide_index=True,
            )
            tampilkan_grafik(
                percent_bar_chart(
                    dict(zip(tabel[t("Kode", "Code")], tabel[imbal_hasil])), t("Imbal Hasil", "Return")
                )
            )
        elif not kode_banding:
            st.info(t("Pilih minimal satu saham dulu.", "Pick at least one stock first."))

    st.caption(
        t(
            "Simulasi memakai harga yang sudah disesuaikan dengan dividen dan stock split, belum termasuk biaya "
            "transaksi dan pajak. Pembelian asli di BEI memakai satuan lot (1 lot = 100 lembar).",
            "The simulation uses prices adjusted for dividends and stock splits, and excludes transaction fees and "
            "taxes. Real purchases on the IDX are made in lots (1 lot = 100 shares).",
        )
    )
