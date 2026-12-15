# Klojen — pemeriksaan Tahap 4 (lokal, privat)

Dari akar repo, **setelah** audit survei dan publikasi ekspor DB selesai, jalankan:

```powershell
.\.venv\Scripts\python.exe -B analysis/tahap4/ringkasan.py
powershell.exe -NoProfile -File docs/stage4-qgis/build.ps1
.\.venv\Scripts\python.exe -B docs/stage4-qgis/test_artifacts.py
```

Kedua pembuat artefak hanya membaca berkas; tidak ada koneksi PostGIS. Jangan membuka proyek saat mengganti GeoPackage. Pertahankan susunan direktori relatif. `build.ps1` memakai Python bawaan QGIS (`-QgisPython` untuk launcher lain). `build.py` mengambil semua layer, grup dan CRS `maps/klojen-tahap3.qgz`, menambah tujuh layer survei, lalu membuka kembali berkas hasil `maps/klojen-tahap4.qgz`. QA: `data/processed/survey/qa-qgis.json`. Hijau = kandidat teknis; merah = review. Matikan grup status sebelum menyalakan satu tema observasi. Tema kesesuaian/tutupan adalah **jawaban survei**, bukan prediksi.

### Antarmuka dan artefak

`analysis/survey/tahap4.py` menghasilkan `survei-normalized.csv`. `database/tahap4_integrasi.py` menambah status, join kelurahan dan geometri; hanya ekspor yang selesai (`survei-validation.csv`) digunakan. GeoPackage `survei-staging.gpkg`, layer `survei_staging` (titik UTM 49S), berisi semua pengiriman. Filter layer QGIS memakai `status`, bukan daftar UUID tersimpan. Ringkasan mencocokkan digest CSV normalisasi, status dan keanggotaan kandidat dengan `survei-kandidat-valid.csv`. Normalisasi spasi/huruf hanya untuk analisis; sumber tetap utuh.

`evidence/tahap4`: `01-surveyor.png`, `02-kelurahan.png` (join spasial), `03-kesesuaian.png`, `04-tutupan.png`, `05-gps.png`, `08-persebaran.png`, `09-perlu-review.png`. Dua grafik AHP berada **dalam direktori run AHP yang sama** di `data/processed/ahp/run-*/`: `bobot-kandidat.png`, `konsistensi.png`. Gunakan run yang dilaporkan launcher, jangan gabungkan dua run atau menghitung ulang PNG lama sebagai hasil tambahan.

### Kohor kandidat, bukan hasil evaluasi

- `kohor-evaluasi-wp-kandidat.csv`: baris dengan `status=valid` dan label kesesuaian eksplisit rendah/sedang/tinggi.
- `reservasi-uji-tutupan-jangan-latih.csv`: baris dengan `status=valid`, tutupan eksplisit **area terbangun atau permukaan kedap air**, **vegetasi**, atau **lahan terbuka**, serta akurasi horizontal dilaporkan **0–10 m inklusif** (penyaringan awal untuk piksel 10 m, bukan jaminan piksel murni). Tidak pasti, kosong, label tak dikenal, dan akurasi di luar batas tidak masuk. Kedua file bisa tumpang tindih karena targetnya berbeda.
- Tetapkan reservasi sebelum melatih atau menyetel model. Jangan gunakan UUID, piksel, jendela tekstur yang bertumpang tindih, atau lokasi bertetangga dalam blok spasial uji untuk data latih/tuning. Sebelum evaluasi, kunci skema kelas, blok, resolusi, mask awan, waktu citra, dan bukti foto/kelas. Audit irisan dengan data latih sebenarnya dan laporkan pengurangan per kelas. Belum ada pembuktian independensi terhadap set latih yang belum tersedia.
- `ringkasan-tahap4.json` menyimpan hitungan kelas kandidat termasuk nol. Kelas kosong/kurang terwakili tidak diisi dengan contoh buatan. Confusion matrix **belum final**: perlu prediksi terselaraskan dan referensi lapangan terverifikasi pada data uji yang dikunci. Tidak ada akurasi, Kappa, atau McNemar yang dihitung dari observasi saja. Simpan semua artefak per titik secara privat.
