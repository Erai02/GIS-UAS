# Panduan Perhitungan Tangan WP 3 Sel — Farah Aufa Huwaidah

> **Peringatan Akademik:** File ini adalah panduan & hasil pembanding program. Mahasiswa wajib menuliskan langkah perhitungan secara manual di kertas bertanggal dan memfotonya sendiri.

- **Digit NIM (`d1, d2, d3, d4, K`):** `0, 1, 9, 7, K=97`
- **Grid Personal:** `10 × 10 m` (`569 baris × 321 kolom`, `EPSG:32749`)
- **Posisi Sel Menurut Rumus PDF:** Baris `(K mod 10)+1 = 8`, Kolom `d4+1..d4+3 = 8, 9, 10`
- **Status Sel Literal pada Grid:** `MENGANDUNG NoData (di luar batas poligon Klojen pada pojok bounding box)`

## Audit Sel Literal yang Diminta PDF (Tidak Digeser Secara Diam-Diam)
| Sel | Baris (1-based) | Kolom (1-based) | X UTM | Y UTM | Valid? | Penyebab NoData |
|---|---:|---:|---:|---:|---|---|
| Literal 1 | 8 | 8 | 677705.0 | 9120935.0 | False | Sel berada di area NoData (di luar poligon batas Kecamatan Klojen pada pojok bounding box) |
| Literal 2 | 8 | 9 | 677715.0 | 9120935.0 | False | Sel berada di area NoData (di luar poligon batas Kecamatan Klojen pada pojok bounding box) |
| Literal 3 | 8 | 10 | 677725.0 | 9120935.0 | False | Sel berada di area NoData (di luar poligon batas Kecamatan Klojen pada pojok bounding box) |

> **Alternatif Terdokumentasi (Memerlukan Persetujuan Dosen):** Karena sel literal di atas jatuh di luar poligon irregular Kecamatan Klojen (`NoData`), perhitungan di bawah memakai 3 sel valid berurutan pada baris valid ke-`8` (indeks raster aktual 1-based baris `19`, kolom `59..61`).

## 1. Bobot Mentah & Normalisasi Personal
| Kriteria | Rumus | Bobot Mentah | Bobot Normalisasi (`w_j`) |
|---|---|---:|---:|
| C1 | `d1 + 1` | 1 | 0.041667 |
| C2 | `d2 + 1` | 2 | 0.083333 |
| C3 | `d3 + 1` | 10 | 0.416667 |
| C4 | `d4 + 1` | 8 | 0.333333 |
| C5 | `(K mod 5) + 1` | 3 | 0.125000 |
| **Total** | — | **24** | **1.000000** |

## 2. Skor Kriteria & Substitusi Vektor S dan V (3 Sel)
| Sel | Baris/Kolom Aktual (1-based) | Koordinat UTM (X, Y) | C1 | C2 | C3 | C4 | C5 | Nilai `S_i` | `V_i` (Normalisasi 3 Sel) | `V_i` (Normalisasi Seluruh Raster) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Sel 1 | R19, C59 | (678215.0, 9120825.0) | 2 | 3 | 2 | 1 | 1 | **1.505678** | **0.333333** | `5.013217e-06` |
| Sel 2 | R19, C60 | (678225.0, 9120825.0) | 2 | 3 | 2 | 1 | 1 | **1.505678** | **0.333333** | `5.013217e-06` |
| Sel 3 | R19, C61 | (678235.0, 9120825.0) | 2 | 3 | 2 | 1 | 1 | **1.505678** | **0.333333** | `5.013217e-06` |

### Substitusi Rumus `S_i = Π (x_ij ^ w_j)`
- **Sel 1:** `S_1 = (2^0.041667) × (3^0.083333) × (2^0.416667) × (1^0.333333) × (1^0.125000) = 1.505678`
- **Sel 2:** `S_2 = (2^0.041667) × (3^0.083333) × (2^0.416667) × (1^0.333333) × (1^0.125000) = 1.505678`
- **Sel 3:** `S_3 = (2^0.041667) × (3^0.083333) × (2^0.416667) × (1^0.333333) × (1^0.125000) = 1.505678`
- **Penyebut Normalisasi 3 Sel Manual:** `Σ S_3sel = 4.517035` (sehingga `V_1 + V_2 + V_3 = 1,000000`)
- **Penyebut Normalisasi Seluruh Raster Personal:** `Σ S_raster = 300341.748284`

## 3. Ekspresi QGIS Raster Calculator (Pembanding)
```text
("C1_skor_personal@1" ^ 0.041667) * ("C2_skor_personal@1" ^ 0.083333) * ("C3_skor_personal@1" ^ 0.416667) * ("C4_skor_personal@1" ^ 0.333333) * ("C5_skor_personal@1" ^ 0.125000)
```
