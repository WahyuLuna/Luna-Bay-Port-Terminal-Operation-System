"""
Stats Refresher Worker
Thread khusus yang query DB setiap 3 detik dan push snapshot ke SimulatorState.
Dashboard membaca dari state, bukan query DB langsung — menghindari stale session.
"""
import threading
import time
from datetime import datetime


class StatsRefresherWorker(threading.Thread):

    def __init__(self, app, state):
        super().__init__(name='StatsRefresher', daemon=True)
        self.app = app
        self.state = state
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def run(self):
        with self.app.app_context():
            from app.extensions import db
            from app.models.container import Container
            from app.models.vessel import Vessel
            from sqlalchemy import case as sa_case

            while not self._stop_event.is_set():
                try:
                    # Expire semua objects agar session tidak pakai cache lama
                    db.session.expire_all()

                    # ── 1. IN YARD count ──
                    in_yard = Container.query.filter_by(status='IY').count()

                    # ── 2. Vessel snapshots (BERTHING dulu, lalu ARRIVED, SCHEDULED, DEPARTED) ──
                    order_expr = sa_case(
                        (Vessel.status == 'BERTHING', 0),
                        (Vessel.status == 'ARRIVED', 1),
                        (Vessel.status == 'SCHEDULED', 2),
                        else_=3
                    )
                    vessels = Vessel.query.order_by(order_expr).limit(10).all()

                    vessel_data = []
                    for v in vessels:
                        vessel_data.append({
                            'name':   v.vessel_name,
                            'voyage': v.voyage_number,
                            'status': v.status,
                            'load':   v.containers_to_load or 0,
                            'disc':   v.containers_to_discharge or 0,
                        })

                    self.state.push_db_snapshot(in_yard, vessel_data)

                except Exception:
                    pass  # Jangan crash loop karena DB error sementara

                time.sleep(3)
