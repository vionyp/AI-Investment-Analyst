"""
Ringkasan (Indonesia atau Inggris) dari angka yang sudah dihitung aplikasi.

Model AI (OpenAI atau Google Gemini) hanya menarasikan angka, tidak menghitung atau
memprediksi. Keduanya opsional: tanpa kunci API, atau kalau panggilannya gagal, dipakai
template lokal, dan `SummaryResult` memberi tahu halaman mana yang terjadi.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Callable, Optional

from utils.bahasa import BAWAAN, t
from utils.format_id import angka, persen, rupiah
from utils.recommendation import label_rekomendasi
from utils.trend_classifier import label_tren

logger = logging.getLogger(__name__)

# Model bawaan di dokumentasi resmi Google, dan punya kuota gratis (dicek 26 Des 2026):
# https://ai.google.dev/gemini-api/docs/models
GEMINI_MODEL = "gemini-helium"
# gpt-4o-mini dimatikan 14 Jan 2027. Ini pengganti yang disarankan OpenAI:
# https://platform.openai.com/docs/deprecations
OPENAI_MODEL = "gpt-6-luna"
TIMEOUT_DETIK = 30


@dataclass
class SummaryContext:
    """Semua angka yang dibutuhkan untuk menulis ringkasan."""

    ticker: str
    current_price: float
    rsi: float
    macd_signal: str  # "naik" atau "turun"
    ma20: float
    ma50: float
    # None kalau prediksi tidak tersedia atau kalah dari tebakan sederhana (bobotnya nol).
    forecast_change_pct: Optional[float]
    trend: str
    risk_score: float
    volatility_pct: float
    recommendation: str
    bahasa: str = BAWAAN  # ikut menjadi kunci cache, supaya ringkasan dua bahasa tidak tertukar


@dataclass
class SummaryResult:
    text: str
    source: str  # "OpenAI", "Google Gemini", atau "template"
    failed: tuple[str, ...] = ()  # layanan AI yang kuncinya ada tetapi panggilannya gagal


PROMPT_TEMPLATE = """Kamu adalah asisten analisis saham yang berhati-hati. Dengan HANYA memakai data di bawah, \
tulis ringkasan singkat (3-5 kalimat) dalam bahasa Indonesia yang mudah dipahami orang awam. \
Jangan mengarang angka yang tidak ada di data. Jangan memastikan harga di masa depan. \
Gunakan bahasa yang hati-hati (misalnya "mungkin", "mengindikasikan", "pertimbangkan"). \
Tulis angka dengan format Indonesia. Tulis satu paragraf biasa tanpa judul atau daftar.

Kode saham: {ticker}
Harga sekarang: {harga}
RSI (14): {rsi}
Momentum MACD: {macd}
Rata-rata 20 hari: {ma20}
Rata-rata 50 hari: {ma50}
Prediksi LSTM 7 hari bursa: {prediksi}
Klasifikasi tren: {tren}
Skor risiko (0-100, makin tinggi makin berisiko): {risiko}
Volatilitas tahunan: {volatilitas}
Rekomendasi dari rumus: {rekomendasi}
"""

PROMPT_TEMPLATE_EN = """You are a careful stock analysis assistant. Using ONLY the data below, \
write a short summary (3-5 sentences) in English that is easy for beginners to understand. \
Do not invent numbers that are not in the data. Do not state future prices as certain. \
Use careful language (for example "may", "suggests", "consider"). \
Write one plain paragraph without a title or list.

Stock code: {ticker}
Current price: {harga}
RSI (14): {rsi}
MACD momentum: {macd}
20-day average: {ma20}
50-day average: {ma50}
LSTM forecast for 7 trading days: {prediksi}
Trend classification: {tren}
Risk score (0-100, higher is riskier): {risiko}
Annual volatility: {volatilitas}
Recommendation from the formula: {rekomendasi}
"""


def build_prompt(ctx: SummaryContext) -> str:
    return t(PROMPT_TEMPLATE, PROMPT_TEMPLATE_EN).format(
        ticker=ctx.ticker,
        harga=rupiah(ctx.current_price),
        rsi=angka(ctx.rsi, 1),
        macd=t(ctx.macd_signal, {"naik": "up", "turun": "down"}[ctx.macd_signal]),
        ma20=rupiah(ctx.ma20),
        ma50=rupiah(ctx.ma50),
        prediksi=(
            persen(ctx.forecast_change_pct, tanda=True)
            if ctx.forecast_change_pct is not None
            else t(
                "tidak dapat diandalkan untuk saham ini, jangan disebut sebagai sinyal",
                "not reliable for this stock, do not mention it as a signal",
            )
        ),
        tren=label_tren(ctx.trend),
        risiko=angka(ctx.risk_score, 0),
        volatilitas=persen(ctx.volatility_pct, 1),
        rekomendasi=label_rekomendasi(ctx.recommendation),
    )


def template_summary(ctx: SummaryContext) -> str:
    """Ringkasan tanpa AI: selalu sama untuk angka yang sama."""
    posisi = t("di atas", "above") if ctx.current_price > ctx.ma50 else t("di bawah", "below")
    if ctx.rsi >= 70:
        rsi = t("menandakan jenuh beli", "suggests it is overbought")
    elif ctx.rsi <= 30:
        rsi = t("menandakan jenuh jual", "suggests it is oversold")
    else:
        rsi = t("masih di rentang netral", "is in the neutral range")

    kalimat = [
        t(
            f"Harga {ctx.ticker} saat ini {rupiah(ctx.current_price)}, {posisi} rata-rata 50 harinya, "
            f"dan RSI {angka(ctx.rsi, 1)} {rsi}.",
            f"{ctx.ticker} currently trades at {rupiah(ctx.current_price)}, {posisi} its 50-day average, "
            f"and its RSI of {angka(ctx.rsi, 1)} {rsi}.",
        ),
        t(
            f"Model tren memperkirakan arah {label_tren(ctx.trend).lower()} untuk 5 hari bursa ke depan.",
            f"The trend model expects the direction to be {label_tren(ctx.trend).lower()} over the next 5 trading days.",
        ),
    ]
    if ctx.forecast_change_pct is not None:
        arah = t("naik", "rise") if ctx.forecast_change_pct >= 0 else t("turun", "fall")
        besar = persen(abs(ctx.forecast_change_pct), 1)
        kalimat.append(
            t(
                f"Prediksi LSTM mengindikasikan harga mungkin {arah} sekitar {besar} dalam 7 hari bursa.",
                f"The LSTM forecast suggests the price may {arah} by about {besar} within 7 trading days.",
            )
        )
    kalimat += [
        t(
            f"Volatilitas tahunannya sekitar {persen(ctx.volatility_pct, 1)}, dengan skor risiko "
            f"{angka(ctx.risk_score, 0)} dari 100.",
            f"Its annual volatility is about {persen(ctx.volatility_pct, 1)}, with a risk score of "
            f"{angka(ctx.risk_score, 0)} out of 100.",
        ),
        t(
            f"Secara keseluruhan, sinyal-sinyal ini mengarah ke {label_rekomendasi(ctx.recommendation)}. "
            "Pertimbangkan juga tujuan, jangka waktu, dan toleransi risikomu sendiri.",
            f"Overall, these signals point to {label_rekomendasi(ctx.recommendation)}. Also consider your own "
            "goals, time horizon, and risk tolerance.",
        ),
    ]
    return " ".join(kalimat)


def _call_openai(prompt: str, api_key: str) -> str:
    from openai import OpenAI

    client = OpenAI(api_key=api_key, timeout=TIMEOUT_DETIK, max_retries=0)
    return client.responses.create(model=OPENAI_MODEL, input=prompt).output_text


def _call_gemini(prompt: str, api_key: str) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=TIMEOUT_DETIK * 1000))
    return client.interactions.create(model=GEMINI_MODEL, input=prompt).output_text


PROVIDERS: dict[str, Callable[[str, str], str]] = {"OpenAI": _call_openai, "Google Gemini": _call_gemini}


def generate_ai_summary(ctx: SummaryContext, api_keys: dict[str, Optional[str]]) -> SummaryResult:
    """
    Coba setiap layanan yang punya kunci, lalu template kalau semuanya gagal.

    Args:
        api_keys: {"OpenAI": kunci atau None, "Google Gemini": kunci atau None}
    """
    prompt = build_prompt(ctx)
    failed = []
    for name, call in PROVIDERS.items():
        key = api_keys.get(name)
        if not key:
            continue
        try:
            text = (call(prompt, key) or "").strip()
            if text:
                return SummaryResult(text, name, tuple(failed))
            logger.warning("Ringkasan %s kosong", name)
        except Exception as error:
            # Hanya jenis error yang dicatat, supaya kunci API tidak ikut masuk log.
            logger.warning("Ringkasan %s gagal: %s", name, type(error).__name__)
        failed.append(name)
    return SummaryResult(template_summary(ctx), "template", tuple(failed))
