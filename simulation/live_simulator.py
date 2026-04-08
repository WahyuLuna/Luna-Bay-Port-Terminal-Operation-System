"""
Luna Bay Port TOS - Live Simulator
===================================
Mensimulasikan operasi port secara real-time sebagai background task paralel.

Semua user Data Entry (DE) dan Operator (OP) aktif secara bersamaan:
  - entry1, entry2  → Gate In + Gate Out
  - operator1, operator2 → Loading + Discharging + Yard Move
  - vessel-mgr (internal) → Vessel lifecycle management

Error dicatat otomatis ke: simulation/logs/simulation_errors_YYYYMMDD.csv

Usage:
    python -m simulation.live_simulator
    # atau
    python simulation/live_simulator.py
"""

import sys
import os
import signal
import threading
import time
import logging

# Pastikan root project ada di sys.path
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from app import create_app
from app.extensions import db
from app.models.user import User

from simulation.simulator_state import SimulatorState
from simulation.error_logger import log_error
from simulation.dashboard import SimulatorDashboard

from simulation.workers.gate_in_worker import GateInWorker
from simulation.workers.gate_out_worker import GateOutWorker
from simulation.workers.loading_worker import LoadingWorker
from simulation.workers.discharging_worker import DischargingWorker
from simulation.workers.yard_move_worker import YardMoveWorker
from simulation.workers.vessel_manager import VesselManagerWorker
from simulation.workers.stats_refresher import StatsRefresherWorker

# ------------------------------------------------------------------ #
# Logging setup
# ------------------------------------------------------------------ #
logging.basicConfig(
    level=logging.WARNING,
    format='%(asctime)s [%(name)s] %(levelname)s: %(message)s',
    handlers=[
        logging.FileHandler(
            os.path.join(os.path.dirname(__file__), 'logs', 'simulator.log'),
            encoding='utf-8'
        )
    ]
)


# ------------------------------------------------------------------ #
# SimulatorEngine
# ------------------------------------------------------------------ #

class SimulatorEngine:
    """
    Orchestrator utama yang mengelola semua worker thread.
    """

    def __init__(self, app):
        self.app = app
        self.state = SimulatorState()
        self.workers: list = []
        self._running = False
        self._dashboard = None
        self._dashboard_thread = None

    def _load_users(self) -> dict:
        """Load semua user DE dan OP dari DB."""
        with self.app.app_context():
            users = User.query.filter(User.role.in_(['DE', 'OP'])).all()
            result = {'DE': [], 'OP': []}
            for u in users:
                result[u.role].append(u)
            return result

    def _fix_orphan_containers(self) -> int:
        """
        Bersihkan container IY dari seed_data lama yang tidak punya yard slot record.
        Mereka tidak bisa diproses oleh simulator, jadi kita set status → GO agar tidak loop.
        """
        from app.extensions import db
        from app.models.container import Container
        from app.models.yard import YardSlot

        # Container IY yang tidak punya slot record sama sekali
        result = db.session.execute(db.text("""
            UPDATE containers c
            SET c.status = 'GO',
                c.gate_out_time = NOW(),
                c.current_block = NULL,
                c.current_slot = NULL,
                c.current_row = NULL,
                c.current_tier = NULL
            WHERE c.status = 'IY'
            AND c.current_block IS NOT NULL
            AND NOT EXISTS (
                SELECT 1 FROM yard_slots ys
                WHERE ys.container_id = c.id AND ys.is_occupied = 1
            )
        """))
        db.session.commit()
        return result.rowcount

    def _verify_prerequisites(self):
        """Cek bahwa seed data sudah ada sebelum simulator dijalankan."""
        with self.app.app_context():
            from app.models.yard import Block
            from app.models.vessel import Vessel

            user_count = User.query.filter(User.role.in_(['DE', 'OP'])).count()
            block_count = Block.query.count()
            vessel_count = Vessel.query.count()

            if user_count == 0:
                raise RuntimeError(
                    "Tidak ada user DE/OP ditemukan. Jalankan: python seed_data.py"
                )
            if block_count == 0:
                raise RuntimeError(
                    "Tidak ada block yard ditemukan. Jalankan: python seed_data.py"
                )
            if vessel_count == 0:
                raise RuntimeError(
                    "Tidak ada vessel ditemukan. Jalankan: python seed_data.py"
                )

            print(f"  [✓] {user_count} user DE/OP siap")
            print(f"  [✓] {block_count} yard blocks tersedia")
            print(f"  [✓] {vessel_count} vessels terdaftar")

    def _init_workers(self, users: dict):
        """Buat semua worker berdasarkan users yang tersedia."""
        de_users = users.get('DE', [])
        op_users = users.get('OP', [])

        if not de_users:
            raise RuntimeError("Tidak ada user Data Entry (DE) ditemukan!")
        if not op_users:
            raise RuntimeError("Tidak ada user Operator (OP) ditemukan!")

        # --- Data Entry workers ---
        for u in de_users:
            self.workers.append(GateInWorker(u, self.app, self.state))
            self.workers.append(GateOutWorker(u, self.app, self.state))

        # --- Operator workers ---
        for u in op_users:
            self.workers.append(DischargingWorker(u, self.app, self.state))
            self.workers.append(LoadingWorker(u, self.app, self.state))

        # Yard move hanya 1 operator (frekuensi rendah)
        if op_users:
            self.workers.append(YardMoveWorker(op_users[0], self.app, self.state))

        # --- Vessel Manager (internal) ---
        self.workers.append(VesselManagerWorker(self.app, self.state))

        # --- Stats Refresher (push DB snapshot ke state tiap 3 detik) ---
        self.workers.append(StatsRefresherWorker(self.app, self.state))

        print(f"  [✓] {len(self.workers)} worker threads dibuat:")
        for w in self.workers:
            print(f"       - {w.name}")

    def start(self):
        """Start semua worker dan dashboard."""
        print("\n" + "=" * 60)
        print("  LUNA BAY PORT TOS — LIVE SIMULATOR")
        print("=" * 60)
        print("\n[1] Verifikasi prerequisites...")
        self._verify_prerequisites()

        print("\n[2] Load state & cleanup data lama...")
        with self.app.app_context():
            self.state.load_existing_iso_codes()
            iso_count = len(self.state.used_iso_codes)
            fixed = self._fix_orphan_containers()
        print(f"  [✓] {iso_count} ISO codes dimuat")
        print(f"  [✓] {fixed} container IY tanpa slot diperbaiki (diset GO)")

        print("\n[3] Inisialisasi workers...")
        users = self._load_users()
        self._init_workers(users)

        print("\n[4] Memulai worker threads...")
        self._running = True
        for w in self.workers:
            w.start()
        print(f"  [✓] Semua {len(self.workers)} worker threads berjalan")

        # Start dashboard di thread terpisah
        print("\n[5] Memulai dashboard...")
        self._dashboard = SimulatorDashboard(self.state)

        # Tambahkan sedikit delay agar workers sempat register status
        time.sleep(1.5)

        print("\n" + "=" * 60)
        print("  Simulator AKTIF — Dashboard akan ditampilkan...")
        print("  Tekan Ctrl+C untuk menghentikan.")
        print("=" * 60 + "\n")
        time.sleep(0.5)

        # Dashboard run di main thread (Rich Live butuh main thread untuk screen mode)
        try:
            with self.app.app_context():
                self._dashboard.run()
        except KeyboardInterrupt:
            pass

    def stop(self):
        """Stop semua worker threads secara graceful."""
        print("\n\nMenghentikan simulator...")
        self._running = False

        if self._dashboard:
            self._dashboard.stop()

        for w in self.workers:
            w.stop()

        # Tunggu semua thread selesai (max 5 detik per worker)
        for w in self.workers:
            w.join(timeout=5)

        print(f"  [✓] Semua {len(self.workers)} worker dihentikan")
        print("\n  Simulator selesai. Error log tersimpan di simulation/logs/")
        print("=" * 60)


# ------------------------------------------------------------------ #
# Entry Point
# ------------------------------------------------------------------ #

def main():
    app = create_app('development')

    engine = SimulatorEngine(app)

    # Graceful shutdown pada SIGINT / SIGTERM
    def _signal_handler(sig, frame):
        engine.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, _signal_handler)
    signal.signal(signal.SIGTERM, _signal_handler)

    try:
        engine.start()
    except RuntimeError as e:
        print(f"\n[ERROR] {e}\n")
        sys.exit(1)
    except KeyboardInterrupt:
        engine.stop()


if __name__ == '__main__':
    main()
