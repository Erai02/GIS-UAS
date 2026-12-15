# Tahap 11 — Pengembangan Aplikasi WebGIS Kecamatan Klojen

## 1. Arsitektur & Teknologi
Aplikasi WebGIS dibangun pada direktori `web/` menggunakan stack wajib proyek tanpa framework eksternal berlebihan:
- **Backend:** Node.js `v24.20.0`, Express.js `5.1.0`, `pg` `8.16.0`, `dotenv` `17.0.0`.
- **Database Spasial:** PostgreSQL `17.12` + PostGIS `3.7.0` (`uas_gis_klojen`, schema `gis`, user `klojen_app`).
  - Koneksi dipisahkan menjadi **read-only pool** (`default_transaction_read_only=on`) untuk seluruh endpoint `GET` & `smoke-db.cjs`, dan **write pool** khusus untuk `POST /api/feedback` (serta moderasi admin bila diaktifkan).
- **Frontend:** Leaflet `1.9.4` (disajikan lokal dari `/vendor/leaflet`), HTML5, CSS3 responsif, Vanilla JavaScript (ES6).
- **CRS:** Penyimpanan & perhitungan jarak spasial pada `EPSG:32749` (UTM Zone 49S, meter); pertukaran GeoJSON WebGIS pada `EPSG:4326` (urutan `[lon, lat]`).

## 2. Struktur Direktori Aplikasi (`web/`)
```text
web/
  server.cjs              # Entrypoint Express (static web/public & /vendor/leaflet, error handling)
  db.cjs                  # Connection pooling read-only & write-only dari .env lokal
  smoke-db.cjs            # Smoke test koneksi PostGIS read-only
  package.json            # Script npm start, npm run dev, npm test, npm run smoke
  middleware/
    security.cjs          # Header keamanan, rate limiter feedback, admin bearer guard, error handler
  services/
    dataService.cjs       # Kueri PostGIS berparameter (ST_Transform, ST_DWithin, ST_Distance) & artefak JSON
  routes/
    api.cjs               # Routing terstruktur /api/*
  public/
    index.html            # 6 tampilan SPA responsif (Beranda, Peta, Rekomendasi, Analisis, Masukan, Tentang)
    css/styles.css        # Desain dashboard geospasial responsif (desktop + mobile)
    js/app.js             # Peta Leaflet, lazy layer loading, filter gabungan, radius query, form feedback
  tests/
    api.test.cjs          # 8 pengujian otomatis Node test runner (API, PostGIS, filter, radius, keamanan)
```

## 3. Daftar Endpoint REST API
| Method | Endpoint | Fungsi |
|---|---|---|
| `GET` | `/api/health` | Status server, koneksi PostgreSQL, dan versi PostGIS |
| `GET` | `/api/statistics` | Statistik penelitian dinamis dari PostGIS & manifest (KPI Beranda) |
| `GET` | `/api/layers` | Katalog layer publik yang tersedia beserta catatan privasi |
| `GET` | `/api/layers/boundary` | GeoJSON batas Kecamatan Klojen (`EPSG:4326`) |
| `GET` | `/api/layers/kelurahan` | GeoJSON 11 kelurahan + ringkasan WP & kepadatan |
| `GET` | `/api/layers/suitability` | Zona kesesuaian WP (`?method=ahp\|entropy&kelurahan=&kelas=&sensitivitas=`) |
| `GET` | `/api/layers/sensitivity` | Layer status sensitivitas OAT ±20% |
| `GET` | `/api/layers/lisa` | Poligon klaster LISA (`?mode=fdr_bh\|raw_uncorrected&cluster=&kelurahan=`) |
| `GET` | `/api/layers/pca` | 11 kelurahan dengan skor PC1/PC2 & klaster PC1 |
| `GET` | `/api/layers/population` | Kepadatan penduduk 11 kelurahan |
| `GET` | `/api/layers/landcover` | Poligon tutupan lahan kandidat SVM C4 |
| `GET` | `/api/layers/roads` | Jaringan jalan bermotor (`motor = 1`, simplifikasi tampilan 3 m) |
| `GET` | `/api/layers/intersections` | Simpul persimpangan jalan (`derajat >= 3`) |
| `GET` | `/api/layers/poi` | POI pusat aktivitas (`?kategori=&kelurahan=`) |
| `GET` | `/api/recommendations` | 15 kandidat lokasi (`KND_01–KND_15`, mendukung filter `?kelurahan=&status=&q=`) |
| `GET` | `/api/recommendations/:id` | Detail 1 kandidat rekomendasi |
| `GET` | `/api/spatial/radius` | Kueri radius PostGIS (`?lat=&lon=&radius=`, `ST_DWithin` & `ST_Distance` meter di EPSG:32749) |
| `GET` | `/api/analysis/{weights,moran,pca,evaluation}` | Data terverifikasi Tahap 7–10 untuk dashboard analisis |
| `GET` | `/api/analysis/figures/:stage/:file` | Pengiriman PNG grafik hasil analisis berbasis allowlist ketat |
| `POST` | `/api/feedback` | Simpan masukan masyarakat ke `gis.masukan_masyarakat` (validasi batas Klojen via PostGIS + rate limit) |
| `GET` | `/api/feedback/summary` | Ringkasan agregat jumlah masukan per kategori/status (tanpa PII) |
| `GET/PATCH` | `/api/admin/feedback` | Moderasi admin (terkunci `503`/`401` bila `WEBGIS_ADMIN_TOKEN` tidak disetel/tidak valid) |

## 4. Fitur Utama, Keamanan & Privasi
- **12 Layer Interaktif (Lazy Loading):** Tidak mengirim 87.421 sel raster individual; menggunakan poligon agregasi zona/LISA dan simplifikasi tampilan (`ST_SimplifyPreserveTopology`) tanpa mengubah geometri analisis di PostgreSQL.
- **Filter Atribut Gabungan:** Kelurahan, kelas kesesuaian, metode bobot (AHP/Entropy), status sensitivitas, mode & kategori LISA, kategori POI, dan status kandidat — seluruhnya mengeksekusi kueri PostGIS berparameter.
- **Kueri Radius PostGIS:** Klik peta atau tombol Geolocation perangkat dengan preset `100 m`, `250 m`, `500 m`, `1000 m`, serta input bebas `25–3000 m`, menghitung jarak aktual meter pada `EPSG:32749`.
- **Masukan Masyarakat (`gis.masukan_masyarakat`):** Geometri `Point (EPSG:32749)` dengan indeks GiST, validasi berada di dalam `gis.batas_kecamatan`, panjang teks `10–1000` karakter, escaping XSS pada seluruh popup/DOM, rate limiting, dan **tidak mengubah bobot WP secara otomatis**.
- **Privasi:** Direktori statis hanya menyajikan `web/public` dan `/vendor/leaflet`. File `.env`, foto survei, NIM, CSV privat, dan backup database tidak dapat diakses melalui HTTP.

## 5. Cara Menjalankan & Status Akses
- **Prasyarat:** Klaster PostgreSQL lokal berjalan (`.\.venv\Scripts\python.exe database\local_cluster.py start`).
- **Menjalankan lewat launcher:** `.\RUN_WEBGIS.bat` (atau `cd web` lalu `npm start`).
- **Mode Lokal (Berfungsi & Terverifikasi):** `http://127.0.0.1:3000` (atau `http://localhost:3000`).
- **Mode Jaringan Lokal (LAN):** Setel `WEBGIS_HOST=0.0.0.0` sebelum menjalankan `RUN_WEBGIS.bat` (siap pakai; belum diuji antar-perangkat).
- **Deployment Publik (Internet):** **Belum dideploy ke server publik** (tidak ada hosting berotorisasi pada workspace lokal). Panduan deployment lengkap tersedia pada [panduan-deployment-webgis.md](panduan-deployment-webgis.md).
