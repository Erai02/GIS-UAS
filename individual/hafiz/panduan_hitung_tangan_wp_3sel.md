# Panduan Perhitungan Tangan WP 3 Sel — Hafiz Fiqul Ahmad

> **Peringatan Akademik:** File ini adalah panduan & hasil pembanding program. Mahasiswa wajib menuliskan langkah perhitungan secara manual di kertas bertanggal dan memfotonya sendiri.

- **Digit NIM (`d1, d2, d3, d4, K`):** `0, 1, 5, 3, K=53`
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
| C1 | `d1 + 1` | 1 | 0.058824 |
| C2 | `d2 + 1` | 2 | 0.117647 |
| C3 | `d3 + 1` | 6 | 0.352941 |
| C4 | `d4 + 1` | 4 | 0.235294 |
| C5 | `(K mod 5) + 1` | 4 | 0.235294 |
| **Total** | — | **17** | **1.000000** |

## 2. Skor Kriteria & Substitusi Vektor S dan V (3 Sel)
| Sel | Baris/Kolom Aktual (1-based) | Koordinat UTM (X, Y) | C1 | C2 | C3 | C4 | C5 | Nilai `S_i` | `V_i` (Normalisasi 3 Sel) | `V_i` (Normalisasi Seluruh Raster) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Sel 1 | R8, C20 | (678215.0, 9120785.0) | 3 | 3 | 3 | 1 | 1 | **1.788931** | **0.348838** | `5.278849e-05` |
| Sel 2 | R8, C21 | (678245.0, 9120785.0) | 3 | 3 | 3 | 1 | 1 | **1.788931** | **0.348838** | `5.278849e-05` |
| Sel 3 | R8, C22 | (678275.0, 9120785.0) | 3 | 3 | 2 | 1 | 1 | **1.550400** | **0.302325** | `4.574982e-05` |

### Substitusi Rumus `S_i = Π (x_ij ^ w_j)`
- **Sel 1:** `S_1 = (3^0.058824) × (3^0.117647) × (3^0.352941) × (1^0.235294) × (1^0.235294) = 1.788931`
- **Sel 2:** `S_2 = (3^0.058824) × (3^0.117647) × (3^0.352941) × (1^0.235294) × (1^0.235294) = 1.788931`
- **Sel 3:** `S_3 = (3^0.058824) × (3^0.117647) × (2^0.352941) × (1^0.235294) × (1^0.235294) = 1.550400`
- **Penyebut Normalisasi 3 Sel Manual:** `Σ S_3sel = 5.128262` (sehingga `V_1 + V_2 + V_3 = 1,000000`)
- **Penyebut Normalisasi Seluruh Raster Personal:** `Σ S_raster = 33888.655775`

## 3. Ekspresi QGIS Raster Calculator (Pembanding)
```text
("C1_skor_personal@1" ^ 0.058824) * ("C2_skor_personal@1" ^ 0.117647) * ("C3_skor_personal@1" ^ 0.352941) * ("C4_skor_personal@1" ^ 0.235294) * ("C5_skor_personal@1" ^ 0.235294)
```
