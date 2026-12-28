"""
Aturan notifikasi harga. Dipakai halaman situs dan pengecek email (`cek_harga.py`).

Modul ini tidak bergantung pada Streamlit.
"""

from __future__ import annotations

import json
import math
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass

import pandas as pd

from utils.bahasa import t
from utils.data_loader import DataLoader, DataTidakDitemukan, GagalMengambilData
from utils.format_id import angka, persen, rupiah
from utils.indicators import compute_bollinger_bands, compute_rsi
from utils.saham_idx import normalisasi_kode, simbol_yahoo

MAKS_SAHAM = 20
BATAS_UNTUNG = 15.0  # persen di atas harga beli, dipakai kalau target jual kosong
BATAS_RUGI = 7.0  # persen di bawah harga beli
RSI_RENDAH, RSI_TINGGI = 35, 70
HARI_MINIMAL = 20


@dataclass(frozen=True)
class SahamSaya:
    kode: str
    harga_beli: float | None = None
    target_beli: float | None = None
    target_jual: float | None = None


@dataclass(frozen=True)
class Sinyal:
    kode: str
    jenis: str
    pesan: str
    utama: bool  # True: dari harga beli/target pengguna. False: info statistik saja.


def _harga(nilai) -> float | None:
    """Angka positif, atau None kalau kosong."""
    if nilai is None or nilai == "" or (isinstance(nilai, float) and math.isnan(nilai)):
        return None
    harga = float(nilai)
    if not (math.isfinite(harga) and harga > 0):
        raise ValueError(t("Harga harus lebih besar dari 0.", "Prices must be greater than 0."))
    return harga


def rapikan_daftar(baris: list[dict]) -> list[SahamSaya]:
    """
    Periksa dan rapikan isi daftar. Baris tanpa kode dilewati.

    Raises:
        ValueError: dengan pesan yang bisa langsung ditampilkan.
    """
    daftar: dict[str, SahamSaya] = {}
    for isi in baris:
        if not isi.get("kode"):
            if any(isi.get(k) for k in ("harga_beli", "target_beli", "target_jual")):
                raise ValueError(
                    t("Ada baris yang belum diisi kode sahamnya.", "A row is missing its stock code.")
                )
            continue
        kode = normalisasi_kode(str(isi["kode"]))
        if kode in daftar:
            raise ValueError(
                t(f"{kode} tertulis dua kali. Gabungkan menjadi satu baris.", f"{kode} is listed twice. Merge it into one row.")
            )
        try:
            saham = SahamSaya(kode, *(_harga(isi.get(k)) for k in ("harga_beli", "target_beli", "target_jual")))
        except (TypeError, ValueError):
            raise ValueError(
                t(f"Harga {kode} harus berupa angka lebih besar dari 0.", f"{kode} prices must be numbers greater than 0.")
            ) from None
        if saham.target_beli and saham.target_jual and saham.target_beli >= saham.target_jual:
            raise ValueError(
                t(
                    f"Target beli {kode} harus lebih rendah dari target jualnya.",
                    f"The buy target for {kode} must be lower than its sell target.",
                )
            )
        daftar[kode] = saham
    if len(daftar) > MAKS_SAHAM:
        raise ValueError(t(f"Maksimal {MAKS_SAHAM} saham.", f"The maximum is {MAKS_SAHAM} stocks."))
    return list(daftar.values())


def ke_json(daftar: list[SahamSaya]) -> str:
    return json.dumps([{k: v for k, v in asdict(s).items() if v is not None} for s in daftar])


def dari_json(teks: str) -> list[SahamSaya]:
    """Raises ValueError kalau isinya rusak."""
    isi = json.loads(teks)
    if not isinstance(isi, list) or not all(isinstance(b, dict) for b in isi):
        raise ValueError("Format daftar saham salah.")
    return rapikan_daftar(isi)


def ambil_penutupan(kode_kode: tuple[str, ...]) -> dict[str, pd.Series | None]:
    """Harga penutupan 6 bulan per saham. None kalau datanya tidak bisa diambil."""

    def satu(kode: str) -> pd.Series | None:
        try:
            return DataLoader(simbol_yahoo(kode)).fetch_history(period="6mo")["Close"]
        except (DataTidakDitemukan, GagalMengambilData):
            return None

    if not kode_kode:
        return {}
    with ThreadPoolExecutor(max_workers=4) as pekerja:
        return dict(zip(kode_kode, pekerja.map(satu, kode_kode)))


def cek_sinyal(saham: SahamSaya, penutupan: pd.Series) -> list[Sinyal]:
    """Semua sinyal yang sedang aktif untuk satu saham."""
    harga = float(penutupan.iloc[-1])
    awal = t(f"{saham.kode} sekarang {rupiah(harga)}", f"{saham.kode} is now {rupiah(harga)}")
    hasil = []

    def tambah(jenis: str, pesan: str, utama: bool = True) -> None:
        hasil.append(Sinyal(saham.kode, jenis, pesan, utama))

    if saham.target_beli and harga <= saham.target_beli:
        tambah("target_beli", f"🟢 {awal}, " + t("sudah menyentuh target belimu", "which has reached your buy target of")
               + f" {rupiah(saham.target_beli)}.")

    if saham.target_jual and harga >= saham.target_jual:
        tambah("target_jual", f"🔴 {awal}, " + t("sudah mencapai target jualmu", "which has reached your sell target of")
               + f" {rupiah(saham.target_jual)}.")

    if saham.harga_beli:
        ubah = (harga / saham.harga_beli - 1) * 100
        dasar = t("dari harga belimu", "from your purchase price of") + f" {rupiah(saham.harga_beli)}"
        if not saham.target_jual and ubah >= BATAS_UNTUNG:
            tambah("untung", t(
                f"🔴 {awal}, naik {persen(ubah, 1)} {dasar}. Layak dicek untuk dijual.",
                f"🔴 {awal}, up {persen(ubah, 1)} {dasar}. Worth checking whether to sell.",
            ))
        elif ubah <= -BATAS_RUGI:
            tambah("rugi", t(
                f"🟡 {awal}, turun {persen(-ubah, 1)} {dasar}. Cek dulu penyebabnya.",
                f"🟡 {awal}, down {persen(-ubah, 1)} {dasar}. Check the cause first.",
            ))

    if len(penutupan) >= HARI_MINIMAL:
        pita = compute_bollinger_bands(penutupan).iloc[-1]
        rsi = float(compute_rsi(penutupan).iloc[-1])
        if harga < pita["Lower"] and rsi < RSI_RENDAH:
            tambah("bawah_normal", t(
                f"🔵 {awal}, di bawah kisaran normal 20 harinya (RSI {angka(rsi, 0)}).",
                f"🔵 {awal}, below its normal 20-day range (RSI {angka(rsi, 0)}).",
            ), False)
        elif harga > pita["Upper"] and rsi > RSI_TINGGI:
            tambah("atas_normal", t(
                f"🟣 {awal}, di atas kisaran normal 20 harinya (RSI {angka(rsi, 0)}).",
                f"🟣 {awal}, above its normal 20-day range (RSI {angka(rsi, 0)}).",
            ), False)
    return hasil
