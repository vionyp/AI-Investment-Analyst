"""
lstm_forecast.py
----------------
Trains a TensorFlow/Keras LSTM model on historical daily log returns and
produces a short-term (default 7-day) price forecast, along with an
uncertainty band and out-of-sample evaluation metrics.

How the model is evaluated (and why):
    - The series is split chronologically. The last ~20% of days are a
      held-out test set the model never sees during training, and the
      scaler is fitted on the training portion only (no look-ahead leakage).
    - Test-set errors are compared against a naive baseline that predicts
      "tomorrow's price = today's price". For daily stock prices that
      baseline is very hard to beat, so reporting it alongside the model is
      the only honest way to tell whether the LSTM adds any skill.
    - After evaluation, the network is retrained on the full history (for
      the number of epochs early stopping chose) so the final forecast uses
      the most recent data.

The model predicts returns rather than price levels: price levels are
non-stationary, and a model trained on them mostly learns to copy the last
price, which makes its error metrics look better than its actual skill.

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
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import mean_absolute_error, mean_squared_error

# TensorFlow import is somewhat heavy; imported at module load so failures
# surface early with a clear message rather than deep inside a callback.
import tensorflow as tf
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import LSTM, Dense, Dropout, Input
from tensorflow.keras.callbacks import EarlyStopping

tf.random.set_seed(42)
np.random.seed(42)

# z-score for the two-sided 90% uncertainty band around the forecast.
BAND_Z = 1.645


@dataclass
class ForecastResult:
    """Container for everything the UI needs to render a forecast."""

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
    history_used: pd.Series = field(repr=False)

    @property
    def beats_baseline(self) -> bool:
        """True if the LSTM's out-of-sample RMSE is lower than the naive baseline's."""
        return self.rmse < self.baseline_rmse


class LSTMForecaster:
    """
    Encapsulates data preparation, training, out-of-sample evaluation, and
    inference for a univariate LSTM return forecaster.
    """

    def __init__(self, lookback: int = 60, forecast_horizon: int = 7, test_fraction: float = 0.2) -> None:
        """
        Args:
            lookback: Number of past daily returns used as model input to
                predict the next day's return.
            forecast_horizon: Number of future trading days to forecast.
            test_fraction: Share of the most recent days held out for
                out-of-sample evaluation.
        """
        self.lookback = lookback
        self.forecast_horizon = forecast_horizon
        self.test_fraction = test_fraction
        self.scaler = StandardScaler()
        self.model: Optional[Sequential] = None
        self.metrics: Optional[dict[str, float]] = None
        # Std dev of out-of-sample one-day log-return errors; drives the band.
        self.residual_std: float = 0.0

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _log_returns(close_prices: pd.Series) -> np.ndarray:
        values = close_prices.to_numpy(dtype=float)
        return np.diff(np.log(values))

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

    def _make_sequences(self, scaled: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Turn a 1-D scaled series into (X, y) sliding-window supervised pairs."""
        X, y = [], []
        for i in range(self.lookback, len(scaled)):
            X.append(scaled[i - self.lookback : i])
            y.append(scaled[i])
        X = np.array(X).reshape(-1, self.lookback, 1)
        y = np.array(y)
        return X, y

    def _scale(self, returns: np.ndarray) -> np.ndarray:
        return self.scaler.transform(returns.reshape(-1, 1)).flatten()

    def _unscale(self, scaled: np.ndarray) -> np.ndarray:
        return self.scaler.inverse_transform(np.asarray(scaled).reshape(-1, 1)).flatten()

    # ------------------------------------------------------------------
    # Training + evaluation
    # ------------------------------------------------------------------
    def train(
        self,
        close_prices: pd.Series,
        epochs: int = 25,
        batch_size: int = 32,
        validation_split: float = 0.1,
        verbose: int = 0,
    ) -> dict:
        """
        Evaluate the LSTM out-of-sample, then refit it on the full history.

        Steps:
            1. Split returns chronologically into train / held-out test.
            2. Fit the scaler and the network on the train part only.
            3. Score one-day-ahead predictions on the test part against the
               naive "tomorrow = today" baseline.
            4. Refit scaler + network on all data for the final forecast.

        Returns:
            The Keras training history dict of the final (full-data) fit.

        Raises:
            ValueError: if there isn't enough history for a train/test split.
        """
        prices = close_prices.to_numpy(dtype=float)
        returns = self._log_returns(close_prices)

        n_test = max(20, int(len(returns) * self.test_fraction))
        n_train = len(returns) - n_test
        if n_train < self.lookback + 30:
            raise ValueError(
                f"Not enough historical data ({len(prices)} rows) to train and test an "
                f"LSTM with a {self.lookback}-day lookback. Try a longer period."
            )

        # ---- 1-2. Fit on the training slice only ----
        self.scaler.fit(returns[:n_train].reshape(-1, 1))
        scaled_all = self._scale(returns)
        X_train, y_train = self._make_sequences(scaled_all[:n_train])

        model = self._build_model()
        early_stop = EarlyStopping(monitor="val_loss", patience=5, restore_best_weights=True)
        eval_history = model.fit(
            X_train,
            y_train,
            epochs=epochs,
            batch_size=batch_size,
            validation_split=validation_split,
            callbacks=[early_stop],
            verbose=verbose,
            shuffle=False,  # preserve temporal order
        )
        val_losses = eval_history.history.get("val_loss", [])
        best_epochs = int(np.argmin(val_losses)) + 1 if val_losses else epochs

        # ---- 3. Out-of-sample one-day-ahead evaluation ----
        # Each test window uses only real past returns (no recursion), so this
        # measures one-day-ahead skill on days the model never trained on.
        X_test = np.array(
            [scaled_all[i - self.lookback : i] for i in range(n_train, len(returns))]
        ).reshape(-1, self.lookback, 1)
        pred_returns = self._unscale(model.predict(X_test, verbose=0).flatten())
        actual_returns = returns[n_train:]

        # returns[i] is the move from prices[i] to prices[i + 1].
        prev_prices = prices[n_train : n_train + n_test]
        actual_prices = prices[n_train + 1 : n_train + 1 + n_test]
        pred_prices = prev_prices * np.exp(pred_returns)
        baseline_prices = prev_prices

        def _errors(pred: np.ndarray) -> tuple[float, float, float]:
            mae = float(mean_absolute_error(actual_prices, pred))
            rmse = float(np.sqrt(mean_squared_error(actual_prices, pred)))
            mape = float(np.mean(np.abs((actual_prices - pred) / actual_prices)) * 100)
            return mae, rmse, mape

        mae, rmse, mape = _errors(pred_prices)
        b_mae, b_rmse, b_mape = _errors(baseline_prices)

        moved = actual_returns != 0
        directional = (
            float(np.mean(np.sign(pred_returns[moved]) == np.sign(actual_returns[moved])) * 100)
            if moved.any()
            else 0.0
        )

        self.residual_std = float(np.std(actual_returns - pred_returns, ddof=1))
        self.metrics = {
            "mae": mae,
            "rmse": rmse,
            "mape": mape,
            "baseline_mae": b_mae,
            "baseline_rmse": b_rmse,
            "baseline_mape": b_mape,
            "directional_accuracy": directional,
            "n_test_days": n_test,
        }

        # ---- 4. Refit on the full history for the live forecast ----
        self.scaler.fit(returns.reshape(-1, 1))
        X_all, y_all = self._make_sequences(self._scale(returns))
        tf.random.set_seed(42)
        self.model = self._build_model()
        final_history = self.model.fit(
            X_all,
            y_all,
            epochs=best_epochs,
            batch_size=batch_size,
            verbose=verbose,
            shuffle=False,
        )
        return final_history.history

    def evaluate(self, close_prices: pd.Series | None = None) -> dict[str, float]:
        """
        Return the out-of-sample metrics computed during `train()`.

        `close_prices` is accepted for backward compatibility and ignored:
        scoring on the training data would overstate the model's accuracy.
        """
        if self.metrics is None:
            raise RuntimeError("Model must be trained before evaluation.")
        return dict(self.metrics)

    # ------------------------------------------------------------------
    # Forecasting
    # ------------------------------------------------------------------
    def forecast(self, close_prices: pd.Series) -> ForecastResult:
        """
        Produce an N-day-ahead forecast by iteratively feeding the model's
        own predicted returns back in as input ("recursive multi-step
        forecasting"), then compounding them onto the last close.

        The uncertainty band is a 90% interval built from the model's
        out-of-sample one-day error, widening with the square root of the
        number of steps ahead.

        Returns:
            A ForecastResult with dates, values, bands, and out-of-sample
            evaluation metrics.
        """
        if self.model is None or self.metrics is None:
            raise RuntimeError("Model must be trained before forecasting.")

        returns = self._log_returns(close_prices)
        window = self._scale(returns[-self.lookback :]).reshape(1, self.lookback, 1)

        preds_scaled = []
        current_window = window.copy()
        for _ in range(self.forecast_horizon):
            next_scaled = float(self.model.predict(current_window, verbose=0)[0, 0])
            preds_scaled.append(next_scaled)
            current_window = np.append(current_window[:, 1:, :], [[[next_scaled]]], axis=1)

        pred_returns = self._unscale(np.array(preds_scaled))
        cumulative = np.cumsum(pred_returns)
        last_price = float(close_prices.iloc[-1])
        preds = last_price * np.exp(cumulative)

        last_date = close_prices.index[-1]
        forecast_dates = pd.bdate_range(start=last_date, periods=self.forecast_horizon + 1)[1:]

        # Uncertainty in log space grows with sqrt(steps); exp() keeps the
        # band asymmetric and strictly positive, like real prices.
        steps = np.arange(1, self.forecast_horizon + 1)
        spread = BAND_Z * self.residual_std * np.sqrt(steps)
        lower_band = last_price * np.exp(cumulative - spread)
        upper_band = last_price * np.exp(cumulative + spread)

        m = self.metrics
        return ForecastResult(
            forecast_dates=forecast_dates,
            forecast_values=preds,
            lower_band=lower_band,
            upper_band=upper_band,
            mae=m["mae"],
            rmse=m["rmse"],
            mape=m["mape"],
            baseline_mae=m["baseline_mae"],
            baseline_rmse=m["baseline_rmse"],
            baseline_mape=m["baseline_mape"],
            directional_accuracy=m["directional_accuracy"],
            n_test_days=int(m["n_test_days"]),
            history_used=close_prices,
        )
