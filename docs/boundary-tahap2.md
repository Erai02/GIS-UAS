# Batas kerja Kecamatan Klojen — tahap 2

**Hasil:** Kecamatan Klojen (PUM `35.73.02`) berada di **Kota Malang** (`35.73`), Provinsi Jawa Timur (`35`), bukan Kabupaten Malang. Semua 11 kelurahan mempunyai induk yang sama pada atribut BIG. Daftar anggota juga cocok dengan [Profil Kecamatan Klojen](https://kecklojen.malangkota.go.id/profil/); laman ini dipakai untuk nama dan hierarki, bukan geometri.

**GeoPackage:** `D:/Project/GIS/data/processed/boundary-klojen.gpkg` · SHA-256 `34dcd7beab791862766a84f2bc75b52eba7259b61c43bbc7ac258c0b806c1930`. Lapisan `kecamatan` (1 poligon) dan `kelurahan` (11 poligon) sama-sama memakai WGS 84 / UTM zona 49S, EPSG:32749, satuan meter. **Dokumen ini:** `D:/Project/GIS/docs/boundary-tahap2.md`.

## Asal dan transformasi

Badan Informasi Geospasial (BIG), *Geodatabase data batas wilayah administrasi nasional edisi Juni 2026*. Kedua geometri berasal langsung dari layanan BIG masing-masing, layer 0; kecamatan bukan hasil penggabungan kelurahan. Filter kedua kueri: `KDCPUM='35.73.02' AND KDPKAB='35.73'`. Seluruh atribut dan geometri diminta tanpa generalisasi. Tabel di bawah mencantumkan URL permintaan yang dapat diulang; layanan daring dapat berubah.

Keluaran GeoJSON diminta dengan `outSR=4326`. Koordinat sumber memuat Z=0 di semua simpul sehingga GDAL membacanya sebagai EPSG:4979. Z dibuang, CRS horizontal WGS 84 (EPSG:4326) dipertahankan, lalu koordinat diproyeksikan ke EPSG:32749. Tidak ada penyederhanaan, perbaikan geometri, pemotongan, atau penyesuaian luas. Atribut asli tersedia dalam arsip; `NAMOBJ` dan kode PUM tetap ada di GeoPackage. Kolom `kelurahan` memakai ejaan profil kecamatan. Gunakan `kode_kel`/`kode_kec` (PUM bertipe teks, **bukan kode BPS**) untuk penggabungan. `luas_m2` dihitung dari geometri proyeksi, bukan dari `LUASWH`.

## QA pada GeoPackage yang dibaca kembali

- Seluruh 12 geometri berupa poligon valid, tidak kosong, tidak null, dan berluas positif. Tidak ada geometri duplikat dalam tiap lapisan; 11 kode kelurahan unik. Geometri hasil baca ulang identik dengan geometri proyeksi sebelum ekspor. Uji integritas SQLite: `ok`.
- Luas poligon kecamatan: **8,740,834.18 m²** (8.740834 km²). Dalam CRS kerja, luas kecamatan yang tidak tertutup kelurahan = **0 m²**; luas kelurahan di luar kecamatan = **0 m²**; jumlah irisan berluas antarsemua pasangan kelurahan = **0 m²**. Garis tepi bersama tidak dihitung sebagai tumpang tindih.
- Profil kecamatan mencantumkan 8,83 km². Luas poligon BIG tidak sama dengan angka profil; geometri sumber tidak diubah agar angkanya cocok. Perbedaan ini bukan celah topologi.

| Kode PUM | Nama BIG (`NAMOBJ`) | Nama profil (`kelurahan`) |
|---|---|---|
| `35.73.02.1001` | Klojen | Klojen |
| `35.73.02.1002` | Rampalcelaket | Rampal Celaket |
| `35.73.02.1003` | Samaan | Samaan |
| `35.73.02.1004` | Kiduldalem | Kiduldalem |
| `35.73.02.1005` | Sukoharjo | Sukoharjo |
| `35.73.02.1006` | Kasin | Kasin |
| `35.73.02.1007` | Kauman | Kauman |
| `35.73.02.1008` | Oro-oro Dowo | Oro-Oro Dowo |
| `35.73.02.1009` | Bareng | Bareng |
| `35.73.02.1010` | Gading Kasri | Gading Kasri |
| `35.73.02.1011` | Penanggungan | Penanggungan |

## Arsip mentah dan jejak unduh

Respons HTTP disimpan tanpa serialisasi ulang, dibuat eksklusif (`xb`) dan ditandai hanya-baca di Windows. SHA-256 dapat digunakan untuk mendeteksi perubahan; atribut hanya-baca bukan penyimpanan WORM. Waktu UTC berikut adalah waktu penyimpanan lokal.

| Berkas | Disimpan (UTC) | Byte | SHA-256 | Permintaan BIG |
|---|---|---:|---|---|
| `D:/Project/GIS/data/raw/boundary/big-kecamatan-layanan.json` | 2026-12-15T04:37:01+00:00 | 1800 | `2c7a0bf7430ae6c2fecec79a8876e134d2fea95e25aa82b2f2fadbd9679fb44d` | [REST](https://geoservices.big.go.id/rbi/rest/services/BATASWILAYAH/BATAS_KECAMATAN_AR/MapServer?f=pjson) |
| `D:/Project/GIS/data/raw/boundary/big-kecamatan-layer.json` | 2026-12-15T04:37:01+00:00 | 7008 | `a47105d11e38fddeeb8eaa9d32edccb3bf5297ce8718232fb97ccdbf13e69896` | [REST](https://geoservices.big.go.id/rbi/rest/services/BATASWILAYAH/BATAS_KECAMATAN_AR/MapServer/0?f=pjson) |
| `D:/Project/GIS/data/raw/boundary/big-kecamatan-fitur.geojson` | 2026-12-15T04:37:01+00:00 | 29573 | `d135a98f3cbf1ad9bf6251c7d6a52892d90ea6ff95d768bc547d37efd9440341` | [REST](https://geoservices.big.go.id/rbi/rest/services/BATASWILAYAH/BATAS_KECAMATAN_AR/MapServer/0/query?where=KDCPUM%3D%2735.73.02%27+AND+KDPKAB%3D%2735.73%27&outFields=%2A&returnGeometry=true&outSR=4326&f=geojson) |
| `D:/Project/GIS/data/raw/boundary/big-kelurahan-layanan.json` | 2026-12-15T04:37:01+00:00 | 1829 | `5ed6299a84b806eb93d275d8a274c69eb9981948cdeca1dde15171c308d9275c` | [REST](https://geoservices.big.go.id/rbi/rest/services/BATASWILAYAH/BATAS_DESAKEL_AR/MapServer?f=pjson) |
| `D:/Project/GIS/data/raw/boundary/big-kelurahan-layer.json` | 2026-12-15T04:37:01+00:00 | 7129 | `fcf1d56a595d690a082a53d9e45cd7296ec6e35887c4c8e7ccff9f2e10a17921` | [REST](https://geoservices.big.go.id/rbi/rest/services/BATASWILAYAH/BATAS_DESAKEL_AR/MapServer/0?f=pjson) |
| `D:/Project/GIS/data/raw/boundary/big-kelurahan-fitur.geojson` | 2026-12-15T04:37:01+00:00 | 72873 | `1a9cbe5f438ca0012c82ee0b5b5f2348ea2c586d05b631ff4770f1828e150695` | [REST](https://geoservices.big.go.id/rbi/rest/services/BATASWILAYAH/BATAS_DESAKEL_AR/MapServer/0/query?where=KDCPUM%3D%2735.73.02%27+AND+KDPKAB%3D%2735.73%27&outFields=%2A&returnGeometry=true&outSR=4326&f=geojson) |

## Hak penggunaan dan batasan

Atribusi: **Badan Informasi Geospasial (BIG)**. Kedua layanan mencantumkan BIG sebagai pemegang hak cipta. Kedua item portal ([kecamatan](https://geoservices.big.go.id/portal/sharing/rest/content/items/e5c13bbf1fbc437487cbc014de84df04?f=pjson); [kelurahan](https://geoservices.big.go.id/portal/sharing/rest/content/items/8254536621ae45af8eb8948a6db324cc?f=pjson)) berstatus publik, tetapi `licenseInfo` tidak mencantumkan lisensi. Akses publik tidak membuktikan izin redistribusi atau lisensi terbuka; konfirmasikan hak penggunaan kepada BIG sebelum menerbitkan ulang.

Atribut `Status` seluruh 11 kelurahan adalah **Hasil Kesepakatan**. GeoPackage merupakan batas kerja bersumber resmi, bukan penetapan hukum baru. Profil kecamatan diverifikasi melalui ekstraksi web; permintaan langsung dari lingkungan proyek mendapat HTTP 403. Tidak ada geometri dari sumber sekunder.

Lingkungan: `D:\Project\GIS\.venv\Scripts\python.exe`; GeoPandas 1.2.1, pyogrio 0.13.0, Shapely 2.2.0, pyproj 3.7.2.
