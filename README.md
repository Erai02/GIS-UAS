# SIG Klojen — Kesesuaian lokasi titik jemput transportasi daring

Proyek UAS Sistem Informasi Geografis, objek 3, Kecamatan Klojen, Kota Malang. Tim beranggotakan empat mahasiswa; tenggat 16 Desember 2026. Penelitian memadukan survei lapangan, data spasial publik, penginderaan jauh Sentinel-2B, pembobotan AHP/Entropy, Weighted Product, statistik spasial (Moran/LISA/PCA), evaluasi akurasi, dan aplikasi WebGIS lokal interaktif berbasis PostGIS.

**Status per 16 Desember 2026:** Tahap 1–4 (Hermes Agent) serta **Tahap 4.1 hingga Tahap 16 (Finalisasi)** oleh **Antigravity** telah selesai dijalankan dan terverifikasi:
- **Tahap 6–8:** Lima raster kriteria C1–C5 (`10 m EPSG:32749`, 87.421 piksel valid = 874,21 ha), AHP (`CR = 0,091319`) vs Shannon Entropy (`ρ = -0,9000`), WP-AHP (Rendah 6,26% / Sedang 50,20% / Tinggi 43,54%; beda AHP vs Entropy 22,75%), dan 10 skenario sensitivitas OAT ±20% (**78.191 sel / 89,44% stabil**, **9.230 sel / 10,56% sensitif**; zona Tinggi stabil 349,54 ha; 15 kandidat `KND_01–KND_15`).
- **Tahap 9–10:** Global Moran's `I = 0,852645` (`p_perm = 0,0010`), LISA FDR (`30,93%` signifikan), PCA 11 kelurahan (`PC1+PC2 = 75,08%`, `k = 3`), evaluasi sementara citra Tier 1 (`n=15`, RF `40,00%` vs SVM `73,33%`, McNemar `p = 0,1250`) & WP (`n=95`, AHP `51,58%` vs Entropy `40,00%`, `p = 0,0522`).
- **Tahap 11 & 11.1:** WebGIS Express + PostGIS + Leaflet (`RUN_WEBGIS.bat` / `RUN_PROJECT.bat`, basemap Esri + fallback, zoom Klojen `500 m`, layer sensitivitas aktual `gis.wp_sensitivitas_zona`, label status Bahasa Indonesia, SSL produksi `verify-full`, ekspor DB publik *allowlist* bebas PII), serta QGIS (`maps/klojen-peta-final.qgz`).
- **Tahap 12–14:** Pipeline impor validasi 15 lokasi multi-file + audit (`0` jawaban narasumber — status menunggu), **4 peta A3 final** PDF + PNG 300 DPI ber-inset **Kota Malang (BIG 2026)** tanpa label `Band 1` (`maps/final/01..04-*.{pdf,png}`), serta **eksperimen individu Tahap 14** lengkap untuk Erai (`*0088`: 30 m, GLCM 7×7, buffer 250 m, `39,17%` ubah vs kelompok; dekomposisi bobot murni 10 m `27,35%`; Moran `I = 0,5549`) + laporan editable DOCX & PDF untuk seluruh 4 anggota.
- **Tahap 15–16:** Draf **artikel ilmiah 10 halaman** template Jurnal RESTI (SINTA 2) DOCX + PDF + BibTeX (`23` referensi terverifikasi), audit **7 kueri SQL spasial PostGIS aktual**, Master Launcher `RUN_PROJECT.bat`, Demo Live Dosen `RUN_DEMO_DOSEN.bat` (±1,2 dtk), slide seminar PPTX + Q&A, paket deployment WebGIS publik, deklarasi penggunaan AI, backup final + restore test, serta **5 arsip ZIP** tervalidasi di `submission/`.

Lihat [Tahap 15 Artikel](docs/tahap-15-artikel-ilmiah.md), [Tahap 16 Finalisasi](docs/tahap-16-finalisasi.md), [Audit Ketentuan & 7 Kueri SQL](docs/audit-ketentuan-uas.md), [Panduan Demo Dosen](docs/panduan-demo-dosen.md), [Panduan Deployment](docs/panduan-deployment-webgis.md), [Deklarasi AI](docs/deklarasi-penggunaan-ai.md), dan [Bibliografi](docs/bibliografi.md).

## Fitur yang sudah tersedia

| Tahap | Apa yang dapat dilakukan | Dokumentasi |
|---|---|---|
| 1 · Lingkungan | Membuat struktur folder setelah clone, mengelola dependensi Python dalam `.venv`, memasang dependensi Node dari lockfile, menguji impor pustaka dan CRS, serta memisahkan konfigurasi lokal dari kode. | [Audit lingkungan](docs/tahap-1-environment.md) · [Paket Python](requirements.txt) · [Paket Node](web/package.json) |
| 2 · Data publik | Menelusuri sumber, tahun, lisensi dan CRS; memeriksa geometri, jumlah fitur dan cakupan wilayah; menggunakan GeoPackage, CSV kependudukan, dan jendela GeoTIFF Sentinel-2 tanpa mengubah data mentah. | [Inventaris dan keterbatasan data](docs/inventaris-tahap2.md) |
| 3 · Database dan QGIS | Menjalankan klaster PostgreSQL privat, mengimpor layer publik ke PostGIS, memeriksa metadata, geometri dan indeks GiST; menjalankan tujuh kueri spasial hanya-baca; menguji akses Python, Node dan QGIS; mencadangkan dan menguji pemulihan skema. Proyek QGIS awal memuat 11 layer. | [Database dan verifikasi](docs/tahap-3-database.md) · [Kueri spasial](database/spatial_queries.sql) · [QGIS Tahap 3](docs/qgis-tahap3.md) |
| 4 · Validasi penelitian | Memeriksa ekspor AHP dan Kobo asli, menelusuri foto berdasarkan UUID, menguji koordinat terhadap batas BIG, memperkaya titik dengan lima kriteria, memisahkan kandidat dari kasus review, dan menerbitkan keluaran lokal yang dapat dibuat ulang. | [Hasil dan bukti](docs/tahap-4-validasi-data.md) · [Panduan menjalankan pipeline](docs/panduan-impor-survei.md) |
| 4.1 · Finalisasi survei | Memisahkan validitas survei menjadi 8 dimensi (dataset A–G), audit visual AI pada 101 foto & 4 anomali tanpa mengisi konfirmasi manusia otomatis, halaman `photo-review.html` interaktif, workbook `keputusan-manual-privat.xlsx`, script impor keputusan transaksional (`apply_decisions.py`), dan garis urutan kunjungan non-GPS-track. | [Dokumentasi Tahap 4.1](docs/tahap-4.1-finalisasi-survei.md) |
| 5 · Sentinel-2, GLCM & Tutupan Lahan | Validasi Sentinel-2B 11 Okt 2026 + akuisisi B11/B12 COG, preprocessing & TCC/FCC, NDVI/NDBI/NDWI, GLCM 5×5 B08 (terverifikasi terhadap `scikit-image`), feature stack 16 fitur, sampling *weak reference* ESA WorldCover 2021 (eksklusi ≥60 m dari survei, 5-fold Spatial Block CV), pelatihan RF & SVM + ablasi GLCM, prediksi raster C4, polygonisasi ke PostGIS (`gis.tutupan_lahan`), QGIS Tahap 5 (17 grup, 36 layer), dan kesiapan evaluasi Tahap 10. | [Dokumentasi Tahap 5](docs/tahap-5-sentinel-glcm-klasifikasi.md) · [Panduan QGIS Tahap 5](docs/stage5-qgis/README.md) |
| 6 · Raster kriteria C1–C5 | Grid kanonis 10 m (`569×321`, 87.421 piksel valid), konfigurasi reklasifikasi eksternal JSON, 5 raster mentah & skor 1–5 (`C1–C5`), validasi keselarasan, dan matriks korelasi Spearman (`|ρ| ≤ 0,181`). | [Dokumentasi Tahap 6](docs/tahap-6-raster-kriteria.md) |
| 7 · Pembobotan AHP & Entropy | Verifikasi bobot AHP kelompok presisi penuh (`CR = 0,091319`), perhitungan Shannon Entropy 87.421 sel, perbandingan bobot (`ρ = -0,90`), penetapan baseline operasional sementara, dan fungsi parameter personal NIM. | [Dokumentasi Tahap 7](docs/tahap-7-pembobotan-ahp-entropy.md) |
| 8 · Weighted Product & Sensitivitas | Perhitungan `S` & `V` (`float64`, `sum(V) = 1,0`) WP-AHP & WP-Entropy, klasifikasi 3 kelas Equal Interval tetap, perbandingan metode, 10 skenario sensitivitas OAT ±20%, peta stabilitas & zona Tinggi stabil, PostGIS `gis.wp_*`, QGIS Tahap 8 (26 grup, 68 layer), dan persiapan Tahap 9–12. | [Dokumentasi Tahap 8](docs/tahap-8-weighted-product-sensitivitas.md) · [Panduan QGIS Tahap 8](docs/stage8-qgis/README.md) · [Bibliografi](docs/bibliografi.md) |
| 9 · Moran's I, LISA & PCA | Matriks bobot Queen sparse (plus Rook/KNN/Distance), Global Moran's `I` (999 permutasi) + Moran scatterplot, Local Moran's I (LISA) + koreksi FDR Benjamini–Hochberg, 6 raster kanonis, PCA 11 kelurahan & clustering PC1 (`k=3`), perbandingan PCA–LISA, dan PostGIS `gis.moran_global` / `lisa_*` / `pca_*`. | [Dokumentasi Tahap 9](docs/tahap-9-moran-lisa-pca.md) |
| 10 · Evaluasi Akurasi & McNemar | Audit & perbaikan `evaluation.py`, evaluasi citra RF vs SVM (Tier 1 `n=15`, Tier 2 `n=19`, CM 3×3, exact McNemar), evaluasi WP-AHP & WP-Entropy (`n=95`, Cohen's Kappa + Weighted Kappa), dan tabel analisis kesalahan teranonimisasi. | [Dokumentasi Tahap 10](docs/tahap-10-evaluasi-akurasi.md) |
| 11 · WebGIS & Prep Tahap 12 | Aplikasi WebGIS Express + PostGIS + Leaflet (`RUN_WEBGIS.bat`), 12 layer interaktif, filter gabungan PostGIS, kueri radius `ST_DWithin`/`ST_Distance`, dashboard analisis, 15 kandidat, formulir `gis.masukan_masyarakat`, QGIS Tahap 11 (36 grup, 82 layer), serta instrumen XLSX/HTML/GForm validasi 15 lokasi. | [Dokumentasi WebGIS](docs/tahap-11-webgis.md) · [Panduan Deployment](docs/panduan-deployment-webgis.md) · [Rancangan GForm](docs/rancangan-gform-validasi-15-lokasi.md) · [QGIS Tahap 11](docs/stage11-qgis/README.md) |

### Data dasar dan satuan

Koordinat GPS asli disimpan dalam **EPSG:4326**. Untuk jarak, luas, dan *spatial join*, titik ditransformasikan ke **EPSG:32749 — WGS 84 / UTM zona 49S**. Jarak dihitung dalam meter; kepadatan dalam jiwa/km².

| Sumber | Isi yang tersedia di lingkungan proyek |
|---|---|
| [BIG](docs/boundary-tahap2.md) | Batas 1 kecamatan dan 11 kelurahan, Juni 2026. |
| [OpenStreetMap](docs/osm-tahap2.md) | 3.163 ruas/way, 2.246 simpul persimpangan, 1.788 objek tempat menarik (POI). Tag jalan tidak membuktikan izin berhenti atau menjemput. |
| [BPS / Disdukcapil](docs/penduduk-tahap2.md) | Jumlah dan kepadatan penduduk 11 kelurahan; data semester I 2025 dalam publikasi 2026. Jumlah penduduk bukan nilai kepadatan. |
| [Copernicus Sentinel-2B L2A](docs/sentinel-tahap2.md) | Akuisisi 11 Oktober 2026. B02, B03, B04, B08 pada 10 m; SCL pada 20 m. SCL adalah masker mutu produk, bukan hasil klasifikasi penelitian. |
| Survei privat | Ekspor KoboToolbox, foto asli, dan ekspor AHP Google Forms. [Panduan ekspor dan penanganan data privat](docs/ekspor-privat-tahap2.md). |

### AHP dan atribut titik

[Pengolah AHP](analysis/ahp/tahap4.py) memvalidasi persetujuan dan sepuluh pasangan per responden, membentuk empat matriks resiprokal 5 × 5, menghitung vektor prioritas dan rasio konsistensi (CR), lalu menggabungkan penilaian dengan rata-rata geometrik **per elemen**. Keluaran meliputi matriks individual/kelompok, bobot, CI/CR, JSON, grafik, dan manifest checksum.

| Kode | Kriteria (urutan tetap) | Atribut Tahap 4 | Bobot kandidat |
|---|---|---|---:|
| C1 | Jarak pusat aktivitas | Jarak lurus ke POI terdekat dari kategori kampus, pasar, mal atau stasiun/terminal; bukan jarak tempuh. | 0,208003 |
| C2 | Kepadatan penduduk | Hasil join penduduk, luas dan kepadatan per kelurahan; bukan kepadatan bangunan pada formulir. | 0,135775 |
| C3 | Aksesibilitas jalan | Jalan bermotor terdekat, jenis, nama, jarak dan tag akses bila tersedia. | 0,297269 |
| C4 | Kesesuaian tutupan lahan | Label observasi lapangan; atribut prediksi masih `NULL`. | 0,186417 |
| C5 | Jarak persimpangan jalan | ID simpul dan jarak lurus ke persimpangan terdekat. | 0,172536 |

Keempat respons lengkap (40/40 pasangan). CR kelompok **0,091319** memenuhi ambang `< 0,10`, tetapi **tidak satu pun matriks individual** memenuhi ambang. Bobot belum boleh disebut final; keputusan penerimaan metodologi masih diperlukan. Lihat [profil anonim dan hasil per matriks](docs/profil-narasumber-ahp.md).

### Survei, foto, dan pemeriksaan manual

- [Validasi Kobo](analysis/survey/tahap4.py) membaca ekspor, memeriksa kelengkapan, duplikasi, waktu, identitas/kode, dan mencatat usulan koreksi tanpa mengubah sumber. Dari 101 kiriman, 97 lolos pemeriksaan dasar. Sesudah pemeriksaan spasial, kandidat per surveyor A/B/C/D adalah **5/16/16/12** dari **25/25/25/26** kiriman. Target 100 valid kelompok dan 25 per anggota belum terbukti.
- [Integrasi PostGIS](database/tahap4_integrasi.py) mentransformasi titik, menguji cakupan kecamatan, mencocokkan kelurahan, menghitung jarak antartitik dan ke fitur publik, serta memeriksa radius ketidakpastian GPS terhadap batas. Ada 30 isian kelurahan yang berbeda dari hasil join dan 35 radius yang menyentuh batas; penyebab review bisa bertumpang tindih. Tidak ada titik yang digeser.
- **101/101 foto** dapat dibuka, cocok berdasarkan nama dan folder UUID, dan memiliki hash isi berbeda. Pemeriksaan EXIF/OCR bukan pengesahan tulisan tangan. Buka `data/processed/survey/photo-review.html` secara lokal; catat bukti dan keputusan dalam `keputusan-manual-privat.csv` di folder yang sama. [Pembuat lembar tinjauan](analysis/tahap4/siapkan_tinjauan.py) mempertahankan isinya ketika diulang. Keputusan tidak otomatis mengubah tabel analisis.
- Untuk klasifikasi citra, 9 titik baru **dicadangkan untuk uji independen**, bukan data latih atau *ground truth* final (8 terbangun, 1 vegetasi, 0 lahan terbuka). Untuk evaluasi Weighted Product tersedia kelompok terpisah berisi 49 kandidat berlabel kesesuaian. Track GPS asli belum tersedia; foto dan urutan titik bukan penggantinya. Rincian distribusi kelas, kualitas GPS, dan anomali ada di [temuan survei](docs/temuan-validasi-survei.md).

### Keluaran dan bukti pengujian

| Komponen | Hasil terakhir yang tercatat |
|---|---|
| PostgreSQL/PostGIS | Database `uas_gis_klojen`, skema `gis`: `survei_staging` menampung 101 kiriman; `titik_survei` dan view `survei_analisis` masing-masing memuat 49 kandidat. `tutupan_lahan` masih kosong. Impor ulang tidak menggandakan baris; UUID, koordinat dan akurasi dicocokkan kembali dengan sumber. |
| QGIS | `maps/klojen-tahap4.qgz` dibuka ulang dengan PyQGIS: 18 layer valid, termasuk tampilan staging, kandidat, review, surveyor, kelas kesesuaian, tutupan dan mutu GPS. Proyek Tahap 3 tetap terpisah. [Panduan proyek QGIS](docs/stage4-qgis/README.md). |
| Ekspor dan visualisasi | CSV ternormalisasi, CSV dengan atribut tambahan, CSV review, GeoPackage staging/kandidat, inventaris foto, audit koreksi dan statistik. Tujuh grafik survei/spasial dan dua grafik AHP. Laporan per eksekusi tersedia lokal di `reports/tahap4/`. |
| Pengujian dan cadangan | 15 tes otomatis lulus pada pemeriksaan Tahap 4. Launcher selesai dengan kode 0, termasuk verifikasi SQL dan uji pemulihan nyata ke database uji terpisah. Dump format custom mencakup **skema `gis`**, bukan foto, raster, role atau seluruh klaster. Manifest SHA-256 dan rujukan eksekusi ada di [laporan Tahap 4](docs/tahap-4-validasi-data.md). |
| Komponen web | Node.js, Express, `pg`, dotenv dan Leaflet tersedia. [Uji koneksi Node](web/smoke-db.cjs) membaca layer kelurahan dari PostGIS. Belum ada aplikasi peta pengguna, API WebGIS final, atau deployment. |

## Cara menggunakan proyek

**Hanya ingin memeriksa hasil?** Tidak perlu impor ulang. Buka proyek QGIS Tahap 4 beserta GeoPackage/raster pendampingnya, atau jalankan [SQL verifikasi hanya-baca](database/verify_tahap4.sql) di HeidiSQL pada database proyek. Untuk pemeriksaan foto, gunakan halaman HTML privat di atas, bukan unggahan ke layanan publik.

**Prasyarat Windows:** lingkungan proyek menggunakan Python 3.11.9, PostgreSQL 17.12 + PostGIS 3.7.0, QGIS LTR 3.44.16 (dengan PyQGIS bawaan), dan HeidiSQL. Manifest web mensyaratkan Node.js ≥22. PostgreSQL proyek hanya mendengarkan di `127.0.0.1:5432`, menggunakan SCRAM, tanpa layanan Windows. Kredensial role aplikasi berasal dari `.env` lokal; [contoh konfigurasi](.env.example) tidak berisi kata sandi asli.

Untuk **clone baru**, siapkan direktori dan dependensi berikut dari akar repo di PowerShell. Lewati pembuatan ulang bila `.venv` sudah berfungsi.

```powershell
py -3.11 docs/siapkan-folder.py
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm ci --prefix web --ignore-scripts
```

Clone kode saja **tidak** memuat klaster, `.env`, data, foto, pemetaan surveyor privat, atau proyek QGIS. Sebelum reproduksi penuh, lengkapi input melalui jalur tim yang berizin sesuai [panduan impor](docs/panduan-impor-survei.md); jangan mengisi kekurangan dengan data contoh.

Untuk **mesin proyek yang sudah disiapkan**, periksa lingkungan dan koneksi tanpa mengimpor data:

```powershell
.\.venv\Scripts\python.exe docs/cek-environment.py
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe database/local_cluster.py status
node web/smoke-db.cjs --live
.\.venv\Scripts\python.exe analysis/tahap4/verify.py
```

Jika klaster proyek berhenti, jalankan `database/local_cluster.py start` dengan Python `.venv` sebelum kedua uji koneksi. **Jangan jalankan `init`, `provision`, atau impor Tahap 3 pada klaster Tahap 4 yang telah terisi.**

Untuk **memproses ulang Tahap 4**, tutup QGIS dan spreadsheet yang memakai keluaran. Jalankan `.\RUN_TAHAP4.bat` dari akar repo. Ini **menulis** keluaran lokal, memperbarui tabel survei dalam transaksi, membuat proyek QGIS, laporan dan backup. Gunakan `.\RUN_TAHAP4.bat --restore-test` sebagai pengganti perintah biasa jika ingin sekaligus membuat database uji pemulihan baru. Lembar keputusan manusia disiapkan terpisah dengan `.\.venv\Scripts\python.exe analysis/tahap4/siapkan_tinjauan.py`.

Untuk **memproses ulang Tahap 4.1 & Tahap 5**, jalankan `.\RUN_TAHAP5.bat` (opsi `--force`, `--restore-test`, atau `--decisions <csv|xlsx>`). Untuk **memproses ulang Tahap 6–8**, jalankan `.\RUN_TAHAP6_8.bat`. Untuk **memproses ulang Tahap 9–11 & persiapan Tahap 12**, jalankan `.\RUN_TAHAP9_11.bat` (atau terpisah `.\RUN_TAHAP9.bat`, `.\RUN_TAHAP10.bat`, `.\RUN_TAHAP11.bat`; opsi `--force-t9`, `--restore-test`). Untuk **menjalankan aplikasi WebGIS**, jalankan `.\RUN_WEBGIS.bat` lalu buka `http://localhost:3000`. Untuk verifikasi read-only di HeidiSQL, jalankan [database/verify_tahap11.sql](database/verify_tahap11.sql).

## Peta direktori

| Lokasi | Kegunaan |
|---|---|
| `analysis/ahp/`, `analysis/survey/`, `analysis/tahap4/` | Pemrosesan AHP/survei Tahap 4 & 4.1, impor keputusan manual, orkestrasi, tes, grafik, laporan dan alat tinjauan. |
| `analysis/remote_sensing/`, `analysis/tahap5/` | Preprocessing Sentinel-2, indeks spektral, GLCM 3×3/5×5/7×7, feature stack, training sampling, Random Forest, SVM, prediksi raster, kesiapan evaluasi Tahap 10, visualisasi, verifikasi dan orkestrasi Tahap 5. |
| `analysis/criteria/`, `analysis/weighting/`, `analysis/weighted_product/`, `analysis/tahap8/` | Grid kanonis, raster C1–C5, konfigurasi reklasifikasi JSON, AHP/Shannon Entropy/NIM personal, Weighted Product S & V, klasifikasi 3 kelas, sensitivitas 10 skenario, persiapan Tahap 9–12, visualisasi dan orkestrasi Tahap 6–8. |
| `database/`, `web/`, `docs/`, `models/` | Skema, impor/verifikasi/cadangan Tahap 3–8; dependensi web dan klien DB; pedoman, bibliografi, laporan tahap dan skrip PyQGIS Tahap 3–8; metadata model ML (`.joblib` dikecualikan Git). |
| `data/raw/`, `data/processed/` | Input asli terpisah dari hasil turunan. Matriks dan bobot di `data/processed/ahp/run-…/`; ekspor survei dan lembar tinjauan di `data/processed/survey/`. Lokal, tidak untuk Git. |
| `maps/`, `evidence/`, `reports/`, `individual/`, `database/backup/` | Proyek QGIS, grafik/bukti, laporan eksekusi, pekerjaan individu, dan dump privat. |

## Batas penggunaan dan pekerjaan tersisa

- **Privasi:** ikuti [aturan pengecualian Git](.gitignore). Jangan unggah `.env`, identitas, UUID per kiriman, koordinat individu, foto, track, dump, atau keluaran per titik. Periksa atribusi dan hak redistribusi menurut inventaris masing-masing sumber; tersedia untuk analisis tidak berarti bebas diterbitkan ulang.
- **Akademik:** [PDF UAS](gis_smt7%20salinan.pdf) adalah sumber utama. [Ringkasan persyaratan](docs/persyaratan-uas.md) mencakup tugas kelompok, individu dan rubrik. Deklarasikan bantuan AI; perhitungan manual, jurnal, refleksi dan bukti lapangan tetap pekerjaan mahasiswa. [Catatan keputusan teknis](docs/keputusan-teknis-tahap4.md) membedakan kelonggaran yang dilaporkan dari persetujuan metodologi final.
- **Prioritas tim:** periksa 52 kasus dan bukti foto seluruh kandidat, selesaikan kuota berdasarkan bukti asli, konfirmasikan penerimaan AHP, dan tambah keterwakilan kelas untuk uji citra. Jangan menurunkan ambang untuk mencapai kuota.
- **Belum dikerjakan (Tahap 12+):** pelaksanaan penilaian 15 lokasi oleh narasumber (Tahap 12), konfirmasi manual 101 foto survei & GPS track asli, empat layout peta A3 final (Tahap 13), eksperimen personal penuh tiap NIM (Tahap 14), artikel ilmiah final & paket pengumpulan akhir (Tahap 15–16), serta deployment publik WebGIS bila hosting berotorisasi telah disiapkan.
- **Riwayat AI Coding Agent:** Tahap 1–4 dibangun bersama Hermes Agent; mulai Tahap 4.1 hingga Tahap 11 dilanjutkan menggunakan Antigravity tanpa mengubah hasil Hermes yang sudah valid. Seluruh bukti lapangan, konfirmasi foto manusia, perhitungan manual, jurnal, dan refleksi tetap merupakan kewajiban mahasiswa.
