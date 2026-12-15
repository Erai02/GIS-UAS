# Inventaris tahap 2 — Kecamatan Klojen, Kota Malang (35.73.02)

Akuisisi publik: 15 Desember 2026 WIB. `P/` = `data/processed/`; `R/` = `data/raw/`; `<scene>` = `S2B_T49MFM_20261011T024748_L2A`. Semua keluaran spasial EPSG:32749. Data mentah disimpan terpisah. Tidak ada data lapangan dalam inventaris publik.

| Dataset | Sumber; tahun | Format | CRS sumber → kerja | Jumlah/resolusi | Lokasi relatif | Status dan kendala |
|---|---|---|---|---|---|---|
| Batas kecamatan | BIG; Juni 2026 | GeoJSON → GPKG | WGS84 horizontal 4326, Z=0 → 32749 | 1 poligon | R/boundary/ → P/boundary-klojen.gpkg:kecamatan | Terverifikasi; lisensi redistribusi tidak dinyatakan |
| Batas kelurahan | BIG; Juni 2026 | GeoJSON → GPKG | sama | 11 poligon | R/boundary/ → P/boundary-klojen.gpkg:kelurahan | Tanpa celah/overlap; status sumber Hasil Kesepakatan |
| Jalan | OSM; ekstraksi Des 2026 | XML → GPKG | 4326 → 32749 | 3.163 way; 2.351 calon akses bermotor | R/osm/ → P/osm-klojen.gpkg:jalan | Dipotong batas; izin jemput tidak diketahui |
| Persimpangan kendaraan | OSM; ekstraksi Des 2026 | XML → GPKG | 4326 → 32749 | 2.246 node berderajat ≥3 | R/osm/ → P/osm-klojen.gpkg:simpang | Berdasarkan konektivitas, bukan perpotongan visual; bukan sensus persimpangan fisik |
| Pusat aktivitas | OSM; ekstraksi Des 2026 | XML → GPKG | 4326 → 32749 | 1.788 objek dalam 14 kategori | R/osm/ → P/osm-klojen.gpkg:poi | ID unik; 515 tanpa nama; 3 baris tambahan berkoordinat sama dengan baris lain; 237 proksi bangunan |
| Penduduk dan kepadatan C2 | BPS Kota Malang, data Dukcapil semester I 2025, terbit 2026; geometri BIG Juni 2026 | PDF → CSV + GPKG | Tabular tanpa CRS → poligon 32749 | 11 baris/poligon kelurahan | R/population/BPS_Klojen_2026_20261215.pdf → P/bps-klojen-2025.csv dan P/penduduk-klojen-2025.gpkg:penduduk_kelurahan | Join nama tervalidasi 1:1 pada kecamatan terpilih, kode PUM dipertahankan; bukan resolusi piksel |
| Sentinel-2B L2A optik | Copernicus / Earth Search AWS; 11 Okt 2026 | COG → jendela GeoTIFF | 32749 asli | B02, B03, B04, B08; 10 m, 722 × 890 tiap band | R/sentinel/<scene>/ → P/sentinel-native-windows/<scene>/B*_window_10m.tif | Piksel asli; jendela mencakup poligon tetapi tidak dipotong bentuk poligon |
| SCL | Produk dan waktu Sentinel yang sama | COG → jendela GeoTIFF | 32749 asli | 20 m, 361 × 445 | P/sentinel-native-windows/<scene>/SCL_window_20m.tif | Masker mutu produk, bukan hasil klasifikasi penelitian |
| Survei GPS | KoboToolbox, tim; belum diterima | XLSX/CSV + media dan track asli | Verifikasi setelah ekspor | Belum dapat dihitung | R/survey/ | Folder kosong; pengumpulan berlangsung |
| AHP | Google Forms, tim; belum diterima | CSV/XLSX | Tidak berlaku | Belum dapat dihitung | R/ahp/ | Folder kosong; bukan data spasial |

## Memakai data tanpa mengubah maknanya

1. Buka GPKG batas di QGIS dengan proyek EPSG:32749. 11 kelurahan menutupi tepat satu poligon kecamatan; selisih simetris 0 m². Jangan mencampur kode BPS dan PUM. GPKG penduduk sudah memuat kedua variabel: gunakan `kepadatan_jiwa_per_km2` untuk C2 dan `penduduk_jiwa` untuk jumlah. Join mengabaikan kapitalisasi, spasi dan tanda hubung; jumlah baris dan kode unik tetap 11, total 100.705 jiwa. Batas 2026 dipasangkan dengan statistik 2025, bukan bukti batas identik lintas tahun.
2. Urutan tim: C1 jarak pusat aktivitas; C2 kepadatan penduduk; C3 aksesibilitas jalan; C4 kesesuaian tutupan lahan; C5 jarak persimpangan jalan. Untuk C1, tinjau tag, POI berimpit dan pintu masuk. Untuk C3, `motor=1` kandidat akses; bukan izin menaikkan penumpang. Untuk C5, bundaran/jalan terbagi bisa diwakili beberapa node. Jika tujuan di luar batas boleh dipakai untuk jarak, gunakan ekstrak bermargin sebelum memotong hasil, periksa margin cukup untuk radius pencarian.
3. Sentinel berupa jendela native, bukan satu tile utuh. Pakai SCL untuk masker mutu; bila disejajarkan ke grid optik, gunakan tetangga terdekat untuk label. Gunakan skala/offset satu kali, pertahankan NoData, lalu masker dengan kecamatan. GEE tidak digunakan; tidak diperlukan akun atau token untuk arsip ini. Belum ada peta C4, model kesesuaian, atau klaim akurasi.
4. Tidak ada ID OSM duplikat di masing-masing layer, tetapi duplikat lokasi atau institusi berbeda dari duplikat ID. Empat objek kategori stasiun/terminal termasuk representasi bangunan lama/baru Stasiun Malang: jangan melaporkannya sebagai empat stasiun aktif. Validasi lapangan tetap diperlukan.

## Rujukan & hak penggunaan

- [BIG kecamatan](https://geoservices.big.go.id/rbi/rest/services/BATASWILAYAH/BATAS_KECAMATAN_AR/MapServer/0) dan [kelurahan](https://geoservices.big.go.id/rbi/rest/services/BATASWILAYAH/BATAS_DESAKEL_AR/MapServer/0). Atribusi BIG; jangan meredistribusi atas asumsi lisensi terbuka. Lihat `boundary-tahap2.md` untuk URL kueri, waktu, hash dan QA.
- [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL 1.0; `osm-tahap2.md` dan sidecar JSON arsip per petak memuat URL dan waktu serta rincian kelas/atribut.
- [Kecamatan Klojen Dalam Angka 2026](https://malangkota.bps.go.id/id/publication/2026/09/28/87bd96c78424d493e41261ec/kecamatan-klojen-dalam-angka-2026.html), Tabel 3.1 hlm. 32–33. Hak cipta BPS Kota Malang; lihat `penduduk-tahap2.md` sebelum publikasi ulang.
- [Item Sentinel](https://earth-search.aws.element84.com/v1/collections/sentinel-2-c1-l2a/items/S2B_T49MFM_20261011T024748_L2A); atribusi turunan: Contains modified Copernicus Sentinel data 2026. Lihat `sentinel-tahap2.md` dan `manifest.json` untuk legal notice, aset, hash dan mutu piksel.
- `ekspor-privat-tahap2.md`: ekspor asli Kobo/Forms, QA setelah diterima, serta pemisahan identitas dan bukti. Jangan memasukkan arsip privat ke repo publik.
