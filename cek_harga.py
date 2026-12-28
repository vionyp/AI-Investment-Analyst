"""
Pengecek harga yang mengirim email ke pengguna. Dijalankan GitHub Actions (.github/workflows/cek-harga.yml).

Environment:
    DATABASE_URL   alamat database, sama dengan yang dipakai situs
    EMAIL_PENGIRIM alamat Gmail pengirim
    EMAIL_SANDI    sandi aplikasi Gmail (bukan sandi akun)
    ALAMAT_SITUS   alamat situs, untuk tautan berhenti berlangganan

Log GitHub di repositori publik bisa dibaca siapa saja, jadi email, nama saham, dan pesan error asli
tidak pernah dicetak.
"""

from __future__ import annotations

import os
import smtplib
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, timedelta
from email.message import EmailMessage

from utils.bahasa import atur_bahasa, t
from utils.database import DatabaseGagal, buka_database, catat_terkirim, penerima_email
from utils.sinyal import Sinyal, ambil_penutupan, cek_sinyal

SECRET = ("DATABASE_URL", "EMAIL_PENGIRIM", "EMAIL_SANDI", "ALAMAT_SITUS")
# Sinyal yang sama baru dikirim lagi setelah hilang selama ini, supaya harga yang
# naik-turun di sekitar target tidak membanjiri email.
JEDA = timedelta(days=5)


def pilih_baru(aktif: list[Sinyal], terkirim: dict[str, str], hari: date) -> tuple[list[Sinyal], dict[str, str]]:
    """Sinyal yang belum dikirim, dan catatan yang baru."""
    baru = []
    catatan = {k: v for k, v in terkirim.items() if hari - date.fromisoformat(v) < JEDA}
    for sinyal in aktif:
        kunci = f"{sinyal.kode}:{sinyal.jenis}"
        if kunci not in catatan:
            baru.append(sinyal)
        catatan[kunci] = hari.isoformat()
    return baru, catatan


def buat_surat(judul: str, isi: str, pengirim: str, tujuan: str, tautan_berhenti: str | None = None) -> EmailMessage:
    surat = EmailMessage()
    surat["Subject"], surat["From"], surat["To"] = judul, f"{t('Analis Saham Indonesia', 'Indonesian Stock Analyst')} <{pengirim}>", tujuan
    isi += "\n\n" + t(
        "Data Yahoo Finance bisa terlambat. Bukan nasihat investasi.",
        "Yahoo Finance data may be delayed. Not financial advice.",
    )
    if tautan_berhenti:
        surat["List-Unsubscribe"] = f"<{tautan_berhenti}>"
        isi += "\n\n" + t("Berhenti menerima email ini", "Stop receiving these emails") + f": {tautan_berhenti}"
    surat.set_content(isi)
    return surat


@contextmanager
def server_email(pengirim: str, sandi: str) -> Iterator[smtplib.SMTP]:
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
        server.login(pengirim, sandi)
        yield server


def jalankan(tes: bool) -> int:
    url, pengirim, sandi, situs = (os.getenv(n, "").strip() for n in SECRET)
    kurang = [n for n in SECRET if not os.getenv(n, "").strip()]
    if kurang:
        print(f"Secret belum diisi: {', '.join(kurang)}. Lihat README.")
        return 1 if tes else 0
    mesin = buka_database(url)
    daftar_akun = penerima_email(mesin)
    print(f"Database tersambung. {len(daftar_akun)} akun menyalakan email.")

    if tes:
        with server_email(pengirim, sandi) as server:
            server.send_message(buat_surat("Tes notifikasi saham", "Email notifikasi sudah berfungsi.", pengirim, pengirim))
        print("Email tes terkirim ke alamat pengirim.")
        return 0

    harga = ambil_penutupan(tuple(sorted({s.kode for a in daftar_akun for s in a.daftar})))
    tanpa_harga = sum(h is None for h in harga.values())
    print(f"{len(harga)} saham dicek, {tanpa_harga} gagal diambil.")

    antrean = []
    for akun in daftar_akun:
        atur_bahasa(akun.bahasa)  # pesannya ditulis di cek_sinyal
        aktif = [
            x for s in akun.daftar if harga[s.kode] is not None for x in cek_sinyal(s, harga[s.kode]) if x.utama
        ]
        baru, catatan = pilih_baru(aktif, akun.terkirim, date.today())
        if baru:
            antrean.append((akun, baru, catatan))
        elif catatan != akun.terkirim:
            catat_terkirim(mesin, akun, catatan)

    terkirim = gagal = 0
    if antrean:
        with server_email(pengirim, sandi) as server:
            for akun, baru, catatan in antrean:
                atur_bahasa(akun.bahasa)
                judul = t("Notifikasi harga saham", "Stock price alert")
                tautan = f"{situs.rstrip('/')}/saham_saya?berhenti={akun.kode_berhenti}"
                isi = "\n\n".join(s.pesan for s in baru)
                try:
                    server.send_message(buat_surat(judul, isi, pengirim, akun.email, tautan))
                except (smtplib.SMTPRecipientsRefused, smtplib.SMTPDataError):
                    gagal += 1  # satu alamat bermasalah tidak menghentikan yang lain
                    continue
                # Dicatat setelah terkirim, supaya kiriman yang gagal dicoba lagi.
                catat_terkirim(mesin, akun, catatan)
                terkirim += 1
    print(f"{terkirim} email terkirim, {gagal} gagal.")
    return 1 if gagal or (harga and tanpa_harga == len(harga)) else 0


def main(tes: bool = False) -> int:
    try:
        return jalankan(tes)
    except smtplib.SMTPAuthenticationError:
        print("Gmail menolak login. Periksa EMAIL_PENGIRIM dan EMAIL_SANDI (harus sandi aplikasi).")
    except DatabaseGagal as error:
        print(f"Database gagal ({error}). Periksa DATABASE_URL.")
    except (OSError, smtplib.SMTPException) as error:
        print(f"Email gagal dikirim ({type(error).__name__}).")
    return 1


if __name__ == "__main__":
    sys.exit(main(tes="--tes" in sys.argv))
