"""
ML Service — Luna Bay Port TOS
Time series forecasting menggunakan ARIMA (statsmodels).
Data source: CSV files di folder data/ (TIDAK query DB langsung).
"""
import os
import json
import joblib
import logging
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from pathlib import Path

logger = logging.getLogger(__name__)

DATA_DIR   = Path(__file__).parent.parent.parent / 'data'
MODEL_DIR  = Path(__file__).parent.parent.parent / 'ml_models'
MODEL_DIR.mkdir(exist_ok=True)

# Kolom metric yang tersedia
METRIC_COLUMNS = {
    'gate_in':    'gate_in',
    'gate_out':   'gate_out',
    'loading':    'loading',
    'discharging':'discharging',
    'throughput': None,          # dihitung: sum semua kolom
}


# ------------------------------------------------------------------ #
#  1. PREPARE TRAINING DATA
# ------------------------------------------------------------------ #

def prepare_training_data(metric='gate_in'):
    """
    Baca analytics_summary.csv, bersihkan, kembalikan Series harian.
    Returns: (pd.Series index=date, metric_name str) atau raise ValueError
    """
    csv_path = DATA_DIR / 'analytics_summary.csv'
    if not csv_path.exists():
        raise FileNotFoundError(
            "File analytics_summary.csv belum ada. "
            "Jalankan Export CSV dari Dashboard terlebih dahulu."
        )

    df = pd.read_csv(csv_path, parse_dates=['date'])
    if df.empty:
        raise ValueError("analytics_summary.csv kosong — belum ada data operasi.")

    df = df.sort_values('date').drop_duplicates('date')
    df = df.set_index('date')

    # Pastikan semua kolom angka ada
    for col in ['gate_in', 'gate_out', 'loading', 'discharging', 'yard_move']:
        if col not in df.columns:
            df[col] = 0
    df = df.fillna(0)

    # Throughput = sum semua operasi
    df['throughput'] = df[['gate_in', 'gate_out', 'loading', 'discharging']].sum(axis=1)

    col = METRIC_COLUMNS.get(metric, metric)
    if col is None:
        col = 'throughput'
    if col not in df.columns:
        raise ValueError(f"Kolom '{col}' tidak ditemukan di CSV.")

    series = df[col].astype(float)

    # Isi tanggal yang kosong (reindex ke range penuh)
    full_range = pd.date_range(series.index.min(), series.index.max(), freq='D')
    series = series.reindex(full_range, fill_value=0)

    return series, col


# ------------------------------------------------------------------ #
#  2. TRAIN MODEL
# ------------------------------------------------------------------ #

def train_model(metric='gate_in'):
    """
    Latih model ARIMA untuk metric tertentu.
    Simpan model + metadata ke ml_models/.
    Returns: dict berisi metrics (MAE, RMSE, MAPE) + info.
    """
    try:
        from statsmodels.tsa.arima.model import ARIMA
        from sklearn.metrics import mean_absolute_error, mean_squared_error
    except ImportError as e:
        raise ImportError(f"Dependency ML belum terinstall: {e}. Jalankan: pip install statsmodels scikit-learn")

    series, col = prepare_training_data(metric)

    if len(series) < 7:
        raise ValueError(f"Data terlalu sedikit ({len(series)} hari). Minimal 7 hari data diperlukan.")

    # Split train/test (80/20, minimal 5 test)
    n_test = max(5, int(len(series) * 0.2))
    train = series.iloc[:-n_test]
    test  = series.iloc[-n_test:]

    # Auto-select order ARIMA sederhana (1,1,1) — cukup untuk portfolio
    order = (1, 1, 1)

    try:
        model = ARIMA(train, order=order)
        fitted = model.fit()
    except Exception as e:
        # Fallback ke order (0,1,0) jika gagal
        logger.warning(f"ARIMA{order} gagal ({e}), fallback ke (0,1,0)")
        order = (0, 1, 0)
        model  = ARIMA(train, order=order)
        fitted = model.fit()

    # Metrics pada test set
    forecast_test = fitted.forecast(steps=n_test)
    y_true = test.values
    y_pred = np.array(forecast_test)
    y_pred = np.maximum(y_pred, 0)

    mae  = float(mean_absolute_error(y_true, y_pred))
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    # MAPE — hindari div/0
    nonzero = y_true != 0
    mape = float(np.mean(np.abs((y_true[nonzero] - y_pred[nonzero]) / y_true[nonzero])) * 100) if nonzero.any() else 0.0

    # Simpan model
    model_path = MODEL_DIR / f'arima_{metric}.pkl'
    joblib.dump(fitted, model_path)

    # Simpan metadata
    meta = {
        'metric': metric,
        'column': col,
        'order': list(order),
        'trained_at': datetime.utcnow().isoformat(),
        'train_size': len(train),
        'test_size': n_test,
        'data_start': str(series.index[0].date()),
        'data_end': str(series.index[-1].date()),
        'mae': round(mae, 4),
        'rmse': round(rmse, 4),
        'mape': round(mape, 2),
    }
    meta_path = MODEL_DIR / f'meta_{metric}.json'
    with open(meta_path, 'w') as f:
        json.dump(meta, f, indent=2)

    logger.info(f"[ML] Model ARIMA({order}) untuk '{metric}' tersimpan. MAE={mae:.2f} RMSE={rmse:.2f}")
    return meta


# ------------------------------------------------------------------ #
#  3. PREDICT
# ------------------------------------------------------------------ #

def predict(metric='gate_in', periods=30):
    """
    Load model tersimpan, generate forecast + confidence interval.
    Returns: dict {dates, predicted, lower, upper, historical_dates, historical_values}
    """
    model_path = MODEL_DIR / f'arima_{metric}.pkl'
    if not model_path.exists():
        raise FileNotFoundError(
            f"Model untuk '{metric}' belum dilatih. Klik 'Retrain Model' terlebih dahulu."
        )

    fitted = joblib.load(model_path)

    # Forecast dengan confidence interval
    forecast_result = fitted.get_forecast(steps=periods)
    pred_mean = forecast_result.predicted_mean
    conf_int  = forecast_result.conf_int(alpha=0.2)  # 80% CI

    # Generate tanggal prediksi
    # Ambil tanggal terakhir dari data training
    series, _ = prepare_training_data(metric)
    last_date  = series.index[-1]
    future_dates = pd.date_range(start=last_date + timedelta(days=1), periods=periods, freq='D')

    predicted = np.maximum(pred_mean.values, 0).tolist()
    lower     = np.maximum(conf_int.iloc[:, 0].values, 0).tolist()
    upper     = np.maximum(conf_int.iloc[:, 1].values, 0).tolist()

    # Historical data (60 hari terakhir untuk tampilan)
    hist = series.tail(60)
    historical_dates  = [str(d.date()) for d in hist.index]
    historical_values = [round(v, 1) for v in hist.values.tolist()]

    return {
        'dates':             [str(d.date()) for d in future_dates],
        'predicted':         [round(v, 1) for v in predicted],
        'lower':             [round(v, 1) for v in lower],
        'upper':             [round(v, 1) for v in upper],
        'historical_dates':  historical_dates,
        'historical_values': historical_values,
        'periods':           periods,
        'metric':            metric,
    }


# ------------------------------------------------------------------ #
#  4. GET MODEL PERFORMANCE
# ------------------------------------------------------------------ #

def get_model_performance(metric='gate_in'):
    """
    Baca metadata model tersimpan.
    Returns: dict atau None jika belum dilatih.
    """
    meta_path = MODEL_DIR / f'meta_{metric}.json'
    if not meta_path.exists():
        return None
    with open(meta_path) as f:
        return json.load(f)


def get_all_model_performances():
    """Return dict {metric: meta} untuk semua metric yang sudah dilatih."""
    result = {}
    for metric in METRIC_COLUMNS:
        perf = get_model_performance(metric)
        if perf:
            result[metric] = perf
    return result


# ------------------------------------------------------------------ #
#  5. CHECK CSV AVAILABILITY
# ------------------------------------------------------------------ #

def csv_status():
    """Cek apakah CSV tersedia dan seberapa baru."""
    files = ['analytics_summary.csv', 'operations.csv']
    status = {}
    for fname in files:
        p = DATA_DIR / fname
        if p.exists():
            mtime = datetime.fromtimestamp(p.stat().st_mtime)
            status[fname] = {
                'exists': True,
                'modified': mtime.strftime('%d/%m/%Y %H:%M'),
                'size_kb': round(p.stat().st_size / 1024, 1),
            }
        else:
            status[fname] = {'exists': False}
    return status
