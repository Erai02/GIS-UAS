# Panduan Kolaborator & Reproduksibilitas Penuh (Tahap 16.2)

Dokumen ini menjelaskan cara mengkloning repository, mengekstrak paket data portabel, menyiapkan database PostgreSQL/PostGIS lokal secara mandiri, menggunakan atau melatih ulang model Machine Learning (Random Forest & SVM), membuka proyek QGIS portabel, menjalankan eksperimen individual berbasis NIM, dan mengatasi kendala umum di komputer anggota kelompok.

---

## 1. Pembagian Sumber Distribusi (GitHub vs Portable ZIP)
- **GitHub (`https://github.com/Erai02/GIS-UAS`, branch `main`):** menyimpan seluruh *source code* (`analysis/`, `database/`, `web/`, `docs/`, launcher `*.bat`, `requirements.txt`, `requirements-lock.txt`, `package-lock.json`, `.env.example`, dan `docs/members_config.example.json`). Tidak mengandung kredensial, `.env`, data survei privat, ataupun file biner berukuran besar.
- **Full Portable Research Package (`submission/UAS_GIS_Full_Portable.zip`):** dibagikan secara **privat** kepada anggota kelompok berwenang (Erai, Firman, Hafiz, Farah). Berisi seluruh `data/raw/`, `data/processed/`, `models/` (RF & SVM terlatih + metadata SHA-256), `database/backup/uas_gis_klojen_full_portable.dump`, `maps/` (proyek `.qgz` ber-path relatif + 4 peta A3), `individual/`, `evidence/`, `reports/`, dan `portable_package_manifest.json`.

---

## 2. Alur Clone Repository, Pull Pembaruan, & Ekstrak Paket Data

### A. Pemasangan Pertama Kali
```bat
git clone https://github.com/Erai02/GIS-UAS.git GIS-Klojen
cd GIS-Klojen
```
Kemudian ekstrak `UAS_GIS_Full_Portable.zip` langsung ke folder `GIS-Klojen\` (pertahankan struktur folder relatif; bila ditanya menimpa file source code, pilih **Lewati / Keep newer** jika repository Git Anda lebih baru).

### B. Menarik Pembaruan Kode & Deteksi Ketidakcocokan Versi Dataset/Model
```bat
git pull origin main
.\.venv\Scripts\python.exe database\verify_portability.py
```
Perintah `verify_portability.py` memeriksa:
1. Kelengkapan seluruh dataset wajib (training samples, WorldCover, Sentinel-2B B02–B12/SCL, NDVI/NDBI/NDWI, GLCM 5×5, feature stack 16 fitur, mask, C1–C5, WP, LISA, dan CSV survei KoboToolbox asli).
2. Integritas SHA-256 model baseline (`rf_model.joblib`, `svm_pipeline.joblib`) terhadap metadata dan `training_samples.csv`, serta uji prediksi langsung.
3. Ketiadaan path absolut `D:\Project\GIS` pada seluruh file `.qgz`.
4. Kecocokan SHA-256 artefak kritis terhadap `portable_package_manifest.json` untuk mendeteksi bila paket data/model sudah usang terhadap *source code* terbaru.

---

## 3. Prasyarat Sistem & Instalasi Environment

| Komponen | Versi Disarankan | Wajib / Opsional | Keterangan |
|---|---|---|---|
| Windows 10/11 x64 | 64-bit | **Wajib** | Mendukung seluruh launcher `.bat` |
| Python | **3.11.9 (64-bit)** | **Wajib** | Cocok tepat dengan `requirements-lock.txt` (`scikit-learn==1.9.1`, `numpy==2.4.6`, `joblib==1.6.0`) |
| Node.js | LTS 20 / 22 | **Wajib** | Menjalankan server WebGIS Express & `npm test` (`npm ci`) |
| PostgreSQL + PostGIS | PG 16 / 17 + PostGIS 3.x | **Wajib** | Instal normal Windows (Stack Builder → PostGIS) atau lewat `PG_BIN` |
| QGIS Desktop LTR | 3.34+ / 3.44 LTR | Opsional (wajib utk Peta A3 / `.qgz`) | Dideteksi dinamis via `database/find_qgis.bat` |
| Microsoft Word Desktop | Office 2016+ / 365 | Opsional | Diperlukan hanya jika ingin mengekspor ulang PDF identik DOCX via Word COM (`build_article.py`, `generate_individual_reports.py`) |

Jalankan **`SETUP_PROJECT.bat`** (double-click atau dari CMD). Script bersifat **idempotent**: aman dijalankan berkali-kali tanpa menimpa `.env` yang sudah valid atau merusak database `uas_gis_klojen` yang sudah terisi lengkap.

---

## 4. Portabilitas PostgreSQL & Restore Database Mandiri

Script `database/pg_env.py` dan `database/setup_db.py` menghilangkan ketergantungan pada `data/local-pg/pgsql/bin/` dengan urutan pencarian:
1. Argumen `--pg-bin`
2. Variabel `PG_BIN` pada `.env` / environment Windows
3. Utilitas `psql` pada sistem `PATH`
4. Folder instalasi standar `C:\Program Files\PostgreSQL\<versi>\bin`
5. Fallback lokal proyek `data/local-pg/pgsql/bin` (jika ada)

Saat `SETUP_PROJECT.bat` berjalan di komputer baru:
- Password baru yang aman untuk user lokal `klojen_app` dibuat otomatis di `.env` (Anda **tidak pernah** perlu mengetahui password database komputer Erai).
- Anda hanya diminta memasukkan password superuser `postgres` lokal komputer Anda sekali saat pembuatan database & aktivasi `CREATE EXTENSION postgis`.
- Dump `database/backup/uas_gis_klojen_full_portable.dump` dipulihkan memakai `--no-owner --no-acl --single-transaction --exit-on-error`, kemudian seluruh tabel dan kueri spasial (`ST_Area`, `ST_Within`, 11 kelurahan, 15 kandidat) diverifikasi otomatis.
- Untuk membuat ulang/menimpa database secara sadar:
  ```bat
  .\.venv\Scripts\python.exe database\setup_db.py --force-recreate
  ```

---

## 5. Skenario A vs Skenario B

### Skenario A — Menjalankan WebGIS & Memakai Model Terlatih (Tanpa Retrain)
1. Jalankan `SETUP_PROJECT.bat` hingga seluruh status wajib bertanda `OK`.
2. Jalankan `RUN_WEBGIS.bat` (atau `RUN_PROJECT.bat` → `2`) dan akses `http://127.0.0.1:3000/`.
3. Uji API WebGIS: `cd web && npm test`.
4. Uji model terlatih tanpa melatih ulang: `RUN_TRAINING.bat` → `2` (RF), `3` (SVM), `4`/`5` (pilih model pretrained), `10` (evaluasi), `11` (perbandingan RF vs SVM).

### Skenario B — Pelatihan Ulang Model & Reproduksibilitas Penuh GIS
1. **Pelatihan ulang aman (terisolasi):**
   - Jalankan `RUN_TRAINING.bat` → `6` (retrain RF), `7` (retrain SVM), atau `8` (keduanya).
   - Output tersimpan pada `models/retrained/<run_id>/` lengkap dengan `.joblib`, metadata JSON, SHA-256, hyperparameter, metrik Spatial Block CV 5-fold, dan timestamp aktual.
   - **Baseline tetap terlindungi:** `models/random-forest/rf_model.joblib`, `models/svm/svm_pipeline.joblib`, `data/processed/landcover/landcover-kandidat-c4.tif`, serta angka pada WebGIS & artikel ilmiah tidak berubah otomatis.
   - Gunakan menu `B` (`restore-baseline`) untuk mengembalikan pointer `models/active_model_config.json` ke baseline `tahap5-svm-v1`.
2. **Prediksi raster eksperimen:** `RUN_TRAINING.bat` → `9` (output ke `data/processed/landcover_experiments/<run_id>/`).
3. **Bangun ulang dataset training / Sentinel-2 + GLCM:** `RUN_TRAINING.bat` → `12` atau `13`.
4. **Analisis kelompok Tahap 6–10:** `RUN_PROJECT.bat` → `4`.
5. **Eksperimen individual NIM:** `RUN_INDIVIDUAL.bat` (atau `RUN_PROJECT.bat` → `5`) lalu pilih anggota:
   - `1` Erai Bagusalim (`*0088`)
   - `2` Firman Fadilah Noor (`*0083`)
   - `3` Hafiz Fiqul Ahmad (`*0153`)
   - `4` Farah Aufa Huwaidah (`*0197`)
6. **QGIS & 4 Peta A3:** buka `maps/klojen-peta-final.qgz` (menu `6`, seluruh path sudah relatif `../data/processed/...`) atau jalankan ekspor ulang PyQGIS via menu `8` (`RUN_TAHAP13.bat`).
7. **Catatan Validasi Tambahan 15 Lokasi (Tahap 12):** berdasarkan keputusan ketua kelompok, validasi tambahan oleh narasumber terhadap 15 lokasi tidak dilakukan dan telah didokumentasikan pada keterbatasan penelitian serta checklist akademik.

---

## 6. Mengatasi Kesalahan Umum (Troubleshooting)

| Gejala / Pesan Error | Penyebab Umum | Solusi |
|---|---|---|
| `PostgreSQL tidak ditemukan` | `psql.exe` belum ada di PATH atau lokasi kustom | Instal PostgreSQL + PostGIS lalu tambahkan `PG_BIN=C:\...\PostgreSQL\17\bin` di `.env`, lalu jalankan ulang `SETUP_PROJECT.bat`. |
| `Connection refused (127.0.0.1:5432)` | Service PostgreSQL Windows belum aktif | Buka *Services* (`services.msc`) → jalankan `postgresql-x64-17` (atau port sesuai `.env`). |
| `extension "postgis" is not available` | PostGIS belum terpasang di PostgreSQL | Buka *Application Stack Builder* dari Start Menu → kategori *Spatial Extensions* → instal **PostGIS Bundle**. |
| `ValueError` / mismatch saat `joblib.load()` | Versi Python / `scikit-learn` / `numpy` berbeda jauh | Gunakan Python **3.11.x** dan jalankan `.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt` (mengunci `scikit-learn==1.9.1`, `numpy==2.4.6`, `joblib==1.6.0`). |
| `PyQGIS tidak ditemukan` | QGIS belum terinstal atau berada di folder non-standar | Instal QGIS LTR atau set `QGIS_PYTHON_BAT=C:\Path\ke\python-qgis-ltr.bat` di `.env`. |
| Ekspor PDF artikel/laporan gagal (`Word COM`) | Microsoft Word Desktop tidak terinstal | File DOCX tetap dihasilkan penuh dan bisa dibuka/disimpan ke PDF lewat LibreOffice Writer atau Word di komputer lain. |
| Port `3000` sudah dipakai aplikasi lain | Aplikasi lain menggunakan port 3000 | Ubah `PORT=3005` dan `WEBGIS_PORT=3005` pada `.env`, lalu jalankan ulang `RUN_WEBGIS.bat`. |
