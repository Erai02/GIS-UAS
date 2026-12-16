# Panduan Perhitungan Tangan WP 3 Sel — Firman Fadilah Noor

> **Peringatan Akademik:** File ini adalah panduan & hasil pembanding program. Mahasiswa wajib menuliskan langkah perhitungan secara manual di kertas bertanggal dan memfotonya sendiri.

- **Digit NIM (`d1, d2, d3, d4, K`):** `0, 0, 8, 3, K=83`
- **Grid Personal:** `30 × 30 m` (`190 baris × 107 kolom`, `EPSG:32749`)
- **Posisi Sel Menurut Rumus PDF:** Baris `(K mod 10)+1 = 4`, Kolom `d4+1..d4+3 = 4, 5, 6`
- **Status Sel Literal pada Grid:** `MENGANDUNG NoData (di luar batas poligon Klojen pada pojok bounding box)`

## Audit Sel Literal yang Diminta PDF (Tidak Digeser Secara Diam-Diam)
| Sel | Baris (1-based) | Kolom (1-based) | X UTM | Y UTM | Valid? | Penyebab NoData |
|---|---:|---:|---:|---:|---|---|
| Literal 1 | 4 | 4 | 677735.0 | 9120905.0 | False | Sel berada di area NoData (di luar poligon batas Kecamatan Klojen pada pojok bounding box) |
| Literal 2 | 4 | 5 | 677765.0 | 9120905.0 | False | Sel berada di area NoData (di luar poligon batas Kecamatan Klojen pada pojok bounding box) |
| Literal 3 | 4 | 6 | 677795.0 | 9120905.0 | False | Sel berada di area NoData (di luar poligon batas Kecamatan Klojen pada pojok bounding box) |

> **Alternatif Terdokumentasi (Memerlukan Persetujuan Dosen):** Karena sel literal di atas jatuh di luar poligon irregular Kecamatan Klojen (`NoData`), perhitungan di bawah memakai 3 sel valid berurutan pada baris valid ke-`4` (indeks raster aktual 1-based baris `8`, kolom `20..22`).

## 1. Bobot Mentah & Normalisasi Personal
| Kriteria | Rumus | Bobot Mentah | Bobot Normalisasi (`w_j`) |
|---|---|---:|---:|
| C1 | `d1 + 1` | 1 | 0.052632 |
| C2 | `d2 + 1` | 1 | 0.052632 |
| C3 | `d3 + 1` | 9 | 0.473684 |
| C4 | `d4 + 1` | 4 | 0.210526 |
| C5 | `(K mod 5) + 1` | 4 | 0.210526 |
| **Total** | — | **19** | **1.000000** |

## 2. Skor Kriteria & Substitusi Vektor S dan V (3 Sel)
| Sel | Baris/Kolom Aktual (1-based) | Koordinat UTM (X, Y) | C1 | C2 | C3 | C4 | C5 | Nilai `S_i` | `V_i` (Normalisasi 3 Sel) | `V_i` (Normalisasi Seluruh Raster) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Sel 1 | R8, C20 | (678215.0, 9120785.0) | 3 | 3 | 3 | 1 | 1 | **1.888983** | **0.353950** | `5.414441e-05` |
| Sel 2 | R8, C21 | (678245.0, 9120785.0) | 3 | 3 | 3 | 1 | 1 | **1.888983** | **0.353950** | `5.414441e-05` |
| Sel 3 | R8, C22 | (678275.0, 9120785.0) | 3 | 3 | 2 | 1 | 1 | **1.558893** | **0.292099** | `4.468296e-05` |

### Substitusi Rumus `S_i = Π (x_ij ^ w_j)`
- **Sel 1:** `S_1 = (3^0.052632) × (3^0.052632) × (3^0.473684) × (1^0.210526) × (1^0.210526) = 1.888983`
- **Sel 2:** `S_2 = (3^0.052632) × (3^0.052632) × (3^0.473684) × (1^0.210526) × (1^0.210526) = 1.888983`
- **Sel 3:** `S_3 = (3^0.052632) × (3^0.052632) × (2^0.473684) × (1^0.210526) × (1^0.210526) = 1.558893`
- **Penyebut Normalisasi 3 Sel Manual:** `Σ S_3sel = 5.336860` (sehingga `V_1 + V_2 + V_3 = 1,000000`)
- **Penyebut Normalisasi Seluruh Raster Personal:** `Σ S_raster = 34887.872528`

## 3. Ekspresi QGIS Raster Calculator (Pembanding)
```text
("C1_skor_personal@1" ^ 0.052632) * ("C2_skor_personal@1" ^ 0.052632) * ("C3_skor_personal@1" ^ 0.473684) * ("C4_skor_personal@1" ^ 0.210526) * ("C5_skor_personal@1" ^ 0.210526)
```
