"""
trend_classifier.py
--------------------
Classifies the near-term trend of a stock as Naik (bullish), Turun (bearish), or Mendatar (sideways)
using a scikit-learn Random Forest classifier trained on engineered
technical features (returns, moving-average relationships, RSI, MACD).

This is a supplementary signal alongside the LSTM price forecast -- it
answers "which direction and regime is the stock likely in" rather than
"what will the exact price be."
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split

from utils.bahasa import t
from utils.indicators import compute_rsi, compute_macd, add_moving_averages

TREND_LABELS = {0: "Turun", 1: "Mendatar", 2: "Naik"}


def label_tren(trend: str) -> str:
    """The label in the display language. TrendResult always holds the Indonesian one."""
    return t(trend, {"Turun": "Down", "Mendatar": "Sideways", "Naik": "Up"}[trend])


@dataclass
class TrendResult:
    """Container for the trend classification output."""

    predicted_trend: str
    confidence: float
    class_probabilities: dict[str, float]
    train_accuracy: float


def _engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    """Build a feature matrix from OHLCV data for the classifier."""
    feat = df.copy()
    feat = add_moving_averages(feat, windows=(20, 50))
    feat["rsi"] = compute_rsi(feat["Close"])
    macd_df = compute_macd(feat["Close"])
    feat["macd_hist"] = macd_df["Histogram"]

    feat["return_5d"] = feat["Close"].pct_change(5)
    feat["return_10d"] = feat["Close"].pct_change(10)
    feat["price_vs_ma20"] = (feat["Close"] - feat["MA20"]) / feat["MA20"]
    feat["price_vs_ma50"] = (feat["Close"] - feat["MA50"]) / feat["MA50"]
    feat["volatility_10d"] = feat["Close"].pct_change().rolling(10).std()

    return feat[
        ["rsi", "macd_hist", "return_5d", "return_10d", "price_vs_ma20", "price_vs_ma50", "volatility_10d"]
    ]


def _label_future_trend(
    close: pd.Series, horizon: int = 5, bullish_threshold: float = 0.02, bearish_threshold: float = -0.02
) -> pd.Series:
    """
    Label each row by the forward `horizon`-day return:
        - Bullish (2) if forward return > bullish_threshold
        - Bearish (0) if forward return < bearish_threshold
        - Sideways (1) otherwise
        - NaN for the last `horizon` rows, whose outcome isn't known yet
    """
    forward_return = close.shift(-horizon) / close - 1
    labels = pd.Series(1.0, index=close.index)  # default: Sideways
    labels[forward_return.isna()] = np.nan
    labels[forward_return > bullish_threshold] = 2
    labels[forward_return < bearish_threshold] = 0
    return labels


class TrendClassifier:
    """Random-forest based short-term trend classifier."""

    def __init__(self, horizon: int = 5) -> None:
        self.horizon = horizon
        self.model = RandomForestClassifier(
            n_estimators=200, max_depth=6, random_state=42, class_weight="balanced"
        )
        self._train_accuracy: float = 0.0

    def fit_predict(self, df: pd.DataFrame) -> TrendResult:
        """
        Train the classifier on historical data and predict the trend for
        the most recent bar.

        Args:
            df: OHLCV DataFrame (chronologically ordered).

        Returns:
            TrendResult with the predicted label, confidence, and full
            class-probability breakdown.
        """
        features = _engineer_features(df)
        labels = _label_future_trend(df["Close"], horizon=self.horizon)

        data = features.copy()
        data["label"] = labels
        data = data.dropna()

        if len(data) < 50:
            raise ValueError("Data terlalu sedikit untuk melatih model tren.")

        # The most recent `horizon` rows have no valid forward-looking label
        # and are held out purely for live prediction.
        live_features = features.ffill().iloc[[-1]]

        X = data.drop(columns=["label"])
        y = data["label"].astype(int)

        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42, shuffle=False
        )

        self.model.fit(X_train, y_train)
        self._train_accuracy = float(self.model.score(X_test, y_test))

        probs = self.model.predict_proba(live_features)[0]
        class_indices = self.model.classes_
        prob_dict = {TREND_LABELS[idx]: float(p) for idx, p in zip(class_indices, probs)}

        best_idx = int(np.argmax(probs))
        predicted_label = TREND_LABELS[class_indices[best_idx]]
        confidence = float(probs[best_idx])

        return TrendResult(
            predicted_trend=predicted_label,
            confidence=round(confidence, 3),
            class_probabilities={k: round(v, 3) for k, v in prob_dict.items()},
            train_accuracy=round(self._train_accuracy, 3),
        )
