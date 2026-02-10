import pandas as pd
from typing import List
from intraday_utils import first_open_of_day, last_close_of_prev_day


def _find_cross_day(df_day: pd.DataFrame, lower: float, upper: float):
    """Procura o primeiro timestamp do dia em que Low <= lower (compra) ou High >= upper (venda).
    Retorna dict com keys: trigger_datetime, side, trigger_price
    """
    for idx, row in df_day.iterrows():
        low_val = float(row['Low'])
        high_val = float(row['High'])
        dt_val = row['Datetime']
        if hasattr(dt_val, 'to_pydatetime'):
            dt_val = dt_val.to_pydatetime()
        
        if low_val <= lower:
            return {'trigger_datetime': dt_val, 'side': 'BUY', 'trigger_price': low_val}
        if high_val >= upper:
            return {'trigger_datetime': dt_val, 'side': 'SELL', 'trigger_price': high_val}
    return None


def signal_from_open(df: pd.DataFrame, thresholds: List[float] = [0.01, 0.02], market_open_hour: int = 10) -> pd.DataFrame:
    """Regra 2.1: para cada dia, compara o Open da primeira vela com níveis +/- thresholds.
    Gera sinais quando as velas do dia cruzam os níveis.
    """
    signals = []
    days = first_open_of_day(df, market_open_hour=market_open_hour)
    if not days:
        return pd.DataFrame()
    df = df.copy()
    df['date'] = df['Datetime'].dt.date
    for dt, open_price in days:
        if hasattr(dt, 'date'):
            d = dt.date()
        else:
            d = dt
        day_df = df[df['date'] == d]
        for t in thresholds:
            upper = open_price * (1 + t)
            lower = open_price * (1 - t)
            res = _find_cross_day(day_df, lower, upper)
            if res:
                signals.append({
                    'date': d,
                    'signal_type': 'open_based',
                    'side': res['side'],
                    'threshold': t,
                    'trigger_datetime': res['trigger_datetime'],
                    'trigger_price': res['trigger_price']
                })
    return pd.DataFrame(signals)


def signal_prev_close_vs_open(df: pd.DataFrame, thresholds: List[float] = [0.01, 0.02]) -> pd.DataFrame:
    """Regra 2.2: para cada dia, pega o close do dia anterior e procura cruzamentos nos preços do dia atual."""
    signals = []
    df = df.copy()
    df['date'] = df['Datetime'].dt.date
    unique_dates = sorted(df['date'].unique())
    if len(unique_dates) < 2:
        return pd.DataFrame()
    for i in range(1, len(unique_dates)):
        prev_date = unique_dates[i - 1]
        today = unique_dates[i]
        prev_df = df[df['date'] == prev_date]
        if prev_df.empty:
            continue
        prev_close_row = prev_df.sort_values('Datetime').iloc[-1]
        prev_close = float(prev_close_row['Close'])
        day_df = df[df['date'] == today]
        for t in thresholds:
            upper = prev_close * (1 + t)
            lower = prev_close * (1 - t)
            res = _find_cross_day(day_df, lower, upper)
            if res:
                signals.append({
                    'date': today,
                    'signal_type': 'prev_close_vs_open',
                    'side': res['side'],
                    'threshold': t,
                    'trigger_datetime': res['trigger_datetime'],
                    'trigger_price': res['trigger_price']
                })
    return pd.DataFrame(signals)


def signal_peak_hour_vs_open(df: pd.DataFrame, thresholds: List[float] = [0.01, 0.02]) -> pd.DataFrame:
    """Regra 2.3: identifica a vela com maior High do dia anterior (por hora) e compara com o Open de hoje.
    Aqui assumimos df já em base horária ou menor; a função usa o High máximo por dia e seu open.
    """
    signals = []
    df = df.copy()
    df['date'] = df['Datetime'].dt.date
    unique_dates = sorted(df['date'].unique())
    if len(unique_dates) < 2:
        return pd.DataFrame()
    for i in range(1, len(unique_dates)):
        prev_date = unique_dates[i - 1]
        today = unique_dates[i]
        prev_day = df[df['date'] == prev_date]
        if prev_day.empty:
            continue
        # encontra row com maior High
        peak = prev_day.sort_values('High', ascending=False).iloc[0]
        peak_open = float(peak['Open'])
        day_df = df[df['date'] == today]
        if day_df.empty:
            continue
        for t in thresholds:
            upper = peak_open * (1 + t)
            lower = peak_open * (1 - t)
            res = _find_cross_day(day_df, lower, upper)
            if res:
                signals.append({
                    'date': today,
                    'signal_type': 'peak_hour_vs_open',
                    'side': res['side'],
                    'threshold': t,
                    'trigger_datetime': res['trigger_datetime'],
                    'trigger_price': res['trigger_price']
                })
    return pd.DataFrame(signals)

def signal_peak_volume_vs_close(df: pd.DataFrame, thresholds: List[float] = [0.01, 0.02]) -> pd.DataFrame:
    """Regra 2.7: identifica a vela com maior Volume do dia anterior e compara seu Close com o preço de hoje.
    Gera sinais quando preço de hoje cruza os níveis percentuais do Close dessa vela.
    """
    signals = []
    df = df.copy()
    df['date'] = df['Datetime'].dt.date
    unique_dates = sorted(df['date'].unique())
    if len(unique_dates) < 2:
        return pd.DataFrame()
    
    for i in range(1, len(unique_dates)):
        prev_date = unique_dates[i - 1]
        today = unique_dates[i]
        
        # Identifica vela com maior volume no dia anterior
        prev_day = df[df['date'] == prev_date]
        if prev_day.empty:
            continue
        
        peak_vol = prev_day.sort_values('Volume', ascending=False).iloc[0]
        peak_vol_close = float(peak_vol['Close'])
        
        # Busca cruzamentos no dia de hoje
        day_df = df[df['date'] == today]
        if day_df.empty:
            continue
        
        for t in thresholds:
            upper = peak_vol_close * (1 + t)
            lower = peak_vol_close * (1 - t)
            res = _find_cross_day(day_df, lower, upper)
            if res:
                signals.append({
                    'date': today,
                    'signal_type': 'peak_volume_vs_close',
                    'side': res['side'],
                    'threshold': t,
                    'trigger_datetime': res['trigger_datetime'],
                    'trigger_price': res['trigger_price']
                })
    
    return pd.DataFrame(signals)