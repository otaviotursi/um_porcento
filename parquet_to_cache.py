import pandas as pd
import os
from datetime import datetime

def convert_dtpreg_to_datetime(dtpreg):
    """
    Converte DTPREG (formato: 20150102) para datetime às 11:00:00
    
    Args:
        dtpreg: int no formato YYYYMMDD
    
    Returns:
        datetime object às 11:00:00
    """
    dtpreg_str = str(dtpreg)
    year = int(dtpreg_str[:4])
    month = int(dtpreg_str[4:6])
    day = int(dtpreg_str[6:8])
    
    return datetime(year, month, day, 11, 0, 0)

def process_parquet_to_cache(parquet_file='COTA_HIST_UNIFICADO.parquet', output_dir='data_cache'):
    """
    Lê arquivo parquet e converte para arquivos CSV no formato do data_cache
    
    Args:
        parquet_file: caminho para o arquivo parquet
        output_dir: diretório onde os arquivos CSV serão salvos
    """
    # Criar diretório de saída se não existir
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
    
    # Ler arquivo parquet
    print(f"Lendo arquivo {parquet_file}...")
    df = pd.read_parquet(parquet_file)
    
    print(f"Total de registros: {len(df)}")
    print(f"Tickers únicos: {df['TICKER'].nunique()}")
    
    # Agrupar por ticker
    grouped = df.groupby('TICKER')
    
    total_tickers = len(grouped)
    processed = 0
    
    for ticker, ticker_data in grouped:
        processed += 1
        
        # Ordenar por data
        ticker_data = ticker_data.sort_values('DTPREG')
        
        # Converter para o formato esperado
        converted_data = []
        
        for _, row in ticker_data.iterrows():
            # Converter DTPREG para datetime
            dt = convert_dtpreg_to_datetime(row['DTPREG'])
            
            # Calcular volume (TOTNEG * FECHAMENTO)
            volume = row['TOTNEG'] * row['FECHAMENTO']
            
            converted_data.append({
                'Datetime': dt.strftime('%Y-%m-%d %H:%M:%S'),
                'Open': row['ABERTURA'],
                'High': row['MAXIMA'],
                'Low': row['MINIMA'],
                'Close': row['FECHAMENTO'],
                'Volume': volume,
                'Dividends': 0.0,
                'Stock Splits': 0.0
            })
        
        # Criar DataFrame
        result_df = pd.DataFrame(converted_data)
        
        # Pegar a primeira data para o nome do arquivo
        first_date = ticker_data.iloc[0]['DTPREG']
        first_date_str = convert_dtpreg_to_datetime(first_date).strftime('%Y-%m-%d')
        
        # Adicionar .SA ao ticker e criar nome do arquivo
        ticker_with_sa = f"{ticker}.SA"
        output_filename = f"price_{ticker_with_sa}.csv"
        output_path = os.path.join(output_dir, output_filename)
        
        # Salvar CSV
        result_df.to_csv(output_path, index=False)
        
        if processed % 100 == 0:
            print(f"Processados {processed}/{total_tickers} tickers...")
    
    print(f"\nProcessamento concluído!")
    print(f"Total de arquivos criados: {total_tickers}")
    print(f"Arquivos salvos em: {output_dir}")

def main():
    """
    Função principal
    """
    # Verificar se arquivo parquet existe
    parquet_file = 'data_cache/COTA_HIST_UNIFICADO.parquet'
    
    if not os.path.exists(parquet_file):
        print(f"ERRO: Arquivo {parquet_file} não encontrado!")
        print(f"Procure o arquivo no diretório atual: {os.getcwd()}")
        return
    
    # Processar
    process_parquet_to_cache(parquet_file)

if __name__ == '__main__':
    main()
