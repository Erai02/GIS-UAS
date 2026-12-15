# Tahap 5 — Pengolahan Sentinel-2, Ekstraksi Tekstur GLCM, dan Klasifikasi Tutupan Lahan (C4)

**AI Coding Agent:** Antigravity (melanjutkan fondasi Tahap 1–4 yang sebelumnya dikerjakan menggunakan Hermes Agent; seluruh keluaran Hermes Tahap 1–4 dipertahankan).

## 1. Tujuan

Menghasilkan dataset dan peta estimasi tutupan lahan Kecamatan Klojen beresolusi **10 meter (EPSG:32749)** dari citra satelit **Copernicus Sentinel-2B Level-2A** sebagai dasar ilmiah kriteria **C4 (Kesesuaian tutupan lahan)**, meliputi preprocessing radiometrik dan spasial, komposit citra, indeks spektral, fitur tekstur *Gray-Level Co-occurrence Matrix* (GLCM), pelatihan dua *classifier* (*Random Forest* dan *Support Vector Machine*), prediksi raster, integrasi PostGIS (`gis.tutupan_lahan`), proyek QGIS Tahap 5 (`maps/klojen-tahap5.qgz`), serta kesiapan evaluasi independen Tahap 10.

## 2. Sumber data Sentinel-2 dan pengadaan band SWIR

- **Scene:** `S2B_T49MFM_20261011T024748_L2A` (Tile MGRS `49MFM`, Processing Baseline `05.13`, produk `S2MSI2A`).
- **Tanggal akuisisi:** **11 Oktober 2026** (`2026-10-11T02:50:04.240Z`).
- **Sumber distribusi:** Earth Search STAC AWS publik (`sentinel-2-c1-l2a`), atribusi: *Contains modified Copernicus Sentinel data 2026*.
- **Band yang digunakan:**

| Band | Keterangan | Resolusi asli | Status akuisisi | Penyelarasan ke grid 10 m |
|---|---|---:|---|---|
| `B02` | Blue (490 nm) | 10 m | Tersedia sejak Tahap 2 (SHA-256 terverifikasi) | *Sub-window* eksak (tanpa resampling) |
| `B03` | Green (560 nm) | 10 m | Tersedia sejak Tahap 2 (SHA-256 terverifikasi) | *Sub-window* eksak (tanpa resampling) |
| `B04` | Red (665 nm) | 10 m | Tersedia sejak Tahap 2 (SHA-256 terverifikasi) | *Sub-window* eksak (tanpa resampling) |
| `B08` | Near Infrared (842 nm) | 10 m | Tersedia sejak Tahap 2 (SHA-256 terverifikasi) | *Sub-window* eksak (tanpa resampling) |
| `B11` | SWIR 1 (1610 nm) | 20 m | Diunduh COG window pada scene yang sama (`manifest_swir.json`) | Interpolasi *bilinear* (menyelaraskan grid; **tidak** meningkatkan resolusi spasial asli) |
| `B12` | SWIR 2 (2190 nm) | 20 m | Diunduh COG window pada scene yang sama (`manifest_swir.json`) | Interpolasi *bilinear* (menyelaraskan grid; **tidak** meningkatkan resolusi spasial asli) |
| `SCL` | Scene Classification Layer (QA) | 20 m | Tersedia sejak Tahap 2 | *Nearest-neighbor* (khusus masker kualitas, **bukan** klasifikasi tutupan lahan penelitian) |

## 3. Preprocessing dan komposit citra (`analysis/remote_sensing/preprocessing.py`)

- **Konversi reflektansi BOA:** untuk `DN ≠ 0` (NoData), dihitung pada presisi `float64` lalu dikonversi ke `float32`: $\rho_{\text{BOA}} = \text{DN} \times 0{,}0001 - 0{,}1$, dengan *clipping* fisik ke `[0,0; 1,0]` (nilai negatif = 0 piksel; hanya 3–6 piksel atap logam spekular > 1,0 yang dicatat dalam `preprocessing_manifest.json`). NoData raster kontinu ditetapkan `-9999.0`.
- **Masker kualitas SCL:** mengecualikan kelas SCL `{0, 1, 3, 8, 9, 10}` (NoData, jenuh/cacat, bayangan awan, awan sedang/tinggi, sirrus tipis). Di dalam Kecamatan Klojen terdapat **0 piksel** terblokir awan/bayangan/cacat (**87.421 / 87.421 piksel valid**).
- **Grid kanonis analisis:** CRS `EPSG:32749`, resolusi `10 m × 10 m`, dimensi **`569 baris × 321 kolom`** mencakup poligon Kecamatan Klojen ditambah **margin 10 piksel (100 m)** di keempat sisi untuk menjamin komputasi GLCM (3×3, 5×5, 7×7) bebas artefak tepi di dalam Klojen.
- **Komposit visualisasi (terpisah dari input ML):**
  - *True Color Composite* (TCC: R=B04, G=B03, B=B02) — *linear contrast stretch* persentil 2%–98% ke `uint8` (`data/processed/sentinel/tcc_klojen_10m.tif` & PNG).
  - *False Color Composite* (FCC: R=B08, G=B04, B=B03) — *linear contrast stretch* persentil 2%–98% ke `uint8` (`data/processed/sentinel/fcc_klojen_10m.tif` & PNG).

## 4. Indeks spektral (`analysis/remote_sensing/spectral_indices.py`)

Seluruh indeks tanpa satuan (*dimensionless*), rentang teoretis `[-1, 1]`, dengan perlindungan pembagian nol (`|denom| < 1e-6` → NoData `-9999.0`), NaN/Inf, dan masker wilayah. Ambang indeks tidak diperlakukan sebagai *ground truth* independen.

| Indeks | Rumus | Band | Min | Median | Rerata | Std | Max (Klojen) | Acuan |
|---|---|---|---:|---:|---:|---:|---:|---|
| **NDVI** | `(B08 - B04) / (B08 + B04)` | B08, B04 | -0,3468 | 0,1734 | 0,2391 | 0,1908 | 0,9150 | Rouse et al. (1974) |
| **NDBI** | `(B11 - B08) / (B11 + B08)` | B11 (20m→10m), B08 | -0,4402 | 0,1273 | 0,1009 | 0,1278 | 0,5474 | Zha et al. (2003) |
| **NDWI** | `(B03 - B08) / (B03 + B08)` | B03, B08 | -0,8235 | -0,2554 | -0,2879 | 0,1597 | 0,5265 | McFeeters (1996) |

## 5. Ekstraksi tekstur GLCM (`analysis/remote_sensing/glcm.py`)

- **Konfigurasi kelompok:** jendela geser (*moving window*) lokal **`5 × 5` piksel** (mendukung parameter `--window 3|5|7` untuk tugas individu berbasis digit NIM), pada band **B08 (NIR 10 m)** karena pita NIR menangkap kontras struktural paling tajam antara kanopi vegetasi, atap bangunan, jalan, dan tanah terbuka pada resolusi spasial asli 10 m (Haralick et al., 1973; Hall-Beyer, 2017).
- **Kuantisasi:** **16 tingkat keabuan** (`0..15`) dengan batas tetap reflektansi `[0,00; 0,60]` agar konsisten lintas eksekusi dan ukuran jendela.
- **Geometri pasangan:** jarak `d = 1` piksel, matriks simetris ternormalisasi dirata-ratakan pada **4 arah (`0°, 45°, 90°, 135°`)** untuk invarian rotasi.
- **Penanganan khusus:** pasangan piksel yang menyentuh NoData diabaikan; jendela tanpa pasangan valid menghasilkan `-9999.0`; jendela seragam (variansi = 0) menghasilkan `correlation = 1,0` sesuai konvensi `scikit-image`. Waktu komputasi terukur: **5,39 detik** untuk 7 fitur.
- **Catatan istilah:** *GLCM texture entropy* ($-\sum P_{i,j}\ln P_{i,j}$) adalah fitur ketidakteraturan tekstur citra lokal, **berbeda** dari metode pembobotan Shannon Entropy pada Tahap 7.
- **Verifikasi independen (`test_glcm.py`):** ketujuh fitur (`contrast`, `dissimilarity`, `homogeneity`, `asm`, `energy`, `correlation`, `glcm_entropy`) lolos uji kesesuaian numerik hingga 5 angka desimal terhadap `skimage.feature.graycomatrix` & `graycoprops` untuk seluruh jendela `3×3`, `5×5`, dan `7×7`.

## 6. Feature stack (`analysis/remote_sensing/feature_stack.py`)

Tersusun **16 fitur selaras** pada `data/processed/feature-stack/feature_stack_w5_10m.tif` (`16 × 569 × 321`, `float32`, EPSG:32749, 10 m):
- 6 band reflektansi BOA (`B02, B03, B04, B08, B11, B12`),
- 3 indeks spektral (`NDVI, NDBI, NDWI`),
- 7 fitur tekstur GLCM 5×5 B08 (`GLCM_contrast`, `GLCM_dissimilarity`, `GLCM_homogeneity`, `GLCM_asm`, `GLCM_energy`, `GLCM_correlation`, `GLCM_glcm_entropy`).
- Hasil QA: **87.421 piksel valid** di dalam Kecamatan Klojen, **0 piksel hilang**, **0 nilai non-finite**, **0 fitur konstan**.

## 7. Definisi kelas, sampel pelatihan, dan independensi pengujian

- **Skema 3 kelas tutupan lahan konsisten** (`NoData = 0` terpisah):
  - `1` = Area terbangun atau permukaan kedap air (*ESA WorldCover 50*),
  - `2` = Vegetasi (*ESA WorldCover 10, 20, 30, 40*),
  - `3` = Lahan terbuka (*ESA WorldCover 60*).
  - **Keputusan kelas badan air:** *ESA WorldCover 80 (Permanent water)* berjumlah **0 piksel** di dalam poligon Kecamatan Klojen dan **0 titik** pada survei lapangan (saluran Sungai Brantas perkotaan relatif sempit <10–15 m dan tertutup kanopi riparian pada skala 10 m), sehingga tidak ditambahkan kelas badan air tanpa dukungan sampel.
- **Sumber label pelatihan (*weak reference label*):** **ESA WorldCover 10m 2021 v200** (Zanaga et al., 2022; lisensi CC-BY 4.0; tile `S09E111`), diproyeksikan *nearest-neighbor* ke grid native 10 m Sentinel-2B. Dinyatakan secara transparan sebagai *weak reference label* publik tahun 2021 (selisih temporal 5 tahun terhadap citra Okt 2026), **bukan** *ground truth* lapangan.
- **Cakupan sampling & keterwakilan Kelas 3:** di dalam poligon Klojen saja, ESA WorldCover 2021 hanya memiliki 4 piksel kelas 60 (`Bare/sparse`), sedangkan pada jendela native Kota Malang (`890 × 722` pada scene `S2B_T49MFM_20261011T024748_L2A` yang sama) terdapat 299 piksel kelas 60 tersebar di 34 blok 500 m. Sampel latih diambil dari jendela scene yang sama dengan jarak antar-sampel minimal 50 m (Kelas 1 & 2, inti homogen 3×3) dan 20 m (Kelas 3) menghasilkan **2.113 sampel** (`Kelas 1 = 1.000`, `Kelas 2 = 1.000`, `Kelas 3 = 113`) pada **270 blok spasial 500 m × 500 m**.
- **Pencegahan *spatial leakage* & independensi data uji:**
  - Buffer eksklusi **`max(60 m, akurasi_GPS + 30 m)`** di sekeliling **seluruh 101 titik survei lapangan** → jarak minimum sampel latih ke titik survei mana pun terverifikasi **`66,5 m`** (> setengah lebar jendela GLCM 5×5 maupun 7×7); **0 titik survei** dipakai untuk pelatihan, seleksi fitur, atau *tuning*.
  - Validasi pengembangan menggunakan **5-fold `StratifiedGroupKFold`** berbasis blok spasial 500 m (0 blok tumpang tindih antar-fold; Roberts et al., 2017).

## 8. Pelatihan Random Forest, SVM, dan eksperimen kontribusi GLCM

Kedua model menggunakan sampel latih, 16 fitur, *seed* (`42`), dan 5-fold Spatial Block CV yang **identik**.

| Model & Konfigurasi | Fitur | Overall Accuracy | Cohen's Kappa | Macro F1 | F1 C1 (Terbangun) | F1 C2 (Vegetasi) | F1 C3 (Lahan terbuka) |
|---|---|---:|---:|---:|---:|---:|---:|
| **Random Forest** (`n_estimators=200, max_depth=20, min_samples_leaf=3, max_features='sqrt', class_weight='balanced_subsample'`) | Spektral + GLCM (16) | 0,8784 | 0,7749 | 0,7454 | 0,8851 | 0,9116 | 0,4396 |
| Random Forest (ablasi) | Spektral saja (9) | 0,8713 | 0,7619 | 0,7265 | 0,8807 | 0,9055 | 0,3934 |
| **SVM RBF Pipeline** (`StandardScaler` per fold, `C=10.0, gamma='scale', class_weight=None`) | **Spektral + GLCM (16)** | **0,9072** | **0,8275** | **0,7676** | **0,9165** | **0,9366** | **0,4497** |
| SVM RBF (ablasi) | Spektral saja (9) | 0,9134 | 0,8377 | 0,7573 | 0,9218 | 0,9418 | 0,4082 |

**Temuan eksperimen GLCM secara transparan:**
- Pada **Random Forest**, penambahan 7 fitur GLCM meningkatkan seluruh metrik (OA `+0,0071`, Kappa `+0,0130`, Macro-F1 `+0,0189`, F1 Lahan Terbuka `+0,0462`).
- Pada **SVM RBF**, penambahan GLCM meningkatkan **Macro-F1 sebesar `+0,0103`** (meningkatkan *recall* kelas minoritas Lahan Terbuka dari `0,2655` menjadi `0,3363` dan F1 dari `0,4082` menjadi `0,4497`), namun sedikit menurunkan OA (`-0,0062`) dan Kappa (`-0,0102`) dibanding fitur spektral saja.
- Lima fitur teratas *Random Forest Gini importance*: `NDWI` (0,1914), `B08` (0,1043), `NDVI` (0,1012), `B11` (0,0851), `B12` (0,0805); fitur GLCM tertinggi adalah `GLCM_contrast` (0,0386) dan `GLCM_glcm_entropy` (0,0328).

## 9. Prediksi raster, luas kelas, dan pemilihan model kandidat C4

Seluruh **87.421 piksel valid** (874,21 ha; 0 piksel NoData di dalam Klojen) diprediksi oleh kedua model (tingkat kesepakatan piksel RF vs SVM = **89,56%**):

| Kode | Kelas Tutupan Lahan | RF Piksel | RF Luas (ha) | RF (%) | SVM Piksel *(Kandidat C4)* | SVM Luas (ha) | SVM (%) |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | Area terbangun atau permukaan kedap air | 66.693 | 666,93 | 76,29% | **72.524** | **725,24** | **82,96%** |
| 2 | Vegetasi | 19.848 | 198,48 | 22,70% | **14.438** | **144,38** | **16,52%** |
| 3 | Lahan terbuka | 880 | 8,80 | 1,01% | **459** | **4,59** | **0,53%** |
| — | **Total area valid Kecamatan Klojen** | **87.421** | **874,21** | **100,00%** | **87.421** | **874,21** | **100,00%** |

- **Model kandidat C4 terpilih:** **Support Vector Machine (RBF)** (`tahap5-svm-v1`) karena unggul pada ketiga metrik 5-fold Spatial Block CV (`Macro-F1 = 0,7676`, `Kappa = 0,8275`, `OA = 0,9072`) dibanding RF (`Macro-F1 = 0,7454`, `Kappa = 0,7749`, `OA = 0,8784`).
- **Status:** `kandidat_menunggu_evaluasi_independen_tahap10`. Baik `landcover-random-forest.tif` maupun `landcover-svm.tif` tetap dipertahankan; status kandidat dapat diperbarui pada Tahap 10 setelah uji akurasi lapangan independen dan uji McNemar (Foody, 2004).
- **Kerangka C4 Tahap 6:** tersimpan di `data/processed/landcover/c4_suitability_framework.json` (skor kesesuaian 1–5 final ditetapkan pada Tahap 6; area terbangun tidak otomatis seluruhnya layak jemput tanpa memadukan C3 jalan & C5 persimpangan).

## 10. Integrasi PostGIS, QGIS Tahap 5, dan kesiapan Tahap 10

- **PostGIS (`database/tahap5_tutupan_lahan.py`):** raster kandidat dipoligonisasi (4-connectivity) menjadi **983 fitur `MultiPolygon` EPSG:32749** pada `gis.tutupan_lahan` dengan **0 geometri invalid**, **0 kosong**, **0 overlap**, dan luas total **`8.742.100,00 m²`** (selisih terhadap raster = **0,0000%**). Indeks spasial GiST `tutupan_lahan_geom_gix` aktif dan `gis.metadata_dataset` telah diperbarui.
- **QGIS Tahap 5 (`maps/klojen-tahap5.qgz`):** dibuat dari `maps/klojen-tahap4.qgz` dengan **17 grup layer** dan **36 layer valid** setelah dibuka ulang via PyQGIS (QGIS 3.44.16 LTR), path relatif, tanpa password database tertanam. Lihat panduan pemeriksaan di `docs/stage5-qgis/README.md`.
- **Kesiapan Tahap 10 (`analysis/remote_sensing/evaluation.py`):** prediksi kedua model telah diekstrak secara terkunci pada 19 kandidat uji independen (`Tier 1 = 15`, `Tier 2 = 19`) ke `data/processed/landcover/test_predictions_extracted.csv`. Fungsi *confusion matrix*, OA, Kappa, *Producer's/User's accuracy* (mengembalikan `None` bila penyebut 0), dan uji McNemar asimtotik + *exact binomial* telah lulus uji unit.

## 11. Cara menjalankan ulang dan keterbatasan

Jalankan dari akar repo:
```powershell
.\RUN_TAHAP5.bat
```
Opsi tambahan: `--force` (hitung ulang tanpa cache), `--restore-test` (uji pulih backup ke DB uji terpisah), `--decisions <path_csv_atau_xlsx>` (terapkan keputusan survei manual sebelum sinkronisasi).

**Keterbatasan utama:**
1. Selisih temporal antara *weak reference* ESA WorldCover 2021 dan Sentinel-2B Oktober 2026 berpotensi menimbulkan *label noise* pada lahan yang berubah fungsi.
2. Kelas 3 (`lahan terbuka`) berproporsi sangat kecil di pusat Kota Malang (`F1 CV = 0,4497`) dan belum memiliki titik uji lapangan ber-GPS ≤ 20 m (`missing_actual_classes = [3]`).
3. Band SWIR `B11`/`B12` beresolusi asli 20 m sehingga NDBI pada grid 10 m mengandung kehalusan interpolasi bilinear.
4. Evaluasi akurasi lapangan final dan uji McNemar resmi belum disimpulkan di Tahap 5 (menunggu konfirmasi foto manual dan pelaksanaan Tahap 10).

## 12. Referensi ilmiah

1. Breiman, L. (2001). Random forests. *Machine Learning*, 45(1), 5–32. https://doi.org/10.1023/A:1010933404324
2. Cortes, C., & Vapnik, V. (1995). Support-vector networks. *Machine Learning*, 20(3), 273–297. https://doi.org/10.1007/BF00994018
3. Foody, G. M. (2004). Thematic map comparison: Evaluating the statistical significance of differences in classification accuracy. *Photogrammetric Engineering & Remote Sensing*, 70(5), 627–633. https://doi.org/10.14358/PERS.70.5.627
4. Hall-Beyer, M. (2017). Practical guidelines for choosing GLCM textures to use in landscape classification tasks over a range of moderate spatial scales. *International Journal of Remote Sensing*, 38(5), 1312–1338. https://doi.org/10.1080/01431161.2016.1278314
5. Haralick, R. M., Shanmugam, K., & Dinstein, I. (1973). Textural features for image classification. *IEEE Transactions on Systems, Man, and Cybernetics*, SMC-3(6), 610–621. https://doi.org/10.1109/TSMC.1973.4309314
6. McFeeters, S. K. (1996). The use of the Normalized Difference Water Index (NDWI) in the delineation of open water features. *International Journal of Remote Sensing*, 17(7), 1425–1432. https://doi.org/10.1080/01431169608948714
7. Roberts, D. R., Bahn, V., Ciuti, S., Boyce, M. S., Elith, J., Guillera-Arroita, G., ... & Dormann, C. F. (2017). Cross-validation strategies for data with temporal, spatial, hierarchical, or phylogenetic structure. *Ecography*, 40(8), 913–929. https://doi.org/10.1111/ecog.02881
8. Rouse, J. W., Haas, R. H., Schell, J. A., & Deering, D. W. (1974). Monitoring vegetation systems in the Great Plains with ERTS. *NASA Special Publication*, 351, 309–317.
9. Zanaga, D., Van De Kerchove, R., Daems, D., De Keersmaecker, W., Brockmann, C., Kirches, G., ... & Arino, O. (2022). *ESA WorldCover 10 m 2021 v200*. Zenodo. https://doi.org/10.5281/zenodo.7254221
10. Zha, Y., Gao, J., & Ni, S. (2003). Use of normalized difference built-up index in automatically mapping urban areas from TM imagery. *International Journal of Remote Sensing*, 24(3), 583–594. https://doi.org/10.1080/01431160304987
