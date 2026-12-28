"""
Modul pendukung aplikasi Analis Saham Indonesia.

    data_loader       - Mengambil harga dan profil dari Yahoo Finance.
    saham_idx         - Daftar saham populer dan normalisasi kode saham BEI.
    format_id         - Format angka, rupiah, persen, dan tanggal Indonesia.
    tampilan          - Bagian yang dipakai semua halaman: disclaimer, menu, cache, kunci API.
    sinyal            - Aturan notifikasi harga.
    pantauan          - Daftar saham pengunjung dan notifikasinya di situs.
    indicators        - Indikator teknikal (RSI, MACD, Bollinger Bands, EMA, ATR).
    charts            - Grafik Plotly.
    risk              - Statistik risiko dan imbal hasil.
    lstm_forecast     - Model LSTM untuk prediksi harga.
    prediksi          - Menjalankan LSTM di proses terpisah supaya hemat memori.
    trend_classifier  - Memperkirakan arah tren: Turun, Mendatar, atau Naik.
    recommendation    - Menggabungkan sinyal menjadi BELI, TAHAN, atau JUAL.
    ai_summary        - Ringkasan dari model AI, atau template kalau AI tidak tersedia.
    portfolio         - Simulasi investasi dan perbandingan saham.
"""
