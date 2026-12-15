# Proyek QGIS Tahap 11 (`maps/klojen-tahap11.qgz`)

Proyek ini dibangun secara otomatis dari `maps/klojen-tahap8.qgz` menggunakan PyQGIS (`docs/stage11-qgis/build.py`) tanpa menghapus proyek Tahap 3, 4, 5, atau 8.

## Grup Baru yang Ditambahkan (Grup 27–36)
- **27. Global Moran's I dan spatial lag**: `moran-spatial-lag.tif`, `lisa-local-I.tif`
- **28. LISA**: `lisa-cluster-fdr.tif` (aktif default), `lisa-cluster-raw.tif`, poligon `lisa-zona.gpkg`
- **29. Signifikansi LISA**: `lisa-qvalue-fdr.tif`, `lisa-pvalue.tif`
- **30. Ringkasan LISA per kelurahan**: proporsi Hotspot LISA (HH %) per 11 kelurahan
- **31. PCA**: skor PC1 pada 11 kelurahan
- **32. Klaster PCA**: klaster PC1 (`k = 3`) pada 11 kelurahan
- **33. Titik evaluasi klasifikasi**: 19 titik uji citra teranonimisasi (`tahap10_eval_points.gpkg`)
- **34. Titik evaluasi WP**: 95 titik evaluasi WP teranonimisasi
- **35. Perbedaan prediksi dan observasi**: kasus ketidakcocokan kelas WP-AHP vs survei
- **36. Kandidat lokasi rekomendasi**: 15 kandidat lokasi (`KND_01`–`KND_15`, aktif default)

## Keamanan & Verifikasi
- CRS proyek dan seluruh layer: `EPSG:32749`.
- Menggunakan path relatif (`Paths/Absolute = False`).
- Tidak ada kredensial atau password database tertanam di dalam file `.qgz`.

## Cara Membangun Ulang
```powershell
& "C:\Program Files\QGIS 3.44.16\bin\python-qgis-ltr.bat" docs\stage11-qgis\build.py
```
