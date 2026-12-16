# Panduan Refleksi Individu (4 Pertanyaan Wajib PDF UAS) — Farah Aufa Huwaidah

> **Ketentuan PDF UAS (hlm. 3–4):** Seluruh jawaban refleksi wajib ditulis sendiri oleh mahasiswa berdasarkan pengalaman dan data aktual.

## Pertanyaan 1 — Dua Keputusan Metodologis yang Berbeda dari Artikel Acuan
*Sebutkan dua keputusan yang berbeda dari artikel acuan dosen (`[A1]–[A6]`) beserta alasan berdasarkan data Kecamatan Klojen.*
- **Bahan data aktual:** (1) Objek diubah dari kerusakan pascabencana ke titik jemput transportasi daring; (2) Klasifikasi tutupan lahan menggunakan Sentinel-2B 10 m + GLCM + SVM dengan weak label ESA WorldCover (eksklusi ≥66,5 m dari survei); (3) LISA dilengkapi koreksi FDR Benjamini–Hochberg (`42,21%` raw -> `30,93%` FDR).
- **Jawaban Mahasiswa:** *(Tulis refleksi Anda sendiri di sini)*

## Pertanyaan 2 — Satu Lokasi di Mana Model Berbeda dari Kondisi Lapangan & Penyebabnya
*Pilih satu titik nyata dari analisis kesalahan (`data/processed/evaluation/wp_error_analysis.csv`) dan jelaskan penyebab perbedaan model vs lapangan.*
- **Contoh kasus data aktual:** `WP-009` (Kelurahan Klojen: survei = `Tinggi`, WP-AHP = `Sedang`, GPS `6,2 m`, skor `C1=5, C2=1, C3=4, C4=1, C5=4` -> ditekan oleh kepadatan penduduk residensial kelurahan Klojen yang rendah `C2=1` dan piksel vegetasi tepi jalan `C4=1`), atau `WP-001` (Oro-Oro Dowo, GPS `68,4 m`).
- **Jawaban Mahasiswa:** *(Tulis analisis Anda sendiri di sini)*

## Pertanyaan 3 — Pengaruh Perubahan Bobot & Parameter Pribadi (NIM) terhadap Peta
*Jelaskan bagaimana bobot personal NIM, resolusi, GLCM, buffer, dan sensitivitas −30% s.d. +30% mengubah peta kesesuaian dibanding peta kelompok.*
- **Ringkasan hasil eksperimen personal Anda:** Bobot dominan `C3`, resolusi `10 m`, GLCM `5×5`, perubahan kelas terhadap peta kelompok = **`25.16%`** (kelurahan paling berubah: **Oro-Oro Dowo**).
- **Jawaban Mahasiswa:** *(Tulis penjelasan Anda sendiri berdasarkan grafik & tabel pada folder ini)*

## Pertanyaan 4 — Dua Ancaman Validitas Penelitian Beserta Mitigasinya
*Identifikasi dua ancaman validitas nyata pada penelitian ini dan langkah mitigasi yang telah/perlu dilakukan.*
- **Bahan data aktual:** (1) Konfirmasi foto lapangan manusia masih `0/101` & `0` GPS track asli; (2) Ketidakpastian GPS `> 20 m` pada sebagian titik uji & `0` sampel aktual kelas 3 Lahan Terbuka; (3) Matriks individual AHP N1–N4 memiliki `CR > 0,10` meski gabungan `0,091319`; (4) Agregat kelurahan pada C2 menyebabkan autokorelasi spasial tinggi (`I = 0,8526`).
- **Jawaban Mahasiswa:** *(Tulis refleksi & mitigasi Anda sendiri di sini)*
