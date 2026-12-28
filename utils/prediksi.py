"""
Menjalankan LSTM di proses terpisah.

TensorFlow memakai banyak memori, dan pemakaiannya terus naik setiap kali model dilatih.
Dengan proses terpisah, semua memori itu dikembalikan begitu prediksi selesai, sehingga
aplikasi tetap muat di hosting gratis. Model dan rumusnya ada di `utils/lstm_forecast.py`.
"""

from __future__ import annotations

import os
import pickle
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

AKAR_PROYEK = Path(__file__).resolve().parents[1]
BATAS_DETIK = 600

# Satu latihan dalam satu waktu, supaya beberapa pengunjung tidak menghabiskan memori.
_ANTREAN = threading.Lock()


class PrediksiGagal(RuntimeError):
    """Proses latihan berhenti atau terlalu lama."""


@dataclass
class ForecastResult:
    """Everything the UI needs to render a forecast."""

    forecast_dates: pd.DatetimeIndex
    forecast_values: np.ndarray
    lower_band: np.ndarray
    upper_band: np.ndarray
    # Out-of-sample (held-out test set) one-day-ahead errors of the LSTM.
    mae: float
    rmse: float
    mape: float
    # Same errors for the naive "tomorrow = today" baseline on the same days.
    baseline_mae: float
    baseline_rmse: float
    baseline_mape: float
    # Share of test days where the LSTM got the direction (up/down) right.
    directional_accuracy: float
    n_test_days: int

    @property
    def beats_baseline(self) -> bool:
        """True if the LSTM's out-of-sample RMSE is lower than the naive baseline's."""
        return self.rmse < self.baseline_rmse


def latih_dan_prediksi(harga_penutupan: pd.Series) -> ForecastResult:
    """
    Latih LSTM dan buat prediksi 7 hari bursa.

    Raises:
        ValueError: data terlalu sedikit.
        PrediksiGagal: prosesnya gagal.
    """
    with _ANTREAN:
        try:
            proses = subprocess.run(
                [sys.executable, "-m", "utils.lstm_forecast"],
                input=pickle.dumps(harga_penutupan),
                capture_output=True,
                cwd=AKAR_PROYEK,
                env={**os.environ, "TF_CPP_MIN_LOG_LEVEL": "3"},
                timeout=BATAS_DETIK,
            )
        except (subprocess.TimeoutExpired, OSError) as error:
            raise PrediksiGagal(type(error).__name__) from error
    if proses.returncode != 0:
        raise PrediksiGagal(proses.stderr.decode(errors="replace")[-2000:])
    hasil = pickle.loads(proses.stdout)
    if isinstance(hasil, ValueError):
        raise hasil
    return hasil
