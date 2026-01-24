import sqlite3
import hashlib
import secrets
from flask import Flask, render_template, request, jsonify, session, redirect, url_for
import yfinance as yf
import pandas as pd
import numpy as np
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import train_test_split
from datetime import datetime, timedelta
import os

from analysis import get_fundamental_analysis, get_technical_analysis, get_quantitative_analysis

app = Flask(__name__)
app.secret_key = secrets.token_hex(16)  # Set a secret key for sessions

# Database initialization
def init_db():
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE, password TEXT, auth_type TEXT)''')
    conn.commit()
    conn.close()

init_db()

# Helper to hash passwords
def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        action = request.form.get('action')
        
        if action == 'register':
            email = request.form.get('email')
            password = request.form.get('password')
            
            conn = sqlite3.connect('users.db')
            c = conn.cursor()
            try:
                c.execute("INSERT INTO users (username, password, auth_type) VALUES (?, ?, ?)", 
                          (email, hash_password(password), 'email'))
                conn.commit()
                session['user'] = email
                conn.close()
                return redirect(url_for('index'))
            except sqlite3.IntegrityError:
                conn.close()
                return render_template('login.html', error="Email already exists")
                
        elif action == 'login':
            email = request.form.get('email')
            password = request.form.get('password')
            
            conn = sqlite3.connect('users.db')
            c = conn.cursor()
            c.execute("SELECT * FROM users WHERE username=? AND password=? AND auth_type='email'", 
                      (email, hash_password(password)))
            user = c.fetchone()
            conn.close()
            
            if user:
                session['user'] = email
                return redirect(url_for('index'))
            else:
                return render_template('login.html', error="Invalid credentials")
    
    return render_template('login.html')

@app.route('/google_login')
def google_login():
    # Simulation of Google Login
    # In a real app, this would redirect to Google's OAuth2 endpoint
    session['user'] = 'Google User'
    return redirect(url_for('index'))

@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect(url_for('login'))

@app.route('/')
def index():
    if 'user' not in session:
        return redirect(url_for('login'))
    return render_template('index.html')

@app.route('/predict', methods=['POST'])
def predict():
    if 'user' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    try:
        data = request.json
        ticker = data.get('ticker')
        if not ticker:
            return jsonify({'error': 'Ticker is required'}), 400

        # Fetch data
        stock = yf.Ticker(ticker)
        # Fetch 2 years of data to ensure enough training points
        hist = stock.history(period="2y")
        
        if hist.empty:
            return jsonify({'error': 'No data found for this ticker'}), 404

        # Currency Conversion Logic
        info = stock.info
        currency = info.get('currency', 'USD')
        exchange_rate = 1.0
        
        if currency != 'INR':
            try:
                # Fetch USDINR exchange rate for approximation if currency is USD, or try to find directly
                # For simplicity, if not INR, we try to convert via USD or direct pair if possible.
                # A robust way is to just fetch 'USDINR=X' if currency is USD.
                # If currency is something else (e.g. EUR), we need EURINR=X. 
                # Let's stick to a general approach: Get currency-USD then USD-INR, or direct.
                
                # Simple approach: If not INR, fetch pair "INR=X" (which is USD/INR?? No, INR=X is usually 1/USDINR)
                # Let's use specific known pairs or fallback to USD.
                
                fx_ticker = f"{currency}INR=X"
                fx = yf.Ticker(fx_ticker)
                fx_hist = fx.history(period="1d")
                
                if not fx_hist.empty:
                    exchange_rate = fx_hist['Close'].iloc[-1]
                else:
                    # Fallback: Try converting to USD first then to INR
                    # This is getting complex. Let's assume most common non-INR is USD.
                    if currency == 'USD':
                        fx = yf.Ticker("USDINR=X")
                        fx_hist = fx.history(period="1d")
                        if not fx_hist.empty:
                            exchange_rate = fx_hist['Close'].iloc[-1]
            except Exception as e:
                print(f"Currency conversion failed: {e}")
                # Fallback to 1.0 or keep original currency if failed
        
        # Calculate Analysis Metrics BEFORE currency conversion for some (like ratios),
        # but prices inside history should ideally be converted if we want consistent display?
        # Actually standard practice: Ratios (PE) are unitless or per share (EPS needs conversion).
        # Let's extract fundamentals from 'info' directly (mostly ratios or raw values).
        # We'll pass the raw 'info' and raw 'hist' to analysis, or convert 'hist' first?
        # Technicals on converted price is fine. Quantitative on converted price is fine (returns are %)
        
        fundamental = get_fundamental_analysis(info)

        # Apply conversion to history
        hist['Close'] = hist['Close'] * exchange_rate
        
        technical = get_technical_analysis(hist.copy())
        quantitative = get_quantitative_analysis(hist.copy())

        # Prepare data for Linear Regression
        # Predict Close price based on Integer Date
        hist = hist.reset_index()
        hist['Date'] = pd.to_datetime(hist['Date']).dt.date
        hist['DateOrdinal'] = hist['Date'].apply(lambda x: x.toordinal())
        
        X = hist[['DateOrdinal']]
        y = hist['Close']

        # Train model
        model = LinearRegression()
        model.fit(X, y)

        # Predict next 30 days
        last_date = hist['Date'].max()
        future_dates = [last_date + timedelta(days=x) for x in range(1, 31)]
        future_dates_ordinal = [[d.toordinal()] for d in future_dates]
        
        predictions = model.predict(future_dates_ordinal)
        
        # Prepare response
        historical_data = [{'date': str(row['Date']), 'price': row['Close']} for _, row in hist.tail(100).iterrows()]
        predicted_data = [{'date': str(d), 'price': p} for d, p in zip(future_dates, predictions)]
        
        return jsonify({
            'ticker': ticker,
            'currency': 'INR',
            'current_price': hist.iloc[-1]['Close'],
            'historical': historical_data,
            'predicted': predicted_data,
            'fundamental': fundamental,
            'technical': technical,
            'quantitative': quantitative
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True)
