# SIG Klojen — Analisis Kesesuaian Lokasi Titik Jemput Transportasi Daring

Proyek UAS **Sistem Informasi Geografis** — **Objek #3 (Titik Jemput Transportasi Daring)** di **Kecamatan Klojen, Kota Malang** (11 kelurahan; luas rasterisasi `874,21 ha`; grid kanonis `10 × 10 m` = `87.421` sel valid pada `EPSG:32749`).

**Tim Peneliti:** Erai Bagusalim (`*0088`) · Firman Fadilah Noor (`*0083`) · Hafiz Fiqul Ahmad (`*0153`) · Farah Aufa Huwaidah (`*0197`)  
**Tenggat:** 16 Desember 2026 | **AI Coding Agent:** Tahap 1–4 (*Hermes Agent*), Tahap 4.1–16.1 (*Google Antigravity*) — lihat [Deklarasi Penggunaan AI](docs/deklarasi-penggunaan-ai.md).

---

## 1. Status Penelitian & Ringkasan Hasil Aktual (Tahap 1–16.1)

| Tahap / Komponen | Hasil Aktual Terverifikasi | Dokumentasi |
|---|---|---|
| **Tahap 1–4.1 · Data, PostGIS & Survei** | PostgreSQL 17.12 / PostGIS 3.7.0 (`uas_gis_klojen`, schema `gis`), 101 kiriman + 101 foto KoboToolbox asli (100% dalam Klojen), audit 8 dimensi (`95` kandidat WP, `19` kandidat citra), 7 kueri SQL spasial aktual. | [Tahap 3](docs/tahap-3-database.md) · [Tahap 4.1](docs/tahap-4.1-finalisasi-survei.md) · [Audit & 7 SQL](docs/audit-ketentuan-uas.md) |
| **Tahap 5 · Sentinel-2B + GLCM (C4)** | Scene `S2B_T49MFM_20261011T024748_L2A` (11 Okt 2026), 16 fitur (6 band + NDVI/NDBI/NDWI + 7 GLCM 5×5 B08), RF vs SVM independen (`0` titik survei masuk latih). Baseline `tahap5-svm-v1`: Terbangun `725,24 ha (82,96%)`, Vegetasi `144,38 ha (16,52%)`, Lahan Terbuka `4,59 ha (0,53%)`. | [Tahap 5](docs/tahap-5-sentinel-glcm-klasifikasi.md) |
| **Tahap 6 · Lima Kriteria (C1–C5)** | Grid kanonis `569 × 321` (`10 m`, `EPSG:32749`), seluruh skor searah positif (1–5) tersimpan di [reclassification_config.json](analysis/criteria/reclassification_config.json): C4 Terbangun=`4`, Lahan Terbuka=`3`, Vegetasi=`1`; C5 konflik `<15 m` (`2`), optimal `15–<40 m` (`5`). | [Tahap 6](docs/tahap-6-raster-kriteria.md) |
| **Tahap 7 · Pembobotan AHP vs Entropy** | AHP gabungan 4 narasumber (`CR = 0,091319 < 0,10`; `C3 = 0,2973`, `C1 = 0,2080`) vs Shannon Entropy (`C2 = 0,3654`, `C4 = 0,2113`; Spearman `ρ = −0,90`). Matriks AHP individual `N1–N4 > 0,10` dicatat jujur. | [Tahap 7](docs/tahap-7-pembobotan-ahp-entropy.md) |
| **Tahap 8 · Weighted Product & Sensitivitas** | WP-AHP: Tinggi `380,61 ha (43,54%)`, Sedang `438,86 ha (50,20%)`, Rendah `54,74 ha (6,26%)`. Beda AHP vs Entropy `22,75%`. OAT ±20% (10 skenario): **`78.191` sel (`89,44%`) stabil**, **`9.230` sel (`10,56%`) sensitif**, `349,54 ha` Tinggi stabil -> **15 kandidat (`KND_01–KND_15`)**. | [Tahap 8](docs/tahap-8-weighted-product-sensitivitas.md) |
| **Tahap 9 · Moran's I, LISA & PCA** | Global Moran's I raster = `0,852645` (`p = 0,0010`); LISA FDR `27.037` sel (`30,93%`: HH `143,25 ha`, LL `125,95 ha`); Moran kelurahan `0,024603` (`p = 0,508`, efek skala MAUP); PCA 11 kelurahan `75,08%` (`k = 3`, silhouette `0,6106`). | [Tahap 9](docs/tahap-9-moran-lisa-pca.md) |
| **Tahap 10 · Evaluasi & McNemar** | Uji sementara (foto `0/101`): Citra Tier 1 (`n=15`) SVM `73,33% (κ=0,2500)` vs RF `40,00% (κ=0,0690)`, McNemar `p=0,1250`; Tier 2 (`n=19`) SVM `73,68% (κ=0,2963)` vs RF `47,37% (κ=0,1593)`, `p=0,1797`; WP (`n=95`) AHP `51,58% (κ=0,0700)` vs Entropy `40,00% (κ=0,0568)`, `p=0,0522`. | [Tahap 10](docs/tahap-10-evaluasi-akurasi.md) |
| **Tahap 11 & 11.1 · WebGIS** | Express + PostGIS + Leaflet, 12 layer publik, basemap Esri, filter AHP/Entropy/Sensitivitas aktual (`66` poligon), kueri radius `ST_DWithin`, masukan publik, SSL produksi `verify-full`, allowlist dump publik bebas PII. **Status publik:** belum dideploy ke cloud (paket siap di `submission/webgis-public-deploy/`). | [WebGIS](docs/tahap-11-webgis.md) · [Deployment](docs/panduan-deployment-webgis.md) |
| **Tahap 12 · Validasi 15 Lokasi** | Instrumen XLSX, HTML & Google Forms + pipeline impor bertahap beraudit lulus uji. **Status:** `0` jawaban narasumber (*menunggu data*). | [Tahap 12](docs/tahap-12-validasi-rekomendasi.md) · [GForm](docs/rancangan-gform-validasi-15-lokasi.md) |
| **Tahap 13 · Empat Peta A3** | 4 peta A3 Portrait (`297 × 420 mm`) PDF + PNG 300 DPI + `maps/klojen-peta-final.qgz`, inset resmi 5 Kecamatan Kota Malang (BIG 2026), legenda bersih tanpa `Band 1`. | [Tahap 13](docs/tahap-13-peta-A3.md) |
| **Tahap 14 · Tugas Individu (4/4 NIM)** | Eksperimen penuh + kontrol bobot 10 m + peta 3 sel + laporan Word/PDF untuk **seluruh 4 anggota** (`Erai *0088`, `Firman *0083`, `Hafiz *0153`, `Farah *0197`). | [Tahap 14](docs/tahap-14-eksperimen-individu.md) |
| **Tahap 15–16.1 · Artikel, Demo & ZIP** | Draf artikel ilmiah **8 halaman A4** mengacu template resmi **Jurnal RESTI (SINTA 2)** (DOCX + PDF Word COM 100% identik, `0` header browser, `23` referensi), Demo Live Dosen (`~1,2 dtk`), Master Launcher `RUN_PROJECT.bat`, dan **5 arsip ZIP** non-destruktif. | [Artikel](docs/tahap-15-artikel-ilmiah.md) · [Finalisasi](docs/tahap-16-finalisasi.md) · [Demo](docs/panduan-demo-dosen.md) |

---

## 2. Prasyarat Sistem, Instalasi, & Konfigurasi

- **OS & Software:** Windows 10/11 x64, Python 3.11.9, Node.js ≥ 22, PostgreSQL 17.12 + PostGIS 3.7.0, QGIS LTR 3.44.16, HeidiSQL (opsional).
- **Instalasi dari clone baru / hasil ekstraksi ZIP (`project/`):**
  ```powershell
  py -3.11 -m venv .venv
  .\.venv\Scripts\python.exe -m pip install -r requirements.txt
  npm ci --prefix web
  copy .env.example .env
  ```
- **Konfigurasi Environment:**
  - Development lokal: lengkapi `.env` dari [.env.example](.env.example) (`PGHOST=127.0.0.1`, `PGPORT=5432`, `PGDATABASE=uas_gis_klojen`, `PGUSER=klojen_app`, `PGPASSWORD=...`).
  - Production cloud: lihat [web/.env.production.example](web/.env.production.example) dan [Panduan Deployment WebGIS](docs/panduan-deployment-webgis.md).
- **Restore Database PostGIS:**
  - Database penelitian privat: `pg_restore --no-owner --no-acl -d uas_gis_klojen database/backup/tahap16_final_*.dump`
  - Database publik WebGIS (bebas PII): `pg_restore --no-owner --no-acl -d "$DATABASE_URL" database/backup/webgis_public_*.dump`

---

## 3. Cara Menjalankan Proyek

| Tujuan | Perintah |
|---|---|
| **Menu Utama Terpadu (Direkomendasikan)** | `.\RUN_PROJECT.bat` (menu `1–9`, `D`, `0`; mendukung mode cepat mis. `RUN_PROJECT.bat 1`) |
| **Menjalankan WebGIS Lokal** (`http://127.0.0.1:3000`) | `.\RUN_WEBGIS.bat` (tidak menghitung ulang pipeline) |
| **Menjalankan Pengujian Menyeluruh** | `.\RUN_PROJECT.bat 3` (Python `analysis` + `database` + Node API + DB smoke) |
| **Menjalankan Analisis Kelompok** | `.\RUN_TAHAP6_8.bat`, `.\RUN_TAHAP9.bat`, `.\RUN_TAHAP10.bat` |
| **Menjalankan Eksperimen Individual** | `.\RUN_INDIVIDUAL.bat` (atau `--member <slug> --nim <NIM>`) |
| **Demo Verifikasi Langsung Dosen (< 2 detik, terisolasi)** | `.\RUN_DEMO_DOSEN.bat --weight-criterion C1 --weight-delta 20 --buffer-m 150 --resolution-m 20 --spatial-weights queen` |
| **Membangun Ulang 4 Peta A3 / Artikel / 5 ZIP** | `.\RUN_TAHAP13.bat` · `.\.venv\Scripts\python.exe analysis\tahap15\build_article.py` · `.\RUN_PROJECT.bat 9` |

---

## 4. Struktur Folder & Lokasi Luaran Utama

- `analysis/` — seluruh pipeline analisis Python (`ahp`, `survey`, `remote_sensing`, `criteria`, `weighting`, `weighted_product`, `spatial_statistics`, `evaluation`, `tahap12`, `individual`, `tahap15`, `tahap16`, `demo_dosen.py`).
- `database/` — DDL, integrasi PostGIS, kueri spasial, backup privat (`snapshot_final.py`), ekspor publik allowlist (`export_webgis_public.py`), dan uji `test_tahap3.py`.
- `web/` — aplikasi WebGIS Express + Leaflet + PostGIS, `Dockerfile`, `render.yaml`, `.env.production.example`, dan `tests/api.test.cjs`.
- `docs/` — dokumentasi metodologi Tahap 1–16, bibliografi, skrip PyQGIS, audit 7 kueri SQL spasial, panduan demo, panduan deployment, dan deklarasi AI.
- **Lokasi Artefak Lokal (diabaikan Git via [.gitignore](.gitignore) demi privasi):**
  - **4 Peta A3 Final:** `maps/final/01-peta-kesesuaian-A3.{pdf,png}` s.d. `04-peta-tutupan-lahan-A3.{pdf,png}` & `maps/klojen-peta-final.qgz`.
  - **Artikel Ilmiah Kelompok:** `reports/final/artikel-ilmiah-kelompok.{docx,pdf}` & `reports/final/referensi.bib`.
  - **Laporan & Eksperimen Individu (4/4 Anggota):** `individual/{erai,firman,hafiz,farah}/laporan-individu-*.{docx,pdf}`.
  - **Paket Pengumpulan Final & 5 ZIP:** `submission/UAS_GIS_Kelompok_Klojen.zip`, `submission/UAS_GIS_Individual_{Erai,Firman,Hafiz,Farah}.zip`, `submission/CHECKLIST_UAS_FINAL.md`, `submission/webgis-public-deploy/`, serta folder terlindungi `submission/bukti_mahasiswa/`.

---

## 5. Keterbatasan Penelitian & Pekerjaan Mahasiswa Tersisa
- Konfirmasi manual 101 foto survei ditunda (`0/101` disahkan) dan GPS track `.gpx` asli belum tersedia -> evaluasi akurasi berstatus sementara.
- Jawaban narasumber validasi 15 lokasi Tahap 12 belum tersedia (`0` respons); 15 lokasi merupakan **kandidat awal model**, bukan penetapan resmi titik berhenti.
- WebGIS belum dideploy ke URL HTTPS cloud publik (menunggu hosting berotorisasi).
- Masih membutuhkan tindakan mahasiswa: melengkapi afiliasi resmi institusi pada `analysis/tahap15/article_config.json`, meminta konfirmasi dosen atas sel alternatif Erai (sel literal R9 C9–11 = NoData), menyalin hitungan tangan WP & AHP ke kertas (simpan di `submission/bukti_mahasiswa/`), serta mengisi jurnal kerja harian dan 4 refleksi pribadi.
