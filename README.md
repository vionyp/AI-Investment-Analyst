# 📈 Pantau Saham: Indonesian Stock Analysis Web App

[Bahasa Indonesia](README.id.md)

Pantau Saham helps beginners explore stocks on the Indonesia Stock Exchange, in Indonesian or English.
It combines interactive charts, machine learning forecasts, risk analysis, and personal price alerts.

> **Not financial advice.** All figures, forecasts, and recommendations are calculated automatically from
> historical data for educational purposes, and can be wrong.

![Home page](images/beranda.png)

## Features

| Feature | What it does |
|---|---|
| Charts and indicators | Candlesticks, moving averages, RSI, MACD, Bollinger Bands, ATR |
| Price forecast | LSTM forecast for the next 7 trading days, compared with a simple baseline |
| Trend classification | Probability of the price going down, sideways, or up over 5 trading days |
| Risk analysis | Volatility, maximum drawdown, Sharpe ratio, risk score |
| Recommendation | Buy, hold, or sell, with the reasons behind it |
| Investment simulation | "What if I had bought this stock back then?", plus stock comparison |
| AI summary | Optional. Uses a template when no API key is set |
| Watchlist | Personal buy and sell targets with in-app alerts |
| Bitcoin | Bitcoin price in rupiah |
| Two languages | Indonesian by default, English from the sidebar or with `?lang=en` in the link |

![Price forecast](images/prediksi.png)
![Recommendation](images/rekomendasi.png)

## Tools

| Area | Tools |
|---|---|
| Web app | Python, Streamlit |
| Data | yfinance (Yahoo Finance), Pandas, NumPy |
| Machine learning | TensorFlow (LSTM), scikit-learn (Random Forest) |
| Charts | Plotly |
| AI summary | Gemini or OpenAI API |
| Login and database (optional) | Google login, PostgreSQL, SQLAlchemy |
| Email alerts (optional) | GitHub Actions, Gmail SMTP |

## Run it locally

**Windows:** install [Python 3.12](https://www.python.org/downloads/), then double-click `jalankan.bat`.
The first run needs internet, about 2 GB of space, and around 5-10 minutes.

**Manual setup (Python 3.12 or 3.13):**

```bash
python -m venv .venv
.venv\Scripts\activate          # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

No API key or account is required. To enable AI summaries, copy `.env.example` to `.env` and fill in one key.
Never commit `.env` or `secrets.toml`.

Google login and email alerts stay off until the owner configures them. The steps are in the
[Indonesian README](README.id.md#mengaktifkan-login-dan-email).

## How it works

1. **Collect data.** Historical prices are downloaded from Yahoo Finance and cached.
2. **Calculate indicators.** RSI, MACD, and others are computed from the price history.
3. **Forecast the price.** A two-layer LSTM (64 and 32 units) learns from the previous 60 days of closing prices.
   It is trained separately for each stock.
4. **Test the forecast.** The LSTM is evaluated on data it has not seen and compared with a naive guess:
   "tomorrow's price equals today's price".
5. **Classify the trend.** A Random Forest predicts whether the price will rise more than 2%, fall more than 2%,
   or stay in between.
6. **Combine the signals.** A transparent formula produces a score from -75 to +75. The LSTM counts only if it
   beats the naive guess.

## Challenges

- **Stock prices are hard to predict.** The LSTM performed about as well as the naive guess. The app shows this
  comparison and ignores forecasts that do not beat it.
- **Memory usage.** Memory grew with every training run, from 528 MB to 672 MB after three runs. Training now runs in
  a separate process, so the memory is released afterwards.
- **Avoiding misleading labels.** The outcome of the last 5 days is not known yet, so those days are excluded from
  trend training.
- **Unreliable data.** Yahoo Finance can be delayed, incomplete, or unavailable, so the app shows clear messages
  instead of crashing.
- **Useful alerts.** A test on 56 stocks over 5 years showed that "outside the normal range" signals had little
  predictive value. They are shown as information only, while alerts use the user's own prices.

## What makes it stand out

- **Honest about its predictions:** every forecast is compared with a simple baseline.
- **Explainable:** each recommendation shows its score and reasons.
- **Made for beginners in Indonesia:** Indonesian or English interface, rupiah formatting, and simple stock codes.
- **Personal alerts:** based on the user's own purchase price and targets.
- **No sign-up needed:** the analysis pages are open to everyone.

## Limitations

- The recommendations have not been tested against real investment results.
- The models only see prices, not news or financial reports.
- LSTM results can change slightly each time the model is retrained.

## Tests

```bash
python -m unittest discover tests    # about 1 minute, no internet needed
```
