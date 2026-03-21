import pandas as pd
import numpy as np


def get_fundamental_analysis(stock_info):
    """
    Extracts and formats fundamental metrics from yfinance info dictionary.
    """
    def fmt_large(val):
        if val is None:
            return "N/A"
        if val >= 1e12:
            return f"₹{val / 1e12:.2f}T"
        if val >= 1e9:
            return f"₹{val / 1e9:.2f}B"
        if val >= 1e6:
            return f"₹{val / 1e6:.2f}M"
        return f"₹{val:,.2f}"

    def fmt_pct(val):
        return f"{val * 100:.2f}%" if val is not None else "N/A"

    def fmt_val(val, decimals=2):
        return f"{val:.{decimals}f}" if val is not None else "N/A"

    try:
        metrics = {
            "Market Cap": fmt_large(stock_info.get("marketCap")),
            "PE Ratio (Trailing)": fmt_val(stock_info.get("trailingPE")),
            "PE Ratio (Forward)": fmt_val(stock_info.get("forwardPE")),
            "PB Ratio": fmt_val(stock_info.get("priceToBook")),
            "PS Ratio": fmt_val(stock_info.get("priceToSalesTrailing12Months")),
            "EPS (Trailing)": fmt_val(stock_info.get("trailingEps")),
            "EPS (Forward)": fmt_val(stock_info.get("forwardEps")),
            "Revenue (TTM)": fmt_large(stock_info.get("totalRevenue")),
            "Gross Margin": fmt_pct(stock_info.get("grossMargins")),
            "Operating Margin": fmt_pct(stock_info.get("operatingMargins")),
            "Profit Margin": fmt_pct(stock_info.get("profitMargins")),
            "ROE": fmt_pct(stock_info.get("returnOnEquity")),
            "ROA": fmt_pct(stock_info.get("returnOnAssets")),
            "Debt/Equity": fmt_val(stock_info.get("debtToEquity")),
            "Current Ratio": fmt_val(stock_info.get("currentRatio")),
            "Beta": fmt_val(stock_info.get("beta")),
            "52W High": fmt_val(stock_info.get("fiftyTwoWeekHigh")),
            "52W Low": fmt_val(stock_info.get("fiftyTwoWeekLow")),
            "Dividend Yield": fmt_pct(stock_info.get("dividendYield")),
            "Payout Ratio": fmt_pct(stock_info.get("payoutRatio")),
            "Sector": stock_info.get("sector", "N/A"),
            "Industry": stock_info.get("industry", "N/A"),
            "Country": stock_info.get("country", "N/A"),
            "Employees": f"{stock_info.get('fullTimeEmployees', 0):,}" if stock_info.get("fullTimeEmployees") else "N/A",
        }
        return metrics
    except Exception as e:
        print(f"Error in fundamental analysis: {e}")
        return {}


def get_technical_analysis(history):
    """
    Calculates a rich set of technical indicators from historical OHLCV data.
    Returns a dict of latest values plus signal assessments.
    """
    try:
        df = history.copy()
        close = df["Close"]

        # ── Moving Averages ──────────────────────────────────────────────────
        df["SMA_20"]  = close.rolling(20).mean()
        df["SMA_50"]  = close.rolling(50).mean()
        df["SMA_200"] = close.rolling(200).mean()
        df["EMA_12"]  = close.ewm(span=12, adjust=False).mean()
        df["EMA_26"]  = close.ewm(span=26, adjust=False).mean()

        # ── MACD ─────────────────────────────────────────────────────────────
        df["MACD"]        = df["EMA_12"] - df["EMA_26"]
        df["MACD_Signal"] = df["MACD"].ewm(span=9, adjust=False).mean()
        df["MACD_Hist"]   = df["MACD"] - df["MACD_Signal"]

        # ── RSI ──────────────────────────────────────────────────────────────
        delta = close.diff()
        gain  = delta.where(delta > 0, 0).rolling(14).mean()
        loss  = (-delta.where(delta < 0, 0)).rolling(14).mean()
        rs    = gain / loss.replace(0, np.nan)
        df["RSI"] = 100 - (100 / (1 + rs))

        # ── Bollinger Bands (20-day, ±2σ) ────────────────────────────────────
        df["BB_Mid"]   = df["SMA_20"]
        df["BB_Std"]   = close.rolling(20).std()
        df["BB_Upper"] = df["BB_Mid"] + 2 * df["BB_Std"]
        df["BB_Lower"] = df["BB_Mid"] - 2 * df["BB_Std"]
        df["BB_Width"] = (df["BB_Upper"] - df["BB_Lower"]) / df["BB_Mid"]

        # ── Stochastic Oscillator (%K, %D) ───────────────────────────────────
        low14  = df["Low"].rolling(14).min()
        high14 = df["High"].rolling(14).max()
        df["Stoch_K"] = 100 * (close - low14) / (high14 - low14 + 1e-10)
        df["Stoch_D"] = df["Stoch_K"].rolling(3).mean()

        # ── Average True Range (ATR) ─────────────────────────────────────────
        df["Prev_Close"] = close.shift(1)
        df["TR"] = df[["High", "Prev_Close"]].max(axis=1) - df[["Low", "Prev_Close"]].min(axis=1)
        df["ATR"] = df["TR"].rolling(14).mean()

        # ── Volume indicators ────────────────────────────────────────────────
        df["Volume_SMA20"] = df["Volume"].rolling(20).mean()
        df["Volume_Ratio"]  = df["Volume"] / df["Volume_SMA20"]

        # ── OBV (On-Balance Volume) ──────────────────────────────────────────
        obv = [0]
        for i in range(1, len(df)):
            if df["Close"].iloc[i] > df["Close"].iloc[i - 1]:
                obv.append(obv[-1] + df["Volume"].iloc[i])
            elif df["Close"].iloc[i] < df["Close"].iloc[i - 1]:
                obv.append(obv[-1] - df["Volume"].iloc[i])
            else:
                obv.append(obv[-1])
        df["OBV"] = obv

        # ── Latest snapshot ──────────────────────────────────────────────────
        latest = df.iloc[-1]
        price  = latest["Close"]

        def _round(v, d=2):
            return round(float(v), d) if pd.notna(v) else None

        # ── Signal logic ─────────────────────────────────────────────────────
        def trend_signal():
            if pd.isna(latest["SMA_50"]) or pd.isna(latest["SMA_200"]):
                return "Insufficient data"
            if price > latest["SMA_50"] > latest["SMA_200"]:
                return "Strong Uptrend"
            if price > latest["SMA_50"]:
                return "Uptrend"
            if price < latest["SMA_50"] < latest["SMA_200"]:
                return "Strong Downtrend"
            return "Downtrend"

        def rsi_signal(rsi):
            if rsi is None:
                return "N/A"
            if rsi >= 70:
                return "Overbought"
            if rsi <= 30:
                return "Oversold"
            return "Neutral"

        def macd_signal():
            if pd.isna(latest["MACD_Hist"]):
                return "N/A"
            return "Bullish" if latest["MACD_Hist"] > 0 else "Bearish"

        def bb_signal():
            if pd.isna(latest["BB_Upper"]):
                return "N/A"
            if price >= latest["BB_Upper"]:
                return "Near Upper Band (Overbought)"
            if price <= latest["BB_Lower"]:
                return "Near Lower Band (Oversold)"
            return "Within Bands"

        rsi_val = _round(latest["RSI"])

        return {
            # Moving averages
            "SMA_20":  _round(latest["SMA_20"]),
            "SMA_50":  _round(latest["SMA_50"]),
            "SMA_200": _round(latest["SMA_200"]),
            "EMA_12":  _round(latest["EMA_12"]),
            "EMA_26":  _round(latest["EMA_26"]),
            # Oscillators
            "RSI":        rsi_val,
            "Stoch_K":    _round(latest["Stoch_K"]),
            "Stoch_D":    _round(latest["Stoch_D"]),
            # MACD
            "MACD":        _round(latest["MACD"], 4),
            "MACD_Signal": _round(latest["MACD_Signal"], 4),
            "MACD_Hist":   _round(latest["MACD_Hist"], 4),
            # Bollinger Bands
            "BB_Upper": _round(latest["BB_Upper"]),
            "BB_Lower": _round(latest["BB_Lower"]),
            "BB_Width": _round(latest["BB_Width"], 4),
            # Volatility / Volume
            "ATR":          _round(latest["ATR"]),
            "Volume_Ratio": _round(latest["Volume_Ratio"]),
            # Signals
            "Trend_Signal": trend_signal(),
            "RSI_Signal":   rsi_signal(rsi_val),
            "MACD_Signal":  macd_signal(),
            "BB_Signal":    bb_signal(),
        }

    except Exception as e:
        print(f"Error in technical analysis: {e}")
        return {}


def get_quantitative_analysis(history, risk_free_rate: float = 0.065):
    """
    Calculates quantitative / risk metrics.
    risk_free_rate: annual risk-free rate (default 6.5% – approx Indian 10Y gilt).
    """
    try:
        df = history.copy()
        df["Daily_Return"] = df["Close"].pct_change().dropna()
        returns = df["Daily_Return"].dropna()

        # Core stats
        mean_ret  = returns.mean()
        std_ret   = returns.std()
        ann_vol   = std_ret * np.sqrt(252)
        total_ret = (df["Close"].iloc[-1] - df["Close"].iloc[0]) / df["Close"].iloc[0]
        ann_ret   = (1 + total_ret) ** (252 / max(len(df), 1)) - 1

        # Sharpe Ratio
        daily_rf  = risk_free_rate / 252
        sharpe    = (mean_ret - daily_rf) / std_ret * np.sqrt(252) if std_ret != 0 else None

        # Sortino Ratio (downside deviation)
        downside  = returns[returns < 0].std() * np.sqrt(252)
        sortino   = (ann_ret - risk_free_rate) / downside if downside != 0 else None

        # Maximum Drawdown
        cumulative = (1 + returns).cumprod()
        rolling_max = cumulative.cummax()
        drawdown    = (cumulative - rolling_max) / rolling_max
        max_dd      = drawdown.min()

        # Calmar Ratio
        calmar = ann_ret / abs(max_dd) if max_dd != 0 else None

        # Value at Risk (95% and 99%, historical)
        var_95 = np.percentile(returns, 5)
        var_99 = np.percentile(returns, 1)

        # Skewness & Kurtosis
        skewness = returns.skew()
        kurt     = returns.kurtosis()

        # Win rate
        win_rate = (returns > 0).sum() / len(returns)

        def p(v, d=4):
            return f"{v:.{d}f}" if v is not None and not np.isnan(v) else "N/A"

        def pct(v, d=2):
            return f"{v * 100:.{d}f}%" if v is not None and not np.isnan(v) else "N/A"

        return {
            "Total Return (period)":   pct(total_ret),
            "Annualized Return":       pct(ann_ret),
            "Annualized Volatility":   pct(ann_vol),
            "Daily Return Mean":       p(mean_ret),
            "Daily Return Std":        p(std_ret),
            "Sharpe Ratio":            p(sharpe, 3),
            "Sortino Ratio":           p(sortino, 3),
            "Max Drawdown":            pct(max_dd),
            "Calmar Ratio":            p(calmar, 3),
            "VaR 95% (daily)":         pct(var_95),
            "VaR 99% (daily)":         pct(var_99),
            "Skewness":                p(skewness, 3),
            "Kurtosis (excess)":       p(kurt, 3),
            "Win Rate":                pct(win_rate),
        }

    except Exception as e:
        print(f"Error in quantitative analysis: {e}")
        return {}