from utils import update_data_cache, get_tickers_descomissionados

from data_fetcher import get_dividend_events
from analyzer import rank_best_trades
from my_scheduler import schedule_trades
from backtester import run_backtest
from plotter import plot_equity_curve
from file_utils import save_trades_to_csv, update_negociar_trades

def run_strategy(
    min_dy=1,          # DY mínimo
    days_before=5,       # Dias antes da data ex para compra
    days_after=1,        # Dias depois da data ex para venda
    allow_overlap=True, # Se permite sobreposição de datas
    valor_investido=1000,# Capital inicial para backtest
    start="2025-11-01", # Data inicial
    end="2026-01-01",   # Data final
    verbose=False,       # Se deve imprimir mensagens de progresso
    stop_loss=0.10,       # Stop loss diário em porcentagem
    volume_minimo=70_000, # Volume financeiro mínimo para considerar a ação
    remove_income=False, #remove eventos de proventos são JCP
    consolidate=True, # Se deve consolidar eventos de dividendos próximos
    reinvest=False, # Se deve reinvestir o capital acumulado
    hold_until_breakeven=True, # Se deve segurar posição até break-even quando há prejuízo. Se sobrepõe ao stop_loss, caso aqui ativo, desativa stop_loss
    include_dividend_in_breakeven=False, # Se deve incluir dividendo no cálculo do break-even
    remove_outliers=20, # Limite para remover outliers (None = não remove)
    salvar_negociar = True,
    include_predictions = True,
    max_loss_months = 6 # se none entao desativado
):
    """
    Executa a estratégia de dividendos com os parâmetros especificados.
    
    Returns:
        tuple: (capital_final, histórico, arquivo_csv)
    """
    if verbose:
        print("=== Estratégia de Dividendos B3 ===")
        print(f"Parâmetros:")
        print(f"- DY mínimo: {min_dy}%")
        print(f"- Dias antes: {days_before}")
        print(f"- Dias depois: {days_after}")
        print(f"- Overlap: {'Sim' if allow_overlap else 'Não'}")
        print(f"- Capital inicial: R$ {valor_investido:.2f}")
        print(f"- Período: {start} até {end}")

    if verbose:
        print("\n🔍 Buscando eventos de dividendos...")
    # Lista de ações para monitorar
    # acoes_monitoradas = [
    #     "UGPA3", "ITSA4", "CPFE3", "DIRR3", "SUZB3", 
    #     "TIMS3", "CURY3", "ENGI11", "BBSE3", "RECV3",
    #     "TAEE11", "EGIE3", "ELET6", "CYRE3", "CMIN3",
    #     "PETR3", "SANB11", "CXSE3", "ISAE4", "BRAP4",
    #     "CMIG4"
    # ]
    acoes_monitoradas = []
    
    # eventos = get_dividend_events(start, end, min_dy=min_dy, remove_income=remove_income, consolidate=consolidate, stock_filter=acoes_monitoradas)
    eventos = get_dividend_events(start, end, min_dy=min_dy, remove_income=remove_income, consolidate=consolidate, verbose=verbose, stock_filter=acoes_monitoradas, salvar_negociar=salvar_negociar,days_before=days_before, days_after=days_after, include_predictions=include_predictions)
    if verbose:
        print(f"{len(eventos)} eventos encontrados.")

    if verbose:
        print("\n📈 Simulando operações...")
    trades, trades_descartados = rank_best_trades(eventos, days_before, days_after, valor_investido, stop_loss, volume_minimo, reinvest=reinvest, hold_until_breakeven=hold_until_breakeven, include_dividend_in_breakeven=include_dividend_in_breakeven, remove_outliers=remove_outliers, verbose=verbose, min_dy=min_dy, max_loss_months=max_loss_months)
    if verbose:
        print(f"Trades gerados: {len(trades)}")
        for _, row in trades.iterrows():
            print(f"{row['Ticker']}: {row['DataCom']} - DY: {row['DY']}% - Tipo: {row['Tipo']}")
    
    if(trades_descartados is not None and len(trades_descartados) > 0):
        save_trades_to_csv(trades_descartados, min_dy, days_before, days_after, allow_overlap, valor_investido, stop_loss, remove_income, consolidate, volume_minimo, hold_until_breakeven=hold_until_breakeven, include_dividend_in_breakeven=include_dividend_in_breakeven, is_descartado=True)
        if salvar_negociar:
            update_negociar_trades(trades_descartados, is_descartado=True)
        
    if(len(trades) == 0):
        print("[WARN] Nenhum trade gerado.")
        return 0, 0, None, None, 0, 0, 0, 0, 0
    
    if verbose:
        print(f"\n🧮 Montando cronograma {'COM' if allow_overlap else 'SEM'} sobreposição...")
    agendados = schedule_trades(trades, allow_overlap)
    if verbose:
        print(f"Trades agendados: {len(agendados)}")
    if salvar_negociar:
        update_negociar_trades(agendados)

    # Salva os trades agendados em CSV com nome personalizado
    output_file = save_trades_to_csv(agendados, min_dy, days_before, days_after, allow_overlap, valor_investido, stop_loss, remove_income, consolidate, volume_minimo, hold_until_breakeven=hold_until_breakeven, include_dividend_in_breakeven=include_dividend_in_breakeven)
    if output_file and verbose:
        print(f"💾 Trades salvos em: {output_file}")

    if verbose:
        print("\n💰 Rodando backtest...")
    capital_final, capital_min, hist = run_backtest(agendados, verbose, valor_investido)
    num_winners, num_losers, best_trade_value, worst_trade_value = printAnalysis(capital_final, capital_min, hist, agendados, verbose)
    
    return capital_final, capital_min, hist, output_file,len(trades_descartados), num_winners, num_losers, best_trade_value, worst_trade_value
    
def printAnalysis(capital_final, capital_min, hist, agendados, verbose):
    if verbose:
        print(f"Capital final: R$ {capital_final:.2f}")
        plot_equity_curve(hist)
        print("📊 Gráfico gerado.")

        # ===== Insights Detalhados =====
        print("\n📊 Insights dos resultados:")
        
        # Debug: verificar tipo e estrutura dos trades
        # print(f"[DEBUG] Tipo de agendados: {type(agendados)}")
        # if hasattr(agendados, 'columns'):
        #     print(f"[DEBUG] Colunas disponíveis: {list(agendados.columns)}")
        # elif isinstance(agendados, list) and len(agendados) > 0:
        #     print(f"[DEBUG] Chaves do primeiro trade: {list(agendados[0].keys()) if isinstance(agendados[0], dict) else 'Não é dict'}")
        
        # Se agendados é DataFrame, converter para lista de dicts
        if hasattr(agendados, 'to_dict'):
            agendados_list = agendados.to_dict('records')
        else:
            agendados_list = agendados
        
        # Filtra apenas trades válidos (dict)
        valid_trades = [t for t in agendados_list if isinstance(t, dict)]
        print(f"[DEBUG] Trades válidos encontrados: {len(valid_trades)}")
        
        if valid_trades and len(valid_trades) > 0:
            print(f"[DEBUG] Chaves do primeiro trade válido: {list(valid_trades[0].keys())}")
        
        # Tentar diferentes nomes de campo para retorno
        return_field = None
        possible_fields = ["Retorno(R$)", "retorno dividendo + valorizacao", "return", "retorno_total", "retorno"]
        
        for field in possible_fields:
            if valid_trades and field in valid_trades[0]:
                return_field = field
                break
        
        print(f"[DEBUG] Campo de retorno encontrado: {return_field}")
        
        if return_field:
            returns = [t[return_field] for t in valid_trades]
        else:
            returns = []
        ativos = [t["Ticker"] for t in valid_trades if "Ticker" in t]
        datas = [t["DataCompra"] for t in valid_trades if "DataCompra" in t]

        num_winners = sum(1 for r in returns if r > 0)
        num_losers = sum(1 for r in returns if r <= 0)
        print(f"- Número de trades vencedores: {num_winners}")
        print(f"- Número de trades perdedores: {num_losers}")

        if returns:
            import numpy as np
            expectancy = np.mean(returns)
            print(f"- Expectancy (retorno médio por trade): {expectancy:.2f} R$")
            print(f"- Mediana dos retornos: {np.median(returns):.2f} R$")
            print(f"- Desvio padrão dos retornos: {np.std(returns):.2f} R$")
            print(f"- Retorno máximo: {np.max(returns):.2f} R$")
            print(f"- Retorno mínimo: {np.min(returns):.2f} R$")
            print(f"- 25º percentil: {np.percentile(returns, 25):.2f} R$")
            print(f"- 75º percentil: {np.percentile(returns, 75):.2f} R$")

            # Top 3 melhores e piores trades
            if return_field:
                print("\nTop 5 melhores trades:")
                for t in sorted(valid_trades, key=lambda x: x[return_field], reverse=True)[:5]:
                    ticker = t.get('Ticker', t.get('ticker', 'N/A'))
                    data = t.get('DataCompra', t.get('data_compra', 'N/A'))
                    print(f"  {ticker} {data} -> {t[return_field]:.2f} R$")
                print("Top 5 piores trades:")
                for t in sorted(valid_trades, key=lambda x: x[return_field])[:5]:
                    ticker = t.get('Ticker', t.get('ticker', 'N/A'))
                    data = t.get('DataCompra', t.get('data_compra', 'N/A'))
                    print(f"  {ticker} {data} -> {t[return_field]:.2f} R$")

        # Trades por ativo
        if ativos:
            from collections import Counter
            ativos_count = Counter(ativos)
            print("\nTop 5 ativos mais operados:")
            for ativo, count in ativos_count.most_common(5):
                print(f"  {ativo}: {count} trades")

        # Dias sem operação
        if datas:
            from datetime import datetime
            datas_dt = sorted(set(datas))
            datas_dt = [datetime.strptime(d, "%Y-%m-%d") if isinstance(d, str) else d for d in datas_dt]
            dias_sem_op = 0
            if len(datas_dt) > 1:
                dias_sem_op = sum((datas_dt[i] - datas_dt[i-1]).days > 1 for i in range(1, len(datas_dt)))
            print(f"\n- Dias sem operação (gaps > 1 dia): {dias_sem_op}")

        # Média diária de trades
        dias_ativos = (hist["date"][-1] - hist["date"][0]).days if isinstance(hist, dict) and "date" in hist and len(hist["date"]) > 1 else 0
        media_diaria_trades = len(agendados) / dias_ativos if dias_ativos > 0 else 0
        print(f"- Média diária de trades realizados: {media_diaria_trades:.2f}")
        print(f"- Capital mínimo alcançado: R$ {capital_min:.2f}")

        # Retornos mensais e anuais
        from collections import defaultdict
        
        # Debug: verificar estrutura do hist
        print(f"[DEBUG] Tipo de hist: {type(hist)}")
        if isinstance(hist, dict):
            print(f"[DEBUG] Chaves do hist: {list(hist.keys())}")
        elif hasattr(hist, 'keys'):
            print(f"[DEBUG] Atributos do hist: {list(hist.keys())}")
        elif isinstance(hist, list) and len(hist) > 0:
            print(f"[DEBUG] Exemplo de elemento em hist: {hist[0]}")
        
        def calculate_returns_periodic(hist):
            if not isinstance(hist, dict) or "date" not in hist or "capital" not in hist:
                print(f"[DEBUG] Hist inválido - tipo: {type(hist)}, chaves: {list(hist.keys()) if hasattr(hist, 'keys') else 'N/A'}")
                return {}, {}
                
            if len(hist["date"]) == 0 or len(hist["capital"]) == 0:
                print("[DEBUG] Hist vazio")
                return {}, {}
                
            print(f"[DEBUG] Hist válido - {len(hist['date'])} registros de data")
            returns_monthly = {}
            returns_annual = {}
            monthly_values = defaultdict(list)
            annual_values = defaultdict(list)
            
            for date, capital in zip(hist["date"], hist["capital"]):
                ym = date.strftime("%Y-%m")
                y = date.year
                monthly_values[ym].append(capital)
                annual_values[y].append(capital)
                
            for ym, caps in monthly_values.items():
                if len(caps) > 1 and caps[0] > 0:
                    returns_monthly[ym] = (caps[-1] - caps[0]) / caps[0] * 100
                    
            for y, caps in annual_values.items():
                if len(caps) > 1 and caps[0] > 0:
                    returns_annual[y] = (caps[-1] - caps[0]) / caps[0] * 100
                    
            return returns_monthly, returns_annual

        # Converter hist para dicionário se necessário

        if isinstance(hist, list) and len(hist) > 0:
            # Usar DataCompra como data e CapitalAcumulado(R$) como capital
            if isinstance(hist[0], dict) and "DataCompra" in hist[0] and "CapitalAcumulado(R$)" in hist[0]:
                hist_dict = {
                    "date": [h["DataCompra"] for h in hist],
                    "capital": [h["CapitalAcumulado(R$)"] for h in hist]
                }
            else:
                hist_dict = None
        else:
            hist_dict = hist

        if hist_dict:
            returns_monthly, returns_annual = calculate_returns_periodic(hist_dict)
        else:
            returns_monthly, returns_annual = {}, {}

        print("\n- Retorno mensal (%):")
        if returns_monthly:
            for mes, ret in sorted(returns_monthly.items()):
                print(f"  {mes}: {ret:.2f}%")
            media_mensal = sum(returns_monthly.values()) / len(returns_monthly)
            print(f"  Média mensal: {media_mensal:.2f}%")
        else:
            print("  (nenhum dado)")

        print("- Retorno anual (%):")
        if returns_annual:
            for ano, ret in sorted(returns_annual.items()):
                print(f"  {ano}: {ret:.2f}%")
            media_anual = sum(returns_annual.values()) / len(returns_annual)
            print(f"  Média anual: {media_anual:.2f}%")
        else:
            print("  (nenhum dado)")

        # Análise de sobreposições
        def analyze_overlaps(trades):
            trades = [t for t in trades if isinstance(t, dict)]
            intervals = []
            for t in trades:
                start = t.get("start_date")
                end = t.get("end_date")
                valor = t.get("capital_invested", 1000)
                intervals.append((start, end, valor))
            events = []
            for start, end, valor in intervals:
                events.append((start, +valor))
                events.append((end, -valor))
            events.sort(key=lambda x: x[0])
            max_concurrent = 0
            current_invested = 0
            values_concurrent = []
            num_overlaps = 0
            for i in range(len(events)):
                date, val_change = events[i]
                current_invested += val_change
                values_concurrent.append(current_invested)
                if current_invested > 1000:
                    num_overlaps += 1
                if current_invested > max_concurrent:
                    max_concurrent = current_invested
            valor_total_sobreposicoes = sum(v for v in values_concurrent if v > 1000)
            return num_overlaps, valor_total_sobreposicoes

        num_overlaps, valor_total_sobreposicoes = analyze_overlaps(agendados)
        print(f"\n- Número de trades sobrepostos (eventos simultâneos): {num_overlaps}")
        print(f"- Valor total investido nas sobreposições: R$ {valor_total_sobreposicoes:.2f}")
    
    # Calcular valores de retorno (funciona mesmo se verbose=False)
    num_winners = 0
    num_losers = 0
    best_trade_value = None
    worst_trade_value = None
    
    # Converter agendados para lista se necessário
    if hasattr(agendados, 'to_dict'):
        agendados_list = agendados.to_dict('records')
    else:
        agendados_list = agendados
    
    # Filtra trades válidos
    valid_trades = [t for t in agendados_list if isinstance(t, dict)]
    
    # Encontrar campo de retorno
    return_field = None
    possible_fields = ["Retorno(R$)", "retorno dividendo + valorizacao", "return", "retorno_total", "retorno"]
    for field in possible_fields:
        if valid_trades and field in valid_trades[0]:
            return_field = field
            break
    
    # Calcular estatísticas
    if return_field and valid_trades:
        returns = [t[return_field] for t in valid_trades]
        num_winners = sum(1 for r in returns if r > 0)
        num_losers = sum(1 for r in returns if r <= 0)
        
        # Melhor e pior trade
        sorted_best = sorted(valid_trades, key=lambda x: x[return_field], reverse=True)
        sorted_worst = sorted(valid_trades, key=lambda x: x[return_field])
        best_trade_value = sorted_best[0][return_field] if sorted_best else None
        worst_trade_value = sorted_worst[0][return_field] if sorted_worst else None
    
    return num_winners, num_losers, best_trade_value, worst_trade_value

def atualizar_cache_preco():
    tickers_descomissionados = get_tickers_descomissionados("tickers_descomissionados.txt")
    update_data_cache(data_cache_dir="data_cache", ignore_tickers=tickers_descomissionados)


def main():
    """Executa a estratégia com os parâmetros padrão"""
    # Para ativar reinvestimento, passe reinvest=True
    capital_final, capital_min, hist, output_file, num_descartados, num_winners, num_losers, best_trade_value, worst_trade_value = run_strategy()

if __name__ == "__main__":
    #atualizar_cache_preco()
    main()
    