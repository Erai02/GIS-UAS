# Profil narasumber dan hasil AHP — titik jemput di Klojen

**Status: bobot kandidat.** Empat narasumber memberikan perbandingan lengkap. Tidak satu pun dari empat matriks individu memenuhi CR < 0,10. Matriks gabungan memenuhi ambang (CR 0,091319), tetapi itu tidak membuat jawaban individu konsisten atau membuktikan kesepakatan antarnarasumber.

## Siapa yang terwakili?

| Kode | Profesi (form) | Pengalaman bidang terkait (form) | Klojen (penilaian sendiri) | Konteks dari tim, bukan isian form |
|---|---|---|---|---|
| N1 | Mahasiswa | 1–3 tahun | Mengenal | Pengguna transportasi daring |
| N2 | Mahasiswa | 1–3 tahun | Mengenal | Pengguna; pernah menjadi pengemudi menurut ketua tim |
| N3 | Mahasiswa | 1–3 tahun | Cukup mengenal | Pengguna transportasi daring |
| N4 | Mahasiswa | 1–3 tahun | Cukup mengenal | Pengguna transportasi daring |

Rentang pengalaman tidak menyatakan masa kerja pengemudi. Kelompok ini memberi perspektif pengguna mahasiswa, bukan sampel representatif pengemudi aktif, seluruh pengguna, atau pakar perencanaan transportasi.

## Dasar pengolahan dan privasi

Sumber: ekspor Google Forms `data/raw/ahp/jawaban-ahp.csv`, 3.034 byte; SHA-256 `d1ac701e1f23cf565e3aadfd20c3de901da8d93e1d977f2a6da1f5893645c011`. N1–N4 mengikuti urutan baris data ekspor ini, **bukan** kode lintas versi. Empat baris masuk, empat jawaban persetujuan “Ya”, empat nama terisi dan berbeda setelah normalisasi huruf/spasi, empat cap waktu valid dan berbeda (hari/bulan/tahun, waktu hingga detik; zona waktu tidak dicantumkan). Keempat baris dan pola jawaban juga berbeda. Pemeriksaan ini tidak mengautentikasi orang. Persetujuan menjadi narasumber bukan izin menerbitkan identitas.

Kesepuluh pasangan per narasumber lengkap (40/40); tidak ada imputasi, penghapusan, atau koreksi jawaban. Kode kriteria mengikuti `persyaratan-uas.md`: C1 jarak pusat aktivitas, C2 kepadatan penduduk, C3 aksesibilitas jalan, C4 kesesuaian tutupan lahan, C5 jarak persimpangan jalan. Pasangan sesuai pertanyaan form: 12, 13, 14, 15, 23, 24, 25, 34, 35, 45. Untuk elemen baris pertama terhadap kolom kedua pada tiap pasangan, “jauh/sedikit lebih penting” bagi kriteria pertama bernilai 5/3 (masing-masing 5 atau 3), setara bernilai 1, dan “sedikit/jauh lebih penting” bagi kriteria kedua bernilai 1/3 atau 1/5. Diagonal = 1; segitiga bawah adalah kebalikan segitiga atas, bukan jawaban tambahan.

## Hasil dan keputusan

Untuk setiap matriks, bobot adalah vektor eigen kanan utama yang dinormalisasi agar berjumlah satu. Gunakan CI = (λmaks − 5)/4 dan CR = CI/1,12. Untuk kelompok, gabungkan empat penilaian dengan rerata geometrik per elemen (akar keempat hasil kali), lalu hitung ulang vektor eigen dan CR. Jangan merata-ratakan CR maupun bobot individu. Angka tabel dibulatkan setelah perhitungan.

| Matriks | λmaks | CI | CR | CR < 0,10 |
|---|---:|---:|---:|---|
| N1 | 6,120293 | 0,280073 | 0,250065 | Tidak |
| N2 | 5,775820 | 0,193955 | 0,173174 | Tidak |
| N3 | 8,049085 | 0,762271 | 0,680599 | Tidak |
| N4 | 6,227655 | 0,306914 | 0,274030 | Tidak |
| Kelompok | 5,409111 | 0,102278 | 0,091319 | Ya |

Urutan kandidat: **C3 (0,297269) > C1 (0,208003) > C4 (0,186417) > C5 (0,172536) > C2 (0,135775)**. Konfirmasi kepada dosen apakah ambang juga wajib per individu. Bila diperlukan, minta narasumber meninjau pasangan yang meragukan tanpa mengarahkan jawaban; simpan respons baru sebagai versi terpisah. Jangan mengganti penilaian atau memakai kandidat sebagai bobot final WP sebelum keputusan tersebut.

## Reproduksi (Git Bash, dari akar proyek)

```bash
.venv/Scripts/python -B analysis/ahp/tahap4.py
.venv/Scripts/python -B -m unittest discover -s analysis/ahp -v
```

Setiap eksekusi membuat direktori `data/processed/ahp/run-…/` baru, bukan menimpa run lama. `hasil.json` berisi audit, lima matriks lengkap, bobot, λmaks, CI, CR, status ambang, checksum sumber/skrip dan versi perangkat lunak. `bobot-kandidat.png` dan `konsistensi.png` memvisualisasikan prioritas dan CR. Jalankan `sha256sum -c SHA256SUMS` dari dalam direktori run untuk memeriksa seluruh berkas hasil. Setiap run baru juga menyimpan `matriks-N1.csv` sampai `matriks-N4.csv`, `matriks-group.csv`, `hasil-konsistensi.csv`, serta `bobot-ahp-kandidat.csv` hanya bila CR gabungan lolos. Simpan keluaran secara lokal; skrip membatasi ACL direktori run pada Windows sebelum menulis hasil. Tidak ada daftar nama atau cap waktu individu dalam keluaran.

Acuan internal: `persyaratan-uas.md` (kriteria dan ambang), `ekspor-privat-tahap2.md` (penanganan ekspor). Deklarasikan bantuan AI untuk implementasi/QA di lampiran sesuai aturan tugas; analisis ini tidak menggantikan perhitungan manual mahasiswa.
