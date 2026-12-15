# Klojen — integrasi QGIS tahap 3

**Status data (15 Desember 2026):** enam layer vektor dari tiga GeoPackage terbaca, geometri valid dan tidak kosong; lima GeoTIFF terbaca dan SHA-256 cocok dengan manifest tahap 2. Ini pemeriksaan dengan `.venv`, bukan bukti bahwa QGIS Desktop sudah terpasang. Lihat [hasil pemeriksaan](stage3-qgis/check-results.json) untuk jalur absolut, jumlah fitur, ukuran piksel, hash, dan waktu UTC.

## Periksa ulang, buat, lalu buka proyek

PowerShell biasa, bukan Administrator:

```powershell
Set-Location D:\Project\GIS
.\.venv\Scripts\python.exe -B .\docs\stage3-qgis\test_stage3.py
.\.venv\Scripts\python.exe -B .\docs\stage3-qgis\check.py --remote
# Setelah wizard instalasi QGIS selesai (gunakan Python bawaan QGIS, bukan .venv):
& .\docs\stage3-qgis\build.ps1
# Hanya setelah build melaporkan 11 layer valid:
Invoke-Item .\maps\klojen-tahap3.qgz
```

Jika PowerShell tidak mengizinkan skrip, jalankan launcher `.bat` bawaan QGIS langsung, misalnya `& 'C:\Program Files\QGIS 3.44.16\bin\python-qgis-ltr.bat' -B 'D:\Project\GIS\docs\stage3-qgis\build.py'` (sesuaikan direktori instalasi; beberapa paket memakai `python-qgis.bat`). Jangan mengubah execution policy sistem. Generator menolak menimpa `maps\klojen-tahap3.qgz`. Generator menulis ke berkas sementara di `maps`, membuka kembali, memeriksa CRS dan kesebelas layer, lalu menerbitkan hasil dengan hard link (perlu volume yang mendukung hard link, misalnya NTFS). Proyek menggunakan jalur relatif: pertahankan posisi `maps/` terhadap `data/processed/`.

Pada pembukaan pertama, batas kecamatan tampil di atas B04. Aktifkan layer lain sesuai kebutuhan. Di **Project Properties → CRS**, periksa `EPSG:32749`; tidak boleh ada layer rusak. Ini pemeriksaan visual tersendiri, bukan bagian dari tes `.venv`.

## Grid dan ketersediaan SWIR

- B02/B03/B04/B08: 722 kolom × 890 baris pada 10 m. SCL bawaan produk: 361 × 445 pada 20 m. Semua north-up, asal kiri atas dan batas sama `(675220, 9113660, 682440, 9122560)` m dalam EPSG:32749. Sel SCL sejajar dengan blok 2 × 2 piksel optik. Jendela mencakup seluruh kecamatan, bukan hasil clip poligon. Tidak ada resampling atau klasifikasi.
- [Item Earth Search](https://earth-search.aws.element84.com/v1/collections/sentinel-2-c1-l2a/items/S2B_T49MFM_20261011T024748_L2A): `swir16` = B11 dan `swir22` = B12, keduanya 20 m. GET hanya untuk metadata STAC, HEAD 200 untuk masing-masing objek TIFF. Ini membuktikan endpoint tersedia, bukan validasi piksel atau checksum objek. Tidak ada berkas raster/rentang B11/B12 yang cocok di direktori raw dan processed **scene ini**. Tidak ada band yang diunduh atau diganti.

## Windows LTR dan integritas installer

[Panduan resmi QGIS](https://qgis.org/resources/installation-guide/) dan [halaman unduh](https://qgis.org/download/) menyatakan **3.44.16 Solothurn** sebagai LTR saat diperiksa. Ambil [MSI Windows](https://download.qgis.org/downloads/QGIS-OSGeo4W-3.44.16-1.msi) dan [checksum resmi](https://download.qgis.org/downloads/QGIS-OSGeo4W-3.44.16-1.sha256sum), bukan paket Latest atau nightly. SHA-256 yang diterbitkan: `6d1dc453ab537b2bba53194e6d240d9aa56e04d4a08b6194aebc2c0176562621`. Gunakan `Get-FileHash -Algorithm SHA256 -LiteralPath $msi` dan cocokkan sebelum membuka. Pengguna sendiri menangani wizard dan UAC.

## PostGIS opsional — hanya baca, tidak diperlukan untuk proyek lokal

Setelah pengguna menyiapkan PostgreSQL/PostGIS dan memuat tabel, gunakan **Browser → PostgreSQL → New Connection**. Gunakan endpoint yang disetujui dan akun khusus yang bukan pemilik tabel, tanpa hak CREATE/INSERT/UPDATE/DELETE, hanya CONNECT, USAGE schema `gis` dan SELECT untuk tabel yang diperlukan. Jangan salin `.env`, jangan simpan password dalam proyek; gunakan prompt lokal atau Authentication Manager. Pilih `gis.batas_kecamatan`, `gis.batas_kelurahan`, `gis.jaringan_jalan`, `gis.persimpangan_jalan`, `gis.poi`, `gis.kepadatan_penduduk`; kolom geometri `geom`. Jangan mengimpor atau mengedit tabel dari QGIS. Penanda read-only di klien bukan pengganti pembatasan hak di server.

Contoh verifikasi di SQL Window dengan akun tersebut (tidak dijalankan saat persiapan):

```sql
BEGIN READ ONLY;
SELECT f_table_name, f_geometry_column, srid, type
FROM public.geometry_columns
WHERE f_table_schema = 'gis' AND f_geometry_column = 'geom'
ORDER BY f_table_name;
SELECT count(*) AS fitur, min(public.ST_SRID(geom)) AS srid_min,
       max(public.ST_SRID(geom)) AS srid_max FROM gis.batas_kelurahan;
ROLLBACK;
```

Untuk salinan tahap 2 yang sudah dimuat, harapkan 11 fitur kelurahan dan kedua SRID 32749. Koneksi aktual kini juga diuji oleh `stage3-qgis/verify_live.py` memakai Python bawaan QGIS 3.44.16: proyek final terbuka dengan 11 layer valid di EPSG:32749, provider PostgreSQL membaca 8 layer di schema gis, dan seluruh jumlah fitur cocok. Tidak ada password atau layer DB yang disimpan ke QGZ; pembukaan visual Desktop tidak diuji oleh skrip. Tidak ada DDL, instalasi database, atau pembacaan kredensial.
