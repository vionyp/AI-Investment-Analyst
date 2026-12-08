# 📈 AI Investment Analyst

An end-to-end, portfolio-ready web application that helps investors explore a stock's
technicals, fundamentals, short-term forecast, and risk profile, and generates a
transparent, rule-based **Buy / Hold / Sell** view — all backed by an AI-generated,
plain-English summary.

> **This project does not, and cannot, perfectly predict the stock market.** Every
> forecast, trend classification, and recommendation is derived from historical data
> using statistical and machine-learning models with well-known limitations. Nothing
> in this application constitutes financial advice.

---

## Table of Contents

- [Project Overview](#project-overview)
- [Problem Statement](#problem-statement)
- [Business Value](#business-value)
- [Features](#features)
- [Dataset](#dataset)
- [Model Architecture](#model-architecture)
- [Evaluation Metrics](#evaluation-metrics)
- [Folder Structure](#folder-structure)
- [Installation Guide](#installation-guide)
- [Screenshots](#screenshots)
- [Future Improvements](#future-improvements)

---

## Project Overview

AI Investment Analyst is a Streamlit web app that combines classical technical
analysis, fundamental snapshots, a deep-learning price forecaster, a machine-learning
trend classifier, a quantitative risk engine, and an LLM-generated narrative summary
into a single interactive dashboard. It also includes a portfolio simulator for
exploring "what if I had invested $X on date Y" scenarios across one or many tickers.

## Problem Statement

Individual investors are often faced with fragmented tools: one app for charts,
another for fundamentals, a spreadsheet for risk metrics, and no single place that
ties it all together into a coherent, explainable view. Meanwhile, many "AI stock
predictor" tools overstate their certainty, implying they can reliably predict future
prices. This project aims to demonstrate a more honest approach: combine multiple
complementary signals, present their **uncertainty** clearly, and let the investor
make the final call.

## Business Value

- **Consolidation** — replaces several disconnected tools with one dashboard.
- **Transparency** — every recommendation shows *why* it was generated (rule-based
  scoring, not a black box).
- **Education** — surfaces model limitations, confidence intervals, and evaluation
  metrics rather than hiding them.
- **Decision support, not automation** — designed to inform a human decision, not
  replace one.

## Features

1. **Stock Search** — enter any ticker (AAPL, NVDA, MSFT, GOOGL, TSLA, …) and pull
   fresh historical data automatically via `yfinance`.
2. **Interactive Dashboard** — current price, market cap, P/E ratio, dividend yield,
   52-week high/low, volume, and company overview.
3. **Candlestick Chart** — interactive Plotly candlesticks with MA20 / MA50 / MA200
   overlays.
4. **Technical Indicators** — RSI, MACD, Bollinger Bands, EMA, and ATR, each
   plotted interactively.
5. **Deep Learning Price Forecast** — a TensorFlow/Keras LSTM forecasts the next 7
   trading days, with an uncertainty band and actual-vs-predicted visualization.
6. **Trend Classification** — a Random Forest classifier labels the near-term regime
   as **Bullish**, **Bearish**, or **Sideways**, with class probabilities.
7. **Risk Analysis** — annualized volatility, maximum drawdown, Sharpe ratio, annual
   return, and a composite 0–100 risk score.
8. **AI Investment Summary** — an LLM (OpenAI GPT or Google Gemini, with a
   deterministic local fallback) narrates the computed metrics in plain English.
9. **Buy / Hold / Sell Recommendation** — combines technicals, forecast, trend, and
   risk into a single scored recommendation with itemized reasoning.
10. **Portfolio Simulator** — enter an amount, purchase date, and ticker to see
    current value, profit/loss, and return %.
11. **What-If Scenarios** — compare multiple tickers and/or amounts side by side.
12. **Performance Evaluation** — MAE, RMSE, and MAPE for the LSTM forecaster,
    computed via walk-forward backtesting.
13. **Explainability** — every tab that uses a model surfaces its confidence,
    accuracy, and stated limitations.

## Dataset

All price and fundamental data is pulled live via the [`yfinance`](https://pypi.org/project/yfinance/)
package, which wraps Yahoo Finance's public endpoints. No dataset is bundled with the
repository — the app always analyzes fresh data for whatever ticker the user enters.

- **History window:** configurable (6 months to max available), daily bars.
- **Fields used:** Open, High, Low, Close, Volume, plus fundamental snapshot fields
  (market cap, trailing P/E, dividend yield, 52-week range, sector/industry, business
  summary).

## Model Architecture

### LSTM Price Forecaster (`utils/lstm_forecast.py`)

A univariate, sliding-window LSTM trained per-ticker, per-session:

```
Input (60-day lookback, 1 feature: scaled close price)
  → LSTM(64, return_sequences=True)
  → Dropout(0.2)
  → LSTM(32)
  → Dropout(0.2)
  → Dense(16, relu)
  → Dense(1)               # next day's scaled close price
```

- Data is scaled with `MinMaxScaler` and windowed into 60-day sequences.
- Trained with Adam + MSE loss, early stopping on validation loss.
- 7-day-ahead forecasts are produced **recursively**: each predicted day is fed back
  in as input for the next prediction. The confidence band widens with each step
  (scaled by `sqrt(step)` × backtested RMSE) to reflect compounding uncertainty.

### Trend Classifier (`utils/trend_classifier.py`)

A `RandomForestClassifier` (200 trees, max depth 6, balanced class weights) trained
on engineered features: RSI, MACD histogram, 5/10-day returns, price-vs-MA20/MA50
distance, and rolling 10-day volatility. Labels are derived from realized 5-day
forward returns (thresholds at ±2%).

### Recommendation Engine (`utils/recommendation.py`)

A transparent, additive rule-based scorer (not a black-box model) that combines:
RSI extremes, MACD momentum sign, LSTM-implied expected return, trend-classifier
output (weighted by its own confidence), and a risk-based dampening term — producing
a score from −100 to +100 and a BUY / HOLD / SELL label with itemized reasons.

## Evaluation Metrics

The LSTM forecaster is evaluated via walk-forward backtesting on historical data:

| Metric | Description |
|---|---|
| **MAE**  | Mean Absolute Error, in price units |
| **RMSE** | Root Mean Squared Error, in price units (also used to size the confidence band) |
| **MAPE** | Mean Absolute Percentage Error |

The trend classifier reports held-out validation accuracy on a chronological
train/test split (no shuffling, to avoid look-ahead leakage).

## Folder Structure

```
AI-Investment-Analyst/
│
├── app.py                  # Streamlit entry point / UI orchestration
├── requirements.txt
├── README.md
├── notebooks/               # exploratory notebooks (optional)
├── data/                    # local data cache / exports (optional, gitignored)
├── models/                  # saved model artifacts (optional)
├── utils/
│   ├── __init__.py
│   ├── data_loader.py       # yfinance data & fundamentals
│   ├── indicators.py        # RSI, MACD, Bollinger, EMA, ATR
│   ├── charts.py            # Plotly figure builders
│   ├── risk.py               # volatility, drawdown, Sharpe, risk score
│   ├── lstm_forecast.py     # LSTM training / forecasting / evaluation
│   ├── trend_classifier.py  # Random Forest Bullish/Bearish/Sideways classifier
│   ├── recommendation.py    # Buy/Hold/Sell scoring engine
│   ├── ai_summary.py        # OpenAI/Gemini narrative generation + fallback
│   └── portfolio.py         # portfolio simulation & what-if comparisons
├── assets/                  # static assets (css, icons, etc.)
├── images/                  # README screenshots
└── outputs/                 # exported reports / charts (optional)
```

## Installation Guide

### 1. Clone and set up a virtual environment

```bash
git clone <your-repo-url>
cd AI-Investment-Analyst
python3 -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

> **Note:** TensorFlow is a large dependency. If you only want the technical /
> fundamental / risk / portfolio features without the LSTM forecast, you can
> comment out the `tensorflow` line, but the Price Forecast tab requires it.

### 3. (Optional) Configure an LLM API key

The AI Summary tab works out of the box with a deterministic local fallback. To use
a real LLM instead, set one of:

```bash
export OPENAI_API_KEY="sk-..."
# or
export GEMINI_API_KEY="..."
```

You can also place these in a `.env` file and load them with `python-dotenv`.

### 4. Run the app

```bash
streamlit run app.py
```

Then open the URL Streamlit prints (typically `http://localhost:8501`) and enter a
ticker such as `AAPL`, `NVDA`, `MSFT`, `GOOGL`, or `TSLA` in the sidebar.

## Screenshots

_Add screenshots of the running app here, e.g._

```
images/dashboard.png
images/candlestick.png
images/forecast.png
images/recommendation.png
```

## Future Improvements

- Add multivariate LSTM inputs (volume, sentiment, sector indices) instead of price-only.
- Persist trained models to `models/` and only retrain on a schedule instead of per session.
- Add authentication and saved/multi-asset portfolios instead of single-session simulation.
- Backtest the rule-based recommendation engine itself against historical outcomes.
- Add news-sentiment analysis as an additional signal feeding the recommendation engine.
- Containerize with Docker and add CI (lint + unit tests) via GitHub Actions.

---

**Disclaimer:** This project is for educational and portfolio purposes only. It is
not investment advice, and past performance (real or simulated) is not indicative of
future results. Always do your own research and/or consult a licensed financial
advisor before making investment decisions.
