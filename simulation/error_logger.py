"""
Luna Bay Port - Simulation Error Logger
Mencatat semua error/anomali ke file CSV harian di simulation/logs/
"""
import csv
import os
import threading
import traceback
from datetime import datetime


LOG_DIR = os.path.join(os.path.dirname(__file__), 'logs')
os.makedirs(LOG_DIR, exist_ok=True)

CSV_FIELDS = [
    'timestamp', 'error_id', 'worker', 'user',
    'operation_type', 'container_iso', 'vessel_name',
    'error_type', 'error_message', 'severity', 'stack_trace'
]

SEVERITY = {
    'CRITICAL': 'CRITICAL',   # DB integrity, app crash
    'HIGH':     'HIGH',       # Operasi gagal sepenuhnya
    'MEDIUM':   'MEDIUM',     # Fallback digunakan, data mungkin tidak konsisten
    'LOW':      'LOW',        # Warning / anomali minor
}

_lock = threading.Lock()
_error_counter = 0


def _get_log_file():
    today = datetime.now().strftime('%Y%m%d')
    return os.path.join(LOG_DIR, f'simulation_errors_{today}.csv')


def _ensure_header(filepath):
    """Buat header jika file baru."""
    if not os.path.exists(filepath) or os.path.getsize(filepath) == 0:
        with open(filepath, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
            writer.writeheader()


def log_error(
    worker: str,
    error_type: str,
    error_message: str,
    severity: str = 'MEDIUM',
    user: str = '-',
    operation_type: str = '-',
    container_iso: str = '-',
    vessel_name: str = '-',
    exc: Exception = None
):
    """
    Catat error ke CSV harian.

    Args:
        worker: Nama worker (e.g. 'GateInWorker')
        error_type: Kategori error (e.g. 'SLOT_CONFLICT')
        error_message: Pesan deskriptif
        severity: LOW / MEDIUM / HIGH / CRITICAL
        user: Username yang menjalankan operasi
        operation_type: GATE_IN / GATE_OUT / LOADING / DISCHARGING / YARD_MOVE
        container_iso: ISO code container terkait
        vessel_name: Nama vessel terkait
        exc: Exception object (opsional, untuk stack trace)
    """
    global _error_counter

    stack = ''
    if exc:
        stack = traceback.format_exc().replace('\n', ' | ')

    with _lock:
        _error_counter += 1
        error_id = f'ERR-{datetime.now().strftime("%H%M%S")}-{_error_counter:04d}'

        filepath = _get_log_file()
        _ensure_header(filepath)

        row = {
            'timestamp':      datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'error_id':       error_id,
            'worker':         worker,
            'user':           user,
            'operation_type': operation_type,
            'container_iso':  container_iso,
            'vessel_name':    vessel_name,
            'error_type':     error_type,
            'error_message':  error_message,
            'severity':       severity,
            'stack_trace':    stack if stack else '-',
        }

        with open(filepath, 'a', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
            writer.writerow(row)

    return error_id


def get_today_error_count():
    """Hitung jumlah error hari ini dari file CSV."""
    filepath = _get_log_file()
    if not os.path.exists(filepath):
        return 0
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return max(0, sum(1 for _ in f) - 1)  # minus header
    except Exception:
        return 0


def get_last_error():
    """Baca baris terakhir CSV error hari ini."""
    filepath = _get_log_file()
    if not os.path.exists(filepath):
        return None
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            rows = list(csv.DictReader(f))
            return rows[-1] if rows else None
    except Exception:
        return None
