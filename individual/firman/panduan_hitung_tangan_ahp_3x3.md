# Panduan Perhitungan Tangan AHP 3×3 (RI = 0,58) — Firman Fadilah Noor

> **Sumber Matriks:** Submatriks perbandingan berpasangan 3 kriteria teratas (`C1`, `C3`, `C4`) yang diambil langsung dari matriks gabungan geometrik 4 narasumber asli Tahap 4 (tanpa merekayasa jawaban narasumber).

## 1. Matriks Perbandingan Berpasangan `A` (3×3)
| Kriteria | C1 | C3 | C4 |
|---|---:|---:|---:|
| **C1** | 1.0000 | 1.3161 | 0.5886 |
| **C3** | 0.7598 | 1.0000 | 1.3161 |
| **C4** | 1.6990 | 0.7598 | 1.0000 |
| **Jumlah Kolom** | **3.4589** | **3.0759** | **2.9046** |

## 2. Normalisasi Matriks & Bobot Prioritas (`w`)
| Kriteria | C1 / ΣC1 | C3 / ΣC3 | C4 / ΣC4 | Bobot `w` (Rata-rata Baris) |
|---|---:|---:|---:|---:|
| **C1** | 0.2891 | 0.4279 | 0.2026 | **0.306535** |
| **C3** | 0.2197 | 0.3251 | 0.4531 | **0.332626** |
| **C4** | 0.4912 | 0.2470 | 0.3443 | **0.360839** |

## 3. Uji Konsistensi (`λ_max`, `CI`, `CR` dengan `RI = 0,58`)
- `A · w` = `[0.956673, 1.040433, 1.134397]`
- `(A · w) / w` = `[3.120924, 3.127938, 3.143776]`
- `λ_max = (3.120924 + 3.127938 + 3.143776) / 3 =` **`3.130879`**
- `CI = (λ_max − 3) / (3 − 1) =` **`0.065440`**
- `RI (n = 3) =` **`0,58`**
- `CR = CI / 0,58 =` **`0.112827`** -> **TIDAK KONSISTEN (CR >= 0,10)**
- Verifikasi Eigenvektor Eksak Python: `λ_max = 3.130852`, `CR = 0.112803`.
