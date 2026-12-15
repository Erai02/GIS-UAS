# Tahap 2 — Citra Sentinel-2 untuk Kecamatan Klojen, Kota Malang

**Hasil:** lima GeoTIFF berisi piksel nyata Sentinel-2B MSI Level-2A tanggal **11 Oktober 2026**. Kelimanya mencakup seluruh poligon `data/processed/boundary-klojen.gpkg`, layer `kecamatan`. SCL bawaan produk tidak menandai awan, cirrus, atau bayangan awan di dalam kecamatan. Tidak dibuat klasifikasi baru.

## Scene dan pemilihan

Sumber: Earth Search, koleksi `sentinel-2-c1-l2a`, item `S2B_T49MFM_20261011T024748_L2A`, tile MGRS `49MFM`, baseline `05.13`.[1][4] Waktu pengamatan (`datetime`) **2026-10-11 02:50:04.240 UTC**; waktu pembuatan produk **05:24:53 UTC** pada tanggal yang sama.[4] Pengambilan lokal selesai 15 Desember 2026 UTC.

Pencarian memakai bbox WGS84 `[112.590, -8.015, 112.655, -7.935]` (barat, selatan, timur, utara). Kandidat diperiksa mulai dari yang terbaru, hanya jika tapak STAC memuat seluruh bbox. Syarat lokal: nol piksel SCL 0/1 dan paling banyak 1% piksel SCL 3/8/9/10 pada jendela. Scene 16 Oktober sedikit melebihi ambang (1,036%); scene 11 Oktober lolos. Angka `eo:cloud_cover` untuk **tile** terpilih adalah **6,74407%** dan bukan persentase awan di Klojen.[4]

## Berkas dan cara membaca

Semua jalur relatif terhadap akar repo. Folder scene bernama `S2B_T49MFM_20261011T024748_L2A`.

- `data/raw/sentinel/<scene>/`: respons asli `item.json`, `collection.json`, `metadata.xml`, `product_metadata.xml`, `tileInfo.json`, serta `cog-byte-ranges/`. Subfolder terakhir berisi 211 rentang byte asli AWS (25.764.557 byte), bukan tile TIFF lengkap atau produk SAFE. Berkas raw diberi atribut hanya-baca.
- `data/processed/sentinel-native-windows/<scene>/`: GeoTIFF turunan berupa jendela persegi panjang, **bukan** hasil pemotongan menurut poligon. Grid dan nilai digital asli dipertahankan; tidak ada reproyeksi, resampling, koreksi radiometrik tambahan, atau pengisian piksel.
- `manifest.json` di folder turunan mencatat URL aset, ETag, lokasi rentang, SHA-256 berkas lokal, jendela sumber (kolom, baris, lebar, tinggi), dimensi, resolusi, skala, offset, rentang nilai dan histogram SCL. Checksum STAC untuk objek penuh disalin sebagai referensi, bukan diklaim telah diverifikasi untuk tile penuh.

| Berkas turunan | Isi | Dimensi (kolom × baris) | Resolusi | Tipe |
|---|---|---:|---:|---|
| `B02_window_10m.tif` | Biru | 722 × 890 | 10 m | uint16 |
| `B03_window_10m.tif` | Hijau | 722 × 890 | 10 m | uint16 |
| `B04_window_10m.tif` | Merah | 722 × 890 | 10 m | uint16 |
| `B08_window_10m.tif` | Inframerah dekat | 722 × 890 | 10 m | uint16 |
| `SCL_window_20m.tif` | Kode QA bawaan | 361 × 445 | 20 m | uint8 |

CRS **native EPSG:32749** (WGS 84 / UTM zona 49 belahan selatan), bukan EPSG:32649.[4] Batas bersama raster `(xmin, ymin, xmax, ymax)` adalah `(675220, 9113660, 682440, 9122560)` meter. Bbox dibulatkan ke luar pada grid asli SCL 20 m; empat band optik memakai tepi jendela yang sama pada grid 10 m. Untuk band optik, abaikan DN 0 (NoData), lalu hitung reflektansi permukaan BOA = `DN × 0,0001 − 0,1` **sekali**; nilai TIFF masih berupa DN.[4] SCL adalah kode, bukan reflektansi: skala 1, offset 0, NoData 0.

## Verifikasi piksel

| Wilayah pemeriksaan | Piksel SCL 20 m | Awan/cirrus (8, 9, 10) | Bayangan awan (3) | NoData (0) | Jenuh/cacat (1) |
|---|---:|---:|---:|---:|---:|
| Seluruh jendela | 160.645 | 0 | 0 | 0 | 0 |
| Dalam poligon kecamatan | 21.860 | 0 | 0 | 0 | 0 |

Poligon diperiksa dengan aturan pusat piksel pada grid masing-masing. Keempat band 10 m masing-masing memiliki **87.421 piksel dalam kecamatan**, semuanya valid. Pada seluruh jendela, SCL masih memuat 51 piksel kode 2 dan 59 piksel kode 7; keduanya tidak dihitung sebagai awan. Di dalam poligon hanya ada kode 4 (1.676 piksel) dan 5 (20.184). Hasil 0% awan menyatakan hasil QA SCL, bukan jaminan bahwa setiap piksel bebas kabut tipis.

Akuisisi memakai HTTPS AWS publik tanpa kredensial. Rentang untuk header dan blok TIFF resolusi penuh diperiksa terhadap respons HTTP 206, `Content-Range`, panjang dan ETag. Rasterio membaca jendela dari blok asli tersebut; kelima GeoTIFF dibuka ulang dan diperiksa kesamaan piksel, mask, transformasi, CRS, skala, dan offset. SHA-256 semua 221 berkas yang terdaftar dalam manifest dicek ulang dari disk.

## Lisensi dan atribusi

Kolom `license` koleksi STAC bertuliskan `proprietary` dan menautkan *Sentinel Data Legal Notice*.[1] Untuk **data Sentinel**, Copernicus menyatakan akses dan penggunaan gratis, penuh, dan terbuka menurut pemberitahuan hukum tersebut; ini bukan pernyataan bahwa semua materi portal berlisensi sama.[2] Atribusi data sumber: **Copernicus Sentinel data 2026**. Untuk GeoTIFF jendela dan publikasi turunannya: **Contains modified Copernicus Sentinel data 2026**.[3]

## Sources

[1] https://earth-search.aws.element84.com/v1/collections/sentinel-2-c1-l2a — Earth Search: Sentinel-2 Collection 1 Level-2A
[2] https://dataspace.copernicus.eu/terms-and-conditions — Copernicus Data Space: syarat penggunaan
[3] https://documentation.dataspace.copernicus.eu/FAQ.html — Copernicus: atribusi data Sentinel
[4] https://earth-search.aws.element84.com/v1/collections/sentinel-2-c1-l2a/items/S2B_T49MFM_20261011T024748_L2A — Item STAC terpilih: S2B T49MFM
