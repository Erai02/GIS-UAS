@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

:MENU
cls
echo ========================================================================
echo   UAS SISTEM INFORMASI GEOGRAFIS — KECAMATAN KLOJEN, KOTA MALANG
echo   Objek #3: Titik Jemput Transportasi Daring (AHP, Entropy, WP, WebGIS)
echo ========================================================================
echo   1. Periksa environment (Python, Node.js, PostgreSQL/PostGIS, QGIS)
echo   2. Jalankan WebGIS lokal (tanpa menghitung ulang pipeline)
echo   3. Jalankan pengujian menyeluruh (Python + Node API + DB smoke)
echo   4. Jalankan analisis kelompok (Tahap 6-10)
echo   5. Jalankan analisis individual (Tahap 14 berbasis NIM)
echo   6. Buka proyek QGIS final (maps\klojen-peta-final.qgz)
echo   7. Impor validasi narasumber 15 lokasi (Tahap 12)
echo   8. Buat ulang 4 peta A3 final (Tahap 13)
echo   9. Buat paket pengumpulan & validasi 5 ZIP final (Tahap 16)
echo   D. Jalankan Demo Verifikasi Langsung Dosen (output terisolasi)
echo   0. Keluar
echo ========================================================================
set /p CHOICE=Pilih menu [0-9/D]: 

if "%CHOICE%"=="1" goto ENV_CHECK
if "%CHOICE%"=="2" goto RUN_WEB
if "%CHOICE%"=="3" goto RUN_TESTS
if "%CHOICE%"=="4" goto RUN_GROUP
if "%CHOICE%"=="5" goto RUN_IND
if "%CHOICE%"=="6" goto OPEN_QGIS
if "%CHOICE%"=="7" goto IMPORT_T12
if "%CHOICE%"=="8" goto BUILD_MAPS
if "%CHOICE%"=="9" goto BUILD_SUB
if /I "%CHOICE%"=="D" goto RUN_DEMO
if "%CHOICE%"=="0" goto END
goto MENU

:ENV_CHECK
echo [1] Memeriksa environment...
.\.venv\Scripts\python.exe --version
node --version
node web\smoke-db.cjs --live
if exist "C:\Program Files\QGIS 3.44.16\bin\python-qgis-ltr.bat" (echo QGIS 3.44 LTR: TERDETEKSI) else (echo QGIS 3.44 LTR: tidak pada path default)
pause
goto MENU

:RUN_WEB
echo [2] Menjalankan WebGIS pada http://127.0.0.1:3000 (Tekan Ctrl+C untuk berhenti)...
call RUN_WEBGIS.bat
pause
goto MENU

:RUN_TESTS
echo [3] Menjalankan seluruh pengujian Python & WebGIS API...
.\.venv\Scripts\python.exe -m unittest discover -s analysis -p "test_*.py" -v
pushd web
call npm test
popd
node web\smoke-db.cjs --live
pause
goto MENU

:RUN_GROUP
echo [4] Menjalankan analisis kelompok Tahap 6-10...
call RUN_TAHAP6_8.bat
call RUN_TAHAP9_10.bat
pause
goto MENU

:RUN_IND
echo [5] Menjalankan eksperimen individual Tahap 14...
call RUN_INDIVIDUAL.bat
.\.venv\Scripts\python.exe analysis\individual\generate_individual_reports.py
pause
goto MENU

:OPEN_QGIS
echo [6] Membuka proyek QGIS final...
start "" "maps\klojen-peta-final.qgz"
pause
goto MENU

:IMPORT_T12
echo [7] Impor validasi 15 lokasi narasumber (Tahap 12)
set /p T12FILE=Masukkan path file XLSX/CSV jawaban narasumber (kosong untuk cek status): 
if "%T12FILE%"=="" (
  .\.venv\Scripts\python.exe analysis\tahap12\import_validation.py
) else (
  .\.venv\Scripts\python.exe analysis\tahap12\import_validation.py --input "%T12FILE%" --apply
)
pause
goto MENU

:BUILD_MAPS
echo [8] Membuat ulang 4 peta A3 final (PDF + PNG 300 DPI)...
call "C:\Program Files\QGIS 3.44.16\bin\python-qgis-ltr.bat" docs\stage13-maps\build_a3_maps.py
pause
goto MENU

:BUILD_SUB
echo [9] Menyusun paket pengumpulan & memvalidasi 5 ZIP final...
.\.venv\Scripts\python.exe analysis\tahap16\build_submission.py
pause
goto MENU

:RUN_DEMO
echo [D] Menjalankan Demo Live Dosen (C1 +20%%, resolusi 20m, buffer 150m, Queen)...
call RUN_DEMO_DOSEN.bat --weight-criterion C1 --weight-delta 20 --buffer-m 150 --resolution-m 20 --spatial-weights queen
pause
goto MENU

:END
endlocal
