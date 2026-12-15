# Panduan Pemeriksaan Visual QGIS Tahap 8 (`maps/klojen-tahap8.qgz`)

Proyek QGIS Tahap 8 dibangun dengan PyQGIS (QGIS 3.44.16 LTR) berbasis `maps/klojen-tahap5.qgz` tanpa mengubah proyek Tahap 3, 4, atau 5. Total terdiri dari **26 grup layer (68 layer valid)**, CRS **EPSG:32749**, path relatif, dan **tanpa password database tertanam**.

## Cara membuka

1. Buka **QGIS Desktop 3.44.16 LTR**.
2. Buka `D:\Project\GIS\maps\klojen-tahap8.qgz`.
3. Tampilan default langsung menampilkan **Kesesuaian WP-AHP Baseline** (Merah = Rendah, Kuning = Sedang, Hijau = Tinggi), **15 Kandidat Awal Lokasi Kelas Tinggi** (bintang biru), batas Kecamatan/Kelurahan Klojen, dan latar True Color Sentinel-2B.

## 9 grup baru Tahap 6–8 (Grup 18–26 di bagian atas daftar layer)

- **18. Raster mentah C1–C5:** jarak pusat aktivitas, kepadatan penduduk, jarak jalan bermotor, tutupan lahan SVM, dan jarak persimpangan.
- **19. Raster skor C1–C5:** lima raster skor kesesuaian 1–5 (palet Merah–Kuning–Hijau konsisten).
- **20. Weighted Product AHP** *(aktif default)*: peta 3 kelas WP-AHP, vektor `S`, dan vektor `V` (`float64`).
- **21. Weighted Product Entropy:** peta 3 kelas WP-Entropy (ambang baseline), `S`, dan `V`.
- **22. Perbandingan AHP dan Entropy:** peta perbedaan kelas (Abu = Sama, Biru = Naik di Entropy, Merah = Turun di Entropy).
- **23. Skenario sensitivitas:** seluruh 10 raster kelas skenario OAT ±20% (`C1-minus20` sampai `C5-plus20`).
- **24. Frekuensi perubahan kelas:** raster frekuensi `0–10` dan raster **Zona Kelas Tinggi Stabil (0/10 perubahan)**.
- **25. Zona kesesuaian PostGIS:** poligon `wp-ahp-zona.gpkg` dan **15 Kandidat Awal Lokasi Kelas Tinggi** (`KND_01..KND_15`).
- **26. Ringkasan kelas per kelurahan:** 11 poligon kelurahan dengan gradasi `% kelas Tinggi` dan atribut indikator PCA.

## Pemeriksaan cepat ketua kelompok

1. Periksa keselarasan raster skor C1–C5 terhadap jalan/batas kelurahan (tidak ada pergeseran piksel).
2. Bandingkan **Grup 20 (WP-AHP)** vs **Grup 21 (WP-Entropy)** dan aktifkan **Grup 22 (Perbedaan)** untuk melihat pergeseran kelas di Kelurahan Klojen & Oro-Oro Dowo.
3. Aktifkan **Grup 24 (Frekuensi perubahan kelas & Zona Tinggi Stabil)** bersama **15 Kandidat Lokasi** untuk memastikan seluruh 15 bintang berada pada zona hijau stabil (`0/10` perubahan).
