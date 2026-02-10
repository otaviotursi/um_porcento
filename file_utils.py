import pandas as pd
import os
from datetime import datetime
from utils import get_last_close_price_from_cache

def update_negociar_trades(trades_df, is_descartado=False):
    """
    Atualiza ou cria o arquivo 'negociar_trades.xlsx/csv' ou 'negociar_descartados_trades.xlsx/csv' com os trades.
    Para trades descartados, apenas adiciona novos eventos ao arquivo existente, sem regras de status ou histórico.
    """
    output_file_xlsx = "negociar/negociar_trades.xlsx"
    output_file_csv = "negociar/negociar_trades.csv"
    if is_descartado:
        output_file_xlsx = output_file_xlsx.replace("negociar_", "negociar_descartados_")
        output_file_csv = output_file_csv.replace("negociar_", "negociar_descartados_")
        os.makedirs('negociar', exist_ok=True)
        # Carrega existentes, se houver
        if os.path.exists(output_file_xlsx):
            df_existente = pd.read_excel(output_file_xlsx)
        elif os.path.exists(output_file_csv):
            df_existente = pd.read_csv(output_file_csv, sep=';', encoding='utf-8-sig')
        else:
            df_existente = pd.DataFrame()
        # Chave para identificar trade único
        def trade_key(row):
            return (str(row.get('Ticker','')), str(row.get('DataCompra','')), str(row.get('DataVenda','')))
        existentes_keys = set()
        if not df_existente.empty:
            existentes_keys = set(df_existente.apply(trade_key, axis=1))
        novos = []
        for _, row in trades_df.iterrows():
            k = trade_key(row)
            if k not in existentes_keys:
                novos.append(row.to_dict())
        if not df_existente.empty:
            df_final = pd.concat([df_existente, pd.DataFrame(novos)], ignore_index=True)
        else:
            df_final = pd.DataFrame(novos) if novos else trades_df.copy()
        df_final.to_excel(output_file_xlsx, index=False)
        df_final.to_csv(output_file_csv, index=False, sep=';', encoding='utf-8-sig')
        print(f"[INFO] Trades descartados atualizados em: {output_file_csv}")
        return output_file_csv

    hoje = datetime.now().date()
    #hoje = datetime(2025,11,3).date()  # Data fixa para testes consistentes

    output_file_xlsx = "negociar/negociar_trades.xlsx"
    output_file_csv = "negociar/negociar_trades.csv"
    os.makedirs('negociar', exist_ok=True)

    if os.path.exists(output_file_xlsx):
        df_existente = pd.read_excel(output_file_xlsx)
    elif os.path.exists(output_file_csv):
        df_existente = pd.read_csv(output_file_csv, sep=';', encoding='utf-8-sig')
    else:
        df_existente = pd.DataFrame()

    def trade_key(row):
        return (str(row.get('Ticker','')), str(row.get('DataCompra','')), str(row.get('DataVenda','')))

    existentes_keys = set()
    if not df_existente.empty:
        existentes_keys = set(df_existente.apply(trade_key, axis=1))

    novos = []
    for _, row in trades_df.iterrows():
        k = trade_key(row)
        if k not in existentes_keys:
            row_dict = row.to_dict()
            row_dict['status'] = 'novo'
            novos.append(row_dict)

    if not df_existente.empty:
        df_final = pd.concat([df_existente, pd.DataFrame(novos)], ignore_index=True)
    else:
        df_final = pd.DataFrame(novos) if novos else trades_df.copy()
        if 'status' not in df_final.columns:
            df_final['status'] = 'novo'

    def status_trade(row):
        try:
            data_compra = pd.to_datetime(row.get('DataCompra',''), dayfirst=False).date()
            # data_compra = data_compra - pd.Timedelta(days=2)  # Ajuste para o dia liquidar corretamente.
            data_com = pd.to_datetime(row.get('DataCom',''), dayfirst=False).date() if 'DataCom' in row else data_compra
            data_venda = pd.to_datetime(row.get('DataVenda',''), dayfirst=False).date()
            preco_compra = float(row.get('PrecoCompra', 0))
            ticker = str(row.get('Ticker', '')).replace('.SA','')
        except Exception:
            return row.get('status','')

        # Venda já passou
        if data_venda < hoje:
            # Se estava aguardando preço, verifica se atingiu
            if isinstance(row.get('status',''), str) and row.get('status','').startswith('aguardando o preco da ação atingir'):
                preco_ultimo = get_last_close_price_from_cache(ticker)
                if preco_ultimo is not None and preco_ultimo >= preco_compra:
                    return 'VENDER'
                else:
                    return row.get('status','')
            # Se já foi vendido
            if row.get('status','') == 'VENDER':
                return 'já realizado'
            return 'já realizado'
        
        # Hoje é o dia da venda
        if data_venda == hoje:
            preco_ultimo = get_last_close_price_from_cache(ticker)
            if preco_ultimo is not None:
                if preco_ultimo >= preco_compra:
                    return 'VENDER'
                else:
                    return f"aguardando o preco da ação atingir {preco_compra} para vender acao"
            else:
                return 'aguardando venda'
        # Compra futura
        if data_compra > hoje:
            return 'aguardando dia de compra'
        # Entre datacom e datacompra
        if data_com > hoje > data_compra:
            return 'aguardando datacom'
        if data_com == hoje:
            return 'datacom é hoje'
        # Entre datacom e datavenda
        if data_com <= hoje <= data_venda:
            return 'aguardando venda'
        # Hoje é o dia da compra
        if data_compra == hoje:
            return 'COMPRAR'
        return row.get('status','?')

            
    if not df_final.empty:
        df_final['status'] = df_final.apply(status_trade, axis=1)

    df_final.to_excel(output_file_xlsx, index=False)
    df_final.to_csv(output_file_csv, index=False, sep=';', encoding='utf-8-sig')
    print(f"[INFO] Trades atualizados em: {output_file_csv}")
    return output_file_csv


def save_trades_to_csv(df, min_dy, days_before, days_after, allow_overlap, capital, stop_loss, remove_income, consolidate, volume_minimo, hold_until_breakeven=False, include_dividend_in_breakeven=True, is_descartado=False):
    """
    Salva os trades em um arquivo CSV com nome baseado nos parâmetros.
    
    Args:
        df: DataFrame com os trades
        min_dy: DY mínimo usado na filtragem
        days_before: Dias antes da data ex para compra
        days_after: Dias depois da data ex para venda
        allow_overlap: Se foi permitida sobreposição de datas
    """
    acumulado = []

    if(not is_descartado):
        for _, trade in df.iterrows():
            retorno_total_reais = trade["Retorno(R$)"]
            capital += retorno_total_reais
            acumulado.append(capital)
            
        df["CapitalAcumulado(R$)"] = acumulado


    try:
        # Cria diretório se não existir
        os.makedirs('trades', exist_ok=True)
        
        # Gera nome do arquivo com os parâmetros
        overlap_str = "com_sobreposicao" if allow_overlap else "sem_sobreposicao"
        breakeven_str = ""
        if hold_until_breakeven:
            breakeven_str = "_holdbreakeven_comdiv" if include_dividend_in_breakeven else "_holdbreakeven_semdiv"
        
        
        output_file = f"trades/trades_dy{min_dy}_diasAntes{days_before}_diasDepois{days_after}_overlap_str{overlap_str}_stop_loss{stop_loss}_remove_income{remove_income}_consolidate{consolidate}_volume_minimo{volume_minimo}{breakeven_str}.xlsx"
        if(is_descartado):
            output_file = output_file.replace("trades_", "trades_descartados_")
        df.to_excel(output_file, index=False)
        output_file = output_file.replace(".xlsx", ".csv")
        df.to_csv(output_file, index=False, sep=';', encoding='utf-8-sig')
        
        print(f"[INFO] Dados salvos em: {output_file}")
        return output_file
    except Exception as e:
        print(f"[ERRO] Falha ao salvar arquivo CSV: {e}")
        return None