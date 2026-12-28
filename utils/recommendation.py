"""
Menggabungkan indikator teknikal, prediksi LSTM, klasifikasi tren, dan skor risiko
menjadi satu rekomendasi BELI / TAHAN / JUAL, lengkap dengan alasannya.

Rekomendasi berasal dari rumus sederhana atas data historis. Ini BUKAN nasihat investasi.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from utils.format_id import angka, persen
from utils.risk import RiskMetrics
from utils.trend_classifier import TrendResult

# Skor terbesar yang mungkin: RSI 15 + MACD 10 + LSTM 25 + tren 25.
SKOR_MAKSIMAL = 75


@dataclass
class Recommendation:
    """Hasil akhir yang ditampilkan ke pengguna."""

    action: str  # "BELI", "TAHAN", atau "JUAL"
    score: float  # -SKOR_MAKSIMAL sampai +SKOR_MAKSIMAL
    reasons: list[str] = field(default_factory=list)


def _score_from_rsi(rsi_value: float) -> tuple[float, str]:
    """Jenuh jual mendukung beli, jenuh beli mendukung jual."""
    if rsi_value >= 70:
        return -15.0, f"RSI {angka(rsi_value, 1)}: kondisi jenuh beli (overbought)."
    if rsi_value <= 30:
        return 15.0, f"RSI {angka(rsi_value, 1)}: kondisi jenuh jual (oversold)."
    return 0.0, f"RSI {angka(rsi_value, 1)}: masih di rentang netral."


def _score_from_macd(macd_hist_last: float) -> tuple[float, str]:
    """Tanda histogram MACD sebagai sinyal momentum."""
    if macd_hist_last > 0:
        return 10.0, "Histogram MACD positif: momentum cenderung naik."
    if macd_hist_last < 0:
        return -10.0, "Histogram MACD negatif: momentum cenderung turun."
    return 0.0, "Histogram MACD mendekati nol: momentum belum jelas."


def _score_from_forecast(
    current_price: float, forecast_last: float | None, beats_baseline: bool
) -> tuple[float, str]:
    """
    Perkiraan imbal hasil dari LSTM, diskalakan dan dibatasi.

    Kalau LSTM kalah dari tebakan sederhana "harga besok = harga hari ini" pada data uji,
    modelnya belum terbukti bisa memprediksi, jadi bobotnya nol.
    """
    if forecast_last is None:
        return 0.0, "Prediksi LSTM tidak tersedia, jadi tidak dihitung."
    expected_return_pct = (forecast_last - current_price) / current_price * 100
    arah = "naik" if expected_return_pct >= 0 else "turun"
    besar = persen(abs(expected_return_pct))
    if not beats_baseline:
        return 0.0, (
            f"LSTM memperkirakan harga {arah} {besar}, tetapi pada data uji hasilnya tidak lebih baik "
            "dari tebakan “harga besok = harga hari ini”, jadi tidak dihitung."
        )
    contribution = max(min(expected_return_pct * 4, 25), -25)
    return contribution, f"LSTM memperkirakan harga {arah} {besar} dalam 7 hari bursa."


def _score_from_trend(trend: TrendResult) -> tuple[float, str]:
    """Kontribusi model tren, dibobot dengan tingkat keyakinannya."""
    weight = 25.0 * trend.confidence
    yakin = persen(trend.confidence * 100, 0)
    alasan = f"Model tren memperkirakan arah {trend.predicted_trend.lower()} (keyakinan {yakin})."
    if trend.predicted_trend == "Naik":
        return weight, alasan
    if trend.predicted_trend == "Turun":
        return -weight, alasan
    return 0.0, alasan


def _risk_dampening(risk: RiskMetrics) -> tuple[float, str]:
    """
    Pengali 0,5 sampai 1 untuk skor gabungan. Saham berisiko tinggi butuh sinyal lebih kuat,
    baik untuk BELI maupun JUAL.
    """
    factor = 1 - (min(max(risk.risk_score, 0), 100) / 100) * 0.5
    efek = "meredam" if factor < 0.8 else "sedikit meredam"
    return factor, (
        f"Skor risiko {angka(risk.risk_score, 0)}/100 {efek} kekuatan sinyal "
        f"(skor dikali {persen(factor * 100, 0)})."
    )


def generate_recommendation(
    current_price: float,
    rsi_last: float,
    macd_hist_last: float,
    forecast_last_value: float | None,
    trend: TrendResult,
    risk: RiskMetrics,
    forecast_beats_baseline: bool = True,
) -> Recommendation:
    """
    Gabungkan semua sinyal menjadi satu rekomendasi.

    `forecast_last_value` boleh None kalau LSTM tidak bisa dihitung. Bobotnya jadi nol.
    """
    reasons: list[str] = []
    total_score = 0.0

    for scorer, args in [
        (_score_from_rsi, (rsi_last,)),
        (_score_from_macd, (macd_hist_last,)),
        (_score_from_forecast, (current_price, forecast_last_value, forecast_beats_baseline)),
        (_score_from_trend, (trend,)),
    ]:
        contribution, reason = scorer(*args)
        total_score += contribution
        reasons.append(reason)

    factor, risk_reason = _risk_dampening(risk)
    total_score *= factor
    reasons.append(risk_reason)

    total_score = round(total_score, 1)

    if total_score >= 20:
        action = "BELI"
    elif total_score <= -20:
        action = "JUAL"
    else:
        action = "TAHAN"

    return Recommendation(action=action, score=total_score, reasons=reasons)
