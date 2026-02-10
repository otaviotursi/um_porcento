import pandas as pd
import itertools
import os
import time
from datetime import datetime, timedelta
from main import run_strategy
from concurrent.futures import ProcessPoolExecutor, as_completed


def generate_parameter_combinations():
    """Gera todas as combinações de parâmetros a serem testadas"""
    # params = {
    #     'min_dy': [1.0],
    #     'days_before': [0],
    #     'days_after': [1],
    #     'allow_overlap': [True],
    #     'valor_investido': [1000],
    #     'stop_loss': [0.10],
    #     'remove_income': [False],
    #     'consolidate': [True],
    #     'volume_minimo': [250_000],
    # }
    # params = {
    #     'min_dy': [0.8,1.0,1.2,1.5],
    #     'days_before': [0,1,2,3,5],
    #     'days_after': [1,3,5,7,10,15,21],
    #     'allow_overlap': [True],
    #     'valor_investido': [1000],
    #     'stop_loss': [0.10],
    #     'remove_income': [False],
    #     'consolidate': [True],
    #     'volume_minimo': [70_000,100_000,150_000],
    #     'hold_until_breakeven': [False, True]
    # }

    params = {
        'min_dy': [1.0],
        'days_before': [5],
        'days_after': [1,21],
        'allow_overlap': [True],
        'valor_investido': [1000],
        'stop_loss': [0.10],
        'remove_income': [False],
        'consolidate': [True],
        'volume_minimo': [70_000,100_000,150_000],
        'hold_until_breakeven': [False, True],
        'include_dividend_in_breakeven': [False, True],
    }

    keys = params.keys()
    combinations = [dict(zip(keys, v)) for v in itertools.product(*params.values())]
    return combinations


def init_results_file():
    """Inicializa o arquivo de resultados"""
    try:
        os.makedirs('optimization', exist_ok=True)
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f'optimization/results_{timestamp}.csv'
        
        headers = [
            'min_dy', 'days_before', 'days_after', 'allow_overlap',
            'valor_investido', 'CapitalAcumulado(R$)','CapitalAcumuladoMinimo(R$)', 'retorno_percentual', 'csv_file',
            'num_trades', 'num_breakeven', 'expectancy', 'score'
        ]
        pd.DataFrame(columns=headers).to_csv(filename, index=False)
        return filename
    except Exception as e:
        print(f"[ERRO] Falha ao criar arquivo de resultados: {e}")
        return None


def save_result(filename, result):
    """Salva um único resultado no arquivo CSV"""
    try:
        df = pd.read_csv(filename)
        df_new = pd.concat([df, pd.DataFrame([result])], ignore_index=True)
        # Score composto: maior capital, menos trades, menos breakeven
        if 'num_trades' in df_new.columns and 'num_breakeven' in df_new.columns:
            alpha = 10
            beta = 50
            df_new['score'] = df_new['CapitalAcumulado(R$)'].fillna(0) - alpha * df_new['num_trades'].fillna(0) - beta * df_new['num_breakeven'].fillna(0)
        # Reordena por CapitalAcumulado(R$) antes de salvar
        df_new = df_new.sort_values('CapitalAcumulado(R$)', ascending=False).reset_index(drop=True)
        df_new.to_csv(filename, index=False)
        df_new.to_excel(filename.replace(".csv", ".xlsx"), index=False)

        capital_final = result['CapitalAcumulado(R$)']
        retorno = result['retorno_percentual']
        print(f"💾 Resultado salvo: R$ {capital_final:.2f} ({retorno:.2f}%)")

        # Top 15 geral
        top_results = df_new.head(15)
        print("\n🏆 Top 15 geral:")
        print(top_results.to_string(index=False))

        # Top 15 com capital > 1000
        df_filtered = df_new[df_new['CapitalAcumulado(R$)'] > 1000]
        top_results_filtered = df_filtered.head(15)
        print("\n🏆 Top 15 com CapitalAcumulado(R$) > 1000:")
        if not top_results_filtered.empty:
            print(top_results_filtered.to_string(index=False))
        else:
            print("[INFO] Nenhum resultado com CapitalAcumulado(R$) > 1000 até agora.")
            
        # Top 5 por score composto
        if 'score' in df_new.columns:
            top_score = df_new.sort_values('score', ascending=False).head(5)
            print("\n🏆 Top 5 por score composto (lucro, menos trades, menos breakeven):")
            print(top_score.to_string(index=False))
    except Exception as e:
        print(f"[ERRO] Falha ao salvar resultado: {e}")


def run_single_combination(params, start_date, end_date):
    try:
        capital_final, capital_min, _, csv_file, num_descartados, num_winners, num_losers, best_trade_value, worst_trade_value = run_strategy(
            **params,
            start=start_date,
            end=end_date,
            verbose=False,
            salvar_negociar = False,
            include_predictions = False
        )
        # Calcula métricas extras
        num_trades = None
        num_breakeven = None
        expectancy = None
        if csv_file and os.path.exists(csv_file):
            try:
                df = pd.read_csv(csv_file, sep=';')
                num_trades = len(df)
                # Conta trades com passou_do_prazo True-X
                if 'passou_do_prazo' in df.columns:
                    num_breakeven = df['passou_do_prazo'].astype(str).str.startswith('True-').sum()
                else:
                    num_breakeven = 0
                # Expectancy (retorno médio por trade)
                if 'Retorno(R$)' in df.columns:
                    expectancy = df['Retorno(R$)'].mean()
            except Exception as e:
                print(f"[ERRO] Falha ao ler csv de trades: {e}")
        result = {
            **params,
            'CapitalAcumulado(R$)': capital_final,
            'CapitalAcumuladoMinimo(R$)': capital_min,
            'retorno_percentual': ((capital_final - params['valor_investido']) / params['valor_investido']) * 100,
            'csv_file': csv_file,
            'num_trades': num_trades,
            'num_breakeven': num_breakeven,
            'expectancy': expectancy,
            'expectancy': expectancy,
            'num_descartados': num_descartados,
            'num_winners': num_winners,
            'num_losers': num_losers,
            'best_trade_value': best_trade_value,
            'worst_trade_value': worst_trade_value
        }
        return result
    except Exception as e:
        print(f"[ERRO] Falha ao testar combinação: {e}")
        return None


def run_optimization(start_date="2025-01-01", end_date="2025-11-15", max_workers=4):
    """Executa a otimização testando várias combinações de parâmetros"""
    print("=== Otimização de Parâmetros ===")

    results_file = init_results_file()
    if not results_file:
        return None

    combinations = generate_parameter_combinations()
    total = len(combinations)
    print(f"\n🔢 Total de combinações: {total}")

    start_time = time.time()
    estimated_avg_time = None

    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(run_single_combination, params, start_date, end_date) for params in combinations]
        for i, future in enumerate(as_completed(futures), 1):
            result = future.result()
            if result:
                save_result(results_file, result)
            print(f"➡️  {i}/{total} concluído(s)")

    total_time = time.time() - start_time
    print(f"\n✅ Otimização concluída! Tempo total: {total_time/60:.1f} min")
    print(f"Resultados salvos em: {results_file}")
    return results_file


if __name__ == "__main__":
    run_optimization()
