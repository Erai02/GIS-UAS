# Tahap 3 — impor publik Klojen

Jalankan dari `D:\Project\GIS` di PowerShell dengan `.venv` proyek. Gunakan **satu** mode; tanpa argumen program berhenti. Semua perintah sukses mencetak satu objek JSON ke stdout (uji unit mencetak ringkasan uji). Kode keluar bukan nol berarti gagal. Tidak ada file keluaran data baru dan tidak ada berkas sumber yang ditimpa.

| Kapan | Perintah |
|---|---|
| Sekarang, tanpa `.env` atau PostgreSQL | `.\.venv\Scripts\python.exe database\import_public.py --offline` |
| Uji regresi tanpa basis data | `.\.venv\Scripts\python.exe database\test_tahap3.py` |
| Sekali saja, setelah bootstrap admin | `.\.venv\Scripts\python.exe database\import_public.py --import` |
| Setelah commit, verifikasi ulang tanpa menulis | `.\.venv\Scripts\python.exe database\import_public.py --qa` |

**Prasyarat live.** Admin menyediakan PostgreSQL di `127.0.0.1:5432`, basis data `uas_gis_klojen`, PostGIS di skema `public`, dan skema **kosong** `gis` milik `klojen_app`. Aplikasi tidak perlu superuser atau hak `CREATE` pada basis data. Sediakan kelima variabel `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD` di `.env` akar; empat yang pertama harus sama dengan target di atas. Jangan masukkan sandi ke baris perintah. Jangan menjalankan `schema.sql` secara terpisah: impor menggunakannya dalam transaksi yang sama dengan data dan QA.

**Perlindungan.** Pengimpor memvalidasi input sebelum koneksi, memeriksa identitas sesi dan pemilik skema, lalu mengambil kunci transaksi antarproses impor. Skema yang sudah berisi objek ditolak sebelum DDL. Tidak ada `DROP`, pembersihan, `IF NOT EXISTS`, append atau penggantian otomatis. DDL, indeks, metadata, baris dan QA sebelum commit adalah satu transaksi. Jika ada kesalahan sebelum commit, transaksi dibatalkan. Bila koneksi terputus saat konfirmasi commit, jangan menebak hasil atau membersihkan skema; gunakan `--qa` untuk memeriksa keadaan aktual. Mode QA ditujukan untuk snapshot tahap 3, bukan data yang telah disunting pada tahap berikutnya.

**Tujuan.** CRS `geom` EPSG:32749, 2D dan meter; tiap tabel spasial memiliki PK `id`, FK `metadata_id` ke `gis.metadata_dataset(id)`, pengecekan validitas dan indeks GiST. Enam tabel bersumber dari GPKG: `batas_kecamatan` (1), `batas_kelurahan` (11), `jaringan_jalan` (3.163), `persimpangan_jalan` (2.246), `poi` (1.788), `kepadatan_penduduk` (11). Nama kolom sumber menjadi huruf kecil; `source_fid` adalah FID GPKG asli, bukan `id` lokal. Atribut sumber tetap berupa kolom bertipe, termasuk kode PUM teks dan ID OSM bigint. `penduduk_jiwa` adalah jumlah orang; `kepadatan_jiwa_per_km2` adalah kepadatan terbitan, bukan nilai untuk dijumlahkan. `titik_survei` dan `tutupan_lahan` masing-masing nol baris: tidak ada ekspor survei yang disahkan atau hasil klasifikasi.

`metadata_tahap3.json` mengikat sumber, periode, lisensi, dokumen, jalur, layer, hash dan jumlah acuan. Baris `sentinel_2b_l2a` di katalog DB memuat lima aset dari manifest scene termasuk jalur TIFF, URL, checksum lokal, resolusi, ukuran, skala, offset dan NoData (`detail -> 'aset'`). B02/B03/B04/B08 adalah band optik 10 m; SCL adalah masker mutu 20 m, bukan tutupan lahan. Piksel tetap di GeoTIFF lokal; tidak perlu ekstensi PostGIS Raster. Lihat `../docs/inventaris-tahap2.md` dan dokumen per sumber yang ditunjuk katalog.

**Bukti dan batas verifikasi.** Mode luring memeriksa SHA-256 input olahan, enam layer, geometri/CRS, cakupan kecamatan, join poligon, nilai per kelurahan terhadap CSV BPS, serta hash dan grid kelima jendela Sentinel. Ini bukan pengunduhan ulang, validasi lapangan, atau uji server. Saat live, QA mencocokkan sembilan rekaman metadata dan kedelapan jumlah baris, tipe/SRID/dimensi/GiST, FK metadata pada data, serta semua atribut dan WKB enam layer menurut FID. `--qa` mengulangnya pada satu snapshot hanya-baca. Kueri analisis, bootstrap, role, aplikasi dan cadangan bukan bagian tahap ini.
