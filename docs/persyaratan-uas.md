# Persyaratan UAS SIG — panduan tim, bukan laporan mahasiswa

Sumber utama: `gis_smt7 salinan.pdf`, hlm. 1–4. Jika ada perbedaan, ikuti PDF dan klarifikasi dosen. Konteks dari tim (bukan tanggal di PDF): objek 3, titik jemput transportasi daring, Kec. Klojen, Kota Malang; 4 anggota; tenggat 16 Desember 2026. Form KoboToolbox dan Google Forms AHP dilaporkan tersedia, pengumpulan berlangsung; jumlah dan kualitas belum diverifikasi. Jangan anggap target sebagai hasil.

Urutan tim untuk semua tabel, raster, formulir dan bobot personal: C1 Jarak pusat aktivitas; C2 Kepadatan penduduk; C3 Aksesibilitas jalan; C4 Kesesuaian tutupan lahan; C5 Jarak persimpangan jalan. CRS analisis: EPSG:32749 (WGS 84 / UTM zone 49S). Jangan sekadar mengganti label CRS sumber.

## Kelompok (hlm. 1–2)

- Kelompok 3–4 orang, satu objek dan satu kecamatan di Kota/Kabupaten Malang. Kombinasi unik antarkelompok; konfirmasikan pada daftar kelas. Dilarang memakai kerusakan bangunan dan kebencanaan. Kutip artikel acuan dan bedakan apa yang diadaptasi dari apa yang diubah. Sampel perhitungan manual wajib dilampirkan; tiap anggota juga mengerjakan bagian NIM.
- Alat: QGIS, PostGIS, aplikasi survei (QField/KoboToolbox/ODK), OSM, Sentinel-2. Google Earth Engine atau Python wajib untuk reproduksibilitas; tim memilih Python. Peran acuan hlm. 1: A1 WP per sel; A2 PCA dan klaster; A3 alur surveyor SASSD; A5 tekstur GLCM untuk klasifikasi tutupan lahan; A6 evaluasi model dengan confusion matrix.
1. Latar belakang, rumusan masalah, ≥10 rujukan termasuk artikel acuan, posisi kebaruan.
2. Form survei dengan validasi; ≥100 titik GPS dalam kecamatan. Setiap titik punya atribut kriteria, foto, cap waktu. Dalam tiap foto harus tampak kertas bertuliskan tangan NIM surveyor dan tanggal. Simpan foto asli secara privat.
3. PostGIS ≥6 layer: batas administrasi, jalan OSM, titik survei, POI, tutupan lahan, kepadatan penduduk. Indeks spasial, UTM 49S, metadata; ≥5 kueri spasial benar-benar dipakai dalam analisis.
4. Pilih 5–6 kriteria spasial. AHP dari ≥3 narasumber, CR <0,1; bandingkan dengan bobot entropi dan bobot personal NIM. Proyek ini menetapkan lima kriteria di atas.
5. Reklasifikasi kriteria 1–5, hitung produk berbobot S per sel, normalisasi V, bagi menjadi 3 kelas. Ubah tiap bobot ±20% dan laporkan persentase sel yang berpindah kelas.
6. Hitung Moran’s I global dan LISA (hotspot/coldspot) pada V. PCA indikator per kelurahan/desa, klaster berdasar koordinat PC1 seperti A2; bandingkan dengan LISA.
7. Gunakan titik survei sebagai data uji independen; confusion matrix, overall accuracy, Kappa, producer’s dan user’s accuracy. Bandingkan dua classifier dengan uji McNemar. Tetapkan pasangan classifier dan pemisahan data sebelum evaluasi; PDF tidak menamai pasangan algoritma tertentu.
8. WebGIS dapat diakses, backend PostGIS (tim: API Express), frontend Leaflet: layer, filter atribut, kueri radius, formulir pengaduan/masukan warga.
9. Bandingkan 15 lokasi kelas tinggi dengan penilaian narasumber.

## Setiap mahasiswa (hlm. 2–3)

d1…d4 adalah empat digit terakhir NIM (urutan asli); K adalah dua digit terakhir. Ini aturan penugasan, bukan perhitungan untuk anggota.

| Bagian | Ketentuan |
|---|---|
| Bobot personal | `(d1+1, d2+1, d3+1, d4+1, (K mod 5)+1)` mengikuti urutan C1–C5 |
| Buffer | `100 + 50 × (d4 mod 5)` meter |
| Resolusi raster | `10 × ((d3 mod 3)+1)` meter |
| Jendela GLCM | Sisa `d4 mod 3` = 0, 1, 2 berturut-turut: 3×3, 5×5, 7×7 |
| Manual | S dan V untuk tiga sel: baris `(K mod 10)+1`, mulai kolom `d4+1` dan dua sel kanannya. Satu matriks AHP 3×3 beserta CR |
| Sensitivitas | Kriteria `(d4 mod 5)+1`: −30% sampai +30%, langkah 10%; grafik perpindahan kelas |
| Matriks Moran’s I | d4 genap: Queen contiguity; ganjil: KNN dengan `k=4+(d3 mod 3)` |
| Survei dan peta | ≥25 titik atas nama sendiri; peta dengan bobot sendiri serta persen sel berubah kelas terhadap peta kelompok |

## Luaran dan bukti (hlm. 3–4)

- Repo Git: skrip/notebook dapat dijalankan ulang, dump PostGIS, ekspor mentah survei dengan waktu dan koordinat. Empat tata letak A3: kesesuaian, sensitivitas, LISA, tutupan lahan. WebGIS dapat diakses, lampiran individual terpisah, draf artikel 8–12 halaman dengan template jurnal nasional terakreditasi (mis. JOIV atau SINTA 2–3).
- WP tiga sel ditulis tangan, bertanggal, difoto dan dicocokkan dengan Raster Calculator. Lampirkan ekspor asli serta track GPS; jurnal harian 3–5 baris tentang pekerjaan, kendala dan keputusan, ditulis mahasiswa sendiri.
- Refleksi oleh mahasiswa: dua keputusan berbeda dari acuan dan alasan berdasar data sendiri; satu lokasi model berbeda dari lapangan dan penyebab; pengaruh perubahan bobot pribadi pada peta; dua ancaman validitas beserta mitigasi.
- Hari ke-8: tiap mahasiswa, 15 menit tanpa perangkat, hitung S dan V satu sel dan CR matriks AHP 3×3. Hari ke-14: seminar dan tanya jawab individu; dosen mengubah satu bobot, buffer atau matriks bobot spasial; jalankan ulang skrip dan jelaskan dalam 10 menit. PDF memberi hari relatif, bukan padanan tanggal kalender.

## Bobot rubrik (hlm. 4)

| Komponen | Bobot /100 |
|---|---:|
| Rumusan riset dan kebaruan | 15 |
| Data lapangan dan basis data spasial | 15 |
| Pembobotan, WP, dan analisis sensitivitas | 20 |
| Autokorelasi dan klaster spasial | 10 |
| Klasifikasi citra dan uji akurasi | 15 |
| WebGIS dan reprodusibilitas kode | 10 |
| Draf artikel dan seminar hasil | 15 |
| Total | 100 |

## AI, privasi dan keputusan yang masih diperlukan

Hlm. 4 mengizinkan AI untuk memahami konsep, mencari bug, memperbaiki bahasa. Setiap penggunaan wajib dideklarasikan di lampiran: alat, tujuan, contoh prompt. Dilarang membuat data survei, perhitungan manual, jurnal kerja atau jawaban refleksi. Jangan membuat jawaban narasumber, foto, koordinat atau hasil rekaan. Mahasiswa mengumpulkan bukti, menghitung manual, menilai hasil dan menjelaskan keputusan sendiri.

Catatan untuk deklarasi mahasiswa: alat sesi ini Hermes Agent (model GPT); tujuan: audit dan penyiapan environment, bukan analisis data; contoh prompt aktual: “Periksa terlebih dahulu isi repository yang sudah ada. Jangan menghapus pekerjaan yang sudah tersedia.” Verifikasi dan lengkapi sendiri deklarasi akhir. Setup teknis dan pembuatan kode substantif tidak disebut eksplisit sebagai izin di PDF: konfirmasi penerimaan bantuan setup dan batas bantuan kode kepada dosen sebelum menggunakan bantuan lebih lanjut untuk pekerjaan yang dinilai.

PDF tidak mewajibkan repo publik. Jangan publikasi data mentah, NIM, foto, track, kredensial atau dump berisi data pribadi. Minta persetujuan dosen atas repo privat berakses terbatas atau kanal penyerahan terpisah yang memenuhi luaran; .gitignore bukan pengganti kontrol akses. Konfirmasikan juga pasangan objek–kecamatan dan kalender checkpoint/seminar dengan dosen.
