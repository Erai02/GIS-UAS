# Tahap 7 — Pembobotan Multikriteria: AHP Kelompok, Shannon Entropy, dan Persiapan Bobot Personal NIM

## 1. Tujuan

Menyusun, memverifikasi, dan membandingkan dua skema pembobotan multikriteria pada urutan tetap **C1–C5** — yaitu **AHP kelompok** (subjektif berbasis penilaian 4 narasumber) dan **Shannon Entropy** (objektif berbasis dispersi informasi pada 87.421 sel raster valid) — serta menyiapkan fungsi parameterisasi bobot personal berbasis digit NIM untuk Tahap 14.

## 2. Bobot AHP kelompok (`analysis/weighting/ahp.py`)

Menggunakan hasil presisi penuh (`float64`) dari artefak AHP Tahap 4 (`data/processed/ahp/run-20261215T124421795878Z/hasil.json`, agregasi rata-rata geometrik per elemen terhadap 4 narasumber pengguna transportasi daring, dengan N2 mantan pengemudi ojek daring; lihat `docs/profil-narasumber-ahp.md`). Jawaban narasumber **tidak diubah**.

- **Konsistensi matriks gabungan:** $\lambda_{\max} = 5{,}409111$, $\text{CI} = 0{,}102278$, $\text{RI} = 1{,}12$, **$\text{CR} = 0{,}091319 < 0{,}10$** (memenuhi batas konsistensi).
- **Konsistensi individual (keterbatasan metodologis):** N1 (`CR = 0,250065`), N2 (`CR = 0,173174`), N3 (`CR = 0,680599`), N4 (`CR = 0,274030`) belum memenuhi batas `< 0,10`. Tidak diklaim seluruh narasumber konsisten; bobot gabungan dipakai sebagai **baseline operasional sementara** sampai dikonfirmasi oleh dosen.

## 3. Bobot Shannon Entropy (`analysis/weighting/entropy.py`)

Matriks keputusan $\mathbf{X} = [x_{ij}]$ dibentuk dari **87.421 sel raster valid × 5 skor kriteria** (`c1_score.tif .. c5_score.tif`, skala 1–5, tanpa NoData), bukan dari 95 titik survei karena objek pemetaan adalah seluruh grid wilayah Kecamatan Klojen.

$$p_{ij} = \frac{x_{ij}}{\sum_{i=1}^{n} x_{ij}}, \quad k = \frac{1}{\ln(n)}, \quad e_j = -k \sum_{i=1}^{n} p_{ij}\ln(p_{ij}), \quad d_j = 1 - e_j, \quad w_j = \frac{d_j}{\sum_{j=1}^{5} d_j}$$

Dengan $n = 87{,}421$ dan $k = 0{,}08788687$, konvensi $0 \cdot \ln(0) = 0$, tanpa injeksi epsilon buatan:

| Kriteria | Nilai Entropy ($e_j$) | Diversifikasi ($d_j = 1 - e_j$) | Bobot Entropy ($w_j$) | CV Skor Raster |
|---|---:|---:|---:|---:|
| **C1** Jarak pusat aktivitas | 0,99583199 | 0,00416801 | **0,149524** | 0,2940 |
| **C2** Kepadatan penduduk | 0,98981516 | 0,01018484 | **0,365373** | 0,4645 |
| **C3** Aksesibilitas jalan | 0,99678895 | 0,00321105 | **0,115194** | 0,2553 |
| **C4** Kesesuaian tutupan lahan | 0,99411063 | 0,00588937 | **0,211276** | 0,3187 |
| **C5** Jarak persimpangan jalan | 0,99557806 | 0,00442194 | **0,158633** | 0,2959 |
| **Jumlah** | — | **0,02787521** | **1,000000** | — |

**Catatan kritis mengenai C2 pada Shannon Entropy:** Bobot Entropy C2 tertinggi (`0,365373`) bukan berarti kepadatan penduduk paling menentukan secara operasional di lapangan, melainkan karena skor C2 terdistribusi paling lebar lintas 11 kelurahan (`CV = 0,4645`), sedangkan C3 (aksesibilitas jalan) di pusat Kota Malang yang padat cenderung seragam tinggi (`CV = 0,2553`) sehingga tingkat diversifikasi entropinya lebih kecil.

## 4. Perbandingan bobot AHP vs Shannon Entropy

| Kriteria | Bobot AHP | Bobot Entropy | Selisih (Ent − AHP) | Selisih (%) | Rank AHP | Rank Entropy |
|---|---:|---:|---:|---:|---:|---:|
| **C1** Jarak pusat aktivitas | 0,208003 | 0,149524 | −0,058479 | −28,11% | 2 | 4 |
| **C2** Kepadatan penduduk | 0,135775 | 0,365373 | **+0,229597** | +169,10% | 5 | 1 |
| **C3** Aksesibilitas jalan | 0,297269 | 0,115194 | −0,182075 | −61,25% | 1 | 5 |
| **C4** Kesesuaian tutupan lahan | 0,186417 | 0,211276 | +0,024859 | +13,34% | 3 | 2 |
| **C5** Jarak persimpangan jalan | 0,172536 | 0,158633 | −0,013903 | −8,06% | 4 | 3 |

- **Korelasi ranking:** Spearman $\rho = -0{,}9000$ ($p = 0{,}0374$), Kendall $\tau = -0{,}8000$.
- **Selisih absolut terbesar:** **C2** (`0,229597`), disusul **C3** (`0,182075`).
- **Penetapan baseline (`data/processed/weights/weights_baseline_config.json`):** **WP-AHP** ditetapkan sebagai baseline operasional sementara karena mencerminkan preferensi pakar/pengguna terhadap aksesibilitas jalan (C3) dan pusat aktivitas (C1), sedangkan **WP-Entropy** dijalankan sebagai skenario pembanding objektif terpisah (tidak dicampur rata-rata).

## 5. Persiapan parameter personal NIM (`analysis/weighting/personal.py`)

Disediakan fungsi `personal_parameters(nim)` yang menghitung seluruh ketentuan personalisasi pada PDF UAS hlm. 2–3 dari empat digit terakhir NIM (`d1, d2, d3, d4`) dan `K = 10*d3 + d4`: bobot WP ternormalisasi, buffer (`100 + 50*(d4 mod 5)` m), resolusi raster (`10*((d3 mod 3)+1)` m), jendela GLCM (`3×3/5×5/7×7`), kriteria sensitivitas `(d4 mod 5)+1` (`−30%..+30%`), matriks Moran (`Queen` jika `d4` genap; `KNN k=4+(d3 mod 3)` jika ganjil), dan 3 sel perhitungan manual (`baris (K mod 10)+1, kolom d4+1..d4+3`). Teruji penuh pada contoh PDF `230605110123`. NIM anggota tidak ditebak dari mayoritas KoboToolbox; eksperimen penuh dijalankan pada Tahap 14.

## 6. Pengujian dan keluaran

- **Pengujian:** 5/5 tes otomatis pada `analysis/weighting/test_weighting.py` lulus (termasuk verifikasi eigenvektor AHP, kriteria konstan Entropy, konvensi `0·ln(0)=0`, dan contoh NIM PDF).
- **Keluaran:** `data/processed/weights/{weights_summary.json, weights_baseline_config.json, weights_comparison.csv, weights_comparison.xlsx}` serta 3 grafik di `evidence/tahap7/`. Reproduksi: `.\RUN_TAHAP7.bat`.
