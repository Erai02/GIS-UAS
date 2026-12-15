# Panduan Deployment WebGIS Kecamatan Klojen (Lokal, LAN, dan Publik)

Dokumen ini membedakan secara tegas antara status akses **Lokal (`localhost`)** yang telah berfungsi dan terverifikasi, **Jaringan Lokal (LAN)** untuk demo kelas, serta langkah **Deployment Publik** apabila ketua kelompok menyiapkan layanan hosting berotorisasi.

## 1. Status Akses Aktual Saat Ini
| Mode Akses | Status | Alamat / Keterangan |
|---|---|---|
| **Lokal (Localhost)** | **BERHASIL & TERVERIFIKASI** | `http://127.0.0.1:3000` / `http://localhost:3000` (API 8/8 pass + Browser E2E pass) |
| **Jaringan Lokal (LAN)** | **SIAP KONFIGURASI (Belum diuji lintas perangkat)** | Jalankan dengan `WEBGIS_HOST=0.0.0.0` pada jaringan Wi-Fi yang sama |
| **Deployment Publik (Internet)** | **BELUM DIDEPLOY** | Memerlukan penyedia hosting Node.js + PostgreSQL/PostGIS yang diotorisasi ketua kelompok |

## 2. Menjalankan pada Mode Lokal (Komputer Anggota Kelompok)
1. Pastikan PostgreSQL 17 + PostGIS 3.7 berjalan:
   ```powershell
   .\.venv\Scripts\python.exe database\local_cluster.py status
   # Jika belum aktif:
   .\.venv\Scripts\python.exe database\local_cluster.py start
   ```
2. Pastikan file `.env` lokal tersedia (salin dari `.env.example` dan isi kredensial database lokal `uas_gis_klojen` / `klojen_app`).
3. Jalankan server WebGIS:
   ```powershell
   .\RUN_WEBGIS.bat
   ```
   atau melalui npm:
   ```powershell
   cd web
   npm start
   ```
4. Buka `http://localhost:3000` di browser.

## 3. Mode Demonstrasi Jaringan Lokal (LAN)
Untuk mendemonstrasikan dari laptop lain atau ponsel di jaringan Wi-Fi yang sama:
```powershell
$env:WEBGIS_HOST='0.0.0.0'
$env:WEBGIS_PORT='3000'
.\RUN_WEBGIS.bat
```
Cek IP lokal dengan `ipconfig`, lalu akses `http://<IP_LOKAL_LAPTOP>:3000`. Jangan membuka port PostgreSQL `5432` ke jaringan publik/LAN.

## 4. Langkah Deployment Publik (Node.js + PostgreSQL/PostGIS)
Karena aplikasi memerlukan **Express.js backend** dan **PostgreSQL dengan ekstensi PostGIS**, layanan hosting statis murni (seperti GitHub Pages) **tidak cukup**. Opsi arsitektur yang kompatibel:
1. **Managed PostgreSQL + PostGIS** (misalnya Neon, Supabase, atau VPS PostgreSQL 17 + PostGIS 3):
   - Aktifkan ekstensi `CREATE EXTENSION IF NOT EXISTS postgis;`
   - Restore **hanya layer publik & hasil analisis** (bukan `survei_staging` / `survei_validasi_t41` yang mengandung data survei privat) atau buat role khusus read-only + `INSERT` pada `gis.masukan_masyarakat`.
   - Aktifkan koneksi TLS (`ssl: { rejectUnauthorized: true }`) bila host database berada di luar localhost.
2. **Hosting Node.js Backend** (misalnya Render, Railway, Fly.io, atau VPS dengan Nginx + HTTPS/Certbot):
   - Root direktori runtime: `web/` (tetapi pastikan folder artefak publik `data/processed/{weights,wp,spatial_stats,evaluation}` dan `evidence/tahap{7,8,9,10}` ikut terbawa dalam image/deploy — **JANGAN** menyertakan `data/raw/survey/`, foto, `.env`, atau `database/backup/`).
   - Setel environment variables pada platform hosting: `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`, `WEBGIS_HOST=0.0.0.0`, `PORT`, serta `WEBGIS_ADMIN_TOKEN` (minimal 32 karakter acak) apabila ingin mengaktifkan moderasi admin.
   - Sesuaikan guard `PGHOST === '127.0.0.1'` pada `web/db.cjs` agar menerima host database produksi yang terkonfigurasi dengan `ssl: true`.
3. **Verifikasi Pasca-Deployment:**
   - Cek `GET https://<domain>/api/health` -> pastikan `database_connected: true`.
   - Uji `GET https://<domain>/api/statistics`, filter peta, kueri radius, dan `POST /api/feedback`.
   - Pastikan `GET https://<domain>/.env` mengembalikan `404`.
   - Catat URL publik final untuk disertakan pada lembar pengumpulan UAS.
