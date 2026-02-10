import matplotlib.pyplot as plt
import pandas as pd
import mplcursors

def plot_equity_curve(historico):
    df = pd.DataFrame(historico)
    # Filtra trades que já têm preço de venda disponível (DataVenda <= hoje)
    hoje = pd.Timestamp.today().normalize()
    if "DataVenda" in df.columns:
        # Tenta converter DataVenda para datetime
        df["DataVenda_dt"] = pd.to_datetime(df["DataVenda"], errors="coerce", dayfirst=True)
        df_plot = df[df["DataVenda_dt"].notnull() & (df["DataVenda_dt"] <= hoje)].copy()
    else:
        df_plot = df.copy()

    # Cria figura com dois subplots
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8), height_ratios=[2, 1])

    # Plot superior: Evolução do capital
    line1, = ax1.plot(df_plot["DataCom"], df_plot["CapitalAcumulado(R$)"], marker="o", color="blue")
    ax1.set_title("Evolução do Capital - Estratégia de Dividendos")
    ax1.set_xlabel("Data")
    ax1.set_ylabel("Capital Acumulado(R$)")
    ax1.grid(True)

    # Tooltip interativo no ax1: mostra o nome da ação (Ticker)
    cursor1 = mplcursors.cursor(line1, hover=True)
    @cursor1.connect("add")
    def on_add1(sel):
        try:
            idx = int(round(sel.index))
            if 0 <= idx < len(df_plot):
                ticker = df_plot.iloc[idx]["Ticker"]
                datacom = df_plot.iloc[idx]["DataCom"]
                val_pct = df_plot.iloc[idx]["RetornoTotal(%)"]
                val_real = df_plot.iloc[idx]["RetornoR$"]
                sel.annotation.set_text(f"{ticker}\nData: {datacom}\nRetorno %: {val_pct:.2f}%\nRetorno R$: {val_real:.2f}")
            else:
                sel.annotation.set_text("")
        except Exception:
            sel.annotation.set_text("")

    # Plot inferior: Retornos por trade
    bar_width = 0.35
    x = range(len(df_plot))

    bars1 = ax2.bar(x, df_plot["RetornoTotal(%)"], bar_width, label="Retorno Preço", color="orange")
    bars2 = ax2.bar([i + bar_width for i in x], df_plot["RetornoDividendoTotal(%)"], bar_width, label="Retorno Dividendo", color="green")

    ax2.set_title("Composição dos Retornos por Trade")
    ax2.set_xlabel("Trades")
    ax2.set_ylabel("Retorno (%)")
    ax2.set_xticks([i + bar_width/2 for i in x])
    ax2.set_xticklabels(df_plot["Ticker"], rotation=45)
    ax2.legend()
    ax2.grid(True)

    # Tooltip interativo no ax2: mostra a DataCom ao passar o mouse nas barras
    cursor2 = mplcursors.cursor(bars1, hover=True)
    @cursor2.connect("add")
    def on_add2(sel):
        try:
            idx = int(round(sel.index))
            if 0 <= idx < len(df_plot):
                datacom = df_plot.iloc[idx]["DataCom"]
                val_pct = df_plot.iloc[idx]["RetornoTotal(%)"]
                val_real = df_plot.iloc[idx]["RetornoR$"]
                sel.annotation.set_text(f"DataCom: {datacom}\nRetorno %: {val_pct:.2f}%\nRetorno R$: {val_real:.2f}")
            else:
                sel.annotation.set_text("")
        except Exception:
            sel.annotation.set_text("")

    plt.tight_layout()
    plt.show()
