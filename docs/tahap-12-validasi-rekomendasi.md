# Tahap 12 — Instrumen & Pipeline Validasi 15 Lokasi Kandidat oleh Narasumber

## 1. Status Aktual
- **Kandidat:** 15 lokasi asli `KND_01` s.d. `KND_15` dari `gis.wp_kandidat_15_lokasi` dan `data/processed/wp/prep_tahap12_kandidat_15_lokasi.csv` (seluruhnya kelas Tinggi stabil `0/10` perubahan pada sensitivitas OAT ±20%, koordinat asli dipertahankan).
- **Jawaban narasumber saat ini:** **`0` penilaian** (`status_validasi = kandidat_awal_menunggu_penilaian_narasumber_tahap12`). **Tidak ada jawaban narasumber yang dibuat atau disimulasikan ke database penelitian.**

## 2. Instrumen Siap Pakai (Netral, Tidak Mengarahkan)
1. **Excel 4 Sheet:** `data/processed/wp/validasi-15-lokasi-narasumber.xlsx` (*Daftar 15 Lokasi*, *Lembar Penilaian Narasumber* kosong dengan dropdown validasi 1–5 & keputusan, *Panduan Pengisian*, *Ringkasan Hasil* dengan rumus otomatis).
2. **Pratinjau HTML Interaktif:** `data/processed/wp/validasi-15-lokasi-narasumber.html` (dilengkapi peta interaktif Esri World Street Map untuk 15 pin `KND_01–KND_15` + tautan Google Maps `lat,lon` terverifikasi).
3. **Rancangan Google Forms:** [docs/rancangan-gform-validasi-15-lokasi.md](rancangan-gform-validasi-15-lokasi.md) (belum diterbitkan; siap disalin ketua kelompok ke Google Forms).

## 3. Pipeline Impor & Integrasi PostGIS/WebGIS (`analysis/tahap12/import_validation.py`)
- Skema PostGIS aktif (`database/tahap12_validasi.sql`): `gis.validasi_narasumber_15_lokasi` dan `gis.validasi_narasumber_ringkasan`.
- Mendukung impor file `.xlsx` maupun `.csv` ekspor Google Forms (format *long* maupun *wide*).
- Memvalidasi kode narasumber anonim, kelengkapan `KND_01–KND_15`, rentang skor `1–5`, menghitung rata-rata 5 aspek, persentase persetujuan (`Layak` + `Layak dengan Catatan`), ringkasan catatan, dan memperbarui status validasi kandidat di PostGIS & WebGIS secara transaksional.
- **Cara menjalankan setelah jawaban narasumber terkumpul:**
  ```powershell
  # Uji dry-run terlebih dahulu (rollback otomatis):
  .\RUN_TAHAP12.bat --input data\processed\wp\jawaban-narasumber.xlsx
  # Terapkan ke PostgreSQL & WebGIS:
  .\RUN_TAHAP12.bat --input data\processed\wp\jawaban-narasumber.xlsx --apply
  ```
- Pengujian otomatis (`analysis/tahap12/tests/test_tahap12.py`): **2/2 lulus** (verifikasi sel XLSX kosong + uji impor CSV transaksional dengan rollback bersih).
