# Audit Ketentuan UAS & Bukti 7 Kueri SQL Spasial PostGIS

Dokumen ini memetakan setiap ketentuan pada `gis_smt7 salinan.pdf` beserta klarifikasi dosen ke berkas implementasi aktual, hasil komputasi, bukti pengujian, status penyelesaian, dan kekurangan yang masih terbuka.

---

## 1. Matriks Keterlacakan Rubrik Penilaian UAS (100%)

| Komponen Rubrik | Bobot | Status Aktual | Bukti Implementasi & File Utama | Kekurangan / Tindakan Tersisa |
|---|---:|---|---|---|
| **1. Rumusan riset & kebaruan** | 15% | **TERPENUHI** | `reports/final/artikel-ilmiah-kelompok.{docx,pdf}` (8 hlm RESTI SINTA 2, Bab I–II, Tabel 1 adaptasi 5 artikel acuan `[A1,A2,A3,A5,A6]`, 23 referensi ber-DOI nyata, afiliasi & 4 email akademik UIN Malang), `docs/bibliografi.md`. | — |
| **2. Data lapangan & basis data spasial** | 15% | **TERPENUHI SEBAGIAN** | PostgreSQL 17.12 / PostGIS 3.7.0 (`uas_gis_klojen`, schema `gis`), 101 kiriman + 101 foto KoboToolbox asli, audit 8 dimensi (`analysis/survey/tahap4_1.py`), 7 kueri SQL spasial aktual di bawah, backup + restore test. | Konfirmasi manual foto masih `0/101` (ditunda ketua kelompok); GPS track `.gpx` asli belum tersedia. |
| **3. Pembobotan, WP, & sensitivitas** | 20% | **TERPENUHI** | AHP 4 narasumber (`CR gabungan = 0,091319`), Shannon Entropy (`ρ = −0,90`), WP-AHP vs WP-Entropy (`22,75%` beda), OAT ±20% (`78.191` stabil / `89,44%`, `9.230` sensitif / `10,56%`), 15 kandidat (`KND_01–KND_15`), 2 Peta A3 (`01` & `02`). | Matriks AHP individual `N1–N4 > 0,10` (terdokumentasi jujur); validasi tambahan 15 lokasi oleh narasumber (Tahap 12) **diputuskan tidak dilakukan** oleh ketua kelompok dan dicatat sebagai keterbatasan penelitian (rekomendasi tetap merupakan keluaran model spasial). |
| **4. Autokorelasi & klaster spasial** | 10% | **TERPENUHI** | Global Moran's I raster (`I = 0,852645`, `p = 0,0010`) & kelurahan (`I = 0,024603`, `p = 0,508`), LISA FDR Benjamini–Hochberg (`27.037` sel / `30,93%`), PCA 11 kelurahan (`75,08%`, `k=3`, silhouette `0,6106`), Peta A3 `03-peta-LISA-A3.pdf`. | Seluruh keluaran analitis dan peta selesai; interpretasi MAUP terdokumentasi jelas. |
| **5. Klasifikasi citra & uji akurasi** | 15% | **TERPENUHI SEBAGIAN** | Sentinel-2B L2A (11 Okt 2026) + GLCM 5×5 + RF vs SVM (`tahap5-svm-v1`: Spatial CV `90,72%`), uji lapangan sementara Tier 1 (`n=15`: SVM `73,33%`, RF `40,00%`, McNemar `p=0,1250`), Tier 2 (`n=19`), uji WP (`n=95`: AHP `51,58%`, `κ=0,0700`), Peta A3 `04-peta-tutupan-lahan-A3.pdf`. | Uji lapangan berstatus sementara (foto `0/101`), Kelas 3 Lahan Terbuka `0` sampel aktual di lapangan, κ WP rendah (dilaporkan jujur). |
| **6. WebGIS & reproduksibilitas kode** | 10% | **TERPENUHI SEBAGIAN** | WebGIS Node/Express/Leaflet/PostGIS (`web/`), 12 layer, basemap Esri, filter atribut & sensitivitas aktual, kueri radius PostGIS, masukan masyarakat, *allowlist* dump publik, `Dockerfile`, `render.yaml`, `RUN_PROJECT.bat`, `RUN_DEMO_DOSEN.bat`, tes otomatis lulus 100%. | Belum dideploy ke URL HTTPS cloud publik (`MENUNGGU DATA` kredensial hosting). |
| **7. Draf artikel, peta, individu & seminar** | 15% | **TERPENUHI SEBAGIAN** | Artikel ilmiah **10 halaman** (`8–12 hlm` RESTI SINTA 2) DOCX + PDF + BibTeX, 4 Peta A3 final ber-inset Kota Malang, PPTX & Q&A seminar, eksperimen penuh Erai (`*0088`) + laporan DOCX/PDF 4 anggota, 5 paket ZIP tervalidasi. | NIM resmi 3 anggota (`Firman`, `Hafiz`, `Farah`) belum dikonfirmasi; tulisan tangan manual WP/AHP, jurnal harian, & refleksi pribadi wajib dilengkapi mahasiswa. |

*(Catatan: Sesuai prinsip integritas, dokumen ini tidak memprediksi nilai akhir dosen.)*

---

## 2. Audit 7 Kueri SQL Spasial PostGIS Aktual (Minimum Wajib ≥ 5 Kueri)

Seluruh 7 kueri di bawah ini **benar-benar digunakan** pada pipeline penelitian & WebGIS serta dieksekusi langsung terhadap database `uas_gis_klojen` (PostgreSQL 17.12 / PostGIS 3.7.0) melalui `database/audit_5_spatial_queries.py` (hasil mentah tersimpan di `data/processed/audit_spatial_queries.json`).

### Q1 — Validasi Cakupan 101 Titik Survei dalam Batas Klojen (`ST_Within`, `ST_Transform`)
- **Tabel sumber:** `gis.survei_staging`, `gis.batas_kecamatan`
- **SQL:**
  ```sql
  SELECT COUNT(*)::int AS total_pengiriman,
         COUNT(*) FILTER (WHERE public.ST_Within(s.geom, b.geom))::int AS di_dalam_klojen,
         COUNT(*) FILTER (WHERE NOT public.ST_Within(s.geom, b.geom))::int AS di_luar_klojen,
         ROUND(AVG(public.ST_X(public.ST_Transform(s.geom, 4326)))::numeric, 6)::float AS mean_lon_4326,
         ROUND(AVG(public.ST_Y(public.ST_Transform(s.geom, 4326)))::numeric, 6)::float AS mean_lat_4326
  FROM gis.survei_staging s CROSS JOIN gis.batas_kecamatan b;
  ```
- **Hasil aktual (29,70 ms):** `total_pengiriman = 101`, `di_dalam_klojen = 101`, `di_luar_klojen = 0`, `mean_lon = 112.630989`, `mean_lat = -7.973738`.

### Q2 — Spatial Join & Luas Zona Kesesuaian WP-AHP per Kelurahan (`ST_Intersects`, `ST_Area`)
- **Tabel sumber:** `gis.batas_kelurahan`, `gis.wp_zona_kesesuaian`
- **SQL:**
  ```sql
  SELECT k.kelurahan,
         ROUND((public.ST_Area(k.geom) / 10000.0)::numeric, 2)::float AS luas_vektor_ha,
         ROUND(COALESCE(SUM(public.ST_Area(z.geom)) FILTER (WHERE z.kode_kelas = 3), 0)::numeric / 10000.0, 2)::float AS luas_tinggi_ha
  FROM gis.batas_kelurahan k
  LEFT JOIN gis.wp_zona_kesesuaian z ON z.kode_kel = k.kode_kel AND public.ST_Intersects(k.geom, z.geom)
  GROUP BY k.kode_kel, k.kelurahan, k.geom ORDER BY luas_tinggi_ha DESC LIMIT 5;
  ```
- **Hasil aktual (13,85 ms):** Teratas **Bareng** (`luas_vektor = 108,53 ha`, `luas_tinggi = 60,47 ha`), diikuti kelurahan inti lain (5 baris teratas terekam pada JSON audit).

### Q3 — Irisan Zona Kelas Tinggi WP-AHP dengan Sensitivitas Aktual (`ST_Intersection`, `ST_Area`)
- **Tabel sumber:** `gis.wp_zona_kesesuaian`, `gis.wp_sensitivitas_zona`
- **SQL:**
  ```sql
  SELECT s.status_stabilitas, COUNT(*)::int AS jumlah_irisan,
         ROUND((SUM(public.ST_Area(public.ST_Intersection(z.geom, s.geom))) / 10000.0)::numeric, 2)::float AS luas_irisan_tinggi_ha
  FROM gis.wp_zona_kesesuaian z
  JOIN gis.wp_sensitivitas_zona s ON z.kode_kel = s.kode_kel AND public.ST_Intersects(z.geom, s.geom)
  WHERE z.kode_kelas = 3 GROUP BY s.status_stabilitas ORDER BY s.status_stabilitas;
  ```
- **Hasil aktual (224,76 ms):** `Sensitif` = 53 irisan (`31,05 ha`), `Stabil` = 11 irisan (`348,60 ha` kliping vektor, konsisten dengan `349,54 ha` raster).

### Q4 — Kueri Radius Interaktif WebGIS 500 Meter (`ST_DWithin`, `ST_Distance`, `ST_Transform`)
- **Tabel sumber:** `gis.wp_kandidat_15_lokasi`, `gis.poi` | **Parameter:** `lon=112.631478, lat=-7.968270 (KND_01), radius=500 m`
- **SQL:**
  ```sql
  WITH pt AS (SELECT public.ST_Transform(public.ST_SetSRID(public.ST_MakePoint(112.631478, -7.968270), 4326), 32749) AS g)
  SELECT (SELECT COUNT(*)::int FROM gis.wp_kandidat_15_lokasi c, pt WHERE public.ST_DWithin(c.geom, pt.g, 500)) AS kandidat_dalam_500m,
         (SELECT COUNT(*)::int FROM gis.poi p, pt WHERE public.ST_DWithin(p.geom, pt.g, 500)) AS poi_dalam_500m,
         (SELECT ROUND(MIN(public.ST_Distance(p.geom, pt.g))::numeric, 2)::float FROM gis.poi p, pt) AS jarak_poi_terdekat_m;
  ```
- **Hasil aktual (11,78 ms):** `kandidat_dalam_500m = 2`, `poi_dalam_500m = 107`, `jarak_poi_terdekat_m = 15,56 m`.

### Q5 — Verifikasi Jarak Pemisah Minimum 15 Kandidat Lokasi (`ST_Distance`)
- **Tabel sumber:** `gis.wp_kandidat_15_lokasi`
- **SQL:**
  ```sql
  SELECT a.kode_lokasi AS knd_a, b.kode_lokasi AS knd_b,
         ROUND(public.ST_Distance(a.geom, b.geom)::numeric, 2)::float AS jarak_meter
  FROM gis.wp_kandidat_15_lokasi a JOIN gis.wp_kandidat_15_lokasi b ON a.kode_lokasi < b.kode_lokasi
  ORDER BY jarak_meter ASC LIMIT 3;
  ```
- **Hasil aktual (0,41 ms):** Pasangan terdekat `KND_05 ↔ KND_07` berjarak **`361,39 m`** (seluruh pasangan memenuhi pemisahan ≥ 350 m).

### Q6 — Distribusi Spasial Hotspot LISA FDR per Kelurahan (`ST_Intersects`, `ST_Intersection`, `ST_Area`)
- **Tabel sumber:** `gis.lisa_zona`, `gis.batas_kelurahan`
- **SQL:**
  ```sql
  SELECT k.kelurahan, l.nama_klaster, COUNT(*)::int AS jumlah_poligon,
         ROUND((SUM(public.ST_Area(public.ST_Intersection(l.geom, k.geom))) / 10000.0)::numeric, 2)::float AS luas_ha
  FROM gis.lisa_zona l JOIN gis.batas_kelurahan k ON public.ST_Intersects(l.geom, k.geom)
  WHERE l.mode_koreksi = 'fdr_bh' AND l.nama_klaster = 'High-High'
  GROUP BY k.kelurahan, l.nama_klaster ORDER BY luas_ha DESC LIMIT 5;
  ```
- **Hasil aktual (20,84 ms):** Terluas **Bareng** (`36,59 ha`), diikuti kelurahan hotspot inti (Sukoharjo memiliki persentase tertinggi 42,48% dari luas kelurahannya).

### Q7 — Audit Subset Jaringan Jalan Bermotor Klojen (`ST_Intersects`, `ST_Transform`)
- **Tabel sumber:** `gis.jaringan_jalan`, `gis.batas_kecamatan`
- **SQL:**
  ```sql
  SELECT COUNT(*)::int AS total_jalan_bermotor,
         COUNT(*) FILTER (WHERE public.ST_Intersects(j.geom, b.geom))::int AS beririsan_klojen,
         ROUND(SUM(j.panjang_m)::numeric / 1000.0, 2)::float AS total_panjang_km
  FROM gis.jaringan_jalan j CROSS JOIN gis.batas_kecamatan b WHERE j.motor = 1;
  ```
- **Hasil aktual (7,31 ms):** `total_jalan_bermotor = 2.351`, `beririsan_klojen = 2.351`, `total_panjang_km = 193,11 km`.
