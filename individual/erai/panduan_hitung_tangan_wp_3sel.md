# Panduan Perhitungan Tangan WP 3 Sel — Erai Bagusalim

> **Peringatan Akademik:** File ini adalah panduan & hasil pembanding program. Mahasiswa wajib menuliskan langkah perhitungan secara manual di kertas bertanggal dan memfotonya sendiri.

- **Digit NIM (`d1, d2, d3, d4, K`):** `0, 0, 8, 8, K=88`
- **Grid Personal:** `30 × 30 m` (`190 baris × 107 kolom`, `EPSG:32749`)
- **Posisi Sel Menurut Rumus PDF:** Baris `(K mod 10)+1 = 9`, Kolom `d4+1..d4+3 = 9, 10, 11`
- **Status Sel Literal pada Grid:** `MENGANDUNG NoData (di luar batas poligon Klojen pada pojok bounding box)`

## Audit Sel Literal yang Diminta PDF (Tidak Digeser Secara Diam-Diam)
| Sel | Baris (1-based) | Kolom (1-based) | X UTM | Y UTM | Valid? | Penyebab NoData |
|---|---:|---:|---:|---:|---|---|
| Literal 1 | 9 | 9 | 677885.0 | 9120755.0 | False | Sel berada di area NoData (di luar poligon batas Kecamatan Klojen pada pojok bounding box) |
| Literal 2 | 9 | 10 | 677915.0 | 9120755.0 | False | Sel berada di area NoData (di luar poligon batas Kecamatan Klojen pada pojok bounding box) |
| Literal 3 | 9 | 11 | 677945.0 | 9120755.0 | False | Sel berada di area NoData (di luar poligon batas Kecamatan Klojen pada pojok bounding box) |

> **Alternatif Terdokumentasi (Memerlukan Persetujuan Dosen):** Karena sel literal di atas jatuh di luar poligon irregular Kecamatan Klojen (`NoData`), perhitungan di bawah memakai 3 sel valid berurutan pada baris valid ke-`9` (indeks raster aktual 1-based baris `13`, kolom `21..23`).

## 1. Bobot Mentah & Normalisasi Personal
| Kriteria | Rumus | Bobot Mentah | Bobot Normalisasi (`w_j`) |
|---|---|---:|---:|
| C1 | `d1 + 1` | 1 | 0.041667 |
| C2 | `d2 + 1` | 1 | 0.041667 |
| C3 | `d3 + 1` | 9 | 0.375000 |
| C4 | `d4 + 1` | 9 | 0.375000 |
| C5 | `(K mod 5) + 1` | 4 | 0.166667 |
| **Total** | — | **24** | **1.000000** |

## 2. Skor Kriteria & Substitusi Vektor S dan V (3 Sel)
| Sel | Baris/Kolom Aktual (1-based) | Koordinat UTM (X, Y) | C1 | C2 | C3 | C4 | C5 | Nilai `S_i` | `V_i` (Normalisasi 3 Sel) | `V_i` (Normalisasi Seluruh Raster) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Sel 1 | R13, C21 | (678245.0, 9120635.0) | 4 | 3 | 3 | 1 | 5 | **2.189684** | **0.260629** | `6.315033e-05` |
| Sel 2 | R13, C22 | (678275.0, 9120635.0) | 4 | 3 | 3 | 1 | 4 | **2.109744** | **0.251114** | `6.084487e-05` |
| Sel 3 | R13, C23 | (678305.0, 9120635.0) | 4 | 3 | 4 | 4 | 5 | **4.102097** | **0.488256** | `1.183042e-04` |

### Substitusi Rumus `S_i = Π (x_ij ^ w_j)`
- **Sel 1:** `S_1 = (4^0.041667) × (3^0.041667) × (3^0.375000) × (1^0.375000) × (5^0.166667) = 2.189684`
- **Sel 2:** `S_2 = (4^0.041667) × (3^0.041667) × (3^0.375000) × (1^0.375000) × (4^0.166667) = 2.109744`
- **Sel 3:** `S_3 = (4^0.041667) × (3^0.041667) × (4^0.375000) × (4^0.375000) × (5^0.166667) = 4.102097`
- **Penyebut Normalisasi 3 Sel Manual:** `Σ S_3sel = 8.401524` (sehingga `V_1 + V_2 + V_3 = 1,000000`)
- **Penyebut Normalisasi Seluruh Raster Personal:** `Σ S_raster = 34674.141696`

## 3. Ekspresi QGIS Raster Calculator (Pembanding)
```text
("C1_skor_personal@1" ^ 0.041667) * ("C2_skor_personal@1" ^ 0.041667) * ("C3_skor_personal@1" ^ 0.375000) * ("C4_skor_personal@1" ^ 0.375000) * ("C5_skor_personal@1" ^ 0.166667)
```
