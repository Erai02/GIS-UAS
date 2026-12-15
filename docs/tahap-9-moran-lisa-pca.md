# Tahap 9 — Autokorelasi Spasial (Global Moran's I & LISA), Koreksi FDR, PCA, dan Clustering

- **Agen pengerjaan:** Antigravity (melanjutkan baseline Tahap 6–8).
- **Unit analisis utama:** 87.421 sel raster valid (`10 × 10 m`, `EPSG:32749`, luas rasterisasi `874,21 ha`) pada nilai `V` Weighted Product AHP (`data/processed/wp/ahp/wp-ahp-V.tif`).
- **Unit analisis PCA:** 11 kelurahan Kecamatan Klojen (`data/processed/wp/prep_tahap9_pca_kelurahan.csv`).

## 1. Matriks Bobot Spasial (`analysis/spatial_statistics/weights.py`)
Konfigurasi kelompok utama menggunakan **Queen contiguity** sparse (`scipy.sparse.csr_matrix`, row-standardized) yang dibangun langsung dari indeks `(row_0, col_0)` sel valid tanpa pernah melintasi area `NoData` dan tanpa membentuk matriks dense `87.421 × 87.421`. Modul juga menyediakan **Rook**, **KNN**, dan **Distance-Band** untuk kebutuhan eksperimen individual berbasis NIM (Tahap 14).

| Metrik Diagnostik Matriks Bobot | Nilai |
|---|---:|
| Metode baseline kelompok | Queen contiguity (maks 8 tetangga, row-standardized) |
| Jumlah observasi (`n`) | 87.421 |
| Jumlah tautan berarah (`nnz`) | 693.794 (346.897 pasangan tak berarah) |
| `S0` (row-standardized) | 87.421,0 |
| Rata-rata / Min / Maks tetangga | 7,9362 / 1 / 8 |
| Sel pulau (`0` tetangga) | 0 |
| Komponen spasial terhubung | 1 komponen tunggal (87.421 sel) |
| Simetri matriks biner / Diagonal nol | Ya (0 asimetri) / Ya (diagonal = 0) |
| Galat maksimum row-standardization | `2,22 × 10⁻¹⁶` |

## 2. Global Moran's I (`analysis/spatial_statistics/moran_global.py`)
Menggunakan rumus baku $I = \frac{n}{S_0}\frac{\sum_i\sum_j w_{ij} z_i z_j}{\sum_i z_i^2}$ dengan 999 permutasi Monte Carlo (`seed = 42`, $\alpha = 0,05$, resolusi minimum p-value `1/1000 = 0,001`).

| Statistik Global Moran's I | Nilai |
|---|---:|
| Global Moran's `I` observasi | **0,852645** |
| Expected Moran's `E[I] = -1/(n-1)` | **-0,000011** |
| Variansi / SE (Randomization, Cliff & Ord 1981) | `2,893 × 10⁻⁶` / `0,001701` |
| Z-score (Randomization) | **501,30** |
| Z-score (999 Permutasi, `seed=42`) | **500,54** |
| p-value permutasi dua sisi (999 permutasi) | **0,0010** (resolusi minimum `1/1000`, tidak diklaim `0`) |
| Keputusan ($\alpha = 0,05$) | **Signifikan — Autokorelasi spasial positif sangat kuat** |

Visualisasi Moran Scatterplot (hexbin density atas seluruh 87.421 sel valid) tersimpan pada `evidence/tahap9/01-moran-scatterplot.png`.

## 3. Local Moran's I (LISA) & Koreksi Pengujian Berganda FDR
Local Moran's I dihitung dengan *conditional permutation* (`999` permutasi, `seed = 42`) terhadap seluruh `87.421` sel teruji (0 pulau). Kuadran didefinisikan secara eksplisit dari tanda `(z_std, spatial_lag)`. Karena dilakukan `87.421` pengujian simultan, disediakan dua keluaran: tanpa koreksi (`p < 0,05`, referensi tambahan) dan **terkoreksi False Discovery Rate Benjamini–Hochberg (`q < 0,05`, keluaran utama)**.

| Kode | Kategori LISA | Raw (`p < 0,05`) Piksel | Raw Luas (ha) | Raw (%) | **FDR BH (`q < 0,05`) Piksel** | **FDR Luas (ha)** | **FDR (%)** |
|---:|---|---:|---:|---:|---:|---:|---:|
| 0 | Tidak signifikan | 50.519 | 505,19 | 57,79% | **60.384** | **603,84** | **69,07%** |
| 1 | High-High (Hotspot) | 20.283 | 202,83 | 23,20% | **14.325** | **143,25** | **16,39%** |
| 2 | Low-Low (Coldspot) | 16.286 | 162,86 | 18,63% | **12.595** | **125,95** | **14,41%** |
| 3 | High-Low (Spatial Outlier) | 167 | 1,67 | 0,19% | **45** | **0,45** | **0,05%** |
| 4 | Low-High (Spatial Outlier) | 166 | 1,66 | 0,19% | **72** | **0,72** | **0,08%** |
| **Total** | **Sel valid Klojen** | **87.421** | **874,21** | **100,00%** | **87.421** | **874,21** | **100,00%** |

- Total sel signifikan turun dari **36.902 sel (42,21%)** sebelum koreksi menjadi **27.037 sel (30,93%)** setelah koreksi FDR BH.
- Enam raster kanonis (`EPSG:32749`, `NoData = 255` untuk klaster, `-9999.0` untuk float): `lisa-local-I.tif`, `lisa-pvalue.tif`, `lisa-qvalue-fdr.tif`, `lisa-cluster-raw.tif`, `lisa-cluster-fdr.tif`, dan `moran-spatial-lag.tif` pada `data/processed/spatial_stats/`.
- Peta pembanding tersimpan di `evidence/tahap9/02-lisa-fdr-vs-raw.png`.

## 4. Principal Component Analysis (PCA) & Clustering PC1 (11 Kelurahan)
### Indikator yang Dipilih vs Dikecualikan
Dipilih 5 indikator input non-redundan yang merepresentasikan C1–C5 (distandardisasi z-score dengan `StandardScaler`):
1. `mean_c1_dist_m` (C1 — rata-rata jarak pusat aktivitas, m)
2. `kepadatan_jiwa_per_km2` (C2 — kepadatan penduduk agregat kelurahan, jiwa/km²)
3. `mean_c3_dist_m` (C3 — rata-rata jarak jalan bermotor, m)
4. `pct_terbangun` (C4 — persentase tutupan lahan terbangun, %)
5. `mean_c5_dist_m` (C5 — rata-rata jarak persimpangan, m)

Kolom keluaran WP (`mean_wp_ahp_S`, `mean_wp_ahp_V`, `pct_kelas_*`), komplementer (`pct_vegetasi`), ukuran administratif (`luas_km2`, `piksel_valid`), `mean_sens_freq`, dan koordinat centroid dikecualikan secara eksplisit sebelum klasterisasi.

### Eigenvalue & Explained Variance
| Komponen | Eigenvalue | Explained Variance (%) | Cumulative Variance (%) |
|---|---:|---:|---:|
| **PC1** | **2,7386** | **49,79%** | **49,79%** |
| **PC2** | **1,3909** | **25,29%** | **75,08%** |
| PC3 | 0,8729 | 15,87% | 90,95% |
| PC4 | 0,3360 | 6,11% | 97,06% |
| PC5 | 0,1616 | 2,94% | 100,00% |

Konvensi tanda PC1 diorientasikan konsisten sehingga arah positif berkorelasi dengan kepadatan penduduk lebih tinggi (`+0,716`), persentase terbangun lebih tinggi (`+0,620`), serta jarak jalan (`-0,769`) dan jarak persimpangan (`-0,736`) lebih pendek (catatan: `mean_c1_dist_m` berkorelasi `+0,679` dengan PC1 karena Samaan dan Kasin berpenduduk sangat padat sekaligus memiliki jarak rata-rata POI sedikit lebih besar di zona permukiman padat).

### Clustering 1D pada Skor PC1 (Adaptasi Almais et al., 2023 [A2])
| Konfigurasi `k` | Silhouette Score | Inertia | Ukuran Klaster | Singleton? | Stabilitas ARI (5 seed) |
|---:|---:|---:|---|---:|---:|
| `k = 2` | 0,4619 | 10,8767 | `{1: 8, 2: 3}` | Tidak | 1,0000 |
| **`k = 3` (Terpilih)** | **0,6106** | **3,0813** | **`{1: 3, 2: 6, 3: 2}`** | **Tidak** | **1,0000** |
| `k = 4` | 0,5783 | 0,9420 | `{1: 3, 2: 5, 3: 2, 4: 1}` | Ya | 1,0000 |

Anggota klaster terpilih (`k = 3`):
- **PCA-1 (PC1 Rendah, n=3):** Klojen, Oro-Oro Dowo, Bareng.
- **PCA-2 (PC1 Menengah, n=6):** Rampal Celaket, Kiduldalem, Sukoharjo, Kauman, Gading Kasri, Penanggungan.
- **PCA-3 (PC1 Tinggi, n=2):** Samaan, Kasin.

## 5. Perbandingan Agregasi LISA vs PCA pada 11 Kelurahan
Raster LISA (FDR) diagregasikan ke 11 kelurahan agar unit analisisnya sepadan dengan PCA:
- Korelasi Spearman PC1 terhadap `% Coldspot (LL)`: **$\rho = -0,7364$** (kelurahan dengan skor PC1 rendah cenderung memiliki proporsi coldspot jauh lebih tinggi, seperti Oro-Oro Dowo 30,16% LL dan Klojen 26,61% LL).
- Korelasi Spearman PC1 terhadap `mean_wp_ahp_V`: **$\rho = +0,6273$**.
- Korelasi Spearman PC1 terhadap `% Hotspot (HH)`: **$\rho = +0,3091$** — terdapat perbedaan penting karena **Sukoharjo** (`PCA-2`, PC1 `+0,91`) memiliki hotspot tertinggi (**42,48% HH**, `80,88%` WP Tinggi), dan **Bareng** (`PCA-1`, PC1 `-2,18`) terpolarisasi kuat antara hotspot (**33,73% HH** di koridor barat/tengah) dan coldspot (**21,49% LL** di zona minim jalan), menunjukkan bahwa klaster PCA kelurahan tidak identik dengan distribusi hotspot mikro 10 m.

Sebagai eksperimen eksploratif terpisah pada 11 poligon kelurahan (`Queen` poligon), Global Moran's `I = 0,0246` (`p_perm = 0,5080`, 0 kelurahan signifikan LISA), yang menegaskan bahwa autokorelasi kuat terutama terjadi pada skala spasial raster 10 m dan bukan sekadar efek batas kelurahan semata.

## 6. Interpretasi & Keterbatasan
- Nilai Global Moran's I tinggi (`0,8526`) sebagian merupakan sifat inheren raster jarak kontinu (`C1`, `C3`, `C5`) serta nilai agregat tingkat kelurahan pada `C2` (`kepadatan_penduduk`); oleh karena itu autokorelasi positif tidak boleh ditafsirkan sebagai bukti langsung tingginya permintaan aktual transportasi daring.
- PCA pada 11 kelurahan berstatus **eksploratif** karena ukuran sampel kecil (`n = 11`).
- Koreksi BH FDR mengasumsikan independensi atau ketergantungan positif tertentu (PRDS); dependensi spasial sel bertetangga tetap perlu dicatat sebagai keterbatasan inferensi statistik.
