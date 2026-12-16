# Dokumentasi Eksperimen Individual — Firman Fadilah Noor

- **Digit NIM Terkonfirmasi (4 akhir):** `*0083` (`d1=0, d2=0, d3=8, d4=3, K=83`)
- **Bobot Personal:** mentah `{'C1': 1, 'C2': 1, 'C3': 9, 'C4': 4, 'C5': 4}` -> normalisasi `{'C1': 0.052632, 'C2': 0.052632, 'C3': 0.473684, 'C4': 0.210526, 'C5': 0.210526}`
- **Buffer Personal:** `250 m` (`98.66%` area Klojen berada dalam 250 m dari POI relevan)
- **Resolusi Raster Personal:** `30 × 30 m` (`9,715` sel = `874.35 ha`)
- **Jendela GLCM Personal:** `3×3` -> SVM dilatih ulang independen (`Spatial CV OA = 0.9304`, kesepakatan vs grup 5×5 = `92.43%`)
- **Kelas WP Personal:** Rendah `39.96 ha (4.57%)`, Sedang `331.47 ha (37.91%)`, Tinggi `502.92 ha (57.52%)`
- **Sensitivitas Personal (C4, −30%..+30%):** maks perubahan = `4.14%`
- **Global Moran's I Personal (KNN):** `I = 0.623170`, `Z = 111.06`, `p_perm = 0.0010`
- **Perbandingan vs Peta Kelompok 10 m:** **`30.75%`** sel berubah kelas (kelurahan paling berubah: **Oro-Oro Dowo 42.77%**)
- **Panduan Manual:** `panduan_hitung_tangan_wp_3sel.md` (`alternatif_valid_dalam_klojen_memerlukan_persetujuan_dosen`), `panduan_hitung_tangan_ahp_3x3.md` (`CR = 0.112827`)
