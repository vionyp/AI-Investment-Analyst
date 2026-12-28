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
from utils.recommendation import SKOR_MAKSIMAL, generate_recommendation
from utils.risk import analyze_risk
from utils.saham_idx import SAHAM_POPULER, SEKTOR, label_saham, normalisasi_kode, simbol_yahoo
from utils.tampilan import (
    PERIODE,
    PESAN_GANGGUAN,
    SATU_JAM,
    ambil_harga,
    ambil_harga_sejak,
    ambil_profil,
    siapkan_halaman,
    tampilkan_grafik,
)
from utils.trend_classifier import TrendClassifier, TrendResult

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
        return (
            f"Data saham **{kode}** tidak ditemukan. Periksa lagi kodenya. "
            "Bisa juga saham ini baru tercatat atau sudah tidak diperdagangkan di BEI."
        )
    return PESAN_GANGGUAN


# --------------------------------------------------------------------------
# Menu samping
# --------------------------------------------------------------------------
siapkan_halaman("Analis Saham Indonesia", "📈")

with st.sidebar.form("pilih_saham"):
    pilihan = st.selectbox(
        "Kode saham",
        options=list(SAHAM_POPULER),
        format_func=label_saham,
        accept_new_options=True,
        placeholder="Pilih atau ketik kode",
        help="Pilih dari daftar, atau ketik kode saham BEI lain lalu tekan Enter. Contoh: BBCA.",
    )
    periode = st.selectbox("Rentang data", options=list(PERIODE), index=2, format_func=PERIODE.get)
    if st.form_submit_button("Analisis", type="primary", width="stretch"):
        st.session_state.analisis = (pilihan, periode)

if "analisis" not in st.session_state:
    st.title("📈 Analis Saham Indonesia")
    st.markdown(
        """
Lihat grafik, indikator teknikal, prediksi jangka pendek, dan risiko saham
Bursa Efek Indonesia di satu tempat.

**Cara pakai:** pilih atau ketik kode saham di menu samping (misalnya BBCA, TLKM, atau ASII),
lalu klik **Analisis**. Di HP, buka menu samping lewat tombol **»** di kiri atas.
        """
    )
    if pengguna():  # setelah login, Streamlit selalu kembali ke halaman ini
        st.page_link("pages/saham_saya.py", label="Lanjut ke Saham Saya untuk mengatur notifikasi", icon="🔔")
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
with st.spinner(f"Mengambil data {kode}..."):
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
        f"Data harga **{kode}** baru {len(riwayat)} hari bursa, belum cukup untuk dianalisis "
        f"(minimal {MIN_HARI}). Coba rentang data yang lebih panjang, atau pilih saham lain."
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
    f"Sektor: {SEKTOR.get(profil.sector, KOSONG)} · Data sampai {tanggal(riwayat.index[-1])} · "
    "Sumber: Yahoo Finance, bisa terlambat"
)

for kolom, (label, nilai) in zip(
    st.columns(3) + st.columns(3),  # dua baris, supaya angkanya tidak terpotong
    [
        ("Harga", rupiah(harga_tampil)),
        ("Kapitalisasi Pasar", uang_ringkas(profil.market_cap)),
        ("Rasio P/E", angka(profil.pe_ratio)),
        ("Imbal Dividen", persen(profil.dividend_yield)),
        ("Tertinggi 52 Minggu", rupiah(profil.fifty_two_week_high)),
        ("Terendah 52 Minggu", rupiah(profil.fifty_two_week_low)),
    ],
):
    kolom.metric(label, nilai)

if profil.summary:
    with st.expander("Profil perusahaan (teks asli Yahoo Finance, berbahasa Inggris)"):
        st.write(profil.summary)


# --------------------------------------------------------------------------
# Sinyal gabungan, dipakai tab Prediksi, Ringkasan AI, dan Rekomendasi
# --------------------------------------------------------------------------
def ambil_prediksi():
    """Hasil LSTM, atau None (dengan pesan di layar) kalau tidak bisa dihitung."""
    with st.spinner("Melatih model prediksi. Untuk saham yang baru dibuka, ini bisa memakan waktu sekitar semenit..."):
        try:
            return hitung_prediksi(penutupan)
        except ValueError:
            st.warning(f"Prediksi LSTM belum bisa dibuat. {PESAN_DATA_KURANG}")
        except PrediksiGagal as error:
            logger.warning("Prediksi LSTM gagal: %s", error)
            st.warning("Model prediksi sedang tidak bisa dijalankan. Coba lagi beberapa menit lagi.")
    return None


def ambil_tren() -> TrendResult | None:
    with st.spinner("Melatih model tren..."):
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


PESAN_DATA_KURANG = (
    "Data harga pada rentang ini belum cukup untuk melatih model. "
    "Pilih **Rentang data** yang lebih panjang di menu samping, misalnya 2 tahun."
)

# on_change="rerun" membuat tab.open bisa dipakai, jadi model hanya dilatih saat tabnya dibuka.
tab_grafik, tab_indikator, tab_prediksi, tab_tren, tab_risiko, tab_ai, tab_rekomendasi, tab_simulasi = st.tabs(
    [
        "Grafik Harga",
        "Indikator Teknikal",
        "Prediksi Harga",
        "Arah Tren",
        "Analisis Risiko",
        "Ringkasan AI",
        "Rekomendasi",
        "Simulasi Investasi",
    ],
    on_change="rerun",
    key="tab_saham",
)

if tab_grafik.open:
    with tab_grafik:
        tampilkan_grafik(candlestick_with_moving_averages(indikator["moving_averages"], kode))
        st.caption(
            "Harga masa lalu sudah disesuaikan dengan dividen dan stock split, jadi bisa sedikit berbeda "
            "dari harga di aplikasi sekuritas."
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
            "Prediksi ini dibuat model LSTM yang dilatih hanya dari riwayat harga saham ini. Model tidak tahu "
            "berita, laporan keuangan, atau gejolak pasar."
        )
        prediksi = ambil_prediksi()
        if prediksi:
            tampilkan_grafik(forecast_chart(penutupan.iloc[-90:], prediksi, kode))
            st.caption("Libur bursa tidak diperhitungkan, jadi tanggal prediksi bisa bergeser.")

            st.subheader("Seberapa akurat modelnya?")
            st.caption(
                f"Kesalahan prediksi satu hari ke depan pada {prediksi.n_test_days} hari bursa terakhir yang tidak "
                "dipakai saat melatih, dibandingkan dengan tebakan sederhana “harga besok = harga hari ini”. "
                "Makin kecil makin baik."
            )
            k1, k2, k3, k4 = st.columns(4)
            k1.metric(
                "MAE (rata-rata meleset)",
                rupiah(prediksi.mae, 2),
                f"{rupiah(prediksi.mae - prediksi.baseline_mae, 2, tanda=True)} vs tebakan",
                delta_color="inverse",
            )
            k2.metric(
                "RMSE",
                rupiah(prediksi.rmse, 2),
                f"{rupiah(prediksi.rmse - prediksi.baseline_rmse, 2, tanda=True)} vs tebakan",
                delta_color="inverse",
            )
            k3.metric(
                "MAPE (meleset dalam persen)",
                persen(prediksi.mape),
                f"{angka(prediksi.mape - prediksi.baseline_mape, 2, tanda=True)} poin vs tebakan",
                delta_color="inverse",
            )
            k4.metric("Arah naik/turun yang benar", persen(prediksi.directional_accuracy, 1))
            if prediksi.beats_baseline:
                st.success("Pada data uji, LSTM lebih baik dari tebakan sederhana.")
            else:
                st.warning(
                    "Pada data uji, LSTM **tidak** lebih baik dari tebakan sederhana. Artinya prediksi untuk saham "
                    "ini belum bisa diandalkan, dan tidak dihitung di tab Rekomendasi."
                )

            with st.expander("Batasan model"):
                st.markdown(
                    """
- **Data yang dipakai:** hanya imbal hasil harian saham ini.
- **Cara diuji:** sekitar 20% hari terakhir disisihkan dan tidak dipakai saat melatih.
  Setelah diuji, model dilatih ulang dengan semua data untuk membuat prediksi.
- **Rentang 90%:** dihitung dari kesalahan model pada data uji, dan makin lebar untuk hari yang makin jauh.
- **Yang tidak terlihat oleh model:** berita, laporan keuangan, kondisi ekonomi, dan sentimen pasar.
                    """
                )

if tab_tren.open:
    with tab_tren:
        tren = ambil_tren()
        if tren is None:
            st.warning(PESAN_DATA_KURANG)
        else:
            st.metric("Perkiraan arah 5 hari bursa ke depan", tren.predicted_trend)
            st.caption(f"Keyakinan model: {persen(tren.confidence * 100, 0)}")
            peluang = {nama: nilai * 100 for nama, nilai in tren.class_probabilities.items()}
            tampilkan_grafik(percent_bar_chart(peluang, "Peluang Setiap Arah"))
            st.caption(
                f"Akurasi pada data uji: {persen(tren.train_accuracy * 100, 1)}. "
                "“Naik” berarti lebih dari +2%, “Turun” berarti di bawah -2%, dan “Mendatar” di antaranya."
            )

if tab_risiko.open:
    with tab_risiko:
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
            f"Rentang data: {PERIODE[periode].lower()}. Makin tinggi skornya, makin berisiko. "
            "Rasio Sharpe memakai asumsi suku bunga bebas risiko 2% per tahun."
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
                )
                with st.spinner("Menulis ringkasan..."):
                    ringkasan = buat_ringkasan(konteks)
                if ringkasan.source != "template":
                    st.caption(f"Ditulis oleh {ringkasan.source} dari angka yang dihitung aplikasi ini.")
                elif ringkasan.failed:
                    st.warning(
                        f"Layanan AI ({', '.join(ringkasan.failed)}) sedang tidak bisa dipakai. "
                        "Teks di bawah ini **ringkasan template**, bukan tulisan AI."
                    )
                else:
                    st.info("Teks di bawah ini **ringkasan template**, bukan tulisan AI, karena layanan AI tidak diaktifkan.")
                st.markdown(f"> {ringkasan.text}")
            else:
                warna = {"BELI": "green", "TAHAN": "orange", "JUAL": "red"}[rekomendasi.action]
                st.markdown(f"## :{warna}[{rekomendasi.action}]")
                st.markdown(
                    f"Skor **{angka(rekomendasi.score, 1, tanda=True)}** dari rentang -{SKOR_MAKSIMAL} sampai "
                    f"+{SKOR_MAKSIMAL}. BELI mulai dari +20, JUAL mulai dari -20, dan di antaranya TAHAN."
                )
                st.write("**Alasannya:**")
                for alasan in rekomendasi.reasons:
                    st.markdown(f"- {alasan}")
                st.caption("Rekomendasi ini hasil rumus sederhana dari data historis. Bukan nasihat investasi.")

# Selalu dijalankan supaya isian tidak hilang saat pindah tab. Data baru diambil saat tombolnya diklik.
with tab_simulasi:
    hari_ini = date.today()
    st.subheader(f"Kalau dulu beli {kode}")
    awal_data = riwayat.index[0].date()
    tanggal_awal = max(awal_data, hari_ini - timedelta(days=365))
    k1, k2 = st.columns(2)
    modal = k1.number_input("Modal (Rp)", min_value=10_000, value=10_000_000, step=1_000_000, key="modal")
    tanggal_beli = k2.date_input(
        "Tanggal beli",
        value=tanggal_awal,
        min_value=awal_data,
        max_value=hari_ini,
        format="DD/MM/YYYY",
        key=f"tanggal_beli_{kode}_{periode}",
    )
    st.caption(f"Modal: {rupiah(modal)}")

    if st.button("Hitung simulasi"):
        try:
            hasil = simulate_investment(riwayat, kode, modal, tanggal_beli)
        except ValueError as error:
            st.warning(str(error))
        else:
            k1, k2, k3 = st.columns(3)
            k1.metric("Nilai Sekarang", rupiah(hasil.current_value))
            k2.metric("Untung / Rugi", rupiah(hasil.profit_loss), persen(hasil.return_pct, tanda=True))
            k3.metric("Jumlah Saham", f"{angka(hasil.shares_purchased)} lembar")
            st.caption(f"Dihitung dari harga penutupan {tanggal(hasil.purchase_date)}.")

    st.divider()
    st.subheader("Bandingkan beberapa saham")
    kode_banding = st.multiselect(
        "Kode saham",
        options=list(SAHAM_POPULER),
        default=["BBCA", "TLKM", "ASII"],
        format_func=label_saham,
        accept_new_options=True,
        max_selections=8,
        placeholder="Pilih atau ketik kode",
        key="kode_banding",
    )
    k1, k2 = st.columns(2)
    modal_banding = k1.number_input(
        "Modal per saham (Rp)", min_value=10_000, value=10_000_000, step=1_000_000, key="modal_banding"
    )
    tanggal_banding = k2.date_input(
        "Tanggal beli",
        value=hari_ini - timedelta(days=365),
        min_value=date(2000, 1, 1),
        max_value=hari_ini,
        format="DD/MM/YYYY",
        key="tanggal_banding",
    )
    st.caption(f"Modal per saham: {rupiah(modal_banding)}")

    if st.button("Bandingkan"):
        daftar_hasil = []
        sudah = set()
        with st.spinner("Mengambil data..."):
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
            st.dataframe(
                tabel.style.format(
                    {
                        "Tanggal Beli": tanggal,
                        "Lembar Saham": angka,
                        "Imbal Hasil (%)": lambda v: angka(v, 2, tanda=True),
                        **{kolom: lambda v: angka(v, 0) for kolom in tabel.columns if "(Rp)" in kolom},
                    }
                ),
                hide_index=True,
            )
            tampilkan_grafik(percent_bar_chart(dict(zip(tabel["Kode"], tabel["Imbal Hasil (%)"])), "Imbal Hasil"))
        elif not kode_banding:
            st.info("Pilih minimal satu saham dulu.")

    st.caption(
        "Simulasi memakai harga yang sudah disesuaikan dengan dividen dan stock split, belum termasuk biaya "
        "transaksi dan pajak. Pembelian asli di BEI memakai satuan lot (1 lot = 100 lembar)."
    )
