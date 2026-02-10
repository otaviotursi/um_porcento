import os
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta
def remove_timezone_from_cache(data_cache_dir="data_cache"):
    """Remove timezone de todas as datas dos arquivos CSV em data_cache."""
    for fname in os.listdir(data_cache_dir):
        if fname.startswith("price_") and fname.endswith(".csv"):
            path = os.path.join(data_cache_dir, fname)
            try:
                df = pd.read_csv(path, parse_dates=["Datetime"])
                if "Datetime" in df.columns:
                    # Remove qualquer timezone, tornando tz-naive e converte para string sem offset
                    df["Datetime"] = pd.to_datetime(df["Datetime"], errors="coerce").dt.tz_localize(None)
                    df["Datetime"] = df["Datetime"].dt.strftime("%Y-%m-%d %H:%M:%S")
                    df.to_csv(path, index=False)
                    print(f"[CACHE] Timezone removido de {fname}")
            except Exception as e:
                print(f"[CACHE][WARN] Falha ao remover timezone de {fname}: {e}")

def get_tickers_descomissionados(filepath="tickers_descomissionados.txt"):
    """Lê a lista de tickers descomissionados de um arquivo de texto (um por linha)."""
    if not os.path.exists(filepath):
        return set()
    with open(filepath, "r", encoding="utf-8") as f:
        return set(line.strip().upper() for line in f if line.strip())

def get_last_close_price_from_cache(ticker, data_cache_dir="data_cache"):
    """Retorna o último preço de fechamento disponível no cache local para o ticker."""
    fname = f"price_{ticker}.SA.csv"
    path = os.path.join(data_cache_dir, fname)
    if not os.path.exists(path):
        return None
    try:
        df = pd.read_csv(path, parse_dates=["Datetime"])
        if df.empty:
            return None
        return float(df.iloc[-1]["Close"])
    except Exception:
        return None

def update_data_cache(data_cache_dir="data_cache", ignore_tickers=None):
    """Atualiza todos os arquivos de preço no cache local até a data de hoje, ignorando tickers descomissionados."""
    if ignore_tickers is None:
        ignore_tickers = set()
    today = pd.Timestamp.now(tz=None).normalize()-timedelta(days=1)
    for fname in os.listdir(data_cache_dir):
        if fname.startswith("price_") and fname.endswith(".csv"):
            ticker = fname.replace("price_", "").replace(".SA.csv", "").upper()
            if ticker in ignore_tickers:
                continue
            path = os.path.join(data_cache_dir, fname)
            try:
                df = pd.read_csv(path, parse_dates=["Datetime"])
                if df.empty:
                    continue
                    # Remove timezone das datas (torna tz-naive)
                    df["Datetime"] = pd.to_datetime(df["Datetime"], errors="coerce").dt.tz_localize(None)
                last_date = df["Datetime"].max()
                if last_date >= today:
                    continue
                yf_ticker = yf.Ticker(f"{ticker}.SA")
                # Busca dados de hora em hora
                new_data = yf_ticker.history(start=last_date + timedelta(hours=1), end=today + timedelta(days=1), interval="60m")
                if not new_data.empty:
                    new_data = new_data.reset_index()
                    new_data = new_data.rename(columns={"Datetime": "Datetime", "Date": "Datetime"})
                        # Remove timezone das datas (torna tz-naive)
                    new_data["Datetime"] = pd.to_datetime(new_data["Datetime"], errors="coerce").dt.tz_localize(None)
                    # Padroniza colunas para evitar problemas de concatenação
                    for col in ["Open", "High", "Low", "Close", "Volume"]:
                        if col not in new_data.columns:
                            new_data[col] = None
                        else:
                            # Arredonda para 2 casas decimais se for numérico
                            new_data[col] = pd.to_numeric(new_data[col], errors="coerce").round(2)
                    df = pd.concat([df, new_data], ignore_index=True)
                    df = df.drop_duplicates(subset=["Datetime"])
                    df = df.sort_values("Datetime")
                    df.to_csv(path, index=False)
                    print(f"[CACHE] Atualizado {ticker}: {last_date} -> {today}")
            except Exception as e:
                print(f"[CACHE][WARN] Falha ao atualizar {ticker}: {e}")
