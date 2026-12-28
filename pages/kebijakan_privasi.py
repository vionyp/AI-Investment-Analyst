"""Halaman Kebijakan Privasi. Bisa dibuka tanpa login. Perbarui kalau data yang disimpan berubah."""

from __future__ import annotations

from datetime import date

import streamlit as st

from utils.bahasa import t
from utils.format_id import tanggal
from utils.tampilan import siapkan_halaman

BERLAKU = date(2026, 12, 28)
# Terlihat oleh semua orang. Kalau dikosongkan, halaman mengarahkan ke GitHub.
EMAIL_KONTAK = "vionyprajogo123@gmail.com"
TAUTAN_GITHUB = "https://github.com/vionyp/AI-Investment-Analyst/issues"

siapkan_halaman(
    ("Kebijakan Privasi | Analis Saham Indonesia", "Privacy Policy | Indonesian Stock Analyst"), "🔒"
)

st.title(t("🔒 Kebijakan Privasi", "🔒 Privacy Policy"))
st.caption(t("Berlaku sejak", "Effective from") + f" {tanggal(BERLAKU)}")

st.markdown(
    t(
        """
Situs ini (pantau-saham.streamlit.app) membantu melihat analisis saham Indonesia dan memberi notifikasi harga.
Halaman ini menjelaskan data apa yang disimpan dan untuk apa.

### Tanpa login
Semua halaman bisa dipakai tanpa login. Daftar di Saham Saya dan pilihan bahasa disimpan di browser kamu, bukan di
database. Server memakai daftar itu sementara, selama halaman terbuka, untuk mengecek harganya.

### Kalau login dengan Google
Kami menerima informasi profil dasar dari Google. Setelah kamu menyimpan saham atau menyalakan email, yang disimpan
di database adalah:
- ID akun Google dan alamat email
- daftar saham, termasuk harga beli dan target harga
- pilihan email dan bahasa
- kode untuk tautan berhenti email
- catatan notifikasi yang sudah dikirim

Situs ini tidak menerima kata sandi Google kamu. Supaya kamu tetap login, browser menyimpan cookie login paling lama
30 hari, atau sampai kamu klik **Keluar**.

### Kegunaannya
Data itu hanya dipakai untuk menyimpan daftar sahammu dan mengirim notifikasi harga kalau kamu menyalakannya. Data
tidak dijual dan tidak dipakai untuk iklan.

### Layanan yang dipakai
- **Google**: login
- **Streamlit Community Cloud**: menjalankan situs
- **Neon**: menyimpan database, di Singapura
- **GitHub Actions**: mengecek harga secara berkala
- **Gmail**: mengirim email notifikasi

Setiap layanan punya kebijakan privasi sendiri, dan bisa mencatat data teknis seperti alamat IP. Harga saham diambil
dari Yahoo Finance dengan mengirim kode sahamnya saja, tanpa identitasmu.

### Siapa yang bisa melihat
Pengunjung lain tidak bisa melihat datamu. Pengelola situs punya akses ke database.

### Mematikan email dan menghapus data
- **Email** bisa dimatikan di Saham Saya, atau lewat tautan di setiap email notifikasi.
- **Data akun** bisa dihapus di **Saham Saya > Data dan akun > Hapus akun**. Data langsung dihapus dari database.
  Cadangan milik Neon bisa bertahan sebentar, dan email yang sudah terkirim tidak ikut terhapus.
- **Daftar di browser** bisa dihapus satu per satu di Saham Saya, atau dengan menghapus data situs di browser.
- **Izin login Google** bisa dicabut di [akun Google](https://myaccount.google.com/connections).

### Perubahan
Kalau kebijakan ini berubah, halaman ini dan tanggal berlakunya diperbarui.
        """,
        """
This site (pantau-saham.streamlit.app) helps you explore Indonesian stocks and sends price alerts.
This page explains what data is stored and why.

### Without signing in
Every page can be used without signing in. Your My Stocks list and language choice are stored in your browser, not in
a database. The server uses that list temporarily, while the page is open, to check prices.

### If you sign in with Google
We receive basic profile information from Google. Once you save a stock or turn on emails, the database stores:
- your Google account ID and email address
- your stock list, including purchase prices and price targets
- your email and language choices
- a code for the unsubscribe link
- a record of alerts already sent

This site never receives your Google password. To keep you signed in, your browser stores a login cookie for up to
30 days, or until you click **Sign out**.

### How it is used
The data is only used to save your stock list and to send price alerts if you turn them on. It is not sold and not
used for advertising.

### Services used
- **Google**: sign-in
- **Streamlit Community Cloud**: runs the site
- **Neon**: stores the database, in Singapore
- **GitHub Actions**: checks prices regularly
- **Gmail**: sends alert emails

Each service has its own privacy policy and may log technical data such as IP addresses. Stock prices come from Yahoo
Finance, which only receives the stock codes, not your identity.

### Who can see it
Other visitors cannot see your data. The site owner has access to the database.

### Turning off emails and deleting data
- **Emails** can be turned off in My Stocks, or with the link in every alert email.
- **Account data** can be deleted in **My Stocks > Data and account > Delete account**. It is removed from the database
  right away. Neon's backups may keep it for a short time, and emails already sent are not deleted.
- **The list in your browser** can be removed one stock at a time in My Stocks, or by clearing this site's data in your
  browser.
- **Google sign-in access** can be revoked in your [Google account](https://myaccount.google.com/connections).

### Changes
If this policy changes, this page and its effective date will be updated.
        """,
    )
)

st.subheader(t("Kontak", "Contact"))
if EMAIL_KONTAK:
    st.markdown(t("Pertanyaan tentang data kamu:", "Questions about your data:") + f" {EMAIL_KONTAK}")
else:
    st.markdown(
        t(
            f"Pertanyaan bisa dikirim lewat [GitHub]({TAUTAN_GITHUB}). Halaman itu publik, jadi jangan menulis data pribadi.",
            f"Questions can be sent through [GitHub]({TAUTAN_GITHUB}). That page is public, so do not post personal data.",
        )
    )
