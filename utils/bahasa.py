"""
Bahasa tampilan: Indonesia (bawaan) atau Inggris.

Setiap teks ditulis berpasangan di tempat dipakainya: t("Harga", "Price").
Modul ini tidak bergantung pada Streamlit.
"""

from __future__ import annotations

from contextvars import ContextVar

BAHASA = {"id": "Indonesia", "en": "English"}
BAWAAN = "id"

# Terpisah untuk setiap pengunjung, karena Streamlit menjalankan halaman mereka di thread masing-masing.
_aktif: ContextVar[str] = ContextVar("bahasa", default=BAWAAN)


def atur_bahasa(kode: str | None) -> None:
    _aktif.set(kode if kode in BAHASA else BAWAAN)


def bahasa() -> str:
    return _aktif.get()


def t(indonesia: str, inggris: str) -> str:
    return inggris if bahasa() == "en" else indonesia
