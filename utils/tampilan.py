"""Bagian Streamlit yang dipakai bersama: disclaimer, menu, dan cache data."""

from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from utils.akun import pengguna
from utils.bahasa import bahasa, t
from utils.charts import PLOTLY_CONFIG
from utils.data_loader import CompanyProfile, DataLoader
from utils.pantauan import muat_akun, muat_dari_browser, pilihan_bahasa, tampilkan_notifikasi, terapkan_bahasa

SATU_JAM = 3600
PERIODE = {
    "6mo": ("6 bulan", "6 months"),
    "1y": ("1 tahun", "1 year"),
    "2y": ("2 tahun", "2 years"),
    "5y": ("5 tahun", "5 years"),
    "max": ("Semua data", "All data"),
}

load_dotenv(".env.local")
load_dotenv()  # .env untuk pemakaian lokal; tidak menimpa environment yang sudah ada


def label_periode(kode: str) -> str:
    return t(*PERIODE[kode])


def pilih_periode(nama: str) -> str:
    """Kotak pilih rentang data. Pilihannya tetap sama saat bahasanya diganti."""
    # Browser menyimpan tulisan pilihannya ("2 tahun"), jadi tiap bahasa butuh kotak sendiri.
    kunci = f"{nama}_{bahasa()}"
    st.session_state.setdefault(kunci, st.session_state.get(nama, "2y"))
    st.session_state[nama] = st.selectbox(
        t("Rentang data", "Data range"), options=list(PERIODE), format_func=label_periode, key=kunci
    )
    return st.session_state[nama]


def pesan_gangguan() -> str:
    return t(
        "Data harga sedang tidak bisa diambil dari Yahoo Finance. Biasanya ini hanya sementara. "
        "Coba lagi beberapa menit lagi.",
        "Price data cannot be loaded from Yahoo Finance right now. This is usually temporary. "
        "Please try again in a few minutes.",
    )


def siapkan_halaman(judul: tuple[str, str], ikon: str) -> None:
    """
    Bahasa, judul tab browser, menu samping, disclaimer, dan notifikasi. Panggil di awal SETIAP halaman.

    `judul` berisi teks Indonesia dan Inggris.
    """
    terapkan_bahasa()
    with st.sidebar:
        muat_dari_browser()  # paling awal, karena bahasa yang tersimpan menentukan teks di bawahnya
    muat_akun()
    st.set_page_config(page_title=t(*judul), page_icon=ikon, layout="wide")
    # Menu bawaan memakai nama berkas ("app"), jadi dimatikan di .streamlit/config.toml.
    st.sidebar.page_link("app.py", label=t("Saham Indonesia", "Indonesian Stocks"), icon="📈")
    st.sidebar.page_link("pages/saham_saya.py", label=t("Saham Saya", "My Stocks"), icon="🔔")
    st.sidebar.page_link("pages/bitcoin.py", label="Bitcoin", icon="🪙")
    with st.sidebar:
        pilihan_bahasa()
        if orang := pengguna():
            st.text(t("Masuk sebagai", "Signed in as") + f" {orang.email}")  # st.text: alamatnya tidak berubah menjadi tautan
            st.button(t("Keluar", "Sign out"), on_click=st.logout)
    st.sidebar.divider()
    st.warning(
        t(
            "**Bukan nasihat investasi.** Semua angka, prediksi, dan rekomendasi dihitung otomatis dari data "
            "historis untuk tujuan edukasi, dan bisa salah. Keputusan investasi sepenuhnya tanggung jawabmu.",
            "**Not financial advice.** All figures, forecasts, and recommendations are calculated automatically from "
            "historical data for educational purposes, and can be wrong. Investment decisions are your own responsibility.",
        ),
        icon="⚠️",
    )
    tampilkan_notifikasi()


def tampilkan_grafik(fig) -> None:
    # theme=None supaya warna dan format angka dari utils/charts.py tidak ditimpa Streamlit.
    st.plotly_chart(fig, theme=None, config=PLOTLY_CONFIG)


# Error tidak ikut tersimpan di cache, jadi percobaan berikutnya mengambil data baru.
@st.cache_data(ttl=SATU_JAM, max_entries=200, show_spinner=False)
def ambil_harga(simbol: str, periode: str) -> pd.DataFrame:
    return DataLoader(simbol).fetch_history(period=periode)


@st.cache_data(ttl=SATU_JAM, max_entries=200, show_spinner=False)
def ambil_harga_sejak(simbol: str, mulai: date) -> pd.DataFrame:
    return DataLoader(simbol).fetch_history(start=mulai)


@st.cache_data(ttl=SATU_JAM, max_entries=200, show_spinner=False)
def ambil_profil(simbol: str) -> CompanyProfile:
    return DataLoader(simbol).fetch_profile()
