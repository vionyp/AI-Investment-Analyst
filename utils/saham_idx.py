"""Kode saham Bursa Efek Indonesia (BEI): daftar populer dan normalisasi input."""

from __future__ import annotations

import re

from utils.bahasa import t

AKHIRAN_YAHOO = ".JK"

# Saham populer untuk kotak pilih, bukan daftar resmi LQ45 (isi LQ45 berubah berkala).
# Semua kode dicek tersedia di Yahoo Finance pada 26 Desember 2026.
SAHAM_POPULER: dict[str, str] = {
    "BBCA": "Bank Central Asia",
    "BBRI": "Bank Rakyat Indonesia",
    "BMRI": "Bank Mandiri",
    "BBNI": "Bank Negara Indonesia",
    "TLKM": "Telkom Indonesia",
    "ASII": "Astra International",
    "ACES": "Aspirasi Hidup Indonesia",
    "ADMR": "Alamtri Minerals Indonesia",
    "ADRO": "Alamtri Resources Indonesia",
    "AKRA": "AKR Corporindo",
    "AMMN": "Amman Mineral Internasional",
    "AMRT": "Sumber Alfaria Trijaya (Alfamart)",
    "ANTM": "Aneka Tambang (Antam)",
    "ARTO": "Bank Jago",
    "BBTN": "Bank Tabungan Negara",
    "BREN": "Barito Renewables Energy",
    "BRIS": "Bank Syariah Indonesia",
    "BRPT": "Barito Pacific",
    "BSDE": "Bumi Serpong Damai",
    "BUKA": "Bukalapak.com",
    "CPIN": "Charoen Pokphand Indonesia",
    "CTRA": "Ciputra Development",
    "CUAN": "Petrindo Jaya Kreasi",
    "DSNG": "Dharma Satya Nusantara",
    "ESSA": "ESSA Industries Indonesia",
    "EXCL": "XLSMART Telecom Sejahtera",
    "GOTO": "GoTo Gojek Tokopedia",
    "HRUM": "Harum Energy",
    "ICBP": "Indofood CBP Sukses Makmur",
    "INCO": "Vale Indonesia",
    "INDF": "Indofood Sukses Makmur",
    "INKP": "Indah Kiat Pulp & Paper",
    "INTP": "Indocement Tunggal Prakarsa",
    "ISAT": "Indosat",
    "ITMG": "Indo Tambangraya Megah",
    "JPFA": "Japfa Comfeed Indonesia",
    "JSMR": "Jasa Marga",
    "KLBF": "Kalbe Farma",
    "MAPA": "Map Aktif Adiperkasa",
    "MAPI": "Mitra Adiperkasa",
    "MBMA": "Merdeka Battery Materials",
    "MDKA": "Merdeka Copper Gold",
    "MEDC": "Medco Energi Internasional",
    "MIKA": "Mitra Keluarga Karyasehat",
    "PGAS": "Perusahaan Gas Negara",
    "PGEO": "Pertamina Geothermal Energy",
    "PTBA": "Bukit Asam",
    "SIDO": "Sido Muncul",
    "SMGR": "Semen Indonesia",
    "SMRA": "Summarecon Agung",
    "TBIG": "Tower Bersama Infrastructure",
    "TOWR": "Sarana Menara Nusantara",
    "TPIA": "Chandra Asri Pacific",
    "UNTR": "United Tractors",
    "UNVR": "Unilever Indonesia",
    "WIFI": "Solusi Sinergi Digital",
}

SEKTOR: dict[str, str] = {
    "Basic Materials": "Bahan Baku",
    "Communication Services": "Komunikasi",
    "Consumer Cyclical": "Konsumsi Nonprimer",
    "Consumer Defensive": "Konsumsi Primer",
    "Energy": "Energi",
    "Financial Services": "Keuangan",
    "Healthcare": "Kesehatan",
    "Industrials": "Perindustrian",
    "Real Estate": "Properti dan Infrastruktur",
    "Technology": "Teknologi",
    "Utilities": "Utilitas",
}


def nama_sektor(sektor: str | None) -> str | None:
    """Nama sektor dari Yahoo (bahasa Inggris) dalam bahasa yang dipilih. None kalau tidak dikenal."""
    return t(SEKTOR[sektor], sektor) if sektor in SEKTOR else None


def label_saham(kode: str) -> str:
    """'BBCA' -> 'BBCA · Bank Central Asia'. Teks lain dikembalikan apa adanya."""
    return f"{kode} · {SAHAM_POPULER[kode]}" if kode in SAHAM_POPULER else str(kode)


def normalisasi_kode(teks: str | None) -> str:
    """
    Ubah 'bbca', ' BBCA ', atau 'BBCA.JK' menjadi 'BBCA'.

    Raises:
        ValueError: kalau bukan kode saham BEI (4 huruf).
    """
    kode = (teks or "").split("·")[0].strip().upper().removesuffix(AKHIRAN_YAHOO)
    if not kode:
        raise ValueError(
            t("Ketik atau pilih kode saham dulu, misalnya BBCA.", "Type or pick a stock code first, for example BBCA.")
        )
    if not re.fullmatch(r"[A-Z]{4}", kode):
        raise ValueError(
            t(
                f"“{kode[:20]}” bukan kode saham BEI. Kode saham terdiri dari 4 huruf, misalnya BBCA.",
                f"“{kode[:20]}” is not an IDX stock code. Stock codes have 4 letters, for example BBCA.",
            )
        )
    return kode


def simbol_yahoo(kode: str) -> str:
    """Simbol untuk Yahoo Finance. Hanya dipakai di belakang layar, jangan ditampilkan."""
    return kode + AKHIRAN_YAHOO
