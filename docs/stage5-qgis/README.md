# Panduan Pemeriksaan Visual QGIS Tahap 5 (`maps/klojen-tahap5.qgz`)

Proyek QGIS Tahap 5 dibuat menggunakan PyQGIS (QGIS 3.44.16 LTR) berbasis `maps/klojen-tahap4.qgz` tanpa mengubah proyek Tahap 3 maupun Tahap 4. Seluruh layer menggunakan path relatif, CRS **EPSG:32749**, dan **tidak menyimpan kata sandi PostgreSQL**.

## Cara membuka

1. Pastikan folder `data/processed/` lengkap di workspace lokal `D:\Project\GIS\`.
2. Buka QGIS Desktop 3.44.16 LTR, lalu buka `D:\Project\GIS\maps\klojen-tahap5.qgz`.
3. Pastikan proyek langsung menampilkan extent Kecamatan Klojen dengan CRS `EPSG:32749` di sudut kanan bawah.

## Daftar 17 grup layer (total 36 layer)

1. **Batas administrasi** *(aktif default)*: Batas Kecamatan Klojen (kuning) dan 11 Batas Kelurahan (garis putus-putus).
2. **Jaringan jalan**: 3.163 ruas jalan OSM.
3. **Persimpangan**: 2.246 simpul persimpangan jalan OSM.
4. **POI**: 1.788 titik tempat menarik OSM.
5. **Kepadatan penduduk**: 11 kelurahan BPS 2025 Semester I.
6. **Survei lapangan**: Seluruh 101 titik (per surveyor A–D) serta *Garis Urutan Kunjungan Survei (Bukan GPS Track Asli)*.
7. **Status validasi survei** *(aktif default)*: 95 kandidat WP inklusif T4.1 (hijau), 6 anomali identitas/batas kecamatan (segitiga merah), dan layer status atribut administrasi.
8. **Sentinel-2 asli**: B02, B03, B04, B08 (10 m), B11, B12, SCL (20 m).
9. **True Color Composite** *(aktif default)*: komposit visualisasi R=B04, G=B03, B=B02.
10. **False Color Composite**: komposit vegetasi R=B08, G=B04, B=B03.
11. **Indeks spektral**: NDVI, NDBI, NDWI (10 m).
12. **GLCM**: 5 raster fitur tekstur utama B08 5×5 (Contrast, Homogeneity, Energy, Entropy Tekstur, Correlation).
13. **Sampel pelatihan**: 2.113 titik *weak reference* ESA WorldCover 2021 (eksklusi ≥ 60 m dari survei).
14. **Sampel pengujian**: 15 titik Tier 1 (GPS ≤ 10 m) dan 19 titik Tier 2 (homogen ≤ 20 m).
15. **Klasifikasi Random Forest**: raster klasifikasi 10 m RF.
16. **Klasifikasi SVM**: raster klasifikasi 10 m SVM RBF.
17. **Tutupan lahan kandidat** *(raster aktif default dengan opasitas 72%)*: raster kandidat C4 (`landcover-kandidat-c4.tif`), peta perbedaan RF vs SVM, dan poligon `tutupan-lahan-kandidat.gpkg`.

## Daftar pemeriksaan visual ketua kelompok

- Bandingkan **Tutupan lahan kandidat (Grup 17)** terhadap **True Color (Grup 9)** dan **False Color (Grup 10)** di area taman/kampus/Alun-Alun (hijau) vs kawasan komersial/permukiman padat (merah) vs lahan terbuka (cokelat).
- Aktifkan **Grup 15 (RF)** dan **Grup 16 (SVM)** serta **Perbedaan Prediksi RF vs SVM** untuk melihat lokasi perbedaan (10,44% piksel, umumnya batas pohon–bangunan).
- Aktifkan **Grup 13 (Sampel pelatihan)** dan **Grup 14 (Sampel pengujian)** untuk memverifikasi secara visual bahwa tidak ada sampel latih berada di dekat titik survei lapangan.
