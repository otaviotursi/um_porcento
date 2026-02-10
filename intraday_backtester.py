import pandas as pd
from typing import List, Optional
from intraday_utils import next_candle_open


def simulate_intraday_backtest(price_df: pd.DataFrame, signals_df: pd.DataFrame, stops: List[float] = [0.10, 0.25, 0.50], targets: List[float] = [0.10, 0.25, 0.50, 1.0], exit_on_end_of_day: bool = True) -> pd.DataFrame:
    """Simula execução intraday para cada sinal em `signals_df`.
    price_df deve conter col `Datetime, Open, High, Low, Close`.
    signals_df deve conter `trigger_datetime, side` e demais colunas (ex: signal_rule).
    Retorna DataFrame com uma linha por trade e colunas summary.
    """
    trades = []
    if signals_df is None or signals_df.empty:
        return pd.DataFrame()
    price_df = price_df.copy()
    price_df = price_df.sort_values('Datetime').reset_index(drop=True)
    
    for _, s in signals_df.iterrows():
        trigger_dt = s['trigger_datetime']
        side = s['side']
        signal_rule = s.get('signal_rule', None)  # Preservar signal_rule se existir
        
        nxt = next_candle_open(price_df, trigger_dt)
        if not nxt:
            continue
        entry_dt, entry_price = nxt
        # build levels
        stop_levels = []
        target_levels = []
        if side == 'BUY':
            stop_levels = [entry_price * (1 - sl) for sl in stops]
            target_levels = [entry_price * (1 + tg) for tg in targets]
        else:
            # SELL (short): stop is above entry, target is below
            stop_levels = [entry_price * (1 + sl) for sl in stops]
            target_levels = [entry_price * (1 - tg) for tg in targets]

        exited = False
        exit_dt = None
        exit_price = None
        reason = None
        # iterate subsequent bars until EOD
        fut = price_df[price_df['Datetime'] > entry_dt]
        for _, row in fut.iterrows():
            high = float(row['High'])
            low = float(row['Low'])
            dt = row['Datetime']
            # check targets first for BUY
            if side == 'BUY':
                # target
                for lvl in target_levels:
                    if high >= lvl:
                        exit_dt = dt
                        exit_price = lvl
                        reason = f'TARGET_{round((lvl-entry_price)/entry_price,4)}'
                        exited = True
                        break
                if exited:
                    break
                for lvl in stop_levels:
                    if low <= lvl:
                        exit_dt = dt
                        exit_price = lvl
                        reason = f'STOP_{round((lvl-entry_price)/entry_price,4)}'
                        exited = True
                        break
                if exited:
                    break
            else:
                # SELL side
                for lvl in target_levels:
                    if low <= lvl:
                        exit_dt = dt
                        exit_price = lvl
                        reason = f'TARGET_{round((entry_price-lvl)/entry_price,4)}'
                        exited = True
                        break
                if exited:
                    break
                for lvl in stop_levels:
                    if high >= lvl:
                        exit_dt = dt
                        exit_price = lvl
                        reason = f'STOP_{round((lvl-entry_price)/entry_price,4)}'
                        exited = True
                        break
                if exited:
                    break

        # if not exited, close at EOD close if configured
        if not exited and exit_on_end_of_day:
            # find last row of the same day as entry
            day = entry_dt.date()
            day_rows = price_df[price_df['Datetime'].dt.date == day]
            if not day_rows.empty:
                last = day_rows.iloc[-1]
                exit_dt = last['Datetime']
                exit_price = float(last['Close'])
                reason = 'EOD_CLOSE'
                exited = True

        if not exited:
            continue

        pnl_percent = None
        if side == 'BUY':
            pnl_percent = (exit_price - entry_price) / entry_price
        else:
            pnl_percent = (entry_price - exit_price) / entry_price

        trades.append({
            'entry_datetime': entry_dt,
            'entry_price': entry_price,
            'side': side,
            'exit_datetime': exit_dt,
            'exit_price': exit_price,
            'pnl_percent': pnl_percent,
            'pnl_value': pnl_percent * entry_price,
            'reason_exit': reason,
            'signal_rule': signal_rule
        })

    if not trades:
        return pd.DataFrame()
    df_trades = pd.DataFrame(trades)
    return df_trades
