"""
Daftar saham milik pengunjung dan notifikasinya di situs.

Yang login: daftarnya disimpan di database. Yang tidak login: di browser masing-masing
(localStorage), dan server hanya memegangnya di memori selama halaman terbuka.
"""

from __future__ import annotations

import time
from collections.abc import Callable

import pandas as pd
import streamlit as st

from utils import akun
from utils.database import Akun, DatabaseGagal, ambil_akun, ubah_daftar
from utils.sinyal import SahamSaya, Sinyal, ambil_penutupan, cek_sinyal, dari_json, ke_json

LIMA_MENIT = 300
JEDA_COBA_LAGI = 30  # detik, supaya database yang mati tidak memperlambat setiap klik

# `versi` adalah waktu simpan, supaya tab lama tidak menimpa daftar yang lebih baru.
_penyimpanan = st.components.v2.component(
    "penyimpanan_saham",
    js="""
export default function (component) {
  const { data, setStateValue } = component
  const ISI = "saham_saya", VERSI = "saham_saya_versi"
  try {
    if (data.simpan !== null && data.versi > Number(localStorage.getItem(VERSI) || 0)) {
      localStorage.setItem(ISI, data.simpan)
      localStorage.setItem(VERSI, String(data.versi))
    }
    if (!data.sudah) setStateValue("isi", localStorage.getItem(ISI) || "[]")
  } catch (error) {
    if (!data.sudah) setStateValue("isi", "[]")  // penyimpanan browser diblokir
  }
}
""",
)


def daftar_browser() -> list[SahamSaya] | None:
    """Daftar di browser ini, atau None selama browser belum mengirimnya."""
    return st.session_state.get("daftar_saham")


def simpan_ke_browser(daftar: list[SahamSaya]) -> None:
    st.session_state.daftar_saham = daftar
    st.session_state.daftar_simpan = (ke_json(daftar), int(time.time() * 1000))


def akun_saya() -> Akun | None:
    """Akun yang sedang login, atau None kalau belum login atau database gagal."""
    orang, isi = akun.pengguna(), st.session_state.get("akun")
    return isi if orang and isi and isi.id == orang.id else None


def pakai_akun(isi: Akun) -> None:
    st.session_state.akun = isi


def muat_akun() -> None:
    """Ambil akun dari database, sekali per kunjungan."""
    orang = akun.pengguna()
    if not orang or akun_saya() or time.time() < st.session_state.get("akun_coba_lagi", 0):
        return
    try:
        pakai_akun(ambil_akun(akun.database(), orang.id, orang.email))
    except DatabaseGagal:
        st.session_state.akun_coba_lagi = time.time() + JEDA_COBA_LAGI


def daftar_saya() -> list[SahamSaya] | None:
    """Daftar milik pengunjung ini, atau None kalau belum atau gagal dimuat."""
    if akun.pengguna():
        isi = akun_saya()
        return isi.daftar if isi else None
    return daftar_browser()


def ubah_daftar_saya(ubah: Callable[[list[SahamSaya]], list[SahamSaya]]) -> None:
    """Raises ValueError kalau isinya salah, DatabaseGagal kalau tidak tersimpan."""
    if orang := akun.pengguna():
        pakai_akun(ubah_daftar(akun.database(), orang.id, orang.email, ubah))
    else:
        simpan_ke_browser(ubah(daftar_browser() or []))


def muat_dari_browser() -> None:
    """Pasang penghubung ke penyimpanan browser. Dipanggil di setiap halaman."""
    simpan, versi = st.session_state.get("daftar_simpan", (None, 0))
    hasil = _penyimpanan(
        key="penyimpanan_saham",
        data={"simpan": simpan, "versi": versi, "sudah": daftar_browser() is not None},
        on_isi_change=lambda: None,
    )
    if daftar_browser() is None and hasil.isi is not None:
        try:
            st.session_state.daftar_saham = dari_json(hasil.isi)
        except (ValueError, TypeError):
            st.session_state.daftar_saham = []


@st.cache_data(ttl=LIMA_MENIT, max_entries=100, show_spinner=False)
def harga_terbaru(kode_kode: tuple[str, ...]) -> dict[str, pd.Series | None]:
    return ambil_penutupan(kode_kode)


def semua_sinyal(daftar: list[SahamSaya]) -> list[Sinyal]:
    harga = harga_terbaru(tuple(sorted(s.kode for s in daftar)))
    return [x for s in daftar if harga[s.kode] is not None for x in cek_sinyal(s, harga[s.kode])]


@st.fragment(run_every=LIMA_MENIT)
def tampilkan_notifikasi() -> None:
    """Kotak notifikasi di atas halaman. Dicek ulang tiap 5 menit selama halaman terbuka."""
    daftar = daftar_saya()
    if not daftar:
        return
    aktif = [s for s in semua_sinyal(daftar) if s.utama]
    if aktif:
        st.info("**Notifikasi saham kamu**\n\n" + "\n\n".join(s.pesan for s in aktif), icon="🔔")
    # Pesan melayang hanya untuk sinyal yang belum pernah muncul di kunjungan ini.
    lama = st.session_state.get("sinyal_terlihat", set())
    for s in aktif:
        if (s.kode, s.jenis) not in lama:
            st.toast(s.pesan, icon="🔔", duration="long")
    st.session_state.sinyal_terlihat = {(s.kode, s.jenis) for s in aktif}
