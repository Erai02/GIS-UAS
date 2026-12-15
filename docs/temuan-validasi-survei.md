# Audit survei Kobo — Tahap 4

## Populasi dan keputusan

CSV sumber UTF-8, pemisah `;`, SHA-256 `1e0801647411385189bc8b0d88e012a15e6f21e2cb8d5296052fc4e5f6bbe35f`. 101 baris × 31 kolom, 14 pertanyaan dan 17 kolom pendukung. Semua isian pertanyaan terisi. Tidak ada koordinat identik, kode identik atau UUID ganda. Seluruh koordinat dan angka ketidakpastian dalam staging sama dengan sumber. Tabel utama bukan salinan seluruh pengiriman.

|Surveyor|Masuk|Lolos identitas/kode dan cek dasar|Kandidat setelah cek spasial|Review|Kekurangan terhadap 25 kandidat|
|---|---:|---:|---:|---:|---:|
|A|25|24|5|20|20|
|B|25|25|16|9|9|
|C|25|25|16|9|9|
|D|26|23|12|14|13|

Semua 101 titik dicakup poligon kecamatan dan mendapat satu kelurahan BIG. Terdapat 30 selisih kelurahan, 35 radius GPS menyentuh batas dan 4 masalah normalisasi; ketiga kategori bertumpang tindih dan gabungannya **52 pengiriman**, bukan 69. Tidak ada titik di luar kecamatan. 27 titik memiliki tetangga lain dalam 10 m; kedekatan bukan duplikasi. Aturan konservatif menahan konflik dan ambiguitas batas untuk ditinjau, bukan membatalkan bukti kunjungan. Hitungan yang benar-benar disahkan mahasiswa belum ditetapkan.

|Kelurahan|Isian formulir|Join BIG|
|---|---:|---:|
|Klojen|53|37|
|Oro-Oro Dowo|28|22|
|Kiduldalem|11|16|
|Kauman|5|12|
|Rampal Celaket|4|5|
|Gading Kasri|0|5|
|Penanggungan|0|2|
|Samaan|0|2|

Tidak ada koreksi substantif otomatis. A004, D011, D018: NIM berbeda dari modus kelompok; satu NIM yang ditandai juga sama dengan modus kelompok lain. Periksa foto dan daftar anggota resmi, jangan menyalin modus tanpa bukti. `D001-D025` tidak sesuai pola; `D001` satu-satunya kode yang tidak muncul dalam rentang D001–D026, sehingga hanya **usulan**. D026 dipertahankan. `corrections-audit.csv` privat memuat nilai asli/usulan/sesudah dan alasan; UUID menghubungkan foto, ekspor dan checklist. Catat bukti, petugas, tanggal dan keputusan di berkas privat terpisah agar tidak tertimpa saat menjalankan ulang. Jangan edit CSV mentah.

## GPS dan interpretasi

Angka ketidakpastian dalam meter, bukan jaminan radius kesalahan. Untuk 101 pengiriman: minimum 4,34; Q1 17,59; median 30,43; rerata 31,21; Q3 40,00; maksimum 100,00; simpangan baku sampel 19,61. Kategori visual: ≤10 m 16; >10–20 m 12; >20–50 m 64; >50 m 9. Statistik per anggota (min/rerata/median/maksimum): A 12,14/39,63/32,07/100,00; B 5,63/35,74/33,36/98,40; C 4,73/17,71/14,17/40,46; D 4,34/31,74/35,97/45,75. Statistik lengkap: `ringkasan-tahap4.json`.

Radius yang sebanding dengan beberapa piksel Sentinel-2 mengurangi keyakinan bahwa piksel memuat kelas yang difoto. Pada jalan paralel, POI berdekatan atau simpang rapat, objek terdekat dapat berubah tanpa perubahan jawaban lapangan. C2 dapat berubah diskret bila radius menyentuh batas kelurahan; gunakan angka BPS, bukan kepadatan bangunan formulir. Dokumentasi kunjungan tetap disimpan saat radius melebihi 10 m; batas 10 m dipakai untuk reservasi uji citra, bukan untuk menghapus survei. Sebelum memakai titik uji, periksa homogenitas lingkungan, lokasi piksel, waktu citra versus kunjungan dan jarak dari sampel latih.

## Foto, track dan dua macam label

101 JPEG, 85.009.729 byte, 101 nama + folder UUID cocok dengan survei; 101 dapat didekode, 101 hash isi berbeda, tidak ada foto tanpa pasangan. 26 memiliki EXIF, tidak ada EXIF GPS. OCR lokal tidak memperoleh kecocokan NIM/tanggal dari 101 foto; ini **bukan** bukti kertas tidak ada. Buka `data/processed/survey/photo-review.html`; tinjau 101 asli. Tidak ditemukan file track pada direktori yang disediakan; tidak ada rute rekaan. ZIP sumber tidak ditemukan di pohon survei untuk uji ulang; pemeriksaan kali ini pada file hasil ekstraksi.

Label aktual tutupan: terbangun/kedap 64; vegetasi 7; lahan terbuka 4; tidak pasti 26. Jangan mengubah 26 label tanpa interpretasi yang ditautkan ke UUID, keyakinan, alasan dan pemeriksaan manusia. Belum ada usulan foto yang disahkan. Hanya 9 kandidat teknis berlabel diketahui dengan GPS ≤10 m: 8 terbangun, 1 vegetasi, 0 lahan terbuka. Daftar reservasi bukan data latih atau ground truth final. Label kesesuaian lokasi berbeda: rendah 7 (6,93%), sedang 53 (52,48%), tinggi 41 (40,59%). Kelas rendah kurang terwakili. Di antara 49 kandidat evaluasi WP: rendah 5, sedang 26, tinggi 18. Tidak ada prediksi klasifikasi atau WP.
