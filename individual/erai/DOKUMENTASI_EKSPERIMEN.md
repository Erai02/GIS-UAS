# Dokumentasi Eksperimen Individual — Erai Bagusalim

- **Digit NIM Terkonfirmasi (4 akhir):** `*0088` (`d1=0, d2=0, d3=8, d4=8, K=88`)
- **Bobot Personal:** mentah `{'C1': 1, 'C2': 1, 'C3': 9, 'C4': 9, 'C5': 4}` -> normalisasi `{'C1': 0.041667, 'C2': 0.041667, 'C3': 0.375, 'C4': 0.375, 'C5': 0.166667}`
- **Buffer Personal:** `250 m` (`98.66%` area Klojen berada dalam 250 m dari POI relevan)
- **Resolusi Raster Personal:** `30 × 30 m` (`9,715` sel = `874.35 ha`)
- **Jendela GLCM Personal:** `7×7` -> SVM dilatih ulang independen (`Spatial CV OA = 0.9421`, kesepakatan vs grup 5×5 = `92.2%`)
- **Kelas WP Personal:** Rendah `69.03 ha (7.9%)`, Sedang `146.25 ha (16.73%)`, Tinggi `659.07 ha (75.38%)`
- **Sensitivitas Personal (C4, −30%..+30%):** maks perubahan = `7.53%`
- **Global Moran's I Personal (Queen contiguity):** `I = 0.554945`, `Z = 107.62`, `p_perm = 0.0010`
- **Perbandingan vs Peta Kelompok 10 m:** **`39.17%`** sel berubah kelas (kelurahan paling berubah: **Oro-Oro Dowo 57.79%**)
- **Panduan Manual:** `panduan_hitung_tangan_wp_3sel.md` (`alternatif_valid_dalam_klojen_memerlukan_persetujuan_dosen`), `panduan_hitung_tangan_ahp_3x3.md` (`CR = 0.112827`)
