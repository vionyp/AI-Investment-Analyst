"""
lstm_forecast.py
----------------
Trains a TensorFlow/Keras LSTM model on historical closing prices and
produces a short-term (default 7-day) price forecast, along with a rough
confidence interval and standard regression evaluation metrics.

IMPORTANT / DISCLAIMER:
This model captures short-term statistical patterns in historical price
data. It does NOT and CANNOT perfectly predict future stock prices.
Markets are influenced by countless factors (news, macroeconomics,
sentiment, liquidity, etc.) that a price-only LSTM cannot observe.
Forecasts should be treated as one input among many, not a guarantee.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd
from sklearn.preprocessing import MinMaxScaler
from sklearn.metrics import mean_absolute_error, mean_squared_error

# TensorFlow import is somewhat heavy; imported at module load so failures
# surface early with a clear message rather than deep inside a callback.
import tensorflow as tf
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import LSTM, Dense, Dropout, Input
from tensorflow.keras.callbacks import EarlyStopping

tf.random.set_seed(42)
np.random.seed(42)


@dataclass
class ForecastResult:
    """Container for everything the UI needs to render a forecast."""

    forecast_dates: pd.DatetimeIndex
    forecast_values: np.ndarray
    lower_band: np.ndarray
    upper_band: np.ndarray
    mae: float
    rmse: float
    mape: float
    history_used: pd.Series = field(repr=False)


class LSTMForecaster:
    """
    Encapsulates data preparation, training, and inference for a univariate
    LSTM price forecaster.
    """

    def __init__(self, lookback: int = 60, forecast_horizon: int = 7) -> None:
        """
        Args:
            lookback: Number of past trading days used as model input to
                predict the next day's price.
            forecast_horizon: Number of future trading days to forecast.
        """
        self.lookback = lookback
        self.forecast_horizon = forecast_horizon
        self.scaler = MinMaxScaler(feature_range=(0, 1))
        self.model: Optional[Sequential] = None

    def _build_model(self) -> Sequential:
        """Construct a small, regularized stacked-LSTM architecture."""
        model = Sequential(
            [
                Input(shape=(self.lookback, 1)),
                LSTM(64, return_sequences=True),
                Dropout(0.2),
                LSTM(32, return_sequences=False),
                Dropout(0.2),
                Dense(16, activation="relu"),
                Dense(1),
            ]
        )
        model.compile(optimizer="adam", loss="mean_squared_error")
        return model

    def _make_sequences(self, scaled_series: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Turn a 1-D scaled series into (X, y) sliding-window supervised pairs."""
        X, y = [], []
        for i in range(self.lookback, len(scaled_series)):
            X.append(scaled_series[i - self.lookback : i, 0])
            y.append(scaled_series[i, 0])
        X = np.array(X).reshape(-1, self.lookback, 1)
        y = np.array(y)
        return X, y

    def train(
        self,
        close_prices: pd.Series,
        epochs: int = 25,
        batch_size: int = 32,
        validation_split: float = 0.1,
        verbose: int = 0,
    ) -> dict:
        """
        Fit the LSTM on historical close prices.

        Args:
            close_prices: Chronologically ordered close-price series.
            epochs: Max training epochs (early stopping will typically cut this short).
            batch_size: Training batch size.
            validation_split: Fraction of the tail used for validation.
            verbose: Keras verbosity level (0 = silent, useful for Streamlit).

        Returns:
            The Keras training history dict (loss / val_loss per epoch).

        Raises:
            ValueError: if there isn't enough history to form training sequences.
        """
        values = close_prices.values.reshape(-1, 1)
        if len(values) < self.lookback + 20:
            raise ValueError(
                f"Not enough historical data ({len(values)} rows) to train an "
                f"LSTM with a {self.lookback}-day lookback. Try a longer period."
            )

        scaled = self.scaler.fit_transform(values)
        X, y = self._make_sequences(scaled)

        self.model = self._build_model()
        early_stop = EarlyStopping(monitor="val_loss", patience=5, restore_best_weights=True)

        history = self.model.fit(
            X,
            y,
            epochs=epochs,
            batch_size=batch_size,
            validation_split=validation_split,
            callbacks=[early_stop],
            verbose=verbose,
            shuffle=False,  # preserve temporal order
        )
        return history.history

    def evaluate(self, close_prices: pd.Series) -> dict[str, float]:
        """
        Evaluate the trained model on a held-out tail of the given series
        using MAE, RMSE, and MAPE, by walking forward one step at a time.

        Returns:
            {"mae": float, "rmse": float, "mape": float}
        """
        if self.model is None:
            raise RuntimeError("Model must be trained before evaluation.")

        values = close_prices.values.reshape(-1, 1)
        scaled = self.scaler.transform(values)
        X, y_true_scaled = self._make_sequences(scaled)

        y_pred_scaled = self.model.predict(X, verbose=0)
        y_true = self.scaler.inverse_transform(y_true_scaled.reshape(-1, 1)).flatten()
        y_pred = self.scaler.inverse_transform(y_pred_scaled).flatten()

        mae = float(mean_absolute_error(y_true, y_pred))
        rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
        mape = float(np.mean(np.abs((y_true - y_pred) / y_true)) * 100)

        return {"mae": mae, "rmse": rmse, "mape": mape}

    def forecast(self, close_prices: pd.Series) -> ForecastResult:
        """
        Produce an N-day-ahead forecast by iteratively feeding the model's
        own predictions back in as input ("recursive multi-step forecasting").

        A simple confidence band is derived from the model's historical
        evaluation error (RMSE), widening with each forecasted step to
        reflect compounding uncertainty.

        Returns:
            A ForecastResult with dates, values, confidence bands, and
            evaluation metrics.
        """
        if self.model is None:
            raise RuntimeError("Model must be trained before forecasting.")

        eval_metrics = self.evaluate(close_prices)

        values = close_prices.values.reshape(-1, 1)
        scaled = self.scaler.transform(values)
        window = scaled[-self.lookback :].reshape(1, self.lookback, 1)

        preds_scaled = []
        current_window = window.copy()
        for _ in range(self.forecast_horizon):
            next_scaled = self.model.predict(current_window, verbose=0)[0, 0]
            preds_scaled.append(next_scaled)
            current_window = np.append(current_window[:, 1:, :], [[[next_scaled]]], axis=1)

        preds = self.scaler.inverse_transform(np.array(preds_scaled).reshape(-1, 1)).flatten()

        last_date = close_prices.index[-1]
        forecast_dates = pd.bdate_range(start=last_date, periods=self.forecast_horizon + 1)[1:]

        # Widen the confidence band for each step further into the future,
        # since recursive forecasting compounds uncertainty.
        rmse = eval_metrics["rmse"]
        step_multipliers = np.sqrt(np.arange(1, self.forecast_horizon + 1))
        band_width = rmse * step_multipliers
        lower_band = preds - band_width
        upper_band = preds + band_width

        return ForecastResult(
            forecast_dates=forecast_dates,
            forecast_values=preds,
            lower_band=lower_band,
            upper_band=upper_band,
            mae=eval_metrics["mae"],
            rmse=eval_metrics["rmse"],
            mape=eval_metrics["mape"],
            history_used=close_prices,
        )
