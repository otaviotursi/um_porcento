"""
Otimização de Stops Loss e Stop Gain (Targets).
Testa múltiplas combinações e retorna a que gera maior lucro.
"""
import argparse
import os
import pandas as pd
from data_fetcher import fetch_intraday
from signals import signal_from_open, signal_prev_close_vs_open, signal_peak_hour_vs_open, signal_peak_volume_vs_close
from intraday_backtester import simulate_intraday_backtest
import itertools


def run_backtest_combo(tickers, start, end, interval, stops, targets):
    """Executa backtest para uma combinação específica de stops e targets.
    Rastreia qual tipo de sinal (2.1, 2.2, 2.3, 2.7) gerou cada trade.
    """
    all_trades = []
    for t in tickers:
        df = fetch_intraday(t, interval, start, end)
        if df is None or df.empty:
            continue
        
        # Gerar sinais com labels
        s1 = signal_from_open(df)
        if not s1.empty:
            s1['signal_rule'] = '2.1_Open'
        
        s2 = signal_prev_close_vs_open(df)
        if not s2.empty:
            s2['signal_rule'] = '2.2_PrevClose'
        
        s3 = signal_peak_hour_vs_open(df)
        if not s3.empty:
            s3['signal_rule'] = '2.3_PeakHour'
        
        s4 = signal_peak_volume_vs_close(df)
        if not s4.empty:
            s4['signal_rule'] = '2.7_PeakVolume'
        
        signals = pd.concat([s1, s2, s3, s4], ignore_index=True, sort=False)
        
        if signals.empty:
            continue
        
        trades = simulate_intraday_backtest(df, signals, stops=stops, targets=targets)
        if trades is None or trades.empty:
            continue
        
        trades['ticker'] = t
        all_trades.append(trades)
    
    if not all_trades:
        return None
    
    df_all = pd.concat(all_trades, ignore_index=True, sort=False)
    
    # Calcular métricas
    n_trades = len(df_all)
    total_pnl_value = df_all['pnl_value'].sum()
    total_pnl_percent = df_all['pnl_percent'].sum()
    mean_pnl_percent = df_all['pnl_percent'].mean()
    
    # Contar winners e losers
    winners = len(df_all[df_all['pnl_value'] > 0])
    losers = len(df_all[df_all['pnl_value'] < 0])
    win_rate = (winners / n_trades * 100) if n_trades > 0 else 0
    
    # Calcular métricas por tipo de sinal (rule)
    signal_stats = {}
    if 'signal_rule' in df_all.columns:
        for rule in df_all['signal_rule'].dropna().unique():
            rule_trades = df_all[df_all['signal_rule'] == rule]
            signal_stats[rule] = {
                'count': len(rule_trades),
                'pnl_value': rule_trades['pnl_value'].sum(),
                'pnl_percent': rule_trades['pnl_percent'].sum(),
                'winners': len(rule_trades[rule_trades['pnl_value'] > 0]),
                'win_rate': (len(rule_trades[rule_trades['pnl_value'] > 0]) / len(rule_trades) * 100) if len(rule_trades) > 0 else 0
            }
    
    return {
        'stops': stops,
        'targets': targets,
        'n_trades': n_trades,
        'winners': winners,
        'losers': losers,
        'win_rate': win_rate,
        'total_pnl_value': total_pnl_value,
        'total_pnl_percent': total_pnl_percent,
        'mean_pnl_percent': mean_pnl_percent,
        'total_pnl_value_str': f"R${total_pnl_value:,.2f}",
        'signal_stats': signal_stats,
        'df_trades': df_all  # Retornar também o DataFrame completo
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--tickers', default='WIN1!,WDO1!', help='Comma separated tickers')
    p.add_argument('--start', default='2025-01-01')
    p.add_argument('--end', default='2026-01-31')
    p.add_argument('--interval', default='60m')
    p.add_argument('--outdir', default='results/optimization')
    args = p.parse_args()
    
    tickers = [t.strip() for t in args.tickers.split(',')]
    
    # Grid de stops loss e stop gains a testar
    stop_losses = [
        [0.10],           # -10%
        [0.20],           # -20%
        [0.25],     # -10%, -20%
        [0.50],     # -10%, -25%
        [1.0], # -5%, -15%, -25%
    ]
    
    targets = [
        [0.10],                      # +10%
        [0.20],                      # +20%
        [0.50],                      # +50%
        [1.0],                       # +100%
        [0.50],                # +10%, +50%
        [0.20, 1.0],                 # +20%, +100%
        [0.50, 1.0],                 # +20%, +100%
        [0.25, 0.50, 1.0],    # +10%, +25%, +50%, +100%
        [0.20, 0.50, 1.0],          # +20%, +50%, +100%
    ]
    
    print(f"Testando {len(stop_losses) * len(targets)} combinações de stops/targets...")
    print(f"Período: {args.start} → {args.end}")
    print(f"Tickers: {', '.join(tickers)}\n")
    
    os.makedirs(args.outdir, exist_ok=True)
    
    results = []
    best_result = None
    total_combos = len(stop_losses) * len(targets)
    
    # Arquivo para salvar resultados incrementalmente
    results_file = os.path.join(args.outdir, f'optimization_results_{args.start}_{args.end}_final.csv')
    trades_file = os.path.join(args.outdir, f'all_trades_{args.start}_{args.end}_final.csv')
    
    all_trades_list = []  # Acumular todos os trades para salvar depois
    
    for i, (sl, tg) in enumerate(itertools.product(stop_losses, targets)):
        result = run_backtest_combo(tickers, args.start, args.end, args.interval, sl, tg)
        print(f"  [{i+1}/{total_combos}] Stops: {sl} | Targets: {tg} → ", end='')
        if result:
            # Extrair trades e sinal_stats
            df_trades = result.pop('df_trades')
            signal_stats = result.pop('signal_stats')
            
            # Encontrar melhor sinal por lucro
            if signal_stats:
                best_sig, best_pnl = max(signal_stats.items(), key=lambda x: x[1]['pnl_value'])
                result['best_signal_rule'] = best_sig
                result['best_signal_pnl'] = best_pnl['pnl_value']
            else:
                result['best_signal_rule'] = 'N/A'
                result['best_signal_pnl'] = 0
            
            # Guardar signal_stats como JSON string para poder salvar em CSV depois
            result['signal_stats_json'] = str(signal_stats)
            
            results.append(result)
            all_trades_list.append(df_trades)
            
            if best_result is None or result['total_pnl_value'] > best_result['total_pnl_value']:
                best_result = result.copy()
                best_result['signal_stats'] = signal_stats  # Guardar também como dict para depois
            
            # Salvar incrementalmente a cada 5 combinações
            if (i + 1) % 5 == 0:
                df_results_partial = pd.DataFrame(results)
                df_results_partial = df_results_partial.sort_values('total_pnl_value', ascending=False)
                df_results_partial.to_csv(results_file, index=False)
                print(f"  [{i+1}/{total_combos}] Processado - Salvo em tempo real")
    
    # Salvar resultados finais
    df_results = pd.DataFrame(results)
    df_results = df_results.sort_values('total_pnl_value', ascending=False)
    df_results.to_csv(results_file, index=False)
    
    # Salvar todos os trades
    if all_trades_list:
        df_all_trades = pd.concat(all_trades_list, ignore_index=True, sort=False)
        df_all_trades.to_csv(trades_file, index=False)
    
    print(f"\n✅ Resultados salvos em: {results_file}")
    if all_trades_list:
        print(f"✅ Trades salvos em: {trades_file}")
    
    # Mostrar top 10
    print("\n" + "="*120)
    print("TOP 10 COMBINAÇÕES (por lucro total)".center(120))
    print("="*120)
    
    for idx, (i, row) in enumerate(df_results.head(10).iterrows(), 1):
        sl_str = ', '.join([f"{int(x*100)}%" for x in row['stops']])
        tg_str = ', '.join([f"{int(x*100)}%" for x in row['targets']])
        best_sig = row['best_signal_rule'] if isinstance(row['best_signal_rule'], str) else str(row['best_signal_rule'])
        print(f"\n#{idx}")
        print(f"  Stops Loss:      {sl_str}")
        print(f"  Stop Gains:      {tg_str}")
        print(f"  Melhor Sinal:    {best_sig}")
        print(f"  Trades:          {int(row['n_trades'])} (W:{int(row['winners'])} L:{int(row['losers'])} WR:{row['win_rate']:.1f}%)")
        print(f"  Lucro Total:     {row['total_pnl_value_str']} ({row['total_pnl_percent']:+.2f}%)")
        print(f"  Lucro Médio:     {row['mean_pnl_percent']*100:+.3f}% por operação")
    
    # Mostrar melhor
    if best_result:
        sl_str = ', '.join([f"{int(x*100)}%" for x in best_result['stops']])
        tg_str = ', '.join([f"{int(x*100)}%" for x in best_result['targets']])
        best_sig = best_result['best_signal_rule'] if isinstance(best_result['best_signal_rule'], str) else str(best_result['best_signal_rule'])
        
        print("\n" + "="*120)
        print("🏆 MELHOR COMBINAÇÃO 🏆".center(120))
        print("="*120)
        print(f"\nStops Loss:      {sl_str}")
        print(f"Stop Gains:      {tg_str}")
        print(f"\nEstatísticas Gerais:")
        print(f"  Total de Trades:      {int(best_result['n_trades'])}")
        print(f"  Operações Vencedoras: {int(best_result['winners'])} ({best_result['win_rate']:.1f}%)")
        print(f"  Operações Perdedoras: {int(best_result['losers'])}")
        print(f"\nResultado Final:")
        print(f"  💰 Lucro em Reais:    {best_result['total_pnl_value_str']}")
        print(f"  📈 Retorno Total:     {best_result['total_pnl_percent']:+.2f}%")
        print(f"  📊 Retorno Médio:     {best_result['mean_pnl_percent']*100:+.3f}% por operação")
        
        # Mostrar estatísticas por tipo de sinal
        signal_stats_display = best_result.get('signal_stats', {})
        if signal_stats_display:
            print(f"\n📊 Desempenho por Tipo de Operação:")
            print(f"  {'-'*116}")
            for rule, stats in sorted(signal_stats_display.items(), 
                                     key=lambda x: x[1]['pnl_value'], reverse=True):
                print(f"  {str(rule):20s} → {int(stats['count']):4d} ops | "
                      f"Lucro: R${stats['pnl_value']:12,.2f} ({stats['pnl_percent']:+8.2f}%) | "
                      f"Win Rate: {stats['win_rate']:5.1f}%")
        
        print("="*120 + "\n")


if __name__ == '__main__':
    main()
