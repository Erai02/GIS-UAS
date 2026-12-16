# Dokumentasi Eksperimen Individual — Hafiz Fiqul Ahmad

- **Digit NIM Terkonfirmasi (4 akhir):** `*0153` (`d1=0, d2=1, d3=5, d4=3, K=53`)
- **Bobot Personal:** mentah `{'C1': 1, 'C2': 2, 'C3': 6, 'C4': 4, 'C5': 4}` -> normalisasi `{'C1': 0.058824, 'C2': 0.117647, 'C3': 0.352941, 'C4': 0.235294, 'C5': 0.235294}`
- **Buffer Personal:** `250 m` (`98.66%` area Klojen berada dalam 250 m dari POI relevan)
- **Resolusi Raster Personal:** `30 × 30 m` (`9,715` sel = `874.35 ha`)
- **Jendela GLCM Personal:** `3×3` -> SVM dilatih ulang independen (`Spatial CV OA = 0.9304`, kesepakatan vs grup 5×5 = `92.43%`)
- **Kelas WP Personal:** Rendah `47.07 ha (5.38%)`, Sedang `343.71 ha (39.31%)`, Tinggi `483.57 ha (55.31%)`
- **Sensitivitas Personal (C4, −30%..+30%):** maks perubahan = `3.80%`
- **Global Moran's I Personal (KNN):** `I = 0.633023`, `Z = 112.81`, `p_perm = 0.0010`
- **Perbandingan vs Peta Kelompok 10 m:** **`26.97%`** sel berubah kelas (kelurahan paling berubah: **Samaan 36.13%**)
- **Panduan Manual:** `panduan_hitung_tangan_wp_3sel.md` (`alternatif_valid_dalam_klojen_memerlukan_persetujuan_dosen`), `panduan_hitung_tangan_ahp_3x3.md` (`CR = 0.112827`)
