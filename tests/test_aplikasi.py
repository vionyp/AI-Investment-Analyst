"""
Tes tanpa internet. Jalankan dari folder proyek:
    python -m unittest discover tests
"""

import re
import smtplib
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
from streamlit.testing.v1 import AppTest

AKAR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AKAR))

import cek_harga
from utils import ai_summary
from utils.akun import Pengguna
from utils.bahasa import atur_bahasa
from utils.ai_summary import SummaryContext, build_prompt, generate_ai_summary
from utils import database as db
from utils.data_loader import CompanyProfile, DataLoader, DataTidakDitemukan, GagalMengambilData
from utils.format_id import angka, persen, rupiah, tanggal, uang_ringkas
from utils.portfolio import simulate_investment
from utils.prediksi import PrediksiGagal, latih_dan_prediksi
from utils.recommendation import generate_recommendation
from utils.risk import analyze_risk
from utils.sinyal import SahamSaya, Sinyal, cek_sinyal, dari_json, ke_json, rapikan_daftar
from utils.saham_idx import normalisasi_kode, simbol_yahoo
from utils.trend_classifier import TrendResult, _label_future_trend


def riwayat_palsu(hari=300, akhir=None):
    acak = np.random.default_rng(1)
    indeks = pd.bdate_range(end=akhir or date.today(), periods=hari)
    tutup = pd.Series(5000 * np.exp(np.cumsum(acak.normal(0, 0.015, hari))), index=indeks)
    return pd.DataFrame(
        {"Open": tutup, "High": tutup * 1.01, "Low": tutup * 0.99, "Close": tutup, "Volume": 1000}, index=indeks
    )


def aplikasi():
    """AppTest baru. Tiap AppTest punya server tiruan sendiri, jadi komponen browser didaftarkan ulang."""
    for modul in ("utils.pantauan", "utils.tampilan"):
        sys.modules.pop(modul, None)
    return AppTest.from_file(str(AKAR / "app.py"), default_timeout=60)


PROFIL = CompanyProfile("PT Contoh Tbk", "Financial Services", 5950.0, 7.311e14, 12.32, 6.07, 8175.0, 5000.0, "Text")


class FormatTests(unittest.TestCase):
    def test_format_indonesia(self):
        self.assertEqual(rupiah(5950), "Rp5.950")
        self.assertEqual(rupiah(-1234.5, 2), "-Rp1.234,50")
        self.assertEqual(rupiah(12, tanda=True), "+Rp12")
        self.assertEqual(persen(6.07), "6,07%")
        self.assertEqual(angka(None), "–")
        self.assertEqual(angka(float("nan")), "–")
        self.assertEqual(uang_ringkas(731113626533888), "Rp731,11 triliun")
        self.assertEqual(tanggal(date(2026, 8, 5)), "5 Agu 2026")


class KodeTests(unittest.TestCase):
    def test_normalisasi(self):
        for teks in ("BBCA", "bbca", " BBCA.JK ", "bbca.jk", "BBCA · Bank Central Asia"):
            self.assertEqual(normalisasi_kode(teks), "BBCA")
        self.assertEqual(simbol_yahoo("BBCA"), "BBCA.JK")

    def test_kode_salah(self):
        for teks in ("", None, "BB", "BBCA.US", "^JKSE", "BBCA; x", "BTC-USD"):
            with self.assertRaises(ValueError):
                normalisasi_kode(teks)


class PerhitunganTests(unittest.TestCase):
    def test_label_hari_terakhir_kosong(self):
        label = _label_future_trend(riwayat_palsu(100)["Close"], horizon=5)
        self.assertTrue(label.iloc[-5:].isna().all())
        self.assertFalse(label.iloc[:-5].isna().any())

    def test_simulasi_menolak_tanggal_sebelum_data(self):
        data = riwayat_palsu(100)
        with self.assertRaisesRegex(ValueError, "Data harga baru tersedia mulai"):
            simulate_investment(data, "BBCA", 1e6, date(2005, 1, 3))
        hasil = simulate_investment(data, "BBCA", 1e6, data.index[0].date())
        self.assertAlmostEqual(hasil.return_pct, (data["Close"].iloc[-1] / data["Close"].iloc[0] - 1) * 100, 1)

    def test_rekomendasi(self):
        risiko = analyze_risk(riwayat_palsu()["Close"])
        risiko.risk_score = 0
        naik = TrendResult("Naik", 1.0, {}, 0.5)
        turun = TrendResult("Turun", 1.0, {}, 0.5)
        beli = generate_recommendation(100, 20, 1, 200, naik, risiko)
        self.assertEqual((beli.action, beli.score), ("BELI", 75))
        jual = generate_recommendation(100, 80, -1, 50, turun, risiko)
        self.assertEqual((jual.action, jual.score), ("JUAL", -75))
        # Prediksi yang kalah dari tebakan sederhana atau tidak ada: bobotnya nol.
        for prediksi, unggul in ((200, False), (None, False)):
            self.assertEqual(generate_recommendation(100, 50, 1, prediksi, naik, risiko, unggul).score, 35)


class PrediksiTests(unittest.TestCase):
    """Melatih LSTM sungguhan di proses terpisah (sekitar 15 detik)."""

    def test_prediksi(self):
        harga = riwayat_palsu(200)["Close"]
        hasil = latih_dan_prediksi(harga)
        self.assertEqual(len(hasil.forecast_values), 7)
        self.assertTrue((hasil.lower_band < hasil.forecast_values).all())
        self.assertTrue((hasil.forecast_values < hasil.upper_band).all())
        self.assertGreater(hasil.forecast_dates[0], harga.index[-1])
        self.assertNotIn("tensorflow", sys.modules)

    def test_data_kurang(self):
        with self.assertRaisesRegex(ValueError, "terlalu sedikit"):
            latih_dan_prediksi(riwayat_palsu(60)["Close"])


class NotifikasiTests(unittest.TestCase):
    def jenis(self, harga, **isi):
        data = pd.Series([1000.0, harga])
        return [s.jenis for s in cek_sinyal(SahamSaya("BBCA", **isi), data)]

    def test_batas(self):
        self.assertEqual(self.jenis(900, target_beli=900), ["target_beli"])
        self.assertEqual(self.jenis(901, target_beli=900), [])
        self.assertEqual(self.jenis(1200, target_jual=1200), ["target_jual"])
        self.assertEqual(self.jenis(1160, harga_beli=1000), ["untung"])
        self.assertEqual(self.jenis(1160, harga_beli=1000, target_jual=1300), [])  # target sendiri lebih penting
        self.assertEqual(self.jenis(920, harga_beli=1000), ["rugi"])
        self.assertEqual(self.jenis(950, harga_beli=1000), [])

    def test_di_luar_kisaran_normal(self):
        datar = [1000.0 + i % 2 for i in range(40)]
        for akhir, jenis in ((900.0, "bawah_normal"), (1100.0, "atas_normal")):
            (sinyal,) = cek_sinyal(SahamSaya("BBCA"), pd.Series(datar + [akhir]))
            self.assertEqual((sinyal.jenis, sinyal.utama), (jenis, False))

    def test_daftar(self):
        daftar = rapikan_daftar([{"kode": "bbca", "harga_beli": 5000.0, "target_beli": float("nan")}, {"kode": None}])
        self.assertEqual(daftar, [SahamSaya("BBCA", 5000.0)])
        self.assertEqual(dari_json(ke_json(daftar)), daftar)
        for salah in (
            [{"kode": "BBCA"}, {"kode": "bbca"}],
            [{"kode": "BBCA", "harga_beli": -1}],
            [{"kode": "BBCA", "target_beli": 10, "target_jual": 5}],
            [{"kode": None, "harga_beli": 5}],
        ):
            with self.assertRaises(ValueError):
                rapikan_daftar(salah)

    def test_halaman(self):
        app = aplikasi()
        app.session_state["daftar_saham"] = [SahamSaya("BBCA", target_beli=99999.0)]
        with patch("utils.sinyal.ambil_penutupan", side_effect=lambda k: dict.fromkeys(k, riwayat_palsu()["Close"])):
            app.run()
            self.assertIn("target belimu", app.info[0].value)
            app.switch_page("pages/saham_saya.py").run()
            self.assertIn("Saham Saya", app.title[0].value)
            app.selectbox(key="kode_pantau").set_value("TLKM").run()
            app.number_input(key="harga_beli_TLKM").set_value(3000).run()
            next(b for b in app.button if b.label == "Simpan").click().run()
            self.assertEqual(app.session_state["daftar_saham"][1], SahamSaya("TLKM", 3000.0))
            app.button(key="hapus_BBCA").click().run()
            self.assertEqual([s.kode for s in app.session_state["daftar_saham"]], ["TLKM"])
        self.assertFalse(app.exception)


class DenganDatabase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.mesin = db.buka_database(f"sqlite:///{folder.name}/tes.db")
        self.addCleanup(self.mesin.dispose)

    def isi(self, id="1", aktif=True, **saham):
        daftar = [SahamSaya("BBCA", **(saham or {"target_beli": 2000.0}))]
        db.ubah_daftar(self.mesin, id, f"{id}@contoh.id", lambda _: daftar)
        return db.atur_email(self.mesin, id, f"{id}@contoh.id", aktif)

    def akun(self, id="1"):
        return db.ambil_akun(self.mesin, id, f"{id}@contoh.id")


class DatabaseTests(DenganDatabase):
    def test_akun_terpisah(self):
        self.isi("1")
        self.assertEqual(self.akun("2").daftar, [])
        self.isi("2", harga_beli=5.0)
        db.hapus_akun(self.mesin, "2")
        self.assertEqual(self.akun("2").daftar, [])
        self.assertEqual(self.akun("1").daftar, [SahamSaya("BBCA", target_beli=2000.0)])

    def test_perubahan_salah_tidak_tersimpan(self):
        self.isi()

        def salah(_):
            raise ValueError

        with self.assertRaises(ValueError):
            db.ubah_daftar(self.mesin, "1", "1@contoh.id", salah)
        self.assertEqual(len(self.akun().daftar), 1)

    def test_berhenti_email(self):
        kode = self.isi().kode_berhenti
        self.isi("2")
        self.assertFalse(db.berhenti_email(self.mesin, "ngawur"))
        self.assertTrue(db.berhenti_email(self.mesin, kode))
        self.assertEqual([a.id for a in db.penerima_email(self.mesin)], ["2"])

    def test_target_berubah_dikabari_lagi(self):
        akun = self.isi()
        db.catat_terkirim(self.mesin, akun, {"BBCA:target_beli": "2026-01-01"})
        self.assertTrue(self.akun().terkirim)
        self.isi(target_beli=1500.0)
        self.assertEqual(self.akun().terkirim, {})
        # Catatan dari pengecek yang masih memakai daftar lama diabaikan.
        db.catat_terkirim(self.mesin, akun, {"BBCA:target_beli": "2026-01-01"})
        self.assertEqual(self.akun().terkirim, {})

    def test_tabel_lama_ditambah_bahasa(self):
        with self.mesin.begin() as koneksi:
            koneksi.execute(db.text("DROP TABLE pengguna"))
            koneksi.execute(db.text(db.TABEL.replace("UNIQUE,", "UNIQUE").replace("bahasa TEXT NOT NULL DEFAULT 'id'", "")))
        for _ in range(2):
            db.buka_database(str(self.mesin.url)).dispose()
        self.assertEqual(self.isi().bahasa, "id")

    def test_database_mati(self):
        with self.assertLogs("utils.database", "WARNING") as log, self.assertRaises(db.DatabaseGagal):
            db.buka_database("sqlite:////folder/rahasia/tidak/ada.db")
        self.assertNotIn("rahasia", "".join(log.output))


class EmailTests(DenganDatabase):
    def cek(self, server, harga=1000.0, **argumen):
        env = {"DATABASE_URL": "x", "EMAIL_PENGIRIM": "a@contoh.id", "EMAIL_SANDI": "x", "ALAMAT_SITUS": "https://s.id/"}
        with (
            patch.dict("os.environ", env),
            patch("cek_harga.buka_database", return_value=self.mesin),
            patch("cek_harga.ambil_penutupan", side_effect=lambda k: dict.fromkeys(k, pd.Series([harga]))),
            patch("cek_harga.smtplib.SMTP_SSL") as smtp,
            patch("builtins.print") as cetak,
        ):
            smtp.return_value.__enter__.return_value = server
            hasil = cek_harga.main(**argumen)
        self.assertNotIn("contoh.id", str(cetak.call_args_list))
        self.assertNotIn("BBCA", str(cetak.call_args_list))
        return hasil

    def test_jeda(self):
        s = [Sinyal("BBCA", "untung", "x", True)]
        baru, catatan = cek_harga.pilih_baru(s, {}, date(2026, 1, 1))
        self.assertEqual(baru, s)
        self.assertEqual(cek_harga.pilih_baru(s, catatan, date(2026, 1, 4))[0], [])
        self.assertEqual(cek_harga.pilih_baru(s, catatan, date(2026, 1, 7))[0], s)

    def test_tiap_orang_dapat_miliknya(self):
        self.isi("1")
        self.isi("2", target_beli=500.0)  # belum tersentuh
        self.isi("3", aktif=False)
        akun = self.isi("4", target_jual=900.0)
        server = MagicMock()
        self.assertEqual((self.cek(server), self.cek(server)), (0, 0))
        surat = {s.args[0]["To"]: s.args[0] for s in server.send_message.call_args_list}
        self.assertEqual((server.send_message.call_count, set(surat)), (2, {"1@contoh.id", "4@contoh.id"}))
        self.assertIn(f"https://s.id/saham_saya?berhenti={akun.kode_berhenti}", surat["4@contoh.id"]["List-Unsubscribe"])
        self.assertIn("target jualmu", surat["4@contoh.id"].get_content())

    def test_bahasa_surat(self):
        self.isi("1")
        self.isi("2")
        db.simpan_bahasa(self.mesin, "1", "en")
        server = MagicMock()
        self.cek(server)
        en, id = (s.args[0] for s in server.send_message.call_args_list)
        self.assertEqual((en["Subject"], id["Subject"]), ("Stock price alert", "Notifikasi harga saham"))
        self.assertIn("buy target of Rp2,000", en.get_content())
        self.assertIn("target belimu Rp2.000", id.get_content())

    def test_gagal_dicoba_lagi(self):
        self.isi("1")
        self.isi("2")
        server = MagicMock()
        server.send_message.side_effect = [smtplib.SMTPRecipientsRefused({"1@contoh.id": (550, b"x")}), None]
        self.assertEqual(self.cek(server), 1)
        server.send_message.side_effect = None
        self.assertEqual(self.cek(server), 0)
        self.assertEqual(server.send_message.call_args.args[0]["To"], "1@contoh.id")
        self.assertEqual(server.send_message.call_count, 3)

    def test_tes_hanya_ke_pengirim(self):
        self.isi()
        server = MagicMock()
        self.assertEqual(self.cek(server, tes=True), 0)
        self.assertEqual([s.args[0]["To"] for s in server.send_message.call_args_list], ["a@contoh.id"])


class LoginTests(DenganDatabase):
    """Halaman Saham Saya dengan login tiruan."""

    def buka(self, orang="1", mati=False, **query):
        for tambalan in (
            patch("utils.akun.login_tersedia", return_value=True),
            patch("utils.akun.pengguna", return_value=Pengguna(orang, f"{orang}@contoh.id") if orang else None),
            patch("utils.akun.database", side_effect=db.DatabaseGagal if mati else lambda: self.mesin),
            patch("utils.sinyal.ambil_penutupan", side_effect=lambda k: dict.fromkeys(k, riwayat_palsu()["Close"])),
        ):
            tambalan.start()
            self.addCleanup(tambalan.stop)
        app = aplikasi()
        app.session_state["daftar_saham"] = []
        app.query_params.update(query)
        app.switch_page("pages/saham_saya.py").run()
        self.assertFalse(app.exception, app.exception)
        return app

    def tekan(self, app, label):
        next(b for b in app.button if b.label == label).click().run()
        self.assertFalse(app.exception, app.exception)

    def test_belum_login(self):
        app = self.buka(orang=None)
        self.assertIn("Masuk dengan Google", [b.label for b in app.button])
        self.assertNotIn("Nyalakan email", [b.label for b in app.button])

    def test_simpan_ke_akun(self):
        app = self.buka()
        self.tekan(app, "Nyalakan email")
        app.selectbox(key="kode_pantau").set_value("TLKM").run()
        app.number_input(key="harga_beli_TLKM").set_value(3000).run()
        self.isi(aktif=True)  # perangkat lain menambah BBCA sementara halaman ini terbuka
        self.tekan(app, "Simpan")
        self.assertEqual([s.kode for s in self.akun().daftar], ["BBCA", "TLKM"])
        self.assertTrue(self.akun().email_aktif)
        self.assertIn("Matikan email", [b.label for b in app.button])
        app.button(key="hapus_TLKM").click().run()
        self.assertEqual([s.kode for s in self.akun().daftar], ["BBCA"])
        self.assertEqual(app.session_state["daftar_saham"], [])

    def test_bahasa_ikut_akun(self):
        self.isi()
        app = self.buka()
        app.selectbox(key="pilih_bahasa").set_value("en").run()
        self.assertEqual(app.title[0].value, "🔔 My Stocks")
        self.assertEqual(self.akun().bahasa, "en")
        # Perangkat lain yang belum pernah memilih bahasa mengikuti akunnya.
        self.assertEqual(self.buka().title[0].value, "🔔 My Stocks")

    def test_pindahkan_dari_browser(self):
        app = self.buka()
        app.session_state["daftar_saham"] = [SahamSaya("TLKM", 3000.0)]
        app.run()
        self.assertEqual(self.akun().daftar, [])
        self.tekan(app, "Pindahkan ke akunku")
        self.assertEqual(self.akun().daftar, [SahamSaya("TLKM", 3000.0)])
        self.assertEqual(app.session_state["daftar_saham"], [])

    def test_tautan_berhenti(self):
        kode = self.isi().kode_berhenti
        app = self.buka(orang=None, berhenti=kode)
        self.assertTrue(self.akun().email_aktif)  # membuka tautan saja belum mematikan
        self.tekan(app, "Ya, hentikan email")
        self.assertFalse(self.akun().email_aktif)

    def test_hapus_akun(self):
        self.isi()
        app = self.buka()
        self.assertNotIn("Ya, hapus semua", [b.label for b in app.button])
        self.tekan(app, "Hapus akun")
        with patch("streamlit.logout") as keluar:
            self.tekan(app, "Ya, hapus semua")
        keluar.assert_called_once()
        self.assertEqual(self.akun().daftar, [])

    def test_database_mati(self):
        app = self.buka(mati=True)
        self.assertTrue(any("tidak bisa dimuat" in e.value for e in app.error))
        self.assertNotIn("kode_pantau", [s.key for s in app.selectbox])


class RingkasanTests(unittest.TestCase):
    def konteks(self, perubahan=1.5):
        return SummaryContext("BBCA", 5950, 50, "naik", 5900, 5800, perubahan, "Naik", 40, 20, "TAHAN")

    def test_tanpa_kunci_memakai_template(self):
        hasil = generate_ai_summary(self.konteks(), {})
        self.assertEqual((hasil.source, hasil.failed), ("template", ()))
        self.assertIn("LSTM", hasil.text)

    def test_prediksi_tak_andal_tidak_disebut(self):
        self.assertNotIn("LSTM", generate_ai_summary(self.konteks(None), {}).text)
        self.assertIn("tidak dapat diandalkan", build_prompt(self.konteks(None)))

    def test_ai_gagal_diberitahukan(self):
        def gagal(*_):
            raise RuntimeError("kunci-rahasia")

        with patch.dict(ai_summary.PROVIDERS, {"Google Gemini": gagal}):
            with self.assertLogs("utils.ai_summary", "WARNING") as log:
                hasil = generate_ai_summary(self.konteks(), {"Google Gemini": "kunci-rahasia"})
        self.assertEqual((hasil.source, hasil.failed), ("template", ("Google Gemini",)))
        self.assertNotIn("kunci-rahasia", "".join(log.output))


class HalamanTests(unittest.TestCase):
    """Membuka halaman sungguhan dengan data palsu."""

    def buka(self, kode="BBCA", harga=None, profil=PROFIL, tab=None):
        for nama, nilai in (("fetch_history", harga), ("fetch_profile", profil)):
            efek = {"side_effect": nilai} if isinstance(nilai, Exception) else {"return_value": nilai}
            tambalan = patch.object(DataLoader, nama, **efek)
            tambalan.start()
            self.addCleanup(tambalan.stop)
        import streamlit as st

        st.cache_data.clear()
        app = aplikasi()
        if kode:
            app.session_state["analisis"] = (kode, "2y")
        if tab:
            app.session_state["tab_saham"] = tab
        app.run()
        self.assertFalse(app.exception, app.exception)
        self.assertIn("Bukan nasihat investasi", app.warning[0].value)
        return app

    def test_halaman_awal(self):
        self.assertIn("Analis Saham Indonesia", self.buka(kode=None).title[0].value)

    def test_analisis(self):
        app = self.buka("bbca.jk", riwayat_palsu())
        self.assertEqual(app.title[0].value, "PT Contoh Tbk (BBCA)")
        nilai = {m.label: m.value for m in app.metric}
        self.assertEqual(nilai["Harga"], "Rp5.950")
        self.assertEqual(nilai["Imbal Dividen"], "6,07%")

    def test_lstm_hanya_jalan_di_tab_yang_butuh(self):
        with patch("utils.prediksi.latih_dan_prediksi", side_effect=PrediksiGagal("x")) as latih:
            for tab in ("Grafik Harga", "Indikator Teknikal", "Arah Tren", "Analisis Risiko", "Simulasi Investasi"):
                self.buka("BBCA", riwayat_palsu(), tab=tab)
            latih.assert_not_called()
            app = self.buka("BBCA", riwayat_palsu(), tab="Rekomendasi")
            latih.assert_called_once()
        self.assertTrue(any("sedang tidak bisa dijalankan" in w.value for w in app.warning))
        self.assertTrue(any("Prediksi LSTM tidak tersedia" in m.value for m in app.markdown))

    def test_pesan_ramah(self):
        app = self.buka("ZZZZ", DataTidakDitemukan())
        self.assertIn("tidak ditemukan", app.error[0].value)
        app = self.buka("BBCA", GagalMengambilData())
        self.assertIn("Coba lagi", app.error[0].value)
        app = self.buka("AB", riwayat_palsu())
        self.assertIn("4 huruf", app.error[0].value)
        app = self.buka("ZZZZ", riwayat_palsu(10))
        self.assertIn("belum cukup", app.warning[1].value)

    def test_profil_gagal_tetap_jalan(self):
        app = self.buka("BBCA", riwayat_palsu(), GagalMengambilData())
        self.assertIn("Bank Central Asia", app.title[0].value)

    def test_data_pendek_di_setiap_tab(self):
        # 40 hari: cukup untuk grafik, belum cukup untuk melatih model.
        for tab in ("Prediksi Harga", "Arah Tren", "Ringkasan AI", "Rekomendasi", "Simulasi Investasi"):
            with self.subTest(tab=tab):
                self.buka("BBCA", riwayat_palsu(40), tab=tab)

    def test_bahasa_inggris(self):
        indonesia = re.compile(r"\b(yang|tidak|harga|saham|untuk|dari|dan|belum|bisa|ini|hari|nilai|makin|pilih)\b", re.I)

        def periksa(app):
            self.assertFalse(app.exception, app.exception)
            jenis = ("title", "subheader", "markdown", "caption", "info", "warning", "error", "success", "metric", "button")
            for e in (e for j in jenis for e in getattr(app, j)):
                self.assertNotRegex(f"{getattr(e, 'label', '')} {getattr(e, 'value', '')}", indonesia)

        self.addCleanup(atur_bahasa, None)
        app = self.buka("BBCA", riwayat_palsu(), tab="Arah Tren")
        with patch("utils.prediksi.latih_dan_prediksi", side_effect=PrediksiGagal("x")):
            app.selectbox(key="pilih_bahasa").set_value("en").run()
            atur_bahasa("en")  # AppTest membaca label pilihan di thread tes ini
            self.assertEqual(app.selectbox(key="periode_saham_en").value, "2y")
            self.assertEqual(app.session_state["tab_saham"], "Trend Direction")  # tetap di tab yang sama
            self.assertEqual({m.label: m.value for m in app.metric}["Price"], "Rp5,950")
            for tab in ("Price Chart", "Technical Indicators", "Price Forecast", "Risk Analysis", "AI Summary",
                        "Recommendation", "Investment Simulation"):
                app.session_state["tab_saham"] = tab
                periksa(app.run())
            for halaman in ("pages/bitcoin.py", "pages/saham_saya.py"):
                app.session_state["daftar_saham"] = [SahamSaya("BBCA", 5000.0, 99999.0)]
                periksa(app.switch_page(halaman).run())
            self.assertEqual(app.title[0].value, "🔔 My Stocks")

    def test_kebijakan_privasi(self):
        app = aplikasi().run()
        self.assertIn("Kebijakan Privasi", [e.proto.label for e in app.main.get("page_link")])
        for bahasa, judul, isi in (("id", "Kebijakan Privasi", "Hapus akun"), ("en", "Privacy Policy", "Delete account")):
            app = aplikasi()
            app.query_params["lang"] = bahasa
            app.switch_page("pages/kebijakan_privasi.py").run()
            self.assertFalse(app.exception, app.exception)
            self.assertIn(judul, app.title[0].value)
            self.assertIn(isi, " ".join(m.value for m in app.markdown))

    def test_tautan_bahasa(self):
        self.addCleanup(atur_bahasa, None)
        app = aplikasi()
        app.query_params["lang"] = "en"
        self.assertIn("Indonesian Stock Analyst", app.run().title[0].value)
        atur_bahasa("en")
        app.selectbox(key="pilih_bahasa").set_value("id").run()
        self.assertIn("Analis Saham Indonesia", app.title[0].value)
        self.assertNotIn("lang", app.query_params)

    def test_bitcoin(self):
        self.buka(kode=None, harga=riwayat_palsu())
        app = aplikasi()
        app.switch_page("pages/bitcoin.py").run()
        self.assertFalse(app.exception, app.exception)
        self.assertIn("Bitcoin", app.title[0].value)
        self.assertIn("Bukan nasihat investasi", app.warning[0].value)


if __name__ == "__main__":
    unittest.main()
