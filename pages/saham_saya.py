"""Halaman Saham Saya: harga beli dan target jual/beli, untuk notifikasi."""

from __future__ import annotations

from dataclasses import asdict

import streamlit as st

from utils.akun import database, login_tersedia, pengguna
from utils.database import DatabaseGagal, atur_email, berhenti_email, hapus_akun
from utils.format_id import persen, rupiah, tanggal
from utils.pantauan import (
    akun_saya,
    daftar_browser,
    daftar_saya,
    harga_terbaru,
    pakai_akun,
    simpan_ke_browser,
    ubah_daftar_saya,
)
from utils.saham_idx import SAHAM_POPULER, label_saham, normalisasi_kode
from utils.sinyal import BATAS_RUGI, BATAS_UNTUNG, MAKS_SAHAM, SahamSaya, cek_sinyal, rapikan_daftar
from utils.tampilan import siapkan_halaman

siapkan_halaman("Saham Saya | Analis Saham Indonesia", "🔔")

st.title("🔔 Saham Saya")
st.write("Isi saham yang ingin dipantau. Kamu dikabari saat harganya menyentuh angka yang kamu tentukan.")

GAGAL_SIMPAN = "Belum tersimpan karena database sedang tidak bisa dihubungi. Coba lagi sebentar lagi."


def selesai(pesan: str) -> None:
    st.session_state.pesan_simpan = pesan
    st.rerun()


def simpan(ubah, pesan: str, setelah=None) -> None:
    try:
        ubah_daftar_saya(ubah)
    except ValueError as error:
        st.error(str(error))
    except DatabaseGagal:
        st.error(GAGAL_SIMPAN)
    else:
        if setelah:
            setelah()
        selesai(pesan)


# Tautan "berhenti" di email. Pakai tombol, karena pemindai email kadang membuka tautan sendiri.
if login_tersedia() and (kode_berhenti := st.query_params.get("berhenti")):
    with st.container(border=True):
        st.write("Berhenti menerima email notifikasi? Daftar sahammu tidak dihapus.")
        if st.button("Ya, hentikan email", type="primary"):
            try:
                dikenal = berhenti_email(database(), kode_berhenti)
            except DatabaseGagal:
                st.error(GAGAL_SIMPAN)
            else:
                st.query_params.clear()
                st.session_state.pop("akun", None)  # dimuat ulang dengan pilihan yang baru
                selesai("Email notifikasi sudah dihentikan." if dikenal else "Tautan ini sudah tidak berlaku.")

if pesan := st.session_state.pop("pesan_simpan", None):
    st.success(pesan)

orang = pengguna()
if login_tersedia() and not orang:
    with st.container(border=True):
        st.write(
            "**Mau dikabari lewat email, juga saat situs ini ditutup?** Masuk dengan Google. Daftarmu ikut tersimpan "
            "di akunmu dan bisa dibuka dari perangkat lain. Tanpa masuk, halaman ini tetap bisa dipakai."
        )
        st.button("Masuk dengan Google", type="primary", on_click=st.login)

daftar = daftar_saya()
if daftar is None:
    if orang:
        st.error("Daftarmu sedang tidak bisa dimuat, tapi tidak hilang. Coba muat ulang halaman ini sebentar lagi.")
    else:
        st.caption("Memuat daftar dari browser...")
    st.stop()

if orang:
    # Tombol, bukan st.toggle: di Streamlit 1.60 sakelarnya tidak bereaksi pada klik mouse saat diuji.
    aktif = akun_saya().email_aktif
    with st.container(border=True):
        st.write(
            "✅ **Email notifikasi menyala.** Dikirim ke alamat akun Google-mu." if aktif
            else "**Email notifikasi mati.** Nyalakan supaya tetap dikabari saat situs ini ditutup."
        )
        if st.button("Matikan email" if aktif else "Nyalakan email", type="secondary" if aktif else "primary"):
            try:
                pakai_akun(atur_email(database(), orang.id, orang.email, not aktif))
            except DatabaseGagal:
                st.error(GAGAL_SIMPAN)
            else:
                selesai("Email notifikasi dimatikan." if aktif else "Email notifikasi dinyalakan.")
        st.caption("Harga dicek sekitar tiap 15 menit pada jam bursa. Email bisa terlambat atau masuk ke folder spam.")

    # Ditawarkan, tidak otomatis: di komputer bersama, daftar di browser bisa milik orang lain.
    punya = {s.kode for s in daftar}
    if di_browser := [s for s in daftar_browser() or [] if s.kode not in punya]:
        with st.container(border=True):
            st.write(f"Di browser ini ada saham yang belum masuk akunmu: {', '.join(s.kode for s in di_browser)}.")
            if st.button("Pindahkan ke akunku"):

                def gabung(terbaru: list[SahamSaya]) -> list[SahamSaya]:
                    ada = {s.kode for s in terbaru}
                    return rapikan_daftar([asdict(s) for s in terbaru + [s for s in di_browser if s.kode not in ada]])

                pesan = "Saham dari browser sudah dipindahkan ke akunmu."
                simpan(gabung, pesan, setelah=lambda: simpan_ke_browser([]))

pilihan = st.selectbox(
    "Kode saham",
    options=list(SAHAM_POPULER),
    index=None,
    format_func=label_saham,
    placeholder="Pilih atau ketik kode",
    accept_new_options=True,
    key="kode_pantau",
)
kode = None
if pilihan:
    try:
        kode = normalisasi_kode(pilihan)
    except ValueError as error:
        st.error(str(error))

if kode:
    lama = next((s for s in daftar if s.kode == kode), SahamSaya(kode))
    k1, k2, k3 = st.columns(3)

    def isian(kolom, label: str, nama: str, bantuan: str) -> float | None:
        nilai = kolom.number_input(
            label, min_value=1, step=1, value=int(getattr(lama, nama) or 0) or None, help=bantuan,
            placeholder="Boleh kosong", key=f"{nama}_{kode}",
        )
        if nilai:
            kolom.caption(rupiah(nilai))
        return nilai

    baru = {
        "kode": kode,
        "harga_beli": isian(k1, "Harga beli saya (Rp)", "harga_beli", "Kosongkan kalau belum punya sahamnya."),
        "target_beli": isian(k2, "Kabari kalau turun ke (Rp)", "target_beli", "Harga yang menurutmu bagus untuk membeli."),
        "target_jual": isian(k3, "Kabari kalau naik ke (Rp)", "target_jual", "Harga yang menurutmu bagus untuk menjual."),
    }
    if st.button("Simpan", type="primary"):

        def pasang(terbaru: list[SahamSaya]) -> list[SahamSaya]:
            isi = {s.kode: asdict(s) for s in terbaru}
            isi[kode] = baru
            return rapikan_daftar(list(isi.values()))

        simpan(pasang, f"{kode} tersimpan di {'akunmu' if orang else 'browser ini'}.")

st.caption(
    f"Harga per lembar, maksimal {MAKS_SAHAM} saham. Kalau harga beli diisi, kamu juga dikabari saat harganya "
    f"turun {persen(BATAS_RUGI, 0)}, dan saat naik {persen(BATAS_UNTUNG, 0)} kalau target naiknya kosong."
)
if not orang:
    st.caption(
        "Daftar ini disimpan di browser kamu, bukan di database, dan pengunjung lain tidak bisa melihatnya. "
        "Kalau ganti perangkat atau menghapus data browser, daftarnya perlu diisi lagi."
    )

if daftar:
    st.subheader("Kondisi sekarang")
    with st.spinner("Mengambil harga terbaru..."):
        harga = harga_terbaru(tuple(sorted(s.kode for s in daftar)))
    for saham in daftar:
        penutupan = harga[saham.kode]
        with st.container(border=True):
            if penutupan is None:
                st.write(f"**{saham.kode}**: harganya tidak bisa diambil. Periksa kodenya, atau coba lagi nanti.")
            else:
                terakhir = float(penutupan.iloc[-1])
                ringkas = f"**{saham.kode}** · {rupiah(terakhir)} · data {tanggal(penutupan.index[-1])}"
                if saham.harga_beli:
                    ringkas += f" · {persen((terakhir / saham.harga_beli - 1) * 100, tanda=True)} dari harga beli"
                st.write(ringkas)
                for sinyal in cek_sinyal(saham, penutupan):
                    st.write(sinyal.pesan)
            st.caption(
                f"Harga beli {rupiah(saham.harga_beli)} · target beli {rupiah(saham.target_beli)} · "
                f"target jual {rupiah(saham.target_jual)}"
            )
            if st.button("Hapus", key=f"hapus_{saham.kode}"):
                simpan(lambda terbaru: [s for s in terbaru if s.kode != saham.kode], f"{saham.kode} dihapus.")
    st.caption(
        "🔵 dan 🟣 hanya info statistik. Pada data 5 tahun dari 56 saham, harga 20 hari setelah tanda itu muncul "
        "naik sekitar separuh waktu, hampir sama dengan hari biasa. Jangan dipakai sebagai alasan tunggal beli atau jual."
    )

if orang:
    with st.expander("Data dan akun"):
        st.write(
            "Yang disimpan: ID akun Google, alamat email, daftar sahammu, pilihan email, dan catatan notifikasi yang "
            "sudah dikirim. Situs ini tidak menerima kata sandimu. Pengunjung lain tidak bisa melihat datamu, tetapi "
            "pengelola situs punya akses ke database."
        )
        if st.button("Hapus akun"):
            st.session_state.tanya_hapus = True
        if st.session_state.get("tanya_hapus"):
            st.write("Semua datamu di situs ini akan dihapus. Ini tidak bisa dibatalkan.")
            if st.button("Batal"):
                del st.session_state.tanya_hapus
                st.rerun()
        if st.session_state.get("tanya_hapus") and st.button("Ya, hapus semua"):
            try:
                hapus_akun(database(), orang.id)
            except DatabaseGagal:
                st.error("Belum terhapus karena database sedang tidak bisa dihubungi. Coba lagi sebentar lagi.")
            else:
                st.logout()
