# Tahap 8 — Weighted Product Spasial, Klasifikasi Kesesuaian, dan Analisis Sensitivitas

## 1. Tujuan dan formulasi matematis

Tahap 8 menghitung indeks kesesuaian lokasi titik jemput transportasi daring per sel raster 10 m (`87.421` sel valid di Kecamatan Klojen) menggunakan metode **Weighted Product** (diadaptasi dari artikel acuan [A1] Bachriwindi et al., 2019 ke domain spasial per sel raster) untuk dua skenario utama (**WP-AHP** sebagai baseline dan **WP-Entropy** sebagai pembanding), lalu mengevaluasi kepekaan model melalui **10 skenario sensitivitas OAT ±20%**.

Karena seluruh lima kriteria Tahap 6 telah direklasifikasi menjadi skor kesesuaian positif `1–5` (di mana `5` selalu paling sesuai), seluruh eksponen bobot bernilai **positif** (tidak dilakukan pembalikan eksponen negatif ganda):

$$S_i = \prod_{j=1}^{5} x_{ij}^{w_j} = \exp\!\left(\sum_{j=1}^{5} w_j \ln(x_{ij})\right), \qquad V_i = \frac{S_i}{\sum_{k=1}^{n} S_k}, \qquad \sum_{i=1}^{n} V_i = 1$$

## 2. Validasi numerik S dan V (`analysis/weighted_product/calculate.py`)

Perhitungan dijalankan pada presisi penuh **`float64`**:

| Skenario | $S_{\min}$ | $S_{\text{median}}$ | $S_{\text{mean}}$ | $S_{\max}$ | $V_{\min}$ | $V_{\max}$ | $\sum V_i$ | Selisih maks log vs perkalian |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **WP-AHP** | 1,1551 | 3,5229 | 3,4211 | 4,7963 | $3{,}862 \times 10^{-6}$ | $1{,}604 \times 10^{-5}$ | `1,000000000000000` | $4{,}50 \times 10^{-16}$ |
| **WP-Entropy** | 1,1092 | 3,1578 | 3,1097 | 4,7697 | $4{,}080 \times 10^{-6}$ | $1{,}755 \times 10^{-5}$ | `1,000000000000000` | $5{,}42 \times 10^{-16}$ |

Ekspresi QGIS Raster Calculator yang ekuivalen tersimpan pada `data/processed/wp/qgis_raster_calculator_expressions.txt` beserta 3 sel sampel aktual untuk verifikasi perhitungan manual mahasiswa. Indeks visualisasi terpisah `wp-*-V-vis-index.tif` ($V \times N_{\text{valid}}$) diberi nama berbeda dan bukan pengganti $V$ asli.

## 3. Klasifikasi tiga kelas dan perbandingan WP-AHP vs WP-Entropy

Evaluasi tiga skema klasifikasi pada baseline $V$ WP-AHP menetapkan **Equal Interval pada rentang $[V_{\min}, V_{\max}]$ baseline WP-AHP** sebagai metode utama dengan ambang terkunci tetap:
- **$t_1$ (Rendah / Sedang):** $7{,}9203 \times 10^{-6}$ (ekuivalen $S = 2{,}3688$)
- **$t_2$ (Sedang / Tinggi):** $1{,}1979 \times 10^{-5}$ (ekuivalen $S = 3{,}5826$)

Ambang tetap ini diterapkan pada WP-Entropy (perbandingan primer) dan seluruh 10 skenario sensitivitas agar perpindahan kelas murni mencerminkan perubahan bobot tanpa pergeseran ambang. Keluaran WP-Entropy berambang mandiri turut disimpan terpisah (`wp-entropy-class-own-threshold.tif`).

| Kelas Kesesuaian | WP-AHP (piksel) | WP-AHP (ha) | WP-AHP (%) | WP-Entropy Ambang Tetap (piksel) | WP-Entropy (ha) | WP-Entropy (%) | Selisih Luas (ha) |
|---|---:|---:|---:|---:|---:|---:|---:|
| **1 · Rendah** | 5.474 | 54,74 | 6,26% | 8.950 | 89,50 | 10,24% | +34,76 |
| **2 · Sedang** | 43.886 | 438,86 | 50,20% | 38.733 | 387,33 | 44,31% | −51,53 |
| **3 · Tinggi** | 38.061 | 380,61 | 43,54% | 39.738 | 397,38 | 45,46% | +16,77 |
| **Total Valid** | **87.421** | **874,21** | **100,00%** | **87.421** | **874,21** | **100,00%** | **0,00** |

**Perbandingan spasial WP-AHP vs WP-Entropy:**
- Sel kelas sama: **67.530 piksel (77,25%)**; sel berubah kelas: **19.891 piksel (22,75% = 198,91 ha)**, terdiri dari 9.046 naik kelas dan 10.845 turun kelas di Entropy.
- Korelasi nilai $V$: Pearson $r = 0{,}8428$, Spearman $\rho = 0{,}8569$. Perbedaan terbesar terjadi pada kelurahan berpenduduk rendah namun berakses jalan tinggi (seperti Kelurahan Klojen & Oro-Oro Dowo) yang nilainya turun pada WP-Entropy akibat bobot C2 tinggi (`0,3654`).

## 4. Analisis sensitivitas 10 skenario OAT ±20% (`analysis/weighted_product/sensitivity.py`)

Perubahan $\delta = \pm 20\%$ diterapkan pada bobot awal sebelum normalisasi ($w'_j = w_j(1+\delta)$, lalu $w'' = w'/\sum w'$), dengan ambang kelas $V$ baseline WP-AHP dikunci tetap:

| Skenario | Kriteria | $\delta$ Pra-Norm | $w$ Awal | $w$ Akhir Norm | $\Delta w$ Aktual | Sel Berubah | % Berubah | Naik | Turun | Luas Berubah (ha) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `C1-minus20` | C1 | −20% | 0,208003 | 0,173625 | −16,53% | 3.592 | **4,11%** | 1.975 | 1.617 | 35,92 |
| `C1-plus20` | C1 | +20% | 0,208003 | 0,239635 | +15,21% | 1.365 | 1,56% | 613 | 752 | 13,65 |
| `C2-minus20` | C2 | −20% | 0,135775 | 0,111652 | −17,77% | 2.507 | 2,87% | 1.426 | 1.081 | 25,07 |
| `C2-plus20` | C2 | +20% | 0,135775 | 0,158624 | +16,83% | 2.510 | 2,87% | 1.462 | 1.048 | 25,10 |
| `C3-minus20` | C3 | −20% | 0,297269 | 0,252849 | −14,94% | 1.936 | 2,21% | 858 | 1.078 | 19,36 |
| `C3-plus20` | C3 | +20% | 0,297269 | 0,336715 | +13,27% | 2.183 | 2,50% | 1.149 | 1.034 | 21,83 |
| `C4-minus20` | C4 | −20% | 0,186417 | 0,154909 | −16,90% | 1.859 | 2,13% | 860 | 999 | 18,59 |
| `C4-plus20` | C4 | +20% | 0,186417 | 0,215666 | +15,69% | 2.567 | 2,94% | 1.580 | 987 | 25,67 |
| `C5-minus20` | C5 | −20% | 0,172536 | 0,142964 | −17,14% | 2.831 | 3,24% | 1.109 | 1.722 | 28,31 |
| `C5-plus20` | C5 | +20% | 0,172536 | 0,200137 | +16,00% | 2.138 | 2,45% | 1.030 | 1.108 | 21,38 |

### Ranking sensitivitas kriteria & peta stabilitas agregat

1. **C2 (Kepadatan penduduk):** rerata berubah **2,87%** (maks 2,87%) — **paling sensitif secara rata-rata** meskipun bobot AHP-nya paling kecil (`0,1358`), karena variasi skor spasial C2 paling lebar.
2. **C5 (Jarak persimpangan):** rerata **2,84%** (maks 3,24%).
3. **C1 (Jarak pusat aktivitas):** rerata **2,83%** (maks **4,11%** pada `C1-minus20` — pergeseran skenario tunggal terbesar).
4. **C4 (Kesesuaian tutupan lahan):** rerata **2,53%** (maks 2,94%).
5. **C3 (Aksesibilitas jalan):** rerata **2,36%** (maks 2,50%) — paling stabil meski bobot AHP terbesar (`0,2973`), karena jalan bermotor merata padat di Klojen.

- **Stabilitas agregat (`wp-sensitivity-change-frequency.tif`):** **89,44%** sel (`78.191` piksel; `781,91 ha`) **tidak pernah berpindah kelas (0/10)** pada seluruh 10 skenario; **10,56%** (`9.230` piksel; `92,30 ha`) berpindah pada ≥ 1 skenario.
- **Zona kelas Tinggi stabil:** **34.954 piksel (349,54 ha)** atau **91,84%** dari luas kelas Tinggi baseline tetap berada di kelas Tinggi pada seluruh 10 skenario. Stabilitas ini merupakan stabilitas model terhadap perturbasi bobot, bukan bukti akurasi lapangan.

## 5. Integrasi PostGIS, QGIS Tahap 8, dan kesiapan Tahap 9–12

- **PostGIS (`database/tahap8_integrasi.py`):** `gis.wp_hasil_ahp` (1.900 MultiPolygon, 8.742.100 m², 0 invalid, 0 overlap), `gis.wp_hasil_entropy` (1.485 MultiPolygon), `gis.wp_zona_kesesuaian` (33 zona kelurahan × kelas + ekspor WebGIS `EPSG:4326` GeoJSON), `gis.wp_kelurahan_ringkasan` (11 kelurahan), `gis.wp_kandidat_15_lokasi` (15 titik), `gis.wp_sensitivitas` (10 skenario), dan `gis.wp_metadata` — seluruh tabel spasial berindeks GiST.
- **QGIS Tahap 8 (`maps/klojen-tahap8.qgz`):** **26 grup** (9 grup baru Tahap 6–8), **68 layer valid** setelah dibuka ulang PyQGIS, tampilan default peta kesesuaian WP-AHP + 15 kandidat lokasi, tanpa password DB tertanam.
- **Persiapan Tahap 9, 10, 12:**
  - `prep_tahap9_moran_cells.csv.gz` (87.421 sel dengan indeks baris/kolom untuk bobot spasial sparse Moran/LISA).
  - `prep_tahap9_pca_kelurahan.csv` & `.gpkg` (11 kelurahan dengan indikator non-redundan).
  - `prep_tahap10_wp_eval_95.csv` (ekstraksi 95 kandidat WP Tahap 4.1, status sementara menunggu verifikasi foto).
  - `prep_tahap12_kandidat_15_lokasi.{csv,gpkg,geojson}` (15 kandidat lokasi kelas Tinggi stabil tersebar di 8 kelurahan, jarak antar-kandidat minimal 361,4 m; bukan penetapan izin berhenti resmi, menunggu penilaian narasumber Tahap 12).
- **Pengujian & reproduksi:** 5/5 tes otomatis `analysis/weighted_product/test_wp.py` + `database/verify_tahap8.sql` lulus. Jalankan ulang dengan `.\RUN_TAHAP6_8.bat` (atau `--restore-test`).
