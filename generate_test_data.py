"""
Gera dados intraday de teste para WIN1! e WDO1! (2025-01-01 até 2026-01-31)
para fins de backtest sem depender do yfinance.
"""
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import os

def generate_intraday_prices(ticker, start_date, end_date, initial_price, volatility=0.02, drift=0.0001):
    """
    Gera preços intraday simulados usando movimento browniano geométrico.
    """
    start = pd.to_datetime(start_date)
    end = pd.to_datetime(end_date)
    
    # Criar índice de horas de pregão (10:00 a 17:00, 1 hora cada)
    date_range = pd.date_range(start=start, end=end, freq='B')  # Apenas dias úteis
    datetimes = []
    for d in date_range:
        for h in range(10, 18):  # 10:00 a 17:00
            datetimes.append(pd.Timestamp(year=d.year, month=d.month, day=d.day, hour=h, minute=0))
    
    datetimes = pd.DatetimeIndex(datetimes)
    n = len(datetimes)
    
    # Simulação de preços com random walk
    np.random.seed(42 + hash(ticker) % 1000)
    returns = np.random.normal(drift, volatility, n)
    prices = initial_price * np.exp(np.cumsum(returns))
    
    # Gerar OHLCV (com dados realistas)
    data = []
    for i, dt in enumerate(datetimes):
        p = prices[i]
        open_p = p
        # Simular High/Low/Close com jitter
        high_p = p * (1 + np.random.uniform(0, volatility))
        low_p = p * (1 - np.random.uniform(0, volatility))
        close_p = p * (1 + np.random.uniform(-volatility/2, volatility/2))
        volume = np.random.uniform(100000, 5000000)
        
        data.append({
            'Datetime': dt,
            'Open': round(open_p, 2),
            'High': round(high_p, 2),
            'Low': round(low_p, 2),
            'Close': round(close_p, 2),
            'Volume': int(volume)
        })
    
    df = pd.DataFrame(data)
    return df

# Gera dados para WIN1! (mini índice, começando em ~100000)
print("Gerando dados para WIN1!...")
df_win = generate_intraday_prices('WIN1!', '2025-01-01', '2026-01-31', initial_price=100000, volatility=0.015)
os.makedirs('data_cache', exist_ok=True)
df_win.to_csv('data_cache/price_WIN1!.60m.csv', index=False)
print(f"Salvou {len(df_win)} linhas em data_cache/price_WIN1!.60m.csv")

# Gera dados para WDO1! (mini dólar, começando em ~5.0)
print("Gerando dados para WDO1!...")
df_wdo = generate_intraday_prices('WDO1!', '2025-01-01', '2026-01-31', initial_price=5.0, volatility=0.012)
df_wdo.to_csv('data_cache/price_WDO1!.60m.csv', index=False)
print(f"Salvou {len(df_wdo)} linhas em data_cache/price_WDO1!.60m.csv")

print("\nDados de teste gerados com sucesso!")
print(df_win.head())
print(df_wdo.head())
