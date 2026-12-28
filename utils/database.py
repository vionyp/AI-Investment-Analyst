"""
Akun pengguna di database: daftar saham dan pilihan email.

Dipakai situs dan pengecek email (`cek_harga.py`). Tidak bergantung pada Streamlit.
Postgres untuk pemakaian sungguhan, SQLite untuk tes.
"""

from __future__ import annotations

import json
import logging
import secrets
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from sqlalchemy import Connection, Engine, create_engine, inspect, text
from sqlalchemy.exc import SQLAlchemyError

from utils.bahasa import BAWAAN, bahasa
from utils.sinyal import SahamSaya, dari_json, ke_json

logger = logging.getLogger(__name__)

TABEL = """
CREATE TABLE IF NOT EXISTS pengguna (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL,
    email_aktif BOOLEAN NOT NULL DEFAULT FALSE,
    daftar TEXT NOT NULL DEFAULT '[]',
    terkirim TEXT NOT NULL DEFAULT '{}',
    kode_berhenti TEXT NOT NULL UNIQUE,
    bahasa TEXT NOT NULL DEFAULT 'id'
)
"""


class DatabaseGagal(Exception):
    """Database tidak bisa dihubungi atau menolak perintah."""


@dataclass(frozen=True)
class Akun:
    id: str
    email: str
    email_aktif: bool = False
    daftar: list[SahamSaya] = field(default_factory=list)
    # Sinyal yang sudah dikirim lewat email: {"BBCA:untung": "2026-12-28"}.
    terkirim: dict[str, str] = field(default_factory=dict)
    kode_berhenti: str = ""  # kosong kalau akunnya belum tersimpan
    bahasa: str = BAWAAN  # bahasa situs dan email


@contextmanager
def _transaksi(mesin: Engine) -> Iterator[Connection]:
    try:
        with mesin.begin() as koneksi:
            yield koneksi
    except SQLAlchemyError as error:
        # Pesan aslinya bisa memuat email atau alamat database, jadi hanya jenisnya yang dicatat.
        logger.warning("Database gagal: %s", type(error).__name__)
        raise DatabaseGagal(type(error).__name__) from None


def buka_database(url: str) -> Engine:
    """Buka koneksi dan buat tabelnya kalau belum ada."""
    pilihan = {}
    for awalan in ("postgresql://", "postgres://"):
        if url.startswith(awalan):
            url = "postgresql+psycopg://" + url.removeprefix(awalan)
            # prepare_threshold=None: aman untuk alamat database yang memakai pooler.
            pilihan = {"connect_args": {"connect_timeout": 10, "prepare_threshold": None}, "pool_recycle": 300}
    try:
        mesin = create_engine(url, pool_pre_ping=True, **pilihan)
    except (SQLAlchemyError, ValueError) as error:
        raise DatabaseGagal(type(error).__name__) from None
    with _transaksi(mesin) as koneksi:
        koneksi.execute(text(TABEL))
        if "bahasa" not in {kolom["name"] for kolom in inspect(koneksi).get_columns("pengguna")}:
            koneksi.execute(text("ALTER TABLE pengguna ADD COLUMN bahasa TEXT NOT NULL DEFAULT 'id'"))
    return mesin


def _akun(baris) -> Akun:
    return Akun(
        baris.id, baris.email, bool(baris.email_aktif), dari_json(baris.daftar), json.loads(baris.terkirim),
        baris.kode_berhenti, baris.bahasa,
    )


def _baca(koneksi: Connection, id: str) -> Akun | None:
    baris = koneksi.execute(text("SELECT * FROM pengguna WHERE id = :id"), {"id": id}).first()
    return _akun(baris) if baris else None


def _pastikan_ada(koneksi: Connection, id: str, email: str) -> Akun:
    koneksi.execute(
        text(
            "INSERT INTO pengguna (id, email, kode_berhenti, bahasa) VALUES (:id, :email, :kode, :bahasa) "
            "ON CONFLICT (id) DO UPDATE SET email = excluded.email"
        ),
        {"id": id, "email": email, "kode": secrets.token_urlsafe(24), "bahasa": bahasa()},
    )
    return _baca(koneksi, id)


def ambil_akun(mesin: Engine, id: str, email: str) -> Akun:
    """Akun yang tersimpan, atau akun kosong. Belum ada yang disimpan sampai pengguna mengisi sesuatu."""
    with _transaksi(mesin) as koneksi:
        return _baca(koneksi, id) or Akun(id, email)


def ubah_daftar(mesin: Engine, id: str, email: str, ubah: Callable[[list[SahamSaya]], list[SahamSaya]]) -> Akun:
    """
    Terapkan `ubah` pada daftar terbaru di database, supaya perubahan dari perangkat lain tidak tertimpa.

    Raises:
        ValueError: dari `ubah`, dan tidak ada yang tersimpan.
    """
    with _transaksi(mesin) as koneksi:
        lama = _pastikan_ada(koneksi, id, email)
        baru = ubah(lama.daftar)
        # Saham yang angkanya berubah boleh dikabari lagi.
        tetap = {s.kode for s in baru if s in lama.daftar}
        terkirim = {k: v for k, v in lama.terkirim.items() if k.split(":")[0] in tetap}
        koneksi.execute(
            text("UPDATE pengguna SET daftar = :daftar, terkirim = :terkirim WHERE id = :id"),
            {"daftar": ke_json(baru), "terkirim": json.dumps(terkirim), "id": id},
        )
        return _baca(koneksi, id)


def atur_email(mesin: Engine, id: str, email: str, aktif: bool) -> Akun:
    with _transaksi(mesin) as koneksi:
        _pastikan_ada(koneksi, id, email)
        koneksi.execute(text("UPDATE pengguna SET email_aktif = :aktif WHERE id = :id"), {"aktif": aktif, "id": id})
        return _baca(koneksi, id)


def simpan_bahasa(mesin: Engine, id: str, kode: str) -> None:
    with _transaksi(mesin) as koneksi:
        koneksi.execute(text("UPDATE pengguna SET bahasa = :kode WHERE id = :id"), {"kode": kode, "id": id})


def berhenti_email(mesin: Engine, kode: str) -> bool:
    """Matikan email lewat tautan di surat, tanpa login. False kalau kodenya tidak dikenal."""
    with _transaksi(mesin) as koneksi:
        hasil = koneksi.execute(
            text("UPDATE pengguna SET email_aktif = :mati WHERE kode_berhenti = :kode"), {"mati": False, "kode": kode}
        )
        return hasil.rowcount > 0


def hapus_akun(mesin: Engine, id: str) -> None:
    with _transaksi(mesin) as koneksi:
        koneksi.execute(text("DELETE FROM pengguna WHERE id = :id"), {"id": id})


def penerima_email(mesin: Engine) -> list[Akun]:
    """Akun yang menyalakan email dan punya saham."""
    with _transaksi(mesin) as koneksi:
        baris = koneksi.execute(
            text("SELECT * FROM pengguna WHERE email_aktif = :aktif AND daftar <> '[]' ORDER BY id"), {"aktif": True}
        ).all()
    return [_akun(b) for b in baris]


def catat_terkirim(mesin: Engine, akun: Akun, terkirim: dict[str, str]) -> None:
    """Dilewati kalau pengguna baru saja mengubah daftarnya, karena catatannya sudah tidak cocok."""
    with _transaksi(mesin) as koneksi:
        koneksi.execute(
            text("UPDATE pengguna SET terkirim = :terkirim WHERE id = :id AND daftar = :daftar"),
            {"terkirim": json.dumps(terkirim), "id": akun.id, "daftar": ke_json(akun.daftar)},
        )
