# Intraday Backtest System

Sistema de backtest para estratégias intraday na B3 (bolsa brasileira) com foco em minicontratos (mini índice e mini dólar) e ações líquidas.

## 📋 Visão Geral

O sistema implementa 3 regras de sinais intraday e permite backtesting delas:

### Regra 2.1 - Abertura do Dia (Open-Based)
- **Lógica**: Compara o Open da primeira vela do pregão com níveis de limite (+1%, +2%, -1%, -2%)
- **Sinais**:
  - Se preço sobe acima de **+2%** → VENDA
  - Se preço sobe acima de **+1%** → VENDA
  - Se preço cai abaixo de **-1%** → COMPRA
  - Se preço cai abaixo de **-2%** → COMPRA

### Regra 2.2 - Fechamento Anterior vs Abertura Hoje
- **Lógica**: Compara o Close do final do dia anterior com o Open de hoje
- **Sinais**: Mesma lógica que 2.1, mas usando como referência o Close do dia anterior

### Regra 2.3 - Hora de Pico do Dia Anterior
- **Lógica**: Identifica a vela com maior High do dia anterior e compara seu Open com o Open de hoje
- **Sinais**: Mesma lógica que 2.1, mas comparando com a vela de pico do dia anterior

## 🚀 Quick Start

### 1. Gerar Dados de Teste (Sintéticos)

```bash
python generate_test_data.py
```

Isso cria arquivos intraday em `data_cache/`:
- `price_WIN1!.60m.csv` (mini índice)
- `price_WDO1!.60m.csv` (mini dólar)

### 2. Rodar Backtest

```bash
python run_small_backtest.py \
  --tickers WIN1!,WDO1! \
  --start 2025-01-01 \
  --end 2026-01-31 \
  --interval 60m \
  --outdir results/backtests
```

**Parâmetros**:
- `--tickers`: Lista de tickers (comma-separated, default: `WIN1!,WDO1!`)
- `--start`: Data de início (YYYY-MM-DD)
- `--end`: Data de fim (YYYY-MM-DD)
- `--interval`: Intervalo de preços (1m, 5m, 15m, 60m, default: `60m`)
- `--outdir`: Pasta de saída (default: `results/backtests`)

### 3. Consultar Resultados

**Arquivo de resumo**:
```
results/backtests/backtest_summary_YYYY-MM-DD_YYYY-MM-DD.csv
```

Colunas:
- `n_trades`: Número total de operações simuladas
- `mean_pnl_percent`: Retorno médio por operação (em %)
- `sum_pnl_value`: Lucro/perda total em valores monetários

**Arquivo detalhado por ticker**:
```
results/backtests/backtest_{TICKER}_60m_YYYY-MM-DD_YYYY-MM-DD.csv
```

Colunas:
- `entry_datetime`: Data/hora da entrada
- `entry_price`: Preço de entrada
- `side`: BUY ou SELL
- `exit_datetime`: Data/hora da saída
- `exit_price`: Preço de saída
- `pnl_percent`: Retorno em %
- `pnl_value`: Retorno em valor monetário
- `reason_exit`: Motivo da saída (e.g., `STOP_-0.1`, `TARGET_0.1`, `EOD_CLOSE`)
- `ticker`: Ticker da ação/contrato

## 📊 Estrutura de Módulos

```
intraday_utils.py
├── resample_df()           # Resample para diferentes intervalos
├── first_open_of_day()     # Retorna première vela do pregão por dia
├── last_close_of_prev_day()# Retorna close do dia anterior
└── next_candle_open()      # Retorna próxima vela disponível

signals.py
├── signal_from_open()           # Implementa regra 2.1
├── signal_prev_close_vs_open()  # Implementa regra 2.2
└── signal_peak_hour_vs_open()   # Implementa regra 2.3

intraday_backtester.py
└── simulate_intraday_backtest() # Simulador de trades com stops/targets

data_fetcher.py (estendido)
└── fetch_intraday()        # Busca dados do cache ou yfinance
```

## 🔧 Customização

### Mudar Thresholds de Sinais

Edite `run_small_backtest.py` e ajuste na chamada de funções:

```python
s1 = signal_from_open(df, thresholds=[0.01, 0.02, 0.03])  # ±1%, ±2%, ±3%
```

### Ajustar Stops e Targets

Edite em `run_small_backtest.py`:

```python
trades = simulate_intraday_backtest(
    df, signals,
    stops=[0.05, 0.10, 0.25],      # -5%, -10%, -25%
    targets=[0.10, 0.20, 0.50, 1.0] # +10%, +20%, +50%, +100%
)
```

### Adicionar Novo Ticker

Gere dados manualmente ou use yfinance (com cache):

```python
# Exemplo para adicionar ABEV3
df = fetch_intraday('ABEV3.SA', '60m', '2025-01-01', '2026-01-31')
```

## 📈 Exemplo de Resultado

Após rodar com dados de teste (2025-01-01 a 2026-01-31):

```
n_trades: 3343
mean_pnl_percent: 0.695%
sum_pnl_value: R$ 591.450,96
```

Isso significa:
- 3343 operações simuladas
- Retorno médio de 0.695% por operação
- Lucro total de ~R$ 591 mil

## ⚙️ Requisitos

- `pandas`
- `numpy`
- `yfinance` (fallback para dados não em cache)

## 🐛 Troubleshooting

### Erro: "No data for {ticker}"

**Causa**: Ticker não encontrado no cache ou yfinance retornou erro.

**Solução**: 
1. Verifique se o arquivo `data_cache/price_{TICKER}.{INTERVAL}.csv` existe
2. Ou execute `generate_test_data.py` para criar dados sintéticos

### Erro: "TypeError: Cannot convert input"

**Causa**: DataTypes não estão sendo covertidos corretamente.

**Solução**: As correções já foram aplicadas. Se persistir, verifique se os CSVs têm a coluna `Datetime` no formato correto (YYYY-MM-DD HH:MM:SS).

## 🎯 Próximas Melhorias

- [ ] Suporte a múltiplos timeframes simultaneamente
- [ ] Análise de drawdown e Sharpe ratio
- [ ] Integração com broker para execução automática
- [ ] Otimização de parâmetros (grid search)
- [ ] Visualização de curvas de equity em gráficos

## 📝 Notas

- Execução de entrada sempre ocorre no `Open` da vela seguinte ao trigger (evita ambiguidades intrabar)
- Posições fecham automaticamente no `Close` do dia se nenhum stop/target foi acionado
- Dados sintéticos usam movement browniano com drift e volatilidade configurável
