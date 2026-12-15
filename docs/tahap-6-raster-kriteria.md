# Tahap 6 — Pembuatan dan Reklasifikasi Raster Lima Kriteria (C1–C5)

**AI Coding Agent:** Antigravity (melanjutkan Tahap 1–4 dari Hermes Agent dan Tahap 4.1–5 dari Antigravity).

## 1. Tujuan dan grid analisis kanonis

Tahap 6 menghasilkan lima raster kriteria spasial yang 100% selaras pada grid kanonis Tahap 5 (`data/processed/sentinel/klojen_mask_10m.tif`) sebagai input langsung pembobotan Shannon Entropy (Tahap 7) dan Weighted Product (Tahap 8):

- **CRS:** `EPSG:32749` (WGS 84 / UTM Zone 49S; satuan meter).
- **Resolusi:** `10 × 10 m` (100 m² per piksel).
- **Dimensi & transformasi affine:** `569 baris × 321 kolom`, origin `(677630,0; 9121010,0)`, extent `(677630,0; 9115320,0; 680840,0; 9121010,0)`.
- **Mask & jumlah sel valid:** **87.421 piksel valid** (**874,21 ha**), tepat sama dengan Tahap 5.
- **NoData:** `-9999.0` (raster kontinu `float32`), `0` (raster skor `uint8` skala `1–5`). Seluruh skor valid bernilai bilangan bulat positif `1–5` (tidak ada skor `0` pada sel valid).
- **Indeks manual mahasiswa:** Python menggunakan indeks berbasis 0 (`row_0`, `col_0`), sedangkan lembar manual NIM menggunakan berbasis 1 (`row_1 = row_0 + 1`, `col_1 = col_0 + 1`); disediakan fungsi `extract_manual_three_cells()` pada `analysis/criteria/grid.py`.

## 2. Konfigurasi eksternal dan definisi lima kriteria

Seluruh aturan reklasifikasi disimpan terpisah dalam `analysis/criteria/reclassification_config.json` (versi `tahap6-criteria-v1.0`) agar mudah diaudit dan diubah pada eksperimen individu Tahap 14 tanpa memodifikasi kode inti. Urutan kriteria tetap: **C1 → C2 → C3 → C4 → C5**.

| Kode | Kriteria | Sumber Data | Arah Mentah → Skor | Ringkasan Metode |
|---|---|---|---|---|
| **C1** | Jarak pusat aktivitas | `gis.poi` (971 POI relevan setelah seleksi 10 kategori bangkitan & deduplikasi 14 duplikat ≤ 25 m) | *Cost* → *Benefit* (1–5) | Jarak Euclidean `cKDTree` ke POI pusat aktivitas terdekat (m). |
| **C2** | Kepadatan penduduk | `gis.kepadatan_penduduk` (11 kelurahan, BPS/Disdukcapil 2025 Sem I, `kepadatan_jiwa_per_km2`) | *Benefit* → *Benefit* (1–5) | Rasterisasi nilai asli kelurahan ke grid 10 m (tanpa membuat variasi buatan sub-kelurahan). |
| **C3** | Aksesibilitas jalan | `gis.jaringan_jalan` (2.335 ruas bermotor publik, mengecualikan `motor=0`, `private`, `no`) | *Cost* jarak + modifikasi hierarki → *Benefit* (1–5) | Jarak `distance_transform_edt` ke jalan bermotor publik terdekat dikombinasikan dengan penalti −1 pada arteri bervolume tinggi (`trunk/primary/links`) dan gang/service (`living_street/service`) saat skor jarak dasar ≥ 4. |
| **C4** | Kesesuaian tutupan lahan | `data/processed/landcover/landcover-kandidat-c4.tif` (SVM `tahap5-svm-v1`, SHA-256 terverifikasi) | Kategoris → *Benefit* (1, 3, 4) | Pemetaan kelas tutupan lahan: Terbangun = **4**, Lahan terbuka = **3**, Vegetasi = **1** (tidak memaksakan skor 5 karena piksel terbangun 10 m mencakup atap bangunan privat). |
| **C5** | Jarak persimpangan jalan | `gis.persimpangan_jalan` (2.244 simpul `derajat ≥ 3` pada jalan bermotor publik) | Non-monoton optimal → *Benefit* (1–5) | Jarak Euclidean `cKDTree`; zona < 15 m diberi skor 2 (area konflik persimpangan), jarak optimal 15–40 m diberi skor 5. |

## 3. Tabel reklasifikasi C1–C5 (Skala 1–5)

Seluruh ambang numerik di bawah ini merupakan **adaptasi penelitian** berbasis literatur transportasi perkotaan (Daniels & Mulley, 2013; El-Geneidy et al., 2014; Shaheen et al., 2016; SNI 03-1733-2004; TRB Access Management Manual, 2014; AASHTO, 2018; lihat `docs/bibliografi.md`) yang disesuaikan dengan karakteristik jaringan padat Kecamatan Klojen, **bukan** klaim regulasi lalu lintas baku maupun hasil *tuning* terhadap data survei lapangan.

| Kriteria | Skor 1 (Sangat Tidak Sesuai) | Skor 2 (Tidak Sesuai) | Skor 3 (Cukup Sesuai) | Skor 4 (Sesuai) | Skor 5 (Sangat Sesuai) |
|---|---|---|---|---|---|
| **C1 (m)** | `≥ 200 m` | `130 – < 200 m` | `80 – < 130 m` | `40 – < 80 m` | `< 40 m` |
| **C2 (jiwa/km²)** | `< 8.500` *(Klojen, Oro-Oro Dowo)* | `8.500 – < 11.000` *(Gading Kasri, Kauman)* | `11.000 – < 13.000` *(Rampal Celaket, Kasin, Penanggungan)* | `13.000 – < 16.000` *(Kiduldalem, Bareng, Sukoharjo)* | `≥ 16.000` *(Samaan: 19.700)* |
| **C3 (m + hierarki)** | `≥ 80 m` | `50 – < 80 m` | `30 – < 50 m` (atau `15–30 m` arteri/gang) | `15 – < 30 m` koridor optimal (atau `≤ 15 m` arteri/gang) | `≤ 15 m` koridor optimal (`secondary/tertiary/residential/unclassified`) |
| **C4 (kelas)** | Vegetasi (`2`) | — | Lahan terbuka (`3`) | Area terbangun / kedap air (`1`) | — |
| **C5 (m)** | `≥ 110 m` | `< 15 m` *(zona konflik simpang)* | `70 – < 110 m` | `40 – < 70 m` | `15 – < 40 m` *(jarak optimal)* |

## 4. Statistik raster mentah dan skor (87.421 piksel valid)

| Kriteria | Min | Median | Rerata | Maks | Skor 1 (px) | Skor 2 (px) | Skor 3 (px) | Skor 4 (px) | Skor 5 (px) | Rerata Skor |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **C1** (m) | 0,30 | 61,36 | 71,78 | 402,20 | 3.255 | 8.567 | 19.631 | 29.830 | 26.138 | 3,7672 |
| **C2** (jiwa/km²) | 7.148 | 12.444 | 11.519 | 19.700 | 21.514 | 16.950 | 22.213 | 21.611 | 5.133 | 2,6784 |
| **C3** (m) | 0,00 | 10,00 | 16,69 | 219,32 | 2.668 | 4.598 | 19.290 | 36.869 | 23.996 | 3,8571 |
| **C4** (kelas) | 1 | 1 | — | 3 | 14.438 | 0 | 459 | 72.524 | 0 | 3,4993 |
| **C5** (m) | 0,17 | 35,31 | 40,66 | 286,62 | 2.664 | 12.285 | 8.841 | 25.719 | 37.912 | 3,9601 |

## 5. Matriks korelasi Spearman antar-kriteria (`N = 87.421`)

| Kriteria | C1 | C2 | C3 | C4 | C5 |
|---|---:|---:|---:|---:|---:|
| **C1** | `+1,000` | `-0,121` | `-0,043` | `+0,050` | `+0,031` |
| **C2** | `-0,121` | `+1,000` | `+0,028` | `+0,041` | `+0,016` |
| **C3** | `-0,043` | `+0,028` | `+1,000` | `+0,033` | `+0,181` |
| **C4** | `+0,050` | `+0,041` | `+0,033` | `+1,000` | `+0,119` |
| **C5** | `+0,031` | `+0,016` | `+0,181` | `+0,119` | `+1,000` |

Seluruh korelasi antar-kriteria sangat rendah (`|ρ| ≤ 0,181`), menunjukkan tidak ada redundansi berlebihan antar lima kriteria. Korelasi tertinggi terjadi antara C3 dan C5 (`ρ = +0,181`) yang wajar karena keduanya berbasis jaringan jalan bermotor.

## 6. Keterbatasan, pengujian, dan cara menjalankan ulang

- **Keterbatasan:** (1) `gis.poi` Tahap 2 dipotong pada batas Kecamatan Klojen sehingga berpotensi memiliki *edge effect* di tepi kecamatan; (2) C2 berupa agregat 11 kelurahan; (3) atribut OSM tidak memuat rambu larangan berhenti resmi; (4) C4 menggunakan model kandidat SVM Tahap 5 yang menunggu evaluasi final Tahap 10.
- **Pengujian:** 4/4 tes otomatis pada `analysis/criteria/test_criteria.py` lulus penuh.
- **Reproduksi:** Jalankan `.\RUN_TAHAP6.bat` (atau `.\RUN_TAHAP6_8.bat --force`). Keluaran tersimpan di `data/processed/criteria/{raw,scored}/` dan `evidence/tahap6/`.
