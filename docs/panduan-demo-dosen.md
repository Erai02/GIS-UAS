# Panduan Demonstrasi Verifikasi Langsung Dosen (Maksimal 10 Menit)

Dokumen ini disusun untuk memenuhi ketentuan UAS terkait demonstrasi langsung perubahan parameter dan eksekusi ulang *script* dalam waktu terbatas, dilengkapi lembar latihan cepat perhitungan manual **S, V, dan CR**.

---

## 1. Alur Demonstrasi 10 Menit (Terukur & Aman)

| Menit | Agenda Demonstrasi | Perintah / Aksi | Output yang Ditunjukkan |
|---|---|---|---|
| **0:00–2:00** | Buka WebGIS & verifikasi PostGIS | Jalankan `RUN_PROJECT.bat` -> pilih **`2`** (atau `RUN_WEBGIS.bat`), buka `http://127.0.0.1:3000/` | Beranda (KPI langsung PostGIS), Peta Interaktif (Esri street tiles, zoom Klojen), ganti WP-AHP vs WP-Entropy, filter Kelurahan + Sensitivitas, Kueri Radius (`ST_DWithin` dalam meter). |
| **2:00–4:30** | Demo perubahan parameter langsung (Bobot, Buffer, Resolusi, Matriks Spasial) | Jalankan `RUN_DEMO_DOSEN.bat --weight-criterion C1 --weight-delta 20 --buffer-m 150 --resolution-m 20 --spatial-weights queen` | Eksekusi nyata **±1,2 detik** ke folder terisolasi `data/processed/demo_dosen/<run_id>/` (TIDAK menimpa data final!). Tunjukkan JSON hasil & `perbandingan_demo_vs_baseline.png`. |
| **4:30–6:30** | Demo ganti matriks bobot spasial ke KNN / ubah resolusi 30 m | `RUN_DEMO_DOSEN.bat --weight-criterion C2 --weight-delta -30 --buffer-m 250 --resolution-m 30 --spatial-weights knn --knn-k 6` | Bandingkan perubahan kelas (%) dan nilai Global Moran's I antara Queen dan KNN. |
| **6:30–8:30** | Tunjukkan 4 Peta A3, QGIS Final & Eksperimen Individu | Buka `maps/final/01-peta-kesesuaian-A3.pdf` s.d. `04-peta-tutupan-lahan-A3.pdf` & `individual/erai/laporan-individu-erai.pdf` | 4 peta A3 ber-inset Kota Malang (BIG 2026), transparansi kasus 3 sel NoData Erai, dekomposisi bobot murni (`27,35%`) vs penuh (`39,17%`). |
| **8:30–10:00** | Uji otomatis & tanya jawab | `RUN_PROJECT.bat` -> pilih **`3`** | Seluruh tes Python + WebGIS API + DB smoke lulus 100%, sekaligus penjelasan jujur keterbatasan (foto 0/101, validasi T12 menunggu, κ WP rendah). |

### Parameter yang Dapat Diminta Dosen Secara Spontan
- `--weight-criterion` : `C1` | `C2` | `C3` | `C4` | `C5`
- `--weight-delta` : angka persen bebas (contoh: `-30`, `-20`, `+10`, `+20`, `+30`)
- `--buffer-m` : jarak buffer meter (contoh: `100`, `150`, `200`, `250`, `300`)
- `--resolution-m` : `10` | `20` | `30`
- `--spatial-weights` : `queen` | `rook` | `knn` (dengan `--knn-k 4..8`)

---

## 2. Lembar Latihan Cepat Penjelasan Rumus S, V, dan CR (Mandiri Mahasiswa)

### A. Weighted Product (Vektor S dan V)
1. **Normalisasi Bobot:** $w_j = \frac{w_j^{\text{mentah}}}{\sum_{k=1}^{5} w_k^{\text{mentah}}}$ sehingga $\sum_{j=1}^{5} w_j = 1$.
2. **Vektor S (Skor Agregat Sel ke-$i$):** Karena seluruh skor kriteria $x_{ij} \in \{1, 2, 3, 4, 5\}$ telah searah positif (*benefit*), seluruh pangkat bernilai positif:
   $$S_i = \prod_{j=1}^{5} (x_{ij})^{w_j} = x_{i1}^{w_1} \cdot x_{i2}^{w_2} \cdot x_{i3}^{w_3} \cdot x_{i4}^{w_4} \cdot x_{i5}^{w_5}$$
   *Tips cek cepat saat ditanya dosen:* Jika sebuah sel memiliki skor sempurna $(5,5,5,5,5)$, maka $S_i = 5^{\sum w_j} = 5^1 = 5$. Jika semua skor $1$, maka $S_i = 1$.
3. **Vektor V (Preferensi Relatif):**
   - **Untuk 3 alternatif manual:** $V_i^{(3)} = \frac{S_i}{S_1 + S_2 + S_3}$ (jumlah $V_1 + V_2 + V_3 = 1$).
   - **Untuk seluruh raster Klojen ($n = 87.421$ sel):** $V_i^{\text{raster}} = \frac{S_i}{\sum_{k=1}^{87421} S_k}$ (orde $10^{-5}$; tetap proporsional terhadap $S_i$).

### B. Consistency Ratio (CR) pada AHP ($3 \times 3$ maupun $5 \times 5$)
1. Jumlahkan tiap kolom matriks perbandingan berpasangan $A = [a_{ij}]$.
2. Bagi setiap elemen dengan jumlah kolomnya -> matriks ternormalisasi $\tilde{A}$.
3. Rata-ratakan setiap baris $\tilde{A}$ -> vektor bobot prioritas $w$.
4. Hitung vektor jumlah terbobot $Aw$, lalu rasio konsistensi per kriteria $(Aw)_i / w_i$.
5. Hitung $\lambda_{\max} = \frac{1}{n}\sum_{i=1}^{n} \frac{(Aw)_i}{w_i}$.
6. Hitung **Consistency Index:** $\text{CI} = \frac{\lambda_{\max} - n}{n - 1}$.
7. Hitung **Consistency Ratio:** $\text{CR} = \frac{\text{CI}}{\text{RI}}$, dengan $\text{RI} = 0,58$ ($n=3$) atau $\text{RI} = 1,12$ ($n=5$).
8. **Interpretasi:** $\text{CR} < 0,10$ konsisten diterima (matriks gabungan 4 narasumber kami `CR = 0,091319 < 0,10`; matriks individual dan sub-matriks 3×3 `CR = 0,112827 > 0,10` dilaporkan jujur sebagai keterbatasan).
