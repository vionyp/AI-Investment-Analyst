"""
Daftar saham milik pengunjung, bahasa pilihannya, dan notifikasinya di situs.

Yang login: daftarnya disimpan di database. Yang tidak login: di browser masing-masing
(localStorage), dan server hanya memegangnya di memori selama halaman terbuka.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import replace

import pandas as pd
import streamlit as st

from utils import akun
from utils.bahasa import BAHASA, BAWAAN, atur_bahasa, t
from utils.database import Akun, DatabaseGagal, ambil_akun, simpan_bahasa, ubah_daftar
from utils.sinyal import SahamSaya, Sinyal, ambil_penutupan, cek_sinyal, dari_json, ke_json

LIMA_MENIT = 300
JEDA_COBA_LAGI = 30  # detik, supaya database yang mati tidak memperlambat setiap klik

# `versi` adalah waktu simpan, supaya tab lama tidak menimpa isi yang lebih baru.
_penyimpanan = st.components.v2.component(
    "penyimpanan_saham",
    js="""
export default function (component) {
  const { data, setStateValue } = component
  const simpan = (nama, [isi, versi]) => {
    if (isi !== null && versi > Number(localStorage.getItem(nama + "_versi") || 0)) {
      localStorage.setItem(nama, isi)
      localStorage.setItem(nama + "_versi", String(versi))
    }
  }
  let saham = "[]", bahasa = null
  try {
    simpan("saham_saya", data.saham)
    simpan("bahasa", data.bahasa)
    saham = localStorage.getItem("saham_saya") || "[]"
    bahasa = localStorage.getItem("bahasa")
  } catch (error) {}  // penyimpanan browser diblokir
  if (!data.sudah) setStateValue("isi", JSON.stringify({ saham, bahasa }))
}
""",
)


def _sekarang() -> int:
    return int(time.time() * 1000)


def _pakai_bahasa(kode: str | None, dipilih: bool) -> None:
    """`dipilih` False: hanya dugaan awal, dan boleh diganti pilihan yang tersimpan."""
    if kode in BAHASA:
        st.session_state.bahasa = st.session_state.pilih_bahasa = kode
        st.session_state.bahasa_dipilih = dipilih
        atur_bahasa(kode)


def _bahasa_diganti() -> None:
    kode = st.session_state.pilih_bahasa
    _pakai_bahasa(kode, dipilih=True)
    st.session_state.bahasa_simpan = (kode, _sekarang())
    st.query_params.pop("lang", None)


def terapkan_bahasa() -> None:
    """Bahasa pengunjung ini. Tautan boleh memakai `?lang=en`. Dipanggil di awal setiap halaman."""
    if "bahasa" not in st.session_state:
        _pakai_bahasa(st.query_params.get("lang"), dipilih=True)
    atur_bahasa(st.session_state.get("bahasa", BAWAAN))


def pilihan_bahasa() -> None:
    # Streamlit melupakan isi widget saat pindah halaman, jadi diisi ulang dari `bahasa`.
    st.session_state.setdefault("pilih_bahasa", st.session_state.get("bahasa", BAWAAN))
    st.selectbox(
        "🌐 Bahasa / Language", list(BAHASA), format_func=BAHASA.get, key="pilih_bahasa", on_change=_bahasa_diganti
    )


def daftar_browser() -> list[SahamSaya] | None:
    """Daftar di browser ini, atau None selama browser belum mengirimnya."""
    return st.session_state.get("daftar_saham")


def simpan_ke_browser(daftar: list[SahamSaya]) -> None:
    st.session_state.daftar_saham = daftar
    st.session_state.daftar_simpan = (ke_json(daftar), _sekarang())


def akun_saya() -> Akun | None:
    """Akun yang sedang login, atau None kalau belum login atau database gagal."""
    orang, isi = akun.pengguna(), st.session_state.get("akun")
    return isi if orang and isi and isi.id == orang.id else None


def pakai_akun(isi: Akun) -> None:
    st.session_state.akun = isi


def muat_akun() -> None:
    """Ambil akun dari database, sekali per kunjungan, dan samakan bahasanya."""
    orang = akun.pengguna()
    if not orang:
        return
    if not akun_saya():
        _ambil_akun(orang)
    isi, bahasa = akun_saya(), st.session_state.get("bahasa", BAWAAN)
    if not isi or not isi.kode_berhenti or isi.bahasa == bahasa:
        return
    if not st.session_state.get("bahasa_dipilih"):
        _pakai_bahasa(isi.bahasa, dipilih=False)
        return
    pakai_akun(replace(isi, bahasa=bahasa))
    try:
        simpan_bahasa(akun.database(), orang.id, bahasa)
    except DatabaseGagal:
        pass  # bahasa di layar tetap benar; email menyusul saat diganti lagi


def _ambil_akun(orang: akun.Pengguna) -> None:
    if time.time() < st.session_state.get("akun_coba_lagi", 0):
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
    hasil = _penyimpanan(
        key="penyimpanan_saham",
        data={
            "saham": st.session_state.get("daftar_simpan", (None, 0)),
            "bahasa": st.session_state.get("bahasa_simpan", (None, 0)),
            "sudah": daftar_browser() is not None,
        },
        on_isi_change=lambda: None,
    )
    if daftar_browser() is None and hasil.isi is not None:
        try:
            isi = json.loads(hasil.isi)
            if not st.session_state.get("bahasa_dipilih"):
                _pakai_bahasa(isi["bahasa"], dipilih=True)
            st.session_state.daftar_saham = dari_json(isi["saham"])
        except (ValueError, TypeError, KeyError):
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
    terapkan_bahasa()  # bagian ini juga berjalan sendiri, tanpa bagian lain halamannya
    aktif = [s for s in semua_sinyal(daftar) if s.utama]
    if aktif:
        st.info(t("**Notifikasi saham kamu**", "**Your stock alerts**") + "\n\n" + "\n\n".join(s.pesan for s in aktif), icon="🔔")
    # Pesan melayang hanya untuk sinyal yang belum pernah muncul di kunjungan ini.
    lama = st.session_state.get("sinyal_terlihat", set())
    for s in aktif:
        if (s.kode, s.jenis) not in lama:
            st.toast(s.pesan, icon="🔔", duration="long")
    st.session_state.sinyal_terlihat = {(s.kode, s.jenis) for s in aktif}
