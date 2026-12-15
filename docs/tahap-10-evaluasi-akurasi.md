# Tahap 10 — Evaluasi Akurasi Klasifikasi Citra (RF vs SVM + McNemar) & Weighted Product

- **Status evaluasi keseluruhan:** **SEMENTARA** (konfirmasi foto lapangan manusia masih `0/101` sesuai keputusan ketua kelompok untuk mendahulukan pipeline inti menjelang deadline).
- **Prinsip metodologis:** Dua evaluasi dipisahkan secara ketat (Evaluasi A: Klasifikasi tutupan lahan C4; Evaluasi B: Kesesuaian lokasi Weighted Product). Model, bobot, dan ambang kelas **tidak diubah atau di-tuning** berdasarkan data uji lapangan.

## 1. Perbaikan Toolkit Evaluasi (`analysis/remote_sensing/evaluation.py`)
Menindaklanjuti hasil code review Tahap 5:
1. `compute_accuracy_metrics` kini mencatat seluruh observasi dengan kode di luar `labels` (`n_dropped_invalid` dan `dropped_records`), bukan melewatinya secara diam-diam.
2. `compute_mcnemar_test` menerima parameter `labels` agar menyaring observasi tidak valid secara identik sehingga jumlah pasangan valid Confusion Matrix dan McNemar **selalu identik**.
3. Dataset kosong (`n = 0`) mengembalikan `None` (`tidak_dapat_diestimasi_dataset_kosong`), tidak lagi mengembalikan `0.0` atau `1.0`.
4. Ditambahkan dukungan *Quadratic Weighted Kappa* (`ordinal=True`) untuk evaluasi kelas kesesuaian WP yang bersifat ordinal, di samping *Cohen's Kappa* standar yang diwajibkan UAS.

## 2. Evaluasi A — Klasifikasi Tutupan Lahan (Random Forest vs SVM)
### Sumber Data, Independensi & Audit Duplikasi Piksel
- Dataset: `data/processed/landcover/test_predictions_extracted.csv` (ekstraksi terkunci Tahap 5).
- Seluruh checksum (`landcover-random-forest.tif`, `landcover-svm.tif`, `test_predictions_extracted.csv`, `training_samples.csv`) terverifikasi cocok 100%.
- Jarak minimum titik pelatihan ESA WorldCover 2021 terhadap seluruh 101 titik survei: **`66,49 meter`** (`0` titik survei dipakai untuk pelatihan atau tuning).
- Audit piksel 10 m: **`19` dari `19` titik uji Tier 2 berada pada piksel 10 m yang unik (`0` duplikasi piksel)**.
- **Keterbatasan kelas 3 (`Lahan terbuka`):** terdapat **`0` sampel aktual** pada Tier 1 maupun Tier 2 -> Confusion Matrix `3 × 3` dipertahankan penuh dengan Producer's Accuracy kelas 3 berstatus **`tidak_dapat_diestimasi_sampel_aktual_nol`**.

### Pemisahan Metrik Pengembangan (CV) vs Pengujian Lapangan Sementara
| Jenis Evaluasi | Sampel | RF OA | RF Kappa | SVM OA | SVM Kappa | Keterangan |
|---|---:|---:|---:|---:|---:|---|
| Spatial Block CV 5-fold (Tahap 5, Weak Label WorldCover) | 2.113 | 87,84% | 0,7749 | 90,72% | 0,8275 | Evaluasi pengembangan (**BUKAN** akurasi lapangan) |
| **Uji Lapangan Tier 1 (Ketat: GPS ≤ 10 m)** | **15** | **40,00%** | **0,0690** | **73,33%** | **0,2500** | Sementara (14 Terbangun, 1 Vegetasi, 0 Lahan Terbuka) |
| **Uji Lapangan Tier 2 (Inklusif: GPS ≤ 20 m homogen)** | **19** | **47,37%** | **0,1593** | **73,68%** | **0,2963** | Sementara (16 Terbangun, 3 Vegetasi, 0 Lahan Terbuka) |

### Confusion Matrix 3×3 (Baris = Aktual Survei, Kolom = Prediksi)
- **Tier 1 (`n = 15`) — Random Forest:** `[[5, 9, 0], [0, 1, 0], [0, 0, 0]]`
  - Kelas 1 (Terbangun): `PA = 35,71%`, `UA = 100,00%`, `F1 = 0,5263`
  - Kelas 2 (Vegetasi): `PA = 100,00%`, `UA = 10,00%`, `F1 = 0,1818`
  - Kelas 3 (Lahan terbuka): `PA = tidak dapat diestimasi`, `UA = tidak dapat diestimasi`
- **Tier 1 (`n = 15`) — SVM:** `[[10, 4, 0], [0, 1, 0], [0, 0, 0]]`
  - Kelas 1 (Terbangun): `PA = 71,43%`, `UA = 100,00%`, `F1 = 0,8333`
  - Kelas 2 (Vegetasi): `PA = 100,00%`, `UA = 20,00%`, `F1 = 0,3333`
  - Kelas 3 (Lahan terbuka): `PA = tidak dapat diestimasi`, `UA = tidak dapat diestimasi`
- **Tier 2 (`n = 19`) — Random Forest:** `[[6, 10, 0], [0, 3, 0], [0, 0, 0]]` (`K1 PA=37,50%, UA=100%`; `K2 PA=100%, UA=23,08%`; `K3 tidak dapat diestimasi`)
- **Tier 2 (`n = 19`) — SVM:** `[[12, 4, 0], [1, 2, 0], [0, 0, 0]]` (`K1 PA=75,00%, UA=92,31%`; `K2 PA=66,67%, UA=33,33%`; `K3 tidak dapat diestimasi`)

### Uji McNemar Berpasangan (RF vs SVM, Exact Binomial Dua Sisi, $\alpha = 0,05$)
| Subset | `n` | `n11` (Keduanya Benar) | `n10` (Hanya RF Benar) | `n01` (Hanya SVM Benar) | `n00` (Keduanya Salah) | Discordant | Exact `p-value` | $\chi^2_{\text{corr}}$ (`p` asimptotik) | Keputusan |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Tier 1 (GPS ≤ 10 m) | 15 | 5 | 1 | 6 | 3 | 7 | **0,125000** | 2,2857 (0,1306) | Gagal tolak $H_0$ |
| Tier 2 (GPS ≤ 20 m) | 19 | 7 | 2 | 7 | 3 | 9 | **0,179688** | 1,7778 (0,1824) | Gagal tolak $H_0$ |

- **Interpretasi statistik:** Meskipun SVM secara deskriptif memprediksi benar lebih banyak titik lapangan dibandingkan RF (6 vs 1 pada discordant Tier 1; 7 vs 2 pada Tier 2), belum terdapat bukti statistik yang cukup pada $\alpha = 0,05$ untuk menyimpulkan perbedaan probabilitas prediksi benar karena ukuran sampel discordant kecil (`7` dan `9`). Hasil tidak signifikan **bukan** bukti bahwa kedua model setara.
- **Keputusan baseline C4:** Model `tahap5-svm-v1` **dipertahankan sementara** sebagai baseline C4 karena konsisten unggul baik pada spatial CV pengembangan maupun OA/Kappa lapangan sementara, tanpa mengubah raster Tahap 6–8.

## 3. Evaluasi B — Kesesuaian Lokasi Weighted Product (WP-AHP vs WP-Entropy)
- Dataset: `data/processed/wp/prep_tahap10_wp_eval_95.csv` (`n = 95` kandidat evaluasi WP inklusif Tahap 4.1; distribusi aktual survei: `7 Rendah`, `48 Sedang`, `40 Tinggi`).

| Metode | `n` | Overall Accuracy | Cohen's Kappa (Unweighted) | Quadratic Weighted Kappa | Prediksi Rendah / Sedang / Tinggi | Dalam ±1 Kelas |
|---|---:|---:|---:|---:|---|---:|
| **WP-AHP** | 95 | **51,58%** (49/95) | **0,0700** | **0,0746** | 2 / 74 / 19 | 93/95 (97,89%) |
| **WP-Entropy** | 95 | **40,00%** (38/95) | **0,0568** | **0,1846** | 28 / 51 / 16 | 87/95 (91,58%) |

- **Confusion Matrix WP-AHP (`3×3`):** `[[0, 6, 1], [1, 39, 8], [1, 29, 10]]` (`Rendah PA/UA=0%/0%`; `Sedang PA=81,25%, UA=52,70%`; `Tinggi PA=25,00%, UA=52,63%`).
- **Confusion Matrix WP-Entropy (`3×3`):** `[[3, 4, 0], [17, 25, 6], [8, 22, 10]]` (`Rendah PA=42,86%, UA=10,71%`; `Sedang PA=52,08%, UA=49,02%`; `Tinggi PA=25,00%, UA=62,50%`).
- **Uji McNemar (WP-AHP vs WP-Entropy, `n = 95`):** `n11 = 30`, `n10 (hanya AHP benar) = 19`, `n01 (hanya Entropy benar) = 8`, `n00 = 38`, discordant `= 27`, exact binomial `p = 0,052239` ($\chi^2_{\text{corr}} = 3,7037$, `p = 0,054292`) -> gagal tolak $H_0$ secara tipis pada $\alpha = 0,05$.

## 4. Analisis Kesalahan Prediksi (`data/processed/evaluation/wp_error_analysis.csv`)
Dari `46` kasus ketidakcocokan WP-AHP terhadap penilaian survei lapangan (`31` *under-prediction*, `15` *over-prediction*; `93/95` masih berada dalam rentang ±1 kelas):
- **Faktor yang didukung data:**
  - `34/46` kasus error berada pada kelurahan dengan skor kepadatan agregat `C2 ≤ 2` (terutama Kelurahan Klojen `OA 29,41%` dari `34` titik survei yang terkonsentrasi di kawasan pusat komersial/perkantoran berpenduduk residensial rendah).
  - `32/46` kasus error memiliki ketidakpastian horizontal GPS `> 20 m` (melintasi `> 2` piksel grid `10 m`).
  - `22/46` kasus error jatuh pada piksel yang terklasifikasi vegetasi (`C4 = 1`, misalnya tepi jalan berpohon rindang/taman kota) yang kuat menekan hasil kali geometrik Weighted Product.
- **Catatan interpretatif (terpisah dari bukti data):** Penilaian subjektif surveyor lapangan cenderung mempertimbangkan keramaian komersial mikro, ruang teduh/parkir setempat, dan kebiasaan titik tunggu ojek daring, sedangkan model spasial berbasis C1–C5 menggunakan kepadatan penduduk residensial kelurahan (C2) dan tutupan piksel 10 m (C4).

Visualisasi lengkap tersimpan pada `evidence/tahap10/01-cm-landcover-rf-vs-svm.png`, `02-cm-wp-ahp-vs-entropy.png`, dan `03-wp-error-profile.png`.
