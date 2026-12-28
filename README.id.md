# 📈 Analis Saham Indonesia

[English](README.md)

Aplikasi web untuk melihat grafik, indikator teknikal, prediksi jangka pendek, risiko, dan
simulasi investasi saham Bursa Efek Indonesia (BEI), ditambah satu halaman Bitcoin.
Bisa dipakai tanpa login. Login Google hanya untuk menyimpan daftar saham dan menerima email.

> **Bukan nasihat investasi.** Semua angka, prediksi, dan rekomendasi dihitung otomatis dari
> data historis untuk tujuan edukasi, dan bisa salah.

![Halaman utama](images/beranda.png)

## Menjalankan di komputer sendiri

**Windows, cara cepat:** pasang [Python 3.12](https://www.python.org/downloads/), lalu klik dua kali
`jalankan.bat`. Pertama kali butuh internet, sekitar 5-10 menit, dan ruang sekitar 2 GB.

**Cara manual (Python 3.12 atau 3.13):**

```bash
python -m venv .venv
.venv\Scripts\activate          # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## Cara pakai

Bahasa (Indonesia atau English) bisa diganti di menu samping. Tautan dengan `?lang=en` langsung membuka versi Inggris.

1. Pilih saham di menu samping, atau ketik kodenya (`BBCA`, `bbca`, dan `BBCA.JK` sama saja).
2. Pilih rentang data, lalu klik **Analisis**.
3. Buka tab yang diinginkan. Prediksi Harga, Ringkasan AI, dan Rekomendasi perlu melatih model
   dulu, jadi pertama kali dibuka butuh waktu lebih lama. Hasilnya disimpan 6 jam.

| Tab | Isi |
|---|---|
| Grafik Harga | Candlestick dengan rata-rata 20, 50, dan 200 hari |
| Indikator Teknikal | RSI, Bollinger Bands, MACD, ATR |
| Prediksi Harga | Prediksi LSTM 7 hari bursa, dibandingkan dengan tebakan sederhana |
| Arah Tren | Peluang Turun, Mendatar, atau Naik dalam 5 hari bursa |
| Analisis Risiko | Volatilitas, penurunan terdalam, rasio Sharpe, skor risiko |
| Ringkasan AI | Rangkuman dari model AI, atau template kalau AI tidak tersedia |
| Rekomendasi | BELI, TAHAN, atau JUAL beserta alasannya |
| Simulasi Investasi | "Kalau dulu beli", dan perbandingan beberapa saham |

![Prediksi harga](images/prediksi.png)
![Rekomendasi](images/rekomendasi.png)
![Halaman Bitcoin](images/bitcoin.png)

## Notifikasi harga

Buka halaman **Saham Saya**, isi kode saham, harga beli, dan target harga, lalu klik **Simpan**. Notifikasi
muncul di semua halaman, dan dicek ulang tiap 5 menit selama situs terbuka.

| Tanda | Artinya |
|---|---|
| 🟢 | Harga turun ke target belimu |
| 🔴 | Harga naik ke target jualmu, atau naik 15% dari harga beli kalau target jual kosong |
| 🟡 | Harga turun 7% dari harga beli |
| 🔵 🟣 | Di luar kisaran normal 20 hari. Info statistik saja, tidak dikirim ke email |

- **Tanpa login**: daftarnya disimpan di browser itu saja, dan notifikasi muncul selama situs terbuka.
- **Login Google**: daftarnya disimpan di database dan bisa dibuka dari perangkat lain. Setelah **Nyalakan email**
  diklik, notifikasi juga dikirim ke email akun itu walau situs ditutup.

Harga dicek sekitar tiap 15 menit pada jam bursa. Ini tidak real-time: data Yahoo dan jadwal GitHub bisa terlambat.
Sinyal yang sama tidak dikirim berulang selama masih aktif. Setiap email punya tautan untuk berhenti, dan pengguna
bisa menghapus akunnya sendiri.

## Mengaktifkan login dan email

Hanya untuk pemilik aplikasi. Tanpa langkah ini situs tetap jalan, tapi tombol login tidak muncul.
Kerjakan setelah aplikasi terpasang di Streamlit Cloud, karena alamatnya dibutuhkan. Semua layanannya punya paket gratis.

**1. Database (Neon)**

Buat proyek di [neon.com](https://neon.com), lalu salin **connection string**-nya (berawalan `postgresql://`).
Tabelnya dibuat otomatis.

**2. Login Google**

1. Di [Google Auth Platform](https://console.cloud.google.com/auth/overview), buat proyek dan isi nama aplikasi serta
   email. Pilih audiens **External**.
2. Di **Clients**, buat client jenis **Web application** dengan dua *Authorized redirect URI*:
   - `https://NAMA-APLIKASI.streamlit.app/oauth2callback`
   - `http://localhost:8501/oauth2callback` (untuk mencoba di komputer sendiri)
3. Di **Audience**, klik **Publish app** supaya semua orang bisa login.

**3. Secrets di Streamlit Cloud**

Isi di **Settings > Secrets**. `cookie_secret` adalah teks acak buatan sendiri, minimal 32 karakter.

```toml
DATABASE_URL = "postgresql://..."

[auth]
redirect_uri = "https://NAMA-APLIKASI.streamlit.app/oauth2callback"
cookie_secret = "..."
client_id = "..."
client_secret = "..."
server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"
```

**4. Email (GitHub Actions)**

1. Di akun Gmail pengirim, aktifkan Verifikasi 2 Langkah, lalu buat **sandi aplikasi** di
   <https://myaccount.google.com/apppasswords>. Sebaiknya pakai Gmail khusus, karena alamatnya terlihat oleh penerima.
2. Di GitHub, buka **Settings > Secrets and variables > Actions**, lalu buat secret berikut:
   - `DATABASE_URL`: sama dengan langkah 1
   - `EMAIL_PENGIRIM`: alamat Gmail pengirim
   - `EMAIL_SANDI`: sandi aplikasi, bukan sandi akun
   - `ALAMAT_SITUS`: misalnya `https://NAMA-APLIKASI.streamlit.app`
3. Buka **Actions > Cek harga saham > Run workflow**. Email tes dikirim ke alamat pengirim saja.

Gmail membatasi jumlah email per hari (sekitar 500). Di repositori publik, GitHub mematikan jadwal setelah 60 hari
tanpa aktivitas, dan bisa diaktifkan lagi dari tab Actions.

## Kunci API (opsional)

Tanpa kunci, tab Ringkasan AI memakai template dan halaman menyebutkannya. Untuk memakai AI, isi
salah satu: `GEMINI_API_KEY` atau `OPENAI_API_KEY`.

- Lokal: salin `.env.example` menjadi `.env`, lalu isi.
- Streamlit Cloud: isi di **Settings > Secrets**, contohnya di `.streamlit/secrets.toml.example`.

Jangan pernah commit `.env` atau `secrets.toml`. Di aplikasi publik, semua pengunjung memakai kuota
kunci milikmu, jadi pasang batas biaya di akun penyedianya.

## Memasang di Streamlit Community Cloud

1. Push repositori ini ke GitHub.
2. Di [share.streamlit.io](https://share.streamlit.io), buat aplikasi baru dari repositori ini
   dengan berkas utama `app.py`.
3. Di **Advanced settings**, pilih **Python 3.12**.
4. Pastikan aplikasinya diatur publik supaya bisa dibuka siapa saja.
5. Untuk login dan email, lanjut ke "Mengaktifkan login dan email".

Aplikasi yang lama tidak dibuka akan "tidur" dan perlu dibangunkan pengunjung berikutnya.

## Cara kerja model

- **LSTM** (`utils/lstm_forecast.py`): memakai 60 hari harga penutupan terakhir, dua lapis LSTM (64 dan 32),
  dan dilatih khusus untuk saham yang dibuka. Dilatih di proses terpisah supaya memorinya langsung bebas.
  Hasilnya bisa sedikit berbeda setiap kali dilatih ulang.
- **Arah tren** (`utils/trend_classifier.py`): Random Forest. "Naik" berarti lebih dari +2% dan "Turun" di
  bawah -2% dalam 5 hari bursa.
- **Rekomendasi** (`utils/recommendation.py`): rumus terbuka dengan skor -75 sampai +75. LSTM hanya dihitung
  kalau lebih akurat dari tebakan "harga besok = harga hari ini".

## Batasan

- Data dari Yahoo Finance bisa terlambat, tidak lengkap, atau sementara tidak tersedia.
- Model hanya melihat harga, tidak tahu berita atau laporan keuangan.
- Rekomendasi belum pernah diuji terhadap hasil investasi sebenarnya.

## Untuk pengembang

```bash
python -m unittest discover tests    # sekitar 1 menit, tanpa internet
```

- `app.py`: halaman saham. `pages/`: halaman Saham Saya dan Bitcoin. `cek_harga.py`: pengecek email. `utils/`: perhitungan, tampilan,
  login (`akun.py`), dan database (`database.py`).
- Versi paket diatur di `requirements.in`. `requirements.txt` dibuat darinya dengan
  `uv pip compile requirements.in --universal --python-version 3.12 -o requirements.txt`.
