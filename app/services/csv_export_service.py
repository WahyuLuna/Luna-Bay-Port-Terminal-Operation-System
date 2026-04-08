"""
CSV Export Service
Mengexport data dari database ke 5 file CSV di folder data/
untuk keperluan ML dan analitik eksternal.
"""
import csv
import os
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

# Folder output relatif terhadap root project
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'data')


def _ensure_data_dir():
    os.makedirs(DATA_DIR, exist_ok=True)


def _write_csv(filename, rows, fieldnames):
    path = os.path.join(DATA_DIR, filename)
    with open(path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return path


class CsvExportService:

    @staticmethod
    def export_containers():
        from app.data_manager.export_data import ExportData
        rows = ExportData.get_containers_export()
        if not rows:
            return None
        fieldnames = list(rows[0].keys())
        return _write_csv('containers.csv', rows, fieldnames)

    @staticmethod
    def export_vessels():
        from app.data_manager.export_data import ExportData
        rows = ExportData.get_vessels_export()
        if not rows:
            return None
        fieldnames = list(rows[0].keys())
        return _write_csv('vessels.csv', rows, fieldnames)

    @staticmethod
    def export_operations():
        from app.data_manager.export_data import ExportData
        rows = ExportData.get_operations_export(days=90)
        if not rows:
            return None
        fieldnames = list(rows[0].keys())
        return _write_csv('operations.csv', rows, fieldnames)

    @staticmethod
    def export_yard_occupancy():
        from app.data_manager.export_data import ExportData
        rows = ExportData.get_yard_occupancy_export()
        if not rows:
            return None
        fieldnames = list(rows[0].keys())
        return _write_csv('yard_occupancy.csv', rows, fieldnames)

    @staticmethod
    def export_analytics_summary():
        from app.data_manager.export_data import ExportData
        rows = ExportData.get_analytics_summary_export(days=90)
        if not rows:
            # Tulis file kosong dengan header saja
            fieldnames = ['date', 'gate_in', 'gate_out', 'loading', 'discharging', 'yard_move']
            return _write_csv('analytics_summary.csv', [], fieldnames)
        fieldnames = list(rows[0].keys())
        return _write_csv('analytics_summary.csv', rows, fieldnames)

    @staticmethod
    def export_all():
        """Export semua 5 file CSV. Dipanggil oleh scheduler atau manual trigger."""
        _ensure_data_dir()
        results = {}
        start = datetime.utcnow()

        exports = [
            ('containers', CsvExportService.export_containers),
            ('vessels', CsvExportService.export_vessels),
            ('operations', CsvExportService.export_operations),
            ('yard_occupancy', CsvExportService.export_yard_occupancy),
            ('analytics_summary', CsvExportService.export_analytics_summary),
        ]

        success_count = 0
        for name, fn in exports:
            try:
                path = fn()
                results[name] = {'status': 'ok', 'path': path}
                success_count += 1
                logger.info(f'[CSV Export] {name} → {path}')
            except Exception as e:
                results[name] = {'status': 'error', 'error': str(e)}
                logger.error(f'[CSV Export] {name} FAILED: {e}')

        elapsed = (datetime.utcnow() - start).total_seconds()
        logger.info(f'[CSV Export] Selesai {success_count}/{len(exports)} file dalam {elapsed:.2f}s')
        results['_meta'] = {
            'exported_at': start.isoformat(),
            'elapsed_seconds': elapsed,
            'success': success_count,
            'total': len(exports),
        }
        return results
