# Tahap 13 — Empat Peta Kartografi A3 Final

## 1. Ringkasan Keluaran
Seluruh empat peta wajib UAS dihasilkan melalui PyQGIS Print Layout (`docs/stage13-maps/build_a3_maps.py`, launcher `RUN_TAHAP13.bat`) pada ukuran kertas **A3 Portrait (`297 × 420 mm`)**, skala utama **`1 : 17.400`**, resolusi **`300 DPI`**, CRS **`EPSG:32749` (WGS 84 / UTM Zone 49S)**, dan dapat diedit ulang melalui proyek QGIS **`maps/klojen-peta-final.qgz`**:

| No | Judul Peta | PDF A3 | PNG 300 DPI | Fokus Isi & Status |
|---:|---|---|---|---|
| 1 | Peta Kesesuaian Lokasi Titik Jemput Transportasi Daring | `maps/final/01-peta-kesesuaian-A3.pdf` | `maps/final/01-peta-kesesuaian-A3.png` | Baseline WP-AHP (Merah/Kuning/Hijau) + 15 Kandidat Biru `KND_01–KND_15` + luas kelas aktual + status menunggu Tahap 12 |
| 2 | Peta Analisis Sensitivitas Weighted Product | `maps/final/02-peta-sensitivitas-A3.pdf` | `maps/final/02-peta-sensitivitas-A3.png` | Frekuensi perubahan kelas `0–10` (OAT ±20%), stabil `89,44%` vs sensitif `10,56%`, zona Tinggi stabil `349,54 ha` |
| 3 | Peta Autokorelasi Spasial Lokal (Local Moran's I / LISA) | `maps/final/03-peta-LISA-A3.pdf` | `maps/final/03-peta-LISA-A3.png` | LISA terkoreksi FDR Benjamini–Hochberg (`q < 0,05`), Queen contiguity, 999 perm, Global Moran's `I = 0,852645` |
| 4 | Peta Klasifikasi Tutupan Lahan (Kriteria C4) | `maps/final/04-peta-tutupan-lahan-A3.pdf` | `maps/final/04-peta-tutupan-lahan-A3.png` | Model SVM `tahap5-svm-v1`, Sentinel-2B L2A (11 Okt 2026, 10 m), GLCM 5×5, uji lapangan sementara Tier 1 `73,33%` (tidak mengklaim CV `90,72%` sebagai akurasi lapangan) |

## 2. Verifikasi Kartografi & Visual
- Seluruh 14 elemen kartografi wajib terpasang pada keempat peta: judul, peta utama berlatar konteks Sentinel-2B, grid koordinat UTM 49S (`1.000 m`), legenda tematik tersaring (tanpa `nan`), arah utara vektor, skala grafis (`0–400–800 m`) & skala numerik (`1 : 17.400`), peta inset lokasi Klojen dengan kotak penunjuk merah, batas kecamatan & 11 kelurahan berlabel halo, sumber & tahun data, CRS, metode & statistik aktual, identitas 4 anggota kelompok, keterangan pembuatan, dan **tanpa logo institusi palsu**.
- Seluruh 4 PNG hasil ekspor 300 DPI telah diperiksa secara visual: font Windows tajam (setelah perbaikan `QT_QPA_FONTDIR`), zero overlap, zero clipping pada legenda/badge/skala.
