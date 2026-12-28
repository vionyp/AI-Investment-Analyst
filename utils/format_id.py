"""Format angka, uang, dan tanggal sesuai bahasa: 1.234,50 (Indonesia) atau 1,234.50 (Inggris)."""

from __future__ import annotations

import math
from datetime import date

from utils.bahasa import bahasa, t

KOSONG = "–"
_BULAN = {
    "id": ("Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"),
    "en": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
}


def _tidak_ada(nilai) -> bool:
    return nilai is None or not math.isfinite(nilai)


def angka(nilai, desimal: int = 2, tanda: bool = False) -> str:
    """1234.5 -> '1.234,50'. `tanda=True` menulis + di depan angka positif."""
    if _tidak_ada(nilai):
        return KOSONG
    teks = f"{nilai:{'+' if tanda else ''},.{desimal}f}"
    if bahasa() == "en":
        return teks
    return teks.replace(",", "_").replace(".", ",").replace("_", ".")


def persen(nilai, desimal: int = 2, tanda: bool = False) -> str:
    """12.5 -> '12,50%'. Nilainya sudah dalam persen, bukan pecahan."""
    return KOSONG if _tidak_ada(nilai) else angka(nilai, desimal, tanda) + "%"


def uang(nilai, simbol: str = "Rp", desimal: int = 0, tanda: bool = False) -> str:
    """5950 -> 'Rp5.950'; -5950 -> '-Rp5.950'."""
    if _tidak_ada(nilai):
        return KOSONG
    isi = angka(abs(nilai), desimal)
    awalan = "-" if nilai < 0 else "+" if tanda else ""
    return f"{awalan}{simbol}{isi}"


def rupiah(nilai, desimal: int = 0, tanda: bool = False) -> str:
    return uang(nilai, "Rp", desimal, tanda)


def uang_ringkas(nilai, simbol: str = "Rp") -> str:
    """731113626533888 -> 'Rp731,11 triliun'."""
    if _tidak_ada(nilai):
        return KOSONG
    for satuan, batas in ((t("triliun", "trillion"), 1e12), (t("miliar", "billion"), 1e9), (t("juta", "million"), 1e6)):
        if abs(nilai) >= batas:
            return f"{uang(nilai / batas, simbol, 2)} {satuan}"
    return uang(nilai, simbol)


def tanggal(nilai: date) -> str:
    """date(2026, 12, 5) -> '5 Des 2026'."""
    return f"{nilai.day} {_BULAN[bahasa()][nilai.month - 1]} {nilai.year}"
