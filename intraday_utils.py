import pandas as pd
from datetime import datetime, time, timedelta
from typing import Tuple, Optional


def resample_df(df: pd.DataFrame, interval: str) -> pd.DataFrame:
    """Resample o DataFrame para `interval` (pandas offset alias: '1T','5T','15T','60T').
    Espera coluna `Datetime` como datetime64.
    """
    df = df.copy()
    df = df.set_index('Datetime')
    rule = interval
    if interval.endswith('m'):
        minutes = int(interval[:-1])
        rule = f'{minutes}T'
    elif interval.endswith('h'):
        hours = int(interval[:-1])
        rule = f'{hours}H'
    agg = {
        'Open': 'first',
        'High': 'max',
        'Low': 'min',
        'Close': 'last',
        'Volume': 'sum'
    }
    df2 = df.resample(rule).agg(agg).dropna(how='all')
    df2 = df2.reset_index()
    return df2


def first_open_of_day(df: pd.DataFrame, market_open_hour: int = 10) -> Optional[list]:
    """Retorna lista de (datetime, open) da primeira vela do pregão por dia.
    Se não encontrar hora de abertura, retorna a primeira vela disponível do dia.
    """
    if df.empty:
        return []
    df = df.copy()
    results = []
    for d in sorted(df['Datetime'].dt.date.unique()):
        day_data = df[df['Datetime'].dt.date == d]
        same_hour = day_data[day_data['Datetime'].dt.hour >= market_open_hour]
        if not same_hour.empty:
            idx = same_hour.index[0]
        else:
            idx = day_data.index[0]
        
        dt_val = df.loc[idx, 'Datetime']
        if hasattr(dt_val, 'to_pydatetime'):
            dt_val = dt_val.to_pydatetime()
        open_val = float(df.loc[idx, 'Open'])
        results.append((dt_val, open_val))
    return results


def last_close_of_prev_day(df: pd.DataFrame, ref_date: datetime.date) -> Optional[Tuple[datetime, float]]:
    """Retorna (datetime, close) do último registro do dia anterior a `ref_date`."""
    if df.empty:
        return None
    prev = df[df['Datetime'].dt.date < ref_date]
    if prev.empty:
        return None
    idx = prev.sort_values('Datetime').index[-1]
    dt_val = df.loc[idx, 'Datetime']
    if hasattr(dt_val, 'to_pydatetime'):
        dt_val = dt_val.to_pydatetime()
    close_val = float(df.loc[idx, 'Close'])
    return (dt_val, close_val)


def next_candle_open(df: pd.DataFrame, trigger_dt: datetime) -> Optional[Tuple[datetime, float]]:
    """Retorna (datetime, open) da primeira vela com Datetime > trigger_dt."""
    fut = df[df['Datetime'] > trigger_dt]
    if fut.empty:
        return None
    r = fut.iloc[0]  # Use iloc for positional indexing
    dt_val = r['Datetime']
    if hasattr(dt_val, 'to_pydatetime'):
        dt_val = dt_val.to_pydatetime()
    open_val = float(r['Open'])
    return (dt_val, open_val)
