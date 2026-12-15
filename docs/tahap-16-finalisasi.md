# Dokumentasi Tahap 16 — Finalisasi, Keamanan, Reproduksibilitas, dan Paket Pengumpulan

## 1. Perbaikan Code Review & Audit Keamanan
1. **Konfigurasi NIM & Ringkasan Individu (`analysis/individual/run_experiment.py`):**
   - `--nim` kini memvalidasi format NIM dan menyimpan permanen secara atomik ke `individual/members_config.json` (lokal, diabaikan Git).
   - Menjalankan `--member <slug>` menggabungkan (`merge_all_members_summary`) hasil anggota tersebut ke `individual/tahap14_all_members_summary.json` tanpa menimpa anggota lain.
   - Cache menyertakan sidik jari SHA-256 sumber input (`compute_input_fingerprints`).
2. **Impor Validasi Narasumber Tahap 12 (`analysis/tahap12/import_validation.py`, `database/tahap12_validasi.sql`):**
   - Mendukung impor bertahap multi-file, deteksi duplikat identik (idempotent), penolakan konflik nilai berbeda tanpa `--allow-update`, tabel audit `gis.validasi_narasumber_audit`, kolom `tingkat_pengenalan`, dan keputusan `Tidak Dapat Menilai`.
   - Ringkasan `gis.validasi_narasumber_ringkasan` (internal) dan `gis.validasi_narasumber_publik` (publik tanpa catatan bebas) serta `gis.wp_kandidat_15_lokasi.status_validasi` selalu direkomputasi dari **SELURUH** baris valid di PostgreSQL.
3. **Allowlist Ekspor Database Publik (`database/export_webgis_public.py`):**
   - Allowlist ketat `23` tabel data publik/agregat + `1` tabel skema kosong (`gis.masukan_masyarakat` via `--exclude-table-data` -> 0 baris pelapor/deskripsi).
   - Mengecualikan seluruh tabel survei individu, `validasi_narasumber_15_lokasi`, `validasi_narasumber_audit`, dan `validasi_narasumber_ringkasan`. Diaudit otomatis via `pg_restore --list`.
4. **SSL Produksi Aman (`web/db.cjs`) & Portabilitas Path (`web/services/dataService.cjs`):**
   - Produksi default menggunakan `rejectUnauthorized: true` dengan dukungan `PGSSLROOTCERT` / `PGSSL_CA`, sedangkan lokal `127.0.0.1` tetap non-SSL.
   - `WEBGIS_DATA_ROOT` & fallback `./public-data` menghilangkan ketergantungan path absolut `D:\Project\GIS`.

## 2. Penyempurnaan WebGIS, Peta A3, & Sinkronisasi Statistik
- **WebGIS:** Tata letak Beranda diseimbangkan (chip 5 kriteria C1–C5 + proporsi gambar peta), seluruh kode status internal diubah menjadi label Bahasa Indonesia bersih (mis. *Kandidat awal — Menunggu validasi narasumber*).
- **Sinkronisasi Statistik Sensitivitas:** Audit langsung raster `wp-sensitivity-change-frequency.tif` menetapkan ground truth tunggal **`78.191` sel (`781,91 ha`, `89,44%`) Stabil** dan **`9.230` sel (`92,30 ha`, `10,56%`) Sensitif** — disinkronkan di Tahap 8, Peta A3 #2, Artikel Ilmiah, Seminar PPTX, dan dokumentasi.
- **4 Peta A3 Final:** Inset diganti ke batas resmi **5 kecamatan Kota Malang (BIG 2026)** dengan Klojen disorot merah, seluruh teks teknis `Band 1` dihapus dari legenda, font metode diperbesar, ukuran fisik A3 `297 × 420 mm` terverifikasi `pypdf` dan diperiksa visual.

## 3. Master Launcher, Demo Dosen, Seminar, & Paket Pengumpulan
- **Master Launcher:** `RUN_PROJECT.bat` (menu 0–9 + D tanpa hitung ulang otomatis saat membuka WebGIS).
- **Demo Verifikasi Langsung Dosen:** `RUN_DEMO_DOSEN.bat` / `analysis/demo_dosen.py` (ubah bobot, buffer, resolusi, Queen/Rook/KNN ke folder terisolasi `data/processed/demo_dosen/` dalam ±1,2 detik; panduan 10 menit di `docs/panduan-demo-dosen.md`).
- **Paket Pengumpulan (`submission/`, diabaikan Git):**
  - `submission/UAS_GIS_Kelompok_Klojen.zip` (paket penelitian privat dosen)
  - `submission/UAS_GIS_Individual_{Erai,Firman,Hafiz,Farah}.zip` (4 paket individual terpisah)
  - `submission/webgis-public-deploy/` (paket deployment WebGIS publik terpisah, bebas PII)
  - `submission/CHECKLIST_UAS_FINAL.md` & `submission/kelompok/09-seminar/presentasi-seminar-uas-gis.pptx`
