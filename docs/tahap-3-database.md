# Tahap 3 — database Klojen, catatan verifikasi langsung

Status database: impor, QA pascacommit, SQL, akses Python dan Node, backup dan uji pulih terpisah berhasil. Tidak ada tahap analisis yang dijalankan.

## Runtime dan akses

- Distribusi Windows x64 EDB PostgreSQL 17.12: `postgres`, `psql`, `pg_dump`, `pg_restore` dari major yang sama di `data/local-pg/pgsql/bin/`. PostGIS 3.7.0 dari bundle resmi OSGeo pg17. `PostGIS_Full_Version()` berhasil (GEOS 3.15.1, PROJ 9.8.1). `postgis_raster` tidak diperlukan: raster asli tetap GeoTIFF dan dicatat sebagai metadata.
- Persetujuan terakhir: klaster privat proyek, tanpa layanan Windows, karena profil firewall Private/Public nonaktif saat diperiksa. Tidak ada perubahan firewall. Autentikasi SCRAM sebelum start pertama; proses PostgreSQL hanya mendengarkan 127.0.0.1:5432. Database `uas_gis_klojen`, schema `gis`, role login `klojen_app` memiliki schema proyek, bukan pemilik database, bukan superuser/CREATEDB/CREATEROLE. Role admin terpisah; `.env` dan direktori runtime/rahasia dibatasi ACL pengguna lokal dan SYSTEM, dikecualikan dari Git. Tidak perlu mengirim password ke chat.
- Saat sudah berjalan, jangan pernah menjalankan `init` atau `provision` ulang. Dari akar repo: `.venv/Scripts/python database/local_cluster.py status`; jika berhenti, `... local_cluster.py start`; untuk berhenti secara normal `... local_cluster.py stop`. Tidak otomatis start saat boot Windows. Jangan memindahkan direktori klaster ketika server aktif.
- Python proyek (psycopg) dan Node.js (`web/node_modules/pg`) telah login sebagai `klojen_app`, memeriksa `current_database()`, `current_user`, `SELECT 1`, dan `PostGIS_Lib_Version()` langsung. Uji ini sendiri belum membuktikan impor.
- HeidiSQL: New session → PostgreSQL (TCP/IP, libpq), host `127.0.0.1`, port `5432`, user `klojen_app`, database `uas_gis_klojen`. Isi password role aplikasi dari `.env` hanya di GUI lokal, klik Open, jalankan `SELECT current_database(), current_user, PostGIS_Full_Version();`, lalu buka schema `gis`. Koneksi GUI belum diklaim berhasil. HeidiSQL, Git, Python, dan Node.js tidak diinstal ulang.

## Akuisisi dan kendala

- Paket di `data/local-installers/` tidak masuk Git. Installer EDB `.exe` sudah lengkap dan cocok SHA-256 dengan manifest winget, **tidak dijalankan**. ZIP EDB yang dipakai memiliki SHA-256 lokal `a8cc32b7b87f849fe02f53a07a08f5f3fea1941bd607d347f1454e0502806a08`. Sumber: https://www.postgresql.org/download/windows/ dan https://get.enterprisedb.com/postgresql/postgresql-17.12-4-windows-x64-binaries.zip .
- Installer GUI PostGIS `.exe` terputus (curl 28, 51.543.747 dari 73.041.262 byte); **jangan jalankan berkas parsial itu**. Paket ZIP alternatif di https://download.osgeo.org/postgis/windows/pg17/ selesai 83.936.374 byte dan cocok MD5 yang diterbitkan `c5af0daa431ced18810fa8778814f73e`. File bundle yang diperlukan ditambahkan hanya ke instalasi proyek, tidak menimpa DLL EDB yang sudah ada. `CREATE EXTENSION IF NOT EXISTS postgis` berhasil di DB proyek.
- File infrastruktur: `database/local_cluster.py`, `.env.example` (nama DB diperbarui), `.env` privat dan runtime di `data/local-pg/`. Tidak ada commit/push. Cadangan klaster bukan pengganti dump proyek.

## Hasil integrasi terukur

`import_public.py --offline`, `--import`, lalu `--qa` pada koneksi baru: berhasil. Enam layer terisi, dua tabel tersedia tetapi kosong. Seluruhnya memiliki SRID 32749, PK, FK metadata, constraint geometri dan indeks GiST. QA live membandingkan atribut serta WKB dengan GPKG dan memeriksa nol geometri invalid, kosong, atau NULL pada data yang diimpor. Jumlah pascacommit:

| Tabel schema gis | Fitur | Geometri |
|---|---:|---|
| batas_kecamatan | 1 | Polygon |
| batas_kelurahan | 11 | Polygon |
| jaringan_jalan | 3163 | MultiLineString |
| persimpangan_jalan | 2246 | Point |
| poi | 1788 | Point |
| kepadatan_penduduk | 11 | Polygon |
| titik_survei | 0 | Point; menunggu KoboToolbox |
| tutupan_lahan | 0 | MultiPolygon; menunggu klasifikasi |

`metadata_dataset`: 9 record, termasuk Sentinel eksternal. `metadata_tahap3.json` dan `metadata_provenansi.json` digabung saat impor; tahun, unduhan, wilayah/resolusi, CRS, asal, atribusi dan keterbatasan tercatat. Tanggal akuisisi tunggal yang tidak diketahui dibiarkan NULL; periode statistik/edisi/snapshot dicatat terpisah. C2 tetap kepadatan terbitan `kepadatan_jiwa_per_km2`, bukan jumlah penduduk; jumlah pendukung 100.705 jiwa sesuai CSV. Lima GeoTIFF dan grid/hash berhasil diverifikasi, bukan hasil klasifikasi.

`database/spatial_queries.sql`: tujuh SELECT dijalankan pada data publik dengan transaksi hanya baca melalui psql. Contoh bukti (bukan temuan survei): simpang OSM 298729409 → POI terdekat way/604829643 sejauh 42,69 m; POI node/10012587005 → simpang 604401851 sejauh 66,79 m, berada pada kelurahan 35.73.02.1001. Radius 250 m dari simpang pertama menghasilkan 18 POI; daftar ID dan jarak tersedia dengan menjalankan ulang SQL. Irisan jalan bermotor dihitung untuk 11 kelurahan; way 125285018 menyentuh garis batas kelurahan 35.73.02.1001. Kueri yang memakai titik lapangan sebagai lokasi asal **belum** diuji terhadap survei.

Python `.venv/Scripts/python database/tahap3.py smoke`: GeoPandas membaca 11 kelurahan valid di EPSG:32749. Node `node web/smoke-db.cjs --live`: pg dan konversi GeoJSON pada layer nyata berhasil. `database/test_tahap3.py`: tiga uji luring lulus.

Backup tahap persiapan: `database/backup/klojen_f42ea71a0a2d405f84e396c3767ec934.dump`, SHA-256 `6202d486796e14b3fb106731d2c706643e954275847d0e00d6f1f1240128a196`. Format custom skema gis; bukan backup seluruh cluster, bukan dump final UAS; tidak memuat role/kredensial, isi survei privat, atau file TIFF eksternal. `pg_restore --list`, pembacaan seluruh arsip dan pencocokan SHA berhasil. Uji pemulihan nyata berhasil ke DB baru `klojen_uji_b0ba6511353242879bbcd6a84b7d6e95`: ekstensi disiapkan di sana, lalu diuji 8 layer, metadata, jumlah/SRID/geometri, jumlah penduduk dan lima kueri awal. DB uji dipertahankan terpisah; DB utama tidak ditimpa. Untuk membuat dump baru: `.venv/Scripts/python database/tahap3.py --pg-bin data/local-pg/pgsql/bin backup`.

Berkas tambahan: `database/schema.sql`, `import_public.py`, `metadata_tahap3.json`, `metadata_provenansi.json`, `qa_offline_tahap3.json`, `README-tahap3.md`, `test_tahap3.py`, `spatial_queries.sql`, `tahap3.py`, dump dan pendamping `.sha256`; `web/db.cjs`, `web/smoke-db.cjs`. Installer PostGIS GUI parsial berganti akhiran menjadi `.exe.partial`.

## QGIS LTR dan Sentinel

MSI resmi QGIS 3.44.16-1 LTR selesai diunduh (583.487.488 byte), cocok dengan SHA-256 resmi `6d1dc453ab537b2bba53194e6d240d9aa56e04d4a08b6194aebc2c0176562621`. Wizard interaktif dibuka melalui msiexec. Peluncuran installer bukan bukti instalasi selesai. Berkas berada di `C:\Users\Erai\AppData\Local\hermes\cache\scratch\qgis-ltr-iylRdbUD\QGIS-OSGeo4W-3.44.16-1.msi` (cache sementara). Pengguna menangani wizard/UAC. Pembaruan sesudah instalasi: registri Windows dan runtime QGIS melaporkan 3.44.16 Solothurn. Generator berhasil menulis `maps/klojen-tahap3.qgz`; `docs/stage3-qgis/verify_live.py` membukanya kembali di PyQGIS dengan 11 layer valid dan EPSG:32749, kemudian membaca seluruh fitur kedelapan layer PostGIS memakai provider `postgres` dalam modus hanya-baca. Jumlah setiap tabel sesuai tabel QA di atas. Layer database diuji terpisah di memori, bukan disimpan dalam QGZ. Ini uji runtime tanpa inspeksi visual GUI. Proyek sudah dibuat; tidak perlu menjalankan generator lagi. Untuk pemeriksaan visual, buka langsung `maps\klojen-tahap3.qgz` di QGIS Desktop. Panduan terperinci: `docs/qgis-tahap3.md`; generator dan uji: `docs/stage3-qgis/`.

Uji independen `check.py --remote`: 6 layer GPKG dan 5 raster lokal lolos pemeriksaan, cakupan kecamatan dan grid EPSG:32749 konsisten. Pada scene asli yang sama, B11 dan B12 (SWIR 20 m) terdaftar dan URL masing-masing menjawab HTTP 200; keduanya tidak ada di arsip lokal, tidak diunduh, dan tidak menggantikan band yang sudah ada. Ini bukan klasifikasi tutupan lahan.

## Deklarasi penggunaan AI — untuk ditinjau tim

Hermes Agent (GPT) dipakai untuk menyiapkan klaster lokal, mengintegrasikan data publik, menyiapkan SQL serta menguji koneksi/integritas. Contoh instruksi aktual: “Pengujian teknis dapat menggunakan fitur publik asli yang telah tersedia dan harus ditandai sebagai pengujian koneksi atau fungsi, bukan hasil survei.” Mahasiswa harus mendeklarasikan bantuan yang benar-benar dipakai serta mengonfirmasi batas penggunaan dengan dosen; bukan jurnal mahasiswa atau klaim bahwa kueri sudah digunakan dalam analisis UAS.
