import re
from datetime import datetime
from app.extensions import db
from app.models.container import Container
from app.data_manager.container_data import ContainerData
from app.data_manager.audit_data import AuditData

# GI=Gate In, IY=In Yard, LD=Loading, DC=Discharging, YM=Yard Move, GO=Gate Out (final)
# Transisi status yang valid: {status_asal: [status_tujuan yang diizinkan]}
VALID_TRANSITIONS = {
    'GI': ['IY'],
    'IY': ['LD', 'DC', 'GO', 'YM'],
    'LD': ['IY'],       # Bisa dikembalikan ke yard jika operasi dibatalkan
    'DC': ['IY'],
    'YM': ['IY'],       # YM tidak digunakan operasional — yard move dianggap instant (IY → IY)
    'GO': [],           # Status final, tidak bisa kembali
}


class ContainerService:

    @staticmethod
    def validate_iso_code(iso_code):
        """
        Validasi format ISO code kontainer: 4 huruf + 7 digit (MSCU1234567).
        Return (True, None) jika valid, (False, error_message) jika tidak.
        """
        if not iso_code:
            return False, "ISO code tidak boleh kosong"
        iso_code = iso_code.strip().upper()
        pattern = r'^[A-Z]{4}\d{7}$'
        if not re.match(pattern, iso_code):
            return False, (
                f"Format ISO code tidak valid: '{iso_code}'. "
                "Harus 4 huruf diikuti 7 digit angka (contoh: MSCU1234567)"
            )
        return True, None

    @staticmethod
    def create_container(data, user_id):
        """
        Registrasi kontainer baru + validasi ISO code.
        data: dict dengan keys iso_code, container_type, size, weight_kg, dll.
        Return (container, error_message)
        """
        iso_code = data.get('iso_code', '').strip().upper()

        # Validasi ISO code format
        valid, error = ContainerService.validate_iso_code(iso_code)
        if not valid:
            return None, error

        # Cek duplikat
        if ContainerData.get_by_iso(iso_code):
            return None, f"Kontainer dengan ISO code '{iso_code}' sudah terdaftar"

        # Validasi berat (tare weight kontainer kosong 20FT minimal ~2.200 kg)
        weight = data.get('weight_kg', 0)
        try:
            weight = float(weight)
            if weight <= 0:
                return None, "Berat kontainer harus lebih dari 0 kg"
        except (ValueError, TypeError):
            return None, "Berat kontainer harus berupa angka"

        # Tentukan TEU berdasarkan ukuran
        size = data.get('size', '20FT').upper()
        teu = 2 if size == '40FT' else 1

        try:
            container = Container(
                iso_code=iso_code,
                container_type=data.get('container_type', 'DRY').upper(),
                size=size,
                weight_kg=weight,
                teu=teu,
                shipper=data.get('shipper', '').strip() or None,
                consignee=data.get('consignee', '').strip() or None,
                cargo_desc=data.get('cargo_desc', '').strip() or None,
                seal_number=data.get('seal_number', '').strip() or None,
                status='GI',
                notes=data.get('notes', '').strip() or None,
                created_by=user_id,
            )
            db.session.add(container)
            db.session.flush()

            AuditData.log(
                user_id=user_id,
                action='CREATE',
                table_name='containers',
                record_id=container.id,
                new_values={
                    'iso_code': container.iso_code,
                    'container_type': container.container_type,
                    'size': container.size,
                    'weight_kg': float(container.weight_kg),
                    'status': container.status,
                }
            )

            db.session.commit()
            return container, None

        except Exception as e:
            db.session.rollback()
            return None, f"Gagal membuat kontainer: {str(e)}"

    @staticmethod
    def update_container(container, data, user_id=None):
        """
        Update data kontainer yang sudah ada.
        Return (container, error_message)
        """
        old_values = {
            'iso_code': container.iso_code,
            'container_type': container.container_type,
            'size': container.size,
            'weight_kg': float(container.weight_kg),
            'shipper': container.shipper,
            'consignee': container.consignee,
        }

        # Validasi ISO code jika diubah
        new_iso = data.get('iso_code', '').strip().upper()
        if new_iso and new_iso != container.iso_code:
            valid, error = ContainerService.validate_iso_code(new_iso)
            if not valid:
                return None, error
            existing = ContainerData.get_by_iso(new_iso)
            if existing and existing.id != container.id:
                return None, f"ISO code '{new_iso}' sudah digunakan kontainer lain"
            container.iso_code = new_iso

        # Validasi berat
        if 'weight_kg' in data:
            try:
                weight = float(data['weight_kg'])
                if weight <= 0:
                    return None, "Berat kontainer harus lebih dari 0 kg"
                container.weight_kg = weight
            except (ValueError, TypeError):
                return None, "Berat kontainer harus berupa angka"

        # Update field lainnya
        if 'container_type' in data:
            container.container_type = data['container_type'].upper()
        if 'size' in data:
            container.size = data['size'].upper()
            container.teu = 2 if container.size == '40FT' else 1
        if 'shipper' in data:
            container.shipper = data['shipper'].strip() or None
        if 'consignee' in data:
            container.consignee = data['consignee'].strip() or None
        if 'cargo_desc' in data:
            container.cargo_desc = data['cargo_desc'].strip() or None
        if 'seal_number' in data:
            container.seal_number = data['seal_number'].strip() or None
        if 'notes' in data:
            container.notes = data['notes'].strip() or None

        container.updated_at = datetime.utcnow()

        try:
            if user_id:
                new_values = {
                    'iso_code': container.iso_code,
                    'container_type': container.container_type,
                    'size': container.size,
                    'weight_kg': float(container.weight_kg),
                    'shipper': container.shipper,
                    'consignee': container.consignee,
                }
                AuditData.log(
                    user_id=user_id,
                    action='UPDATE',
                    table_name='containers',
                    record_id=container.id,
                    old_values=old_values,
                    new_values=new_values,
                )

            db.session.commit()
            return container, None

        except Exception as e:
            db.session.rollback()
            return None, f"Gagal mengupdate kontainer: {str(e)}"

    @staticmethod
    def validate_and_set_status(container, new_status):
        """
        Validasi transisi status dan set status baru tanpa commit.
        Caller bertanggung jawab atas commit.
        Return (success, error_message)
        """
        current_status = container.status
        allowed = VALID_TRANSITIONS.get(current_status, [])

        if new_status not in allowed:
            return False, (
                f"Transisi status tidak valid: {current_status} → {new_status}. "
                f"Status yang diizinkan dari '{current_status}': {allowed if allowed else 'tidak ada (status final)'}"
            )

        container.status = new_status
        container.updated_at = datetime.utcnow()
        return True, None

    @staticmethod
    def change_status(container, new_status, user_id=None):
        """
        Ubah status kontainer dengan validasi transisi yang valid.
        Return (success, error_message)
        """
        current_status = container.status
        allowed = VALID_TRANSITIONS.get(current_status, [])

        if new_status not in allowed:
            return False, (
                f"Transisi status tidak valid: {current_status} → {new_status}. "
                f"Status yang diizinkan dari '{current_status}': {allowed if allowed else 'tidak ada (status final)'}"
            )

        old_status = container.status
        container.status = new_status
        container.updated_at = datetime.utcnow()

        try:
            if user_id:
                AuditData.log(
                    user_id=user_id,
                    action='UPDATE',
                    table_name='containers',
                    record_id=container.id,
                    old_values={'status': old_status},
                    new_values={'status': new_status},
                )

            db.session.commit()
            return True, None

        except Exception as e:
            db.session.rollback()
            return False, f"Gagal mengubah status: {str(e)}"
