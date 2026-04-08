"""
Scheduled Tasks — Luna Bay Port TOS
Menggunakan APScheduler untuk menjalankan CSV export setiap 6 jam.

Cara pakai:
  - Diimport dan diinisialisasi dari run.py (scheduler.start())
  - Atau jalankan standalone: python scheduled_tasks.py
"""
import logging
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

scheduler = BackgroundScheduler()


def job_csv_export():
    """Job: export semua data ke CSV."""
    logger.info('[Scheduler] Memulai CSV export...')
    try:
        from app.services.csv_export_service import CsvExportService
        results = CsvExportService.export_all()
        meta = results.get('_meta', {})
        logger.info(
            f"[Scheduler] CSV export selesai: {meta.get('success')}/{meta.get('total')} file "
            f"dalam {meta.get('elapsed_seconds', 0):.2f}s"
        )
    except Exception as e:
        logger.error(f'[Scheduler] CSV export GAGAL: {e}')


def init_scheduler(app):
    """Inisialisasi scheduler dalam konteks Flask app."""
    if scheduler.running:
        return

    def _run_with_context():
        with app.app_context():
            job_csv_export()

    # Jalankan sekali saat startup, lalu tiap 6 jam
    scheduler.add_job(
        func=_run_with_context,
        trigger=IntervalTrigger(hours=6),
        id='csv_export_job',
        name='CSV Export Every 6 Hours',
        replace_existing=True,
        max_instances=1,
    )
    scheduler.start()
    logger.info('[Scheduler] APScheduler dimulai — CSV export setiap 6 jam')


def shutdown_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info('[Scheduler] APScheduler dihentikan')


if __name__ == '__main__':
    # Standalone test: jalankan export sekali langsung
    import os
    import sys
    sys.path.insert(0, os.path.dirname(__file__))

    from app import create_app
    flask_app = create_app('default')
    with flask_app.app_context():
        job_csv_export()
    print('Export selesai. Cek folder data/')
