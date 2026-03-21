import sqlite3
import hashlib
import secrets
import logging
import smtplib
import random
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from functools import lru_cache
from flask import Flask, render_template, request, jsonify, session, redirect, url_for
import yfinance as yf
import pandas as pd
import numpy as np
from sklearn.linear_model import Ridge
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import mean_absolute_error, r2_score
from datetime import datetime, timedelta
import os
import re

from dotenv import load_dotenv
load_dotenv()

from analysis import get_fundamental_analysis, get_technical_analysis, get_quantitative_analysis

# ── Logging ────────────────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", secrets.token_hex(32))
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

DB_PATH  = os.environ.get("DB_PATH", "users.db")
MAIL_EMAIL    = os.environ.get("MAIL_EMAIL", "")
MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD", "")

# ── Database ───────────────────────────────────────────────────────────────────
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db() as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS users (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                username  TEXT    UNIQUE NOT NULL,
                password  TEXT,
                auth_type TEXT    NOT NULL DEFAULT 'email'
            )"""
        )
        conn.commit()


init_db()


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


def is_valid_email(email: str) -> bool:
    return bool(re.match(r"^[\w.+-]+@[\w-]+\.[a-zA-Z]{2,}$", email))


# ── OTP helpers ────────────────────────────────────────────────────────────────
def generate_otp() -> str:
    return str(random.randint(100000, 999999))


def send_otp_email(to_email: str, otp: str) -> bool:
    """Send OTP via Gmail SMTP. Returns True on success."""
    if not MAIL_EMAIL or not MAIL_PASSWORD:
        logger.error("MAIL_EMAIL / MAIL_PASSWORD not set in .env")
        return False
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = "StockWise AI — Your Verification Code"
        msg["From"]    = f"StockWise AI <{MAIL_EMAIL}>"
        msg["To"]      = to_email

        html = f"""
        <div style="font-family:'Segoe UI',sans-serif;background:#07090f;color:#f0f4ff;padding:40px;border-radius:16px;max-width:480px;margin:auto">
          <h2 style="color:#3b82f6;margin-bottom:8px">StockWise <span style="color:#f0f4ff">AI</span></h2>
          <p style="color:#8fa3c0;margin-bottom:32px;font-size:14px">Email Verification</p>
          <p style="margin-bottom:16px">Your one-time verification code is:</p>
          <div style="background:#0c1120;border:1px solid #1a2740;border-radius:12px;padding:24px;text-align:center;margin-bottom:24px">
            <span style="font-size:36px;font-weight:700;letter-spacing:12px;color:#3b82f6">{otp}</span>
          </div>
          <p style="color:#8fa3c0;font-size:13px">This code expires in <strong style="color:#f0f4ff">10 minutes</strong>. Do not share it with anyone.</p>
          <hr style="border-color:#1a2740;margin:24px 0">
          <p style="color:#3d5068;font-size:12px">If you didn't request this, you can safely ignore this email.</p>
        </div>
        """
        msg.attach(MIMEText(html, "html"))

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(MAIL_EMAIL, MAIL_PASSWORD)
            server.sendmail(MAIL_EMAIL, to_email, msg.as_string())
        logger.info("OTP sent to %s", to_email)
        return True
    except Exception as e:
        logger.error("Failed to send OTP email: %s", e)
        return False


# ── Auth routes ────────────────────────────────────────────────────────────────

# Step 1 — Send OTP
@app.route("/send_otp", methods=["POST"])
def send_otp():
    email    = (request.form.get("email") or "").strip().lower()
    password = request.form.get("password") or ""

    if not is_valid_email(email):
        return render_template("login.html", error="Invalid email address.", show_register=True)
    if len(password) < 6:
        return render_template("login.html", error="Password must be at least 6 characters.", show_register=True)

    # Check duplicate
    with get_db() as conn:
        existing = conn.execute("SELECT id FROM users WHERE username=?", (email,)).fetchone()
        if existing:
            return render_template("login.html", error="Email already registered. Please sign in.", show_register=True)

    otp = generate_otp()
    # Store OTP + pending registration info in session
    session["pending_email"]    = email
    session["pending_password"] = hash_password(password)
    session["otp"]              = otp
    session["otp_expiry"]       = (datetime.utcnow() + timedelta(minutes=10)).isoformat()

    if send_otp_email(email, otp):
        return render_template("login.html", otp_sent=True, pending_email=email)
    else:
        return render_template("login.html", error="Failed to send OTP. Check your .env email settings.", show_register=True)


# Step 2 — Verify OTP and create account
@app.route("/verify_otp", methods=["POST"])
def verify_otp():
    entered_otp = (request.form.get("otp") or "").strip()
    stored_otp  = session.get("otp")
    expiry_str  = session.get("otp_expiry")
    email       = session.get("pending_email")
    pwd_hash    = session.get("pending_password")

    if not all([stored_otp, expiry_str, email, pwd_hash]):
        return render_template("login.html", error="Session expired. Please try again.", show_register=True)

    if datetime.utcnow() > datetime.fromisoformat(expiry_str):
        session.pop("otp", None)
        return render_template("login.html", error="OTP expired. Please register again.", show_register=True)

    if entered_otp != stored_otp:
        return render_template("login.html", otp_sent=True, pending_email=email,
                               error="Incorrect OTP. Please try again.")

    # OTP correct — create user
    try:
        with get_db() as conn:
            conn.execute(
                "INSERT INTO users (username, password, auth_type) VALUES (?, ?, ?)",
                (email, pwd_hash, "email"),
            )
            conn.commit()
    except sqlite3.IntegrityError:
        return render_template("login.html", error="Email already registered. Please sign in.")

    # Clean up session OTP data
    for key in ["otp", "otp_expiry", "pending_email", "pending_password"]:
        session.pop(key, None)

    session["user"] = email
    return redirect(url_for("index"))


# Resend OTP
@app.route("/resend_otp", methods=["POST"])
def resend_otp():
    email = session.get("pending_email")
    if not email:
        return render_template("login.html", error="Session expired. Please register again.", show_register=True)

    otp = generate_otp()
    session["otp"]         = otp
    session["otp_expiry"]  = (datetime.utcnow() + timedelta(minutes=10)).isoformat()

    if send_otp_email(email, otp):
        return render_template("login.html", otp_sent=True, pending_email=email,
                               success="A new OTP has been sent to your email.")
    else:
        return render_template("login.html", error="Failed to resend OTP.", show_register=True)


@app.route("/login", methods=["GET", "POST"])
def login():
    if "user" in session:
        return redirect(url_for("index"))

    if request.method == "POST":
        action   = request.form.get("action")
        email    = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""

        if not is_valid_email(email):
            return render_template("login.html", error="Invalid email address.")
        if len(password) < 6:
            return render_template("login.html", error="Password must be at least 6 characters.")

        if action == "login":
            with get_db() as conn:
                row = conn.execute(
                    "SELECT * FROM users WHERE username=? AND password=? AND auth_type='email'",
                    (email, hash_password(password)),
                ).fetchone()
            if row:
                session["user"] = email
                return redirect(url_for("index"))
            return render_template("login.html", error="Invalid email or password.")

    return render_template("login.html")


@app.route("/google_login")
def google_login():
    session["user"] = "google_user@example.com"
    return redirect(url_for("index"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/profile")
def profile():
    if "user" not in session:
        return redirect(url_for("login"))
    return render_template("profile.html", user=session["user"])


@app.route("/")
def index():
    if "user" not in session:
        return redirect(url_for("login"))
    return render_template("index.html")


# ── Helpers ────────────────────────────────────────────────────────────────────
def _get_exchange_rate(currency: str) -> float:
    if currency == "INR":
        return 1.0
    try:
        fx = yf.Ticker(f"{currency}INR=X")
        fx_hist = fx.history(period="2d")
        if not fx_hist.empty:
            return float(fx_hist["Close"].iloc[-1])
    except Exception as e:
        logger.warning("FX fetch failed for %s: %s", currency, e)
    return 1.0


def _build_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    close = df["Close"]
    df["SMA_5"]   = close.rolling(5).mean()
    df["SMA_20"]  = close.rolling(20).mean()
    df["SMA_50"]  = close.rolling(50).mean()
    df["EMA_12"]  = close.ewm(span=12, adjust=False).mean()
    df["EMA_26"]  = close.ewm(span=26, adjust=False).mean()
    df["MACD"]    = df["EMA_12"] - df["EMA_26"]
    delta = close.diff()
    gain  = delta.where(delta > 0, 0).rolling(14).mean()
    loss  = (-delta.where(delta < 0, 0)).rolling(14).mean()
    df["RSI"] = 100 - (100 / (1 + gain / loss.replace(0, np.nan)))
    df["BB_Std"]   = close.rolling(20).std()
    df["BB_Upper"] = df["SMA_20"] + 2 * df["BB_Std"]
    df["BB_Lower"] = df["SMA_20"] - 2 * df["BB_Std"]
    df["BB_Pos"]   = (close - df["BB_Lower"]) / (df["BB_Upper"] - df["BB_Lower"] + 1e-10)
    df["Lag1"]  = close.shift(1)
    df["Lag5"]  = close.shift(5)
    df["Lag20"] = close.shift(20)
    df["Ret1"]  = close.pct_change(1)
    df["Ret5"]  = close.pct_change(5)
    df["Ret20"] = close.pct_change(20)
    df["Vol10"] = df["Ret1"].rolling(10).std()
    df["Vol20"] = df["Ret1"].rolling(20).std()
    df["Volume_Ratio"] = df["Volume"] / df["Volume"].rolling(20).mean()
    df["DateOrdinal"] = df.index.map(lambda d: d.toordinal()) if hasattr(df.index, "map") else df["Date"].apply(lambda d: d.toordinal())
    df.dropna(inplace=True)
    return df


FEATURE_COLS = [
    "DateOrdinal", "SMA_5", "SMA_20", "SMA_50", "EMA_12", "EMA_26", "MACD",
    "RSI", "BB_Pos", "Lag1", "Lag5", "Lag20", "Ret1", "Ret5", "Ret20",
    "Vol10", "Vol20", "Volume_Ratio",
]


def _train_and_predict(hist: pd.DataFrame, days: int = 30):
    df = _build_features(hist)
    available = [c for c in FEATURE_COLS if c in df.columns]
    X = df[available].values
    y = df["Close"].values
    split = int(len(X) * 0.8)
    X_train, X_test = X[:split], X[split:]
    y_train, y_test = y[:split], y[split:]
    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X_train)
    X_test_s  = scaler.transform(X_test)

    lr = Ridge(alpha=1.0)
    lr.fit(X_train_s, y_train)
    lr_mae = mean_absolute_error(y_test, lr.predict(X_test_s))
    lr_r2  = r2_score(y_test, lr.predict(X_test_s))

    gb = GradientBoostingRegressor(n_estimators=200, learning_rate=0.05,
                                    max_depth=4, subsample=0.8, random_state=42)
    gb.fit(X_train_s, y_train)
    gb_mae = mean_absolute_error(y_test, gb.predict(X_test_s))
    gb_r2  = r2_score(y_test, gb.predict(X_test_s))

    last_date   = hist.index[-1].date() if hasattr(hist.index[-1], "date") else hist.iloc[-1]["Date"]
    prev_closes = list(df["Close"].values[-50:])
    future_dates, future_prices = [], []

    for step in range(1, days + 1):
        next_date = last_date + timedelta(days=step)
        if next_date.weekday() >= 5:
            continue
        closes = prev_closes
        sma5   = np.mean(closes[-5:])
        sma20  = np.mean(closes[-20:])
        sma50  = np.mean(closes[-50:]) if len(closes) >= 50 else sma20
        ema12  = float(pd.Series(closes).ewm(span=12, adjust=False).mean().iloc[-1])
        ema26  = float(pd.Series(closes).ewm(span=26, adjust=False).mean().iloc[-1])
        std20  = np.std(closes[-20:]) if len(closes) >= 20 else 0
        bb_u   = sma20 + 2 * std20; bb_l = sma20 - 2 * std20
        deltas = np.diff(closes[-15:])
        gains  = deltas[deltas > 0].mean() if (deltas > 0).any() else 1e-10
        losses = (-deltas[deltas < 0]).mean() if (deltas < 0).any() else 1e-10
        row = {
            "DateOrdinal":  next_date.toordinal(),
            "SMA_5": sma5, "SMA_20": sma20, "SMA_50": sma50,
            "EMA_12": ema12, "EMA_26": ema26, "MACD": ema12 - ema26,
            "RSI": 100 - 100 / (1 + gains / losses),
            "BB_Pos": (closes[-1] - bb_l) / (bb_u - bb_l + 1e-10),
            "Lag1": closes[-1],
            "Lag5": closes[-5] if len(closes) >= 5 else closes[-1],
            "Lag20": closes[-20] if len(closes) >= 20 else closes[-1],
            "Ret1": (closes[-1]-closes[-2])/closes[-2] if len(closes)>=2 else 0,
            "Ret5": (closes[-1]-closes[-5])/closes[-5] if len(closes)>=6 else 0,
            "Ret20":(closes[-1]-closes[-20])/closes[-20] if len(closes)>=21 else 0,
            "Vol10": float(pd.Series(closes[-11:]).pct_change().std()) if len(closes)>=11 else 0,
            "Vol20": float(pd.Series(closes[-21:]).pct_change().std()) if len(closes)>=21 else 0,
            "Volume_Ratio": 1.0,
        }
        feat_s = scaler.transform(np.array([[row[c] for c in available]]))
        pred   = float(gb.predict(feat_s)[0])
        future_dates.append(str(next_date))
        future_prices.append(round(pred, 2))
        prev_closes.append(pred)
        prev_closes = prev_closes[-50:]

    return future_dates, future_prices, {
        "Ridge_MAE": round(lr_mae, 2), "Ridge_R2": round(lr_r2, 4),
        "GB_MAE": round(gb_mae, 2),    "GB_R2":    round(gb_r2, 4),
    }


# ── Prediction endpoint ────────────────────────────────────────────────────────
@app.route("/predict", methods=["POST"])
def predict():
    if "user" not in session:
        return jsonify({"error": "Unauthorized"}), 401
    try:
        data   = request.get_json(force=True, silent=True) or {}
        ticker = (data.get("ticker") or "").strip().upper()
        days   = min(int(data.get("days", 30)), 90)

        if not ticker or not re.match(r"^[A-Z0-9.\-^=]+$", ticker):
            return jsonify({"error": "Invalid ticker symbol."}), 400

        stock = yf.Ticker(ticker)
        hist  = stock.history(period="2y")
        if hist.empty:
            return jsonify({"error": f"No data found for '{ticker}'."}), 404
        if len(hist) < 60:
            return jsonify({"error": "Not enough historical data (need ≥60 trading days)."}), 400

        info     = stock.info
        currency = info.get("currency", "USD")
        fx_rate  = _get_exchange_rate(currency)
        for col in ["Open", "High", "Low", "Close"]:
            if col in hist.columns:
                hist[col] = hist[col] * fx_rate

        fundamental  = get_fundamental_analysis(info)
        technical    = get_technical_analysis(hist.copy())
        quantitative = get_quantitative_analysis(hist.copy())
        future_dates, future_prices, model_metrics = _train_and_predict(hist, days=days)

        hist_display = hist.tail(252).copy()
        hist_display.index = hist_display.index.strftime("%Y-%m-%d")
        historical_data = [
            {"date": str(date), "price": round(float(row["Close"]), 2)}
            for date, row in hist_display.iterrows()
        ]
        current_price    = round(float(hist["Close"].iloc[-1]), 2)
        predicted_change = round(((future_prices[-1] - current_price) / current_price) * 100, 2) if future_prices else 0

        return jsonify({
            "ticker": ticker, "currency": "INR",
            "current_price": current_price, "predicted_change": predicted_change,
            "prediction_days": days, "historical": historical_data,
            "predicted": [{"date": d, "price": p} for d, p in zip(future_dates, future_prices)],
            "fundamental": fundamental, "technical": technical,
            "quantitative": quantitative, "model_metrics": model_metrics,
        })
    except Exception as e:
        logger.exception("Error in /predict")
        return jsonify({"error": "Internal server error. Please try again."}), 500


@app.route("/search_ticker")
def search_ticker():
    if "user" not in session:
        return jsonify({"error": "Unauthorized"}), 401
    q = (request.args.get("q") or "").strip().upper()
    if not q:
        return jsonify([])
    try:
        results = yf.Search(q, max_results=8).quotes
        return jsonify([
            {"symbol": r.get("symbol"), "name": r.get("longname") or r.get("shortname"), "exchange": r.get("exchange")}
            for r in results if r.get("symbol")
        ])
    except Exception:
        return jsonify([])


if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=5000)