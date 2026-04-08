"""
Base Worker - shared logic untuk semua simulation worker threads.
"""
import threading
import time
import random
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

# Data realistis Indonesia
OWNER_CODES = ['MSCU', 'HLCU', 'CMAU', 'EGLV', 'TCLU', 'MSKU', 'OOLU',
               'COSCU', 'YMLU', 'HDMU', 'APLU', 'SUDU', 'KKLU', 'WHLC']

SHIPPERS = [
    'PT Pelabuhan Nusantara', 'Maersk Line Indonesia', 'Evergreen Shipping',
    'COSCO Indonesia', 'Yang Ming Transport', 'PT Freight Solutions',
    'Pacific Container Lines', 'PT Global Logistics', 'Ocean Network Express',
    'PT Sinar Mas Logistics', 'PT Berlian Laju Tanker', 'PT Samudera Indonesia',
    'PT Meratus Line', 'PT Tanto Intim Line', 'PT SPIL'
]

CONSIGNEES = [
    'PT Maju Bersama', 'CV Sejahtera', 'PT Sentosa Abadi', 'PT Karya Mandiri',
    'PT Bumi Perkasa', 'UD Jaya Makmur', 'PT Sinar Dunia', 'PT Indo Persada',
    'PT Nusantara Jaya', 'CV Harapan Bangsa', 'PT Cipta Karya', 'PT Tunas Maju',
    'PT Anugerah Sejati', 'CV Mandiri Jaya', 'PT Surya Agung'
]

CARGO_DESCS = [
    'Electronic Parts', 'Textile & Garment', 'Automotive Parts', 'Food & Beverages',
    'Chemical Products', 'Machinery', 'Furniture', 'Paper Products',
    'Plastic Raw Material', 'Steel Coils', 'Frozen Seafood', 'Fresh Fruits',
    'Rubber Products', 'Palm Oil', 'Coffee Beans', 'Cocoa Products',
    'Mining Equipment', 'Agricultural Products', 'Ceramic Tiles', 'Glass Products'
]


def generate_iso_code(used_codes: set) -> str:
    """Generate unique ISO container code."""
    attempts = 0
    while attempts < 1000:
        owner = random.choice(OWNER_CODES)
        digits = ''.join([str(random.randint(0, 9)) for _ in range(7)])
        code = f"{owner}{digits}"
        if code not in used_codes:
            used_codes.add(code)
            return code
        attempts += 1
    # fallback dengan timestamp
    ts = str(int(time.time() * 1000))[-7:]
    code = f"TEMP{ts}"
    used_codes.add(code)
    return code


def random_seal():
    return f"SL{random.randint(100000, 999999)}"


class BaseWorker(threading.Thread):
    """
    Base class untuk semua simulation worker.
    Setiap worker berjalan sebagai daemon thread.
    """

    def __init__(self, name: str, user_obj, app, state, interval_range: tuple):
        super().__init__(name=name, daemon=True)
        self.worker_name = name
        self.user_obj = user_obj          # SQLAlchemy User object
        self.app = app                    # Flask app instance
        self.state = state                # SimulatorState (shared)
        self.interval_range = interval_range  # (min_sec, max_sec)
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def stopped(self):
        return self._stop_event.is_set()

    def run(self):
        """Thread loop utama - jalankan work() dengan interval acak."""
        with self.app.app_context():
            while not self.stopped():
                try:
                    self.work()
                except Exception as e:
                    logger.error(f"[{self.worker_name}] Unhandled exception: {e}")
                finally:
                    interval = random.uniform(*self.interval_range)
                    time.sleep(interval)

    def work(self):
        """Override di subclass - logika utama worker."""
        raise NotImplementedError

    def update_status(self, status: str, detail: str = ''):
        """Update status worker di shared state."""
        self.state.update_worker_status(self.worker_name, self.user_obj.username, status, detail)

    def push_event(self, msg: str):
        """Kirim event ke event feed di shared state."""
        self.state.push_event(f"[{self.user_obj.username}] {msg}")
