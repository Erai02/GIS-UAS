# Audit environment lokal — 15 Desember 2026 (WIB)

Repo: `D:\Project\GIS`, Windows x64. Awal: `.git/` dan `gis_smt7 salinan.pdf` saja; `master` belum memiliki commit, remote `origin` terkonfigurasi. Tidak menguji isi atau akses GitHub. SHA-256 PDF sebelum/sesudah pemeriksaan: `ebb60e826f0f63e7f8db333f86850c2d31e83c9a61e3bd71b9e91222d53d7c6c`. Tidak menghapus file, stage, commit, push, mengganti PATH, atau mengubah database. Tidak mengambil data dari KoboToolbox atau Google Forms.

## Inventaris dan kompatibilitas

| Komponen | Temuan |
|---|---|
| Python/pip | Python 3.14.9 pada shell; pip global 26.2.1. Launcher juga menemukan Python 3.11.9 x64. `.venv` dibuat dengan 3.11.9, pip 24.0 tersendiri agar paket geospasial tidak menyentuh interpreter global/QGIS. |
| Node.js/npm/Git | Node v24.20.0 (memenuhi syarat manifest ≥22); npm 12.2.3; Git 2.56.1.windows.1. |
| HeidiSQL | Instalasi terdaftar 12.14.0.7165, executable ditemukan; ada libpq 10/12/15/17. Bukan bukti server terpasang; GUI dan login tidak diuji. |
| PostgreSQL/PostGIS | Tidak terdeteksi lewat PATH, registri instalasi dan lokasi standar; tidak ada layanan bernama PostgreSQL yang ditemukan. Percobaan TCP ke 127.0.0.1:5432 tidak berhasil. PostGIS aktif/versi server tidak dapat diperiksa. Instalasi portabel atau port lain tidak dikesampingkan. |
| psql/pg_dump | Tidak ditemukan pada PATH atau melalui instalasi PostgreSQL standar. Versi dan pengujian dump belum tersedia. |
| QGIS | Tidak terdeteksi lewat PATH, registri dan lokasi umum QGIS/OSGeo4W. Versi dan uji GUI belum tersedia. |

## Struktur aktual

```text
D:\Project\GIS\
  .git/   .venv/   .gitignore   .env.example   requirements.txt   gis_smt7 salinan.pdf
  data/
    raw/{boundary,osm,population,sentinel,survey,ahp}/
    processed/
  database/backup/
  analysis/{ahp,entropy,weighted_product,sensitivity,glcm,classification,spatial,evaluation}/
  web/{package.json,package-lock.json,node_modules/}
  maps/   reports/   individual/   evidence/
  docs/{persyaratan-uas.md,tahap-1-environment.md,siapkan-folder.py,cek-environment.py}
```

Pemeriksaan menghasilkan `25/25 folder tersedia`. Seluruh folder yang diminta beserta manifest, file konfigurasi, utilitas pemeriksaan dan dokumen di atas baru pada sesi ini. PDF dan data/proyek lain tidak diubah. Git tidak merekam folder kosong: jalankan `py -3.11 docs/siapkan-folder.py` setelah clone. `.env` tidak dibuat. `.gitignore` mengecualikan environment, data, backup dan bukti/identitas; uji `git check-ignore` berhasil untuk path representatif, `.env.example` tidak diabaikan. Jangan simpan salinan data sensitif di folder source.

## Dependensi dan bukti

Node: `npm install` menambah 81 paket lokal (termasuk transitif). Langsung: express 5.3.0, pg 8.23.1, dotenv 17.4.2, leaflet 1.9.4. Lockfile tersedia. Express pada port loopback sementara membalas `HTTP 204`; modul pg/dotenv termuat dan berkas JS Leaflet ditemukan. Server uji ditutup. Ini bukan uji koneksi DB, tampilan peta di browser atau deployment WebGIS. Untuk reproduksi: `npm ci --prefix web --ignore-scripts`.

Python: daftar kebutuhan ada di `requirements.txt` (vektor, raster/CRS, GLCM, klasifikasi, AHP/entropi/WP, PySAL, evaluasi, grafik, konektor PostgreSQL dan impor spreadsheet). Instalasi di `.venv` selesai (exit 0). Kedua perintah berikut telah dijalankan: `.venv/Scripts/python docs/cek-environment.py` → `OK: 18 imports; WGS 84 / UTM zone 49S; unit: metre`; `.venv/Scripts/python -m pip check` → `No broken requirements found.` PyProj dan Rasterio sama-sama mengenali EPSG:32749 tanpa memakai koordinat survei.

Versi langsung yang berhasil diimpor: numpy 2.4.6, pandas 2.3.3, scipy 1.17.1, geopandas 1.2.1, shapely 2.2.0, pyproj 3.7.2, rasterio 1.4.4, scikit-image 0.26.0, scikit-learn 1.9.1, libpysal 4.14.1, esda 2.9.0, statsmodels 0.15.0, matplotlib 3.11.2, psycopg 3.3.10, SQLAlchemy 2.1.10, GeoAlchemy2 0.21.0, python-dotenv 1.2.4, openpyxl 3.1.5. Tidak ada dependensi langsung Python/Node pada manifest yang masih kurang; penghambat integrasi adalah perangkat lunak sistem di bawah.

## Perintah yang dijalankan (ringkasan; Git Bash dari root kecuali disebutkan)

- `pwd`, `git rev-parse --show-toplevel`, `git status --short --branch`, `git remote`, `git branch -a`, `git diff --stat`, `git diff --cached --stat`, `git ls-files`, `git diff --check`.
- `command -v` untuk interpreter, GUI dan CLI; `python --version`, `pip --version`, `node --version`, `npm --version`, `git --version`, `py -0p`. PowerShell `Get-ItemProperty` atas registri Uninstall, `Get-Service *postgres*`, `Get-NetTCPConnection`, `Test-Path` dan pemeriksaan lokasi instalasi; uji TCP melalui Python `socket.connect_ex`.
- `sha256sum 'gis_smt7 salinan.pdf'`, `pdftotext -layout 'gis_smt7 salinan.pdf' -` serta `pdftotext -f 3 -l 3 -raw` dan `-f 4 -l 4 -raw` atas PDF yang sama untuk mencocokkan tabel. `pdfinfo` tidak ada; ekstraksi keempat halaman berhasil tanpa instalasi.
- `mkdir -p` untuk struktur; `py -3.11 -m venv .venv`; `.venv/Scripts/python -VV`; `.venv/Scripts/python -m pip --version`; `.venv/Scripts/python -m pip --disable-pip-version-check install --only-binary=:all: --retries 1 --timeout 18 -q -r requirements.txt`.
- Di `web/`: `npm install --ignore-scripts --no-audit --no-fund --fetch-retries=1 --fetch-timeout=30000`, `npm ls --depth=0`, `node -e` untuk uji HTTP lokal, pg, dotenv dan resolusi Leaflet.
- `.venv/Scripts/python docs/siapkan-folder.py`; `git check-ignore -v` atas contoh path privat; `git check-ignore -- .env.example`; `git status --short --branch --untracked-files=all`.

## Batas dan tindak lanjut

Lihat `docs/persyaratan-uas.md` untuk sembilan tugas kelompok, aturan individual, luaran, verifikasi kelas, rubrik dan batas AI per halaman sumber. Tidak ada analisis atau bukti kerja mahasiswa yang dibuat. Tanggal akhir 16 Desember 2026 berasal dari tim.

Sebelum instalasi sistem: cek jika ada lokasi nonstandar. Jika tidak ada, minta izin untuk memasang PostgreSQL x64 beserta psql/pg_dump dari major yang sama, paket PostGIS untuk major/arsitektur itu, dan QGIS LTR. Dampak: direktori program, direktori data baru dan layanan PostgreSQL lokal, port loopback yang disepakati, entri aplikasi Windows serta ruang disk. Tidak perlu membuka firewall publik, mengubah PATH global, menginstal ulang HeidiSQL, atau menggunakan MySQL. Database proyek dan aktivasi ekstensi hanya setelah izin; uji versi server/PostGIS, koneksi HeidiSQL, pembacaan layer oleh QGIS, dan dump proyek setelah tersedia. Belum masuk tahap pengolahan data.
