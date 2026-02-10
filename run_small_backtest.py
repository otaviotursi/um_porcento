import argparse
import os
import pandas as pd
from data_fetcher import fetch_intraday
from signals import signal_from_open, signal_prev_close_vs_open, signal_peak_hour_vs_open, signal_peak_volume_vs_close
from intraday_backtester import simulate_intraday_backtest


def run(tickers, start, end, interval, outdir):
    os.makedirs(outdir, exist_ok=True)
    all_trades = []
    for t in tickers:
        print(f"Processing {t} interval={interval} {start}->{end}")
        df = fetch_intraday(t, interval, start, end)
        if df is None or df.empty:
            print(f"No data for {t}")
            continue
        s1 = signal_from_open(df)
        s2 = signal_prev_close_vs_open(df)
        s3 = signal_peak_hour_vs_open(df)
        s4 = signal_peak_volume_vs_close(df)
        signals = pd.concat([s1, s2, s3, s4], ignore_index=True, sort=False)
        if signals.empty:
            print(f"No signals for {t}")
            continue
        trades = simulate_intraday_backtest(df, signals)
        if trades is None or trades.empty:
            print(f"No trades simulated for {t}")
            continue
        trades['ticker'] = t
        all_trades.append(trades)
        # save per-ticker
        out_file = os.path.join(outdir, f'backtest_{t}_{interval}_{start}_{end}.csv')
        trades.to_csv(out_file, index=False)
        print(f"Saved {out_file}")

    if all_trades:
        df_all = pd.concat(all_trades, ignore_index=True, sort=False)
        summary_file = os.path.join(outdir, f'backtest_summary_{start}_{end}.csv')
        # basic summary
        summary = {
            'n_trades': len(df_all),
            'mean_pnl_percent': df_all['pnl_percent'].mean(),
            'sum_pnl_value': df_all['pnl_value'].sum()
        }
        pd.DataFrame([summary]).to_csv(summary_file, index=False)
        print(f"Saved summary {summary_file}")


def main():
    p = argparse.ArgumentParser()
    # p.add_argument('--tickers', default='^BVSP,BRL=X', help='Comma separated tickers')
    p.add_argument('--tickers', default='WIN1!,WDO1!', help='Comma separated tickers')
    p.add_argument('--start',default='2025-01-01')
    p.add_argument('--end', default='2026-01-01')
    p.add_argument('--interval', default='60m')
    p.add_argument('--outdir', default='results/backtests')
    args = p.parse_args()
    tickers = [t.strip() for t in args.tickers.split(',')]
    run(tickers, args.start, args.end, args.interval, args.outdir)


if __name__ == '__main__':
    main()
