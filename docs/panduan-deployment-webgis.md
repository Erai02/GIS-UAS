# Panduan Deployment Publik WebGIS Kecamatan Klojen (Tahap 16)

> **Status Deployment Publik Aktual:** **BELUM DIDEPLOY KE SERVER PUBLIK** (belum tersedia kredensial hosting cloud yang diotorisasi ketua kelompok). Aplikasi berjalan terverifikasi pada `http://127.0.0.1:3000` (lokal) dan seluruh paket produksi (`submission/webgis-public-deploy/`, `web/Dockerfile`, `web/render.yaml`, `web/.env.production.example`, serta dump PostGIS *allowlist* publik) telah disiapkan dan diaudit. **Tidak ada URL publik fiktif yang dicantumkan.**

---

## 1. Pemisahan Konfigurasi Development vs Production (SSL Aman)

| Aspek | Development (Lokal) | Production (Cloud Hosting) |
|---|---|---|
| Koneksi DB | `PGHOST=127.0.0.1`, `PGPORT=5432`, `PGDATABASE=uas_gis_klojen`, `PGUSER=klojen_app` | `DATABASE_URL=postgres://<user>:<pass>@<host>:5432/<db>` |
| Keamanan SSL (`web/db.cjs`) | `ssl: false` otomatis untuk `127.0.0.1`/`localhost` | **Default `rejectUnauthorized: true`** (`PGSSL=verify-full`), mendukung sertifikat CA via `PGSSLROOTCERT` (path file) atau `PGSSL_CA` (PEM inline). Tidak menggunakan `rejectUnauthorized: false` sebagai default produksi! |
| Path Artefak Analisis | Fallback otomatis ke root workspace lokal | `WEBGIS_DATA_ROOT=./public-data` (tanpa ketergantungan path `D:\Project\GIS`) |
| Dump Database | Backup penuh privat (untuk dosen/penelitian lokal) | **HANYA** dump *allowlist* publik (`webgis_public_*.dump` — ZERO survei individu, ZERO catatan bebas, `masukan_masyarakat` skema kosong) |

---

## 2. Langkah Deployment ke Cloud Hosting (Render / Railway / VPS + Neon / Supabase PostGIS)

### Langkah 1 — Siapkan Database PostgreSQL + PostGIS Publik
1. Buat instance PostgreSQL (versi ≥ 15) pada penyedia yang mendukung ekstensi **PostGIS** (misalnya Supabase, Neon, Railway, atau VPS Ubuntu).
2. Aktifkan ekstensi PostGIS dan buat schema `gis`:
   ```sql
   CREATE EXTENSION IF NOT EXISTS postgis;
   CREATE SCHEMA IF NOT EXISTS gis;
   ```
3. Impor **HANYA** dump publik yang sudah diaudit dari `submission/webgis-public-deploy/database/webgis_public_*.dump`:
   ```bash
   pg_restore --no-owner --no-acl -d "$DATABASE_URL" webgis_public_*.dump
   ```
4. Verifikasi tidak ada tabel privat yang masuk:
   ```sql
   SELECT table_name FROM information_schema.tables WHERE table_schema = 'gis' ORDER BY table_name;
   ```
   Pastikan tabel `survei_*`, `titik_survei`, `validasi_narasumber_15_lokasi`, dan `validasi_narasumber_ringkasan` **TIDAK ADA**, dan `SELECT COUNT(*) FROM gis.masukan_masyarakat;` bernilai `0`.

### Langkah 2 — Deploy Aplikasi Node.js (Docker / Render / Railway)
1. Gunakan paket mandiri `submission/webgis-public-deploy/` (sudah memuat `public-data/` berisi JSON manifest & grafik yang diizinkan, `Dockerfile`, `render.yaml`, dan `package-lock.json` — tanpa `.env`, tanpa `node_modules`, tanpa data privat).
2. Atur *Environment Variables* pada platform hosting (lihat `web/.env.production.example`):
   - `NODE_ENV=production`
   - `WEBGIS_HOST=0.0.0.0`
   - `PORT=3000` (atau port otomatis dari platform)
   - `DATABASE_URL=<connection string PostGIS publik>`
   - `PGSSL=verify-full` (tambahkan `PGSSLROOTCERT` / `PGSSL_CA` bila provider menggunakan CA khusus)
   - `WEBGIS_DATA_ROOT=./public-data`
   - `WEBGIS_ADMIN_TOKEN=<token acak rahasia minimal 32 karakter>` (opsional untuk moderasi masukan)
3. Jalankan build & start: `npm ci --omit=dev && npm start` (atau bangun langsung via `Dockerfile`).

### Langkah 3 — Daftar Verifikasi Setelah Live HTTPS
Setelah URL HTTPS publik aktif, verifikasi:
- `GET https://<domain>/api/health` -> `ok: true`, `database_connected: true`, `postgis_version` tampil.
- `GET https://<domain>/api/statistics` -> statistik aktual tampil tanpa PII.
- `GET https://<domain>/.env` -> wajib `404` (tidak pernah disajikan).
- Buka halaman utama -> Beranda, Peta Interaktif (Esri tiles, Fit Klojen, filter AHP/Entropy/Sensitivitas/LISA, Kueri Radius), Lokasi Rekomendasi (15 kandidat), Analisis Penelitian, dan Formulir Masukan Masyarakat berfungsi tanpa galat konsol.
