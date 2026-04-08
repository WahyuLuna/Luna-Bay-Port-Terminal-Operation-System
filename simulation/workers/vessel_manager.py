"""
Vessel Manager Worker
Simulasi lifecycle vessel: SCHEDULED → ARRIVED → BERTHING → DEPARTED
dan spawn vessel baru agar selalu ada aktivitas.
Berjalan sebagai background thread terpisah.
"""
import random
import threading
from datetime import datetime, timedelta

from app.extensions import db
from app.models.vessel import Vessel

from simulation.error_logger import log_error
from simulation.workers.base_worker import BaseWorker

VESSEL_NAMES = [
    'MV Nusantara Express', 'MV Java Carrier', 'MV Pacific Star',
    'MV Borneo Tide', 'MV Sulawesi Maersk', 'MV Kalimantan Glory',
    'MV Sriwijaya Trader', 'MV Makassar Pearl', 'MV Lombok Spirit',
    'MV Bali Horizon', 'MV Surabaya Star', 'MV Medan Carrier',
    'MV Banda Sea Express', 'MV Flores Dream', 'MV Timor Strait'
]

VESSEL_TYPES = ['Container Ship', 'Container Ship', 'Container Ship', 'Feeder Vessel']


class VesselManagerWorker(BaseWorker):
    """
    Mengelola lifecycle vessel secara otomatis.
    - SCHEDULED → ARRIVED (ketika waktu ETA tiba)
    - ARRIVED → BERTHING (segera setelah tiba)
    - BERTHING → DEPARTED (ketika semua operasi selesai, atau setelah batas waktu)
    - Spawn vessel baru jika jumlah terlalu sedikit
    """

    def __init__(self, app, state):
        # Buat pseudo-user untuk vessel manager
        super().__init__(
            name='VesselManager',
            user_obj=_PseudoUser(),
            app=app,
            state=state,
            interval_range=(10, 20)  # cek tiap 10-20 detik
        )

    def work(self):
        self.update_status('VESSEL_MGR', 'Update status vessel...')
        now = datetime.utcnow()

        # Gunakan atomic UPDATE per vessel — tidak ada transaksi panjang,
        # tidak ada lock contention dengan discharging/loading worker

        # --- 1. SCHEDULED → ARRIVED (atomic per vessel) ---
        try:
            rows = db.session.execute(db.text(
                "UPDATE vessels SET status='ARRIVED', ata=:now WHERE status='SCHEDULED' AND eta <= :now"
            ), {'now': now}).rowcount
            db.session.commit()
            if rows:
                arrived_vessels = Vessel.query.filter_by(status='ARRIVED').all()
                for v in arrived_vessels:
                    self.state.push_event(f"[vessel-mgr] ARRIVED: {v.vessel_name} ({v.voyage_number})")
        except Exception as e:
            db.session.rollback()

        # --- 2. ARRIVED → BERTHING (atomic) ---
        try:
            rows = db.session.execute(db.text(
                "UPDATE vessels SET status='BERTHING' WHERE status='ARRIVED'"
            )).rowcount
            db.session.commit()
            if rows:
                berthing_new = Vessel.query.filter_by(status='BERTHING').all()
                for v in berthing_new:
                    if v.ata and (now - v.ata).total_seconds() < 30:
                        self.state.push_event(f"[vessel-mgr] BERTHING: {v.vessel_name} di berth {v.berth_number or 'B?'}")
        except Exception as e:
            db.session.rollback()

        # --- 3. BERTHING → DEPARTED jika selesai atau timeout 8 menit ---
        try:
            berthing = Vessel.query.filter_by(status='BERTHING').all()
            for v in berthing:
                containers_done = (v.containers_to_load or 0) == 0 and (v.containers_to_discharge or 0) == 0
                time_exceeded = v.ata and (now - v.ata).total_seconds() > 480
                if containers_done or time_exceeded:
                    db.session.execute(db.text(
                        "UPDATE vessels SET status='DEPARTED', atd=:now WHERE id=:vid AND status='BERTHING'"
                    ), {'now': now, 'vid': v.id})
                    db.session.commit()
                    reason = "selesai" if containers_done else "timeout"
                    self.state.push_event(f"[vessel-mgr] DEPARTED: {v.vessel_name} ({reason})")
        except Exception as e:
            db.session.rollback()
            log_error(
                worker=self.worker_name,
                error_type='DB_INTEGRITY_ERROR',
                error_message=f"Gagal update vessel status: {e}",
                severity='MEDIUM',
                operation_type='VESSEL_STATUS',
                exc=e
            )

        # --- 4. Spawn vessel baru jika terlalu sedikit ---
        self._spawn_vessel_if_needed(now)

    def _spawn_vessel_if_needed(self, now: datetime):
        """Pastikan selalu ada vessel SCHEDULED/BERTHING agar simulator tidak idle."""
        active_count = Vessel.query.filter(
            Vessel.status.in_(['SCHEDULED', 'ARRIVED', 'BERTHING'])
        ).count()

        if active_count >= 3:
            return

        # Spawn vessel baru — format voyage number pendek agar tidak memenuhi kolom web
        name = random.choice(VESSEL_NAMES)
        year = now.strftime('%Y')
        seq = random.randint(100, 999)
        voyage_num = f"V{year}{seq}"
        eta_offset = random.randint(2, 6)  # 2-6 menit ke depan

        # Cek duplikasi voyage number
        existing = Vessel.query.filter_by(voyage_number=voyage_num).first()
        if existing:
            voyage_num = f"V{year}{seq}{random.randint(10,99)}"
            if Vessel.query.filter_by(voyage_number=voyage_num).first():
                return

        v = Vessel(
            vessel_name=name,
            voyage_number=voyage_num,
            vessel_type=random.choice(VESSEL_TYPES),
            capacity_teu=random.randint(500, 3000),
            eta=now + timedelta(minutes=eta_offset),
            etd=now + timedelta(minutes=eta_offset + random.randint(10, 30)),
            status='SCHEDULED',
            berth_number=f"B{random.randint(1, 5)}",
            containers_to_load=random.randint(10, 50),
            containers_to_discharge=random.randint(10, 50),
        )
        db.session.add(v)
        try:
            db.session.commit()
            self.state.push_event(f"[vessel-mgr] SCHEDULED: {name} ({voyage_num}) ETA {eta_offset}mnt")
        except Exception as e:
            db.session.rollback()
            log_error(
                worker=self.worker_name,
                error_type='DB_INTEGRITY_ERROR',
                error_message=f"Gagal spawn vessel baru: {e}",
                severity='MEDIUM',
                operation_type='VESSEL_SPAWN',
                exc=e
            )


class _PseudoUser:
    """Pseudo user object untuk VesselManagerWorker."""
    id = None
    username = 'vessel-mgr'
    role = 'SA'
