# Dokumentasi Tahap 15 — Penyusunan Draf Artikel Ilmiah Kelompok

## 1. Template Jurnal Terverifikasi
- **Template Acuan:** **Jurnal RESTI (Rekayasa Sistem dan Teknologi Informasi)** — Jurnal Nasional Terakreditasi **SINTA 2** (IAII).
- **Spesifikasi Format yang Diterapkan:**
  - Ukuran kertas **A4** (`210 × 297 mm`), margin proporsional (`25 mm` pada DOCX; `24 × 22 mm` pada render PDF agar padat dan rapi), font **Times New Roman**.
  - Bagian header (Judul 15 pt Title Case non-bold, Penulis 10 pt, Afiliasi 9 pt, *Abstract* Bahasa Inggris & *Abstrak* Bahasa Indonesia cetak miring 9 pt beserta *Keywords/Kata Kunci*) dalam format **1 kolom**.
  - Bagian isi utama (`I. PENDAHULUAN` hingga `DAFTAR PUSTAKA`) dalam format **2 kolom** (*two-column IEEE style*, teks utama 10 pt, sitasi bernomor `[1]`, `[2]`, ... berurutan sesuai kemunculan).
- **Status Artikel:** **DRAF HASIL SEMENTARA** (bukan pengajuan otomatis ke jurnal; menanti pengisian afiliasi resmi institusi, pembaruan hasil validasi 15 lokasi Tahap 12 bila narasumber mengisi, dan pengesahan foto survei manusia).

## 2. File Keluaran & Hasil Pemeriksaan Kualitas
- **DOCX dapat diedit:** `reports/final/artikel-ilmiah-kelompok.docx` (`1.611.367 byte`)
- **PDF Final:** `reports/final/artikel-ilmiah-kelompok.pdf` (`1.785.408 byte`, **tepat 10 halaman** pada ukuran A4 `209,9 × 297,0 mm` — memenuhi rentang wajib **8–12 halaman**!)
- **BibTeX:** `reports/final/referensi.bib`
- **Diagram Alur Metodologi:** `evidence/tahap15/01-diagram-alur-penelitian.png` (300 DPI)
- **Manifest:** `reports/final/artikel_manifest.json`
- **Kelengkapan Referensi:** **23 referensi ilmiah terverifikasi** (`5` artikel acuan dosen `[A1, A2, A3, A5, A6]` + `18` literatur MCDA/transportasi/remote sensing/statistik spasial ber-DOI nyata; **paritas sitasi ↔ daftar pustaka 100% terverifikasi otomatis** tanpa referensi fiktif).
- **Sinkronisasi Statistik:** Seluruh angka pada abstrak, tabel, gambar, dan pembahasan disinkronkan 100% ke manifest aktual (termasuk angka sensitivitas raster ground-truth **`78.191` sel / `89,44%` stabil** dan **`9.230` sel / `10,56%` sensitif**).
- **Transparansi Evaluasi:** Memisahkan tegas Spatial CV pengembangan (`RF 87,84%`, `SVM 90,72%`) dari uji lapangan sementara (`Tier 1 n=15`: `RF 40,00%`, `SVM 73,33%`, McNemar `p=0,1250` tidak signifikan; `WP-AHP OA 51,58%`, `κ=0,0700`, `n=95`) beserta 10 keterbatasan penelitian secara terbuka.

## 3. Cara Memperbarui Artikel Bila Jawaban Narasumber Tahap 12 Masuk
1. Jalankan impor validasi: `.\.venv\Scripts\python.exe analysis\tahap12\import_validation.py --input <file.xlsx|csv> --apply`.
2. Perbarui paragraf hasil validasi 15 lokasi pada `analysis/tahap15/build_article.py` (atau edit langsung `reports/final/artikel-ilmiah-kelompok.docx`).
3. Bangun ulang DOCX + PDF: `.\.venv\Scripts\python.exe analysis\tahap15\build_article.py`.
