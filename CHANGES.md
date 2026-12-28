# Catatan Perubahan

Tanggal: 26-27 Desember 2026. Belum di-commit, di-push, atau di-deploy.

## Yang belum lengkap

Instruksi yang diterima terpotong di bagian E, tepat setelah kata "Ticker". Sisa bagian E dan seluruh
bagian F tidak pernah terbaca. Dari bagian G hanya diketahui bahwa isinya README. Halaman Bitcoin
dibuat berdasarkan tebakan paling aman (lihat "Asumsi").

## Perbaikan

| No | Masalah | Perbaikan |
|---|---|---|
| 1 | Imbal dividen 100x terlalu besar | Yahoo sudah memberi angka dalam persen, jadi tidak dikali 100 lagi |
| 2 | Mata uang selalu `$` | Semua harga saham dalam Rp dengan format Indonesia |
| 3 | Perbandingan saham memakai tanggal yang salah | Data diambil sejak tanggal beli. Kalau saham belum tercatat saat itu, ada pesan |
| 4 | 5 hari terakhir dianggap "Sideways" | 5 hari itu tidak dipakai melatih, karena hasilnya belum diketahui |
| 5 | `.env` tidak pernah dibaca | Kunci dibaca dari `st.secrets`, lalu environment/`.env`. Tetap opsional |
| 6 | Model Gemini lama, gagal diam-diam | Memakai `gemini-helium`. Kalau AI gagal, halaman menyebut teksnya template |
| 7 | Ringkasan menyebut LSTM walau bobotnya 0 | Tidak disebut lagi |
| 8 | Data terlalu sedikit membuat error | Pesan ramah |
| 9 | Model dihitung ulang di setiap klik | Hasil disimpan 6 jam, dan LSTM hanya dilatih saat tabnya dibuka |
| 10 | Skor "/100" padahal maksimalnya 75 | Ditulis "-75 sampai +75" |
| 11 | README usang | Ditulis ulang, dengan screenshot dan tes otomatis |

## Fitur baru

- Khusus saham BEI: kotak pilih 56 saham populer, dan kode lain tetap bisa diketik.
- Seluruh tampilan, pesan, alasan, template, dan prompt AI berbahasa Indonesia.
- Halaman Bitcoin, disclaimer di kedua halaman, `jalankan.bat`, versi paket terkunci, dan konfigurasi Streamlit.
- 42 tes otomatis di `tests/`.

## Notifikasi harga (27 Desember 2026)

- Halaman **Saham Saya**: harga beli, target beli, dan target jual per saham. Notifikasi muncul di semua halaman.
- **Login Google dan database** ditambahkan atas permintaan pemilik, supaya pengunjung lain juga bisa menerima email.
  Ini mengubah aturan awal "tanpa login, tanpa database", tetapi login tetap opsional dan semua halaman tetap publik.
- Email mati sampai pengguna menyalakannya. Yang disimpan hanya ID Google, email, daftar saham, dan catatan kiriman.
- Dipilih Neon karena databasenya tidak dibekukan setelah seminggu sepi, tidak seperti paket gratis Supabase.
- Pilihan email memakai tombol, karena `st.toggle` dan `st.checkbox` tidak bereaksi pada klik mouse di Chrome headless
  (juga di halaman Streamlit kosong). Belum dipastikan apakah terjadi di browser biasa.
- Batas bawaan 15% (naik) dan 7% (turun) hanya titik awal yang umum, bukan hasil pengujian.
- Tanda "di luar kisaran normal" (Bollinger Bands dan RSI) diuji pada 56 saham selama 5 tahun, dilihat 20 hari bursa kemudian:

  | Kondisi | Jumlah | Rata-rata perubahan | Persentase naik |
  |---|---|---|---|
  | Semua hari | 64.286 | +0,60% | 47% |
  | Di bawah normal (RSI < 35) | 1.268 | +0,90% | 50% |
  | Di atas normal (RSI > 70) | 995 | +1,80% | 48% |

  Bedanya kecil, dan harga "di atas normal" tidak cenderung turun. Karena itu tanda ini hanya ditampilkan sebagai info.
- `jalankan.bat` sekarang menutup jendela lamanya sendiri, karena versi lama yang masih jalan bisa tetap muncul di browser.
- WhatsApp tidak dipakai karena jalur resminya butuh akun bisnis dan pesannya bisa berbayar.
- Diuji di Chrome dengan Postgres 16 dan penyedia login tiruan di komputer sendiri. **Belum diuji** dengan login Google
  asli, Neon, Gmail, atau GitHub Actions.

## Pilihan bahasa (28 Desember 2026)

- Menu samping punya pilihan Indonesia (bawaan) dan English. Format angka dan tanggal ikut berubah.
- Pilihannya diingat di browser, dan di akun kalau login. Email memakai bahasa pilihan penggunanya.
- Teksnya ditulis berpasangan, `t("Harga", "Price")`, di `utils/bahasa.py`.

## LSTM: waktu dan memori

Rumus dan model tidak diubah. Yang diubah hanya cara menjalankannya: sekarang di proses terpisah
(`utils/prediksi.py`), satu per satu. Sebelumnya memori naik setiap kali melatih (528, 603, lalu 672 MB).

Diukur di laptop Windows 8 inti, saham BBCA:

| Rentang | Jumlah hari | Waktu | Memori puncak proses LSTM |
|---|---|---|---|
| 6 bulan | 130 | 13,6 detik | 520 MB |
| 2 tahun | 476 | 9,8 detik | 506 MB |
| 5 tahun | 1.200 | 13,2 detik | 530 MB |
| Semua | 5.558 | 25,8 detik | 532 MB |

- Aplikasinya sendiri memakai sekitar 240 MB, jadi totalnya sekitar 770 MB selama melatih, lalu turun lagi.
- Streamlit Cloud menjamin 690 MB dan mengizinkan sampai 2,7 GB. Jadi seharusnya muat, tetapi puncaknya
  melewati batas yang dijamin. **Belum diuji di Streamlit Cloud**, dan di sana pasti lebih lambat.
- Kalau banyak orang membuka saham berbeda bersamaan, mereka mengantre.

## Asumsi

- **Bitcoin** memakai `BTC-USD` karena Yahoo tidak punya harga rupiahnya. Harga utama dikonversi ke rupiah
  dengan kurs Yahoo, sedangkan grafik tetap dalam dolar AS. Tidak ada prediksi atau rekomendasi.
- **Daftar saham populer** bukan daftar LQ45 resmi, karena isi LQ45 berubah berkala.
- **OpenAI**: `gpt-4o-mini` akan dimatikan 14 Januari 2027, jadi diganti `gpt-6-luna`.
- **Suku bunga bebas risiko 2%** di rasio Sharpe tidak diubah karena termasuk rumus. Angka itu mungkin
  terlalu rendah untuk Indonesia.
- Penghitungan skor rekomendasi tidak diubah.

## Yang perlu diketahui

- Panggilan AI hanya diuji dengan server tiruan, belum dengan kunci asli.
- Profil perusahaan masih berbahasa Inggris karena teksnya dari Yahoo, dan sudah diberi keterangan. Beberapa
  teks bawaan Streamlit, seperti "Add:" di kotak pilih, juga masih bahasa Inggris.
- Akurasi LSTM hampir sama dengan tebakan "harga besok = harga hari ini", dan hasilnya sedikit berubah setiap
  dilatih ulang. Contohnya BBCA: -0,65% di satu latihan dan -1,88% di latihan lain.
- Folder `venv/` yang lama tidak dihapus dan tidak dipakai lagi. Aplikasi sekarang memakai `.venv/`.
