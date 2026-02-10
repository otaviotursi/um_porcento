import json
from pathlib import Path

import requests
import pandas as pd
from itertools import chain
from datetime import datetime, timedelta
import os
import json

import yfinance as yf

from date_extensions import ajustar_periodos
from collections import defaultdict
from predictions.predictor import enhance_dividend_events_with_predictions

# from data_fetcher_brapi import get_price_history_brapi, get_price_history_range_brapi
from datetime import datetime

def get_data(start, end, indice="ifix", salvar_negociar=True):
    
    # Converte datas para datetime para manipulação
    start_date = pd.to_datetime(start)
    end_date = pd.to_datetime(end)
    response_data = []


    # Busca eventos faltantes do endpoint
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
        "Referer": "https://statusinvest.com.br/fundos-imobiliarios/proventos/ifix",
        "X-Requested-With": "XMLHttpRequest",
    }
    if(salvar_negociar):
        # Para performance, busca o período inteiro de uma vez (API não permite granularidade diária)
        url = f"https://statusinvest.com.br/fii/getearnings?IndiceCode={indice}&Filter=&Start={start_date}&End={end_date}"
        r = requests.get(url, headers=headers)
        if r.status_code != 200:
            print(f"[ERRO] StatusInvest retornou {r.status_code}")
            print(r.text[:300])
            # return [cached_events]
        try:
            response = r.json()
            response_data = response["dateCom"]
        except Exception as e:
            print(f"[ERRO] Falha ao processar resposta: {e}")
            print(r.text[:300])
    else:
        
        cache_file = f'dividends/dividend_events.json'
        os.makedirs('dividends', exist_ok=True)
        # # Carrega eventos do cache
        if os.path.exists(cache_file):
            with open(cache_file, 'r', encoding='utf-8') as f:
                try:
                    response_data = json.load(f)
                except Exception:
                    response_data = []    
                                    
    # # Retorna todos eventos do período (do cache atualizado)
    eventos_periodo = [ev for ev in response_data if isinstance(ev, dict) and
                       start_date <= pd.to_datetime(ev.get("dateCom", ""), format="%d/%m/%Y", dayfirst=True) <= end_date]

    return eventos_periodo

def update_dividend_events(start, end, indice="ifix", salvar_negociar=True):
    """
    Atualiza e armazena eventos de dividendos (dateCom) das ações em dividends/dividend_events.json.
    - Busca eventos usando get_data(start, end, indice)
    - Considera apenas eventos em dateCom
    - Filtra eventos para o período entre start e end
    - Atualiza incrementalmente o arquivo JSON, adicionando ou ajustando eventos conforme regras
    """
    today_str = datetime.now().strftime("%Y-%m-%d")
    # Busca eventos da API
    responses = get_data(start, end, indice, salvar_negociar=salvar_negociar)
    eventos_api = []
    eventos_flat = []
    for item in responses:
        if isinstance(item, list):
            eventos_flat.extend(item)
        else:
            eventos_flat.append(item)

    for e in eventos_flat:
        try:
            data_com = pd.to_datetime(e.get("dateCom", ""), format="%d/%m/%Y", dayfirst=True)
            start_dt = pd.to_datetime(start)
            end_dt = pd.to_datetime(end)
            if start_dt <= data_com <= end_dt:
                eventos_api.append(e)
        except Exception as e:
            print(f"[ERRO] Falha ao processar evento: {e}")
            continue

    # Carrega arquivo existente
    json_path = Path("dividends/dividend_events.json")
    if json_path.exists():
        with open(json_path, "r", encoding="utf-8") as f:
            try:
                eventos_salvos = json.load(f)
                if not isinstance(eventos_salvos, list):
                    # Corrige caso o arquivo seja um dict (ex: resposta bruta da API)
                    eventos_salvos = []
            except Exception:
                eventos_salvos = []
    else:
        eventos_salvos = []

    # Indexa eventos salvos por (code, dateCom)
    def key(ev):
        if isinstance(ev, dict):
            return (ev.get("code"), ev.get("dateCom"))
        return (None, None)
    eventos_salvos_dict = {key(ev): ev for ev in eventos_salvos if isinstance(ev, dict)}

    # Atualiza/adiciona eventos
    for ev in eventos_api:
        k = key(ev)
        if k not in eventos_salvos_dict:
            # Novo evento
            ev_copy = dict(ev)
            ev_copy["dayincludednew"] = today_str
            eventos_salvos.append(ev_copy)
            eventos_salvos_dict[k] = ev_copy
        else:
            # Já existe, verificar dy
            ev_salvo = eventos_salvos_dict[k]
            dy_antigo = ev_salvo.get("dy")
            dy_novo = ev.get("dy")
            if dy_antigo != dy_novo:
                # Atualiza dy, salva old_dy e dia do ajuste
                ev_salvo["old_dy"] = dy_antigo
                ev_salvo["dy"] = dy_novo
                ev_salvo["daydyadjusted"] = today_str
                # Garante atualização na lista eventos_salvos
                for idx, item in enumerate(eventos_salvos):
                    if key(item) == k:
                        eventos_salvos[idx] = ev_salvo
                        break

    # Salva arquivo atualizado
    json_path.parent.mkdir(parents=True, exist_ok=True)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(eventos_salvos, f, ensure_ascii=False, indent=2)
    response_data = []
    with open(json_path, 'r', encoding='utf-8') as f:
        response_data = json.load(f)
    return response_data

def get_dividend_events(start, end, days_before, days_after, indice="ifix", min_dy=0.7, stock_filter=None, remove_income=True, consolidate=True, verbose=False, salvar_negociar=True, include_predictions=True):
    """
    Busca eventos de dividendos direto do StatusInvest.
    Filtra apenas DY >= min_dy (%).
    Suporta o novo formato da API que retorna listas aninhadas em 'dateCom', 'datePayment' e 'provisioned'.
    
    Args:
        start (str): Data inicial (YYYY-MM-DD)
        end (str): Data final (YYYY-MM-DD)
        indice (str): Índice para filtrar (default: ifix)
        min_dy (float): Dividend Yield mínimo em % (default: 0.7)
        stock_filter (list): Lista de códigos dos ativos para filtrar (opcional)
        include_predictions (bool): Se deve incluir previsões de dividendos (default: True)
    """
    # responses = get_data(start, end, indice, False)

    # Busca eventos usando get_data, que já atualiza o arquivo
    responses = update_dividend_events(start, end, indice, salvar_negociar=salvar_negociar)

    # Adiciona previsões se solicitado
    if include_predictions:
        try:
            responses = enhance_dividend_events_with_predictions(
                responses,
                dy_min=min_dy,
                confidence_min=75,  # Confiança mínima de 75%
                days_before=days_before,
                days_after=days_after,
                lookback_months=12
            )
            if verbose:
                predicted_count = len([r for r in responses if r.get('predicted', False)])
                print(f"[INFO] {predicted_count} previsões adicionadas aos eventos")
            responses = get_data(start, end, indice, False)
        except Exception as e:
            print(f"[WARN] Erro ao gerar previsões: {e}")
            # Continua com eventos originais se houver erro nas previsões
    # eventos = []
    # for response in responses:
    #     if isinstance(response, dict) and "dateCom" in response:
    #         eventos.extend(response["dateCom"])
    # Filtra por período
    start_dt = pd.to_datetime(start)
    end_dt = pd.to_datetime(end)
    eventos_filtrados = []
    for e in    responses:
        if not isinstance(e, dict):
            continue
        try:
            data_com = pd.to_datetime(e.get("dateCom", ""), format="%d/%m/%Y", dayfirst=True)
            if start_dt <= data_com <= end_dt:
                eventos_filtrados.append(e)
        except Exception as ex:
            continue
    if stock_filter:
        if isinstance(stock_filter, str):
            stock_filter = [stock_filter]
        stock_filter = [s.upper() for s in stock_filter]
        eventos_filtrados = [e for e in eventos_filtrados if e.get('code', '').upper() in stock_filter]
    eventos_filtrados = [e for e in eventos_filtrados if e.get("earningType", "").lower() == "rendimento"]
        
    # Consolidação (opcional)
    if consolidate:
        grupos = defaultdict(list)
        for e in eventos_filtrados:
            chave = (e.get("code"), e.get("dateCom"))
            grupos[chave].append(e)
        eventos_consolidados = []
        for (code, dateCom), eventos in grupos.items():
            soma_dy = 0.0
            soma_valor = 0.0
            ultima_data_pagamento = None
            ultima_data_aprovacao = None
            for e in eventos:
                try:
                    dy = float(str(e.get("dy", "0")).replace(",", "."))
                    valor = float(str(e.get("resultAbsoluteValue", "0")).replace(",", "."))
                except Exception:
                    dy = 0.0
                    valor = 0.0
                soma_dy += dy
                soma_valor += valor
                def parse_date_safe(d):
                    try:
                        return datetime.strptime(d, "%d/%m/%Y")
                    except Exception:
                        return None
                pagamento = parse_date_safe(e.get("paymentDividend"))
                aprovacao = parse_date_safe(e.get("dateApproval"))
                if pagamento and (not ultima_data_pagamento or pagamento > ultima_data_pagamento):
                    ultima_data_pagamento = pagamento
                if aprovacao and (not ultima_data_aprovacao or aprovacao > ultima_data_aprovacao):
                    ultima_data_aprovacao = aprovacao
            base = eventos[0].copy()
            base["dy"] = round(soma_dy, 2)
            base["resultAbsoluteValue"] = round(soma_valor, 8)
            if(len(eventos) > 1):
                base["earningType"] = "Consolidado"
            if ultima_data_pagamento:
                base["paymentDividend"] = ultima_data_pagamento.strftime("%d/%m/%Y")
            if ultima_data_aprovacao:
                base["dateApproval"] = ultima_data_aprovacao.strftime("%d/%m/%Y")
            eventos_consolidados.append(base)
        eventos_filtrados = eventos_consolidados
    # Adiciona coluna is_future
    for e in eventos_filtrados:
        if float(str(e.get('dy', '0')).replace(',', '.')) == 0.0:
            e['is_future'] = True
        else:
            e['is_future'] = False
    if len(eventos_filtrados) == 0:
        print("[WARN] Nenhum evento encontrado para o período")
        return pd.DataFrame()
    # Converte para DataFrame e ordena por dateCom
    df = pd.DataFrame(eventos_filtrados)
    df['dateCom'] = pd.to_datetime(df['dateCom'], format='%d/%m/%Y', dayfirst=True)
    colunas = {
        'code': 'Ativo',
        'value': 'Valor',
        'dy': 'DY',
        'resultAbsoluteValue': 'ValorDividendo',
        'dateCom': 'DataCom',
        'datePayment': 'DataPagamento',
        'dateApproval': 'DataAprovacao',
        'earningType': 'Tipo'
    }
    df = df.rename(columns=colunas)
    df = df.sort_values('DataCom', ascending=True)
    if verbose:
        print("\n[INFO] Eventos de dividendos encontrados:")
        for _, row in df.iterrows():
            print(f"{row['Ativo']}: {row['DataCom'].strftime('%d/%m/%Y')} - DY: {row['DY']}% - Tipo: {row['Tipo']}")
    df['DataCom'] = df['DataCom'].dt.strftime('%d/%m/%Y')
    return df


def get_price_history(ticker, start_day, start_next, end_day, end_next, is_future=False):
    """
    Busca histórico de preços do arquivo consolidado em data_cache.
    Lê do arquivo price_{ticker}.csv e retorna os dados das 11:00 para as datas especificadas.
    Se não houver dados para as datas, retorna a última cotação anterior disponível.
    """
    try:
        start_dt = pd.to_datetime(start_next)
        end_dt = pd.to_datetime(end_next)
        cache_file = f'data_cache/price_{ticker}.csv'

        if not os.path.exists(cache_file):
            print(f"[WARN] Arquivo não encontrado: {cache_file}")
            return pd.DataFrame()

        df = pd.read_csv(cache_file, parse_dates=['Datetime'])
        if df.empty:
            print(f"[WARN] Arquivo vazio: {cache_file}")
            return pd.DataFrame()

        df.set_index('Datetime', inplace=True)
        if df.index.tz is not None:
            df.index = df.index.tz_localize(None)

        # Função para pegar o registro das 11h ou o mais próximo, ou o último anterior
        def get_row_for_date(target_date):
            day_data = df[df.index.date == target_date]
            if not day_data.empty:
                eleven_data = day_data[day_data.index.hour == 11]
                if not eleven_data.empty:
                    return eleven_data.iloc[0]
                else:
                    # Horário mais próximo de 11h
                    hour_diff = abs(day_data.index.hour - 11)
                    return day_data.iloc[hour_diff.argmin()]
            else:
                # Último registro anterior à data
                prev = df[df.index.date < target_date]
                if not prev.empty:
                    return prev.iloc[-1]
                else:
                    return None

        result_list = []
        for target_date in [start_dt.date(), end_dt.date()]:
            row = get_row_for_date(target_date)
            if row is not None:
                result_list.append(row)

        if len(result_list) == 0:
            print(f"[WARN] Nenhum dado encontrado ou anterior disponível para {ticker}")
            return pd.DataFrame()

        result = pd.DataFrame(result_list)
        result['Date'] = result.index.strftime('%Y-%m-%d')
        return result[["Date", "Open", "Close", "Volume", "Low"]].reset_index(drop=True)

    except Exception as e:
        print(f"[ERRO] Falha ao acessar dados para {ticker}: {e}")
        import traceback
        traceback.print_exc()
        return pd.DataFrame()


def fetch_intraday(ticker: str, interval: str, start: str, end: str) -> pd.DataFrame:
    """
    Busca dados intraday para `ticker` no intervalo `interval` (ex: '1m','5m','15m','60m')
    tentando primeiro carregar cache `data_cache/price_{ticker}.{interval}.csv`.
    Se o arquivo não existir, usa `yfinance.download` como fallback.

    Retorna DataFrame com colunas: Datetime, Open, High, Low, Close, Volume
    Datas/horários em timezone-naive.
    """
    cache_file = f"data_cache/price_{ticker}.{interval}.csv"
    try:
        if os.path.exists(cache_file):
            df = pd.read_csv(cache_file, parse_dates=[0])
            # assume primeira coluna é Datetime
            df = df.rename(columns={df.columns[0]: 'Datetime'})
            df = df[['Datetime', 'Open', 'High', 'Low', 'Close', 'Volume']]
            df = df.sort_values('Datetime')
            df['Datetime'] = pd.to_datetime(df['Datetime'])
            return df.reset_index(drop=True)

        # Fallback: yfinance download (note: historic intraday limits apply)
        yf_interval = interval
        start_dt = pd.to_datetime(start)
        end_dt = pd.to_datetime(end)
        # yfinance expects strings; use period if range small, otherwise use start/end
        try:
            df = yf.download(tickers=ticker, start=start_dt.strftime('%Y-%m-%d'), end=(end_dt + pd.Timedelta(days=1)).strftime('%Y-%m-%d'), interval=yf_interval, progress=False)
            if df.empty:
                return pd.DataFrame()
            df = df.reset_index()
            if 'Datetime' not in df.columns:
                # some yfinance versions use 'Datetime' or 'index'
                df = df.rename(columns={df.columns[0]: 'Datetime'})
            df = df.rename(columns={df.columns[0]: 'Datetime'})
            df = df[['Datetime', 'Open', 'High', 'Low', 'Close', 'Volume']]
            df['Datetime'] = pd.to_datetime(df['Datetime']).dt.tz_localize(None)
            return df.reset_index(drop=True)
        except Exception as ex:
            print(f"[WARN] yfinance intraday fallback falhou para {ticker} {ex}")
            return pd.DataFrame()
    except Exception as e:
        print(f"[ERRO] fetch_intraday falhou para {ticker}: {e}")
        return pd.DataFrame()
