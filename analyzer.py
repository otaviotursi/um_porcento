
# analyzer.py
import os
import pandas as pd
from datetime import datetime, timedelta
from data_fetcher import get_price_history
from date_extensions import ajustar_periodos,parse_date


def _verifica_stop_loss(precos, preco_compra, stop_loss, end_next, verbose, ticker):
    preco_stop = preco_compra * (1-stop_loss)
    for i in range(len(precos) - 1):
        preco_min_dia = precos.iloc[i]["Low"]
        if preco_min_dia <= preco_stop:
            dia_stop = i
            if dia_stop + 1 < len(precos):
                preco_venda = precos.iloc[dia_stop + 1]["Open"]
                data_venda_real = precos.iloc[dia_stop + 1]["Date"] if "Date" in precos.columns else end_next
            else:
                preco_venda = preco_stop
                data_venda_real = end_next
            if verbose:
                print(f"[INFO] {ticker} atingiu stop loss no dia {precos.iloc[i]['Date'] if 'Date' in precos.columns else 'N/A'}")
                print(f"Preço compra: R$ {preco_compra:.2f} | Stop loss: R$ {preco_stop:.2f} | Mínima: R$ {preco_min_dia:.2f}")
                print(f"Venda executada no dia seguinte por R$ {preco_venda:.2f}")
            return True, preco_venda, data_venda_real
    return False, None, None

def _calcula_retorno(preco_compra, preco_venda, valor_investido_trade, evento):
    retorno_preco_porcentagem = ((preco_venda - preco_compra) / preco_compra) * 100
    retorno_dividendo_porcentagem = parse_dy(evento["DY"])
    retorno_preco = (preco_venda - preco_compra)
    retorno_preco_reais_total = valor_investido_trade * (parse_dy(retorno_preco_porcentagem) / 100)
    retorno_dividendo_reais = parse_dy(evento["ValorDividendo"])
    retorno_dividendo_reais_total = (valor_investido_trade / parse_dy(preco_compra)) * parse_dy(evento["ValorDividendo"])
    retorno_total_reais = retorno_preco_reais_total + retorno_dividendo_reais_total
    retorno_total_porcentagem = (retorno_total_reais / valor_investido_trade) * 100 if valor_investido_trade != 0 else 0.0
    valor_total = valor_investido_trade + retorno_total_reais
    return {
        "retorno_preco_porcentagem": retorno_preco_porcentagem,
        "retorno_dividendo_porcentagem": retorno_dividendo_porcentagem,
        "retorno_total_porcentagem": retorno_total_porcentagem,
        "retorno_preco": retorno_preco,
        "retorno_preco_reais_total": retorno_preco_reais_total,
        "retorno_dividendo_reais": retorno_dividendo_reais,
        "retorno_dividendo_reais_total": retorno_dividendo_reais_total,
        "retorno_total_reais": retorno_total_reais,
        "valor_total": valor_total
    }

def _busca_breakeven(preco_compra, valor_investido_trade, evento, end_next, ticker, include_dividend_in_breakeven):
    dividendo_por_acao = parse_dy(evento["ValorDividendo"])
    preco_breakeven = preco_compra - dividendo_por_acao if include_dividend_in_breakeven else preco_compra
    data_busca_inicio = parse_date(end_next) if isinstance(end_next, str) else end_next
    data_busca_fim = data_busca_inicio + timedelta(days=120)
    cache_file = f'data_cache/price_{ticker}.csv'
    if os.path.exists(cache_file):
        df_cache = pd.read_csv(cache_file, parse_dates=['Datetime'])
        df_cache.set_index('Datetime', inplace=True)
        if df_cache.index.tz is not None:
            df_cache.index = df_cache.index.tz_localize(None)
        mask = (df_cache.index.date >= data_busca_inicio.date()) & (df_cache.index.date <= data_busca_fim.date())
        precos_futuros = df_cache[mask].copy()
        if not precos_futuros.empty:
            precos_futuros['Date'] = precos_futuros.index
    else:
        precos_futuros = pd.DataFrame()
    if not precos_futuros.empty:
        for i, row in precos_futuros.iterrows():
            preco_dia = row["Close"]
            if preco_dia >= preco_breakeven:
                return {
                    "preco_venda": preco_dia,
                    "data_venda_final": row["Date"] if "Date" in precos_futuros.columns else data_busca_fim,
                    "dias_adicional": (row["Date"] - data_busca_inicio).days if "Date" in precos_futuros.columns else 120,
                    "encontrou": True
                }
        # Se não encontrou break-even em 120 dias, usa o último dia disponível
        ultimo_row = precos_futuros.iloc[-1]
        return {
            "preco_venda": ultimo_row["Close"],
            "data_venda_final": ultimo_row["Date"] if "Date" in precos_futuros.columns else data_busca_fim,
            "dias_adicional": (ultimo_row["Date"] - data_busca_inicio).days if "Date" in precos_futuros.columns else 120,
            "encontrou": False
        }
    return None
def rank_best_trades(eventos_df, days_before, days_after, valor_investido, stop_loss, volume_minimo, reinvest=False, hold_until_breakeven=False, include_dividend_in_breakeven=True, remove_outliers=None, verbose=False, min_dy=None, max_loss_months=None):
    """
    Recebe um DataFrame com os eventos e retorna um DataFrame com os melhores trades,
    calculando o retorno total (preço + dividendo).
    
    Args:
        eventos_df: DataFrame com eventos de dividendos
        days_before: Número de dias úteis antes da data ex para compra
        days_after: Número de dias úteis depois da data ex para venda
        valor_investido: Valor inicial para investimento
        max_loss_months: Número de meses para verificar perda histórica (None = desativado)
    """
    if eventos_df.empty:
        print("[WARN] Nenhum evento para processar.")
        return pd.DataFrame(columns=["Ticker", "DataCom", "DY", "PrecoCompra", "PrecoVenda", "RetornoValorizacaoTotal(%)", "RetornoDividendoTotal(%)", "Retorno(%)"]), None

    df = eventos_df.copy()

    if df.empty:
        print("[WARN] Nenhum evento encontrado com DY >= maior que o setado.")
        return pd.DataFrame(columns=["Ticker", "DataCom", "DY", "PrecoCompra", "PrecoVenda", "RetornoValorizacaoTotal(%)", "RetornoDividendoTotal(%)", "Retorno(%)"]), None
    
    # Calcula retornos baseados nos preços reais
    resultados = []
    resultados_descartados = []
    capital_atual = valor_investido
    tickets_abertos = {}
    for idx, (_, evento) in enumerate(df.iterrows()):
        ticker_base = evento["Ativo"]
        motivo_descarte = None
        # Não abrir nova posição se já houver uma aberta para esse ticker
        if ticker_base in tickets_abertos:
            data_com_nova = parse_date(evento["DataCom"])
            if data_com_nova <= tickets_abertos[ticker_base]:
                motivo_descarte = f"breakeven esta acionado para o ticker {ticker_base}"
                # Salva motivo e dados
                resultados_descartados.append({
                    **evento,
                    "Motivo": motivo_descarte
                })
                continue
        data_com = parse_date(evento["DataCom"])
        ticker = ticker_base + ".SA"
        try:
            valor_investido_trade = capital_atual if reinvest else valor_investido
            start_day, start_next, end_day, end_next = ajustar_periodos(data_com, data_com, days_before, days_after)
            # if(ticker == "CPFE3.SA"):
            #     print("debug")
            # if(evento.get("companyName", "") == "evento teste"):
            #     print("debug")
            precos = get_price_history(ticker, start_day, start_next, end_day, end_next, evento.get("is_future", False))
            if precos.empty or len(precos) < 2:
                motivo_descarte = "precos insuficientes"
                resultados_descartados.append({
                    **evento,
                    "Motivo": motivo_descarte
                })
                continue
            # Volume mínimo
            if len(precos) >= 3:
                volume_referencia = precos.iloc[-2]["Volume"]
                preco_referencia = precos.iloc[-2]["Close"]
            else:
                volume_referencia = precos.iloc[0]["Volume"]
                preco_referencia = precos.iloc[0]["Open"]
            volume_financeiro = volume_referencia * preco_referencia
            if volume_minimo != 0 and volume_financeiro < volume_minimo:
                motivo_descarte = f"volume_financeiro {volume_financeiro:,.2f} menor que volume_minimo {volume_minimo:,.2f}"
                if verbose:
                    print(f"[INFO] {ticker} descartado: {motivo_descarte}")
                resultados_descartados.append({
                    **evento,
                    "motivo_volume_financeiro": motivo_descarte
                })
                continue
            
            # Verifica perda histórica nos últimos X meses
            if max_loss_months is not None:
                data_inicio_historico = data_com - timedelta(days=max_loss_months * 30)
                cache_file = f'data_cache/price_{ticker}.csv'
                if os.path.exists(cache_file):
                    df_historico = pd.read_csv(cache_file, parse_dates=['Datetime'])
                    df_historico.set_index('Datetime', inplace=True)
                    if df_historico.index.tz is not None:
                        df_historico.index = df_historico.index.tz_localize(None)
                    
                    mask_historico = (df_historico.index.date >= data_inicio_historico.date()) & (df_historico.index.date <= data_com.date())
                    historico_periodo = df_historico[mask_historico]
                    
                    if not historico_periodo.empty and len(historico_periodo) >= 2:
                        preco_inicial_periodo = historico_periodo.iloc[0]["Close"]
                        preco_final_periodo = historico_periodo.iloc[-1]["Close"]
                        perda_percentual = ((preco_final_periodo - preco_inicial_periodo) / preco_inicial_periodo) * 100
                        
                        if perda_percentual < -50:
                            motivo_descarte = f"perda historica de {perda_percentual:.2f}% nos ultimos {max_loss_months} meses (limite: -50%)"
                            if verbose:
                                print(f"[INFO] {ticker} descartado: {motivo_descarte}")
                            resultados_descartados.append({
                                **evento,
                                "motivo_perda_historica": motivo_descarte
                            })
                            continue
            
            # Preço de compra e venda padrão
            preco_compra = precos.iloc[0]["Open"]
            preco_venda = precos.iloc[-1]["Open"]
            dy = parse_dy(evento.get("DY", 0))
            if not precos.empty and (dy == 0 or dy is None) and evento.get("is_future", False):
                preco_ultimo = precos.iloc[-1]["Close"]
                valor_dividendo = parse_dy(evento.get("ValorDividendo", 0))
                dy_estimado = (valor_dividendo / preco_ultimo) * 100 if preco_ultimo > 0 else 0
                evento["DY"] = dy_estimado
                preco_venda = preco_compra
            # Stop loss
            stop_loss_ativado, preco_venda_stop, data_venda_real = _verifica_stop_loss(precos, preco_compra, stop_loss, end_next, verbose, ticker)
            if stop_loss_ativado:
                motivo_descarte = f"stop_loss {stop_loss} atingido"
                preco_venda = preco_venda_stop
            # Cálculo de retorno padrão
            ret = _calcula_retorno(preco_compra, preco_venda, valor_investido_trade, evento)
            stop = "Desativado" if stop_loss_ativado == 0 else "Ativado"
            passou_do_prazo = False
            data_venda_final = data_venda_real if stop_loss_ativado else end_next
            # Breakeven
            if not stop_loss_ativado and hold_until_breakeven and ret["retorno_total_porcentagem"] < 0:
                breakeven_result = _busca_breakeven(preco_compra, valor_investido_trade, evento, end_next, ticker, include_dividend_in_breakeven)
                if breakeven_result:
                    preco_venda = breakeven_result["preco_venda"]
                    data_venda_final = breakeven_result["data_venda_final"]
                    dias_adicional = breakeven_result["dias_adicional"]
                    passou_do_prazo = f"True-{dias_adicional}"
                    ret = _calcula_retorno(preco_compra, preco_venda, valor_investido_trade, evento)
            # Outlier
            if remove_outliers is not None and abs(ret["retorno_total_porcentagem"]) > remove_outliers:
                motivo_descarte = f"outlier retorno_total_porcentagem {ret['retorno_total_porcentagem']:.2f} > {remove_outliers}"
                resultados_descartados.append({
                    **evento,
                    "motivo_outlier": motivo_descarte
                })
                continue
            if min_dy is not None and abs(ret["retorno_dividendo_porcentagem"]) < min_dy:
                motivo_descarte = f"dy {ret['retorno_dividendo_porcentagem']:.2f} evento menor que min_dy {min_dy}"
                resultados_descartados.append({
                    **evento,
                    "motivo_dy": motivo_descarte
                })
                continue
            if stop_loss_ativado:
                resultados_descartados.append({
                    **evento,
                    "motivo_stop_loss": motivo_descarte
                })
                continue
            resultados.append({
                "Ticker": evento["Ativo"],
                "DataCom": evento["DataCom"],
                "DataCompra": start_next,
                "DataVenda": data_venda_final,
                "DY": parse_dy(evento["DY"]),
                "ValorDividendo": parse_dy(evento["ValorDividendo"]),
                "PrecoCompra": round(parse_dy(preco_compra), 2),
                "PrecoVenda": round(parse_dy(preco_venda), 2),
                "RetornoValorizacaoTotal(%)": round(parse_dy(ret["retorno_preco_porcentagem"]), 2),
                "RetornoValorizacaoTotal(R$)": round(ret["retorno_preco_reais_total"], 2),
                "RetornoValorizacaoPorAcao(R$)": round(ret["retorno_preco"], 2),
                "RetornoDividendoTotal(%)": round(parse_dy(ret["retorno_dividendo_porcentagem"]), 2),
                "RetornoDividendoTotal(R$)": round(ret["retorno_dividendo_reais_total"], 2),
                "RetornoDividendoPorAcao(R$)": round(ret["retorno_dividendo_reais"], 2),
                "Retorno(%)": round(parse_dy(ret["retorno_total_porcentagem"]), 2),
                "Retorno(R$)": round(ret["retorno_total_reais"], 2),
                "ValorInvestido(R$)": round(valor_investido_trade, 2),
                "ValorTotal(R$)": round(ret["valor_total"], 2),
                "Tipo": evento.get("Tipo", ""),
                "stop_loss_ativado": stop,
                "passou_do_prazo": passou_do_prazo
            })
            tickets_abertos[ticker_base] = parse_date(resultados[-1]["DataVenda"]) if len(resultados) > 0 else None
        except Exception as e:
            print(f"[WARN] Erro ao processar {evento['Ativo']}: {e}")
            resultados_descartados.append({
                **evento,
                "Motivo": f"erro: {e}"
            })
        if reinvest and len(resultados) > 0:
            capital_atual = resultados[-1]["ValorTotal(R$)"]

    df_resultado = pd.DataFrame(resultados)
    df_resultados_descartados = pd.DataFrame(resultados_descartados)

    if df_resultado.empty:
        print("[WARN] Nenhum trade válido encontrado.")
        return (
            pd.DataFrame(columns=["Ticker", "Data", "DY", "PrecoCompra", "PrecoVenda", "RetornoValorizacaoTotal(%)", "RetornoDividendoTotal(%)", "Retorno(%)"]),
            df_resultados_descartados
        )

    # Converte todas as colunas numéricas para float
    colunas_numericas = ["DY", "PrecoCompra", "PrecoVenda", "RetornoValorizacaoTotal(%)", "RetornoDividendoTotal(%)", "Retorno(%)"]
    for coluna in colunas_numericas:
        if coluna in df_resultado.columns:
            df_resultado[coluna] = pd.to_numeric(df_resultado[coluna], errors='coerce')

    # Remove linhas com valores nulos
    df_resultado = df_resultado.dropna()
    return df_resultado, df_resultados_descartados
    # Ordena pelo retorno total decrescente
    # return df_resultado.sort_values(by="Retorno(%)", ascending=False).reset_index(drop=True)

# Filtra por DY mínimo
def parse_dy(dy_str):
    try:
        if isinstance(dy_str, (int, float)):
            return float(dy_str)
        return float(str(dy_str).replace(',', '.'))
    except (ValueError, TypeError):
        return 0.0
