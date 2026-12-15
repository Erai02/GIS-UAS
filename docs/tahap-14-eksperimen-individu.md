# Tahap 14 — Eksperimen Individu Berbasis NIM & Bukti Mahasiswa

## 1. Status Identitas NIM Anggota
Sesuai prinsip tidak menebak NIM dari mayoritas KoboToolbox:
| Anggota | Surveyor | NIM Resmi | Status Eksperimen Tahap 14 | Folder |
|---|---|---|---|---|
| **Erai Bagusalim** | A (`25` titik) | `****0088` (dikonfirmasi) | **BERHASIL (Eksperimen Penuh Selesai)** | `individual/erai/` |
| **Firman Fadilah Noor** | B (`25` titik) | Belum dikonfirmasi | **MENUNGGU NIM RESMI** (bukti survei, AHP 3×3, jurnal, refleksi siap) | `individual/firman/` |
| **Hafiz Fiqul Ahmad** | C (`25` titik) | Belum dikonfirmasi | **MENUNGGU NIM RESMI** (bukti survei, AHP 3×3, jurnal, refleksi siap) | `individual/hafiz/` |
| **Farah Aufa Huwaidah** | D (`26` titik) | Belum dikonfirmasi | **MENUNGGU NIM RESMI** (bukti survei, AHP 3×3, jurnal, refleksi siap) | `individual/farah/` |

Template konfigurasi tersedia di [docs/members_config.example.json](members_config.example.json) dan konfigurasi lokal di `individual/members_config.json`. Begitu NIM resmi anggota lain dikonfirmasi, jalankan:
```powershell
.\RUN_INDIVIDUAL.bat --member firman --nim <NIM_RESMI>
```

## 2. Parameter Personal & Hasil Eksperimen Nyata — Erai Bagusalim (`*0088`)
- **Digit NIM:** `d1 = 0, d2 = 0, d3 = 8, d4 = 8, K = 88`.
- **Bobot Mentah (`C1–C5`):** `(1, 1, 9, 9, 4)` (`Σ = 24`) -> **Normalisasi:** `C1 = 0,041667`, `C2 = 0,041667`, `C3 = 0,375000`, `C4 = 0,375000`, `C5 = 0,166667`.
- **Buffer Personal:** `100 + 50 × (8 mod 5) =` **`250 m`** (`98,66%` sel Klojen berada dalam 250 m dari POI relevan; `985` POI, `2.341` ruas jalan bermotor, `2.246` simpang dalam buffer).
- **Resolusi Raster Personal:** `10 × ((8 mod 3) + 1) =` **`30 × 30 m`** (`9.715` sel valid = `874,35 ha`, `190 × 107`).
- **GLCM Personal:** `8 mod 3 = 2` -> **`7 × 7`** pada B08 (16 tingkat keabuan, 4 arah). Feature stack 16 fitur dibangun ulang dan **SVM RBF dilatih ulang pada sampel independen ESA WorldCover** (`0` titik survei dipakai latih; 5-fold Spatial CV OA = `94,21%`, Kappa = `0,8338`; kesepakatan prediksi 10 m vs model kelompok GLCM 5×5 = `92,20%`).
- **Weighted Product Personal (`30 m`, `ΣV = 1,0`):**
  - Rendah: `767` sel (`69,03 ha` · `7,90%`)
  - Sedang: `1.625` sel (`146,25 ha` · `16,73%`)
  - Tinggi: `7.323` sel (`659,07 ha` · `75,38%`)
- **Sensitivitas Personal (`C4`, −30% s.d. +30%, langkah 10%, ambang tetap):**
  - `−30%`: `7,53%` berubah (`65,88 ha`) | `−20%`: `5,76%` | `−10%`: `3,60%` | `0%`: `0,00%` | `+10%`: `2,76%` | `+20%`: `4,29%` | `+30%`: `7,39%` (`64,62 ha`).
- **Global Moran's I Personal (`d4 = 8` genap -> Queen contiguity, `n = 9.715`, 999 perm):** **`I = 0,554945`** (`E[I] = -0,000103`, `Z = 107,62`, `p_perm = 0,0010`, autokorelasi positif signifikan).
- **Perbandingan Peta Personal (30 m) vs Kelompok (10 m WP-AHP):**
  - Penyelarasan: resampling *nearest-neighbor* dari `30 m` ke grid pembanding `10 m` bersama (`86.819` piksel).
  - **Sel berpindah kelas:** **`34.006` piksel (`39,17%`)** — didorong dominannya bobot personal `C3` (`37,5%`) dan `C4` (`37,5%`) serta turunnya bobot `C2` (`4,17%`), sehingga kelurahan berkepadatan penduduk rendah namun terbangun dan dekat jalan (seperti **Oro-Oro Dowo `57,79%`**, **Klojen `53,76%`**, **Gading Kasri `49,03%`**) banyak naik dari Sedang ke Tinggi.

## 3. Audit Indeks WP 3 Sel & Perhitungan Manual AHP 3×3
- **Perbaikan `extract_manual_three_cells()` (`analysis/criteria/grid.py`):** Tidak lagi menggeser indeks secara diam-diam. Pada grid 30 m Erai, sel literal PDF `(baris 9, kolom 9–11)` jatuh di pojok barat-laut bounding box di luar poligon Klojen (**`NoData`**). Sistem menampilkan audit literal lengkap + alternatif 3 sel valid di dalam Klojen (`baris aktual 13, kolom 21–23`: `S = 2,189684; 2,109744; 4,102097`; `V_3sel = 0,260629; 0,251114; 0,488256`; `V_raster` terpisah) yang secara eksplisit ditandai **memerlukan persetujuan dosen**.
- **AHP 3×3 Manual (`RI = 0,58`):** Menggunakan submatriks nyata 3 kriteria teratas `(C1, C3, C4)` dari matriks gabungan 4 narasumber Tahap 4 (tanpa merekayasa jawaban baru): bobot `C1 = 0,3065`, `C3 = 0,3326`, `C4 = 0,3608`, `λ_max = 3,130879`, `CI = 0,065440`, `CR = 0,112827` (dilaporkan transparan `> 0,10` sebagai bahan refleksi konsistensi narasumber).

## 4. Bukti Survei Individu & Pekerjaan Manual Mahasiswa
- Seluruh 4 folder `individual/{erai,firman,hafiz,farah}/` memuat CSV & GeoPackage survei individu asli (`25 / 25 / 25 / 26` titik), checklist kekurangan bukti (`0` konfirmasi foto manusia & `0` GPS track asli -> target `≥25` valid belum terpenuhi), template jurnal harian berbasis `git log` nyata, serta 4 pertanyaan refleksi asli PDF UAS.
- **Wajib dikerjakan sendiri oleh mahasiswa:** menyalin perhitungan tangan WP 3 sel & AHP 3×3 ke kertas bertanggal dan memfotonya, melengkapi konfirmasi foto & GPS track, serta menulis sendiri jurnal harian dan jawaban refleksi.
