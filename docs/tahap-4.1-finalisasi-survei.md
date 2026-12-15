# Tahap 4.1 — Finalisasi Validasi Survei Lapangan Kecamatan Klojen

**AI Coding Agent:** Antigravity (melanjutkan fondasi Tahap 1–4 yang sebelumnya dikerjakan menggunakan Hermes Agent tanpa menghapus riwayat pekerjaan Hermes).

## 1. Kondisi sebelum perbaikan (Tahap 4)

Pada Tahap 4 sebelumnya, ekspor KoboToolbox berisi **101 pengiriman asli** dan **101 foto asli** dari empat surveyor (A = 25, B = 25, C = 25, D = 26). Seluruh 101 koordinat berada di dalam poligon Kecamatan Klojen (BIG), tanpa koordinat identik dan tanpa UUID ganda. Namun, aturan `database/tahap4_integrasi.py` memakai **satu status valid tunggal** (`status = 'valid'` vs `'review'`) yang menahan 52 titik (menyisakan 49 kandidat teknis: A = 5, B = 16, C = 16, D = 12) karena tiga kategori yang saling bertumpang tindih:

- **30** ketidaksesuaian nama kelurahan antara isian formulir dan hasil *spatial join* batas BIG.
- **35** titik yang radius ketidakpastian GPS-nya menyentuh batas administrasi (ternyata **33** hanya menyentuh batas kelurahan internal di dalam Klojen, dan hanya **2** yang menyentuh batas luar Kecamatan Klojen: `B022` dan `B023`).
- **4** masalah identitas atau format kode titik (`A004`, `D011`, `D018`, `D001-D025`).

## 2. Masalah kebijakan validasi sebelumnya dan kebijakan terbaru

Penggunaan satu status tunggal untuk seluruh tujuan penelitian menyebabkan:
1. Titik yang berada sah di dalam Kecamatan Klojen dan memiliki foto kunjungan asli ditahan dari evaluasi Weighted Product hanya karena surveyor salah memilih *dropdown* kelurahan di dekat perbatasan kelurahan perkotaan.
2. Titik yang radius GPS-nya hanya menyentuh batas kelurahan internal diperlakukan sama beratnya dengan titik yang menyentuh batas luar Kecamatan Klojen.
3. Titik yang tidak layak untuk evaluasi piksel satelit 10 m (misalnya GPS > 10 m) tercampur statusnya dengan kelayakan bukti kunjungan lapangan.

**Kebijakan Tahap 4.1 (`analysis/survey/tahap4_1.py`)** memisahkan validitas menjadi **8 dimensi berbasis tujuan analisis** tanpa menurunkan ambang demi kuota:

| Dimensi | Tujuan dan Aturan |
|---|---|
| 1. Validitas struktur pengiriman | Kelengkapan formulir/metadata, UUID valid & unik, koordinat valid dalam Klojen, *timestamp* valid, foto unik & dapat didekode (`valid_struktur`). |
| 2. Validitas bukti kunjungan lapangan | Berada di Klojen dengan foto tertaut; status pengesahan **manusia** dipisahkan secara ketat dari OCR dan interpretasi visual AI (`valid_bukti_lapangan`). |
| 3. Validitas identitas surveyor | Membedakan `konsisten_otomatis` (97), `anomali_nim_usulan_ai` (3), `anomali_kode_usulan_ai` (1), dan `terverifikasi_manusia`. |
| 4. Validitas atribut administrasi | Membedakan `cocok_big_aman` (49), `cocok_big_gps_sentuh_batas_kelurahan` (20), `berbeda_kelurahan_pakai_big` (30), dan `radius_gps_sentuh_batas_kecamatan` (2). Batas BIG dipakai sebagai acuan spasial otoritatif. |
| 5. Kelayakan evaluasi Weighted Product | Memisahkan kandidat ketat Tahap 4 (`E1 = 49`) dan kandidat inklusif berbasis atribut BIG (`E2 = 95`: lolos struktur, identitas konsisten, atribut publik C1–C5 lengkap, tidak menyentuh batas luar kecamatan). |
| 6. Kelayakan evaluasi klasifikasi citra | Independen dari data latih (eksklusi ≥ 60 m), label tutupan diketahui (bukan `tidak dapat dipastikan`), dipisahkan menjadi **Tier 1 ketat GPS ≤ 10 m** (`F1 = 15`) dan **Tier 2 diperluas homogenitas lingkungan independen ESA WorldCover ≥ 75% & GPS ≤ 20 m** (`F2 = 19`). Tidak pernah memakai prediksi model untuk menyaring titik uji. |
| 7. Kualitas dan ketidakpastian GPS | `sangat_baik_<=10m` (16), `baik_10-20m` (12), `sedang_20-50m` (64), `rendah_>50m` (9); plus flag terpisah batas kelurahan vs batas kecamatan. |
| 8. Status pemeriksaan foto | Memisahkan `ocr_status`, `ai_visual_photo_status`, dan `human_status_foto` (seluruh 101 tetap `menunggu_konfirmasi` sampai mahasiswa/ketua mengesahkan). |

## 3. Pemeriksaan 101 foto asli dan pemisahan OCR vs AI vs Manusia

Seluruh **101 foto JPEG asli** di `data/raw/survey/photos/` telah diaudit secara rekursif tanpa memodifikasi berkas mentah:
- **Keberadaan, kecocokan UUID, integritas, dan hash unik:** 101/101 cocok dan dapat didekode.
- **OCR lokal Windows Runtime (Tahap 4):** menghasilkan `no_match` pada 101 foto; kegagalan OCR tulisan tangan **bukan** bukti ketiadaan kertas NIM/tanggal.
- **Interpretasi visual AI (Antigravity, disimpan privat di `data/processed/survey/ai-photo-inspection.json`):**
  - Kertas tulisan tangan tampak: **100** foto (`true`), **1** foto tidak tampak kertas (`false`, pada Surveyor A).
  - Status visual AI: **39** `kandidat_sesuai_ai` (A = 0, B = 5, C = 9, D = 25), **61** `perlu_pemeriksaan_ai` (umumnya kamera fokus ke latar belakang sehingga tulisan pada kertas agak kabur/terpotong jari), dan **1** `tidak_terbaca_ai`.
- **Konfirmasi manusia:** **0/101** telah disahkan secara resmi melalui impor keputusan (`menunggu_konfirmasi = 101`). Sistem **tidak** mengisi konfirmasi manusia secara otomatis.

## 4. Penyelesaian anomali identitas dan kode titik

Audit visual foto asli dan urutan waktu pengiriman untuk 4 kasus anomali dicatat dalam `data/processed/survey/anomaly-audit-trail.csv` tanpa mengubah CSV mentah:

| Kode asli | Surveyor | Jenis anomali | Temuan bukti foto asli & metadata | Usulan koreksi | Status penerapan |
|---|---|---|---|---|---|
| `A004` | A | NIM formulir berbeda 1 digit (kebetulan sama dengan modus B) | Kertas tulisan tangan pada foto asli cocok dengan NIM Surveyor A & tanggal 15/12/2026 | Koreksi NIM olahan ke NIM resmi Surveyor A | Menunggu konfirmasi manusia |
| `D011` | D | NIM formulir berbeda 1 digit | Kertas tulisan tangan pada foto asli terbaca jelas sesuai NIM Surveyor D & 15 Desember 2026 | Koreksi NIM olahan ke NIM resmi Surveyor D | Menunggu konfirmasi manusia |
| `D018` | D | NIM formulir berbeda 1 digit | Kertas tulisan tangan pada foto asli terbaca jelas sesuai NIM Surveyor D & 15 Desember 2026 | Koreksi NIM olahan ke NIM resmi Surveyor D | Menunggu konfirmasi manusia |
| `D001-D025` | D | Format kode rentang | Dikirim paling awal oleh Surveyor D (`12:46:09 WIB`, 2 menit sebelum `D002`), `D001` adalah satu-satunya kode kosong pada rentang D001–D026, foto menunjukkan NIM D & 15 Des 2026 | Koreksi kode olahan menjadi `D001` (`D026` dipertahankan) | Menunggu konfirmasi manusia |

Selain itu, terdapat **2 titik** yang radius GPS-nya menyentuh batas luar Kecamatan Klojen (`B022`: akurasi 26,41 m, jarak batas kec 0,92 m; `B023`: akurasi 46,05 m, jarak batas kec 41,09 m) yang ditahan dari kandidat WP inklusif hingga dikonfirmasi lokasinya.

## 5. Peninjauan 26 label tutupan lahan `tidak dapat dipastikan`

Usulan interpretasi visual AI untuk ke-26 titik tersebut disimpan terpisah pada `data/processed/survey/tinjauan-26-tutupan-tidak-pasti.csv` tanpa mengubah label asli maupun menggunakannya sebagai *ground truth* pelatihan/pengujian:
- Usulan `area terbangun atau permukaan kedap air`: **16** titik.
- Usulan `vegetasi`: **5** titik.
- Tetap `tidak dapat dipastikan` (bingkai kamera terlalu dekat/ambigu pada skala 10 m): **5** titik.
- Status seluruh 26 titik: `menunggu_konfirmasi_manusia`.

## 6. Jumlah titik menurut kategori (A–G) dan per surveyor

| Kategori dataset (`data/processed/survey/datasets-tahap4-1/`) | A | B | C | D | Total |
|---|---:|---:|---:|---:|---:|
| **A** · Seluruh pengiriman asli | 25 | 25 | 25 | 26 | **101** |
| **B** · Lolos pemeriksaan struktur | 25 | 25 | 25 | 26 | **101** |
| **C** · Bukti lapangan terverifikasi manusia *(target ≥25/anggota, ≥100 kelompok)* | 0 | 0 | 0 | 0 | **0** |
| *(Referensi bantu AI: foto kandidat sesuai AI)* | *(0)* | *(5)* | *(9)* | *(25)* | *(39)* |
| **D** · Atribut administrasi cocok BIG (di dalam Klojen) | 13 | 16 | 19 | 21 | **69** |
| **E1** · Kandidat evaluasi WP ketat (kebijakan Tahap 4) | 5 | 16 | 16 | 12 | **49** |
| **E2** · Kandidat evaluasi WP inklusif berbasis BIG (Tahap 4.1) | 24 | 23 | 25 | 23 | **95** |
| **F1** · Kandidat uji citra independen Tier 1 (GPS ≤ 10 m) | 0 | 4 | 9 | 2 | **15** |
| **F2** · Kandidat uji citra independen Tier 2 (homogen ≥ 75% & GPS ≤ 20 m) | 0 | 4 | 13 | 2 | **19** |
| **G** · Memerlukan pemeriksaan / konfirmasi manusia | 25 | 25 | 25 | 26 | **101** |

**Status target kuota secara jujur:** secara struktur pengiriman tersedia **101 titik (25/25/25/26)** yang seluruhnya berada di dalam Kecamatan Klojen, namun **0 titik** yang sudah memiliki konfirmasi foto manual tertulis dari mahasiswa/ketua kelompok (kekurangan verifikasi manusia = 100 kelompok / 25 per anggota). Target kuota terverifikasi baru terpenuhi setelah lembar keputusan manual diisi dan diterapkan.

## 7. Status GPS track

Direktori `data/raw/survey/gps-tracks/` telah diperiksa dan berisi **0 berkas** (GPS track perjalanan asli belum tersedia). Folder dipertahankan, tidak dibuat GPS track palsu, dan dibuat layer bantu terpisah `data/processed/survey/garis-urutan-kunjungan-survei.gpkg` dengan nama eksplisit **"Garis Urutan Kunjungan Survei (Bukan GPS Track Asli)"** (panjang urutan A = 2.555 m, B = 3.533 m, C = 4.180 m, D = 5.081 m).

## 8. Antarmuka pemeriksaan, file Excel, dan mekanisme impor keputusan

- **Halaman interaktif lokal:** `data/processed/survey/photo-review.html` (grid foto, filter surveyor/pencarian/keputusan/anomali/tutupan/GPS, modal foto besar + tombol Prev/Next, info lengkap NIM/tanggal/kelurahan form vs BIG/GPS/OCR/AI visual, pilihan keputusan 4 kelas, indikator progres, penyimpanan `localStorage`, dan ekspor CSV dengan peringatan eksplisit bahwa browser tidak menulis langsung ke disk).
- **Workbook Excel:** `data/processed/survey/keputusan-manual-privat.xlsx` (3 sheet: `Keputusan Manual`, `Usulan AI (Referensi)`, `Ringkasan & Panduan`; *freeze panes*, *auto filter*, *dropdown validation*, pewarnaan status, UUID sebagai kunci utama; membuka rapi multi-kolom di Excel; `keputusan-manual-privat.csv` lama tetap dipertahankan).
- **Script impor keputusan:** `analysis/survey/apply_decisions.py` mendukung `--input <csv|xlsx> --dry-run` (rollback) dan `--apply` (commit transaksional), memvalidasi UUID, versi SHA-256 dataset, domain nilai, menolak keputusan terkonfirmasi tanpa bukti pendukung/petugas/tanggal, mencegah duplikasi, serta menulis audit trail permanen ke `gis.survei_keputusan_manual` dan `gis.survei_keputusan_audit`.
- **Integrasi PostGIS Tahap 4.1:** `database/tahap4_1_validasi.py` menambahkan tabel `gis.survei_validasi_t41`, `gis.survei_keputusan_manual`, `gis.survei_keputusan_audit`, serta view `gis.survei_kandidat_wp_t41` (95 baris) dan `gis.survei_kandidat_uji_citra_t41` (19 baris) tanpa mengubah tabel Tahap 3/4 yang sudah ada.

## 9. Hasil pengujian dan keterbatasan

- **6/6 pengujian otomatis Tahap 4.1 (`analysis/survey/test_tahap4_1.py`) lulus**, termasuk uji penolakan keputusan tanpa bukti, pencegahan UUID duplikat, dan *dry-run rollback* pada PostGIS.
- **Keterbatasan utama:** (1) konfirmasi manusia terhadap 101 foto belum diinput; (2) 1 foto Surveyor A tidak memperlihatkan kertas NIM/tanggal dan 24 lainnya fokus ke latar sehingga perlu dicek cermat oleh ketua; (3) GPS track asli belum tersedia; (4) distribusi kelas uji citra F1/F2 belum memiliki sampel kelas `lahan terbuka` (0 titik dengan GPS ≤ 20 m).
