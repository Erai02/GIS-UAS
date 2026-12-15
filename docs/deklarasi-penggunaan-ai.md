# Deklarasi Penggunaan Kecerdasan Buatan (AI) — UAS Sistem Informasi Geografis

Dokumen ini mencatat secara transparan seluruh alat AI yang digunakan selama pengerjaan proyek UAS Sistem Informasi Geografis (Objek #3: *Titik Jemput Transportasi Daring — Kecamatan Klojen, Kota Malang*), sejalan dengan kelonggaran penggunaan AI yang telah dikonfirmasi oleh ketua kelompok mengingat tenggat pengumpulan yang sangat dekat (16 Desember 2026).

> **Prinsip integritas:** Seluruh data penelitian primer (101 kiriman survei KoboToolbox, 101 foto asli, 4 kuesioner AHP) dan data spasial publik (BIG, OSM, BPS, Sentinel-2B, ESA WorldCover) adalah data asli. AI **tidak pernah** digunakan untuk memalsukan data lapangan, NIM mahasiswa, jawaban narasumber Tahap 12, konfirmasi manual foto (`0/101`), GPS track (`0`), URL deployment, maupun referensi/DOI fiktif.

---

## 1. Inventaris Alat AI yang Digunakan

| No | Nama Alat AI | Tahapan Penggunaan | Tujuan & Bagian yang Dibantu | Proses Pemeriksaan & Verifikasi |
|---|---|---|---|---|
| 1 | **ChatGPT** | Perencanaan, peninjauan kode (*code review*), dan penyusunan panduan bertahap (Tahap 1–16) | Menyusun spesifikasi metodologis bertahap, memeriksa konsistensi commit GitHub, mengaudit potensi bug keamanan/validasi/statistik (seperti ketidakcocokan angka sensitivitas, bug *merge* konfigurasi NIM, SSL produksi, dan *allowlist* ekspor DB publik). | Setiap temuan audit diverifikasi ulang langsung pada kode sumber, raster aktual, dan database lokal PostgreSQL sebelum diperbaiki. |
| 2 | **Hermes Agent** | **Tahap 1–4** (Environment, Pengadaan Data Publik, Integrasi PostGIS, Integrasi Awal Survei & AHP) | Penyiapan `.venv` Python 3.11 & klaster PostgreSQL 17.12/PostGIS 3.7.0, akuisisi batas BIG, OSM, BPS, Sentinel-2B L2A, pembangunan skema `gis.*`, proyek QGIS Tahap 3–4, serta perhitungan bobot kandidat AHP kelompok (`CR = 0,091319`). | Diverifikasi melalui pemeriksaan langsung ketua kelompok pada HeidiSQL, QGIS Desktop (`klojen-tahap4.qgz`), serta audit transisi Tahap 4.1 oleh Antigravity. Riwayat penggunaan Hermes dipertahankan utuh. |
| 3 | **Google Antigravity** | **Tahap 4.1–16** (Finalisasi Survei, GLCM & Klasifikasi, Kriteria C1–C5, Entropy, WP, Sensitivitas, Moran/LISA, PCA, Evaluasi & McNemar, WebGIS, Instrumen Tahap 12, 4 Peta A3, Eksperimen Individual, Artikel Ilmiah, dan Paket Pengumpulan) | Implementasi kode Python/SQL/Node.js/Leaflet, eksekusi komputasi spasial & statistik nyata, pembuatan 4 layout peta A3 via PyQGIS, eksperimen personal berbasis NIM (`Erai *0088`), penyusunan draf artikel ilmiah (DOCX/PDF 10 halaman), pengujian otomatis Python/API/Browser, dan validasi paket ZIP. | Seluruh keluaran diverifikasi dengan `unittest` Python, `node --test` WebGIS API, pengujian browser langsung, inspeksi visual PNG peta A3, audit `pg_restore --list`, uji `restore` database terpisah, dan pemeriksaan jumlah halaman PDF via `pypdf`. |

---

## 2. Contoh Ringkasan Prompt Utama
1. **Tahap 4.1 & 5:** Audit transisi Hermes ke Antigravity, penyempurnaan kebijakan validasi survei 8 dimensi, ekstraksi fitur spektral + GLCM 5×5 Sentinel-2B, pelatihan RF vs SVM independen.
2. **Tahap 6–8:** Pembuatan 5 raster skor C1–C5 (10 m, EPSG:32749), pembobotan AHP vs Shannon Entropy, perhitungan Weighted Product (`S`, `V`), analisis sensitivitas OAT ±20%, dan seleksi 15 kandidat lokasi.
3. **Tahap 9–11.1:** Global Moran's I & LISA terkoreksi FDR Benjamini–Hochberg, PCA & K-Means PC1 11 kelurahan, evaluasi akurasi & uji McNemar, pembangunan WebGIS PostGIS/Leaflet, perbaikan basemap Esri, layer sensitivitas aktual, dan perbaikan legenda QGIS.
4. **Tahap 12–16:** Instrumen validasi 15 lokasi narasumber, 4 peta kartografi A3 ber-inset Kota Malang, eksperimen personal NIM + laporan individu DOCX/PDF, draf artikel ilmiah Jurnal RESTI (SINTA 2) 10 halaman, audit keamanan *allowlist* DB publik, demo dosen, dan 5 paket ZIP.

---

## 3. Tanggung Jawab Akhir Mahasiswa
Mahasiswa tetap bertanggung jawab penuh untuk:
- Memeriksa ulang seluruh isi artikel ilmiah, peta A3, dan laporan individu sebelum pengumpulan.
- Melengkapi NIM resmi 3 anggota lainnya (`Firman`, `Hafiz`, `Farah`) serta menjalankan `RUN_INDIVIDUAL.bat`.
- Menulis manual perhitungan tangan WP 3 sel & AHP 3×3 di kertas, mengisi jurnal kerja harian dan refleksi pribadi, serta menyebarkan formulir validasi 15 lokasi ke narasumber bila waktu memungkinkan.
- Melakukan `git commit` dan `git push` secara mandiri setelah memeriksa seluruh perubahan.
