# Panduan Mulai Cepat (Quick Start) — UAS SIG Kecamatan Klojen

Panduan ringkas bagi anggota kelompok (**Erai `*0088`**, **Firman `*0083`**, **Hafiz `*0153`**, **Farah `*0197`**) untuk menjalankan proyek di komputer Windows 10/11 x64 masing-masing.

> **Penting (Privasi):** Paket `UAS_GIS_Full_Portable.zip` memuat data survei lapangan asli (CSV KoboToolbox & 101 foto). Distribusikan **hanya** melalui penyimpanan privat kepada anggota kelompok berwenang. Jangan mengunggah `.env`, data survei privat, atau isi folder `data/` ke GitHub publik.

---

## Prasyarat Perangkat Lunak (Windows 10/11 x64)
1. **Python 3.11.x (64-bit)** — centang *Add Python to PATH* saat instalasi (kompatibel penuh dengan model `scikit-learn==1.9.1`, `numpy==2.4.6`, `joblib==1.6.0` pada `requirements-lock.txt`).
2. **Node.js LTS (>= 20/22)** — diperlukan untuk server WebGIS (`web/`).
3. **PostgreSQL 16/17 + PostGIS** — pastikan service PostgreSQL aktif dan Anda mengingat password superuser `postgres` lokal Anda sendiri (*tidak perlu password komputer Erai*).
4. **QGIS Desktop LTR (opsional untuk WebGIS/Python, wajib untuk membuka `.qgz` & ekspor peta A3)** — terdeteksi otomatis.
5. **Microsoft Word Desktop (opsional)** — hanya dibutuhkan bila Anda ingin membuat ulang laporan PDF identik DOCX melalui Word COM (`build_article.py` / `generate_individual_reports.py`).

---

## Skenario A — Menjalankan WebGIS & Menggunakan Model Terlatih (Tercepat, ~5 Menit)

Cocok jika Anda ingin langsung membuka WebGIS, mengecek peta, mencoba prediksi model, atau menjalankan demo dosen **tanpa melatih ulang model**:

1. **Siapkan folder kerja:**
   - Ekstrak `UAS_GIS_Full_Portable.zip` ke folder lokal (contoh: `D:\GIS-Klojen\`), **atau** `git clone https://github.com/Erai02/GIS-UAS.git` lalu ekstrak isi `UAS_GIS_Full_Portable.zip` menimpa folder tersebut agar seluruh `data/`, `models/`, `maps/`, `individual/`, dan dump database tersedia.
2. **Jalankan setup otomatis (double-click):**
   ```bat
   SETUP_PROJECT.bat
   ```
   Script ini secara idempotent akan: membuat `.venv`, memasang dependensi dari `requirements-lock.txt`, menjalankan `npm ci` di `web/`, membuat `.env` lokal dengan password aplikasi baru, membuat database `uas_gis_klojen`, mengaktifkan PostGIS, memulihkan dump (`--no-owner --no-acl`), dan memverifikasi seluruh dataset + model ML (SHA-256).
3. **Jalankan WebGIS (tanpa hitung ulang):**
   - Double-click **`RUN_WEBGIS.bat`**, atau buka **`RUN_PROJECT.bat`** lalu pilih menu **`2`**.
   - Buka browser ke **`http://127.0.0.1:3000/`**.
4. **Coba model ML terlatih (RF & SVM) tanpa pelatihan ulang:**
   - Double-click **`RUN_TRAINING.bat`** lalu pilih:
     - `2` (Periksa model Random Forest & uji prediksi)
     - `3` (Periksa model SVM & uji prediksi)
     - `9` (Prediksi raster ke folder eksperimen terisolasi tanpa menimpa baseline)

---

## Skenario B — Melatih Ulang Model & Menjalankan Seluruh Pipeline Penelitian

Cocok jika Anda ingin menguji reproduksibilitas penuh, melatih ulang RF/SVM, menjalankan eksperimen NIM pribadi, atau membuat ulang peta A3:

1. Selesaikan langkah 1–2 pada **Skenario A** (`SETUP_PROJECT.bat`).
2. **Latih ulang Random Forest / SVM secara aman (terisolasi):**
   - Jalankan **`RUN_TRAINING.bat`** → pilih `6` (RF), `7` (SVM), atau `8` (keduanya).
   - Hasil pelatihan ulang tersimpan di `models\retrained\<timestamp>\` sehingga **model baseline kelompok tidak berubah**. Pilih `B` kapan saja untuk memastikan konfigurasi aktif kembali ke baseline `tahap5-svm-v1`.
3. **Jalankan eksperimen individual sesuai NIM Anda:**
   - Jalankan **`RUN_INDIVIDUAL.bat`** (atau menu `5` di `RUN_PROJECT.bat`) lalu pilih nama Anda (`1` Erai, `2` Firman, `3` Hafiz, `4` Farah).
4. **Jalankan analisis kelompok Tahap 6–10 atau Demo Dosen:**
   - Buka **`RUN_PROJECT.bat`** → pilih `4` (Tahap 6–10) atau `D` (Demo Live Dosen terisolasi di `data\processed\demo_dosen\`).
5. **Buka QGIS atau ekspor ulang 4 Peta A3:**
   - Menu `6` (`maps\klojen-peta-final.qgz`, 100% path relatif) atau Menu `8` (ekspor ulang 4 peta A3 via PyQGIS).

---

## Ringkasan Launcher Utama
| File | Fungsi |
|---|---|
| `SETUP_PROJECT.bat` | Setup awal otomatis 16 langkah (venv, pip lock, npm ci, `.env`, restore DB, verifikasi model & dataset) |
| `RUN_PROJECT.bat` | Menu utama seluruh proyek (WebGIS, tes, analisis kelompok, individu, ML, QGIS, peta A3, demo dosen) |
| `RUN_TRAINING.bat` | Menu khusus Machine Learning (cek dataset/model, pakai pretrained, retrain terisolasi, evaluasi, bandingkan) |
| `RUN_WEBGIS.bat` | Menjalankan server WebGIS lokal (`http://127.0.0.1:3000/`) tanpa hitung ulang |
| `RUN_INDIVIDUAL.bat` | Menjalankan eksperimen personal berdasarkan NIM anggota (`Erai`, `Firman`, `Hafiz`, `Farah`) |
| `RUN_DEMO_DOSEN.bat` | Demo langsung perubahan bobot/buffer/resolusi/bobot spasial (±1,2 detik, output terisolasi) |

Lihat panduan lengkap (troubleshooting, sinkronisasi Git, & detail arsitektur) di [`docs/panduan-kolaborator.md`](docs/panduan-kolaborator.md).
