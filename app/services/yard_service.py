from datetime import datetime
from app.extensions import db
from app.data_manager.yard_data import YardData
from app.data_manager.audit_data import AuditData


class YardService:

    @staticmethod
    def validate_placement(block_code, slot, row, tier, container, force_weight=False):
        """
        Validasi penempatan kontainer. Return (bool, list_of_errors, list_of_warnings).
        - errors: validasi gagal, tidak bisa dilanjutkan
        - warnings: peringatan yang bisa diabaikan oleh user (force_weight=True)
        Signature lama (2 return values) tetap kompatibel: caller yang tidak
        menggunakan warnings tidak terpengaruh karena tuple unpacking (bool, list).
        """
        errors = []
        warnings = []

        block = YardData.get_block_by_code(block_code)
        if not block:
            return False, [f"Blok '{block_code}' tidak ditemukan"], []

        # Validasi range koordinat
        if not (1 <= slot <= block.total_slots):
            errors.append(f"Slot {slot} di luar range (1-{block.total_slots})")
        if not (1 <= row <= block.total_rows):
            errors.append(f"Row {row} di luar range (1-{block.total_rows})")
        if not (1 <= tier <= block.max_tier):
            errors.append(f"Tier {tier} di luar range (1-{block.max_tier})")

        if errors:
            return False, errors, []

        # ATURAN 1: No Double Occupancy
        existing = YardData.get_slot(block.id, slot, row, tier)
        if existing and existing.is_occupied:
            errors.append(
                f"Posisi {block_code}-{slot:02d}-{row:02d}-{tier} sudah terisi "
                f"(container: {existing.container.iso_code if existing.container else 'unknown'})"
            )

        # ATURAN 2: No Floating Container
        if tier > 1:
            below = YardData.get_slot(block.id, slot, row, tier - 1)
            if not below or not below.is_occupied:
                errors.append(
                    f"Tidak bisa menempatkan di tier {tier}: "
                    f"tier {tier - 1} di bawahnya belum terisi (floating container)"
                )
            else:
                below_container = below.container if below else None
                if below_container:
                    size_order = {'20FT': 1, '40FT': 2}
                    top_size = size_order.get(container.size, 1)
                    bot_size = size_order.get(below_container.size, 1)

                    # ATURAN 3a: Ukuran — kontainer lebih panjang tidak boleh di atas yang lebih pendek
                    if top_size > bot_size:
                        errors.append(
                            f"Kontainer {container.size} tidak boleh ditumpuk di atas "
                            f"kontainer {below_container.size} ({below_container.iso_code}). "
                            f"Kontainer lebih panjang harus di tier lebih rendah."
                        )

                    # ATURAN 3b: Berat — ukuran sama tapi berat lebih besar = warning (bisa diabaikan)
                    elif top_size == bot_size and float(container.weight_kg) > float(below_container.weight_kg):
                        if not force_weight:
                            warnings.append(
                                f"Berat kontainer ({container.weight_kg} kg) melebihi berat "
                                f"kontainer di bawah ({below_container.weight_kg} kg). "
                                f"Disarankan kontainer lebih berat di tier lebih rendah."
                            )

        # ATURAN 4: Reefer Validation
        if container.is_reefer and block.block_type != 'REEFER':
            errors.append(
                f"Kontainer reefer hanya boleh ditempatkan di blok R01-R05 "
                f"(blok '{block_code}' adalah blok {block.block_type})"
            )

        # ATURAN 5: 40ft Slot Alignment
        if container.size == '40FT':
            if slot % 2 == 0:
                errors.append(
                    f"Kontainer 40ft harus mulai dari slot ganjil (1,3,5,...,13), "
                    f"slot {slot} adalah slot genap"
                )
            else:
                # Cek slot kedua (slot+1)
                if slot + 1 > block.total_slots:
                    errors.append(
                        f"Tidak ada slot {slot + 1} untuk pasangan kontainer 40ft "
                        f"(blok hanya memiliki {block.total_slots} slot)"
                    )
                else:
                    next_slot = YardData.get_slot(block.id, slot + 1, row, tier)
                    if next_slot and next_slot.is_occupied:
                        errors.append(
                            f"Slot {slot + 1} (pasangan 40ft) sudah terisi "
                            f"(container: {next_slot.container.iso_code if next_slot.container else 'unknown'})"
                        )

        has_error = len(errors) > 0 or (len(warnings) > 0 and not force_weight)
        return not has_error, errors, warnings

    @staticmethod
    def place_container(container, block_code, slot, row, tier):
        """
        Tempatkan kontainer setelah validasi berhasil.
        Update yard_slot dan container position.
        Return (success, error_message)
        """
        block = YardData.get_block_by_code(block_code)
        if not block:
            return False, f"Blok '{block_code}' tidak ditemukan"

        try:
            # Update slot utama
            main_slot = YardData.get_slot(block.id, slot, row, tier)
            if not main_slot:
                return False, f"Slot {block_code}-{slot:02d}-{row:02d}-{tier} tidak ditemukan di database"

            main_slot.container_id = container.id
            main_slot.is_occupied = True
            main_slot.occupied_at = datetime.utcnow()
            main_slot.released_at = None

            # Jika 40ft, update juga slot kedua (slot+1)
            if container.size == '40FT':
                pair_slot = YardData.get_slot(block.id, slot + 1, row, tier)
                if not pair_slot:
                    return False, f"Slot pasangan {block_code}-{slot+1:02d}-{row:02d}-{tier} tidak ditemukan"
                pair_slot.container_id = container.id
                pair_slot.is_occupied = True
                pair_slot.occupied_at = datetime.utcnow()
                pair_slot.released_at = None

            # Update posisi kontainer
            container.current_block = block_code
            container.current_slot = slot
            container.current_row = row
            container.current_tier = tier

            db.session.commit()
            return True, None

        except Exception as e:
            db.session.rollback()
            return False, f"Gagal menempatkan kontainer: {str(e)}"

    @staticmethod
    def release_slot(container):
        """
        Bebaskan slot saat kontainer dipindah atau gate-out.
        Validasi tidak ada kontainer di tier atas.
        Return (success, error_message)
        """
        if not container.current_block:
            return True, None  # Tidak ada slot yang perlu dibebaskan

        block = YardData.get_block_by_code(container.current_block)
        if not block:
            return False, f"Blok '{container.current_block}' tidak ditemukan"

        slot = container.current_slot
        row = container.current_row
        tier = container.current_tier

        # Validasi tidak ada kontainer di tier atas
        if tier < block.max_tier:
            above = YardData.get_slot(block.id, slot, row, tier + 1)
            if above and above.is_occupied:
                above_iso = above.container.iso_code if above.container else 'unknown'
                return False, (
                    f"Tidak bisa membebaskan slot: ada kontainer di tier {tier + 1} "
                    f"({above_iso}) yang akan melayang (floating)"
                )

        try:
            # Bebaskan slot utama
            main_slot = YardData.get_slot(block.id, slot, row, tier)
            if main_slot:
                main_slot.container_id = None
                main_slot.is_occupied = False
                main_slot.released_at = datetime.utcnow()

            # Jika 40ft, bebaskan juga slot kedua
            if container.size == '40FT':
                pair_slot = YardData.get_slot(block.id, slot + 1, row, tier)
                if pair_slot and pair_slot.is_occupied:
                    pair_slot.container_id = None
                    pair_slot.is_occupied = False
                    pair_slot.released_at = datetime.utcnow()

            # Reset posisi kontainer
            container.current_block = None
            container.current_slot = None
            container.current_row = None
            container.current_tier = None

            db.session.commit()
            return True, None

        except Exception as e:
            db.session.rollback()
            return False, f"Gagal membebaskan slot: {str(e)}"

    @staticmethod
    def find_available_slot(container):
        """
        Cari slot tersedia yang paling optimal untuk kontainer.
        Prioritas: tier rendah, blok tidak terlalu penuh, berat seimbang.
        Return (block_code, slot, row, tier) atau None jika tidak ada.
        """
        from app.models.yard import Block, YardSlot

        # Tentukan tipe blok yang diizinkan
        if container.is_reefer:
            allowed_block_types = ['REEFER']
        else:
            allowed_block_types = ['GENERAL', 'REEFER']

        # Ambil blok yang sesuai, urutkan dari yang paling kosong
        blocks = Block.query.filter(
            Block.block_type.in_(allowed_block_types),
            Block.is_active == True
        ).order_by(Block.block_code).all()

        # Urutkan blok dari occupancy terendah
        blocks_sorted = sorted(blocks, key=lambda b: b.occupancy_percent)

        for block in blocks_sorted:
            # Lewati blok yang sudah 100% penuh
            if block.occupancy_percent >= 100:
                continue

            # Cari slot di tier 1 dulu, lalu tier 2, lalu tier 3
            for tier in range(1, block.max_tier + 1):
                for row in range(1, block.total_rows + 1):
                    # Tentukan range slot berdasarkan ukuran
                    if container.size == '40FT':
                        # 40ft harus mulai slot ganjil
                        slot_candidates = range(1, block.total_slots, 2)
                    else:
                        slot_candidates = range(1, block.total_slots + 1)

                    for slot in slot_candidates:
                        valid, errors, _w = YardService.validate_placement(
                            block.block_code, slot, row, tier, container, force_weight=True
                        )
                        if valid:
                            return (block.block_code, slot, row, tier)

        return None

    @staticmethod
    def parse_position(position_str):
        """
        Parse string posisi format "BLOCK-SS-RR-T" menjadi tuple.
        Return (block_code, slot, row, tier) atau None jika format salah.
        """
        try:
            parts = position_str.strip().upper().split('-')
            if len(parts) == 4:
                block_code = parts[0]
                slot = int(parts[1])
                row = int(parts[2])
                tier = int(parts[3])
                return (block_code, slot, row, tier)
        except (ValueError, IndexError):
            pass
        return None

    @staticmethod
    def verify_yard_consistency():
        """
        Cek konsistensi data antara Container dan YardSlot.
        Return list of inconsistency descriptions.
        """
        from app.models.container import Container
        from app.models.yard import YardSlot
        inconsistent = []

        # Container klaim ada di yard tapi tidak ada slot yang occupied
        containers_in_yard = Container.query.filter(
            Container.current_block.isnot(None),
            Container.status.in_(['IY', 'GI', 'YM'])
        ).all()

        for c in containers_in_yard:
            slot = YardSlot.query.filter_by(container_id=c.id, is_occupied=True).first()
            if not slot:
                inconsistent.append(
                    f"Container {c.iso_code} klaim di {c.coordinate} "
                    "tapi tidak ada slot occupied yang sesuai"
                )

        # Slot occupied tapi container tidak ada atau tidak di yard
        orphan_slots = YardSlot.query.filter_by(is_occupied=True).filter(
            YardSlot.container_id.isnot(None)
        ).all()
        for s in orphan_slots:
            container = Container.query.get(s.container_id)
            if not container:
                inconsistent.append(
                    f"YardSlot (block_id={s.block_id}, slot={s.slot_number}, "
                    f"row={s.row_number}, tier={s.tier}) occupied untuk "
                    f"container_id={s.container_id} yang tidak ada di database"
                )
            elif container.current_block is None:
                inconsistent.append(
                    f"YardSlot occupied untuk container {container.iso_code} "
                    f"tapi container.current_block is None"
                )

        return inconsistent
