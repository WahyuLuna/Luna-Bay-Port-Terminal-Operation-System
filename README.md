# Luna Bay Port — Terminal Operating System (TOS)

Sistem operasi terminal pelabuhan berbasis web untuk manajemen kontainer, vessel, yard, dan operasi bongkar muat (gate-in, gate-out, loading, discharging, yard move). Dilengkapi dengan analytics dashboard, laporan PDF/Excel, ML forecasting, dan audit trail lengkap.

**Fitur AI Automation On-Going**

---

## Daftar Isi

- [Teknologi](#teknologi)
- [Persyaratan](#persyaratan)
- [Instalasi](#instalasi)
- [Environment Variables](#environment-variables)
- [Menjalankan Aplikasi](#menjalankan-aplikasi)
- [Seed Data Demo](#seed-data-demo)
- [Scheduled Tasks](#scheduled-tasks)
- [Menjalankan Tests](#menjalankan-tests)
- [Struktur Role & Akses](#struktur-role--akses)
- [Peta Struktur Proyek](#peta-struktur-proyek)
- [Arsitektur Aplikasi](#arsitektur-aplikasi)
- [Model Database](#model-database)
- [Alur Operasi Kontainer](#alur-operasi-kontainer)
- [URL Routes](#url-routes)

---

## Teknologi

| Kategori | Library |
|----------|---------|
| Web Framework | Flask 3.1 |
| ORM | Flask-SQLAlchemy + Flask-Migrate |
| Auth | Flask-Login + Werkzeug |
| Form Security | Flask-WTF (CSRF) |
| Rate Limiting | Flask-Limiter |
| HTTPS/Security Headers | Flask-Talisman |
| Caching | Flask-Caching |
| Database | MySQL 8.0 (prod) / SQLite (testing) |
| Report Generation | ReportLab (PDF) + OpenPyXL (Excel) |
| ML Forecasting | statsmodels ARIMA + scikit-learn |
| Data Processing | pandas + numpy |
| Task Scheduler | APScheduler |
| Testing | pytest + pytest-flask |

---

## Persyaratan

- Python 3.12+
- MySQL 8.0+
- pip

---

## Instalasi

```bash
# 1. Clone / buka folder proyek
cd "Luna bay port"

# 2. Install semua dependency
pip install -r requirements.txt

# 3. Setup environment
cp .env.example .env
# Edit .env — isi SECRET_KEY dan DATABASE_URI

# 4. Buat database MySQL
mysql -u root -p -e "CREATE DATABASE luna_bay_tos CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"

# 5. Jalankan migrasi schema
flask db upgrade

# 6. (Opsional) Isi data demo
python seed_data.py

# 7. Jalankan aplikasi
python run.py
```

Aplikasi akan berjalan di `http://localhost:5000`

---

## Environment Variables

Salin `.env.example` ke `.env` dan isi nilai-nilainya:

```env
# Secret key untuk session & CSRF (WAJIB — generate dengan perintah di bawah)
SECRET_KEY=

# Cara generate SECRET_KEY:
# python -c "import secrets; print(secrets.token_hex(32))"

# Database MySQL
DATABASE_URI=mysql+pymysql://user:password@localhost/luna_bay_tos

# Flask environment
FLASK_ENV=development
FLASK_DEBUG=true

# Cache backend (production: ubah ke RedisCache)
CACHE_TYPE=SimpleCache
REDIS_URL=redis://localhost:6379/0
```

> **Catatan Production:** `SECRET_KEY` dan `DATABASE_URI` wajib ada. Aplikasi akan exit dengan error jika tidak tersedia saat `config_name='production'`.

---

## Menjalankan Aplikasi

```bash
# Development
python run.py

# Atau via Flask CLI
flask run

# Production (contoh dengan gunicorn)
gunicorn "app:create_app('production')" -w 4 -b 0.0.0.0:8000
```

---

## Seed Data Demo

Script `seed_data.py` mengisi database dengan data demo lengkap:
- User dengan semua role (SA, DE, DA, OP, DR)
- Yard blocks (General + Reefer) beserta semua slot
- 5 vessel dengan berbagai status
- Kontainer dengan operasi lengkap (gate-in, loading, discharging, yard move)

```bash
python seed_data.py
```

**Akun demo yang dibuat:**

| Username | Password | Role |
|----------|----------|------|
| `admin` | `Admin123!` | Super Admin |
| `dataentry` | `Entry123!` | Data Entry |
| `analyst` | `Analyst123!` | Data Analyst |
| `operator` | `Operator123!` | Operator |
| `direktur` | `Direktur123!` | Direktur |

---

## Scheduled Tasks

`scheduled_tasks.py` menjalankan CSV export otomatis setiap 6 jam menggunakan APScheduler. File CSV disimpan di folder `data/` dan digunakan sebagai sumber data ML forecasting.

```bash
# Jalankan scheduler standalone
python scheduled_tasks.py
```

File yang dihasilkan:
- `data/containers.csv` — data semua kontainer
- `data/operations.csv` — histori semua operasi
- `data/vessels.csv` — jadwal vessel
- `data/yard_occupancy.csv` — snapshot occupancy yard
- `data/analytics_summary.csv` — ringkasan KPI harian

---

## Menjalankan Tests

```bash
# Semua test
pytest tests/ -v

# Hanya unit test
pytest tests/unit/ -v

# Hanya integration test
pytest tests/integration/ -v

# Dengan coverage report
pytest tests/ --cov=app --cov-report=term-missing
```

**Status saat ini: 42 tests, semua passing.**

---

## Struktur Role & Akses

| Role | Kode | Akses |
|------|------|-------|
| Super Admin | `SA` | Semua fitur + manajemen user + admin tools |
| Data Entry | `DE` | Input kontainer, operasi gate-in/out, loading, discharging |
| Data Analyst | `DA` | Dashboard analytics, vessel management, laporan |
| Operator | `OP` | Work orders — menyelesaikan operasi yang pending |
| Direktur | `DR` | Dashboard, vessel, laporan — read only |

---

## Peta Struktur Proyek

```
Luna bay port/
│
├── run.py                          # Entry point — jalankan Flask app
├── seed_data.py                    # Isi database dengan data demo
├── scheduled_tasks.py              # Scheduler APScheduler (CSV export tiap 6 jam)
├── requirements.txt                # Semua Python dependencies
├── .env                            # Konfigurasi environment (tidak di-commit)
├── .env.example                    # Template environment variables
├── README.md                       # Dokumentasi ini
│
├── app/                            # Package utama aplikasi Flask
│   ├── __init__.py                 # Factory function create_app()
│   ├── config.py                   # DevelopmentConfig, ProductionConfig, TestingConfig
│   ├── extensions.py               # Inisialisasi extension: db, login, limiter, cache, dll
│   │
│   ├── models/                     # SQLAlchemy ORM models (definisi tabel database)
│   │   ├── user.py                 # Model User — auth, role, password hash
│   │   ├── container.py            # Model Container — ISO code, status, posisi yard
│   │   ├── vessel.py               # Model Vessel — jadwal kapal, counter operasi
│   │   ├── operation.py            # Model Operation — log setiap aktivitas operasional
│   │   ├── yard.py                 # Model Block + YardSlot — grid posisi yard
│   │   ├── document.py             # Model Document — file upload per kontainer
│   │   └── audit.py                # Model AuditLog — jejak semua perubahan data
│   │
│   ├── services/                   # Business logic layer
│   │   ├── auth_service.py         # AuthService — autentikasi, buat user, validasi password
│   │   ├── container_service.py    # ContainerService — validasi ISO, state machine status
│   │   ├── operation_service.py    # OperationService — gate-in, gate-out, loading, discharging, yard move
│   │   ├── yard_service.py         # YardService — validasi penempatan, place/release slot, konsistensi
│   │   ├── document_service.py     # DocumentService — upload, download, path traversal guard
│   │   ├── report_service.py       # ReportService — generate laporan PDF dan Excel
│   │   ├── csv_export_service.py   # CsvExportService — export data ke CSV untuk ML
│   │   └── ml_service.py          # ML Service — ARIMA forecasting dari CSV data
│   │
│   ├── data_manager/               # Data access layer (query database)
│   │   ├── base.py                 # BaseDataManager — helper paginate, to_dict, commit
│   │   ├── container_data.py       # Query container (by ISO, by status, pagination)
│   │   ├── vessel_data.py          # Query vessel (create, update status, get active)
│   │   ├── operation_data.py       # Query operations (pending, recent, by container)
│   │   ├── yard_data.py            # Query block & slot (get slot, occupancy, blok aktif)
│   │   ├── audit_data.py           # Query & tulis audit log (flush, bukan commit)
│   │   ├── analytics_data.py       # Query analytics (KPI harian, trend, dwell time)
│   │   ├── report_data.py          # Query data untuk pembuatan laporan
│   │   └── export_data.py          # Query data untuk CSV export
│   │
│   ├── routes/                     # Blueprint routes (HTTP handler)
│   │   ├── auth.py                 # /login, /logout — dengan rate limit 10/menit
│   │   ├── dashboard.py            # / — dashboard utama, gate-in today, loading progress
│   │   ├── container.py            # /containers — list, detail, edit, hapus kontainer
│   │   ├── operation.py            # /operations — gate-in, gate-out, loading, discharging, yard-move
│   │   ├── operator.py             # /operator/work-orders — antrian & penyelesaian work order
│   │   ├── vessel.py               # /vessels — jadwal kapal, tambah, edit, update status
│   │   ├── yard.py                 # /yard — tampilan grid yard, detail blok
│   │   ├── document.py             # /documents — upload, download, hapus dokumen
│   │   ├── report.py               # /reports — generate & download laporan PDF/Excel
│   │   ├── admin.py                # /admin — manajemen user, audit log, yard verify
│   │   └── ml.py                   # /ml/predict — prediksi throughput dengan ARIMA
│   │
│   ├── templates/                  # Jinja2 HTML templates
│   │   ├── base.html               # Layout utama (navbar, sidebar, flash messages)
│   │   ├── auth/login.html         # Halaman login
│   │   ├── dashboard/              # Template dashboard (main, gate-in, loading, ml_predict)
│   │   ├── container/              # Template kontainer (list, detail, form)
│   │   ├── operation/              # Template operasi (gate_in, gate_out, loading, discharging, yard_move)
│   │   ├── operator/               # Template work order (list, detail)
│   │   ├── vessel/                 # Template vessel (schedule, detail, form)
│   │   ├── yard/                   # Template yard (overview grid, block detail)
│   │   ├── document/               # Template dokumen (list, upload)
│   │   ├── report/                 # Template laporan (generator, history)
│   │   ├── admin/                  # Template admin (user list, user form, audit log, yard verify)
│   │   └── error/                  # Halaman error (403, 404)
│   │
│   └── static/                     # Aset statis
│       ├── css/main.css            # Stylesheet utama
│       ├── js/main.js              # JavaScript umum
│       ├── js/charts.js            # Chart.js rendering untuk analytics
│       ├── js/yard_grid.js         # Visualisasi interaktif grid yard
│       ├── js/ml_predict.js        # AJAX handler untuk prediksi ML
│       ├── icons/                  # Icon assets
│       └── uploads/                # Folder upload dokumen kontainer
│
├── tests/                          # Test suite
│   ├── conftest.py                 # Fixtures: app, session rollback, client, sample users
│   ├── unit/
│   │   ├── test_container_service.py  # Test ISO validation, state machine, validate_and_set_status
│   │   ├── test_auth_service.py       # Test authenticate, create_user, is_safe_url
│   │   └── test_document_service.py   # Test allowed extensions, path traversal guard
│   └── integration/
│       └── test_auth_routes.py        # Test login page, login flow, unauthorized access
│
├── migrations/                     # Flask-Migrate — versi schema database
│
├── data/                           # CSV export (di-generate oleh scheduled_tasks.py)
│   ├── containers.csv              # Export data kontainer
│   ├── operations.csv              # Export histori operasi
│   ├── vessels.csv                 # Export jadwal vessel
│   ├── yard_occupancy.csv          # Export occupancy yard
│   └── analytics_summary.csv       # Export ringkasan KPI harian
│
├── ml_models/                      # Model ML yang sudah di-train (file .pkl)
│   ├── arima_gate_in.pkl           # Model ARIMA untuk prediksi gate-in
│   └── meta_gate_in.json           # Metadata model (tanggal train, performa)
│
├── reports/                        # File laporan yang di-generate (PDF/Excel)
│
└── Random/inspection/              # Dokumen Rudit & inspeksi kode (7 sesi)
    ├── inspection_1.md             # Audit keamanan & arsitektur awal
    ├── inspection_2.md             # Audit model, service, data manager
    ├── inspection_3.md             # Audit routes & template
    ├── inspection_4.md             # Bug hunting & edge cases
    ├── inspection_5.md             # Audit performa database & query
    ├── inspection_6.md             # Audit testing & dokumentasi API
    └── inspection_7.md             # Backlog semua temuan belum diperbaiki
```

---
    
## Arsitektur Aplikasi

Aplikasi menggunakan **Layered Architecture** dengan pemisahan tanggung jawab yang jelas:

```
Browser / HTTP Request
        │
   Routes (Blueprint)          ← validasi input, flash message, redirect
        │
   Services                    ← business logic, validasi domain, state machine
        │
   Data Manager                ← query database, pagination, filter
        │
   Models (SQLAlchemy)         ← definisi tabel, relasi, computed property
        │
   Database (MySQL)
```

**Prinsip kunci:**
- **Services** tidak boleh akses template atau request object
- **Data Manager** tidak boleh mengandung business logic
- **Models** hanya properti computed, tidak ada query kompleks di dalamnya
- **AuditData.log()** selalu dipanggil sebelum `db.session.commit()` agar atomik

---

## Model Database

| Tabel | Model | Keterangan |
|-------|-------|------------|
| `users` | `User` | Akun pengguna dengan role-based access |
| `containers` | `Container` | Data kontainer + status + posisi yard |
| `vessels` | `Vessel` | Jadwal kapal, status, counter operasi |
| `operations` | `Operation` | Log setiap operasi (gate-in/out, loading, dll) |
| `blocks` | `Block` | Blok yard (General/Reefer), dimensi |
| `yard_slots` | `YardSlot` | Setiap slot di yard (is_occupied, container_id) |
| `documents` | `Document` | File upload terkait kontainer |
| `audit_logs` | `AuditLog` | Jejak semua perubahan data (siapa, apa, kapan) |

---

## Alur Operasi Kontainer

Status kontainer mengikuti state machine yang ketat via `VALID_TRANSITIONS`:

```
         ┌─────────────────────────────┐
         │                             ▼
[GI] ──► [IY] ──► [LD] ──► (selesai)
          │  ▲─────┘
          │
          ├──► [DC] ──► (masuk dari kapal)
          │
          ├──► [YM]  (yard move — instant, kembali ke IY)
          │
          └──► [GO]  (gate out — status final)
```

| Kode | Status | Keterangan |
|------|--------|------------|
| `GI` | Gate In | Kontainer baru registrasi, belum masuk yard |
| `IY` | In Yard | Kontainer berada di dalam yard |
| `LD` | Loading | Sedang/sudah dimuat ke kapal |
| `DC` | Discharging | Masuk dari kapal, menuju slot yard |
| `YM` | Yard Move | Status transisi saat pindah (tidak digunakan operasional — move bersifat instant) |
| `GO` | Gate Out | Sudah keluar dari pelabuhan (status final) |

---

## URL Routes

### Auth
| Method | URL | Akses | Keterangan |
|--------|-----|-------|------------|
| GET/POST | `/login` | Publik | Login (rate limit: 10 POST/menit) |
| GET | `/logout` | Login | Logout |

### Dashboard
| Method | URL | Akses | Keterangan |
|--------|-----|-------|------------|
| GET | `/` | SA, DA, OP, DR | Dashboard utama — KPI & analytics |
| GET | `/dashboard/gate-in-today` | SA, DE, DA | Kontainer gate-in hari ini |
| GET | `/dashboard/loading` | SA, DA | Progress loading per vessel |
| GET | `/dashboard/discharging` | SA, DA | Progress discharging per vessel |

### Kontainer
| Method | URL | Akses | Keterangan |
|--------|-----|-------|------------|
| GET | `/containers` | SA, DE, DA, DR | List semua kontainer |
| GET | `/containers/<id>` | SA, DE, DA, DR | Detail kontainer |
| GET/POST | `/containers/<id>/edit` | SA, DE | Edit data kontainer |

### Operasi
| Method | URL | Akses | Keterangan |
|--------|-----|-------|------------|
| GET/POST | `/operations/gate-in` | SA, DE | Proses gate-in kontainer |
| GET/POST | `/operations/gate-out` | SA, DE | Proses gate-out kontainer |
| GET/POST | `/operations/loading` | SA, DE | Muat kontainer ke kapal |
| GET/POST | `/operations/discharging` | SA, DE | Bongkar kontainer dari kapal |
| GET/POST | `/operations/yard-move` | SA, DE | Pindahkan kontainer di dalam yard |

### Operator (Work Orders)
| Method | URL | Akses | Keterangan |
|--------|-----|-------|------------|
| GET | `/operator/work-orders` | SA, OP | Antrian work order |
| GET | `/operator/work-orders/<id>` | SA, OP | Detail work order |
| POST | `/operator/work-orders/<id>/complete` | SA, OP | Selesaikan work order |

### Vessel
| Method | URL | Akses | Keterangan |
|--------|-----|-------|------------|
| GET | `/vessels` | SA, DE, DA, DR | Jadwal vessel & timeline |
| GET/POST | `/vessels/new` | SA, DE, DA | Tambah vessel baru |
| GET | `/vessels/<id>` | SA, DE, DA, DR | Detail vessel |
| GET/POST | `/vessels/<id>/edit` | SA, DE, DA | Edit data vessel |
| POST | `/vessels/<id>/status` | SA, DE, DA | Update status vessel |

### Yard
| Method | URL | Akses | Keterangan |
|--------|-----|-------|------------|
| GET | `/yard` | SA, DE, DA, DR | Overview grid semua blok |
| GET | `/yard/<block_code>` | SA, DE, DA, DR | Detail grid satu blok |

### Dokumen
| Method | URL | Akses | Keterangan |
|--------|-----|-------|------------|
| GET | `/documents` | SA, DE, DA | List semua dokumen |
| GET/POST | `/documents/upload` | SA, DE | Upload dokumen kontainer |
| GET | `/documents/<id>/download` | SA, DE, DA | Download file |
| POST | `/documents/<id>/delete` | SA | Hapus dokumen |

### Laporan
| Method | URL | Akses | Keterangan |
|--------|-----|-------|------------|
| GET/POST | `/reports` | SA, DA, DR | Generate laporan PDF/Excel |
| GET | `/reports/history` | SA, DA, DR | Riwayat laporan yang dibuat |
| GET | `/reports/download/<filename>` | SA, DA, DR | Download laporan |

### ML Forecasting
| Method | URL | Akses | Keterangan |
|--------|-----|-------|------------|
| GET | `/ml/predict` | SA, DA, DR | Halaman prediksi throughput |
| POST | `/ml/predict/run` | SA, DA | Jalankan prediksi ARIMA |
| POST | `/ml/train` | SA, DA | Train ulang model |

### Admin
| Method | URL | Akses | Keterangan |
|--------|-----|-------|------------|
| GET | `/admin/audit-log` | SA | Riwayat semua perubahan data |
| GET | `/admin/users` | SA | Daftar user |
| GET/POST | `/admin/users/add` | SA | Tambah user baru |
| GET/POST | `/admin/users/<id>/edit` | SA | Edit user |
| POST | `/admin/users/<id>/toggle` | SA | Aktifkan/nonaktifkan user |
| GET | `/admin/yard/verify` | SA | Diagnostic konsistensi data yard |
