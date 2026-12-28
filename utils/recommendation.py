"""
Menggabungkan indikator teknikal, prediksi LSTM, klasifikasi tren, dan skor risiko
menjadi satu rekomendasi BELI / TAHAN / JUAL, lengkap dengan alasannya.

Rekomendasi berasal dari rumus sederhana atas data historis. Ini BUKAN nasihat investasi.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from utils.bahasa import t
from utils.format_id import angka, persen
from utils.risk import RiskMetrics
from utils.trend_classifier import TrendResult, label_tren

# Skor terbesar yang mungkin: RSI 15 + MACD 10 + LSTM 25 + tren 25.
SKOR_MAKSIMAL = 75


def label_rekomendasi(action: str) -> str:
    """Tulisan rekomendasi dalam bahasa yang dipilih. `Recommendation.action` selalu berbahasa Indonesia."""
    return t(action, {"BELI": "BUY", "TAHAN": "HOLD", "JUAL": "SELL"}[action])


@dataclass
class Recommendation:
    """Hasil akhir yang ditampilkan ke pengguna."""

    action: str  # "BELI", "TAHAN", atau "JUAL"
    score: float  # -SKOR_MAKSIMAL sampai +SKOR_MAKSIMAL
    reasons: list[str] = field(default_factory=list)


def _score_from_rsi(rsi_value: float) -> tuple[float, str]:
    """Jenuh jual mendukung beli, jenuh beli mendukung jual."""
    if rsi_value >= 70:
        return -15.0, f"RSI {angka(rsi_value, 1)}: " + t("kondisi jenuh beli (overbought).", "overbought.")
    if rsi_value <= 30:
        return 15.0, f"RSI {angka(rsi_value, 1)}: " + t("kondisi jenuh jual (oversold).", "oversold.")
    return 0.0, f"RSI {angka(rsi_value, 1)}: " + t("masih di rentang netral.", "in the neutral range.")


def _score_from_macd(macd_hist_last: float) -> tuple[float, str]:
    """Tanda histogram MACD sebagai sinyal momentum."""
    if macd_hist_last > 0:
        return 10.0, t(
            "Histogram MACD positif: momentum cenderung naik.", "Positive MACD histogram: momentum is leaning up."
        )
    if macd_hist_last < 0:
        return -10.0, t(
            "Histogram MACD negatif: momentum cenderung turun.", "Negative MACD histogram: momentum is leaning down."
        )
    return 0.0, t(
        "Histogram MACD mendekati nol: momentum belum jelas.", "MACD histogram near zero: momentum is unclear."
    )


def _score_from_forecast(
    current_price: float, forecast_last: float | None, beats_baseline: bool
) -> tuple[float, str]:
    """
    Perkiraan imbal hasil dari LSTM, diskalakan dan dibatasi.

    Kalau LSTM kalah dari tebakan sederhana "harga besok = harga hari ini" pada data uji,
    modelnya belum terbukti bisa memprediksi, jadi bobotnya nol.
    """
    if forecast_last is None:
        return 0.0, t(
            "Prediksi LSTM tidak tersedia, jadi tidak dihitung.", "The LSTM forecast is unavailable, so it is not counted."
        )
    expected_return_pct = (forecast_last - current_price) / current_price * 100
    arah = t("naik", "rise") if expected_return_pct >= 0 else t("turun", "fall")
    besar = persen(abs(expected_return_pct))
    if not beats_baseline:
        return 0.0, t(
            f"LSTM memperkirakan harga {arah} {besar}, tetapi pada data uji hasilnya tidak lebih baik "
            "dari tebakan “harga besok = harga hari ini”, jadi tidak dihitung.",
            f"The LSTM expects the price to {arah} {besar}, but on test data it did no better than guessing "
            "“tomorrow's price = today's price”, so it is not counted.",
        )
    contribution = max(min(expected_return_pct * 4, 25), -25)
    return contribution, t(
        f"LSTM memperkirakan harga {arah} {besar} dalam 7 hari bursa.",
        f"The LSTM expects the price to {arah} {besar} within 7 trading days.",
    )


def _score_from_trend(trend: TrendResult) -> tuple[float, str]:
    """Kontribusi model tren, dibobot dengan tingkat keyakinannya."""
    weight = 25.0 * trend.confidence
    yakin = persen(trend.confidence * 100, 0)
    alasan = t(
        f"Model tren memperkirakan arah {label_tren(trend.predicted_trend).lower()} (keyakinan {yakin}).",
        f"The trend model expects the direction to be {label_tren(trend.predicted_trend).lower()} ({yakin} confidence).",
    )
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
    efek = t("meredam", "dampens") if factor < 0.8 else t("sedikit meredam", "slightly dampens")
    return factor, t(
        f"Skor risiko {angka(risk.risk_score, 0)}/100 {efek} kekuatan sinyal "
        f"(skor dikali {persen(factor * 100, 0)}).",
        f"The risk score of {angka(risk.risk_score, 0)}/100 {efek} the signal "
        f"(score multiplied by {persen(factor * 100, 0)}).",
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
