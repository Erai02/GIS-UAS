# Panduan Deployment Docker & Railway (Linux + Node.js + Python ML/GIS + PostGIS)

Dokumen ini menjelaskan arsitektur deployment penuh pada Linux Docker & Railway dari repository **GitHub Private** (`https://github.com/Erai02/GIS-UAS`, branch `main`), termasuk pemisahan ketat database WebGIS publik vs database penelitian privat, audit ukuran file (tanpa Git LFS pointer), serta endpoint backend ML & GIS.

---

## 1. Audit Ukuran File & Keputusan Tanpa Git LFS (Railway-Safe)
- **Total file yang ikut Git (setelah pembaruan `.gitignore` selektif):** `~1.080` berkas (`~301 MB` tidak terkompresi).
- **Ukuran file tunggal terbesar:** **`13,29 MB`** (`data/raw/population/BPS_Klojen_2026_20261215.pdf`), disusul **`9,00 MB`** (`data/processed/feature-stack/feature_stack_w5_10m.tif`).
- **Jumlah file ≥ 50 MB / ≥ 100 MB:** **`0`**.
- **Alasan tidak memakai Git LFS:** seluruh file jauh di bawah batas peringatan GitHub 50 MB dan batas keras 100 MB. Menyimpannya sebagai objek Git reguler menjamin **Railway menerima file biner asli** (`.joblib`, `.tif`, `.gpkg`, `.dump`) saat *build* tanpa risiko pointer teks LFS 130 byte yang sering gagal pada container build Railway.

---

## 2. Pemisahan Ketat Database Publik vs Database Penelitian Privat

| Aspek | Database WebGIS Publik (Railway) | Database Penelitian Privat (Lokal / Tim) |
|---|---|---|
| **Sumber dump** | `database/backup/webgis_public_latest.dump` | `database/backup/uas_gis_klojen_full_portable.dump` |
| **Isi tabel** | Allowlist 23 tabel publik/agregat + skema kosong `gis.masukan_masyarakat` | Seluruh schema `gis` termasuk `survei_staging`, `titik_survei`, `survei_validasi_t41` |
| **PII / Foto / NIM** | **ZERO** (diaudit otomatis oleh `init_railway_public_db.py`) | Privat hanya untuk anggota kelompok berwenang |
| **Skrip restore** | `python3 /app/database/init_railway_public_db.py` (idempotent) | `SETUP_PROJECT.bat` / `database/setup_db.py` |
| **Masuk image Docker?** | Ya (hanya `webgis_public_latest.dump`) | **TIDAK** (diblokir di `.dockerignore`) |

Seluruh folder sensitif (`data/raw/`, `data/processed/survey/`, `data/processed/ahp/`, `individual/`, `database/backup/uas_gis_klojen_full_portable.*`, `.env`, `.venv`, `data/local-pg`) diblokir dari *build context* Docker melalui `.dockerignore` sehingga tidak pernah ada PII di dalam container produksi Railway.

---

## 3. Langkah Deployment ke Railway

1. **Pastikan repository GitHub berstatus `Private`** sebelum mendorong folder `data/raw/survey/`, `data/processed/survey/`, `data/raw/ahp/`, dan `individual/`.
2. **Buat proyek baru di Railway** → tambahkan layanan **PostGIS / PostgreSQL** (pilih template **PostGIS**, misalnya `postgis/postgis:17-3.5` atau layanan Postgres Railway yang mendukung `CREATE EXTENSION postgis`).
3. **Tambahkan layanan Web Service** dari GitHub repo `Erai02/GIS-UAS` (branch `main`). Railway otomatis membaca `railway.json` dan membangun `Dockerfile` multi-runtime (Node.js 22 + Python 3.11 + `requirements-lock.txt` + `postgresql-client`).
4. **Atur Environment Variables pada Web Service Railway:**
   - `DATABASE_URL` = `${{PostGIS.DATABASE_URL}}` *(referensi ke service PostGIS publik)*
   - `AUTO_INIT_PUBLIC_DB` = `true` *(idempotent: memulihkan `webgis_public_latest.dump` otomatis hanya saat schema `gis` belum ada; setelah berjalan, boleh diubah ke `false`)*
   - `PGSSL` = `require` *(atau `verify-full` + `PGSSL_CA` sesuai konfigurasi TLS database)*
   - `WEBGIS_ADMIN_TOKEN` = `<token-acak-panjang-minimal-32-karakter>` *(melindungi `/api/admin/feedback` & `/api/compute/ml/retrain`)*
   - `NODE_ENV` = `production`
   - `WEBGIS_HOST` = `0.0.0.0`
   - *(Jangan menimpa `PORT` secara manual — Railway menyuntikkan `PORT` otomatis dan `web/server.cjs` memprioritaskan `process.env.PORT`.)*
5. **Verifikasi pasca-deploy:**
   - `GET https://<domain-railway>/api/health` → `{"ok": true, "database_connected": true}`
   - `GET https://<domain-railway>/api/compute/status` → RF & SVM baseline `ready: true`, feature stack 16 & criteria C1–C5 `ready: true`

---

## 4. Endpoint Backend ML & GIS (Baseline Selalu Terlindungi)
- `GET /api/compute/status` — Status runtime Python/Node, SHA-256 model baseline RF & SVM, dan ketersediaan raster.
- `POST /api/compute/ml/predict` — Prediksi tutupan lahan real-time memakai baseline RF & SVM dari koordinat `{ "lat": -7.96827, "lon": 112.631478, "model": "both" }` atau 16 fitur eksplisit.
- `POST /api/compute/gis/wp-simulate` — Simulasi Weighted Product nyata pada seluruh **87.421 piksel 10 m** secara *in-memory* (`{ "weights": { "C1": 0.30, "C2": 0.15, "C3": 0.25, "C4": 0.15, "C5": 0.15 } }`) beserta perbandingan perubahan kelas & peringkat 15 kandidat.
- `POST /api/compute/ml/retrain` *(wajib header `Authorization: Bearer <WEBGIS_ADMIN_TOKEN>`)* — Pelatihan ulang 5-fold Spatial Block CV RF/SVM ke direktori terisolasi `/tmp/gis_retrained/<run_id>/` tanpa menyentuh model baseline penelitian.
