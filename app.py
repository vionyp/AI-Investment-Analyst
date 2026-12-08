"""
app.py
------
AI Investment Analyst -- Streamlit entry point.

This file is intentionally a thin orchestration layer: it wires together
the data, indicator, forecasting, classification, risk, recommendation,
AI-summary, and portfolio modules under `utils/`, and renders them as an
interactive multi-tab dashboard.

Run with:
    streamlit run app.py

IMPORTANT DISCLAIMER (shown in-app as well):
This application is an educational / portfolio project. It does NOT
perfectly predict the stock market, and nothing it displays constitutes
financial advice. All forecasts, trend classifications, risk scores, and
recommendations are generated from historical data and heuristic models,
which have well-known limitations. Always do your own research and/or
consult a licensed financial advisor before making investment decisions.
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from utils.data_loader import DataLoader, validate_ticker
from utils.indicators import compute_all_indicators
from utils.charts import (
    candlestick_with_moving_averages,
    rsi_chart,
    macd_chart,
    bollinger_chart,
    atr_chart,
    forecast_chart,
)
from utils.risk import analyze_risk
from utils.lstm_forecast import LSTMForecaster
from utils.trend_classifier import TrendClassifier
from utils.recommendation import generate_recommendation
from utils.ai_summary import SummaryContext, generate_ai_summary
from utils.portfolio import simulate_investment, compare_scenarios

# --------------------------------------------------------------------------
# Page configuration
# --------------------------------------------------------------------------
st.set_page_config(
    page_title="AI Investment Analyst",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)


# --------------------------------------------------------------------------
# Cached data-loading helpers (Streamlit-level caching lives here, not in
# utils/, so the utils package stays framework-agnostic and testable)
# --------------------------------------------------------------------------
@st.cache_data(ttl=900, show_spinner=False)
def load_history(ticker: str, period: str) -> pd.DataFrame:
    return DataLoader(ticker, period=period).fetch_history()


@st.cache_data(ttl=900, show_spinner=False)
def load_profile(ticker: str):
    return DataLoader(ticker).fetch_profile()


@st.cache_resource(show_spinner=False)
def get_trained_forecaster(ticker: str, close_prices: pd.Series, data_version: int):
    """
    Cache the trained LSTM per ticker/data-length so re-renders (e.g. from
    unrelated widget interactions) don't retrain the network every time.
    `data_version` (row count) invalidates the cache when new data arrives.
    """
    forecaster = LSTMForecaster(lookback=60, forecast_horizon=7)
    forecaster.train(close_prices, epochs=25, verbose=0)
    return forecaster


def format_large_number(value) -> str:
    """Format market-cap-scale numbers as e.g. $1.23B, $456.7M."""
    if value is None:
        return "N/A"
    for unit, threshold in [("T", 1e12), ("B", 1e9), ("M", 1e6)]:
        if abs(value) >= threshold:
            return f"${value / threshold:.2f}{unit}"
    return f"${value:,.0f}"


# --------------------------------------------------------------------------
# Sidebar -- stock search & settings
# --------------------------------------------------------------------------
st.sidebar.title("📈 AI Investment Analyst")
st.sidebar.caption("Educational tool. Not financial advice.")

ticker_input = st.sidebar.text_input("Stock Ticker", value="AAPL", help="e.g. AAPL, NVDA, MSFT, GOOGL, TSLA")
period = st.sidebar.selectbox(
    "History Period", options=["6mo", "1y", "2y", "5y", "max"], index=2
)
run_button = st.sidebar.button("Analyze", type="primary", use_container_width=True)

st.sidebar.divider()
st.sidebar.markdown(
    "**Disclaimer:** Forecasts and recommendations are generated from "
    "historical data using statistical and machine-learning models. "
    "They are illustrative only and do not guarantee future results."
)

if "analyzed_ticker" not in st.session_state:
    st.session_state.analyzed_ticker = None

if run_button or st.session_state.analyzed_ticker:
    ticker = (ticker_input or "").strip().upper()

    if not validate_ticker(ticker):
        st.error("Please enter a valid ticker symbol (letters, digits, '.' or '-' only).")
        st.stop()

    if run_button:
        st.session_state.analyzed_ticker = ticker
    ticker = st.session_state.analyzed_ticker

    # ----------------------------------------------------------------
    # Load data
    # ----------------------------------------------------------------
    try:
        with st.spinner(f"Downloading market data for {ticker}..."):
            history = load_history(ticker, period)
            profile = load_profile(ticker)
    except ValueError as e:
        st.error(str(e))
        st.stop()

    indicators = compute_all_indicators(history)
    risk_metrics = analyze_risk(history["Close"])

    # ----------------------------------------------------------------
    # Header + Dashboard
    # ----------------------------------------------------------------
    st.title(f"{profile.long_name} ({profile.ticker})")
    st.caption(f"{profile.sector} · {profile.industry}")

    latest_close = float(history["Close"].iloc[-1])
    display_price = profile.current_price or latest_close

    cols = st.columns(6)
    cols[0].metric("Current Price", f"${display_price:,.2f}")
    cols[1].metric("Market Cap", format_large_number(profile.market_cap))
    cols[2].metric("P/E Ratio", f"{profile.pe_ratio:.2f}" if profile.pe_ratio else "N/A")
    cols[3].metric(
        "Dividend Yield",
        f"{profile.dividend_yield * 100:.2f}%" if profile.dividend_yield else "N/A",
    )
    cols[4].metric("52W High", f"${profile.fifty_two_week_high:,.2f}" if profile.fifty_two_week_high else "N/A")
    cols[5].metric("52W Low", f"${profile.fifty_two_week_low:,.2f}" if profile.fifty_two_week_low else "N/A")

    with st.expander("Company Overview"):
        st.write(profile.summary)

    st.divider()

    # ----------------------------------------------------------------
    # Tabs
    # ----------------------------------------------------------------
    (
        tab_chart,
        tab_indicators,
        tab_forecast,
        tab_trend,
        tab_risk,
        tab_ai,
        tab_recommendation,
        tab_portfolio,
    ) = st.tabs(
        [
            "Candlestick Chart",
            "Technical Indicators",
            "Price Forecast",
            "Trend Classification",
            "Risk Analysis",
            "AI Summary",
            "Recommendation",
            "Portfolio Simulator",
        ]
    )

    # ---- Candlestick ----
    with tab_chart:
        st.plotly_chart(
            candlestick_with_moving_averages(indicators["moving_averages"], ticker),
            use_container_width=True,
        )

    # ---- Technical Indicators ----
    with tab_indicators:
        col1, col2 = st.columns(2)
        with col1:
            st.plotly_chart(rsi_chart(indicators["rsi"]), use_container_width=True)
            st.plotly_chart(bollinger_chart(history["Close"], indicators["bollinger"]), use_container_width=True)
        with col2:
            st.plotly_chart(macd_chart(indicators["macd"]), use_container_width=True)
            st.plotly_chart(atr_chart(indicators["atr"]), use_container_width=True)

    # ---- LSTM Forecast ----
    with tab_forecast:
        st.info(
            "This forecast is generated by an LSTM neural network trained on this stock's "
            "own price history. It reflects statistical patterns only and cannot account for "
            "news, earnings surprises, or broader market shocks. Treat it as one input, not a guarantee."
        )
        with st.spinner("Training LSTM model (first run per session may take a moment)..."):
            forecaster = get_trained_forecaster(ticker, history["Close"], len(history))
            forecast_result = forecaster.forecast(history["Close"])

        recent_history = history["Close"].iloc[-90:]
        st.plotly_chart(
            forecast_chart(
                recent_history,
                forecast_result.forecast_dates,
                forecast_result.forecast_values,
                forecast_result.lower_band,
                forecast_result.upper_band,
                ticker=ticker,
            ),
            use_container_width=True,
        )

        st.subheader("Model Performance (out-of-sample)")
        st.caption(
            f"One-day-ahead errors on the last {forecast_result.n_test_days} trading days, which the "
            "model never saw during training, compared with a naive baseline that predicts "
            "\"tomorrow's price = today's price\". Lower is better."
        )
        m1, m2, m3, m4 = st.columns(4)
        m1.metric(
            "MAE",
            f"${forecast_result.mae:.2f}",
            f"{forecast_result.mae - forecast_result.baseline_mae:+.2f} vs baseline",
            delta_color="inverse",
        )
        m2.metric(
            "RMSE",
            f"${forecast_result.rmse:.2f}",
            f"{forecast_result.rmse - forecast_result.baseline_rmse:+.2f} vs baseline",
            delta_color="inverse",
        )
        m3.metric(
            "MAPE",
            f"{forecast_result.mape:.2f}%",
            f"{forecast_result.mape - forecast_result.baseline_mape:+.2f} pts vs baseline",
            delta_color="inverse",
        )
        m4.metric("Direction Accuracy", f"{forecast_result.directional_accuracy:.1f}%")
        if forecast_result.beats_baseline:
            st.success("The LSTM beat the naive baseline on held-out data.")
        else:
            st.warning(
                "The LSTM did **not** beat the naive baseline on held-out data, so it shows no "
                "reliable forecasting skill for this stock. Its forecast is given no weight in the "
                "Recommendation tab."
            )

        with st.expander("Model Limitations & Explainability"):
            st.markdown(
                """
- **Inputs used:** only this stock's own historical daily returns (a univariate model).
- **How it is tested:** the last ~20% of days are held out; the model and its scaler are
  fitted on earlier data only, then it is retrained on the full history for the live forecast.
- **Uncertainty band:** a 90% interval from the model's out-of-sample error, widening
  further into the future to reflect compounding uncertainty in recursive forecasting.
- **What it can't see:** breaking news, earnings reports, macroeconomic shocks,
  analyst actions, or shifts in market sentiment.
- **Best used for:** gauging short-term momentum alongside other indicators --
  not as a standalone trading signal.
                """
            )

    # ---- Trend Classification ----
    with tab_trend:
        with st.spinner("Training trend classifier..."):
            try:
                trend_result = TrendClassifier(horizon=5).fit_predict(history)
            except ValueError as e:
                st.warning(str(e))
                trend_result = None

        if trend_result:
            st.metric("Predicted 5-Day Trend", trend_result.predicted_trend, f"{trend_result.confidence:.0%} confidence")
            prob_df = pd.DataFrame(
                {"Trend": list(trend_result.class_probabilities.keys()), "Probability": list(trend_result.class_probabilities.values())}
            )
            st.bar_chart(prob_df.set_index("Trend"))
            st.caption(f"Held-out validation accuracy: {trend_result.train_accuracy:.1%}")

    # ---- Risk Analysis ----
    with tab_risk:
        r1, r2, r3, r4, r5 = st.columns(5)
        r1.metric("Annual Return", f"{risk_metrics.annual_return_pct:.2f}%")
        r2.metric("Annual Volatility", f"{risk_metrics.annual_volatility_pct:.2f}%")
        r3.metric("Sharpe Ratio", f"{risk_metrics.sharpe_ratio:.2f}")
        r4.metric("Max Drawdown", f"{risk_metrics.max_drawdown_pct:.2f}%")
        r5.metric("Risk Score", f"{risk_metrics.risk_score:.0f}/100")
        st.progress(min(risk_metrics.risk_score / 100, 1.0))

    # ---- AI Summary ----
    with tab_ai:
        macd_last = indicators["macd"]["Histogram"].iloc[-1]
        forecast_change_pct = (
            (forecast_result.forecast_values[-1] - latest_close) / latest_close * 100
        )
        summary_ctx = SummaryContext(
            ticker=ticker,
            current_price=display_price,
            rsi=float(indicators["rsi"].iloc[-1]),
            macd_signal="bullish" if macd_last > 0 else "bearish",
            ma20=float(indicators["moving_averages"]["MA20"].iloc[-1]),
            ma50=float(indicators["moving_averages"]["MA50"].iloc[-1]),
            forecast_change_pct=float(forecast_change_pct),
            trend=trend_result.predicted_trend if trend_result else "Sideways",
            risk_score=risk_metrics.risk_score,
            volatility_pct=risk_metrics.annual_volatility_pct,
            recommendation="",  # filled in after recommendation is computed below
        )
        # Compute recommendation first so the AI summary can reference it.
        recommendation = generate_recommendation(
            current_price=latest_close,
            rsi_last=float(indicators["rsi"].iloc[-1]),
            macd_hist_last=float(macd_last),
            forecast_last_value=float(forecast_result.forecast_values[-1]),
            trend=trend_result if trend_result else TrendClassifier().fit_predict(history),
            risk=risk_metrics,
            forecast_beats_baseline=forecast_result.beats_baseline,
        )
        summary_ctx.recommendation = recommendation.action

        with st.spinner("Generating AI investment summary..."):
            summary_text = generate_ai_summary(summary_ctx)
        st.markdown(f"> {summary_text}")
        st.caption(
            "Generated using OpenAI/Gemini if an API key is configured, otherwise a "
            "deterministic local template. Not financial advice."
        )

    # ---- Recommendation ----
    with tab_recommendation:
        action_colors = {"BUY": "green", "HOLD": "orange", "SELL": "red"}
        st.markdown(
            f"## :{action_colors[recommendation.action]}[{recommendation.action}]"
            f"  (composite score: {recommendation.score:+.1f} / 100)"
        )
        st.write("**Why:**")
        for reason in recommendation.reasons:
            st.markdown(f"- {reason}")
        st.caption(
            "This recommendation combines technical, forecast, trend, and risk signals "
            "using a transparent rule-based formula. It is not financial advice."
        )

    # ---- Portfolio Simulator ----
    with tab_portfolio:
        st.subheader("Simulate a Past Investment")
        col1, col2 = st.columns(2)
        with col1:
            invest_amount = st.number_input("Investment Amount ($)", min_value=1.0, value=1000.0, step=100.0)
        with col2:
            default_purchase_date = max(history.index[0].date(), date.today() - timedelta(days=365))
            purchase_date = st.date_input(
                "Purchase Date",
                value=default_purchase_date,
                min_value=history.index[0].date(),
                max_value=date.today(),
            )

        if st.button("Simulate Investment"):
            try:
                result = simulate_investment(history, ticker, invest_amount, purchase_date)
                p1, p2, p3 = st.columns(3)
                p1.metric("Current Value", f"${result.current_value:,.2f}")
                p2.metric("Profit / Loss", f"${result.profit_loss:,.2f}", f"{result.return_pct:+.2f}%")
                p3.metric("Shares Purchased", f"{result.shares_purchased:.4f}")
            except ValueError as e:
                st.error(str(e))

        st.divider()
        st.subheader("What-If: Compare Multiple Stocks")
        compare_tickers_input = st.text_input(
            "Comma-separated tickers to compare", value="AAPL, MSFT, GOOGL"
        )
        compare_amount = st.number_input(
            "Investment Amount for Comparison ($)", min_value=1.0, value=1000.0, step=100.0, key="compare_amount"
        )
        compare_date = st.date_input(
            "Purchase Date for Comparison",
            value=default_purchase_date,
            min_value=date(2000, 1, 1),
            max_value=date.today(),
            key="compare_date",
        )

        if st.button("Compare Scenarios"):
            tickers = [t.strip().upper() for t in compare_tickers_input.split(",") if t.strip()]
            results = []
            errors = []
            for t in tickers:
                if not validate_ticker(t):
                    errors.append(f"'{t}' is not a valid ticker symbol.")
                    continue
                try:
                    t_history = load_history(t, period)
                    results.append(simulate_investment(t_history, t, compare_amount, compare_date))
                except ValueError as e:
                    errors.append(f"{t}: {e}")

            for err in errors:
                st.warning(err)

            if results:
                comparison_df = compare_scenarios(results)
                st.dataframe(comparison_df, use_container_width=True)
                st.bar_chart(comparison_df.set_index("Ticker")["Return (%)"])

else:
    st.title("📈 AI Investment Analyst")
    st.markdown(
        """
Welcome! This tool helps you explore a stock's technicals, fundamentals,
short-term forecast, risk profile, and a rule-based Buy/Hold/Sell view --
all in one dashboard.

**Enter a ticker in the sidebar (e.g. AAPL, NVDA, MSFT, GOOGL, TSLA) and click Analyze.**

> **Disclaimer:** This application does not and cannot perfectly predict the
> stock market. All forecasts, classifications, and recommendations are
> derived from historical data using statistical and machine-learning
> techniques, and should be treated as educational and illustrative --
> never as guaranteed outcomes or professional financial advice.
        """
    )
