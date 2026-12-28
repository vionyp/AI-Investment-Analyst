"""Bagian Streamlit yang dipakai bersama: disclaimer, menu, dan cache data."""

from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from utils.akun import pengguna
from utils.charts import PLOTLY_CONFIG
from utils.data_loader import CompanyProfile, DataLoader
from utils.pantauan import muat_akun, muat_dari_browser, tampilkan_notifikasi

SATU_JAM = 3600
PERIODE = {"6mo": "6 bulan", "1y": "1 tahun", "2y": "2 tahun", "5y": "5 tahun", "max": "Semua data"}

PESAN_GANGGUAN = (
    "Data harga sedang tidak bisa diambil dari Yahoo Finance. Biasanya ini hanya sementara. "
    "Coba lagi beberapa menit lagi."
)

load_dotenv()  # .env untuk pemakaian lokal; tidak menimpa environment yang sudah ada


def siapkan_halaman(judul: str, ikon: str) -> None:
    """Judul tab browser, menu samping, disclaimer, dan notifikasi. Panggil di awal SETIAP halaman."""
    st.set_page_config(page_title=judul, page_icon=ikon, layout="wide")
    # Menu bawaan memakai nama berkas ("app"), jadi dimatikan di .streamlit/config.toml.
    st.sidebar.page_link("app.py", label="Saham Indonesia", icon="📈")
    st.sidebar.page_link("pages/saham_saya.py", label="Saham Saya", icon="🔔")
    st.sidebar.page_link("pages/bitcoin.py", label="Bitcoin", icon="🪙")
    with st.sidebar:
        muat_dari_browser()
        if orang := pengguna():
            muat_akun()
            st.text(f"Masuk sebagai {orang.email}")  # st.text: alamatnya tidak berubah menjadi tautan
            st.button("Keluar", on_click=st.logout)
    st.sidebar.divider()
    st.warning(
        "**Bukan nasihat investasi.** Semua angka, prediksi, dan rekomendasi dihitung otomatis dari data "
        "historis untuk tujuan edukasi, dan bisa salah. Keputusan investasi sepenuhnya tanggung jawabmu.",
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
