"""Login Google dan koneksi database untuk halaman situs. Tanpa pengaturannya, situs tetap jalan tanpa login."""

from __future__ import annotations

import os
from dataclasses import dataclass

import streamlit as st
from sqlalchemy import Engine

from utils.database import buka_database


@dataclass(frozen=True)
class Pengguna:
    id: str
    email: str


def baca_kunci(nama: str) -> str | None:
    """Kunci dari st.secrets, lalu environment. None kalau tidak diatur."""
    try:
        nilai = st.secrets.get(nama)
    except Exception:  # berkas secrets tidak ada atau rusak: aplikasi tetap jalan
        nilai = None
    return nilai or os.getenv(nama) or None


def login_tersedia() -> bool:
    return bool(baca_kunci("auth") and baca_kunci("DATABASE_URL"))


def pengguna() -> Pengguna | None:
    """Pengguna yang sedang login, atau None."""
    if not login_tersedia() or not st.user.get("is_logged_in"):
        return None
    # Hanya email yang sudah dipastikan Google, supaya orang tidak bisa memakai email orang lain.
    if not (st.user.get("sub") and st.user.get("email") and st.user.get("email_verified") is True):
        return None
    return Pengguna(str(st.user["sub"]), str(st.user["email"]))


# Koneksi yang gagal tidak ikut tersimpan, jadi dicoba lagi pada permintaan berikutnya.
@st.cache_resource(show_spinner=False)
def _mesin(url: str) -> Engine:
    return buka_database(url)


def database() -> Engine:
    """Raises DatabaseGagal kalau tidak bisa dihubungi."""
    return _mesin(baca_kunci("DATABASE_URL"))
