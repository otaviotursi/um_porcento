import json
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from pathlib import Path
from collections import defaultdict, Counter
import warnings
from date_extensions import ajustar_para_dia_util
warnings.filterwarnings('ignore')

def predict_dividend_dates(dividend_events, 
                         dy_min=0, 
                         volume_min=0, 
                         confidence_min=80, 
                         days_before=5, 
                         days_after=2, 
                         lookback_months=12):
    """
    Prediz próximas datas de dividendos baseado no histórico.
    
    Args:
        dividend_events (list): Lista de eventos de dividendos do dividend_events.json
        dy_min (float): DY mínimo (%)
        volume_min (float): Volume mínimo (R$)
        confidence_min (float): Confiança mínima (%)
        days_before (int): Dias antes da data COM para sugerir compra
        days_after (int): Dias após data COM para sugerir venda
        lookback_months (int): Meses de histórico para análise
    
    Returns:
        list: Lista de eventos previstos no mesmo formato do dividend_events
    """
    
    if not dividend_events:
        return []
    
    # Data de corte para análise histórica
    cutoff_date = datetime.now().date() - timedelta(days=lookback_months * 30)
    today = datetime.now().date()
    
    # Agrupa eventos por ticker
    events_by_ticker = defaultdict(list)
    
    for event in dividend_events:
        if not isinstance(event, dict):
            continue
            
        ticker = event.get('code', '').strip()
        if not ticker:
            continue
        if(event.get('type') is not None and event.get('type') == 'previsao'):
            continue
        try:
            dateCom = pd.to_datetime(event.get('dateCom', ''), format='%d/%m/%Y', dayfirst=True)
            dy = float(str(event.get('dy', '0')).replace(',', '.'))

            # Filtra por período de análise
            if dateCom.date() >= cutoff_date:
                events_by_ticker[ticker].append({
                    'dateCom': dateCom,
                    'dy': dy,
                    'value': float(str(event.get('resultAbsoluteValue', '0')).replace(',', '.')),
                    'earning_type': event.get('earningType', ''),
                    'original_event': event
                })
                
        except (ValueError, TypeError) as e:
            continue
    
    predicted_events = []
    
    max_months_ahead = 3
    max_date = today + timedelta(days=30 * max_months_ahead)
    for ticker, events in events_by_ticker.items():
        if len(events) < 2:  # Precisa de pelo menos 2 eventos para análise
            continue
        # Ordena eventos por data
        events = sorted(events, key=lambda x: x['dateCom'])
        # Calcula estatísticas
        stats = _calculate_ticker_stats(ticker, events)
        # Verifica se atende aos critérios mínimos
        if stats['confidence'] < confidence_min:
            continue
        # if stats['avg_dy'] < dy_min:
        #     continue
        # Prediz próximas datas
        predictions = _predict_next_dates(ticker, events, stats, days_before, days_after)
        for pred in predictions:
            # Filtra apenas eventos futuros e até 3 meses à frente
            date_com_dt = pd.to_datetime(pred['buy_window_start'], format='%d/%m/%Y', dayfirst=True)
            if today <= date_com_dt.date() <= max_date:
                predicted_events.append(pred)
    
    # Ordena por data COM prevista
    predicted_events.sort(key=lambda x: x['buy_window_start'])
    
    return predicted_events

def _calculate_ticker_stats(ticker, events):
    """
    Calcula estatísticas para um ticker específico.
    """
    dates = [e['dateCom'] for e in events]
    dys = [e['dy'] for e in events]
    values = [e['value'] for e in events]
    
    # Calcula intervalos entre pagamentos
    intervals = []
    for i in range(1, len(dates)):
        interval = (dates[i] - dates[i-1]).days
        intervals.append(interval)
    
    # Determina frequência mais comum
    frequency = _determine_frequency(intervals)
    
    # Calcula confiança baseada na regularidade
    confidence = _calculate_confidence(intervals, frequency)
    
    # Estatísticas básicas
    avg_dy = np.mean(dys) if dys else 0
    avg_value = np.mean(values) if values else 0
    std_interval = np.std(intervals) if len(intervals) > 1 else 0
    
    return {
        'frequency_days': frequency,
        'confidence': confidence,
        'avg_dy': avg_dy,
        'avg_value': avg_value,
        'std_interval': std_interval,
        'num_events': len(events),
        'last_date': max(dates) if dates else None
    }

def _determine_frequency(intervals):
    """
    Determina a frequência mais provável baseada nos intervalos.
    """
    if not intervals:
        return 90  # Default trimestral
    
    avg_interval = np.mean(intervals)
    
    # Mapeia para frequências conhecidas
    if avg_interval <= 35:
        return 30  # Mensal
    elif avg_interval <= 65:
        return 60  # Bimestral  
    elif avg_interval <= 105:
        return 90  # Trimestral
    elif avg_interval <= 195:
        return 180  # Semestral
    else:
        return 365  # Anual

def _calculate_confidence(intervals, expected_frequency):
    """
    Calcula confiança baseada na regularidade dos intervalos.
    """
    if not intervals:
        return 0
    
    # Calcula desvio dos intervalos em relação à frequência esperada
    deviations = [abs(interval - expected_frequency) for interval in intervals]
    avg_deviation = np.mean(deviations)
    
    # Confiança inversamente proporcional ao desvio
    # Máxima confiança (100%) quando desvio é 0
    # Confiança diminui conforme desvio aumenta
    max_acceptable_deviation = expected_frequency * 0.3  # 30% de tolerância
    
    if avg_deviation <= max_acceptable_deviation:
        confidence = 100 - (avg_deviation / max_acceptable_deviation) * 50
    else:
        confidence = 50 - min(50, (avg_deviation - max_acceptable_deviation) / expected_frequency * 100)
    
    return max(0, confidence)

def _predict_next_dates(ticker, events, stats, days_before, days_after):
    """
    Prediz as próximas datas para um ticker.
    """
    predictions = []
    
    if not stats['last_date']:
        return predictions
    
    # Prediz próximas 3 datas baseadas na frequência
    for i in range(1, 4):
        next_date = stats['last_date'] + timedelta(days=stats['frequency_days'] * i)
        # Ajusta para o dia útil anterior
        next_date_util = ajustar_para_dia_util(next_date, mover_para_frente=False)
        # Data de compra sugerida
        buy_date = next_date_util - timedelta(days=days_before)
        sell_date = next_date_util + timedelta(days=days_after)
        # Cria evento previsto
        predicted_event = {
            'code': ticker,
            'companyName': f"Previsão - {ticker}",
            'companyNameClean': ticker.lower(),
            'companyId': 0,
            'resultAbsoluteValue': f"{stats['avg_value']:.8f}".replace('.', ','),
            'dateCom': next_date_util.strftime('%d/%m/%Y'),
            'paymentDividend': (next_date_util + timedelta(days=7)).strftime('%d/%m/%Y'),  # Estimativa
            'earningType': 'rendimento',
            'dy': "0",
            'dyexpected': stats['avg_dy'],
            'eventogeradoem': datetime.now().strftime('%d/%m/%Y'),
            'confidence': round(stats['confidence'], 1),
            'frequency_days': stats['frequency_days'],
            'buy_window_start': buy_date.strftime('%d/%m/%Y'),
            'sell_window_end': sell_date.strftime('%d/%m/%Y'),
            'predicted': True,
            'is_future': True,
            'recentEvents': 0,
            'recentReports': 0,
            'uRLClear': f"/fundos-imobiliarios/{ticker.lower()}",
            'rankDateCom': int(next_date_util.strftime('%Y%m%d')),
            'rankPaymentDividend': int((next_date_util + timedelta(days=7)).strftime('%Y%m%d')),
            'dayincludednew': datetime.now().strftime('%Y-%m-%d'),
            'type': "previsao"
        }
        predictions.append(predicted_event)
    
    return predictions

def enhance_dividend_events_with_predictions(original_events,
                                           dy_min=1.15, 
                                           volume_min=80000, 
                                           confidence_min=80, 
                                           days_before=5, 
                                           days_after=2, 
                                           lookback_months=12):
    """
    Função principal que adiciona previsões aos eventos existentes.
    
    Args:
        original_events (list): Lista original de eventos de dividendos
        
    Returns:
        list: Lista combinada de eventos originais + previsões
    """
    
    # Gera previsões
    predicted_events = predict_dividend_dates(
        original_events,
        dy_min=dy_min,
        volume_min=volume_min, 
        confidence_min=confidence_min,
        days_before=days_before,
        days_after=days_after,
        lookback_months=lookback_months
    )
    
    # Combina eventos originais com previsões
    all_events = []
    
    # Adiciona eventos originais
    for event in original_events:
        if isinstance(event, dict):
            event_copy = event.copy()
            event_copy['predicted'] = False
            all_events.append(event_copy)
    
    # Adiciona previsões
    all_events.extend(predicted_events)
    
    # Salva relatório de previsões
    _save_prediction_report(predicted_events)
    
    return all_events

def _save_prediction_report(predictions):
    # Também incrementa dividends/dividend_events.json com previsões novas
    dividend_events_file = Path("dividends/dividend_events.json")
    dividend_events = []
    dividend_keys = set()
    if dividend_events_file.exists():
        try:
            with open(dividend_events_file, 'r', encoding='utf-8') as f:
                dividend_events = json.load(f)
                for ev in dividend_events:
                    code = ev.get('code')
                    datecom = ev.get('dateCom')
                    if code and datecom:
                        dividend_keys.add((code, datecom))
        except Exception as e:
            print(f"[WARN] Falha ao ler dividend_events.json: {e}")
            dividend_events = []
            dividend_keys = set()

    # Adiciona previsões novas ao dividend_events.json
    added_to_dividends = 0
    for pred in predictions:
        code = pred.get('code')
        datecom = pred.get('dateCom')
        if (code, datecom) not in dividend_keys:
            dividend_events.append(pred)
            dividend_keys.add((code, datecom))
            added_to_dividends += 1

    if added_to_dividends > 0:
        with open(dividend_events_file, 'w', encoding='utf-8') as f:
            json.dump(dividend_events, f, ensure_ascii=False, indent=2)
        print(f"[INFO] {added_to_dividends} previsões adicionadas em dividends/dividend_events.json")
    """
    Salva relatório das previsões em arquivo separado.
    """
    if not predictions:
        return
    
    # Cria diretório se não existir
    predictions_dir = Path("predictions")
    predictions_dir.mkdir(exist_ok=True)
    
    # Agrupa previsões por ticker
    by_ticker = defaultdict(list)
    for pred in predictions:
        ticker = pred.get('code', '')
        by_ticker[ticker].append(pred)
    
    # Cria relatório
    report = {
        'generated_at': datetime.now().isoformat(),
        'total_predictions': len(predictions),
        'unique_tickers': len(by_ticker),
        'summary_by_ticker': {},
        'predictions': predictions
    }
    
    # Estatísticas por ticker
    for ticker, preds in by_ticker.items():
        confidences = [p.get('confidence', 0) for p in preds]
        dys = [p.get('dyexpected', 0) for p in preds]
        
        report['summary_by_ticker'][ticker] = {
            'num_predictions': len(preds),
            'avg_confidence': round(np.mean(confidences), 1) if confidences else 0,
            'avg_dy_expected': round(np.mean(dys), 2) if dys else 0,
            'next_dateCom': preds[0].get('dateCom', '') if preds else '',
            'frequency_days': preds[0].get('frequency_days', 0) if preds else 0
        }
    
    # Salva relatório
    report_file = predictions_dir / f"prediction_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(report_file, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    
    # Salva também um arquivo "latest" para fácil acesso
    latest_file = predictions_dir / "latest_predictions.json"
    existing = []
    existing_keys = set()
    if latest_file.exists():
        try:
            with open(latest_file, 'r', encoding='utf-8') as f:
                existing = json.load(f)
                for ev in existing:
                    code = ev.get('code')
                    datecom = ev.get('dateCom')
                    if code and datecom:
                        existing_keys.add((code, datecom))
        except Exception as e:
            print(f"[WARN] Falha ao ler latest_predictions.json: {e}")
            existing = []
            existing_keys = set()

    # Adiciona apenas previsões novas
    new_predictions = []
    for pred in predictions:
        code = pred.get('code')
        datecom = pred.get('dateCom')
        if (code, datecom) not in existing_keys:
            new_predictions.append(pred)
            existing_keys.add((code, datecom))

    # Junta existentes + novas
    all_predictions = existing + new_predictions
    with open(latest_file, 'w', encoding='utf-8') as f:
        json.dump(all_predictions, f, ensure_ascii=False, indent=2)

    print(f"[INFO] Relatório de previsões salvo em: {report_file}")
    print(f"[INFO] {len(new_predictions)} novas previsões adicionadas. Total: {len(all_predictions)}.")