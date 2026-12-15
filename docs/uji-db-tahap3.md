# Uji database tahap 3 — Klojen

Jalankan dari `D:\Project\GIS` dengan PowerShell. Gunakan `.venv` proyek dan dependensi di `web/node_modules`. Uji baca memerlukan bootstrap, PostGIS di `public`, impor tahap 3, serta `.env` lokal: `PGHOST=127.0.0.1`, `PGDATABASE=uas_gis_klojen`, `PGUSER=klojen_app`, port aktual dan sandi lokal. Jangan tampilkan isi `.env` atau masukkan sandi ke argumen perintah.

```powershell
$py = '.\.venv\Scripts\python.exe'
$cli = '.\database\tahap3.py'
$bin = 'C:\Program Files\PostgreSQL\17\bin' # ganti dengan direktori bin yang dipakai
# Luring: tidak membaca .env atau membuka koneksi database
& $py $cli --help
node --check web/db.cjs
node --check web/smoke-db.cjs
```

**Setelah siap dan diizinkan**, jalankan uji baca berikut secara terpisah. Opsi `--pg-bin` boleh dihilangkan jika klien versi yang sesuai sudah ada di PATH.

```powershell
& $py $cli smoke
node web/smoke-db.cjs --live
& $py $cli --pg-bin $bin sql
```

Python membaca `gis.batas_kelurahan` sebagai GeoDataFrame dan memeriksa 11 kode unik, CRS dan geometri. Node memakai pool backend (`require('./db.cjs').createPool()` dari `web`), memeriksa role, target, mode baca, versi PostGIS dan 11 kelurahan. Ini bukan pengujian HTTP atau WebGIS.

`database/spatial_queries.sql` berisi lima SELECT: POI terdekat dari simpang, kepadatan kelurahan di lokasi POI, panjang jalan bermotor per kelurahan, simpang terdekat dari POI, dan jumlah POI dalam radius 250 m beserta luas buffer di dalam Klojen. Satuan jarak dan luas adalah m dan m² pada EPSG:32749. Dua objek berbeda bisa berimpit sehingga jarak nol tetap sah. Radius ini hanya parameter uji. Titik survei belum tersedia untuk analisis dan tutupan lahan belum diklasifikasi; POI maupun simpang **bukan** titik survei pengganti.

### Backup dan uji pulih (opsional, tidak otomatis)

```powershell
& $py $cli --pg-bin $bin backup
$arsip = Read-Host 'Nama klojen_….dump yang dicetak backup (tanpa path)'
& $py $cli --pg-bin $bin verify $arsip
```

`backup` membaca skema `gis` dan membuat arsip format custom serta berkas SHA-256 bernama unik di `database/backup/`. Struktur `titik_survei` disimpan tanpa isinya. Ini **bukan** backup seluruh klaster, kredensial, ekstensi, atau raster eksternal. `verify` tanpa koneksi memeriksa hash, daftar tabel, dan keterbacaan seluruh arsip. Hash bukan bukti asal: gunakan hanya arsip buatan sendiri di direktori privat. Jangan commit arsip. Jika gagal, berkas parsial tidak ditimpa atau dihapus.

**Hanya jika menyetujui pembuatan satu DB uji baru:** sediakan role admin lokal terpisah yang dapat membuat database milik `klojen_app` dan memasang PostGIS. Simpan kredensial admin dalam berkas pgpass di luar repo, dengan ACL privat, berlaku untuk DB `postgres` dan DB uji pada host/port yang sama. Jangan beri `CREATEDB` ke `klojen_app`.

```powershell
$admin = Read-Host 'Nama role admin lokal'
$passfile = Read-Host 'Path lengkap berkas pgpass admin privat'
& $py $cli --pg-bin $bin restore-test $arsip --create-new-db --admin $admin --pgpass-admin $passfile
```

Perintah memverifikasi arsip, membuat `klojen_uji_<UUID>` dari `template0`, memasang PostGIS di sana, lalu memulihkan sebagai role aplikasi dalam satu transaksi. Tidak ada opsi untuk memilih target lama, menimpa atau menghapus DB. DB uji tetap ada jika pemeriksaan gagal. Uji pulih mencocokkan jumlah baris snapshot tahap 3, geometri/SRID delapan layer, metadata dan total penduduk, lalu menjalankan kelima kueri. Keberhasilan `verify` saja tidak membuktikan pemulihan berhasil.
