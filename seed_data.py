"""
Luna Bay Port TOS - Seed Data Script
Generates demo data: blocks, yard slots, users, vessels, containers, operations.
Usage: python seed_data.py
"""
import random
from datetime import datetime, timedelta
from app import create_app
from app.extensions import db
from app.models.user import User
from app.models.yard import Block, YardSlot
from app.models.vessel import Vessel
from app.models.container import Container
from app.models.operation import Operation
from app.models.audit import AuditLog
from app.models.document import Document

app = create_app('development')

# --- Config ---
OWNER_CODES = ['MSCU', 'HLCU', 'CMAU', 'EGLV', 'TCLU', 'MSKU', 'OOLU',
               'COSCU', 'YMLU', 'HDMU', 'APLU', 'SUDU', 'KKLU', 'WHLC']
SHIPPERS = ['PT Pelabuhan Nusantara', 'Maersk Line Indonesia', 'Evergreen Shipping',
            'COSCO Indonesia', 'Yang Ming Transport', 'PT Freight Solutions',
            'Pacific Container Lines', 'PT Global Logistics', 'Ocean Network Express']
CONSIGNEES = ['PT Maju Bersama', 'CV Sejahtera', 'PT Sentosa Abadi', 'PT Karya Mandiri',
              'PT Bumi Perkasa', 'UD Jaya Makmur', 'PT Sinar Dunia', 'PT Indo Persada']
CARGO_DESCS = ['Electronic Parts', 'Textile & Garment', 'Automotive Parts', 'Food & Beverages',
               'Chemical Products', 'Machinery', 'Furniture', 'Paper Products',
               'Plastic Raw Material', 'Steel Coils', 'Frozen Seafood', 'Fresh Fruits']
VESSEL_NAMES = [
    ('MV Nusantara Express', 'Container Ship'),
    ('MV Java Carrier', 'Container Ship'),
    ('MV Pacific Star', 'Container Ship'),
    ('MV Borneo Tide', 'Container Ship'),
    ('MV Sulawesi Maersk', 'Container Ship'),
]


def clear_all():
    print("Clearing existing data...")
    # Nonaktifkan foreign key checks sementara agar bisa hapus semua tabel
    db.session.execute(db.text('SET FOREIGN_KEY_CHECKS = 0'))
    AuditLog.query.delete()
    Document.query.delete()
    Operation.query.delete()
    YardSlot.query.delete()
    Container.query.delete()
    Block.query.delete()
    Vessel.query.delete()
    User.query.delete()
    db.session.execute(db.text('SET FOREIGN_KEY_CHECKS = 1'))
    db.session.commit()


def seed_users():
    print("Seeding users...")
    users_data = [
        ('admin', 'admin@lunabay.com', 'admin123', 'Administrator', 'SA'),
        ('entry1', 'entry1@lunabay.com', 'entry123', 'Budi Santoso', 'DE'),
        ('entry2', 'entry2@lunabay.com', 'entry123', 'Siti Rahayu', 'DE'),
        ('analyst1', 'analyst1@lunabay.com', 'analyst123', 'Ahmad Wijaya', 'DA'),
        ('operator1', 'operator1@lunabay.com', 'oper123', 'Rudi Hartono', 'OP'),
        ('operator2', 'operator2@lunabay.com', 'oper123', 'Joko Priyanto', 'OP'),
        ('direktur', 'direktur@lunabay.com', 'dir123', 'Ir. Hendra Kusuma', 'DR'),
    ]
    for username, email, password, full_name, role in users_data:
        user = User(username=username, email=email, full_name=full_name, role=role)
        user.set_password(password)
        db.session.add(user)
    db.session.commit()
    print(f"  -> {len(users_data)} users created")


def seed_blocks():
    print("Seeding blocks...")
    blocks = []
    # 40 General blocks
    for i in range(1, 41):
        blocks.append(Block(
            block_code=f'A{i:02d}',
            block_type='GENERAL',
            total_slots=14,
            total_rows=6,
            max_tier=3,
            description=f'General Block A{i:02d}'
        ))
    # 5 Reefer blocks
    for i in range(1, 6):
        blocks.append(Block(
            block_code=f'R{i:02d}',
            block_type='REEFER',
            total_slots=14,
            total_rows=6,
            max_tier=3,
            description=f'Reefer Block R{i:02d}'
        ))
    db.session.add_all(blocks)
    db.session.commit()
    print(f"  -> {len(blocks)} blocks created")
    return blocks


def seed_yard_slots(blocks):
    print("Seeding yard slots (this may take a moment)...")
    count = 0
    for block in blocks:
        slots_batch = []
        for slot in range(1, block.total_slots + 1):
            for row in range(1, block.total_rows + 1):
                for tier in range(1, block.max_tier + 1):
                    slots_batch.append(YardSlot(
                        block_id=block.id,
                        slot_number=slot,
                        row_number=row,
                        tier_level=tier,
                        is_occupied=False
                    ))
        db.session.add_all(slots_batch)
        count += len(slots_batch)
    db.session.commit()
    print(f"  -> {count} yard slots created")


def seed_vessels():
    print("Seeding vessels...")
    now = datetime.utcnow()
    vessels = []
    statuses_schedule = [
        ('DEPARTED', -10, -7),
        ('BERTHING', -1, 2),
        ('SCHEDULED', 3, 7),
        ('SCHEDULED', 8, 14),
        ('ARRIVED', 0, 3),
    ]
    for i, (name, vtype) in enumerate(VESSEL_NAMES):
        status, eta_offset, etd_offset = statuses_schedule[i]
        eta = now + timedelta(days=eta_offset)
        etd = now + timedelta(days=etd_offset)
        v = Vessel(
            vessel_name=name,
            voyage_number=f'V{2026}{i+1:03d}',
            vessel_type=vtype,
            capacity_teu=random.randint(800, 3000),
            eta=eta,
            etd=etd,
            ata=eta if status in ('DEPARTED', 'BERTHING', 'ARRIVED') else None,
            atd=etd if status == 'DEPARTED' else None,
            status=status,
            berth_number=f'B{random.randint(1,5)}' if status in ('BERTHING', 'DEPARTED', 'ARRIVED') else None,
            containers_to_load=random.randint(20, 80),
            containers_to_discharge=random.randint(20, 80),
        )
        vessels.append(v)
    db.session.add_all(vessels)
    db.session.commit()
    print(f"  -> {len(vessels)} vessels created")
    return vessels


def generate_iso_code():
    owner = random.choice(OWNER_CODES)
    digits = ''.join([str(random.randint(0, 9)) for _ in range(7)])
    return f"{owner}{digits}"


def seed_containers_and_operations(blocks, vessels):
    print("Seeding containers & operations...")
    now = datetime.utcnow()
    users = User.query.all()
    de_users = [u for u in users if u.role == 'DE']
    op_users = [u for u in users if u.role == 'OP']

    general_blocks = [b for b in blocks if b.block_type == 'GENERAL']
    reefer_blocks = [b for b in blocks if b.block_type == 'REEFER']

    used_iso_codes = set()
    containers_created = 0
    operations_created = 0

    def unique_iso():
        while True:
            code = generate_iso_code()
            if code not in used_iso_codes:
                used_iso_codes.add(code)
                return code

    def place_container(container, block):
        """Find an available tier-1 slot and place the container."""
        for slot_num in range(1, block.total_slots + 1):
            if container.size == '40FT' and slot_num % 2 == 0:
                continue
            for row_num in range(1, block.total_rows + 1):
                slot = YardSlot.query.filter_by(
                    block_id=block.id,
                    slot_number=slot_num,
                    row_number=row_num,
                    tier_level=1,
                    is_occupied=False
                ).first()
                if slot:
                    if container.size == '40FT':
                        slot2 = YardSlot.query.filter_by(
                            block_id=block.id,
                            slot_number=slot_num + 1,
                            row_number=row_num,
                            tier_level=1,
                            is_occupied=False
                        ).first()
                        if not slot2:
                            continue
                        slot2.is_occupied = True
                        slot2.container_id = container.id
                        slot2.occupied_at = now

                    slot.is_occupied = True
                    slot.container_id = container.id
                    slot.occupied_at = now

                    container.current_block = block.block_code
                    container.current_slot = slot_num
                    container.current_row = row_num
                    container.current_tier = 1
                    return True
        return False

    # --- IN_YARD containers (bulk of demo) ---
    for _ in range(100):
        is_reefer = random.random() < 0.15
        is_40ft = random.random() < 0.4
        c_type = 'REEFER' if is_reefer else 'DRY'
        c_size = '40FT' if is_40ft else '20FT'
        weight = random.randint(5000, 30000)
        gate_in = now - timedelta(days=random.randint(1, 10), hours=random.randint(0, 23))

        c = Container(
            iso_code=unique_iso(),
            container_type=c_type,
            size=c_size,
            weight_kg=weight,
            teu=2 if is_40ft else 1,
            shipper=random.choice(SHIPPERS),
            consignee=random.choice(CONSIGNEES),
            cargo_desc=random.choice(CARGO_DESCS),
            seal_number=f'SL{random.randint(100000,999999)}',
            status='IY',
            gate_in_time=gate_in,
            vessel_id=random.choice(vessels).id if random.random() < 0.3 else None,
            created_by=random.choice(de_users).id,
        )
        db.session.add(c)
        db.session.flush()  # get c.id

        target_blocks = reefer_blocks if is_reefer else general_blocks
        block = random.choice(target_blocks)
        placed = place_container(c, block)
        if not placed:
            # try other blocks
            for b in target_blocks:
                if place_container(c, b):
                    placed = True
                    break

        if placed:
            op = Operation(
                container_id=c.id,
                operation_type='GATE_IN',
                to_block=c.current_block,
                to_slot=c.current_slot,
                to_row=c.current_row,
                to_tier=c.current_tier,
                performed_by=random.choice(de_users).id,
                operator_id=random.choice(op_users).id,
                status='COMPLETED',
                completed_at=gate_in,
                created_at=gate_in,
            )
            db.session.add(op)
            operations_created += 1
        containers_created += 1

    # --- GATE_IN (recent, not yet placed logic - just status GI) ---
    for _ in range(15):
        is_reefer = random.random() < 0.1
        is_40ft = random.random() < 0.35
        gate_in = now - timedelta(hours=random.randint(0, 6))
        c = Container(
            iso_code=unique_iso(),
            container_type='REEFER' if is_reefer else 'DRY',
            size='40FT' if is_40ft else '20FT',
            weight_kg=random.randint(5000, 28000),
            teu=2 if is_40ft else 1,
            shipper=random.choice(SHIPPERS),
            consignee=random.choice(CONSIGNEES),
            cargo_desc=random.choice(CARGO_DESCS),
            seal_number=f'SL{random.randint(100000,999999)}',
            status='GI',
            gate_in_time=gate_in,
            created_by=random.choice(de_users).id,
        )
        db.session.add(c)
        containers_created += 1

    # --- GATE_OUT (historical) ---
    for _ in range(40):
        is_40ft = random.random() < 0.4
        gate_in = now - timedelta(days=random.randint(15, 60))
        gate_out = gate_in + timedelta(days=random.randint(2, 14))
        c = Container(
            iso_code=unique_iso(),
            container_type='DRY',
            size='40FT' if is_40ft else '20FT',
            weight_kg=random.randint(5000, 28000),
            teu=2 if is_40ft else 1,
            shipper=random.choice(SHIPPERS),
            consignee=random.choice(CONSIGNEES),
            cargo_desc=random.choice(CARGO_DESCS),
            status='GO',
            gate_in_time=gate_in,
            gate_out_time=gate_out,
            created_by=random.choice(de_users).id,
        )
        c.calculate_dwell_time()
        db.session.add(c)
        db.session.flush()

        # gate-in operation
        db.session.add(Operation(
            container_id=c.id, operation_type='GATE_IN',
            to_block=f'A{random.randint(1,40):02d}', to_slot=random.randint(1,14),
            to_row=random.randint(1,6), to_tier=1,
            performed_by=random.choice(de_users).id,
            status='COMPLETED', completed_at=gate_in, created_at=gate_in
        ))
        # gate-out operation
        db.session.add(Operation(
            container_id=c.id, operation_type='GATE_OUT',
            from_block=f'A{random.randint(1,40):02d}', from_slot=random.randint(1,14),
            from_row=random.randint(1,6), from_tier=1,
            performed_by=random.choice(de_users).id,
            status='COMPLETED', completed_at=gate_out, created_at=gate_out
        ))
        containers_created += 1
        operations_created += 2

    # --- LOADING containers ---
    for _ in range(10):
        c = Container(
            iso_code=unique_iso(),
            container_type='DRY',
            size='20FT' if random.random() < 0.6 else '40FT',
            weight_kg=random.randint(8000, 25000),
            teu=1,
            shipper=random.choice(SHIPPERS),
            consignee=random.choice(CONSIGNEES),
            status='LD',
            vessel_id=random.choice(vessels).id,
            gate_in_time=now - timedelta(days=random.randint(3, 8)),
            created_by=random.choice(de_users).id,
        )
        db.session.add(c)
        containers_created += 1

    db.session.commit()
    print(f"  -> {containers_created} containers created")
    print(f"  -> {operations_created} operations created")


def run_seed():
    with app.app_context():
        print("=" * 50)
        print("LUNA BAY PORT TOS - Seeding Database")
        print("=" * 50)

        # Create all tables
        db.create_all()

        clear_all()
        seed_users()
        blocks = seed_blocks()
        seed_yard_slots(blocks)
        vessels = seed_vessels()
        seed_containers_and_operations(blocks, vessels)

        print("=" * 50)
        print("Seeding complete!")
        print("=" * 50)
        print("\nDefault login credentials:")
        print("  admin / admin123     (Super Admin)")
        print("  entry1 / entry123    (Data Entry)")
        print("  analyst1 / analyst123 (Data Analyst)")
        print("  operator1 / oper123  (Operator)")
        print("  direktur / dir123    (Direktur)")


if __name__ == '__main__':
    run_seed()
