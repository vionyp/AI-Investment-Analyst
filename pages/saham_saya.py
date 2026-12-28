"""Halaman Saham Saya: harga beli dan target jual/beli, untuk notifikasi."""

from __future__ import annotations

from dataclasses import asdict

import streamlit as st

from utils.akun import database, login_tersedia, pengguna
from utils.bahasa import t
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

siapkan_halaman(("Saham Saya | Analis Saham Indonesia", "My Stocks | Indonesian Stock Analyst"), "🔔")

st.title(t("🔔 Saham Saya", "🔔 My Stocks"))
st.write(
    t(
        "Isi saham yang ingin dipantau. Kamu dikabari saat harganya menyentuh angka yang kamu tentukan.",
        "Add the stocks you want to follow. You get an alert when a price reaches the level you set.",
    )
)

GAGAL_SIMPAN = t(
    "Belum tersimpan karena database sedang tidak bisa dihubungi. Coba lagi sebentar lagi.",
    "Not saved because the database cannot be reached right now. Please try again shortly.",
)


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
        st.write(
            t(
                "Berhenti menerima email notifikasi? Daftar sahammu tidak dihapus.",
                "Stop receiving alert emails? Your stock list will not be deleted.",
            )
        )
        if st.button(t("Ya, hentikan email", "Yes, stop the emails"), type="primary"):
            try:
                dikenal = berhenti_email(database(), kode_berhenti)
            except DatabaseGagal:
                st.error(GAGAL_SIMPAN)
            else:
                st.query_params.clear()
                st.session_state.pop("akun", None)  # dimuat ulang dengan pilihan yang baru
                selesai(
                    t("Email notifikasi sudah dihentikan.", "Alert emails have been stopped.") if dikenal
                    else t("Tautan ini sudah tidak berlaku.", "This link is no longer valid.")
                )

if pesan := st.session_state.pop("pesan_simpan", None):
    st.success(pesan)

orang = pengguna()
if login_tersedia() and not orang:
    with st.container(border=True):
        st.write(
            t(
                "**Mau dikabari lewat email, juga saat situs ini ditutup?** Masuk dengan Google. Daftarmu ikut "
                "tersimpan di akunmu dan bisa dibuka dari perangkat lain. Tanpa masuk, halaman ini tetap bisa dipakai.",
                "**Want email alerts, even when this site is closed?** Sign in with Google. Your list is also saved to "
                "your account, so you can open it on other devices. You can still use this page without signing in.",
            )
        )
        st.button(t("Masuk dengan Google", "Sign in with Google"), type="primary", on_click=st.login)

daftar = daftar_saya()
if daftar is None:
    if orang:
        st.error(
            t(
                "Daftarmu sedang tidak bisa dimuat, tapi tidak hilang. Coba muat ulang halaman ini sebentar lagi.",
                "Your list cannot be loaded right now, but it is not lost. Try reloading this page shortly.",
            )
        )
    else:
        st.caption(t("Memuat daftar dari browser...", "Loading your list from the browser..."))
    st.stop()

if orang:
    # Tombol, bukan st.toggle: di Streamlit 1.60 sakelarnya tidak bereaksi pada klik mouse saat diuji.
    aktif = akun_saya().email_aktif
    with st.container(border=True):
        st.write(
            t(
                "✅ **Email notifikasi menyala.** Dikirim ke alamat akun Google-mu.",
                "✅ **Email alerts are on.** They are sent to your Google account address.",
            ) if aktif
            else t(
                "**Email notifikasi mati.** Nyalakan supaya tetap dikabari saat situs ini ditutup.",
                "**Email alerts are off.** Turn them on to get alerts even when this site is closed.",
            )
        )
        tombol = t("Matikan email", "Turn off emails") if aktif else t("Nyalakan email", "Turn on emails")
        if st.button(tombol, type="secondary" if aktif else "primary"):
            try:
                pakai_akun(atur_email(database(), orang.id, orang.email, not aktif))
            except DatabaseGagal:
                st.error(GAGAL_SIMPAN)
            else:
                selesai(
                    t("Email notifikasi dimatikan.", "Email alerts are now off.") if aktif
                    else t("Email notifikasi dinyalakan.", "Email alerts are now on.")
                )
        st.caption(
            t(
                "Harga dicek sekitar tiap 15 menit pada jam bursa. Email bisa terlambat atau masuk ke folder spam.",
                "Prices are checked about every 15 minutes during market hours. Emails may be late or land in spam.",
            )
        )

    # Ditawarkan, tidak otomatis: di komputer bersama, daftar di browser bisa milik orang lain.
    punya = {s.kode for s in daftar}
    if di_browser := [s for s in daftar_browser() or [] if s.kode not in punya]:
        with st.container(border=True):
            st.write(
                t("Di browser ini ada saham yang belum masuk akunmu", "This browser has stocks not yet in your account")
                + f": {', '.join(s.kode for s in di_browser)}."
            )
            if st.button(t("Pindahkan ke akunku", "Move to my account")):

                def gabung(terbaru: list[SahamSaya]) -> list[SahamSaya]:
                    ada = {s.kode for s in terbaru}
                    return rapikan_daftar([asdict(s) for s in terbaru + [s for s in di_browser if s.kode not in ada]])

                pesan = t(
                    "Saham dari browser sudah dipindahkan ke akunmu.",
                    "The stocks in this browser were moved to your account.",
                )
                simpan(gabung, pesan, setelah=lambda: simpan_ke_browser([]))

pilihan = st.selectbox(
    t("Kode saham", "Stock code"),
    options=list(SAHAM_POPULER),
    index=None,
    format_func=label_saham,
    placeholder=t("Pilih atau ketik kode", "Pick or type a code"),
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
            placeholder=t("Boleh kosong", "Optional"), key=f"{nama}_{kode}",
        )
        if nilai:
            kolom.caption(rupiah(nilai))
        return nilai

    baru = {
        "kode": kode,
        "harga_beli": isian(
            k1, t("Harga beli saya (Rp)", "My purchase price (Rp)"), "harga_beli",
            t("Kosongkan kalau belum punya sahamnya.", "Leave empty if you do not own the stock yet."),
        ),
        "target_beli": isian(
            k2, t("Kabari kalau turun ke (Rp)", "Alert me when it falls to (Rp)"), "target_beli",
            t("Harga yang menurutmu bagus untuk membeli.", "A price you would be happy to buy at."),
        ),
        "target_jual": isian(
            k3, t("Kabari kalau naik ke (Rp)", "Alert me when it rises to (Rp)"), "target_jual",
            t("Harga yang menurutmu bagus untuk menjual.", "A price you would be happy to sell at."),
        ),
    }
    if st.button(t("Simpan", "Save"), type="primary"):

        def pasang(terbaru: list[SahamSaya]) -> list[SahamSaya]:
            isi = {s.kode: asdict(s) for s in terbaru}
            isi[kode] = baru
            return rapikan_daftar(list(isi.values()))

        tempat = t("akunmu", "your account") if orang else t("browser ini", "this browser")
        simpan(pasang, f"{kode} {t('tersimpan di', 'saved to')} {tempat}.")

st.caption(
    t(
        f"Harga per lembar, maksimal {MAKS_SAHAM} saham. Kalau harga beli diisi, kamu juga dikabari saat harganya "
        f"turun {persen(BATAS_RUGI, 0)}, dan saat naik {persen(BATAS_UNTUNG, 0)} kalau target naiknya kosong.",
        f"Prices are per share, up to {MAKS_SAHAM} stocks. If you enter a purchase price, you are also alerted when the "
        f"price falls {persen(BATAS_RUGI, 0)}, and when it rises {persen(BATAS_UNTUNG, 0)} if the sell target is empty.",
    )
)
if not orang:
    st.caption(
        t(
            "Daftar ini disimpan di browser kamu, bukan di database, dan pengunjung lain tidak bisa melihatnya. "
            "Kalau ganti perangkat atau menghapus data browser, daftarnya perlu diisi lagi.",
            "This list is stored in your browser, not in a database, and other visitors cannot see it. "
            "If you switch devices or clear your browser data, you need to enter it again.",
        )
    )

if daftar:
    st.subheader(t("Kondisi sekarang", "Current status"))
    with st.spinner(t("Mengambil harga terbaru...", "Loading latest prices...")):
        harga = harga_terbaru(tuple(sorted(s.kode for s in daftar)))
    for saham in daftar:
        penutupan = harga[saham.kode]
        with st.container(border=True):
            if penutupan is None:
                st.write(
                    f"**{saham.kode}**: "
                    + t(
                        "harganya tidak bisa diambil. Periksa kodenya, atau coba lagi nanti.",
                        "the price could not be loaded. Check the code, or try again later.",
                    )
                )
            else:
                terakhir = float(penutupan.iloc[-1])
                ringkas = f"**{saham.kode}** · {rupiah(terakhir)} · {t('data', 'as of')} {tanggal(penutupan.index[-1])}"
                if saham.harga_beli:
                    ringkas += f" · {persen((terakhir / saham.harga_beli - 1) * 100, tanda=True)} "
                    ringkas += t("dari harga beli", "from purchase price")
                st.write(ringkas)
                for sinyal in cek_sinyal(saham, penutupan):
                    st.write(sinyal.pesan)
            st.caption(
                f"{t('Harga beli', 'Purchase price')} {rupiah(saham.harga_beli)} · "
                f"{t('target beli', 'buy target')} {rupiah(saham.target_beli)} · "
                f"{t('target jual', 'sell target')} {rupiah(saham.target_jual)}"
            )
            if st.button(t("Hapus", "Remove"), key=f"hapus_{saham.kode}"):
                simpan(lambda terbaru: [s for s in terbaru if s.kode != saham.kode], f"{saham.kode} {t('dihapus', 'removed')}.")
    st.caption(
        t(
            "🔵 dan 🟣 hanya info statistik. Pada data 5 tahun dari 56 saham, harga 20 hari setelah tanda itu muncul "
            "naik sekitar separuh waktu, hampir sama dengan hari biasa. Jangan dipakai sebagai alasan tunggal beli "
            "atau jual.",
            "🔵 and 🟣 are statistical information only. In 5 years of data from 56 stocks, prices were higher 20 days "
            "after these signs about half the time, almost the same as on any other day. Do not use them as your only "
            "reason to buy or sell.",
        )
    )

if orang:
    with st.expander(t("Data dan akun", "Data and account")):
        st.write(
            t(
                "Yang disimpan: ID akun Google, alamat email, daftar sahammu, pilihan email dan bahasa, dan catatan "
                "notifikasi yang sudah dikirim. Situs ini tidak menerima kata sandimu. Pengunjung lain tidak bisa "
                "melihat datamu, tetapi pengelola situs punya akses ke database.",
                "What is stored: your Google account ID, email address, stock list, email and language choices, and a "
                "record of alerts already sent. This site never receives your password. Other visitors cannot see your "
                "data, but the site owner has access to the database.",
            )
        )
        if st.button(t("Hapus akun", "Delete account")):
            st.session_state.tanya_hapus = True
        if st.session_state.get("tanya_hapus"):
            st.write(
                t(
                    "Semua datamu di situs ini akan dihapus. Ini tidak bisa dibatalkan.",
                    "All your data on this site will be deleted. This cannot be undone.",
                )
            )
            if st.button(t("Batal", "Cancel")):
                del st.session_state.tanya_hapus
                st.rerun()
        if st.session_state.get("tanya_hapus") and st.button(
            t("Ya, hapus semua", "Yes, delete everything")
        ):
            try:
                hapus_akun(database(), orang.id)
            except DatabaseGagal:
                st.error(
                    t(
                        "Belum terhapus karena database sedang tidak bisa dihubungi. Coba lagi sebentar lagi.",
                        "Not deleted because the database cannot be reached right now. Please try again shortly.",
                    )
                )
            else:
                st.logout()
