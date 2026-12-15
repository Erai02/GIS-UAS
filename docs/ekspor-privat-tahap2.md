# Penyerahan data lapangan — belum ada ekspor

Kedua folder sudah ada dan dikecualikan dari Git. Tidak ada form privat yang diakses, dan tidak ada data pengganti. Simpan tiap ekspor baru pada subfolder bertanggal dan berjam, jangan timpa unduhan lama. Batasi akses ke anggota yang memerlukan; `.gitignore` bukan enkripsi. Jangan kirim token, NIM, identitas narasumber, foto, track GPS, atau tautan media privat ke GitHub publik.

## KoboToolbox → `data/raw/survey/<tanggal-jam>/`

Dari Data → Downloads, ekspor XLSX dengan nama kolom XML agar stabil (terutama jika ada repeat groups); CSV UTF-8 boleh sebagai tambahan. Pertahankan data asli, kamus pertanyaan/versi XLSForm, UUID/ID asli, cap waktu beserta zona waktu, atribut pengamatan C1–C5 yang memang ditanyakan, geopoint dan komponennya jika tersedia (lintang, bujur, elevasi, akurasi), kode surveyor privat serta nama/ID lampiran. Unduh arsip media asli terpisah, pertahankan foto dan relasi ke kiriman. Simpan track survei asli GPX atau ekspor geotrace; titik tunggal bukan track. Jika ada field atau track yang tidak pernah direkam, tandai tidak tersedia, jangan direkonstruksi.

Ketika data tiba: catat waktu ekspor, ukuran dan SHA-256; simpan yang mentah tanpa edit. Pada salinan privat, verifikasi koordinat dan CRS sumber. Jika WGS84 derajat, bentuk point (x=bujur, y=lintang), baru reproyeksi EPSG:32749. Cek berada di poligon kecamatan, akurasi, timestamp, UUID ganda dan kaitan media; titik berdekatan belum tentu duplikat. Rekonsiliasi jumlah aktual/target 100 serta ≥25 per anggota, dan bukti foto kertas NIM/tanggal. Jangan menghitung kiriman tidak valid sebagai target terpenuhi.

## Google Forms → `data/raw/ahp/<tanggal-jam>/`

Dari tab Respons pilih Download responses (.csv; ekstrak ZIP bila perlu), atau unduh lembar respons terhubung sebagai XLSX tanpa mengubah sheet asli. Simpan formulir/kamus versi yang sama: bunyi setiap perbandingan, arah penilaian, skala, dan zona waktu. Satu baris per respons, cap waktu asli, ID/kode narasumber, dasar izin pemakaian, serta jawaban pasangan C1–C5. Lima kriteria memiliki 10 pasangan unik bila form mengumpulkan semua pasangan. Audit terhadap pertanyaan yang benar-benar ada; jangan isi jawaban kosong atau menganggap pasangan sebaliknya dinilai secara independen. Simpan pemetaan identitas terpisah terbatas. Cek ekspor bukan ringkasan grafik, hitung narasumber berbeda dan respons layak (target ≥3), tandai respons ulang/ambigu untuk keputusan tim. Belum ada matriks, bobot, atau CR yang dihitung.

## Penggunaan AI

Catat alat, tujuan dan contoh prompt aktual bantuan pengadaan/QA di lampiran sesuai PDF UAS. Mahasiswa tetap memutuskan kelayakan sumber, memvalidasi lapangan dan membuat luaran akademiknya. Minta konfirmasi dosen untuk bantuan teknis di luar izin eksplisit PDF dan untuk penyerahan bahan beridentitas secara terbatas.
