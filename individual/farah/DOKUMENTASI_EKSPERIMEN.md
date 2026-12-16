# Dokumentasi Eksperimen Individual — Farah Aufa Huwaidah

- **Digit NIM Terkonfirmasi (4 akhir):** `*0197` (`d1=0, d2=1, d3=9, d4=7, K=97`)
- **Bobot Personal:** mentah `{'C1': 1, 'C2': 2, 'C3': 10, 'C4': 8, 'C5': 3}` -> normalisasi `{'C1': 0.041667, 'C2': 0.083333, 'C3': 0.416667, 'C4': 0.333333, 'C5': 0.125}`
- **Buffer Personal:** `200 m` (`96.28%` area Klojen berada dalam 200 m dari POI relevan)
- **Resolusi Raster Personal:** `10 × 10 m` (`87,421` sel = `874.21 ha`)
- **Jendela GLCM Personal:** `5×5` -> SVM dilatih ulang independen (`Spatial CV OA = reused`, kesepakatan vs grup 5×5 = `100.0%`)
- **Kelas WP Personal:** Rendah `76.51 ha (8.75%)`, Sedang `243.82 ha (27.89%)`, Tinggi `553.88 ha (63.36%)`
- **Sensitivitas Personal (C3, −30%..+30%):** maks perubahan = `8.34%`
- **Global Moran's I Personal (KNN):** `I = 0.831553`, `Z = 348.15`, `p_perm = 0.0010`
- **Perbandingan vs Peta Kelompok 10 m:** **`25.16%`** sel berubah kelas (kelurahan paling berubah: **Oro-Oro Dowo 35.41%**)
- **Panduan Manual:** `panduan_hitung_tangan_wp_3sel.md` (`alternatif_valid_dalam_klojen_memerlukan_persetujuan_dosen`), `panduan_hitung_tangan_ahp_3x3.md` (`CR = 0.112827`)
