# Dokumentasi Tahap 16.2 — Full Project Portability, ML Reproducibility, & Clean-Room Verification

Dokumen ini merangkum audit portabilitas, perbaikan lintas-komputer, penguncian dependensi, paket kolaborator portabel (`submission/UAS_GIS_Full_Portable.zip`), serta hasil pengujian *clean-room* terisolasi pada folder baru berspasi **`D:\Test GIS Collaborator\`**.

---

## 1. Audit Portabilitas & Perbaikan yang Diterapkan

| Temuan Audit Awal | Perbaikan Implementasi | Berkas Utama |
|---|---|---|
| Path absolut `D:/Project/GIS/...` tertanam di `maps/klojen-peta-final.qgz` (21 kemunculan) | Dikonversi ke path relatif `../data/processed/...`; `build_a3_maps.py` otomatis menormalisasi `.qgs` saat simpan; terverifikasi **91/91 layer valid** di PyQGIS dengan **0 kebocoran path workspace**. | `docs/stage13-maps/build_a3_maps.py`, `maps/klojen-peta-final.qgz` |
| Ketergantungan mutlak `data/local-pg/pgsql/bin/` pada 7 script database & verifikasi | Dibuat resolver dinamis `resolve_pg_bin()` (`--pg-bin` → `PG_BIN` → `PATH` → `C:\Program Files\PostgreSQL\*\bin` → fallback lokal). | `database/pg_env.py`, `database/tahap3.py`, `database/export_webgis_public.py`, `database/snapshot_tahap{4,5,8}.py`, `analysis/tahap{4,5,8}/verify.py` |
| Hardcode `uas_gis_klojen` & `klojen_app` di `tahap3.py`, `import_public.py`, dan `web/smoke-db.cjs` | Membaca target DB/user secara dinamis dari `.env` lokal sehingga kolaborator & database uji terpisah berjalan penuh. | `database/tahap3.py`, `database/import_public.py`, `web/smoke-db.cjs` |
| Hardcode `C:\Program Files\QGIS 3.44.16` di launcher BAT | Diganti deteksi dinamis melalui `database/find_qgis.bat` (`QGIS_PYTHON_BAT` → `PATH` → `Program Files\QGIS*` → `OSGeo4W`). | `database/find_qgis.bat`, `RUN_PROJECT.bat`, `RUN_TAHAP11.bat`, `RUN_TAHAP11_1.bat`, `RUN_TAHAP13.bat` |
| `docs/members_config.example.json` berisi `null` untuk 3 anggota | Diperbarui dengan NIM 4 digit terkonfirmasi seluruh 4 anggota (`Erai 0088`, `Firman 0083`, `Hafiz 0153`, `Farah 0197`). | `docs/members_config.example.json`, `RUN_INDIVIDUAL.bat` |
| Belum ada lock dependensi & setup otomatis komputer baru | Dibuat `requirements-lock.txt` (64 paket tepat), `SETUP_PROJECT.bat` (16 langkah idempotent), `database/setup_db.py`, dan `database/verify_portability.py`. | `requirements-lock.txt`, `SETUP_PROJECT.bat`, `database/setup_db.py`, `database/verify_portability.py` |
| Belum ada menu ML terpisah dengan proteksi baseline | Dibuat `RUN_TRAINING.bat` & `analysis/remote_sensing/ml_cli.py` (13 menu + `B` restore baseline); retrain & prediksi eksperimen selalu terisolasi. | `RUN_TRAINING.bat`, `analysis/remote_sensing/ml_cli.py` |

---

## 2. Verifikasi Dataset ML, Model Baseline, & Dependency Lock

- **Environment & Lock (`requirements-lock.txt`):** `64` paket terkunci pada Python **3.11.9 (Windows x64)**, meliputi `numpy==2.4.6`, `pandas==2.3.3`, `scipy==1.17.1`, `scikit-learn==1.9.1`, `joblib==1.6.0`, `rasterio==1.4.4`, `geopandas==1.2.1`, `pyproj==3.7.2`, `shapely==2.2.0`, `scikit-image==0.26.0`, `libpysal==4.14.1`, `esda==2.9.0`, `psycopg==3.3.10`, `python-docx==1.2.0`, `python-pptx==1.0.2`, `openpyxl==3.1.5`, `pypdf==7.4.0`, dan `matplotlib==3.11.2`.
- **Node.js WebGIS:** terkunci melalui `web/package-lock.json` dan dipasang via `npm ci`.
- **Verifikasi Model Terlatih Baseline:**
  - `models/random-forest/rf_model.joblib` (`1.715.566 B`): SHA-256 cocok 100% dengan `rf_metadata.json` (`4e9b0126c1873da5...`), `training_csv_sha256` cocok (`528ee3c97d0eb11c...`), 16 fitur, kelas `[1, 2, 3]`, lulus uji `joblib.load()` + `predict()`.
  - `models/svm/svm_pipeline.joblib` (`44.302 B`): SHA-256 cocok 100% dengan `svm_metadata.json` (`96e700138e005d81...`), `training_csv_sha256` cocok, 16 fitur, kelas `[1, 2, 3]`, lulus uji `joblib.load()` + `predict()`.
- **Pemisahan Baseline vs Retrain:**
  - Model baseline kelompok (`models/random-forest/`, `models/svm/`, `data/processed/landcover/landcover-kandidat-c4.tif`) bersifat **read-only** bagi WebGIS, artikel, dan eksperimen ulang.
  - Pelatihan ulang via `RUN_TRAINING.bat` (menu `6/7/8`) menulis ke `models/retrained/<run_id>/`, dan prediksi raster eksperimen (menu `9`) menulis ke `data/processed/landcover_experiments/<run_id>/`.
  - Menu `B` (`restore-baseline`) mengembalikan `models/active_model_config.json` ke baseline `tahap5-svm-v1`.

---

## 3. Paket Portabel Kolaborator & Manifest Deteksi Drift

- **Arsip Privat Kolaborator:** `submission/UAS_GIS_Full_Portable.zip` + `submission/UAS_GIS_Full_Portable.zip.sha256` (`~223,2 MB`, `>1.080` berkas).
- **Isi Terverifikasi:** seluruh `analysis/`, `database/` (termasuk dump portabel terbaru `database/backup/uas_gis_klojen_full_portable.dump` `--no-owner --no-acl`), `data/raw/` (termasuk `survei-kobotoolbox.csv`, 101 foto asli, WorldCover, Sentinel-2B, AHP, OSM, BPS, BIG), `data/processed/` (training samples CSV/GPKG, split manifest, B02–B12+SCL, NDVI/NDBI/NDWI, GLCM 5×5, feature stack 16 fitur, mask, C1–C5, WP, sensitivitas, Moran/LISA, PCA, evaluasi, survei T4.1), `docs/`, `evidence/`, `individual/` (4 anggota), `maps/` (6 `.qgz` path relatif + 4 peta A3), `models/`, `reports/`, `web/` (tanpa `node_modules`), serta seluruh launcher `*.bat`.
- **Pengecualian Keamanan:** `0` berkas `.venv`, `node_modules`, `data/local-pg`, `data/local-installers`, `.env`, `*.pw`, `.git`, `__pycache__`, `models/retrained`, maupun backup historis ZIP lama.
- **Manifest Deteksi Drift:**
  - `portable_package_manifest.json` (root, aman-Git, memuat SHA-256 artefak kritis non-PII untuk mendeteksi ketidakcocokan versi data/model terhadap kode terbaru via `database/verify_portability.py`).
  - `submission/UAS_GIS_Full_Portable.manifest.json` (manifest privat lengkap seluruh file dalam ZIP).

---

## 4. Laporan Pengujian Clean-Room (`D:\Test GIS Collaborator\`)

Pengujian *clean-room* dijalankan melalui `analysis/tahap16/run_cleanroom_test.py` dengan mengekstrak `submission/UAS_GIS_Full_Portable.zip` ke folder baru berspasi **`D:\Test GIS Collaborator\`**, membuat virtual environment **baru** (`.venv`), menjalankan `pip install -r requirements-lock.txt` dan `npm ci`, serta memulihkan database ke database uji terpisah **`uas_gis_klojen_collab_test`** dengan role baru **`klojen_collab_test`** (database aktif `uas_gis_klojen` tidak pernah disentuh).

**Hasil Aktual (`data/processed/cleanroom_tahap16_2_report.json`): `26 / 26 LULUS` (`281,24 detik`, `0` gagal).**

| # | Langkah Uji Clean-Room | Status | Durasi | Catatan Verifikasi Aktual |
|---:|---|---|---:|---|
| 00 | Ekstrak `UAS_GIS_Full_Portable.zip` ke `D:\Test GIS Collaborator\` | **PASS** | 1,17 s | Struktur relatif penuh diekstrak bersih |
| 01 | `SETUP_PROJECT.bat --non-interactive` (run ke-1) | **PASS** | 154,70 s | Buat `.venv` baru, pasang 64 paket `requirements-lock.txt`, `npm ci`, buat role & DB `uas_gis_klojen_collab_test`, aktifkan PostGIS, restore dump, smoke test OK |
| 02 | `SETUP_PROJECT.bat --non-interactive` (run ke-2, idempotensi) | **PASS** | 10,12 s | Pertahankan `.env` & DB terpulihkan tanpa menimpa, seluruh 16 cek OK |
| 03 | Verifikasi DB uji (`database/setup_db.py --verify-only`) | **PASS** | 0,52 s | Schema `gis`, 11 kelurahan EPSG:32749, 15 kandidat dalam Klojen, kueri spasial OK |
| 04 | Verifikasi portabilitas & manifest drift (`verify_portability.py`) | **PASS** | 2,03 s | `41/41` dataset, `7` GLCM TIF, RF+SVM SHA-256 OK, `6/6` QGZ relatif, `manifest_drift=ok` |
| 05 | Pengujian API WebGIS (`npm test` di folder uji) | **PASS** | 2,71 s | `9/9` tes API lulus terhadap DB uji `uas_gis_klojen_collab_test` |
| 06 | Server WebGIS live HTTP (`127.0.0.1:3099`) | **PASS** | 0,47 s | `/api/health`, `/api/statistics` (`11` kelurahan), `/api/recommendations` (`15` fitur) OK |
| 07 | Load & prediksi RF pretrained (`RUN_TRAINING.bat 2`) | **PASS** | 4,09 s | SHA-256 & 16 fitur cocok, prediksi aktual berhasil |
| 08 | Load & prediksi SVM pretrained (`RUN_TRAINING.bat 3`) | **PASS** | 3,90 s | SHA-256 & 16 fitur cocok, prediksi aktual berhasil |
| 09 | Retrain Random Forest terisolasi (`ml_cli.py retrain-rf --quick`) | **PASS** | 10,21 s | 5-fold Spatial Block CV + `.joblib` tersimpan ke `models/retrained/` |
| 10 | Retrain SVM terisolasi (`ml_cli.py retrain-svm --quick`) | **PASS** | 5,97 s | 5-fold Spatial Block CV + `.joblib` tersimpan ke `models/retrained/` |
| 11 | Audit integritas baseline pasca-retrain | **PASS** | — | SHA-256 `rf_model.joblib` & `svm_pipeline.joblib` baseline **100% identik** |
| 12 | Prediksi raster tutupan lahan terisolasi (`predict-raster`) | **PASS** | 7,01 s | 87.421 piksel RF + SVM diekspor ke `data/processed/landcover_experiments/` |
| 13 | Restore konfigurasi baseline (`RUN_TRAINING.bat B`) | **PASS** | 3,24 s | `active_model_config.json` kembali ke `tahap5-svm-v1` |
| 14 | Weighted Product (`analysis/weighted_product/calculate.py`) | **PASS** | 1,05 s | Membaca raster dari `D:\Test GIS Collaborator\` |
| 15 | Global Moran's I (`analysis/spatial_statistics/moran_global.py`) | **PASS** | 2,08 s | Reproduksi penuh pada 87.421 sel valid |
| 16 | LISA & FDR (`analysis/spatial_statistics/lisa.py`) | **PASS** | 0,75 s | Reproduksi penuh klaster LISA FDR |
| 17 | PCA & Klaster 11 Kelurahan (`analysis/spatial_statistics/pca.py`) | **PASS** | 2,62 s | Reproduksi penuh PCA + K-Means PC1 |
| 18 | Evaluasi akurasi citra & WP (`landcover.py` & `weighted_product.py`) | **PASS** | 5,46 s | Confusion matrix, Kappa, & McNemar lulus |
| 19 | Eksperimen individu NIM (`RUN_INDIVIDUAL.bat --member firman --force`) | **PASS** | 15,39 s | Pipeline penuh Firman (`*0083`) dijalankan ulang dari paket portabel |
| 20 | Demo Live Dosen (`RUN_DEMO_DOSEN.bat`) | **PASS** | 4,36 s | Skenario C1 +20%, 20 m, 150 m, Queen selesai di folder terisolasi |
| 21 | PyQGIS buka `maps/klojen-peta-final.qgz` | **PASS** | 4,79 s | **91/91 layer valid**, **0 referensi ke `D:\Project\GIS`** |
| 22 | Regenerasi 4 Peta A3 (`RUN_TAHAP13.bat`) | **PASS** | 14,72 s | 4 PDF A3 + PNG 300 DPI + `.qgz` relatif berhasil dibuat ulang |
| 23 | Regenerasi artikel DOCX + PDF (`build_article.py`) | **PASS** | 10,12 s | 8 halaman A4 via Word COM identik, 0 header/footer browser |
| 24 | Unit test Python penelitian aktif (`remote_sensing`, `survey T4.1`, `WP`, `individual`, `tahap12`) | **PASS** | 6,83 s | Seluruh suite unit test penelitian aktif lulus |
| 25 | Unit test database (`database/test_tahap3.py`) | **PASS** | 3,95 s | `3/3` kontrak skema & offline snapshot lulus |

### Catatan Transparansi Clean-Room
1. **Biner PostgreSQL saat pengujian:** karena komputer uji ini belum memiliki instalasi PostgreSQL sistem terpisah di `C:\Program Files\PostgreSQL\`, pengujian meneruskan variabel lingkungan `PG_BIN` (mekanisme resmi yang juga didukung bagi kolaborator dengan lokasi instalasi kustom) serta memakai database & role terpisah (`uas_gis_klojen_collab_test` / `klojen_collab_test`). Setelah selesai, DB uji, role uji, dan folder `D:\Test GIS Collaborator\` dibersihkan otomatis.
2. **Temuan bug nyata yang berhasil diperbaiki berkat clean-room:** (a) tanda `)` tak ter-escape di dalam blok `if` pada `SETUP_PROJECT.bat`; (b) perilaku `for /f` Windows CMD terhadap path berspasi `D:\Test GIS Collaborator\.venv\...`; (c) hardcode nama DB/role di `web/smoke-db.cjs`; serta (d) nama fungsi impor `build_feature_stack`/`run_spectral_indices` dan argumen `write_geotiff` pada `ml_cli.py`.
3. **Pengujian legacy Tahap 4 (`analysis/survey/test_tahap4.py`):** 2 asersi lama masih mengharapkan `photo-review.html` memiliki 0 tag `<script>` (sebelum pembaruan interaktif Tahap 4.1) — ini adalah sifat artefak Tahap 4.1 yang sudah terdokumentasi dan tidak memengaruhi portabilitas maupun `test_tahap4_1.py` (`6/6` lulus).
4. **Langkah yang tidak dijalankan ulang secara penuh saat clean-room:** unduhan mentah Sentinel-2/WorldCover dari internet dan grid search penuh 32-kombinasi SVM/RF (clean-room menguji retrain terisolasi `--quick` dengan 5-fold Spatial Block CV nyata menggunakan parameter optimal baseline agar waktu uji efisien tanpa mengubah metode).
