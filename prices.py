"""Get prices and do the maths. The same functions as stock_report.py."""

import logging
import time

import pandas as pd
import yfinance as yf

logging.getLogger("yfinance").setLevel(logging.CRITICAL)


def get_prices(ticker, tries=3):
    """Return (daily prices, company name, currency). Prices is None if it failed."""
    for attempt in range(tries):
        if attempt > 0:
            time.sleep(5 * attempt)  # wait a little, then try again
        try:
            stock = yf.Ticker(ticker)
            history = stock.history(period="5y")  # adjusted for splits and dividends
        except Exception as error:
            print(f"{ticker}: {error}")
            continue
        if history.empty:
            continue
        prices = history["Close"].dropna()
        prices.index = prices.index.tz_localize(None).normalize()
        info = stock.history_metadata
        return prices, info.get("longName") or ticker, info.get("currency") or ""
    return None, None, None


def return_since(prices, years):
    """Total return over the last N years, or None if the history is too short."""
    start = prices.index[-1] - pd.DateOffset(years=years)
    before = prices[prices.index <= start]
    if before.empty:
        return None
    return float(prices.iloc[-1] / before.iloc[-1] - 1)


def yearly_return(prices):
    """Average growth per year over the whole period (called CAGR)."""
    years = (prices.index[-1] - prices.index[0]).days / 365.25
    if years < 1:
        return None
    return float((prices.iloc[-1] / prices.iloc[0]) ** (1 / years) - 1)


def volatility(prices):
    """How much the price jumps around, per year. Higher means riskier."""
    daily_returns = prices.pct_change().dropna()
    years = (prices.index[-1] - prices.index[0]).days / 365.25
    return float(daily_returns.std() * (len(daily_returns) / years) ** 0.5)


def worst_fall(prices):
    """The biggest drop from a high point."""
    return float((prices / prices.cummax() - 1).min())
