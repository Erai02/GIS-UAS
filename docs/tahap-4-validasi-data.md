# Tahap 4 — Validasi dan integrasi data Klojen

## Eksekusi ulang untuk serah terima

`RUN_TAHAP4.bat --restore-test` dijalankan ulang dari repo aktif; exit 0. Hasil tetap 101 staging, 49 kandidat, 52 perlu review. Ringkasan A–Z run baru: `reports/tahap4/tahap4_893650903a9f46c18ad0f02e38064263.md`. Hasil AHP: `data/processed/ahp/run-20261215T124421795878Z/` (seluruh 10 entri manifest diverifikasi). Dump schema `gis` baru: `database/backup/tahap4_893650903a9f46c18ad0f02e38064263.dump`, SHA-256 `bbfe3c71131005226f440ee9865f9a65e4c5af77887f6cfde31d6aab5786e8b6`; restore nyata ke database uji terpisah berhasil. Referensi run lama di bawah adalah riwayat, bukan pengganti run baru ini.

Untuk tinjauan mahasiswa, buka `data/processed/survey/photo-review.html` dan isi `data/processed/survey/keputusan-manual-privat.csv` berdasarkan UUID. Lembar terpisah dibuat dengan `.venv\Scripts\python.exe analysis\tahap4\siapkan_tinjauan.py`; pemanggilan kedua mempertahankan isinya. Semua 101 keputusan awal sengaja kosong. Lembar ini tidak otomatis mengubah status SQL, koordinat, NIM, ataupun label lapangan. Tinjau keputusan yang didukung bukti sebelum memasukkannya ke revisi dataset berikutnya. Jangan bagikan berkas per titik ke repo publik.

## A. Ringkasan eksekutif

Pipeline lokal selesai dengan kode 0, termasuk uji pulih. Dari 101 pengiriman yang dapat ditelusuri, 49 adalah kandidat teknis dan 52 perlu pemeriksaan; semua 101 berada dalam Kecamatan Klojen. Target 100 titik tervalidasi dan 25 per anggota **belum terbukti**. Tidak ada data mentah diubah atau titik dihapus untuk menyesuaikan kuota.

## B–E. Google Forms, narasumber dan AHP

Empat respons memberikan persetujuan, identitas terisi, waktu valid, 40/40 perbandingan. N1–N4 mahasiswa pengguna; N2 juga mantan pengemudi menurut ketua. Identitas dan timestamp khusus responden tidak disajikan. Lihat `profil-narasumber-ahp.md` untuk profil, λ maksimum, CI, CR, RI dan arah skala. Perbandingan mengikuti C1–C5, dengan bobot kanan utama dan agregasi geometrik penilaian per elemen. CR N1/N2/N3/N4: 0,250065/0,173174/0,680599/0,274030. Kelompok λ=5,409111; CI=0,102278; RI=1,12; CR=0,091319. Bobot C1/C2/C3/C4/C5: 0,208003/0,135775/0,297269/0,186417/0,172536. Empat matriks individu, matriks kelompok, konsistensi dan bobot CSV serta dua grafik ada dalam `data/processed/ahp/run-20261215T095520139466Z/`. Matriks kelompok juga dicetak di laporan privat run. Penerimaan bobot **menunggu keputusan dosen**; jawaban tidak diubah.

## F–N. Pengiriman, anggota, anomali, spasial, GPS, foto, track dan label

Lihat `temuan-validasi-survei.md` untuk tabel lengkap anggota, distribusi kelurahan, sebab penahanan, GPS dan kedua label. Atom bukti adalah UUID dari CSV mentah, bukan urutan baris dan bukan nomor foto. Potret kondisi: 97 lolos pemeriksaan dasar; 49 dari 101 lolos seluruh filter teknis. Bukti NIM/tanggal dalam 101 foto belum disahkan. Track asli belum tersedia.

## O. Lima kriteria (EPSG:32749)

|Kode|Implementasi dan batas interpretasi|
|---|---|
|C1 Jarak pusat aktivitas|Jarak lurus minimum ke kampus, pasar, mal atau stasiun/terminal pada layer POI; simpan objek, nama bila tersedia, kategori, dan meter. Definisi awal, bukan seluruh pusat aktivitas dan bukan jarak tempuh. Pemotongan layer di batas wilayah dapat memengaruhi objek terdekat.|
|C2 Kepadatan penduduk|Join BIG ke kependudukan 2025 semester I: kode kelurahan, penduduk, luas m² dan kepadatan jiwa/km²; tidak diturunkan dari jawaban kepadatan bangunan.|
|C3 Aksesibilitas jalan|Jalan OSM terdekat yang ditandai untuk kendaraan bermotor; jarak, ID, jenis, nama dan tag akses bila tersedia. Tag `access` kosong pada 76 titik, bukan otomatis izin menjemput.|
|C4 Kesesuaian tutupan lahan|Simpan observasi, termasuk kelas tidak pasti. Nilai prediksi NULL pada 101 titik; belum ada peta klasifikasi.|
|C5 Jarak persimpangan|ID simpul, derajat dan jarak Euclidean ke simpang tersedia terdekat; bukan perhitungan waktu/rute.|

C1, C2, C3 dan C5 memiliki nilai utama pada seluruh 101 staging. Nama atau tag OSM opsional dapat kosong. Label asli ditelusuri dari ekspor/atribut sumber; label olahan menggunakan huruf kecil. Tidak dihitung skor final lima kriteria.

## P–Q. Basis data dan QGIS

`uas_gis_klojen`, schema `gis`: 101 staging, 49 `titik_survei`, 49 kandidat pada view `survei_analisis`, 0 `tutupan_lahan`. Indeks GiST, surveyor, kode, label, PK dan unique UUID tabel utama diperiksa SQL. Enam layer publik tetap 1/11/3163/2246/1788/11 (kecamatan/kelurahan/jalan/simpang/POI/kepadatan). QGIS membuka ulang `maps/klojen-tahap4.qgz`: 18 layer valid, 11 lapisan lama serta 7 tampilan survei, EPSG:32749. Hasil ini uji PyQGIS, bukan klaim peninjauan Desktop Tahap 4 oleh ketua.

## R–S. Skrip dan artefak

- AHP: `analysis/ahp/{tahap4,test_tahap4,test_export}.py`. Survei dan foto: `analysis/survey/{tahap4,test_tahap4}.py`.
- Integrasi: `database/tahap4_integrasi.py`, `database/verify_tahap4.sql`, `database/snapshot_tahap4.py`. Orkestrasi, audit, grafik dan laporan: `analysis/tahap4/{run,verify,audit_hasil,ringkasan,laporan,test_snapshot}.py`; `RUN_TAHAP4.bat`.
- QGIS: `docs/stage4-qgis/{build.py,build.ps1,test_artifacts.py,README.md}`. Dependensi Pillow dan pyogrio tercantum di `requirements.txt`.
- Pedoman: dokumen ini, `temuan-validasi-survei.md`, `keputusan-teknis-tahap4.md`, `profil-narasumber-ahp.md`, `panduan-impor-survei.md`.
- Privat, `data/processed/survey/`: `survei-normalized.csv`, `survei-enriched.csv` (validasi spasial per titik juga ada di sini), `survei-validation.csv` (rekap), `survei-review.csv`, `survei-kandidat-valid.csv`, `survei-staging.gpkg`, `survei-kandidat-valid.gpkg`, `field-inventory.csv`, `photo-inventory.csv`, `review-checklist.csv`, `corrections-audit.csv`, `checksums.csv`, `stats.json`, `photo-review.html`, `qa-qgis.json`, `ringkasan-tahap4.json` serta dua CSV kohor. Pemetaan alias privat `surveyor-map.json` harus tersedia saat diulang. Sembilan grafik: tujuh di `evidence/tahap4/`, dua bersama keluaran AHP. Laporan privat run: `reports/tahap4/tahap4_1114041fdfb441e2ad5f9f458e2597ab.md`.

## T–W. Uji, launcher, backup dan verifikasi ketua

`RUN_TAHAP4.bat --restore-test` dari akar repo menyelesaikan seluruh rangkaian. Uji ulang tidak menggandakan staging/utama; 101 UUID, koordinat dan angka ketidakpastian cocok dengan sumber. 15 tes otomatis lulus: 5 AHP, 7 survei, 1 konfigurasi snapshot, 2 artefak grafik/QGIS. Uji restore nyata terpisah dari unit test. Dump schema `gis` final: `database/backup/tahap4_1114041fdfb441e2ad5f9f458e2597ab.dump`, SHA-256 `c6777eb8a293ee0d0f05bf09652f77ed4983acf9249bbeaef5e8f58589cb86ab`. Dipulihkan ke database uji baru terpisah; jumlah dan sidik isi per tabel cocok. Manifest JSON dan `.sha256` di sebelah dump. Backup lama tidak ditimpa; foto/raster dicadangkan terpisah, bukan bagian dump. Jalankan SQL hanya-baca `database/verify_tahap4.sql` di HeidiSQL; perintah reproduksi di `panduan-impor-survei.md`.

## X–Z. Keputusan tersisa dan kesiapan

Tinjau ke-52 kasus, mulai dari masalah identitas/kode dan kecocokan kelurahan. Prioritaskan surveyor A; jangan memindahkan titik, menurunkan ambang atau mengubah bukti demi kuota. Tinjau juga semua foto termasuk milik kandidat. Jika kasus tidak bisa dibuktikan, lengkapi dengan kunjungan asli. Bila mengumpulkan pengulangan AHP, simpan sebagai versi baru; minta dosen menetapkan penerimaan CR. Lengkapi GPS track asli bila ada. Untuk uji citra, periksa distribusi per kelas, homogenitas piksel dan pemisahan ruang terhadap data latih; belum ada titik lahan terbuka dalam reservasi. Siap untuk persiapan teknis tahap berikutnya, belum untuk evaluasi final. Tahap 5 tidak dijalankan. Tidak ada commit atau push; data, foto, track, proyek peta, laporan privat dan dump jangan dipublikasikan.

## Kriteria keberhasilan

|Pekerjaan|Target|Aktual|Status|Bukti|
|---|---|---|---|---|
|Validasi CSV AHP|4|4|BERHASIL|hasil.json|
|Matriks individual|4|4 CSV|BERHASIL|matriks-N1…N4.csv|
|Matriks kelompok|1|1 CSV|BERHASIL|matriks-group.csv|
|Pemeriksaan CR|5 matriks|5 dihitung; hanya kelompok lolos|BERHASIL|hasil-konsistensi.csv|
|Bobot kandidat|5 kriteria|5; keputusan pemakaian final tertunda|BERHASIL|bobot-ahp-kandidat.csv|
|Validasi CSV survei|101|101 dibaca, ditelusuri|BERHASIL|audit_hasil.py dan field-inventory.csv|
|Jumlah surveyor|4|4|BERHASIL|stats.json|
|Titik valid individual|≥25 per orang, ≥100 kelompok|5/16/16/12 kandidat; 49 kelompok|BERHASIL SEBAGIAN|ringkasan-tahap4.json|
|Foto|101 bukti|101 cocok; tulisan tangan belum dikonfirmasi|MEMERLUKAN KONFIRMASI|photo-inventory.csv dan photo-review.html|
|GPS track|bukti asli|0|MENUNGGU BUKTI|stats.json|
|Validasi spasial|101|101, seluruhnya di Klojen|BERHASIL|survei-staging.gpkg|
|Integrasi atribut|C1–C5|5 atribut, C4 observasi saja|BERHASIL|survei-enriched.csv|
|Impor PostGIS|sesuai status|101 staging; 49 utama|BERHASIL|survei_analisis|
|SQL|lolos|seluruh skrip lolos|BERHASIL|verify_tahap4.sql|
|QGIS|proyek dapat dibuka|18 layer valid|BERHASIL|qa-qgis.json|
|Visualisasi|9 grafik aktual|7 survei + 2 AHP|BERHASIL|evidence/tahap4 dan direktori run AHP|
|Launcher|berfungsi|exit 0 termasuk restore|BERHASIL|laporan privat run|
|Dokumentasi|laporan dan reproduksi|tersimpan|BERHASIL|docs dan reports/tahap4|
|Backup|arsip dapat dipulihkan|sidik arsip dan 10 tabel terverifikasi|BERHASIL|manifest backup|
