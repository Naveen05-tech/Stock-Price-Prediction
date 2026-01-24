import pandas as pd
import numpy as np

def get_fundamental_analysis(stock_info):
    """
    Extracts fundamental metrics from yfinance info dictionary.
    """
    try:
        metrics = {
            'Market Cap': stock_info.get('marketCap'),
            'PE Ratio': stock_info.get('trailingPE'),
            'Forward PE': stock_info.get('forwardPE'),
            'EPS': stock_info.get('trailingEps'),
            '52 Week High': stock_info.get('fiftyTwoWeekHigh'),
            '52 Week Low': stock_info.get('fiftyTwoWeekLow'),
            'Dividend Yield': stock_info.get('dividendYield'),
            'Sector': stock_info.get('sector'),
            'Industry': stock_info.get('industry')
        }
        # Format large numbers
        if metrics['Market Cap']:
            metrics['Market Cap'] = f"{metrics['Market Cap']:,}"
        
        return metrics
    except Exception as e:
        print(f"Error in fundamental analysis: {e}")
        return {}

def get_technical_analysis(history):
    """
    Calculates technical indicators from historical data.
    """
    try:
        # Simple Moving Averages
        history['SMA_50'] = history['Close'].rolling(window=50).mean()
        history['SMA_200'] = history['Close'].rolling(window=200).mean()
        
        # RSI (Relative Strength Index)
        delta = history['Close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        history['RSI'] = 100 - (100 / (1 + rs))
        
        # Latest values
        latest = history.iloc[-1]
        
        return {
            'SMA_50': latest['SMA_50'],
            'SMA_200': latest['SMA_200'],
            'RSI': latest['RSI']
        }
    except Exception as e:
        print(f"Error in technical analysis: {e}")
        return {}

def get_quantitative_analysis(history):
    """
    Calculates quantitative metrics from historical data.
    """
    try:
        # Daily Returns
        history['Daily_Return'] = history['Close'].pct_change()
        
        # Volatility (Annualized)
        volatility = history['Daily_Return'].std() * np.sqrt(252)
        
        # Total Return (over the period loaded, typically 2y in app.py)
        total_return = (history['Close'].iloc[-1] - history['Close'].iloc[0]) / history['Close'].iloc[0]
        
        return {
            'Annualized Volatility': f"{volatility:.2%}",
            'Total Return (2y)': f"{total_return:.2%}",
            'Daily Return Mean': f"{history['Daily_Return'].mean():.4f}",
            'Daily Return Std': f"{history['Daily_Return'].std():.4f}"
        }
    except Exception as e:
        print(f"Error in quantitative analysis: {e}")
        return {}
