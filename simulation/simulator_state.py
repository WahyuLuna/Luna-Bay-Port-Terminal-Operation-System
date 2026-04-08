"""
SimulatorState - Shared state thread-safe untuk semua worker dan dashboard.
Menggunakan locks untuk akses concurrent.

Prinsip: Dashboard TIDAK query DB — hanya baca dari state ini.
Worker yang query DB dan push hasilnya ke state setiap cycle.
"""
import threading
from collections import deque
from datetime import datetime

from simulation.error_logger import get_today_error_count, get_last_error


class SimulatorState:
    """
    Central state object yang di-share antar semua thread.
    Semua akses ke state ini thread-safe via locks.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._start_time = datetime.now()

        # Lock khusus operasi yard slot
        self.yard_lock = threading.Lock()

        # Lock khusus update vessel counter
        self.vessel_lock = threading.Lock()

        # ISO codes yang sudah dipakai (untuk dedup)
        self.used_iso_codes: set = set()

        # Statistik operasi hari ini (di-increment oleh worker)
        self.stats = {
            'gate_in_today':      0,
            'discharging_today':  0,
            'loading_today':      0,
            'gate_out_today':     0,
            'yard_move_today':    0,
        }

        # Event feed (timestamp, message)
        self._events: deque = deque(maxlen=100)

        # Status per worker
        self._worker_statuses: dict = {}

        # ── Snapshot DB yang di-push oleh StatsRefresherWorker ──
        # Dashboard baca dari sini, bukan query DB langsung
        self._in_yard_count: int = 0
        self._vessel_snapshots: list = []   # list of dict per vessel

    # ------------------------------------------------------------------ #
    # ISO code management
    # ------------------------------------------------------------------ #

    def load_existing_iso_codes(self):
        try:
            from app.models.container import Container
            codes = [row[0] for row in Container.query.with_entities(Container.iso_code).all()]
            with self._lock:
                self.used_iso_codes.update(codes)
        except Exception as e:
            print(f"[state] Gagal load ISO codes: {e}")

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #

    def inc_stat(self, key: str, amount: int = 1):
        with self._lock:
            if key in self.stats:
                self.stats[key] += amount

    # ------------------------------------------------------------------ #
    # Event feed
    # ------------------------------------------------------------------ #

    def push_event(self, message: str):
        with self._lock:
            self._events.append((datetime.now(), message))

    def get_recent_events(self, n: int = 20):
        with self._lock:
            return list(self._events)[-n:]

    # ------------------------------------------------------------------ #
    # Worker status
    # ------------------------------------------------------------------ #

    def update_worker_status(self, worker_name: str, username: str, status: str, detail: str = ''):
        with self._lock:
            self._worker_statuses[worker_name] = {
                'worker':     worker_name,
                'user':       username,
                'status':     status,
                'detail':     detail,
                'updated_at': datetime.now(),
            }

    def get_worker_statuses(self):
        with self._lock:
            return sorted(
                list(self._worker_statuses.values()),
                key=lambda x: x['worker']
            )

    # ------------------------------------------------------------------ #
    # DB snapshots — di-push oleh StatsRefresherWorker, dibaca dashboard
    # ------------------------------------------------------------------ #

    def push_db_snapshot(self, in_yard: int, vessels: list):
        """Dipanggil oleh StatsRefresherWorker setiap beberapa detik."""
        with self._lock:
            self._in_yard_count = in_yard
            self._vessel_snapshots = vessels

    def get_in_yard_count(self) -> int:
        with self._lock:
            return self._in_yard_count

    def get_vessel_snapshots(self) -> list:
        with self._lock:
            return list(self._vessel_snapshots)

    # ------------------------------------------------------------------ #
    # Error info
    # ------------------------------------------------------------------ #

    def get_error_count(self) -> int:
        return get_today_error_count()

    def get_last_error_msg(self) -> str:
        err = get_last_error()
        if err:
            ts  = err.get('timestamp', '')
            et  = err.get('error_type', '')
            msg = err.get('error_message', '')[:60]
            return f"[{ts}] {et} - {msg}"
        return ''

    # ------------------------------------------------------------------ #
    # Uptime
    # ------------------------------------------------------------------ #

    def elapsed_str(self) -> str:
        delta = datetime.now() - self._start_time
        total_sec = int(delta.total_seconds())
        h = total_sec // 3600
        m = (total_sec % 3600) // 60
        s = total_sec % 60
        return f"{h:02d}:{m:02d}:{s:02d}"
