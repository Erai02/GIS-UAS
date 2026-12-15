# Tahap 11.1 — Finalisasi WebGIS, Perbaikan Bug Code Review & Perbaikan Legenda QGIS

## 1. Perbaikan Basemap & Zoom/Extent Peta (`web/public/js/app.js`)
- **Masalah Basemap CARTO:** Basemap `cartocdn.com` menampilkan watermark *API KEY REQUIRED*. Diganti menjadi **Esri World Street Map** (default) + opsi **Esri Citra Satelit** & **OpenStreetMap** dengan penanganan `tileerror` otomatis ke basemap cadangan, atribusi sumber lengkap, dan **tanpa API key rahasia** di frontend/GitHub.
- **Masalah Zoom / Skala 30 km:** Terjadi karena `fitBounds()` sebelumnya dipanggil saat tab peta baru tampil sebelum `invalidateSize(true)`. Diperbaiki melalui fungsi `fitToKlojen()` (memanggil `invalidateSize(true)` + guard dimensi container `> 50 px` sebelum `fitBounds(..., { maxZoom: 15 })`), `minZoom: 12`, listener `window.resize`, serta sinkronisasi tombol `Fit Klojen`, `Reset Peta`, dan navigasi `Lihat Peta` dari halaman rekomendasi.

## 2. Perbaikan Bug Hasil Code Review (`web/services/dataService.cjs`, `web/db.cjs`, PostGIS)
| # | Temuan Code Review | Perbaikan yang Diterapkan |
|---:|---|---|
| 1 | `getSensitivityLayer()` memakai poligon AHP | Dipoligonisasi raster aktual `wp-sensitivity-change-frequency.tif` (`0–10`) ke tabel baru **`gis.wp_sensitivitas_zona`** (`66` poligon per kelurahan, GiST, `Stabil`: frekuensi = `0`, `Sensitif`: frekuensi `> 0`). |
| 2 | Filter stabil/sensitif belum berbasis frekuensi aktual | Filter `sensitivitas=stabil\|sensitif` pada `/api/layers/suitability?method=ahp` kini memotong geometri menggunakan `ST_Intersection` terhadap `gis.wp_sensitivitas_zona`. |
| 3 | Filter kelurahan WP-Entropy meluber | Kueri Entropy dengan parameter `kelurahan` kini menggunakan `ST_Intersection(e.geom, k.geom)` sehingga geometri terpotong tepat pada batas kelurahan. |
| 4 | Filter sensitivitas aktif saat mode Entropy | Frontend menonaktifkan `#f-sens` otomatis & menampilkan penjelasan; API mengembalikan `sensitivity_filter_ignored: true` + `sensitivity_filter_note`. |
| 5 | Status pemeriksaan foto tertulis statis di API | Dihitung dinamis dari tabel agregat **`gis.webgis_stats_publik`** (`jumlah_disahkan / jumlah_pengiriman`). |
| 6 | API publik bergantung pada tabel survei privat | `/api/statistics` dan `/api/analysis/evaluation` kini membaca `gis.webgis_stats_publik` — 0 ketergantungan pada `survei_staging`/`survei_validasi_t41`. |
| 7 | `web/db.cjs` terkunci hanya `127.0.0.1` | Diperbarui mendukung `DATABASE_URL` atau `PGHOST/PGPORT/PGDATABASE/PGUSER/PGPASSWORD` + `PGSSL` otomatis (tetap kompatibel 100% dengan `.env` lokal & `smoke-db.cjs`). |

## 3. Paket Ekspor Database Publik & Status Deployment
- Skrip [database/export_webgis_public.py](../database/export_webgis_public.py) menghasilkan dump khusus deployment publik (`25` tabel publik/analisis, diaudit lewat `pg_restore --list` dengan **0** tabel survei privat/PII).
- **Status akses:** Lokal (`http://127.0.0.1:3000`) **BERHASIL & TERVERIFIKASI** (`9/9` tes API + Browser E2E penuh: basemap Esri Malang tampil, zoom `14` / skala `500 m`, filter sensitivitas `66` poligon, Entropy disable, `Lihat Peta` zoom `17` / `100 m`, `0` error konsol/HTTP). Deployment publik internet **belum dilakukan** (menunggu hosting berotorisasi).

## 4. Perbaikan QGIS Tahap 11 (`maps/klojen-tahap11.qgz`)
- **Penyebab `nan` pada legenda Spatial Lag & Local Moran's I:** Raster tidak memiliki nilai `NaN` (`0` NaN dari `87.421` sel valid), namun `QgsSingleBandPseudoColorRenderer` yang dibuat secara terprogram tidak menetapkan `classificationMin`/`classificationMax`.
- **Perbaikan:** `docs/stage11-qgis/build.py` diperbarui untuk menetapkan rentang min/max aktual (`bandStatistics(1)`) pada seluruh renderer pseudocolor (termasuk 5 layer warisan Tahap 5–8). Hasil verifikasi PyQGIS: **`82/82` layer valid, `0` password leaks, `0` `nan_pseudocolor_renderers`**.
